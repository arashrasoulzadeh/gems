"""Shared catalog types, normalization and authenticated GitHub REST access."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CATALOG = ROOT / "site/data/games.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "arashrasoulzadeh/gems")
TOKEN = os.environ.get("GH_TOKEN", "")


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def https(value):
    """Allow only absolute HTTPS links without embedded credentials."""
    if not isinstance(value, str) or len(value) > 1000 or any(ord(c) < 32 for c in value):
        return None
    try:
        url = urllib.parse.urlsplit(value.strip())
        if url.scheme == "https" and url.hostname and not url.username and not url.password:
            # Accessing port also rejects invalid port syntax.
            _ = url.port
            return value.strip()
    except ValueError:
        pass
    return None


def key(url):
    """Stable legacy ID; retained for existing bookmarks and game URLs."""
    parsed = urllib.parse.urlsplit(url)
    return (parsed.netloc.lower() + parsed.path.rstrip("/")).lower() + (
        "?" + parsed.query if parsed.query else ""
    )


def clean(value, n=240):
    return re.sub(r"\s+", " ", value).strip()[:n] if isinstance(value, str) else ""


def strings(value, n=8):
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(clean(item, 100) for item in value if clean(item, 100)))[:n]


def normalize(game, origin="manual"):
    """Convert untrusted catalog records to the public, bounded game schema."""
    if not isinstance(game, dict):
        return None
    play, evidence = https(game.get("playUrl")), https(game.get("evidenceUrl"))
    title = clean(game.get("title"), 120)
    if not play or not evidence or not title:
        return None
    result = {
        "id": key(play), "title": title,
        "creator": clean(game.get("creator"), 100) or "Unknown creator",
        "description": clean(game.get("description")),
        "playUrl": play, "evidenceUrl": evidence,
        "models": strings(game.get("models")), "tools": strings(game.get("tools")),
        "genre": clean(game.get("genre"), 40) or "Other", "origin": origin,
        "addedAt": clean(game.get("addedAt"), 40) or "2026-12-31T00:00:00Z",
        "featured": bool(game.get("featured")),
        "technologies": strings(game.get("technologies"), 40),
        "detectedTechnologies": strings(game.get("detectedTechnologies"), 40),
    }
    prefix = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:65] or "game"
    suffix = hashlib.sha256(result["id"].encode()).hexdigest()[:10]
    old_slug = game.get("slug", "")
    result["slug"] = (
        old_slug if isinstance(old_slug, str) and re.fullmatch(r"[a-z0-9-]{1,80}", old_slug)
        and old_slug.endswith("-" + suffix) else prefix + "-" + suffix
    )
    for field in ("sourceUrl", "imageUrl", "imageSourceUrl", "repoUrl", "sourceDiscoveryUrl", "technologyEvidenceUrl"):
        value = https(game.get(field))
        if value:
            result[field] = value
    for field in (
        "license", "recognition", "imageCredit", "language", "githubUpdatedAt",
        "statsUpdatedAt", "engine", "subgenre",
    ):
        value = clean(game.get(field), 100)
        if value and not (field == "license" and value == "NOASSERTION"):
            result[field] = value
    for field in ("stars", "forks"):
        if type(game.get(field)) is int and game[field] >= 0:
            result[field] = game[field]
    if type(game.get("issue")) is int:
        result["issue"] = game["issue"]
    return result


def api(endpoint, accept="application/vnd.github+json"):
    """Fetch a bounded GitHub response without forwarding credentials to redirect targets."""
    if not endpoint.startswith("/") or endpoint.startswith("//"):
        raise ValueError("Expected a GitHub API path")
    request = urllib.request.Request(
        "https://api.github.com" + endpoint,
        headers={
            "Accept": accept, "User-Agent": "GEMS-Catalog",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    if TOKEN:
        request.add_unredirected_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(request, timeout=20) as response:
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError("GitHub response exceeds byte limit")
        return body.decode("utf-8", errors="replace") if accept.endswith("raw+json") else json.loads(body)
