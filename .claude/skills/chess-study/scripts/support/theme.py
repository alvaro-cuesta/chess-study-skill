"""The user's theme for the diagrams and the live board (not a command-line tool; references/THEMING.md says how
to make one). It's the folder data/theme/, with any of these:

  theme.json   colors, board image, font (the keys are below)
  pieces/      wK.svg, wQ.svg ... bP.svg: all 12
  style.css    more CSS, for the live board's page and the HTML sheets

What it doesn't say is as on Lichess by default, on both boards. A mistake in it is an error that says what to change.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

from chesskit import ChessError
from paths import DATA

import chess
import chess.svg

FOLDER = DATA / "theme"
TEXT_BOARDS = ("narrow-letters", "narrow-symbols", "wide-letters", "wide-symbols")  # for the board as text
COORDINATES = (True, False, "outside", "squares")  # as in Lichess's settings: inside, no, outside, all squares
ARROWS = ("green", "red", "blue", "yellow")
# For everything that isn't the board: the live board's page, the HTML sheets, and what goes around a picture.
PAGE = {"background": "bg", "panel": "box", "text": "text", "dim": "dim", "line": "line", "accent": "accent"}  # in CSS
SQUARES = ("light", "dark", "last-move")
# Lichess's own, from ui/lib/css/theme/ in its code (2026-12-29). The pairs are for the light and the dark mode.
LICHESS = {"light": "#f0d9b5", "dark": "#b58863", "last-move": "#9bc70069",
           "background": ["#edebe9", "#11100e"], "panel": ["#ffffff", "#1b1a18"], "text": ["#4c4c4c", "#bababa"],
           "dim": ["#787878", "#949494"], "line": ["#d9d9d9", "#363636"], "accent": ["#1b78d0", "#3692e7"]}
KEYS = ("about", *SQUARES, "selected", *(f"arrow-{c}" for c in ARROWS), "board", "coordinates",
        "text-board", "white-pieces", "black-pieces", *PAGE, "font")
IMAGES = {".svg": "svg+xml", ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}
PIECES = {("w" if p.color else "b") + p.symbol().upper(): p for p in
          (chess.Piece(kind, color) for color in chess.COLORS for kind in chess.PIECE_TYPES)}


class ThemeError(ChessError):
    pass


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def alpha(color: str) -> float:
    return int(color[7:9], 16) / 255 if len(color) == 9 else 1.0


def over(color: str, below: str) -> str:
    a = alpha(color)
    return "#" + "".join(f"{round(a * x + (1 - a) * y):02x}" for x, y in zip(rgb(color), rgb(below)))


def brightness(color: str) -> float:
    """The relative luminance of WCAG, from 0 to 1."""
    r, g, b = ((c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in (x / 255 for x in rgb(color)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """As in WCAG, from 1 to 21."""
    low, high = sorted((brightness(a), brightness(b)))
    return (high + 0.05) / (low + 0.05)


def ink_on(color: str) -> str:
    """White, as on Lichess, or black where white would be hard to read (a contrast under 3)."""
    return "#161512" if brightness(color) > 0.3 else "#ffffff"


def data_url(path: Path) -> str:
    return f"data:image/{IMAGES[path.suffix.lower()]};base64,{base64.b64encode(path.read_bytes()).decode()}"


def css_color(color: str | list) -> str:
    return color if isinstance(color, str) else f"light-dark({', '.join(color)})"


class Theme:
    def __init__(self, folder: Path | None = None):
        self.keys: dict = {}
        self.board: Path | None = None
        self.pieces: dict[str, Path] = {}
        self.style = ""
        if folder is not None:
            self._read(folder)

    def _read(self, folder: Path) -> None:
        file, pieces, style = folder / "theme.json", folder / "pieces", folder / "style.css"
        if not (file.is_file() or pieces.is_dir() or style.is_file()):
            raise ThemeError(f"there is no theme in {folder}: no theme.json, pieces/ or style.css")
        if file.is_file():
            try:
                self.keys = json.loads(file.read_text(encoding="utf-8-sig"))
            except ValueError as e:
                raise ThemeError(f"{file}: {e}") from None
            if not isinstance(self.keys, dict):
                raise ThemeError(f"{file} should be an object, with keys such as {', '.join(KEYS)}")
        for key, value in self.keys.items():
            problem = self._problem(key, value)
            if problem:
                raise ThemeError(f"{file}: {key!r} {problem}")
        missing = [k for k in PAGE if k not in self.keys]
        if 0 < len(missing) < len(PAGE):  # half of them over the default ones can't be read in dark or in light mode
            raise ThemeError(f"{file}: {', '.join(PAGE)} go together, and it lacks {', '.join(missing)}")
        if "board" in self.keys:
            self.board = folder / self.keys["board"]
            if self.board.suffix.lower() not in IMAGES or not self.board.is_file():
                raise ThemeError(f"{file}: the board has to be an image in {folder} ({', '.join(IMAGES)})")
        if pieces.is_dir():
            found = {p.stem: p for p in pieces.iterdir() if p.suffix.lower() in IMAGES}
            missing = [name for name in PIECES if name not in found]
            if missing:
                raise ThemeError(f"{pieces} lacks {', '.join(missing)} ({', '.join(IMAGES)})")
            self.pieces = {name: found[name] for name in PIECES}
        if style.is_file():
            self.style = style.read_text(encoding="utf-8-sig")

    @staticmethod
    def _problem(key: str, value) -> str:
        def is_color(x, more="(?:[0-9a-fA-F]{2})?"):
            return isinstance(x, str) and re.fullmatch("#[0-9a-fA-F]{6}" + more, x)

        if key not in KEYS:
            return f"isn't one of the keys: {', '.join(KEYS)}"
        if key in ("about", "board"):
            return "" if isinstance(value, str) else "should be text"
        if key == "coordinates":
            values = [value]
            if isinstance(value, dict) and value.keys() - {"text"} == {"diagrams", "live"}:
                values = [value["diagrams"], value["live"]]
                if not isinstance(value.get("text", True), bool):
                    return 'should have true or false for "text", where they can only be around the board'
            return "" if all(isinstance(v, (bool, str)) and v in COORDINATES for v in values) else \
                'should be true, false, "outside" or "squares", or {"diagrams": one of them, "live": another, ' \
                '"text": true or false}'
        if key == "text-board":
            return "" if value in TEXT_BOARDS else f"should be one of {', '.join(TEXT_BOARDS)}"
        if key == "font":
            return "" if isinstance(value, str) and re.fullmatch(r"[\w ,'\"-]+", value) else \
                "should be a list of font names, as in CSS"
        if key in PAGE:
            two = isinstance(value, list) and len(value) == 2
            return "" if all(is_color(x, "") for x in (value if two else [value])) else \
                "should be a color like #1a2b3c, or two: [for light mode, for dark mode]"
        if key in ("light", "dark", "white-pieces", "black-pieces"):
            return "" if is_color(value, "") else "should be a color like #1a2b3c"
        return "" if is_color(value) else "should be a color like #1a2b3c, or #1a2b3c80 to see through it"

    def coordinates(self, board: str) -> bool | str:
        """On the "diagrams" or the "live" board: at its edges (True), "outside" it, on all its "squares", or none (False).
        The board as "text" only has them around it, or not."""
        value = self.keys.get("coordinates", True)
        return value.get(board, True) if isinstance(value, dict) else value

    def get(self, key: str) -> str | list:
        return self.keys.get(key, LICHESS[key])

    def label(self, light_square: bool) -> str:
        """The color of a coordinate on such a square: the other squares', unless they are too much alike to read it."""
        square, other = self.get("light" if light_square else "dark"), self.get("dark" if light_square else "light")
        if contrast(square, other) < 2:
            return over(ink_on(square) + "99", square)
        return "#946f51" if other == LICHESS["dark"] else other  # Lichess's is a bit darker than the squares'

    # ---- for the pictures

    def svg_colors(self) -> dict[str, str]:
        """For chess.svg.board, over its own."""
        last = self.get("last-move")
        out = {f"square {s}": self.get(s) for s in ("light", "dark")}
        out |= {f"square {s} lastmove": over(last, self.get(s)) for s in ("light", "dark")}
        for name in ARROWS:
            color = self.keys.get(f"arrow-{name}")
            if color:
                out[f"arrow {name}"] = color if len(color) == 9 else color + "99"  # the pieces show through
        return out

    def svg_pieces(self) -> dict[str, str]:
        """For chess.svg.PIECES."""
        return {p.symbol(): f'<g id="{chess.COLOR_NAMES[p.color]}-{chess.PIECE_NAMES[p.piece_type]}">'
                            f'<image width="45" height="45" href="{data_url(self.pieces[name])}"/></g>'
                for name, p in PIECES.items()} if self.pieces else {}

    def picture(self) -> dict[str, str]:
        """The colors of what goes around the board in a picture, which can't follow the light or dark mode."""
        c = {k: v if isinstance(v := self.get(k), str) else v[1] for k in PAGE}
        return c | {"on-accent": ink_on(c["accent"]), "now": over(c["accent"] + "d9", c["panel"]),
                    "running": over(c["accent"] + "4d", c["panel"])}

    # ---- for a terminal

    def terminal_squares(self) -> dict[tuple[bool, bool], str]:
        """The colors by (light square, last move). If the theme has no color for the white pieces, squares too pale
        for plain white ones without an outline, as Lichess's are, are made darker."""
        colors = self.svg_colors()
        shade = 0 if "white-pieces" in self.keys else next(
            a for a in range(256) if contrast("#ffffff", over(f"#000000{a:02x}", colors["square light"])) >= 2.2)
        return {(light, last): over(f"#000000{shade:02x}", colors[f"square {'light' if light else 'dark'}{' lastmove' * last}"])
                for light in (True, False) for last in (True, False)}

    def terminal_piece(self, color: chess.Color) -> str:
        """The pieces in pieces/ are images, so their colors have to be in theme.json too."""
        return self.keys.get("white-pieces", "#ffffff") if color else self.keys.get("black-pieces", "#000000")

    # ---- for the pages

    def page_css(self) -> str:
        """For the live board's page and the HTML sheets: they name their colors alike."""
        back, accent = self.get("background"), self.get("accent")
        scheme = "light dark" if isinstance(back, list) else "dark" if brightness(back) < 0.18 else "light"
        ink = ink_on(accent) if isinstance(accent, str) else [ink_on(c) for c in accent]
        values = [f"--{name}: {css_color(self.get(key))}" for key, name in PAGE.items()]
        rules = [f":root {{ color-scheme: {scheme}; {'; '.join(values)}; --on-accent: {css_color(ink)}; }}"]
        if "font" in self.keys:
            rules.append(f"body {{ font-family: {self.keys['font']}; }}")
        return "\n".join(rules)

    def board_css(self) -> str:
        """For the live board, over Chessground's own, whose dark squares are paler than Lichess's."""
        light, dark, last = (self.get(k) for k in SQUARES)
        rules = [f"cg-board square.last-move {{ background-color: {last}; }}"]
        if self.board:
            rules.append(f"cg-board {{ background: {light} url('{data_url(self.board)}') 0 0 / 100% 100%; }}")
        else:
            rules.append(f"cg-board {{ background: {light} repeating-conic-gradient({dark} 0 25%, {light} 0 50%) 0 0 / 25% 25%; }}")
        if self.coordinates("live") != "outside":
            rules += [f"#board .coord-{s} {{ color: {self.label(s == 'light')}; }}" for s in ("light", "dark")]
        if "selected" in self.keys:
            color = self.keys["selected"]
            rules.append(f"cg-board square.selected, cg-board square.move-dest:hover {{ background: {color}; }}\n"
                         f"cg-board square.move-dest:not(:hover) {{ background: radial-gradient({color} 22%, transparent 0); }}\n"
                         f"cg-board square.oc.move-dest:not(:hover) {{ background: radial-gradient(transparent 80%, {color} 80%); }}")
        for name, path in self.pieces.items():
            p = PIECES[name]
            rules.append(f".cg-wrap piece.{chess.PIECE_NAMES[p.piece_type]}.{chess.COLOR_NAMES[p.color]} "
                         f"{{ background-image: url('{data_url(path)}'); }}")
        arrows = [f"--arrow-{c}: {self.keys[f'arrow-{c}']}" for c in ARROWS if f"arrow-{c}" in self.keys]
        if arrows:
            rules.append(f":root {{ {'; '.join(arrows)}; }}")
        if self.coordinates("live") == "outside":
            rules.append("""#board coords coord { color: var(--dim); padding: 0; }
#board coords.ranks { top: 0; right: -15px; width: 12px; text-align: center; }
#board coords.ranks coord { transform: translateY(calc(50% - .7em)); }
#board coords.files { bottom: -18px; text-align: center; }
.frame { margin: 0 15px 18px 0; }""")
        elif self.coordinates("live") == "squares":
            rules.append(":root { --coordinates: squares; }")  # board.js tells Chessground
        elif not self.coordinates("live"):
            rules.append("cg-container coords { display: none; }")
        return "\n".join(rules)


def current(note: bool = True) -> Theme:
    """The user's. With a mistake in it, the default one, so that the chess can go on, and a note."""
    if not FOLDER.is_dir() or not any(FOLDER.iterdir()):
        return Theme()
    try:
        return Theme(FOLDER)
    except (ThemeError, OSError) as e:
        if note:
            print(f"note: the user's theme isn't used, because of a mistake in it: {e}", file=sys.stderr)
        return Theme()


def version() -> str:
    """It changes when a file of the theme does."""
    try:
        files = [(p.stat().st_mtime_ns, p.stat().st_size, p.name) for p in sorted(FOLDER.rglob("*"))]
    except OSError:  # it's being changed
        files = []
    return f"{hash(tuple(files)) & 0xffffffffffff:x}"
