import io
import json
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from helpers import TempDirTest, run
import chess
import explorer


def move(uci, san, n):
    return {"uci": uci, "san": san, "white": n, "draws": 0, "black": 0, "averageRating": 2500}


class Explorer(TempDirTest):
    def run_with(self, answers, *args, **env):
        self.asked = []

        def api(url, token=None):
            self.asked.append((url, token))
            return answers[min(len(self.asked), len(answers)) - 1]

        with mock.patch("explorer.http_get_json", api), mock.patch("explorer.time.sleep"), \
                mock.patch.dict("os.environ", env):
            return run(explorer.main, *args)

    def test_where_a_game_left_the_book(self):
        Path("g.pgn").write_text('[FEN "r3k3/8/8/8/8/8/8/4K3 b q - 0 1"]\n[SetUp "1"]\n\n1... O-O-O 2. Ke2 *')
        code, out, _ = self.run_with([
            {"white": 9, "draws": 0, "black": 0, "moves": [move("e8a8", "O-O-O", 9)]},
            {"white": 9, "draws": 0, "black": 0, "moves": [move("e1f2", "Kf2", 6), move("e1e2", "Ke2", 2)]}],
            "g.pgn", "--deviation", "--min-games", 3)
        self.assertEqual(code, 0)
        self.assertIn("Last book move: 1... O-O-O [1b] (9 games", out)  # castling, written e8a8 there
        self.assertIn("Left the book with 2. Ke2 [2w]: 2 game(s) in 9", out)
        self.assertNotIn("without naming the move", out)

    def test_games_with_a_move_the_database_does_not_name(self):
        Path("g.pgn").write_text("1. a4 *")
        _, out, _ = self.run_with([{"white": 10, "draws": 0, "black": 0, "moves": [move("e2e4", "e4", 7)]}],
                                  "g.pgn", "--deviation")
        self.assertIn("left 3 game(s) here without naming the move", out)

    def test_the_whole_game_is_known(self):
        Path("g.pgn").write_text("1. e4 *")
        _, out, _ = self.run_with([{"white": 7, "draws": 0, "black": 0, "moves": [move("e2e4", "e4", 7)]}],
                                  "g.pgn", "--deviation")
        self.assertIn("The whole game is in the database", out)

    def test_a_position(self):
        answer = {"white": 5, "draws": 3, "black": 2, "moves": [move("e2e4", "e4", 10)], "topGames": [
            {"id": "abcd1234", "winner": None, "white": {"name": "A", "rating": 1}, "year": 2020,
             "black": {"name": "B", "rating": 2}}]}
        _, out, _ = self.run_with([answer], "--fen", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        self.assertIn("Masters database: 10 games, White 50% / draw 30% / Black 20%", out)
        self.assertIn("A (1) - B (2), 2020, draw  https://lichess.org/abcd1234", out)

    def test_the_position_is_asked_for_by_its_moves(self):
        """Lichess only names the opening of an unnamed position when it knows the moves."""
        def asked(*args):
            self.run_with([{}], *args)
            q = parse_qs(urlsplit(self.asked[-1][0]).query)
            return q["fen"][0], q.get("play", [""])[0]
        Path("g.pgn").write_text("1. e4 e5 *")
        self.assertEqual(asked("g.pgn", "--at", "1b", "--line", "Nf3"), (chess.STARTING_FEN, "e2e4,e7e5,g1f3"))
        after_e4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 1 2"
        self.assertEqual(asked("g.pgn", "--at", "1w", "--line", "pass"), (after_e4, ""))

    def test_a_rating_that_is_not_a_group_is_refused(self):
        """Lichess would answer with the group below, without saying so."""
        Path("g.pgn").write_text("1. e4 *")
        code, _, err = self.run_with([{}], "g.pgn", "--db", "lichess", "--ratings", "1400,1500", LICHESS_TOKEN="x")
        self.assertEqual((code, self.asked), (1, []))
        self.assertIn("1500", err)

    def test_only_the_games_since_a_date(self):
        Path("g.pgn").write_text("1. e4 *")
        answer = {"white": 5, "draws": 0, "black": 0, "moves": [move("d2d4", "d4", 5)]}
        for since in ("2024", "2024-06"):
            _, out, _ = self.run_with([answer], "g.pgn", "--since", since)
            self.assertEqual(parse_qs(urlsplit(self.asked[0][0]).query)["since"], [since])
            self.assertIn(f"Masters database since {since}: 5 games", out)
        _, out, _ = self.run_with([answer], "g.pgn", "--deviation", "--since", "2024")
        self.assertIn("since=2024", self.asked[0][0])
        self.assertIn("Masters database since 2024, threshold", out)
        self.run_with([answer], "g.pgn")
        self.assertNotIn("since", self.asked[0][0])
        for wrong in ("2024-13", "24", "last year"):
            code, _, err = self.run_with([answer], "g.pgn", "--since", wrong)
            self.assertEqual((code, self.asked), (1, []))
            self.assertIn("2024-06", err)

    def test_only_the_games_until_a_date(self):
        Path("g.pgn").write_text("1. e4 *")
        answer = {"white": 5, "draws": 0, "black": 0, "moves": [move("d2d4", "d4", 5)]}
        _, out, _ = self.run_with([answer], "g.pgn", "--until", "2015")
        self.assertIn("until=2015", self.asked[0][0])
        self.assertIn("Masters database until 2015: 5 games", out)
        for since, until in (("2020", "2024"), ("2024", "2024"), ("2024-06", "2024"), ("2024", "2024-01")):
            _, out, _ = self.run_with([answer], "g.pgn", "--since", since, "--until", until)
            self.assertIn(f"since={since}&until={until}", self.asked[0][0])
            self.assertIn(f"Masters database since {since} until {until}: 5 games", out)
        for args, says in ((("--until", "2024-13"), "--until takes"),
                           (("--since", "2024", "--until", "2023"), "later than"),
                           (("--since", "2024-06", "--until", "2024-05"), "later than")):
            code, _, err = self.run_with([answer], "g.pgn", *args)
            self.assertEqual((code, self.asked), (1, []))
            self.assertIn(says, err)

    def test_the_lichess_database_needs_a_token(self):
        fen = ("--fen", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "--db", "lichess")
        code, _, err = self.run_with([{}], *fen, LICHESS_TOKEN="")
        self.assertEqual((code, self.asked), (1, []))
        self.assertIn("account/oauth/token", err)
        self.run_with([{}], *fen, "--ratings", "1400", LICHESS_TOKEN="secret")
        self.assertEqual(self.asked[0][1], "secret")
        self.assertIn("ratings=1400", self.asked[0][0])


if __name__ == "__main__":
    unittest.main()
