import io
import json
import unittest
from pathlib import Path

from helpers import TempDirTest, fake_engines, run
import analyze_game
import chess
import chess.engine
import chess.pgn


class Report(unittest.TestCase):
    def test_a_mating_move_loses_nothing_even_if_it_was_not_the_engines_choice(self):
        game = chess.pgn.read_game(io.StringIO("1. f3 e5 2. g4 Qh4# 0-1"))
        boards = [n.board() for n in [game, *game.mainline()]]
        infos = [analyze_game.terminal_info(b) or
                 {"score": chess.engine.PovScore(chess.engine.Cp(-60), chess.WHITE),
                  "pv": [next(iter(b.legal_moves))]} for b in boards]
        infos[3]["score"] = chess.engine.PovScore(chess.engine.Mate(-1), chess.WHITE)
        mate = analyze_game.build_report(game, infos)["moves"][-1]
        self.assertNotEqual(mate["best"], mate["san"])
        self.assertEqual((mate["win_loss"], mate["cp_loss"], mate["judgment"]), (0, 0, None))

    def test_time_spent(self):
        def spent(tc, *clocks):
            text = " ".join(f"{m} {{[%clk {c}]}}" for m, c in zip("e4 e5 Nf3 Nc6".split(), clocks))
            game = chess.pgn.read_game(io.StringIO(f'[TimeControl "{tc}"]\n\n{text} *'))
            zero = {"score": chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE), "pv": []}
            return [m["time_spent"] for m in analyze_game.build_report(game, [zero] * 5)["moves"]]
        self.assertEqual(spent("600+5", "0:10:00", "0:10:00", "0:09:55", "0:10:05"), [None, None, 10, 0])
        # Black went berserk: half the time and no increment.
        self.assertEqual(spent("600+5", "0:10:00", "0:05:00", "0:10:05", "0:04:50"), [None, None, 0, 10])
        self.assertEqual(spent("-", "0:10:00", "0:10:00", "0:09:55", "0:09:00"), [None] * 4)


class WholeGame(TempDirTest):
    def analyze(self, *args, engine=("--engine", "stockfish")):
        Path("g.pgn").write_text('[White "A"]\n[Black "B"]\n\n1. f3 { a note } e5 2. g4 Qh4# 0-1\n')
        with fake_engines():
            return run(analyze_game.main, "g.pgn", "--depth", 1, "--workers", 2, *engine, *args)

    def test_report_annotated_pgn_and_json(self):
        code, out, err = self.analyze("--all", "-o", "out/a.pgn", "--json", "out/a.json")
        self.assertEqual(code, 0, err)
        self.assertIn("2... Qh4#", out)
        moves = json.loads(Path("out/a.json").read_text(encoding="utf-8"))["moves"]
        self.assertEqual([m["at"] for m in moves], ["1w", "1b", "2w", "2b"])
        game = chess.pgn.read_game(io.StringIO(Path("out/a.pgn").read_text(encoding="utf-8")))
        # Not the last move: python-chess 1.x writes no eval for a checkmate on the board.
        self.assertNotIn(None, [n.eval() for n in game.mainline()][:3])
        self.assertIn("a note", str(game))

    def test_verify(self):
        code, out, err = self.analyze("--verify", "--verify-time", "0.05", "--side", "black")
        self.assertEqual(code, 0, err)
        self.assertIn("Verification: ", out)
        self.assertIn("(Black only)", out)

    def test_errors_come_before_the_analysis(self):
        some = ["--engine", "stockfish"]
        for args in (["--verify", "--server", "nobody"], ["--engine", "maia3"], [*some, "--side", "me"],
                     [*some, "--game", "2"], []):
            with self.subTest(args):
                code, _, err = self.analyze(*args, engine=())
                self.assertEqual(code, 1)
                self.assertIn("error: ", err)
                self.assertNotIn("analyzed", err)


if __name__ == "__main__":
    unittest.main()
