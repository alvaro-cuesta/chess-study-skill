import json
import unittest
from unittest import mock

from helpers import run
import lichess_analysis
from fetch_game import FetchError


class Wait(unittest.TestCase):
    def test_never_asks_for_the_same_url_twice(self):
        """Lichess's cache keeps each URL's answer for a day: asked again, it gives the one from
        before the analysis."""
        urls = []

        def get(url, **kw):
            urls.append(url)
            if url in urls[:-1]:
                raise AssertionError(f"cached: {url}")
            if "pgnInJson" in url:
                return json.dumps({"pgn": '[Site "https://lichess.org/abcd1234"]\n\n1. e4 *'})
            return '{"analysis": [1]}' if len(urls) > 3 else "{}"

        with mock.patch("lichess_analysis.time.sleep"), \
                mock.patch("fetch_game.http_get", get), \
                mock.patch("lichess_analysis.save_into", return_value="games/x"):
            lichess_analysis.refetch("abcd1234", "games")
            code, out, _ = run(lichess_analysis.main, "abcd1234", "--wait", 5, "--into", "games")
        self.assertEqual(code, 0)
        self.assertIn("saved games/x", out)

    def test_keeps_waiting_when_downloading_the_analysed_game_fails(self):
        with mock.patch("lichess_analysis.time.sleep"), \
                mock.patch("lichess_analysis.status", side_effect=[{}, {"analysis": [1]}, {"analysis": [1]}]), \
                mock.patch("lichess_analysis.refetch", side_effect=[FetchError("lost"), "games/x"]):
            code, out, _ = run(lichess_analysis.main, "abcd1234", "--wait", 5, "--into", "games")
        self.assertEqual(code, 0)
        self.assertIn("saved games/x", out)


if __name__ == "__main__":
    unittest.main()
