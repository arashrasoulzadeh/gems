"""Static locale routing, translated text, hreflang, and display metadata."""
import html
import json
import re
from pathlib import Path

from common import ROOT

BASE = "https://meetarash.ir/gems/"
LANGUAGES = {
    "en": ("English", "ltr"),
    "fa": ("فارسی", "rtl"),
    "ar": ("العربية", "rtl"),
    "es": ("Español", "ltr"),
    "tr": ("Türkçe", "ltr"),
}
TRANSLATIONS = json.loads((ROOT / "site/locales.json").read_text(encoding="utf-8"))
DESCRIPTIONS = json.loads((ROOT / "site/descriptions.json").read_text(encoding="utf-8"))
DIGITS = {
    "fa": str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬"),
    "ar": str.maketrans("0123456789,", "٠١٢٣٤٥٦٧٨٩٬"),
}


def tr(text, lang="en", **values):
    result = TRANSLATIONS.get(lang, {}).get(text, text)
    for key, value in values.items():
        result = result.replace("{" + key + "}", str(value))
    return result


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def tx(text, lang="en", **values):
    """Translate and HTML-escape localized static text."""
    return esc(tr(text, lang, **values))


def number(value, lang="en"):
    text = f"{value:,}"
    if lang in DIGITS:
        return text.translate(DIGITS[lang])
    if lang in ("es", "tr"):
        return text.replace(",", ".")
    return text


def locale_prefix(lang):
    return "" if lang == "en" else lang + "/"


def locale_url(lang, route=""):
    return BASE + locale_prefix(lang) + route


def hreflang(route=""):
    return "".join(
        f'<link rel="alternate" hreflang="{lang}" href="{locale_url(lang, route)}">'
        for lang in LANGUAGES
    ) + f'<link rel="alternate" hreflang="x-default" href="{locale_url("en", route)}">'


def language_menu(lang, route=""):
    choices = "".join(
        f'<option value="{locale_url(code, route)}" lang="{code}" dir="{direction}"'
        f'{" selected" if code == lang else ""}>{esc(name)}</option>'
        for code, (name, direction) in LANGUAGES.items()
    )
    links = "".join(
        f'<a href="{locale_url(code, route)}" lang="{code}" dir="{direction}">{esc(name)}</a> '
        for code, (name, direction) in LANGUAGES.items()
    )
    return (
        f'<div class="language-menu"><select id="language-select" aria-label="{tx("Language", lang)}" '
        f'data-language-picker>{choices}</select>'
        f'<noscript><div class="language-fallback">{links}</div></noscript></div>'
    )


def font_preload(lang, asset_prefix=""):
    if LANGUAGES[lang][1] != "rtl":
        return ""
    return f'<link rel="preload" href="{asset_prefix}fonts/Vazirmatn.woff2" as="font" type="font/woff2" crossorigin>'


def runtime_dictionary(lang):
    if lang == "en":
        return ""
    # Include only dynamic keys, plus labels for model/genre and card metadata.
    keys = (
        "♡ Saved", "☰ List", "▦ Grid", "{shown} of {total} games",
        "Load more games ({n} remaining)", "{n} active",
        "Could not load the full catalog. Try again or browse the complete directory.",
        "Link copied.", "Copy the URL from your address bar.", "Please use valid HTTPS links.",
        "Enter at least one credited model.", "Remove from saved games: {title}",
        "Add to saved games: {title}", "{title} preview", "Preview", "No preview",
        "Other", "Action", "Adventure", "Simulation", "Strategy", "Racing", "RPG",
        "Puzzle", "Sports", "Arcade", "Model unspecified", "Unknown creator",
        "Repository stars and forks (not game ratings)", "▶ Play", "⌘ Source", "Details",
        "No matching saved games. Tap a heart to save a game.",
        "No matching games. Try clearing filters.", "Claude (version unspecified)",
        "Gemini (version unspecified)", "GPT (version unspecified)",
    )
    values = {key: tr(key, lang) for key in keys}
    safe = json.dumps(values, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/json" id="locale-data">{safe}</script>'


def localize_template(template, lang):
    """Translate static text and accessibility attributes before inserting game data."""
    if lang == "en":
        return template

    def translate_text(match):
        raw = match.group(1)
        text = re.sub(r"\s+", " ", html.unescape(raw)).strip()
        translated = tr(text, lang)
        # Star/fork thresholds remain canonical option values; labels are localized.
        metric = re.fullmatch(r"([\d,]+)\+ (stars|forks)", text)
        if metric:
            translated = tr("{n}+ " + metric.group(2), lang, n=number(int(metric.group(1).replace(",", "")), lang))
        if translated == text:
            return match.group(0)
        lead = raw[: len(raw) - len(raw.lstrip())]
        tail = raw[len(raw.rstrip()):]
        return ">" + lead + esc(translated) + tail + "<"

    def translate_attribute(match):
        attr, raw = match.groups()
        return attr + '="' + tx(html.unescape(raw), lang) + '"'

    template = re.sub(r">([^<>]+)<", translate_text, template)
    return re.sub(r'(aria-label|placeholder|content|title)="([^"]*)"', translate_attribute, template)


def localized_description(game, lang="en", *, card=False):
    """Use translated editorial summaries, or a faithful localized factual fallback."""
    original = game.get("description") or ""
    useful = bool(original and not original.startswith("Playable "))
    if lang == "en":
        return original if useful or not card else ""
    translation = DESCRIPTIONS.get(game.get("slug"), {}).get(lang)
    if translation:
        return translation
    # A generic summary remains available for future imports, without inventing gameplay.
    if card and not useful:
        return ""
    return tr("Playable {genre} game built with AI.", lang, genre=tr(game.get("genre", "Other"), lang))
