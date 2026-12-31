"""Retrieve public repository counts and game preview metadata without executing games."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
from html.parser import HTMLParser
import ipaddress
import re
import socket
import urllib.parse
import urllib.request

from common import DATA, api, https, now, read, write
from technology import canonical_technologies, game_technologies

REPO_REFRESH_HOURS = 5.5
PREVIEW_REFRESH_HOURS = 168
PREVIEW_LIMIT = 600


def repo_name(game):
    """Resolve explicit repository URLs first; GitHub Pages hosts are candidates only."""
    for url in (game.get("repoUrl"), game.get("sourceUrl")):
        if not https(url):
            continue
        parsed = urllib.parse.urlsplit(url)
        parts = parsed.path.strip("/").split("/")
        name = "/".join(parts[:2])
        if parsed.hostname == "github.com" and re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            return name
    parsed = urllib.parse.urlsplit(game["playUrl"])
    if parsed.hostname and parsed.hostname.endswith(".github.io"):
        owner = parsed.hostname.removesuffix(".github.io")
        repository = parsed.path.strip("/").split("/")[0] or parsed.hostname
        name = owner + "/" + repository
        if re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            return name
    return None


def project_repository_candidate(url):
    """Exclude obvious speedrun/automation/helper repositories linked on game pages."""
    if not https(url):
        return False
    name = urllib.parse.urlsplit(url).path.strip("/").split("/")
    return len(name) >= 2 and not re.search(r"(?:^|[-_])(?:bot|tas|speedrun|trainer|cheat|mod|helper|sdk|template)(?:[-_]|$)", name[1], re.I)


def age(entry):
    try:
        checked = dt.datetime.fromisoformat(entry["checkedAt"].replace("Z", "+00:00"))
        return (dt.datetime.now(dt.timezone.utc) - checked).total_seconds() / 3600
    except (KeyError, ValueError, TypeError):
        return float("inf")


def fetch_repo(name):
    try:
        repo = api("/repos/" + name)
        if repo.get("private") or not https(repo.get("html_url")):
            return {}
        fields = {
            "repoUrl": repo["html_url"],
            "stars": repo.get("stargazers_count"), "forks": repo.get("forks_count"),
            "language": repo.get("language"), "license": (repo.get("license") or {}).get("spdx_id"),
            "githubUpdatedAt": repo.get("pushed_at"), "statsUpdatedAt": now(),
        }
        return {key: value for key, value in fields.items() if value is not None and value != "NOASSERTION"}
    except Exception:
        return {}


def public_url(url):
    """Reject private, local, non-HTTPS and nonstandard-port destinations."""
    if not https(url):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.port not in (None, 443) or not parsed.hostname or "." not in parsed.hostname:
            return False
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(ipaddress.ip_address(address[4][0]).is_global for address in addresses)
    except (ValueError, OSError):
        return False


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise ValueError("Non-public redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Preview(HTMLParser):
    """Read image metadata only; never render or execute third-party HTML."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.image = None
        self.twitter = None
        self.scripts = []
        self.inline = []
        self.links = []
        self.anchor = None
        self.in_script = False
        self.fallback_image = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self.in_script = True
            if attrs.get("src"):
                self.scripts.append(attrs["src"])
        if tag == "a" and attrs.get("href"):
            self.anchor = [attrs["href"], " ".join(attrs.get(k) or "" for k in ("title", "aria-label", "rel"))]
        if tag == "link" and attrs.get("href") and "image_src" in (attrs.get("rel") or "").lower().split():
            self.fallback_image = self.fallback_image or attrs["href"]
        if tag == "img" and attrs.get("src"):
            label = (attrs.get("alt") or "") + " " + attrs["src"]
            if re.search(r"game[-_ ]?screenshot|game[-_ ]?preview|gameplay[-_ ]?screenshot|screenshot", label, re.I):
                self.fallback_image = self.fallback_image or attrs["src"]
        if tag != "meta":
            return
        name = (attrs.get("property") or attrs.get("name") or "").lower()
        value = attrs.get("content")
        if name == "og:image" and value and not self.image:
            self.image = value
        if name in ("twitter:image", "twitter:image:src") and value and not self.twitter:
            self.twitter = value
        if name in ("og:image:url", "og:image:secure_url") and value and not self.image:
            self.image = value

    def handle_data(self, data):
        if self.anchor is not None:
            self.anchor[1] += " " + data[:200]
        if self.in_script:
            self.inline.append(data[:180000])

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor is not None:
            self.links.append(tuple(self.anchor))
            self.anchor = None
        if tag == "script":
            self.in_script = False

    def metadata(self, url, final_url):
        fields = {}
        candidate = self.image or self.twitter or self.fallback_image
        if candidate:
            image = urllib.parse.urljoin(final_url, candidate)
            if public_url(image):
                fields.update(imageUrl=image, imageSourceUrl=url, imageCredit="Game site link preview")
        # Inspect only explicit library URLs and well-known runtime signatures, not marketing prose.
        scripts = " ".join(self.scripts)
        inline = " ".join(self.inline)
        tech = canonical_technologies([scripts])
        signatures = {
            "Three.js": r"\bTHREE\.(?:WebGLRenderer|WebGPURenderer|Scene)\b|(?:from|import\s*\()\s*['\"](?:three|https?://[^'\"]*/three(?:[.@/-]|$))",
            "WebGL": r"getContext\s*\(\s*['\"](?:webgl2?|experimental-webgl)['\"]|\bWebGLRenderer\b",
            "WebGPU": r"\bnavigator\.gpu\b|\bWebGPURenderer\b",
            "HTML5 Canvas": r"getContext\s*\(\s*['\"]2d['\"]",
            "Web Audio": r"\b(?:AudioContext|webkitAudioContext)\b",
            "Phaser": r"\bPhaser\.Game\b",
            "Babylon.js": r"\bBABYLON\.Engine\b",
            "PixiJS": r"\bPIXI\.Application\b",
            "React": r"\bReactDOM\.createRoot\b",
            "WebAssembly": r"\bWebAssembly\.instantiate",
            "JavaScript": r"\b(?:const|let|function)\s+[a-zA-Z_$][\w$]*",
        }
        tech += [name for name, pattern in signatures.items() if re.search(pattern, inline)]
        if tech:
            fields["detectedTechnologies"] = list(dict.fromkeys(tech))
            fields["technologyEvidenceUrl"] = url
        # Only links explicitly labelled source/repository/GitHub are candidates.
        # Avoid dependency docs, issue tracker, user profiles and ambiguous multi-repo anchors.
        candidates = {}
        for raw, label in self.links:
            target = urllib.parse.urljoin(final_url, raw)
            parsed = urllib.parse.urlsplit(target)
            parts = parsed.path.strip("/").split("/")
            if parsed.hostname != "github.com" or not project_repository_candidate(target) or len(parts) < 2:
                continue
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", "/".join(parts[:2])):
                continue
            if len(parts) > 2 and parts[2] not in ("tree", "blob"):
                continue
            if parts[0].lower() in ("topics", "orgs", "users", "marketplace", "sponsors", "search"):
                continue
            explicit = bool(re.search(r"\b(?:source code|source on github|view source|game source|code repository)\b", label, re.I))
            if explicit or re.search(r"\b(?:github|repository|repo)\b", label, re.I):
                key = "/".join(parts[:2]).lower()
                candidates[key] = (target, explicit or candidates.get(key, ("", False))[1])
        if len(candidates) == 1:
            _, (target, explicit) = next(iter(candidates.items()))
            fields["repoCandidate"] = target
            fields["sourceExplicit"] = explicit
        return fields


