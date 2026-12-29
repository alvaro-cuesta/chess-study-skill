import base64
import json
import os
import re
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, run
import live_board
import render_board
import theme

PAGE = {"background": "#101010", "panel": "#202020", "text": "#f0f0f0", "dim": "#909090", "line": "#303030",
        "accent": "#80c040"}
FEN = "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2"
DOT = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><circle r="4"/></svg>'


class ThemeTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.folder = self.dir / "theme"
        patch = mock.patch("theme.FOLDER", self.folder)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(run, render_board.main, "--fen", FEN, "--theme", "none", "-o", "x.svg")

    def write(self, keys=None, pieces=(), style=None):
        (self.folder / "pieces").mkdir(parents=True, exist_ok=True)
        for name in pieces:
            (self.folder / "pieces" / f"{name}.svg").write_text(DOT)
        if not pieces:
            (self.folder / "pieces").rmdir()
        if keys is not None:
            (self.folder / "theme.json").write_text(keys if isinstance(keys, str) else json.dumps(keys))
        if style:
            (self.folder / "style.css").write_text(style)

    def render(self, *args, out="x.svg"):
        code, _, err = run(render_board.main, "--fen", FEN, *args, "-o", out)
        self.assertEqual(code, 0, err)
        return Path(out).read_text(encoding="utf-8"), err


