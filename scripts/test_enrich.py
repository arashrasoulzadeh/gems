"""Pure metadata and security regression tests (no real network access)."""
import unittest
from unittest.mock import patch
import socket

from common import normalize
from enrich import Preview, public_url, repo_name, refresh_cache, project_repository_candidate
from technology import game_technologies
from update import frontier_data, merge


class TestMetadata(unittest.TestCase):
    def game(self, **fields):
        return {
            "title": "Example", "playUrl": "https://owner.github.io/game/",
            "evidenceUrl": "https://example.org/post", "models": ["GPT-6 Astra"], **fields,
        }

    def test_repo_identification_preserves_source_subpaths(self):
        self.assertEqual(repo_name(self.game(sourceUrl="https://github.com/creator/arcade/tree/main/game")), "creator/arcade")
        self.assertEqual(repo_name(self.game()), "owner/game")
        self.assertEqual(repo_name(self.game(playUrl="https://owner.github.io/")), "owner/owner.github.io")
        self.assertIsNone(repo_name(self.game(playUrl="https://example.org/game")))

    def test_preview_parser_prefers_first_og_image(self):
        parser = Preview()
        parser.feed('<meta name="twitter:image" content="/twitter.png"><meta property="og:image" content="/first.png"><meta property="og:image" content="/second.png">')
        self.assertEqual(parser.image, "/first.png")
        self.assertEqual(parser.twitter, "/twitter.png")

    def test_game_page_discovery(self):
        parser = Preview()
        parser.feed("""<meta property="og:image" content="/share.webp"><script src="https://cdn.example/three.js"></script>
        <script>const r = new THREE.WebGLRenderer(); canvas.getContext('webgl2');</script>
        <a href="https://github.com/creator/game">View source code</a>
        <a href="https://github.com/mrdoob/three.js">Library docs</a>""")
        with patch("enrich.public_url", return_value=True):
            result = parser.metadata("https://example.com/game", "https://example.com/game")
        self.assertEqual(result["imageUrl"], "https://example.com/share.webp")
        self.assertEqual(result["repoCandidate"], "https://github.com/creator/game")
        self.assertTrue(result["sourceExplicit"])
        self.assertIn("Three.js", result["detectedTechnologies"])
        self.assertIn("WebGL", result["detectedTechnologies"])
        self.assertIn("JavaScript", result["detectedTechnologies"])
        self.assertIn("Three.js", game_technologies(self.game(engine="Three.js / WebGPU")))

    def test_rejects_helper_repositories(self):
        self.assertFalse(project_repository_candidate("https://github.com/owner/game-bot"))
        self.assertFalse(project_repository_candidate("https://github.com/owner/game-tas"))
        self.assertTrue(project_repository_candidate("https://github.com/owner/game"))
        parser = Preview()
        parser.feed('<a href="https://github.com/owner/game-bot">GitHub</a>')
        self.assertNotIn("repoCandidate", parser.metadata("https://example.com/", "https://example.com/"))

    def test_ambiguous_github_links_are_not_source_claims(self):
        parser = Preview()
        parser.feed('<a href="https://github.com/a/one">GitHub</a><a href="https://github.com/b/two">GitHub</a>')
        self.assertNotIn("repoCandidate", parser.metadata("https://example.com/", "https://example.com/"))

    def test_public_url_rejects_private_dns_and_invalid_inputs(self):
        def records(*ips):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips]
        for ip in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.1.1"):
            with patch("enrich.socket.getaddrinfo", return_value=records(ip)):
                self.assertFalse(public_url("https://example.com"))
        with patch("enrich.socket.getaddrinfo", return_value=records("8.8.8.8")):
            self.assertTrue(public_url("https://example.com"))
            self.assertFalse(public_url("https://example.com:8080"))
            self.assertFalse(public_url("http://example.com"))
        with patch("enrich.socket.getaddrinfo", return_value=[]):
            self.assertFalse(public_url("https://example.com"))

    def test_cache_keeps_last_known_stats_on_network_failure(self):
        cache = {"owner/game": {"value": {"stars": 9, "forks": 0}}}
        refresh_cache(cache, ["owner/game"], lambda _: {}, workers=1)
        self.assertEqual(cache["owner/game"]["value"], {"stars": 9, "forks": 0})
        self.assertIn("checkedAt", cache["owner/game"])

    def test_stable_slug_and_unknown_license(self):
        old = normalize(self.game(license="NOASSERTION"))
        changed = normalize(self.game(title="New title", slug=old["slug"]))
        self.assertEqual(old["slug"], changed["slug"])
        self.assertNotIn("license", old)

    def test_shared_repository_distinct_games_and_credit_precedence(self):
        a = self.game(title="Manual", sourceUrl="https://github.com/owner/arcade")
        b = self.game(title="Second", playUrl="https://owner.github.io/game2/", sourceUrl=a["sourceUrl"])
        merged = merge([a], [self.game(title="Other", stars=8), b], [])
        self.assertEqual(len(merged), 2)
        first = next(g for g in merged if g["title"] == "Manual")
        self.assertEqual(first["stars"], 8)

    def test_frontier_excludes_film_demo_and_unplayable(self):
        raw = """
- id: game-one
  title: Game one
  tier: play
  model: gpt-6-astra
  play_url: https://example.org/game
  creator_name: Maker
  genre: Puzzle
- id: demo-one
  title: Demo
  tier: play
  kind: demo
  model: gpt-6-astra
  play_url: https://example.org/demo
- id: film-one
  title: Film
  tier: play
  kind: film
  model: gpt-6-astra
  play_url: https://example.org/film
"""
        results = frontier_data(raw, "browser: {puzzles: {genres: [Puzzle]}}", {"media/game-one/preview.webp"}, {})
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["genre"], "Puzzle")
        self.assertTrue(results[0]["imageUrl"].endswith("game-one/preview.webp"))


if __name__ == "__main__":
    unittest.main()
