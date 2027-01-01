"""Pure, escaped HTML rendering helpers and the compact browser catalog schema."""

from collections import Counter
from html import escape
from urllib.parse import urlsplit
import json

from common import https, key
from technology import TECHNOLOGIES, game_technologies
from i18n import LANGUAGES, font_preload, hreflang, language_menu, locale_prefix, locale_url, localized_description, number, tr, tx

BASE = "https://meetarash.ir/gems/"
REPO = "https://github.com/arashrasoulzadeh/gems"
SPONSOR = "https://takhfifbazaar.ir/?utm_source=gems&utm_medium=referral&utm_campaign=ai_games"
PAGE_SIZE = 12

BROWSE_FIELDS = (
    "id", "slug", "title", "creator", "description", "playUrl", "sourceUrl",
    "repoUrl", "imageUrl", "models", "tools", "engine", "genre", "subgenre",
    "license", "recognition", "origin", "addedAt", "featured", "githubUpdatedAt",
    "language", "stars", "forks", "technologies", "videoSources",
)


def esc(value):
    """Escape text and attributes, retaining zero rather than treating it as absent."""
    return escape("" if value is None else str(value), quote=True)


def href(url):
    return esc(https(url) or "#")


def path(game):
    return "game/" + game["slug"] + "/"


def absolute(game, lang="en"):
    return locale_url(lang, path(game))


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
    if lowered.startswith("grok"):
        return "xAI · Grok"
    if lowered.startswith("qwen"):
        return "Alibaba · Qwen"
    if lowered.startswith("kimi"):
        return "Moonshot · Kimi"
    if lowered.startswith(("glm", "zhipu")):
        return "Zhipu · GLM"
    if lowered.startswith("mistral"):
        return "Mistral"
    return "Unspecified" if model == "Model unspecified" else "Other"


def collection(game):
    names = {
        "Adamental Gaming video selection": "Video picks",
        "Frontier Games selection": "Frontier Games",
        "AgentPlugins curated selection": "AgentPlugins",
    }
    if game.get("videoSources") or game.get("recognition") == "YouTube video selection":
        return "Video picks"
    return names.get(
        game.get("recognition"),
        "Manual / curated" if game.get("origin") == "manual" else "GitHub discovery",
    )


def tools(game):
    return set(game.get("tools") or []) | ({game["engine"]} if game.get("engine") else set())


def options(values, *, show_counts=True, lang="en"):
    counts = Counter(value for value in values if value)
    pairs = sorted(counts.items(), key=lambda pair: pair[0].casefold())
    if not show_counts:
        return "".join(f"<option>{esc(value)}</option>" for value, _ in pairs)
    return "".join(
        f'<option value="{esc(value)}">{tx(value, lang)} ({number(count, lang)})</option>'
        for value, count in pairs
    )


def multi_options(values, field, lang):
    counts = Counter(values)
    return "".join(
        f'<option value="{esc(value)}">{tx(value, lang)} ({number(count, lang)})</option>'
        for value, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].casefold()))
    )


def filter_options(games, lang="en"):
    values = {
        "model": [m for game in games for m in game.get("models", [])],
        "family": [m for game in games for m in {family(x) for x in game.get("models", [])}],
        "genre": [game.get("genre") for game in games],
        "engine": [t for game in games for t in tools(game)],
        "host": [hostname(game) for game in games],
        "origin": [collection(game) for game in games],
        "license": [game.get("license") for game in games],
    }
    result = {key: options(items, show_counts=key != "host", lang=lang) for key, items in values.items()}
    result["technology"] = multi_options([t for game in games for t in game_technologies(game)], "technology", lang)
    result["company"] = multi_options(values["family"], "company", lang)
    return result


def useful_description(game):
    description = game.get("description") or ""
    return "" if description.startswith("Playable ") else description


def browse_record(game, lang="en"):
    record = {field: game[field] for field in BROWSE_FIELDS if field in game}
    record["technologies"] = game_technologies(game)
    description = localized_description(game, lang, card=True)
    if description:
        record["description"] = description
    else:
        record.pop("description", None)
    if lang != "en":
        record["localizedSearch"] = " ".join(
            tr(value, lang) for value in [game.get("genre", "Other"), collection(game)]
        )
    return record


def jsonld(data):
    safe_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return '<script type="application/ld+json">' + safe_json + "</script>"