def fetch_preview(url):
    if not public_url(url):
        return {}
    try:
        request = urllib.request.Request(url, headers={
            "User-Agent": "GEMS-Preview/1.0 (game link catalog)", "Accept": "text/html",
        })
        with urllib.request.build_opener(PublicRedirect()).open(request, timeout=5) as response:
            if "text/html" not in response.headers.get("Content-Type", ""):
                return {}
            parser = Preview()
            parser.feed(response.read(512_000).decode("utf-8", "replace"))
            final_url = response.geturl()
        # At most one same-origin JS bundle; read only a bounded prefix, never execute.
        # HTML-only games need no second request. Third-party CDN URLs are not fetched.
        for script in reversed(parser.scripts):
            asset = urllib.parse.urljoin(final_url, script)
            parsed = urllib.parse.urlsplit(asset)
            if parsed.netloc != urllib.parse.urlsplit(final_url).netloc or not parsed.path.lower().endswith((".js", ".mjs")) or not public_url(asset):
                continue
            try:
                request = urllib.request.Request(asset, headers={"User-Agent":"GEMS-Preview/1.0 (game link catalog)", "Accept":"application/javascript,text/javascript"})
                with urllib.request.build_opener(PublicRedirect()).open(request, timeout=4) as response:
                    if urllib.parse.urlsplit(response.geturl()).netloc == parsed.netloc:
                        parser.inline.append(response.read(256_000).decode("utf-8", "replace"))
            except Exception:
                pass
            break
        return parser.metadata(url, final_url)
    except Exception:
        pass
    return {}


