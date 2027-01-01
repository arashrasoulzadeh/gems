"""Build GEMS into a fresh, immutable static Pages artifact."""
import argparse
import datetime as dt
from email.utils import format_datetime
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
from xml.etree import ElementTree as ET

from render import (
    BASE, PAGE_SIZE, absolute, browse_record, card, collection_schema, detail_page,
    directory_page, showcase_page, esc, filter_options, href, jsonld, path,
)
from common import ROOT, https
from markdown_export import game_markdown, showcase_markdown
from i18n import (LANGUAGES, font_preload, hreflang, language_menu, locale_prefix, locale_url, localize_template, number, runtime_dictionary, tr, tx)

# Budgets are uncompressed/gzip sizes, not simulated Lighthouse scores.
HOME_HTML_BUDGET = 85_000
HOME_GZIP_BUDGET = 20_000
BROWSE_GZIP_BUDGET = 100_000


def source_revision():
    """Identify the exact checked-out source used for this artifact."""
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = os.environ.get("GITHUB_SHA", "")
    return revision if re.fullmatch(r"[a-f0-9]{40}", revision) else ""


def revision_link(revision):
    if not revision:
        return ""
    return (
        f'<a class="build-revision" dir="ltr" title="{revision}" '
        f'href="https://github.com/arashrasoulzadeh/gems/commit/{revision}">'
        f'Commit <code>{revision[:8]}</code></a>'
    )


def finalize_page(html, analytics, revision):
    return html.replace("<!-- REVISION -->", revision_link(revision)).replace(
        'analytics.js"', f'{analytics}"'
    )


def fingerprint(directory, filename, content):
    source = Path(filename)
    name = f"{source.stem}.{hashlib.sha256(content).hexdigest()[:12]}{source.suffix}"
    (directory / name).write_bytes(content)
    return name


def build_assets(root):
    """Fingerprint the ES module dependency graph from leaves to entry point."""
    js_dir = root / "js"
    catalog = fingerprint(js_dir, "catalog.mjs", (js_dir / "catalog.mjs").read_bytes())
    i18n = fingerprint(js_dir, "i18n.mjs", (js_dir / "i18n.mjs").read_bytes())
    view_source = (js_dir / "view.mjs").read_text().replace("./catalog.mjs", "./" + catalog).replace("./i18n.mjs", "./" + i18n)
    view = fingerprint(js_dir, "view.mjs", view_source.encode())
    vendor_dir = root / "vendor"
    vendor_source = (vendor_dir / "jquery.slim.min.js").read_bytes() + b"\n;\n" + (vendor_dir / "select2.min.js").read_bytes()
    if len(gzip.compress(vendor_source)) > 55_000:
        raise ValueError("Select2 dependency bundle exceeds 55 KB gzip budget")
    vendor = fingerprint(js_dir, "select2-vendor.js", vendor_source)
    control_source = (js_dir / "controls.mjs").read_text().replace("./select2-vendor.js", "./" + vendor)
    controls = fingerprint(js_dir, "controls.mjs", control_source.encode())
    app_source = (root / "app.js").read_text()
    app_source = app_source.replace("./js/catalog.mjs", "./js/" + catalog)
    app_source = app_source.replace("./js/view.mjs", "./js/" + view)
    app_source = app_source.replace("./js/i18n.mjs", "./js/" + i18n)
    app_source = app_source.replace("./js/controls.mjs", "./js/" + controls)
    app = fingerprint(root, "app.js", app_source.encode())
    analytics = fingerprint(root, "analytics.js", (root / "analytics.js").read_bytes())
    css_source = (vendor_dir / "select2.min.css").read_text() + "\n" + (root / "style.css").read_text()
    # Source is formatted; remove only indentation and line breaks in the artifact.
    css = fingerprint(root, "style.css", "".join(line.strip() for line in css_source.splitlines()).encode())
    # Production only needs immutable, versioned assets.
    for original in (root / "app.js", root / "analytics.js", root / "style.css", js_dir / "catalog.mjs", js_dir / "view.mjs", js_dir / "i18n.mjs", js_dir / "controls.mjs", vendor_dir / "jquery.slim.min.js", vendor_dir / "select2.min.js", vendor_dir / "select2.min.css"):
        original.unlink()
    return app, css, "js/" + controls, analytics


def recommend_key(game):
    return (
        not game.get("featured"), not game.get("imageUrl"), -game.get("stars", -1),
        # ISO timestamps sort naturally; invert characters to rank recent additions first.
        tuple(-ord(c) for c in game.get("addedAt", "")), game["title"].casefold(), game["id"],
    )