def game_schema(game, lang="en"):
    schema = {
        "@context": "https://schema.org", "@type": "VideoGame",
        "name": game["title"],
        "description": localized_description(game, lang) or tr("A playable AI-built game.", lang),
        "url": absolute(game, lang), "sameAs": game["playUrl"], "inLanguage": lang,
        "gamePlatform": "Web browser", "genre": tr(game.get("genre", "Other"), lang),
        "creator": {"@type": "Thing", "name": game["creator"]},
        "keywords": ", ".join(game["models"] + game_technologies(game)),
        "citation": game["evidenceUrl"],
    }
    if https(game.get("imageUrl")):
        schema["image"] = game["imageUrl"]
    return schema


def collection_schema(games, *, total=None, url=BASE, lang="en"):
    return {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": tr("GEMS — AI games", lang), "url": url, "inLanguage": lang,
        "description": tr("Living catalog of playable AI-built games, with creator and model credits.", lang),
        "mainEntity": {
            "@type": "ItemList", "numberOfItems": len(games) if total is None else total,
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": game["title"], "url": absolute(game, lang)}
                for i, game in enumerate(games)
            ],
        },
    }


def preview(game, *, deferred=False, cls="game-preview", lang="en"):
    url = game.get("imageUrl")
    if not https(url):
        return ""
    attrs = (
        f'class="{esc(cls)}" alt="{tx("{title} preview", lang, title=game["title"])}" '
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


def repo_stats(game, lang="en"):
    stats = []
    if type(game.get("stars")) is int:
        stats.append(f'★ {number(game["stars"], lang)}')
    if type(game.get("forks")) is int:
        stats.append(f'⑂ {number(game["forks"], lang)}')
    return " · ".join(stats)


def card(game, lang="en", featured=False, priority=False):
    image = preview(game, deferred=not priority, lang=lang)
    if priority:
        image = image.replace('loading="lazy"', 'loading="eager" fetchpriority="high"')
    labels = "".join(tag(tr(model, lang), "model") for model in game.get("models") or ["Model unspecified"])
    tool = game.get("engine") or next(iter(game.get("tools") or []), "")
    if tool:
        labels += tag(tool)
    metric = repo_stats(game, lang)
    stats = link(metric, game.get("repoUrl") or game.get("sourceUrl"), "stats") if metric else ""
    if metric and not stats:
        stats = f'<span class="stats">{esc(metric)}</span>'
    description = localized_description(game, lang, card=True)
    description = f'<p class="desc">{esc(description)}</p>' if description else ""
    video = next((url for url in (game.get("videoSources") or []) if https(url)), None) if featured else None
    video_link = link(tr("Watch video", lang), video, "btn secondary featured-video") if video else ""
    creator = game.get("creator") or "Unknown creator"
    bookmark = (
        f'<button class="bookmark" type="button" data-game-id="{esc(game["id"])}" '
        f'data-title="{esc(game["title"])}" aria-pressed="false" '
        f'aria-label="{tx("Add to saved games: {title}", lang, title=game["title"])}">♡</button>'
    )
    return f"""<article class="card" data-entry-id="{esc(game['id'])}">
  <div class="cover{' has-image' if priority and image else ''}" data-genre="{esc(game['genre'])}">
    {image}<span class="cover-label">{tx('Preview' if image else 'No preview', lang)}</span>
    <span class="genre">{tx(game['genre'], lang)}</span>{bookmark}
  </div>
  <div class="card-body">
    <h3 class="card-title" dir="auto"><a href="{path(game)}">{esc(game['title'])}</a></h3>
    <div class="creator" dir="auto">{tx(creator, lang)}</div>{description}
    <div class="tags">{labels}</div>
    <div class="meta">{link(hostname(game) + ' ↗', game['playUrl'], 'host')}{stats}</div>
    <div class="actions">{link(tr('▶ Play', lang), game['playUrl'], 'btn primary')}
      {link(tr('⌘ Source', lang), game.get('sourceUrl'), 'btn secondary')}{video_link}
      <a href="{path(game)}" class="btn secondary details">{tx('Details', lang)}</a>
    </div>
  </div>
</article>"""


def page_shell(title, description, canonical, stylesheet, body, *,
               extra_head="", home="../../", lang="en", route="", asset_prefix="../../", controls=""):
    return f"""<!doctype html>
<html lang="{lang}" dir="{LANGUAGES[lang][1]}">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="theme-color" content="#101114">
  <title>{esc(title)}</title><meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{href(canonical)}">
  {hreflang(route)}{font_preload(lang, asset_prefix)}
  <link rel="stylesheet" href="{esc(stylesheet)}">{extra_head}
</head>
<body>
  <header class="top"><div class="wrap nav detail-header">
    <a class="brand" href="{home}" aria-label="{tx('GEMS home', lang)}"><span class="brand-gem" aria-hidden="true">◆</span> GEMS<span class="brand-dot">.</span></a>
    <nav aria-label="{tx('Main navigation', lang)}"><a href="{home}#games">{tx('Explore', lang)}</a><a href="{REPO}">GitHub ↗</a></nav>
    {language_menu(lang, route)}
  </div></header>
  {body}
  <footer class="footer"><div class="wrap footer-inner">
    <a class="brand" href="{home}"><span class="brand-gem" aria-hidden="true">◆</span> GEMS<span class="brand-dot">.</span></a>
    <div class="footer-links"><a href="https://meetarash.ir/">{tx('By Arash Rasoulzadeh', lang)}</a><!-- REVISION --><a href="{esc(SPONSOR)}" lang="fa">تخفیف‌بازار ↗</a></div>
  </div></footer>
  {f'<script type="module" src="{asset_prefix}{controls}"></script>' if controls else ""}
  <script src="{asset_prefix}analytics.js" defer></script>
</body>
</html>"""


def detail_page(game, css, lang="en", controls=""):
    description = localized_description(game, lang) or tr("A playable AI-built game.", lang)
    models = ", ".join(tr(model, lang) for model in game["models"]) or tr("Unspecified", lang)
    rows = [
        ("AI model", esc(models)), ("Creator", tx(game["creator"], lang)),
        ("Genre", tx(game["genre"], lang)),
        ("Game website", link(game["playUrl"], game["playUrl"])),
        ("AI credit", link(tr("View attribution", lang), game["evidenceUrl"])),
    ]
    tech = game_technologies(game)
    if tech:
        rows.append(("Technologies", '<div class="tech-links">' + "".join(link(name + " ↗", TECHNOLOGIES[name][0], "tech-link") for name in tech) + '</div>'))
    if game.get("technologyEvidenceUrl"):
        rows.append(("Detected on game page", link(", ".join(game.get("detectedTechnologies", [])), game["technologyEvidenceUrl"])))
    if game.get("sourceDiscoveryUrl"):
        rows.append(("Repository link found on", link(tr("Game website", lang), game["sourceDiscoveryUrl"])))
    if game.get("videoSources"):
        rows.append(("Video picks", " · ".join(link(tr("Watch video", lang), url) for url in game["videoSources"])))
    rows.append(("Markdown", f'<a href="index.md">{tx("Game information (.md)", lang)}</a>'))
    for label, field in (
        ("Engine", "engine"), ("AI tools", "tools"), ("License", "license"),
        ("Collection", "recognition"), ("Repository language", "language"),
        ("Repository updated", "githubUpdatedAt"), ("Stats refreshed", "statsUpdatedAt"),
    ):
        value = game.get(field)
        if value:
            rows.append((label, tx(", ".join(value) if isinstance(value, list) else value, lang)))
    if game.get("sourceUrl"):
        rows.append(("Source code", link(game["sourceUrl"], game["sourceUrl"])))
    elif game.get("repoUrl"):
        rows.append(("Related repository", link(game["repoUrl"], game["repoUrl"])))
    else:
        rows.append(("Source code", tx("Not listed", lang)))
    for label, field in (("GitHub stars", "stars"), ("GitHub forks", "forks")):
        if type(game.get(field)) is int:
            rows.append((label, number(game[field], lang)))
    rowhtml = "".join(f'<dt>{tx(label, lang)}</dt><dd dir="auto">{value}</dd>' for label, value in rows)
    credit = (
        f'<p class="credit">{tx("Preview", lang)}: {link(tr(game.get("imageCredit") or "Published game preview", lang), game.get("imageSourceUrl") or game["playUrl"])}. '
        f'{tx("Image belongs to its respective creator or publisher.", lang)}</p>'
        if game.get("imageUrl") else f'<p class="credit">{tx("No game preview is currently listed.", lang)}</p>'
    )
    og = (
        f'<meta property="og:type" content="website"><meta property="og:title" content="{esc(game["title"])} | GEMS">'
        f'<meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{absolute(game, lang)}">'
        '<meta name="twitter:card" content="summary_large_image">'
    )
    if https(game.get("imageUrl")):
        og += f'<meta property="og:image" content="{href(game["imageUrl"])}">'
    original = useful_description(game)
    original_html = ""
    if lang != "en" and original:
        original_html = f'<details class="original-description"><summary>{tx("Original description", lang)}</summary><p lang="en" dir="auto">{esc(original)}</p></details>'
    body = f"""<main class="wrap detail-main">
      <a class="back" href="../../#games">{tx('← Back to all games', lang)}</a>
      <h1 dir="auto">{esc(game['title'])}</h1><p class="detail-description">{esc(description)}</p>
      <div class="tags">{''.join(tag(tr(model, lang), 'model') for model in game['models'])}</div>
      <div class="detail-actions">{link(tr('▶ Play game', lang), game['playUrl'], 'btn primary')}
        {link(tr('⌘ Source code', lang), game.get('sourceUrl'), 'btn secondary')}
        {link(tr('Related repository', lang), game.get('repoUrl') if not game.get('sourceUrl') else None, 'btn secondary')}
        {link(tr('AI credit ↗', lang), game['evidenceUrl'], 'btn secondary')}
        <a href="index.md" class="btn secondary">{tx('Markdown (.md)', lang)}</a></div>
      {preview(game, cls='detail-image', lang=lang)}{credit}<dl>{rowhtml}</dl>
      {original_html}
      <p class="credit">{tx("GitHub counts refer to the linked repository, which may contain multiple games. Model claims are attributed to the cited sources, not independently benchmarked.", lang)}</p>
    </main>"""
    asset_prefix = "../../" if lang == "en" else "../../../"
    return page_shell(
        f'{game["title"]} — {tr("AI game", lang)} | GEMS',
        f'{description} {tr("AI model", lang)}: {models}. {tr("Play online and explore source information.", lang)}',
        absolute(game, lang), asset_prefix + css, body,
        extra_head=og + jsonld(game_schema(game, lang)), lang=lang, route=path(game),
        asset_prefix=asset_prefix, controls=controls,
    )


def directory_page(games, css, lang="en", controls=""):
    items = "".join(
        f'<li><a href="../{path(game)}" dir="auto">{esc(game["title"])}</a>'
        f'<span dir="auto">{tx(game["creator"], lang)} · {esc(", ".join(tr(model, lang) for model in game["models"]))}</span></li>'
        for game in sorted(games, key=lambda g: g["title"].casefold())
    )
    body = (
        f'<main class="wrap directory"><a class="back" href="../#games">{tx("← Back to gallery", lang)}</a>'
        f'<h1>{tx("All {n} AI games", lang, n=number(len(games), lang))}</h1>'
        f'<p>{tx("Complete, text-first catalog with links to individual game pages.", lang)}</p><ul>{items}</ul></main>'
    )
    asset_prefix = "../" if lang == "en" else "../../"
    return page_shell(
        tr("All AI games", lang) + " | GEMS", tr("Complete directory of playable AI-built games.", lang),
        locale_url(lang, "all/"), asset_prefix + css, body,
        extra_head=jsonld(collection_schema(games, url=locale_url(lang, "all/"), lang=lang)),
        home="../", lang=lang, route="all/", asset_prefix=asset_prefix, controls=controls,
    )


def showcase_page(groups, games, css, lang="en", controls=""):
    lookup = {g["id"]: g for g in games}
    sections = []
    for group in groups:
        cards = []
        for item in group["games"]:
            play = item.get("playUrl")
            game = lookup.get(key(play)) if https(play) else None
            title = esc(item["title"])
            if game:
                title = f'<a href="../{path(game)}">{title}</a>'
            links = [link(tr("View attribution", lang), item.get("evidenceUrl")), link(tr("Watch video", lang), item.get("videoUrl")), link(tr("Related repository", lang), item.get("repoUrl"))]
            if game:
                links.insert(0, link(tr("▶ Play game", lang), game["playUrl"]))
            else:
                links.insert(0, f'<span class="muted">{tx("No verified play link", lang)}</span>')
            cards.append(f'<article class="showcase-card"><h3 dir="auto">{title}</h3><p dir="auto">{esc(item["creator"])} · {tx(item.get("model", "Model unspecified"), lang)}</p><div class="showcase-links">{"".join(links)}</div></article>')
        sections.append(f'<section class="showcase-section"><h2>{link(group["title"], group["url"])}</h2><div class="showcase-grid">{"".join(cards)}</div></section>')
    body = f'<main class="wrap detail-main"><a class="back" href="../#games">{tx("← Back to gallery", lang)}</a><h1>{tx("Video showcases", lang)}</h1><p>{tx("Games and prototypes from curated videos. Some were not publicly released; only verified play links enter the playable catalog.", lang)}</p><a class="btn secondary" href="index.md">{tx("Markdown (.md)", lang)}</a>{"".join(sections)}</main>'
    prefix = "../" if lang == "en" else "../../"
    return page_shell(tr("Video showcases", lang) + " | GEMS", tr("Games and prototypes from curated videos. Some were not publicly released; only verified play links enter the playable catalog.", lang), locale_url(lang, "showcase/"), prefix + css, body, home="../", lang=lang, route="showcase/", asset_prefix=prefix, controls=controls)
