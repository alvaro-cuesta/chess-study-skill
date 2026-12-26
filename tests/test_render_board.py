import io
import json
import re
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

    def test_only_lichess_signs_and_icons_are_accepted(self):
        for value, expected in (("??", ["??"]), (" ?! ", ["?!"]), ("", []),
                                (["attack", "⨀", "attack"], ["zugzwang", "attack"])):
            with self.subTest(value):
                self.assertEqual(render_board.parse_signs(value), expected)
        for text in ("hung piece", "?? hung piece", "???"):
            with self.subTest(text), self.assertRaises(render_board.RenderError):
                render_board.parse_signs(text)
        self.assertEqual(render_board.parse_icon("f6:pin"), (chess.F6, "pin"))
        for text in ("f6", "f9:pin", "f6:star"):
            with self.subTest(text), self.assertRaises(render_board.RenderError):
                render_board.parse_icon(text)

    def test_every_sign_icon_and_ending_has_a_drawing(self):
        names = [render_board.SYMBOLS.get(s, s) for s in render_board.SIGNS]
        names += [*render_board.ICONS.values(), "mate", "stalemate"]
        self.assertEqual(len({render_board.glyph(name) for name in names}), 32)


class Signs(unittest.TestCase):
    MATE = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"

    def svg(self, item, pgn="1. e4 e5 2. Ke2 $4", **options):
        game = render_board.chess.pgn.read_game(io.StringIO(pgn))
        options = {"orientation": True, "size": None, "coords": True, **options}
        return render_board.board_svg(render_board.build_diagram(item, game), **options)

    def test_the_sign_in_the_pgn_is_drawn_and_can_be_replaced_or_removed(self):
        blunder, mistake = render_board.glyph("??")[1], render_board.glyph("?")[1]
        self.assertIn(blunder, self.svg({"at": "end"}))
        svg = self.svg({"at": "end", "sign": "?"})
        self.assertIn(mistake, svg)
        self.assertNotIn(blunder, svg)
        for item in ({"at": "end", "sign": ""}, {"at": "end", "line": "Nf6"}):
            with self.subTest(item):
                self.assertNotIn('<circle cx="50" cy="50" r="50"', self.svg(item))

    def test_it_stays_inside_the_board(self):
        for move, coords, white in (("Nh3", True, True), ("Na3", False, False), ("h4", True, False)):
            with self.subTest(move):
                svg = self.svg({"fen": chess.STARTING_FEN, "line": move, "sign": "!!"},
                               orientation=white, coords=coords)
                size = float(re.search(r'viewBox="0 0 ([\d.]+)', svg).group(1))
                x, y = map(float, re.search(r'translate\(([\d.-]+) ([\d.-]+)\) scale', svg).groups())
                self.assertTrue(0 <= x <= size - 18 and 0 <= y <= size - 18, (x, y))

    def test_several_go_side_by_side(self):
        svg = self.svg({"at": "end", "sign": ["zugzwang", "?"], "icons": ["e2:trapped", "f7:undefended"]})
        found = [tuple(map(float, m)) for m in re.findall(r"translate\(([\d.]+) ([\d.]+)\) scale", svg)]
        self.assertEqual(len(found), 4)
        self.assertEqual({y for _, y in found[:3]}, {found[0][1]})
        self.assertEqual([round(a[0] - b[0], 2) for a, b in zip(found, found[1:3])], [12.6, 12.6])

    def test_icons_in_the_pgn_are_drawn_and_bad_ones_ignored(self):
        pgn = "1. e4 { [%icon e4:undefended,x9:pin,e4:<b>] Text }"
        self.assertIn(render_board.glyph("undefended")[1], self.svg({"at": "end"}, pgn))
        self.assertNotIn(render_board.glyph("undefended")[1], self.svg({"at": "end", "pgn_arrows": False}, pgn))
        self.assertNotIn("<b>", self.svg({"at": "end"}, pgn))

    def test_a_title_takes_the_colour_of_a_sign_given_with_it(self):
        pgn = "1. e4 e5 2. Ke2 $4 { [%title King <walk>] Why? }"
        game = render_board.chess.pgn.read_game(io.StringIO(pgn))
        for item, heading, colored in (({}, "?? King &lt;walk&gt;", True), ({"title": "The game"}, "The game", False),
                                       ({"title": "Oops", "sign": "?"}, "? Oops", True)):
            with self.subTest(item):
                card = render_board.card_html(render_board.build_diagram({"at": "end", **item}, game), True, True)
                self.assertIn(f">{heading}</h2>", card)
                self.assertEqual('class="sign"' in card, colored)
                self.assertNotIn("%title", card)

    def test_mate_is_shown_on_the_king_and_a_sign_needs_a_move(self):
        self.assertIn(render_board.glyph("mate")[1], self.svg({"fen": self.MATE}))
        self.assertEqual(render_board.ending(chess.Board(self.MATE)), ("mate", chess.E1))
        with self.assertRaises(render_board.RenderError):
            self.svg({"fen": self.MATE, "sign": "??"})

    def test_castling_in_chess960_is_signed_where_the_king_lands(self):
        board = chess.Board("4k3/8/8/8/8/8/8/4K2R w H - 0 1", chess960=True)
        move = board.push_san("O-O")
        self.assertEqual((move.to_square, render_board.moved_square(board, move)), (chess.H1, chess.G1))


if __name__ == "__main__":
    unittest.main()
