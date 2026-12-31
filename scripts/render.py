"""Pure, escaped HTML rendering helpers and the compact browser catalog schema."""

from collections import Counter
from html import escape
from urllib.parse import urlsplit
import json

from common import https

BASE = "https://meetarash.ir/gems/"
REPO = "https://github.com/arashrasoulzadeh/gems"
SPONSOR = "https://takhfifbazaar.ir/?utm_source=gems&utm_medium=referral&utm_campaign=ai_games"
PAGE_SIZE = 12

BROWSE_FIELDS = (
    "id", "slug", "title", "creator", "description", "playUrl", "sourceUrl",
    "repoUrl", "imageUrl", "models", "tools", "engine", "genre", "subgenre",
    "license", "recognition", "origin", "addedAt", "featured", "githubUpdatedAt",
    "language", "stars", "forks",
)


def esc(value):
    """Escape text and attributes, retaining zero rather than treating it as absent."""
    return escape("" if value is None else str(value), quote=True)


def href(url):
    return esc(https(url) or "#")


def path(game):
    return "game/" + game["slug"] + "/"


def absolute(game):
    return BASE + path(game)


def link(label, url, cls=""):
    if not https(url):
        return ""
    return (
        f'<a class="{esc(cls)}" href="{href(url)}" target="_blank" '
        f'rel="noopener noreferrer">{esc(label)}</a>'
    )


def tag(value, cls=""):
    return f'<span class="tag {esc(cls)}">{esc(value)}</span>'


def hostname(game):
    return (urlsplit(game["playUrl"]).hostname or "").removeprefix("www.")


def family(model):
    lowered = model.lower()
    if lowered.startswith("claude"):
        return "Anthropic · Claude"
    if lowered.startswith(("gpt", "chatgpt", "codex")):
        return "OpenAI · GPT"
    if lowered.startswith("gemini"):
        return "Google · Gemini"
    if lowered.startswith("deepseek"):
        return "DeepSeek"
    return "Unspecified" if model == "Model unspecified" else "Other"


def collection(game):
    names = {
        "Adamental Gaming video selection": "Video picks",
        "Frontier Games selection": "Frontier Games",
        "AgentPlugins curated selection": "AgentPlugins",
    }
    return names.get(
        game.get("recognition"),
        "Manual / curated" if game.get("origin") == "manual" else "GitHub discovery",
    )


def tools(game):
    return set(game.get("tools") or []) | ({game["engine"]} if game.get("engine") else set())


def options(values, *, show_counts=True):
    counts = Counter(value for value in values if value)
    pairs = sorted(counts.items(), key=lambda pair: pair[0].casefold())
    if not show_counts:
        return "".join(f"<option>{esc(value)}</option>" for value, _ in pairs)
    return "".join(
        f'<option value="{esc(value)}">{esc(value)} ({count:,})</option>'
        for value, count in pairs
    )


def filter_options(games):
    return {
        "model": options(m for game in games for m in game.get("models", [])),
        "family": options(m for game in games for m in {family(x) for x in game.get("models", [])}),
        "genre": options(game.get("genre") for game in games),
        "engine": options(t for game in games for t in tools(game)),
        "host": options((hostname(game) for game in games), show_counts=False),
        "origin": options(collection(game) for game in games),
        "license": options(game.get("license") for game in games),
    }


def useful_description(game):
    description = game.get("description") or ""
    return "" if description.startswith("Playable ") else description


def browse_record(game):
    record = {field: game[field] for field in BROWSE_FIELDS if field in game}
    if not useful_description(game):
        record.pop("description", None)
    return record


def jsonld(data):
    safe_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return '<script type="application/ld+json">' + safe_json + "</script>"


def game_schema(game):
    schema = {
        "@context": "https://schema.org", "@type": "VideoGame",
        "name": game["title"],
        "description": game.get("description") or "Playable AI-built game.",
        "url": absolute(game), "sameAs": game["playUrl"],
        "gamePlatform": "Web browser", "genre": game.get("subgenre") or game["genre"],
        "creator": {"@type": "Thing", "name": game["creator"]},
        "keywords": ", ".join(game["models"] + game.get("tools", [])),
        "citation": game["evidenceUrl"],
    }
    if https(game.get("imageUrl")):
        schema["image"] = game["imageUrl"]
    return schema


