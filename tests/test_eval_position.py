import json
import unittest

from helpers import TempDirTest, fake_stockfish, run
import chess
import eval_position

START = ("--fen", chess.STARTING_FEN, "--depth", 1)


class Eval(TempDirTest):
    def ask(self, *args):
        with fake_stockfish():
            return run(eval_position.main, *args)

    def test_lines(self):
        code, out, err = self.ask(*START, "--multipv", 2, "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual([l["eval"] for l in json.loads(out)["lines"]], ["+0.10", "+0.20"])

    def test_evals_are_from_whites_side_and_win_percent_from_the_movers(self):
        _, out, _ = self.ask(*START, "--line", "e4", "--multipv", 1, "--json")
        line = json.loads(out)["lines"][0]
        self.assertEqual(line["eval"], "-0.10")
        self.assertGreater(line["win_side_to_move"], 50)

    def test_only_the_moves_asked_for(self):
        _, out, _ = self.ask(*START, "--moves", "e4, g1f3", "--json")
        self.assertEqual({l["move"] for l in json.loads(out)["lines"]}, {"e4", "Nf3"})

    def test_compare_plays_the_same_follow_up_and_says_where_it_stops(self):
        code, out, _ = self.ask(*START, "--compare", "e4,a4", "--then", "1... e5 2. Qh5", "--json")
        rows = json.loads(out)["candidates"]
        self.assertEqual(code, 0)
        # python-chess 1.x writes "1...e5".
        self.assertEqual(rows[0]["then"].replace("... ", "..."), "1...e5 2. Qh5")
        self.assertEqual(rows[1]["after_then"], {"error": "Qh5 is not legal here"})

    def test_a_finished_game(self):
        code, out, _ = self.ask("--fen", "7k/5Q2/8/8/8/8/8/K7 b - - 0 1")
        self.assertEqual((code, out), (0, "game over: stalemate, result 1/2-1/2\n"))

    def test_errors(self):
        for args in ((*START, "--moves", "Qh5"), (*START, "--compare", "Qh5"), (*START, "--engine", "nobody"), ()):
            with self.subTest(args):
                code, _, err = self.ask(*args)
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("error: "), err)


if __name__ == "__main__":
    unittest.main()