def featured_key(game):
    import math
    score = (8 * math.log1p(max(0, game.get("stars") or 0))
             + 3 * math.log1p(max(0, game.get("forks") or 0))
             + 3 * min(5, len(set(game.get("technologies") or [])))
             + 5 * bool(game.get("engine") or game.get("tools"))
             + 8 * bool(game.get("imageUrl"))
             + 5 * bool(game.get("sourceUrl"))
             + 4 * bool(game.get("featured")))
    return (-score, game["id"])


def select_featured(games, limit=5):
    """Prefer media-rich games while diversifying genres and creators."""
    ranked = sorted(games, key=featured_key)
    selected, genres, creators = [], {}, {}
    while ranked and len(selected) < limit:
        def adjusted(game):
            score, ident = featured_key(game)
            genre = game.get("genre") or ""
            creator = (game.get("creator") or "").casefold()
            return (score + 7 * genres.get(genre, 0)
                    + 12 * creators.get(creator, 0)
                    + 18 * (not game.get("imageUrl")), ident)
        game = min(ranked, key=adjusted)
        ranked.remove(game)
        selected.append(game)
        genre = game.get("genre") or ""
        creator = (game.get("creator") or "").casefold()
        genres[genre] = genres.get(genre, 0) + 1
        creators[creator] = creators.get(creator, 0) + 1
    return selected


def browse_index(root, games, lang="en"):
    content = json.dumps(
        {"games": [browse_record(game, lang) for game in games]},
        ensure_ascii=False, separators=(",", ":"),
    ).encode()
    size = len(gzip.compress(content))
    if size > BROWSE_GZIP_BUDGET:
        raise ValueError(f"Browsing data exceeds gzip budget: {size:,} bytes")
    name = fingerprint(root / "data", "browse.json", content)
    return "data/" + name, size


def build_home(root, template, data, games, app, css, browse, analytics, lang="en", optimized=None, revision=""):
    first = games[:PAGE_SIZE]
    featured = select_featured(games)
    optimized = optimized or {}
    featured = [dict(game, imageUrl=optimized.get(game["id"], game.get("imageUrl"))) for game in featured]
    if featured and https(featured[0].get("imageUrl")):
        featured_image = featured[0]["imageUrl"]
    else:
        featured_image = None
    prefix = "" if lang == "en" else "../"
    canonical = locale_url(lang)
    seo = jsonld(collection_schema(first, total=len(games), url=canonical, lang=lang))
    image = next((game["imageUrl"] for game in games if https(game.get("imageUrl"))), None)
    if image:
        seo += f'<meta property="og:image" content="{href(image)}">'
    if featured_image:
        seo += f'<link rel="preload" as="image" href="{href(featured_image)}" fetchpriority="high" referrerpolicy="no-referrer">'
    updated = data.get("updatedAt")
    updated = updated.replace("T", " ").replace("Z", " UTC") if updated else tr("Not yet refreshed", lang)
    values = {
        "SEO": seo, "HREFLANG": hreflang(), "FONT": font_preload(lang, prefix),
        "LANGUAGE_MENU": language_menu(lang), "LOCALE_DATA": runtime_dictionary(lang),
        "TOTAL": number(len(games), lang),
        "SOURCES": number(sum(bool(game.get("sourceUrl")) for game in games), lang),
        "MODELS": number(len({model for game in games for model in game["models"]}), lang),
        "IMAGES": number(sum(bool(game.get("imageUrl")) for game in games), lang),
        "UPDATED": esc(updated),
        "COUNT": tx("{shown} of {total} games", lang, shown=number(len(games), lang), total=number(len(games), lang)),
        "CARDS": "".join(card(game, lang) for game in first),
        "FEATURED": "".join(card(game, lang, featured=True, priority=(i == 0)).replace('<article class="card"', '<article class="card featured-card"' + (' hidden' if i else ''), 1) for i, game in enumerate(featured)),
        "BROWSE_URL": prefix + browse,
        "MORE_HIDDEN": " hidden" if len(games) <= PAGE_SIZE else "",
        **{"OPT:" + key: value for key, value in filter_options(games, lang).items()},
    }
    text = localize_template(template, lang)
    text = text.replace('<html lang="en" dir="ltr"', f'<html lang="{lang}" dir="{LANGUAGES[lang][1]}"')
    text = text.replace('href="' + BASE + '"', 'href="' + canonical + '"').replace('content="' + BASE + '"', 'content="' + canonical + '"')
    for resource in ("data/games.json", "llms.txt", "llms-full.txt", "sitemap.xml", "feed.xml"):
        text = text.replace('href="' + resource + '"', 'href="' + prefix + resource + '"')
    for key, value in values.items():
        text = text.replace("<!-- " + key + " -->", value)
    text = text.replace('"app.js"', '"' + prefix + app + '"').replace('"style.css"', '"' + prefix + css + '"').replace('"analytics.js"', '"' + prefix + analytics + '"')
    text = text.replace("<!-- REVISION -->", revision_link(revision))
    content = text.encode()
    compressed = len(gzip.compress(content))
    if len(content) > HOME_HTML_BUDGET or compressed > HOME_GZIP_BUDGET:
        raise ValueError(f"Homepage {lang} exceeds budget: {len(content):,} bytes / {compressed:,} gzip")
    index = root / locale_prefix(lang) / "index.html"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_bytes(content)
    return len(content), compressed