def collection_schema(games, *, total=None, url=BASE):
    return {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": "GEMS — AI games", "url": url,
        "description": "Living catalog of playable AI-built games, with creator and model credits.",
        "mainEntity": {
            "@type": "ItemList", "numberOfItems": len(games) if total is None else total,
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": game["title"], "url": absolute(game)}
                for i, game in enumerate(games)
            ],
        },
    }


def preview(game, *, deferred=False, cls="game-preview"):
    url = game.get("imageUrl")
    if not https(url):
        return ""
    attrs = (
        f'class="{esc(cls)}" alt="{esc(game["title"])} preview" '
        'width="640" height="400" decoding="async" referrerpolicy="no-referrer"'
    )
    if deferred:
        # Native lazy-loading can initiate requests well before a card is visible.
        # The observer only assigns the URL close to the viewport. No-JS still works.
        return (
            f'<img {attrs} data-src="{href(url)}">'
            f'<noscript><img {attrs} src="{href(url)}" loading="lazy"></noscript>'
        )
    return f'<img {attrs} src="{href(url)}" loading="lazy">'


def repo_stats(game):
    stats = []
    if type(game.get("stars")) is int:
        stats.append(f'★ {game["stars"]:,}')
    if type(game.get("forks")) is int:
        stats.append(f'⑂ {game["forks"]:,}')
    return " · ".join(stats)


def card(game):
    image = preview(game, deferred=True)
    labels = "".join(tag(model, "model") for model in game.get("models") or ["Model unspecified"])
    tool = game.get("engine") or next(iter(game.get("tools") or []), "")
    if tool:
        labels += tag(tool)
    metric = repo_stats(game)
    stats = link(metric, game.get("repoUrl") or game.get("sourceUrl"), "stats") if metric else ""
    if metric and not stats:
        stats = f'<span class="stats">{esc(metric)}</span>'
    description = useful_description(game)
    description = f'<p class="desc">{esc(description)}</p>' if description else ""
    bookmark = (
        f'<button class="bookmark" type="button" data-game-id="{esc(game["id"])}" '
        f'data-title="{esc(game["title"])}" aria-pressed="false" '
        f'aria-label="Add to saved games: {esc(game["title"])}">♡</button>'
    )
    return f"""<article class="card" data-entry-id="{esc(game['id'])}">
  <div class="cover" data-genre="{esc(game['genre'])}">
    {image}<span class="cover-label">{'Preview' if image else 'No preview'}</span>
    <span class="genre">{esc(game['genre'])}</span>{bookmark}
  </div>
  <div class="card-body">
    <h3 class="card-title"><a href="{path(game)}">{esc(game['title'])}</a></h3>
    <div class="creator">{esc(game['creator'])}</div>{description}
    <div class="tags">{labels}</div>
    <div class="meta">{link(hostname(game) + ' ↗', game['playUrl'], 'host')}{stats}</div>
    <div class="actions">{link('▶ Play', game['playUrl'], 'btn primary')}
      {link('⌘ Source', game.get('sourceUrl'), 'btn secondary')}
      <a href="{path(game)}" class="btn secondary details">Details</a>
    </div>
  </div>
</article>"""


def page_shell(title, description, canonical, stylesheet, body, *, extra_head="", home="../../"):
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="theme-color" content="#101114">
  <title>{esc(title)}</title><meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{href(canonical)}">
  <link rel="stylesheet" href="{esc(stylesheet)}">{extra_head}
</head>
<body>
  <header class="top"><div class="wrap nav">
    <a class="brand" href="{home}" aria-label="GEMS home"><span class="brand-gem" aria-hidden="true">◆</span> GEMS<span class="brand-dot">.</span></a>
    <nav aria-label="Main navigation"><a href="{home}#games">Explore</a><a href="{REPO}">GitHub ↗</a></nav>
  </div></header>
  {body}
  <footer class="footer"><div class="wrap footer-inner">
    <a class="brand" href="{home}"><span class="brand-gem" aria-hidden="true">◆</span> GEMS<span class="brand-dot">.</span></a>
    <div class="footer-links"><a href="https://meetarash.ir/">By Arash Rasoulzadeh</a><a href="{esc(SPONSOR)}" lang="fa">تخفیف‌بازار ↗</a></div>
  </div></footer>
