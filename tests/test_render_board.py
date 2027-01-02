import html
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from helpers import TempDirTest, run
import chess
import chess.pgn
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

    def test_without_a_file_the_board_is_printed_as_text(self):
        code, out, err = run(render_board.main, "game.pgn", "--at", "1w", "--line", "d5 exd5")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "\n".join([
            "After 1. e4, then d5 exd5", "",
            "8  r n b q k b n r",
            "7  p p p . p p p p",
            "6  . . . . . . . .",
            "5  . . . P . . . .",
            "4  . . . . . . . .",
            "3  . . . . . . . .",
            "2  P P P P . P P P",
            "1  R N B Q K B N R", "",
            "   a b c d e f g h", "",
            "Black to move",
            "FEN: rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2", ""]))

    def test_text_from_blacks_side_and_in_a_file(self):
        args = ("game.pgn", "--at", "1w", "--at", "end", "--flip")
        out = run(render_board.main, *args)[1]
        self.assertIn("1  R N B K Q B N R\n2  P P P . P P P P\n", out)
        self.assertIn("8  r n b k q b n r\n\n   h g f e d c b a\n", out)
        self.assertEqual(out.count("FEN: "), 2)
        self.ok(*args, "-o", "a/boards.txt")
        self.assertEqual(Path("a/boards.txt").read_text(encoding="utf-8"), out)

    def test_text_with_symbols(self):
        out = run(render_board.main, "game.pgn", "--at", "1w", "--text", "narrow-symbols")[1]
        self.assertIn("8  ♜ ♞ ♝ ♛ ♚ ♝ ♞ ♜\n7  ♟ ♟", out)
        self.assertIn("4  · · · · ♙ · · ·\n", out)
        self.assertIn("1  ♖ ♘ ♗ ♕ ♔ ♗ ♘ ♖\n\n   a b c d e f g h\n", out)

    def test_wide_text_has_only_full_width_characters_and_the_same_spaces(self):
        for style, first, fifth in (("wide-symbols", "８  ♜ ♞ ♝ ♛ ♚ ♝ ♞ ♜", "４  ・ ・ ・ ・ ♙ ・ ・ ・"),
                                    ("wide-letters", "８  ｒ ｎ ｂ ｑ ｋ ｂ ｎ ｒ", "４  ・ ・ ・ ・ Ｐ ・ ・ ・")):
            with self.subTest(style):
                out = run(render_board.main, "game.pgn", "--at", "1w", "--text", style)[1]
                rows = out.split("\n\n")[1].splitlines() + [out.split("\n\n")[2]]
                self.assertEqual((rows[0], rows[4]), (first, fifth))
                self.assertEqual(rows[8], "\u3000  ａ ｂ ｃ ｄ ｅ ｆ ｇ ｈ")
                for row in rows:
                    self.assertEqual([i for i, c in enumerate(row) if c == " "], [1, 2, 4, 6, 8, 10, 12, 14, 16])
                    self.assertFalse(re.search("[!-~]", row))
                bare = run(render_board.main, "game.pgn", "--at", "1w", "--text", style, "--no-coords")[1]
                self.assertIn("\n\n" + first[3:] + "\n", bare)

    def test_symbols_can_be_printed_to_a_pipe_on_windows(self):
        env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
        done = subprocess.run([sys.executable, render_board.__file__, "game.pgn", "--text", "narrow-symbols"],
                              env=env, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("♔", done.stdout.decode("utf-8"))

    def test_spaced_text(self):
        for style, eighth, names in (("narrow-letters", "8    r     n     b     q     k     b     n     r", "     a     b     c     d     e     f     g     h"),
                                     ("wide-symbols", "８  \u3000♜\u3000 \u3000♞\u3000 \u3000♝\u3000 \u3000♛\u3000 \u3000♚\u3000 \u3000♝\u3000 \u3000♞\u3000 \u3000♜",
                                      "\u3000  \u3000ａ\u3000 \u3000ｂ\u3000 \u3000ｃ\u3000 \u3000ｄ\u3000 \u3000ｅ\u3000 \u3000ｆ\u3000 \u3000ｇ\u3000 \u3000ｈ")):
            with self.subTest(style):
                rows = run(render_board.main, "game.pgn", "--at", "1w", "--spaced", "--text", style)[1].splitlines()[2:]
                self.assertEqual(rows[0], eighth)
                self.assertEqual([bool(row) for row in rows[:22]], [y % 3 == 0 for y in range(22)])
                self.assertEqual(rows[22:24], ["", names])

    def paint(self, *args):
        """What it prints, and for each square from a8, its lines: lists of (color, color of the piece or "", text)."""
        code, out, err = run(render_board.main, "game.pgn", "--at", "1w", *args)
        self.assertEqual(code, 0, err)
        rows = []
        for line in out.splitlines():
            if "\x1b" in line:
                self.assertTrue(line.endswith("\x1b[0m"))
                row, wide = [[] for _ in range(8)], 0
                size = 8 if "--big" in args else 2 if "--text" in args and "--spaced" not in args else 6
                for back, ink, text in re.findall(r"\x1b\[48;2;(\d+;\d+;\d+)(?:;38;2;(\d+;\d+;\d+))?m([^\x1b]+)", line):
                    row[wide // size].append((back, ink, text))
                    wide += sum(2 if unicodedata.east_asian_width(c) in "FW" else 1 for c in text)
                self.assertEqual(wide, 8 * size)
                rows.append(row)
        height = len(rows) // 8
        return out, [[[rows[r + y][f] for y in range(height)] for f in range(8)] for r in range(0, len(rows), height)]

    def check_painted(self, args, pieces, names):
        board = chess.Board()
        board.push_san("e4")
        out, white = self.paint(*args)
        squares = [[square[0][0][0] for square in row] for row in white]  # the color at the top left of each
        light, dark = squares[7][7], squares[7][0]
        self.assertGreater(int(light.split(";")[0]), int(dark.split(";")[0]))
        self.assertEqual({squares[r][f] for r in range(8) for f in range(8) if (r, f) not in ((4, 4), (6, 4))}, {light, dark})
        self.assertFalse({squares[4][4], squares[6][4]} & {light, dark})  # e2 and e4: the last move
        for r, row in enumerate(white):
            for f, lines in enumerate(row):
                piece = board.piece_at(chess.square(f, 7 - r))
                inked = [(ink, text) for line in lines for _, ink, text in line if ink]
                self.assertEqual(inked, [(("255;255;255" if piece.color else "0;0;0"), text) for text in pieces(piece)]
                                 if piece else [])
        self.assertIn(names, out)
        self.assertEqual(self.paint(*args, "--flip")[1], [row[::-1] for row in white[::-1]])
        self.assertNotIn("ａ", self.paint(*args, "--no-coords")[0])

    def test_painted_boards(self):
        filled = dict(zip("kqrbnp", "♚♛♜♝♞♟"))
        close, spaced, big = "\n   ａｂｃ", "\n     ａ    ｂ    ｃ", "\n      ａ      ｂ      ｃ"
        for args, pieces, names in (
                (["--color"], lambda p: ["  " + filled[p.symbol().lower()] + "   "], spaced),
                (["--color", "--text", "narrow-symbols"], lambda p: [filled[p.symbol().lower()] + " "], close),
                (["--color", "--text", "wide-letters"], lambda p: [chr(ord(p.symbol()) + 0xFEE0)], close),
                (["--color", "--text", "wide-letters", "--spaced"], lambda p: ["  " + chr(ord(p.symbol()) + 0xFEE0) + "  "], spaced),
                (["--big"], lambda p: render_board.drawing(render_board.DRAWINGS[p.symbol().lower()]), big)):
            with self.subTest(args):
                self.check_painted(args, pieces, names)
        self.assertIn("leave out --spaced", run(render_board.main, "game.pgn", "--big", "--spaced")[2])
        self.assertIn("leave out --text", run(render_board.main, "game.pgn", "--big", "--text", "wide-letters")[2])

    def test_painted_pieces_have_the_colors_of_the_theme(self):
        Path("mine").mkdir()
        Path("mine/theme.json").write_text('{"white-pieces": "#0a0b0c", "black-pieces": "#010203"}')
        for how in ("--color", "--big"):
            with self.subTest(how):
                inks = {ink for row in self.paint(how, "--theme", "mine")[1] for square in row for line in square for _, ink, _ in line}
                self.assertEqual(inks - {""}, {"10;11;12", "1;2;3"})

    def test_the_drawings_are_all_of_one_size_and_in_blocks(self):
        for kind, dots in render_board.DRAWINGS.items():
            with self.subTest(kind):
                self.assertEqual([len(line) for line in dots.split()], [16] * 8)
                self.assertLessEqual(set("".join(render_board.drawing(dots))), set(render_board.BLOCKS))

    def test_text_as_the_theme_says(self):
        Path("mine").mkdir()
        Path("mine/theme.json").write_text('{"text-board": "narrow-symbols", "coordinates": {"diagrams": true, "live": true, "text": false}}')
        out = run(render_board.main, "game.pgn", "--theme", "mine")[1]
        self.assertIn("\n♖ ♘ ♗ ♕ ♔ ♗ · ♖\n", out)
        self.assertNotIn("a b c", out)
        self.assertIn("\nR N B Q K B . R\n", run(render_board.main, "game.pgn", "--theme", "mine", "--text", "narrow-letters")[1])

    def test_text_styles_are_only_for_text(self):
        for args in (["--text", "wide-symbols"], ["--color"], ["--spaced"], ["--big"]):
            with self.subTest(args):
                code, _, err = run(render_board.main, "game.pgn", *args, "-o", "x.svg")
                self.assertEqual(code, 1)
                self.assertIn(f"{args[0]} is for", err)

    def test_text_refuses_what_it_cannot_show(self):
        for args in (["--arrow", "e2e4"], ["--sign", "??"], ["--show", "moves"], ["--mark", "f7", "-o", "x.txt"]):
            with self.subTest(args):
                code, out, err = run(render_board.main, "game.pgn", *args)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("text can't show", err)

    def test_line_with_a_pass_has_no_last_move(self):
        d = render_board.build_diagram({"fen": chess.STARTING_FEN, "line": "e4 pass"}, None)
        self.assertTrue(d.board.turn)
        self.assertIsNone(d.lastmove)

    def test_line_goes_on_after_a_pass(self):
        d = render_board.build_diagram({"fen": chess.STARTING_FEN, "line": "e4 pass e5, pass"}, None)
        self.assertEqual([m[:3] for m in d.moves], [(1, True, "e4"), (1, False, "pass"), (2, True, "e5"), (2, False, "pass")])
        game = render_board.load_game("game.pgn", 1)
        d = render_board.build_diagram({"at": "1w", "line": "pass d4"}, game)
        self.assertEqual([m[2] for m in d.moves], ["e4", "pass", "d4"])
        self.assertEqual(d.lastmove, chess.Move.from_uci("d2d4"))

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
        names += [*render_board.ICONS.values(), "mate", "stalemate", "draw", "resign", "outoftime", "abandoned", "unknown"]
        self.assertEqual(len({render_board.glyph(name) for name in names}), 37)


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
                x, y = map(float, re.search(r'<g transform="translate\(([\d.-]+) ([\d.-]+)\) scale', svg).groups())
                self.assertTrue(0 <= x <= size - 18 and 0 <= y <= size - 18, (x, y))

    def test_several_go_side_by_side(self):
        svg = self.svg({"at": "end", "sign": ["zugzwang", "?"], "icons": ["e2:trapped", "f7:undefended"]})
        found = [tuple(map(float, m)) for m in re.findall(r'<g transform="translate\(([\d.]+) ([\d.]+)\) scale', svg)]
        self.assertEqual(len(found), 4)
        self.assertEqual({y for _, y in found[:3]}, {found[0][1]})
        self.assertEqual([round(a[0] - b[0], 2) for a, b in zip(found, found[1:3])], [12.6, 12.6])

    def test_icons_in_the_pgn_are_drawn_and_bad_ones_ignored(self):
        pgn = "1. e4 { [%icon e4:undefended,x9:pin,e4:<b>] Text }"
        self.assertIn(render_board.glyph("undefended")[1], self.svg({"at": "end"}, pgn))
        self.assertNotIn(render_board.glyph("undefended")[1], self.svg({"at": "end", "pgn_arrows": False}, pgn))
        self.assertNotIn("<b>", self.svg({"at": "end"}, pgn))

    def test_a_title_takes_the_color_of_a_sign_given_with_it(self):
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
        self.assertEqual(render_board.ending(chess.Board(self.MATE)),
                         render_board.Ending("mate", "Checkmate", [chess.E1]))
        with self.assertRaises(render_board.RenderError):
            self.svg({"fen": self.MATE, "sign": "??"})

    def test_castling_in_chess960_is_signed_where_the_king_lands(self):
        board = chess.Board("4k3/8/8/8/8/8/8/4K2R w H - 0 1", chess960=True)
        move = board.push_san("O-O")
        self.assertEqual((move.to_square, render_board.moved_square(board, move)), (chess.H1, chess.G1))


class HowItEnded(unittest.TestCase):
    LICHESS = "https://lichess.org/game/abcd1234"

    def game(self, result, how="", site="", moves="1. e4 e5 2. Ke2", **tags):
        tags = {"Site": site, "Result": result, "Termination": how, **tags}
        return chess.pgn.read_game(io.StringIO("".join(f'[{k} "{v}"]\n' for k, v in tags.items()) + f"\n{moves} {result}"))

    def ended(self, *args, **kwargs):
        end = render_board.build_diagram({"at": "end"}, self.game(*args, **kwargs)).ending
        return end and (end.name, end.text, [chess.square_name(k) for k in end.kings])

    def test_the_tags_of_each_site(self):
        self.assertEqual(self.ended("0-1", "Normal", self.LICHESS), ("resign", "White resigned", ["e2"]))
        self.assertEqual(self.ended("1-0", "Time forfeit", self.LICHESS), ("outoftime", "Black lost on time", ["e8"]))
        self.assertEqual(self.ended("1-0", "Abandoned", self.LICHESS), ("abandoned", "Black left the game", ["e8"]))
        self.assertEqual(self.ended("1/2-1/2", "Normal", self.LICHESS), ("draw", "Draw", ["e2", "e8"]))
        self.assertEqual(self.ended("1-0", "Bea won by resignation"), ("resign", "Black resigned", ["e8"]))
        self.assertEqual(self.ended("0-1", "Bea won on time"), ("outoftime", "White lost on time", ["e2"]))
        self.assertEqual(self.ended("0-1", "Bea won - game abandoned"), ("abandoned", "White left the game", ["e2"]))
        self.assertEqual(self.ended("1/2-1/2", "Game drawn by repetition"),
                         ("draw", "Draw by repetition", ["e2", "e8"]))

    def test_it_does_not_guess_what_the_pgn_does_not_say(self):
        for how in ("", "Normal"):  # from other sites, "Normal" can be anything
            self.assertEqual(self.ended("1-0", how, "Paris"), ("unknown", "Black lost", ["e8"]))
        for result in ("*", "?"):
            self.assertIsNone(self.ended(result, "Unterminated", self.LICHESS))

    def test_the_position_says_it_first(self):
        mate = "1. f3 e5 2. g4 Qh4#"
        self.assertEqual(self.ended("0-1", "Normal", self.LICHESS, mate), ("mate", "Checkmate", ["e1"]))
        d = render_board.build_diagram({"fen": "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"}, None)
        self.assertEqual((d.ending.name, d.ending.kings), ("stalemate", [chess.G6, chess.H8]))

    def test_only_where_the_game_ended(self):
        game = self.game("0-1", "Normal", self.LICHESS, "1. e4 e5 (1... c5) 2. Ke2")
        for item in ({"at": "1b"}, {"at": "end", "line": "Nc6"}, {"at": "end", "line": "pass"}):
            with self.subTest(item):
                self.assertIsNone(render_board.build_diagram(item, game).ending)
        self.assertIsNone(render_board.ending(game.next().variations[1].board(), game.next().variations[1]))
        self.assertIsNone(self.ended("0-1", "Normal", self.LICHESS, PlyCount="2"))  # more moves were added after it
        self.assertIsNotNone(self.ended("0-1", "Normal", self.LICHESS, PlyCount="3"))

    def test_it_is_drawn_first_and_said_on_the_card(self):
        d = render_board.build_diagram({"at": "end", "sign": "??"}, self.game("0-1", "Normal", self.LICHESS))
        self.assertEqual(render_board.glyphs(d.board, d.lastmove, d.signs, d.icons, d.ending),
                         [(chess.E2, "resign", 0), (chess.E2, "??", 1)])
        self.assertIn("<b>White resigned</b>", render_board.card_html(d, True, True))


class AroundTheBoard(TempDirTest):
    PGN = """[White "A <b> & B"]
[Black "Bea"]
[WhiteTitle "GM"]
[WhiteElo "2500"]
[BlackElo "?"]
[TimeControl "600+5"]

1. e4 { [%eval 0.3] [%clk 0:09:58] } d5 { [%eval 0.5] [%clk 0:09:50.4] } 2. exd5 $1 { [%clk 0:09:40] } Qxd5 3. Nc3 *
"""

    def diagram(self, **item):
        game = chess.pgn.read_game(io.StringIO(self.PGN))
        return render_board.build_diagram(item, game)

    def texts(self, d, orientation=True):
        svg = render_board.board_svg(d, orientation, None, False)
        ET.fromstring(svg)  # well-formed, whatever the names have in them
        return [html.unescape(re.sub("<[^>]*>", "", x)) for x in re.findall(r"<text[^>]*>(.*?)</text>", svg)]

    def test_nothing_is_added_unless_asked(self):
        self.assertEqual(self.texts(self.diagram(at="1b")), [])

    def test_players_clocks_and_material(self):
        self.assertEqual(self.texts(self.diagram(at="2w", show="players")),
                         ["Bea", "9:50", "GM A <b> & B 2500", "9:40", "+1"])
        self.assertEqual(self.texts(self.diagram(at="1w", show="players"), False),
                         ["GM A <b> & B 2500", "9:58", "Bea", "10:00"])  # flipped; Black hasn't moved yet

    def test_a_line_has_no_clocks(self):
        d = self.diagram(at="1b", line="Nc3", show="players")
        self.assertEqual(self.texts(d), ["Bea", "GM A <b> & B 2500"])

    def test_the_moves_stop_at_the_position(self):
        self.assertEqual(self.texts(self.diagram(at="2w", show="moves")), ["1", "e4", "d5", "2", "exd5!"])
        self.assertEqual(self.texts(self.diagram(at="2w", show="moves", sign=[])), ["1", "e4", "d5", "2", "exd5"])
        self.assertEqual(self.texts(self.diagram(at="1w", line="c5 Nf3", show="moves")), ["1", "e4", "c5", "2", "Nf3"])
        black_first = "4k3/8/8/8/8/8/8/4K3 b - - 0 30"
        self.assertEqual(self.texts(self.diagram(fen=black_first, line="Kd7 Kd2", show="moves")),
                         ["30", "Kd7", "31", "Kd2"])

    def test_a_long_game_shows_its_last_moves(self):
        shuffle = "Nf3 Nf6 Ng1 Ng8 " * 20
        texts = self.texts(self.diagram(fen=chess.STARTING_FEN, line=shuffle, show="moves"))
        self.assertEqual(texts[-3:], ["40", "Ng1", "Ng8"])
        self.assertNotIn("1", texts)

    def white_share(self, orientation=True, **item):
        svg = render_board.board_svg(self.diagram(**item), orientation, None, False)
        height = float(re.search(r'viewBox="0 0 [\d.]+ ([\d.]+)', svg).group(1))
        y, white = map(float, re.search(r'y="([\d.]+)" width="20" height="([\d.]+)" fill="#c0c0c0"', svg).groups())
        self.assertEqual(y, height - white if orientation else 0)  # White's part is on White's side
        return white / height

    def test_the_bar_follows_the_evaluation(self):
        self.assertGreater(self.white_share(at="1b", show="eval"), 0.5)
        self.assertEqual(self.white_share(at="1b", eval="0"), 0.5)
        self.assertLess(self.white_share(at="1b", eval="-1.5", orientation=False), 0.5)
        self.assertEqual(self.white_share(at="1b", eval="#3"), 1)
        self.assertEqual(self.white_share(at="1b", eval="#-3"), 0)
        self.assertEqual(self.texts(self.diagram(at="1b", eval=-1.5)), ["1.5"])
        self.assertEqual(self.texts(self.diagram(at="1b", eval="#-3")), ["M3"])
        mated = self.diagram(fen=chess.STARTING_FEN, line="f3 e5 g4 Qh4#", show="eval")
        self.assertEqual(self.texts(mated), ["0-1"])

    def test_what_is_missing_or_unknown_is_an_error(self):
        for item in ({"fen": chess.STARTING_FEN, "show": "players"}, {"at": "start", "show": "moves"},
                     {"at": "2w", "show": "eval"}, {"at": "1b", "line": "Nc3", "show": "eval"},
                     {"at": "1b", "show": "clocks"}, {"at": "1b", "eval": "good"}, {"at": "1b", "eval": "#0"}):
            with self.subTest(item), self.assertRaises(render_board.RenderError):
                self.diagram(**item)

    def test_size_is_the_size_of_the_board(self):
        Path("game.pgn").write_text(self.PGN)
        code, _, err = run(render_board.main, "game.pgn", "--at", "1b", "--show", "players,moves", "--eval=-0.5",
                           "--size", "720", "--no-coords", "-o", "x.svg")
        self.assertEqual(code, 0, err)
        width, height = map(int, re.search(r'width="(\d+)" height="(\d+)"', Path("x.svg").read_text()).groups())
        self.assertEqual((width, height), (720 + 2 * (24 + 138), 720 + 2 * 52))


if __name__ == "__main__":
    unittest.main()
