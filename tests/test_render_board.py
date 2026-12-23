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


if __name__ == "__main__":
    unittest.main()
