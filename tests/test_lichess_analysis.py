import unittest
from unittest import mock

from helpers import run
import lichess_analysis
from fetch_game import FetchError


class Wait(unittest.TestCase):
    def test_keeps_waiting_when_downloading_the_analysed_game_fails(self):
        with mock.patch("lichess_analysis.time.sleep"), \
                mock.patch("lichess_analysis.status", side_effect=[{}, {"analysis": [1]}, {"analysis": [1]}]), \
                mock.patch("lichess_analysis.refetch", side_effect=[FetchError("lost"), "games/x"]):
            code, out, _ = run(lichess_analysis.main, "abcd1234", "--wait", 5, "--into", "games")
        self.assertEqual(code, 0)
        self.assertIn("saved games/x", out)


if __name__ == "__main__":
    unittest.main()