class Diagrams(ThemeTest):
    def squares(self, svg):
        return {r.get("class").split()[-1]: r for r in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}rect")
                if "square" in r.get("class", "")}

    def test_colors(self):
        self.write({"light": "#aabbcc", "dark": "#112233", "last-move": "#ff000080", "arrow-red": "#cc0000"})
        svg, _ = self.render("--line", "Qh4", "--arrow", "e2e4:red")
        found = self.squares(svg)
        self.assertEqual([found[s].get("fill") for s in ("a1", "a8", "h4")], ["#112233", "#aabbcc", "#881119"])
        self.assertIn("#cc0000", svg)
        self.assertEqual(self.render("--theme", "none")[0].count("#112233"), 0)

    def test_without_a_theme_the_last_move_looks_as_on_lichess(self):
        found = self.squares(self.render("--line", "Qh4")[0])
        self.assertEqual((found["a8"].get("fill"), found["a1"].get("fill")), ("#f0d9b5", "#b58863"))
        self.assertEqual(found["h4"].get("fill"), "#aaa23a")

    def test_coordinates_are_where_lichess_has_them_and_can_be_read(self):
        """The ranks at the right, the files at the left of their squares, in the color of the other squares."""
        for look, dark, light in (((), "#946f51", "#f0d9b5"), ({"light": "#aabbcc", "dark": "#112233"}, "#112233", "#aabbcc")):
            if look:
                self.write(look)
            for side in ("white", "black"):
                with self.subTest(look=look, side=side):
                    svg = ET.fromstring(self.render("--orientation", side)[0])
                    found = [g for g in svg if g.get("class") == "coordinate"]
                    self.assertEqual(len(found), 16)
                    for g in found:
                        x, y = (float(n) for n in re.findall(r"[-\d.]+", g.get("transform"))[:2])
                        column, row = int((x + 8) // 45), int((y + 10) // 45)
                        self.assertTrue(column == 7 or row == 7)
                        self.assertEqual(g.get("fill"), light if (column + row) % 2 else dark)
        self.assertNotIn('"coordinate"', self.render("--no-coords")[0])

    def test_coordinates_can_be_read_when_the_squares_are_alike(self):
        self.write({"light": "#656565", "dark": "#515151"})
        look = theme.current()
        for light in (True, False):
            self.assertGreater(theme.contrast(look.label(light), look.get("light" if light else "dark")), 3)

    def test_coordinates_outside(self):
        Path("g.pgn").write_text('[White "A"]\n[Black "B"]\n\n1. e4 { [%eval 0.3] } *\n')
        self.write({"coordinates": "outside"})
        for args in (("--fen", FEN), ("g.pgn", "--show", "players,moves,eval"), ("--fen", FEN, "--flip")):
            with self.subTest(args):
                code, _, err = run(render_board.main, *args, "-o", "x.svg")
                self.assertEqual(code, 0, err)
                svg = ET.fromstring(Path("x.svg").read_text(encoding="utf-8"))
                found = [g for g in svg.iter("{http://www.w3.org/2000/svg}g") if g.get("class") == "coordinate outside"]
                places = [[float(n) for n in re.findall(r"[-\d.]+", g.get("transform"))[:2]] for g in found]
                self.assertEqual((sum(x >= 360 for x, _ in places), sum(y >= 360 for _, y in places)), (8, 8))
        self.assertNotIn("outside", self.render("--no-coords")[0])
        css = theme.current().board_css()
        self.assertIn("right: -15px", css)
        self.assertNotIn("coord-light", css)  # they aren't on the squares, so all have one color

    def test_coordinates_of_the_board_as_text(self):
        for value, shown in ((True, True), ("outside", True), (False, False), ({"diagrams": False, "live": False}, True),
                             ({"diagrams": True, "live": True, "text": False}, False)):
            with self.subTest(value):
                self.write({"coordinates": value})
                self.assertEqual(bool(theme.current().coordinates("text")), shown)

    def test_white_pieces_can_be_seen_on_the_squares_of_a_terminal(self):
        for light, dark in (("#f0d9b5", "#b58863"), ("#656565", "#515151"), ("#ffffff", "#eeeeee")):
            with self.subTest(light):
                self.write({"light": light, "dark": dark})
                squares = theme.current().terminal_squares()
                self.assertGreaterEqual(theme.contrast("#ffffff", squares[True, False]), 2.2)
        self.write({"light": "#656565", "dark": "#515151"})
        self.assertEqual(theme.current().terminal_squares()[True, False], "#656565")  # dark enough: left alone

    def test_the_colors_of_the_pieces_in_a_terminal(self):
        self.write({"light": "#f0d9b5", "dark": "#b58863"})
        self.assertEqual([theme.current().terminal_piece(c) for c in (True, False)], ["#ffffff", "#000000"])
        self.write({"light": "#f0d9b5", "dark": "#b58863", "white-pieces": "#884422", "black-pieces": "#112233"})
        look = theme.current()
        self.assertEqual([look.terminal_piece(c) for c in (True, False)], ["#884422", "#112233"])
        self.assertEqual(look.terminal_squares()[True, False], "#f0d9b5")  # as the theme says

    def test_coordinates_on_all_squares(self):
        self.write({"coordinates": "squares"})
        self.assertIn("--coordinates: squares", theme.current().board_css())
        for side in ("white", "black"):
            with self.subTest(side):
                found = [g for g in ET.fromstring(self.render("--orientation", side)[0]) if g.get("class") == "coordinate"]
                self.assertEqual(len(found), 128)
                corner = {}
                for g in found:  # which letter and number each square has
                    x, y = (float(n) for n in re.findall(r"[-\d.]+", g.get("transform"))[:2])
                    name = next(n for n, d in render_board.chess.svg.COORDS.items() if ET.fromstring(d).get("d") == g[0].get("d"))
                    corner.setdefault((int(x // 45), int((y + 10) // 45)), []).append((name, g.get("fill")))
                self.assertEqual(corner[0, 7], [(n, "#f0d9b5") for n in ("a1" if side == "white" else "h8")])
                self.assertEqual(corner[7, 7], [(n, "#946f51") for n in ("h1" if side == "white" else "a8")])
                self.assertEqual(corner[1, 0][0], ("b" if side == "white" else "g", "#f0d9b5"))

    def test_the_diagrams_and_the_live_board_can_have_different_coordinates(self):
        self.write({"coordinates": {"diagrams": False, "live": "outside"}})
        self.assertNotIn("coordinate", self.render()[0])
        self.assertIn("right: -15px", theme.current().board_css())
        self.write({"coordinates": {"diagrams": "outside", "live": True}})
        self.assertIn("coordinate outside", self.render()[0])
        self.assertNotIn("right: -15px", theme.current().board_css())

    def test_pieces_and_a_board_image(self):
        self.write({"board": "b.svg", "last-move": "#ff000080"}, pieces=theme.PIECES)
        (self.folder / "b.svg").write_text(DOT)
        svg, _ = self.render("--line", "Qh4")
        images = [e for e in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}image")]
        self.assertEqual(len(images), 13)
        self.assertEqual({e.get("href") for e in images},
                         {"data:image/svg+xml;base64," + base64.b64encode((self.folder / "b.svg").read_bytes()).decode()})
        found = self.squares(svg)
        self.assertEqual((found["a1"].get("fill-opacity"), found["h4"].get("fill-opacity")), ("0", "0.502"))
        self.assertLess(svg.index('width="360" height="360" preserveAspectRatio'), svg.index('class="square'))
        self.assertNotIn("<image", self.render("--theme", "none")[0])  # the pieces go back too

    def test_around_the_board(self):
        Path("g.pgn").write_text('[White "A"]\n[Black "B"]\n\n1. e4 { [%clk 0:01:00] } e5 { [%clk 0:01:00] } *\n')
        self.write({**PAGE, "text": ["#111111", "#eeeeee"], "font": 'Georgia, "Noto Serif"'})
        code, _, err = run(render_board.main, "g.pgn", "--show", "players,moves", "-o", "x.svg")
        self.assertEqual(code, 0, err)
        svg = Path("x.svg").read_text(encoding="utf-8")
        ET.fromstring(svg)
        self.assertIn("Georgia, 'Noto Serif'", svg)
        self.assertIn('fill="#eeeeee"', svg)  # a picture can't follow the light mode
        for key in PAGE:
            self.assertNotIn(f'"{theme.LICHESS[key][1]}"', svg)

    def test_a_sheet(self):
        self.write({**PAGE, "accent": ["#000000", "#ffffff"], "coordinates": False}, style=".card { border: 0 }")
        page, _ = self.render(out="x.html")
        self.assertIn("--bg: #101010", page)
        self.assertIn("--accent: light-dark(#000000, #ffffff); --on-accent: light-dark(#ffffff, #161512)", page)
        self.assertIn("color-scheme: dark", page)
        self.assertIn(".card { border: 0 }", page)
        plain = self.render("--theme", "none", out="x.html")[0]
        self.assertIn("--bg: light-dark(#edebe9, #11100e)", plain)
        self.assertNotIn(".card { border: 0 }", plain)
        used = set(re.findall(r"var\(--([\w-]+)", page))
        self.assertLessEqual(used - {"sign"}, set(theme.PAGE.values()))


class Mistakes(ThemeTest):
    def test_each_says_what_to_change(self):
        for keys, words in (("{", "theme.json"), ("[]", "object"), ({"lite": "#ffffff"}, "'lite' isn't one of the keys"),
                            ({"light": "white"}, "#1a2b3c"), ({"light": "#ffffff80"}, "#1a2b3c"),
                            ({"last-move": "#fff"}, "see through"), ({"coordinates": "no"}, "true, false, "), ({"coordinates": 1}, "true, false, "),
                            ({"coordinates": {"live": True}}, "true, false, "),
                            ({"coordinates": {"diagrams": True, "live": True, "text": "squares"}}, 'true or false for "text"'),
                            ({"white-pieces": "white"}, "a color like"), ({"black-pieces": "#00000080"}, "a color like"),
                            ({"text-board": "wide"}, "narrow-letters, "), ({"text-board": ["wide-letters"]}, "narrow-letters, "),
                            ({"coordinates": {"diagrams": [], "live": True}}, "true, false, "),
                            ({"font": "a;}"}, "font"), ({"text": "#ffffff"}, "lacks background, panel, dim, line, accent"),
                            ({**PAGE, "text": ["#ffffff"]}, "light mode"), ({"board": "no.png"}, "image"),
                            ({"board": "theme.json"}, "image")):
            with self.subTest(keys):
                self.write(keys)
                with self.assertRaisesRegex(theme.ThemeError, re.escape(words)):
                    theme.Theme(self.folder)

    def test_a_missing_piece(self):
        self.write(pieces=[p for p in theme.PIECES if p != "bN"])
        with self.assertRaisesRegex(theme.ThemeError, "lacks bN"):
            theme.Theme(self.folder)

    def test_the_chess_goes_on_without_it(self):
        self.write({"lite": "#ffffff"})
        svg, err = self.render()
        self.assertIn("isn't one of the keys", err)
        self.assertIn("#b58863", svg)
        code, _, err = run(render_board.main, "--fen", FEN, "--theme", self.folder, "-o", "x.svg")  # asked for
        self.assertEqual((code, err.startswith("error: ")), (1, True))
        self.assertEqual(run(render_board.main, "--fen", FEN, "--theme", "nowhere", "-o", "x.svg")[0], 1)


class LiveBoard(ThemeTest):
    def test_the_css(self):
        self.write({"light": "#aabbcc", "dark": "#112233", "arrow-red": "#cc000080", "coordinates": False, **PAGE},
                   pieces=theme.PIECES)
        css = theme.current().board_css()
        self.assertIn("repeating-conic-gradient(#112233 0 25%, #aabbcc 0 50%)", css)  # a1 is dark
        self.assertIn("--arrow-red: #cc000080", css)
        self.assertIn(".cg-wrap piece.knight.black", css)
        self.assertIn("coords { display: none; }", css)

    def test_without_a_theme_it_has_the_same_colors_as_the_diagrams(self):
        """Chessground's own dark squares are paler than Lichess's."""
        css, colors = theme.Theme().board_css(), theme.Theme().svg_colors()
        for square in ("light", "dark"):
            self.assertIn(colors[f"square {square}"] + " 0 ", css)
        self.assertIn("cg-board square.last-move { background-color: #9bc70069; }", css)
        self.assertIn("#board .coord-light { color: #946f51; }", css)
        self.assertNotIn("right: -15px", css)  # the coordinates go inside both
        self.assertNotIn("outside", self.render()[0])

    def test_its_colors_have_the_names_of_the_page(self):
        used = set(re.findall(r"var\(--([\w-]+)", (live_board.WEB / "board.css").read_text(encoding="utf-8")))
        self.assertEqual(used - {"sign"}, set(re.findall(r"--([\w-]+):", theme.Theme().page_css())))

    def test_a_change_reaches_the_page(self):
        live = live_board.Live()
        before = live.page()["theme"]
        self.assertEqual(live.page()["theme"], before)
        self.write({"light": "#aabbcc"})
        after = live.page()["theme"]
        self.assertNotEqual(before, after)
        os.utime(self.folder / "theme.json", (time.time() + 5,) * 2)
        self.assertNotEqual(live.page()["theme"], after)


if __name__ == "__main__":
    unittest.main()
