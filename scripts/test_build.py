"""Regression tests for static output, escaping, and delivery budgets."""
import json
import gzip
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from build import (
    BROWSE_GZIP_BUDGET, HOME_GZIP_BUDGET, HOME_HTML_BUDGET, build,
)
from render import browse_record, card, filter_options, game_schema, jsonld, PAGE_SIZE
from common import ROOT, normalize
from i18n import LANGUAGES, TRANSLATIONS, DESCRIPTIONS, localized_description, tr


class TestBuild(unittest.TestCase):
    def sample(self, i=0, **overrides):
        return normalize({
            "title": f"Game {i}", "creator": "Creator",
            "playUrl": f"https://example.com/game/{i}",
            "evidenceUrl": "https://github.com/example/game",
            "models": ["Claude Opus 5.6"], "genre": "Puzzle",
            "stars": 0, "forks": 0,
            "imageUrl": "https://example.com/preview.png", "tools": ["Three.js"], **overrides,
        })

    def test_escaping_and_url_safety(self):
        game = self.sample(title='<script>alert("XSS")</script>', imageUrl="javascript:alert(1)")
        output = card(game)
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;", output)
        self.assertNotIn("javascript:", output)
        self.assertNotIn("</script><script>", jsonld(game_schema(game)))

    def test_browse_compact_fields_and_counts(self):
        game = self.sample(description="Playable project credited in a catalog.")
        record = browse_record(game)
        self.assertNotIn("description", record)
        self.assertNotIn("evidenceUrl", record)
        self.assertEqual(record["stars"], 0)
        self.assertIn("Claude Opus 5.6 (2)", filter_options([game, game])["model"])

    def test_deferred_preview_and_accessible_fallback(self):
        output = card(self.sample())
        self.assertIn('data-src="https://example.com/preview.png"', output)
        self.assertIn('<noscript>', output)
        self.assertIn('width="640" height="400"', output)
        self.assertIn('aria-pressed="false"', output)

    def test_locale_dictionary_completeness(self):
        keys = set(TRANSLATIONS["fa"])
        for lang in ("fa", "ar", "es", "tr"):
            self.assertEqual(set(TRANSLATIONS[lang]), keys)
            self.assertTrue(all(TRANSLATIONS[lang].values()))
        for descriptions in DESCRIPTIONS.values():
            self.assertEqual(set(descriptions), {"fa", "ar", "es", "tr"})
        self.assertNotEqual(localized_description(self.sample(), "fa"), localized_description(self.sample(), "ar"))

    def test_build_and_seo_for_each_game(self):
        games = [self.sample(i) for i in range(35)]
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            source, output = parent / "source", parent / "dist"
            shutil.copytree(ROOT / "site", source)
            (source / "data/games.json").write_text(json.dumps({"games": games}))
            revision = "0123456789abcdef0123456789abcdef01234567"
            with patch("build.source_revision", return_value=revision):
                metrics = build(source, output)
            self.assertEqual(metrics["initial_cards"], PAGE_SIZE)
            self.assertLess(metrics["home_bytes"], HOME_HTML_BUDGET)
            self.assertLess(metrics["home_gzip_bytes"], HOME_GZIP_BUDGET)
            self.assertLess(metrics["browse_gzip_bytes"], BROWSE_GZIP_BUDGET)
            index = (output / "index.html").read_text()
            self.assertEqual(index.count('<article class="card"'), PAGE_SIZE)
            self.assertIn('href="all/"', index)
            self.assertIn("<!-- CARDS -->", (source / "index.html").read_text())
            self.assertNotIn("<!-- CARDS -->", index)
            self.assertIn("utm_source=gems", index)
            self.assertIn('type="module"', index)
            self.assertRegex(index, r'analytics\.[a-f0-9]{12}\.js')
            analytics_assets = list(output.glob("analytics.*.js"))
            self.assertEqual(len(analytics_assets), 1)
            self.assertIn("https://eye-api.meetarash.ir", analytics_assets[0].read_text())
            self.assertIn("1a55617bed6adefa6a042d8fdda5bb6a", analytics_assets[0].read_text())
            self.assertIn("ed046c715a904dd191c49fa5e28bc724", analytics_assets[0].read_text())
            for page in output.rglob("index.html"):
                html = page.read_text()
                self.assertIn(f"/commit/{revision}", html, str(page))
                self.assertIn("<code>01234567</code>", html, str(page))
                self.assertNotIn("<!-- REVISION -->", html, str(page))
                script = re.search(r'src="([^"]*analytics\.[a-f0-9]{12}\.js)"', html)
                self.assertIsNotNone(script, str(page))
                self.assertEqual((page.parent / script.group(1)).resolve(), analytics_assets[0].resolve())
            self.assertIn('<select id="technology" multiple', index)
            self.assertIn('<select id="company" multiple', index)
            self.assertIn('<select id="language-select"', index)
            self.assertNotIn('data-multi=', index)
            self.assertIn('value="Three.js"', index)
            vendor = list((output / "js").glob("select2-vendor.*.js"))
            self.assertEqual(len(vendor), 1)
            self.assertLess(len(gzip.compress(vendor[0].read_bytes())), 55_000)
            self.assertIn(b"Select2 4.0.13", vendor[0].read_bytes())
            self.assertIn(b"jQuery v3.7.1", vendor[0].read_bytes())
            self.assertTrue((output / "vendor/SELECT2-LICENSE.md").exists())
            self.assertTrue((output / "vendor/JQUERY-LICENSE.txt").exists())
            match = re.search(r'data-catalog="([^"]+)"', index)
            browse = json.loads((output / match.group(1)).read_text())
            self.assertEqual(len(browse["games"]), len(games))
            directory = (output / "all/index.html").read_text()
            for game in games:
                self.assertIn(game["slug"], directory)
                detail = output / "game" / game["slug"] / "index.html"
                self.assertTrue(detail.exists())
                self.assertIn("VideoGame", detail.read_text())
            self.assertEqual(len(ElementTree.parse(output / "sitemap.xml").getroot()), (len(games) + 3) * len(LANGUAGES) + 3)
            for lang, (_, direction) in LANGUAGES.items():
                root = output if lang == "en" else output / lang
                localized = (root / "index.html").read_text()
                self.assertIn(f'<html lang="{lang}" dir="{direction}"', localized)
                self.assertNotIn('class="hero"', localized)
                self.assertEqual(localized.count('class="card featured-card"'), 5)
                self.assertEqual(localized.count('<article class="card"'), PAGE_SIZE)
                self.assertEqual(localized.count('rel="alternate" hreflang='), 6)
                self.assertEqual('as="font"' in localized, direction == "rtl")
                browse_path = re.search(r'data-catalog="([^"]+)"', localized).group(1)
                self.assertEqual(len(json.loads((root / browse_path).read_text())["games"]), len(games))
                detail = (root / "game" / games[0]["slug"] / "index.html").read_text()
                self.assertIn(f'lang="{lang}" dir="{direction}"', detail)
                if lang != "en":
                    self.assertIn(tr("Playable {genre} game built with AI.", lang, genre=tr("Puzzle", lang)), detail)
                self.assertTrue((root / "all/index.html").exists())
                self.assertTrue((root / "showcase/index.html").exists())
                self.assertTrue((root / "showcase/index.md").exists())
                self.assertTrue((root / "catalog.md").exists())
                self.assertIn('href="index.md"', detail)
                self.assertIn('data-language-picker', detail)
                self.assertRegex(detail, r'js/controls\.[a-f0-9]{12}\.mjs')
                self.assertIn("https://threejs.org/", detail)
                self.assertIn(games[0]["playUrl"], (root / "game" / games[0]["slug"] / "index.md").read_text())
                self.assertLess(metrics["locales"][lang]["gzip"], HOME_GZIP_BUDGET)
            self.assertTrue((output / "fonts/Vazirmatn.woff2").exists())
            self.assertTrue((output / "fonts/OFL.txt").exists())
            self.assertEqual(ElementTree.parse(output / "feed.xml").getroot().tag, "rss")
            self.assertIn(games[0]["title"], (output / "llms-full.txt").read_text())
            # All module references point at hashed, existing production files.
            assets = list(output.glob("app.*.js"))
            self.assertEqual(len(assets), 1)
            self.assertFalse((output / "app.js").exists())
            for name in re.findall(r"from './js/([^']+)'", assets[0].read_text()):
                self.assertTrue((output / "js" / name).is_file())


if __name__ == "__main__":
    unittest.main()
