import json
import unittest
from pathlib import Path

from helpers import TempDirTest, run
import chess
import render_board

PGN = """[Event "x"]
[Site "https://lichess.org/abcd1234"]
[White "A"]
[Black "B"]
[Result "*"]

1. e4 { [%eval 0.2] [%clk 0:10:00] A comment } e5 2. Nf3 *
"""


class Render(TempDirTest):
    def setUp(self):
        super().setUp()
        Path("game.pgn").write_text(PGN)

    def ok(self, *args):
        code, _, err = run(render_board.main, *args)
        self.assertEqual(code, 0, err)

    def test_creates_the_folder_it_writes_to(self):
        for name in ("a/b/board.svg", "c/d/sheet.html"):
            self.ok("game.pgn", "-o", name)
            self.assertTrue(Path(name).stat().st_size)

    def test_problems_with_files_are_errors_not_tracebacks(self):
        Path("bad.json").write_text("{")
        Path("taken").write_text("a file where the folder should go")
        for args in (["--spec", "missing.json", "-o", "x.html"], ["--spec", "bad.json", "-o", "x.html"],
                     ["game.pgn", "-o", "taken/x.svg"], ["game.pgn", "-o", "x.gif"], ["-o", "x.svg"]):
            with self.subTest(args):
                code, _, err = run(render_board.main, *args)
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("error: "), err)

    def test_line_plays_on_from_the_chosen_move(self):
        game = render_board.load_game("game.pgn", 1)
        d = render_board.build_diagram({"at": "1w", "line": "c5, 2. Nf3"}, game)
        expected = chess.Board()
        for san in ("e4", "c5", "Nf3"):
            expected.push_san(san)
        self.assertEqual(d.board.fen(), expected.fen())
        self.assertEqual(d.lastmove, expected.peek())
        self.assertEqual(d.title, "After 1. e4, then c5 2. Nf3")
        self.assertEqual((d.comment, d.eval, d.clock, d.ply), ("", "", "", None))

    def test_line_with_a_pass_has_no_last_move(self):
        d = render_board.build_diagram({"fen": chess.STARTING_FEN, "line": "e4 pass"}, None)
        self.assertTrue(d.board.turn)
        self.assertIsNone(d.lastmove)

    def test_line_from_the_command_line_and_from_a_spec(self):
        self.ok("game.pgn", "--at", "1w", "--line", "c5", "-o", "a.html")
        Path("spec.json").write_text(json.dumps(
            {"pgn": "game.pgn", "orientation": "white", "diagrams": [{"at": "1w", "line": "c5"}]}))
        self.ok("--spec", "spec.json", "-o", "b.html")
        self.assertIn("After 1. e4, then c5", Path("a.html").read_text(encoding="utf-8"))
        self.assertEqual(Path("a.html").read_bytes(), Path("b.html").read_bytes())
        code, _, err = run(render_board.main, "game.pgn", "--line", "Qh8", "-o", "c.svg")
        self.assertEqual(code, 1)
        self.assertIn("Qh8", err)

    def test_options_a_spec_would_ignore_are_refused(self):
        Path("spec.json").write_text(json.dumps({"pgn": "game.pgn", "diagrams": [{"at": "1w"}]}))
        code, _, err = run(render_board.main, "--spec", "spec.json", "--line", "c5", "-o", "b.html")
        self.assertEqual(code, 1)
        self.assertIn("--line", err)


class Annotations(unittest.TestCase):
    def test_arrows_and_marks_with_every_python_chess(self):
        """Version 1 has the class for them in chess.svg, version 2 in chess.pgn."""
        for spec, squares, color in (("e2e4", ("e2", "e4"), "green"), ("f7:red", ("f7", "f7"), "red")):
            arrow = render_board.parse_annotation(spec, "green")
            self.assertEqual((arrow.tail, arrow.head), tuple(map(chess.parse_square, squares)))
            self.assertEqual(arrow.color, color)


if __name__ == "__main__":
    unittest.main()