def build_indexes(root, games):
    routes = ["", "all/", "showcase/"] + [path(game) for game in games]
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    xhtml = "http://www.w3.org/1999/xhtml"
    ET.register_namespace("", namespace)
    ET.register_namespace("xhtml", xhtml)
    sitemap = ET.Element(f"{{{namespace}}}urlset")
    for route in routes:
        for lang in LANGUAGES:
            entry = ET.SubElement(sitemap, f"{{{namespace}}}url")
            ET.SubElement(entry, f"{{{namespace}}}loc").text = locale_url(lang, route)
            for alternate in LANGUAGES:
                ET.SubElement(entry, f"{{{xhtml}}}link", rel="alternate", hreflang=alternate, href=locale_url(alternate, route))
            ET.SubElement(entry, f"{{{xhtml}}}link", rel="alternate", hreflang="x-default", href=locale_url("en", route))
    for resource in ("llms.txt", "llms-full.txt", "catalog.md"):
        ET.SubElement(ET.SubElement(sitemap, f"{{{namespace}}}url"), f"{{{namespace}}}loc").text = BASE + resource
    ET.ElementTree(sitemap).write(root / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    (root / "robots.txt").write_text(f"User-agent: *\nAllow: /gems/\nSitemap: {BASE}sitemap.xml\n")

    lines = [
        "# GEMS — AI games", "",
        f"> {len(games)} playable games credited to AI development. Refreshed daily.", "",
        f"- [Full catalog in Markdown]({BASE}catalog.md)",
        f"- [Video showcases]({BASE}showcase/)",
        f"- [Full AI index]({BASE}llms-full.txt)",
        f"- [Machine-readable JSON]({BASE}data/games.json)",
        f"- [Complete HTML directory]({BASE}all/)",
        f"- [Sitemap]({BASE}sitemap.xml)", f"- [Feed]({BASE}feed.xml)", "",
        "## Interpretation",
        "Source and model claims link to attribution. GitHub counts describe repositories, not gameplay. Missing values are unknown.",
    ]
    (root / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    full = lines + ["", "## Games"]
    for game in games:
        full += [
            "", f'### {game["title"]}', f"- Game page: {absolute(game)}",
            f"- Markdown: {absolute(game)}index.md",
            f'- Play: {game["playUrl"]}', f'- Creator: {game["creator"]}',
            f'- AI model: {", ".join(game["models"]) or "Unspecified"}',
            f'- Genre: {game.get("subgenre") or game["genre"]}',
            f'- Attribution: {game["evidenceUrl"]}',
        ]
        for field, label in (
            ("sourceUrl", "Source"), ("repoUrl", "Repository"), ("stars", "GitHub stars"),
            ("forks", "GitHub forks"), ("engine", "Engine"), ("imageUrl", "Preview"), ("technologyEvidenceUrl", "Technology detection evidence"),
        ):
            if field in game:
                full.append(f"- {label}: {game[field]}")
        if game.get("technologies"):
            full.append("- Technologies: " + ", ".join(game["technologies"]))
    (root / "llms-full.txt").write_text("\n".join(full) + "\n", encoding="utf-8")

    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    for key, value in (("title", "GEMS AI Games"), ("link", BASE), ("description", "Latest AI-built games")):
        ET.SubElement(channel, key).text = value
    for game in sorted(games, key=lambda g: g.get("addedAt", ""), reverse=True)[:100]:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = game["title"]
        ET.SubElement(item, "link").text = absolute(game)
        ET.SubElement(item, "guid", isPermaLink="true").text = absolute(game)
        ET.SubElement(item, "description").text = game.get("description") or ""
        try:
            date = format_datetime(dt.datetime.fromisoformat(game["addedAt"].replace("Z", "+00:00")))
            ET.SubElement(item, "pubDate").text = date
        except (ValueError, KeyError):
            pass
    ET.ElementTree(rss).write(root / "feed.xml", encoding="utf-8", xml_declaration=True)


def optimize_featured(root, games):
    """Bound remote downloads and publish small same-origin WebP previews."""
    from concurrent.futures import ThreadPoolExecutor
    from io import BytesIO
    from urllib.request import Request, urlopen
    from PIL import Image, ImageOps
    media = root / "media"
    media.mkdir(exist_ok=True)
    def convert(game):
        url = game.get("imageUrl")
        if not https(url):
            return None
        try:
            with urlopen(Request(url, headers={"User-Agent": "GEMS preview optimizer"}), timeout=8) as response:
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                return None
            with Image.open(BytesIO(raw)) as original:
                if original.width * original.height > 25_000_000:
                    return None
                image = ImageOps.exif_transpose(original).convert("RGB")
                image.thumbnail((960, 600))
                out = BytesIO()
                image.save(out, format="WEBP", quality=72, method=4)
            content = out.getvalue()
            name = hashlib.sha256(content).hexdigest()[:20] + ".webp"
            (media / name).write_bytes(content)
            return game["id"], BASE + "media/" + name
        except Exception as error:
            print("Preview optimization skipped:", game["id"], type(error).__name__)
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(item for item in pool.map(convert, select_featured(games)) if item)


def build(source, output, optimize_media=False):
    """Never modify the checked-in templates or data."""
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output or source in output.parents or output in source.parents:
        raise ValueError("Build output must be separate from the source directory")
    if output.exists():
        shutil.rmtree(output)
    shutil.copytree(source, output)
    data = json.loads((output / "data/games.json").read_text())
    games = sorted(data["games"], key=recommend_key)
    if len({game["slug"] for game in games}) != len(games):
        raise ValueError("Duplicate game slugs")
    for game in games:
        if not game["slug"] or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in game["slug"]):
            raise ValueError("Invalid game slug")
    template = (output / "index.html").read_text()
    video_file = output / "data/video-picks.json"
    groups = json.loads(video_file.read_text()) if video_file.exists() else []
    revision = source_revision()
    app, css, controls, analytics = build_assets(output)
    optimized = optimize_featured(output, games) if optimize_media else {}
    locale_sizes = {}
    for lang in LANGUAGES:
        browse, browse_size = browse_index(output, games, lang)
        language_root = output / locale_prefix(lang)
        markdowns = []
        for game in games:
            destination = language_root / path(game)
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "index.html").write_text(finalize_page(detail_page(game, css, lang, controls), analytics, revision), encoding="utf-8")
            markdown = game_markdown(game, lang)
            (destination / "index.md").write_text(markdown, encoding="utf-8")
            markdowns.append(markdown)
        (language_root / "catalog.md").write_text("# GEMS — " + tr("All AI games", lang) + "\n\n" + "\n---\n\n".join(markdowns), encoding="utf-8")
        showcase = language_root / "showcase"
        showcase.mkdir(parents=True, exist_ok=True)
        (showcase / "index.html").write_text(finalize_page(showcase_page(groups, games, css, lang, controls), analytics, revision), encoding="utf-8")
        (showcase / "index.md").write_text(showcase_markdown(groups, lang), encoding="utf-8")
        directory = language_root / "all"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "index.html").write_text(finalize_page(directory_page(games, css, lang, controls), analytics, revision), encoding="utf-8")
        raw, zipped = build_home(output, template, data, games, app, css, browse, analytics, lang, optimized, revision)
        locale_sizes[lang] = {"html": raw, "gzip": zipped, "browse_gzip": browse_size}
    # Localization source files are not needed at runtime.
    for filename in ("locales.json", "descriptions.json"):
        (output / filename).unlink(missing_ok=True)
    # Machine-readable public JSON keeps every field but omits formatting whitespace.
    (output / "data/games.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    build_indexes(output, games)
    metrics = {
        "games": len(games), "initial_cards": min(PAGE_SIZE, len(games)),
        "home_bytes": locale_sizes["en"]["html"], "home_gzip_bytes": locale_sizes["en"]["gzip"],
        "browse_gzip_bytes": locale_sizes["en"]["browse_gzip"], "locales": locale_sizes,
    }
    print("Build budgets:", json.dumps(metrics))
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--optimize-media", action="store_true")
    args = parser.parse_args()
    build(ROOT / "site", args.output, optimize_media=args.optimize_media)