def refresh_cache(cache, keys, fetcher, workers):
    """Parallel bounded lookups; keep last good values if a source is unavailable."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for key, value in zip(keys, pool.map(fetcher, keys)):
            cache[key] = {"checkedAt": now(), "value": value or cache.get(key, {}).get("value", {})}


def enrich(games, local=False, skip=False):
    cache = read(DATA / "metadata.json", {}) or {}
    repos, previews = cache.setdefault("repos", {}), cache.setdefault("previews", {})
    sites = cache.setdefault("sites", {})
    if not local:
        urls = list(dict.fromkeys(g["playUrl"] for g in games
            if age(sites.get(g["playUrl"], {})) >= PREVIEW_REFRESH_HOURS))[:PREVIEW_LIMIT]
        refresh_cache(sites, urls, fetch_preview, workers=24)
    # Collect all repository candidates before refreshing counts; verify via GitHub API.
    candidates = {}
    for game in games:
        site = sites.get(game["playUrl"], {}).get("value", {})
        if not game.get("imageUrl"):
            for entry in (previews.get(game["playUrl"], {}).get("value", {}), site):
                for field in ("imageUrl", "imageSourceUrl", "imageCredit"):
                    if entry.get(field):
                        game[field] = entry[field]
        if site.get("detectedTechnologies"):
            game["detectedTechnologies"] = site["detectedTechnologies"]
            game["technologyEvidenceUrl"] = site["technologyEvidenceUrl"]
        if project_repository_candidate(site.get("repoCandidate")) and not game.get("sourceUrl") and not game.get("repoUrl"):
            candidate = site["repoCandidate"]
            if name := repo_name({**game, "repoUrl": candidate}):
                candidates[game["id"]] = (name, candidate, site.get("sourceExplicit", False))
    names = {name.lower(): name for game in games if (name := repo_name(game))}
    names.update({name.lower(): name for name, _, _ in candidates.values()})
    if not local:
        wanted = [key for key in names if age(repos.get(key, {})) >= REPO_REFRESH_HOURS]
        refresh_cache(repos, wanted, lambda key: fetch_repo(names[key]), workers=8)
        write(DATA / "metadata.json", cache)
    for game in games:
        if game["id"] in candidates:
            name, url, explicit = candidates[game["id"]]
            if repos.get(name.lower(), {}).get("value", {}).get("repoUrl"):
                game["repoUrl"] = url
                if explicit:
                    game["sourceUrl"] = url
                game["sourceDiscoveryUrl"] = game["playUrl"]
        if name := repo_name(game):
            game.update(repos.get(name.lower(), {}).get("value", {}))
        game["technologies"] = game_technologies({**game, "technologies": game.get("technologies", []) + game.get("detectedTechnologies", [])})
    print("Metadata:", sum(bool(g.get("imageUrl")) for g in games),
          "preview links;", sum("forks" in g for g in games), "games with repository fork counts;",
          sum(bool(g.get("technologies")) for g in games), "games with identified technologies;",
          len(sites), "game pages checked;", sum(bool(g.get("sourceDiscoveryUrl")) for g in games), "newly linked repositories")
    return games
