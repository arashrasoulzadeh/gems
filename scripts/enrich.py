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

REPO_REFRESH_HOURS = 5.5
PREVIEW_REFRESH_HOURS = 168
PREVIEW_LIMIT = 180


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

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        attrs = dict(attrs)
        name = (attrs.get("property") or attrs.get("name") or "").lower()
        value = attrs.get("content")
        if name == "og:image" and value and not self.image:
            self.image = value
        if name == "twitter:image" and value and not self.twitter:
            self.twitter = value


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
            parser.feed(response.read(180_000).decode("utf-8", "replace"))
            if not (candidate := parser.image or parser.twitter):
                return {}
            image = urllib.parse.urljoin(response.geturl(), candidate)
            if public_url(image):
                return {"imageUrl": image, "imageSourceUrl": url, "imageCredit": "Game site link preview"}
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
    names = {name.lower(): name for game in games if (name := repo_name(game))}
    if not local:
        wanted = [key for key in names if age(repos.get(key, {})) >= REPO_REFRESH_HOURS]
        refresh_cache(repos, wanted, lambda key: fetch_repo(names[key]), workers=8)
        urls = list(dict.fromkeys(
            game["playUrl"] for game in games
            if not game.get("imageUrl") and age(previews.get(game["playUrl"], {})) >= PREVIEW_REFRESH_HOURS
        ))[:PREVIEW_LIMIT]
        refresh_cache(previews, urls, fetch_preview, workers=16)
        write(DATA / "metadata.json", cache)
    for game in games:
        if name := repo_name(game):
            game.update(repos.get(name.lower(), {}).get("value", {}))
        if not game.get("imageUrl"):
            game.update(previews.get(game["playUrl"], {}).get("value", {}))
    print("Metadata:", sum(bool(g.get("imageUrl")) for g in games),
          "preview links;", sum("forks" in g for g in games), "games with repository fork counts")
    return games
