"""Regression tests for static output, escaping, and delivery budgets."""
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from xml.etree import ElementTree

from build import (
    BROWSE_GZIP_BUDGET, HOME_GZIP_BUDGET, HOME_HTML_BUDGET, build,
)
from render import browse_record, card, filter_options, game_schema, jsonld, PAGE_SIZE
from common import ROOT, normalize


class TestBuild(unittest.TestCase):
    def sample(self, i=0, **overrides):
        return normalize({
            "title": f"Game {i}", "creator": "Creator",
            "playUrl": f"https://example.com/game/{i}",
            "evidenceUrl": "https://github.com/example/game",
            "models": ["Claude Opus 5.6"], "genre": "Puzzle",
            "stars": 0, "forks": 0,
            "imageUrl": "https://example.com/preview.png", **overrides,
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

    def test_build_and_seo_for_each_game(self):
        games = [self.sample(i) for i in range(35)]
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            source, output = parent / "source", parent / "dist"
            shutil.copytree(ROOT / "site", source)
            (source / "data/games.json").write_text(json.dumps({"games": games}))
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
            match = re.search(r'data-catalog="([^"]+)"', index)
            browse = json.loads((output / match.group(1)).read_text())
            self.assertEqual(len(browse["games"]), len(games))
            directory = (output / "all/index.html").read_text()
            for game in games:
                self.assertIn(game["slug"], directory)
                detail = output / "game" / game["slug"] / "index.html"
                self.assertTrue(detail.exists())
                self.assertIn("VideoGame", detail.read_text())
            self.assertEqual(len(ElementTree.parse(output / "sitemap.xml").getroot()), len(games) + 4)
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