</body>
</html>"""


def detail_page(game, css):
    description = game.get("description") or "A playable AI-built game."
    models = ", ".join(game["models"]) or "Unspecified"
    rows = [
        ("AI model", esc(models)), ("Creator", esc(game["creator"])),
        ("Genre", esc(game.get("subgenre") or game["genre"])),
        ("Game website", link(game["playUrl"], game["playUrl"])),
        ("AI credit", link("View attribution", game["evidenceUrl"])),
    ]
    for label, field in (
        ("Engine", "engine"), ("AI tools", "tools"), ("License", "license"),
        ("Collection", "recognition"), ("Repository language", "language"),
        ("Repository updated", "githubUpdatedAt"), ("Stats refreshed", "statsUpdatedAt"),
    ):
        value = game.get(field)
        if value:
            rows.append((label, esc(", ".join(value) if isinstance(value, list) else value)))
    if game.get("sourceUrl"):
        rows.append(("Source code", link(game["sourceUrl"], game["sourceUrl"])))
    elif game.get("repoUrl"):
        rows.append(("Related repository", link(game["repoUrl"], game["repoUrl"])))
    else:
        rows.append(("Source code", "Not listed"))
    for label, field in (("GitHub stars", "stars"), ("GitHub forks", "forks")):
        if type(game.get(field)) is int:
            rows.append((label, f'{game[field]:,}'))
    rowhtml = "".join(f"<dt>{esc(label)}</dt><dd>{value}</dd>" for label, value in rows)
    credit = (
        f'<p class="credit">Preview: {link(game.get("imageCredit") or "Published game preview", game.get("imageSourceUrl") or game["playUrl"])}. '
        'Image belongs to its respective creator or publisher.</p>'
        if game.get("imageUrl") else '<p class="credit">No game preview is currently listed.</p>'
    )
    og = (
        f'<meta property="og:type" content="website"><meta property="og:title" content="{esc(game["title"])} | GEMS">'
        f'<meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{absolute(game)}">'
        '<meta name="twitter:card" content="summary_large_image">'
    )
    if https(game.get("imageUrl")):
        og += f'<meta property="og:image" content="{href(game["imageUrl"])}">'
    # Keep all important facts above the external image, so a slow preview never
    # prevents visitors from reading model credits or following the play link.
    body = f"""<main class="wrap detail-main">
      <a class="back" href="../../#games">← Back to all games</a>
      <h1>{esc(game['title'])}</h1><p class="detail-description">{esc(description)}</p>
      <div class="tags">{''.join(tag(model, 'model') for model in game['models'])}</div>
      <div class="detail-actions">{link('▶ Play game', game['playUrl'], 'btn primary')}
        {link('⌘ Source code', game.get('sourceUrl'), 'btn secondary')}
        {link('AI credit ↗', game['evidenceUrl'], 'btn secondary')}</div>
      <dl>{rowhtml}</dl>{preview(game, cls='detail-image')}{credit}
      <p class="credit">GitHub counts refer to the linked repository, which may contain multiple games. Model claims are attributed to the cited sources, not independently benchmarked.</p>
    </main>"""
    return page_shell(
        f'{game["title"]} — AI game | GEMS',
        f"{description} AI model: {models}. Play online and explore source information.",
        absolute(game), "../../" + css, body, extra_head=og + jsonld(game_schema(game)),
    )


def directory_page(games, css):
    items = "".join(
        f'<li><a href="../{path(game)}">{esc(game["title"])}</a>'
        f'<span>{esc(game["creator"])} · {esc(", ".join(game["models"]))}</span></li>'
        for game in sorted(games, key=lambda g: g["title"].casefold())
    )
    body = (
        '<main class="wrap directory"><a class="back" href="../#games">← Back to gallery</a>'
        f'<h1>All {len(games):,} AI games</h1><p>Complete, text-first catalog with links to individual game pages.</p>'
        f'<ul>{items}</ul></main>'
    )
    return page_shell(
        "All AI games | GEMS", "Complete directory of playable AI-built games.",
        BASE + "all/", "../" + css, body,
        extra_head=jsonld(collection_schema(games, url=BASE + "all/")), home="../",
    )
