import unittest

import helpers  # noqa: F401
from fetch_game import FetchError
from fetch_user import parse_user


class ParseUser(unittest.TestCase):
    def test_accepted_forms(self):
        for raw, expected in {
            "lichess:Someone": ("lichess", "Someone"),
            "chess.com:Someone": ("chesscom", "Someone"),
            "https://lichess.org/@/Someone": ("lichess", "Someone"),
            "https://lichess.org/@/Someone/perf/rapid": ("lichess", "Someone"),
            "www.chess.com/member/Someone": ("chesscom", "Someone"),
            "https://www.chess.com/member/Someone/games": ("chesscom", "Someone"),
            "https://www.chess.com/member/Someone/stats?x=1": ("chesscom", "Someone"),
            "https://www.chess.com/stats/live/rapid/Someone": ("chesscom", "Someone"),
            "https://www.chess.com/stats/live/rapid/Someone/0": ("chesscom", "Someone"),
            "https://www.chess.com/stats/daily/chess/Someone": ("chesscom", "Someone"),
            "https://www.chess.com/stats/overview/Someone": ("chesscom", "Someone"),
        }.items():
            with self.subTest(raw):
                self.assertEqual(parse_user(raw), expected)

    def test_refused_rather_than_guessed(self):
        for raw in ("Someone", "https://lichess.org/abcd1234", "https://example.com/member/Someone",
                    "https://www.chess.com/players/some-champion"):
            with self.subTest(raw), self.assertRaises(FetchError):
                parse_user(raw)


if __name__ == "__main__":
    unittest.main()
