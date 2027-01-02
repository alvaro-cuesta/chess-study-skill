#!/usr/bin/env python3
"""Render chess positions as text, SVG, PNG, or a self-contained HTML sheet.

Read first:
- To show the user a position: a picture (.png), unless they prefer something else or can't see pictures
  where they are now (SKILL.md, "Showing a position"). To show them several, prefer an .html sheet, and
  tell them its path. To look at one yourself, render a .png and Read it.
- Without --out, it prints the board as text. --color and --big are only for a terminal with RGB colors: in
  a chat's messages, their codes would show instead of the colors.
- In an exercise, leave out the eval and the signs: they give it away.
- Only write notes that you have checked: tactics with python-chess (attackers, legal moves), and
  evaluations from the PGN or an engine. Nothing checks that your signs and icons fit, either.

The last move and checks are highlighted. Arrows and circles already in the PGN ([%cal] /
[%csl], e.g. from Lichess studies) are drawn automatically, and so are the signs of its moves
(such as ?? from analyze_game.py), checkmate, stalemate and, after a game's last move, how the
game ended (resigned, out of time, left, draw). To leave that out, use the position's FEN.

Move selectors (--at):
  start          initial position
  end            final position (default)
  12w  or 12.    after White's 12th move
  12b  or 12...  after Black's 12th move
  31             after ply 31 (same numbering as Lichess URL fragments, #31)

--line "Qh5 g6" plays moves from there (or from --fen) and shows the position they lead to;
"pass" passes the turn. The PGN's comment, arrows, eval and clock aren't shown with it: they
belong to the position it starts from. Neither are its signs and icons.

Annotations:
  --arrow, --mark        in green, red, blue or yellow (by default, green arrows and red circles)
  --sign "??"            Lichess's sign for the last move (repeatable, side by side):
                         ! ? !! ?? !? ?! only zugzwang, for the move;
                         equal unclear white-slightly-better white-better white-winning (and the
                         same with black), for the position; novelty development initiative attack
                         counterplay time-trouble compensation idea.
                         They replace the PGN's; --sign "" only removes them, e.g. for an exercise
                         that they would give away
  --icon f6:pin          Lichess's icon for a piece (repeatable): pin undefended checkable trapped correct wrong

Around the board, as on an online board (nothing by default):
  --show players         names, ratings and clocks, and the pieces each side is ahead
  --show moves           the moves up to this position, never what comes next
  --show eval            an evaluation bar, from the PGN's evaluation
  --eval 1.3             the same with the evaluation you give, for White, e.g. from
                         eval_position.py: 1.3, -0.5, or #3 and #-3 for mates
Several together: --show players,moves,eval. The picture is then larger than --size, which is the
board's.

Output, chosen by the extension of --out:
  (none) one or more positions as text, printed, to copy into the chat: after which move, the board
         (a dot is an empty square), whose move it is and the FEN. --text chooses how it looks:
           narrow-letters  capitals are White's (what you get if the user's theme doesn't say)
           narrow-symbols  chess symbols, for a terminal: White's are outlines, Black's are filled
           wide-letters    all in full-width characters, for a wider board
           wide-symbols    chess symbols for an app or a browser, where they are as wide as a full-width
                           character. With the narrow ones the rows don't line up there, nor with these
                           in a terminal
         --spaced leaves more room: a square is 3 by 3, with the piece, no bigger, in the middle
         --color paints the board in the theme's colors, with the last move and filled symbols: spaced,
         or as --text and --spaced say. The pieces have the theme's two colors for them, or white and
         black. Terminals that change colors with little contrast, such as VS Code's, can make a piece
         look like the other side's: --big doesn't have that problem
         --big paints it in 67 columns by 33 lines, with the pieces drawn in blocks
  .txt   the same, in a file
  .svg   one position
  .png   one position (needs cairosvg, or Chrome / Edge for headless rendering)
  .html  one or more positions with captions, evals, notes and Lichess links

Text has no room for arrows, circles, signs, icons or anything around the board: asking for them
is an error, and the PGN's are left out.

Examples:
  render_board.py game.pgn --at 12w --line "Qd6 b4" --flip
  render_board.py --fen "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3" -o pos.svg
  render_board.py game.pgn --at 23b --arrow d1h5:red --mark f7 -o move23.png
  render_board.py game.pgn --at 10w --at 18b --at end --flip -o sheet.html
  render_board.py --spec analysis.json -o analysis.html

JSON spec (all keys optional except diagrams; "pgn" is a path relative to the spec):
  {"title": "...", "pgn": "game.pgn", "game": 1, "orientation": "black",
   "intro": "...",
   "diagrams": [
     {"at": "23b", "title": "The critical moment", "note": "Black misses ...",
      "arrows": ["d1h5:red", "e4e5"], "marks": ["f7"], "sign": "??", "icons": ["d8:undefended"],
      "show": ["players", "eval"], "lastmove": true},
     {"fen": "8/8/...", "note": "A position not from the game"}]}

Notes:
- An HTML card shows the move, Lichess eval and clock from the PGN, any PGN comment, your
  note, the FEN with a copy button, a link to the game at that move, and one that opens the
  position in the Lichess analysis board, with the last move played.
- Per-diagram keys in a spec: at or fen, line, title, note, arrows, marks, sign (one or a list), icons,
  show, eval, lastmove (false to disable), pgn_arrows (false to skip the PGN's arrows and icons).
  With a spec's diagrams, the options that describe a diagram (--at, --line, --arrow...) are
  refused: put them in the spec.
- A diagram's title is the heading above it. With a sign of yours, it takes the
  sign's color. Titles written with live_board.py are used when you give none.
- Orientation follows the game's meta.json by default.
- The colors, the pieces and so on are the user's, if they have a theme (references/THEMING.md).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import ChessError, find_node, line_tokens, load_game, play_line, win_percent  # noqa: E402
from links import analysis_link, game_link, game_meta  # noqa: E402
import theme  # noqa: E402

import chess  # noqa: E402
import chess.engine  # noqa: E402
import chess.pgn  # noqa: E402
import chess.svg  # noqa: E402

Arrow = chess.pgn.Arrow

ARROW_COLORS = {"green", "red", "blue", "yellow"}

# Lichess's. The other colors are in theme.py, which both boards use.
BOARD_COLORS = {
    "arrow green": "#15781b99",
    "arrow red": "#88202099",
    "arrow yellow": "#e68f0099",
    "arrow blue": "#00308899",
}
PIECES = dict(chess.svg.PIECES)
LOOK = theme.Theme()  # main() puts the user's here


# The signs that Lichess shows for a move, by the name you type, with their numbers in PGN (NAGs):
# first about the move, then about the position, then the rest.
SIGNS = {"!": 1, "?": 2, "!!": 3, "??": 4, "!?": 5, "?!": 6, "only": 7, "zugzwang": 22,
         "equal": 10, "unclear": 13, "white-slightly-better": 14, "black-slightly-better": 15,
         "white-better": 16, "black-better": 17, "white-winning": 18, "black-winning": 19,
         "novelty": 146, "development": 32, "initiative": 36, "attack": 40, "counterplay": 132,
         "time-trouble": 138, "compensation": 44, "idea": 140}
# Those written with another symbol. Not in the help: some consoles can't print them.
SYMBOLS = {"only": "□", "zugzwang": "⨀", "equal": "=", "unclear": "∞", "white-slightly-better": "⩲",
           "black-slightly-better": "⩱", "white-better": "±", "black-better": "∓",
           "white-winning": "+−", "black-winning": "−+", "novelty": "N", "development": "↑↑",
           "initiative": "↑", "attack": "→", "counterplay": "⇆", "time-trouble": "⊕",
           "compensation": "=∞", "idea": "∆"}
# Lichess's icons for a piece, and for the right and the wrong move of a puzzle.
ICONS = {"pin": "pin", "undefended": "undefended", "checkable": "checkable", "trapped": "trapped",
         "correct": "✓", "wrong": "✗"}
# The drawings of all of them come with Chessground.
GLYPHS = Path(__file__).resolve().parents[2] / "web" / "chessground" / "glyph.js"

SHOW = ("players", "moves", "eval")

RenderError = ChessError


@dataclass
class Diagram:
    board: chess.Board
    lastmove: chess.Move | None = None
    arrows: list = field(default_factory=list)
    title: str = ""        # e.g. "After 23... Nxe4"
    heading: str = ""      # user-provided title
    colored: bool = False  # the heading is about the sign, and takes its color
    note: str = ""
    comment: str = ""      # PGN comment at this move (annotations stripped)
    eval: str = ""
    clock: str = ""
    signs: list = field(default_factory=list)  # names in SIGNS, for the last move
    icons: list = field(default_factory=list)  # (square, name in ICONS)
    ply: int | None = None # position in the game, if it comes from one
    game_url: str = ""     # the game at this move on its site
    show: set = field(default_factory=set)       # names in SHOW
    players: dict = field(default_factory=dict)  # by color: (title, name, rating)
    clocks: dict = field(default_factory=dict)   # by color, as text
    ending: Ending | None = None
    moves: list = field(default_factory=list)    # (number, color, SAN, signs, from the game)


# --------------------------------------------------------------------------- parsing helpers

def parse_square(s: str) -> int:
    try:
        return chess.parse_square(s.strip().lower())
    except ValueError:
        raise RenderError(f"bad square {s!r}") from None


def parse_annotation(spec: str, default_color: str) -> Arrow:
    spec = spec.strip()
    body, _, color = spec.partition(":")
    color = (color or default_color).lower()
    if color not in ARROW_COLORS:
        raise RenderError(f"bad color {color!r} in {spec!r} (use {', '.join(sorted(ARROW_COLORS))})")
    body = body.replace("-", "")
    if len(body) == 4:
        return Arrow(parse_square(body[:2]), parse_square(body[2:]), color=color)
    if len(body) == 2:
        return Arrow(parse_square(body), parse_square(body), color=color)
    raise RenderError(f"bad annotation {spec!r}: use e2e4[:color] or e4[:color]")


def parse_signs(values) -> list[str]:
    """Names in SIGNS, from one text or several."""
    names = {**{symbol: name for name, symbol in SYMBOLS.items()}, **{name: name for name in SIGNS}}
    out = []
    for text in " ".join([values] if isinstance(values, str) else values).split():
        if text not in names:
            raise RenderError(f"bad sign {text!r}: use one of {' '.join(SIGNS)}, and put words in the note")
        out.append(names[text])
    return sorted(set(out), key=list(SIGNS).index)


def parse_icon(spec: str) -> tuple[int, str]:
    square, _, name = spec.partition(":")
    if name not in ICONS:
        raise RenderError(f"bad icon {spec!r}: use a square and one of {' '.join(ICONS)}, like f6:pin")
    return parse_square(square), name


def node_signs(node: chess.pgn.GameNode) -> list[str]:
    """The signs that a move has in its PGN."""
    return [name for name, nag in SIGNS.items() if nag in node.nags]


def node_icons(node: chess.pgn.GameNode) -> list[tuple[int, str]]:
    """The icons in a [%icon ...] in the PGN, which live_board.py writes."""
    text = " ".join(node.comments) if hasattr(node, "comments") else node.comment
    out = []
    for spec in split_list(re.findall(r"\[%icon ([^\]]*)\]", text)):
        try:
            out.append(parse_icon(spec))
        except RenderError:
            pass  # another program's, or a mistake: the rest can still be shown
    return out


def node_title(node: chess.pgn.GameNode) -> str:
    """The title of the note, a [%title ...] in the PGN, which live_board.py writes."""
    text = " ".join(node.comments) if hasattr(node, "comments") else node.comment
    found = re.search(r"\[%title ([^\]]*)\]", text)
    return found.group(1) if found else ""


def moved_square(board: chess.Board, move: chess.Move) -> int:
    """Where the piece that moved is now: in Chess960, castling is written onto the rook."""
    return move.to_square if board.piece_at(move.to_square) else board.king(not board.turn)


@dataclass
class Ending:
    name: str     # Chessground's
    text: str
    kings: list   # their squares: the loser's, or both after a draw


def ending(board: chess.Board, node: chess.pgn.GameNode | None = None) -> Ending | None:
    """How the game ended here: from the position, or from the PGN's tags after the game's last move."""
    if board.is_checkmate():
        return Ending("mate", "Checkmate", [board.king(board.turn)])
    both = [k for k in (board.king(chess.WHITE), board.king(chess.BLACK)) if k is not None]
    if board.is_stalemate():
        return Ending("stalemate", "Stalemate", both)
    if node is None or not is_game_end(node):
        return None
    h = node.game().headers
    result, how = h.get("Result"), h.get("Termination", "").lower()
    if result == "1/2-1/2":
        reason = re.search(r"drawn (by .+)", how)  # Chess.com
        return Ending("draw", f"Draw {reason.group(1)}" if reason else "Draw", both)
    if result not in ("1-0", "0-1"):
        return None
    loser = result == "0-1"
    if "resign" in how or how == "normal" and re.search(r"lichess\.org/(game/)?\w{8}$", h.get("Site", "")):
        name, text = "resign", "resigned"  # Lichess's games only say "Normal"
    elif how == "time forfeit" or "on time" in how:
        name, text = "outoftime", "lost on time"
    elif "abandoned" in how:
        name, text = "abandoned", "left the game"
    else:
        name, text = "unknown", "lost"
    return Ending(name, f"{'White' if loser else 'Black'} {text}", [k for k in both if board.color_at(k) == loser])


def is_game_end(node: chess.pgn.GameNode) -> bool:
    """Whether this is where the game ended. PlyCount says it when more moves were added after it."""
    if not node.is_mainline():
        return False
    count = node.game().headers.get("PlyCount", "")
    if not count.isdecimal():
        return node.is_end()
    return int(count) == node.ply() - node.game().ply()


def split_list(values) -> list[str]:
    """Accept repeated flags, comma-separated values, or JSON lists."""
    out: list[str] = []
    for v in values or []:
        out.extend(x for x in re.split(r"[,\s]+", v) if x)
    return out


# --------------------------------------------------------------------------- diagrams

def fmt_eval(node: chess.pgn.GameNode) -> str:
    score = node.eval()
    if score is None:
        return ""
    w = score.white()
    if w.is_mate():
        return f"#{w.mate()}"
    return f"{w.score() / 100:+.2f}"


def fmt_clock(node: chess.pgn.GameNode) -> str:
    c = node.clock()
    if c is None:
        return ""
    return fmt_seconds(c)


def fmt_seconds(c: float) -> str:
    c = int(round(c))
    h, rem = divmod(c, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_eval(text: str) -> str:
    """An evaluation for White, as fmt_eval writes it."""
    if re.fullmatch(r"#[+-]?[1-9]\d*", text):
        return text.replace("+", "")
    if re.fullmatch(r"[+-]?\d+(\.\d+)?", text):
        return f"{float(text):+.2f}"
    raise RenderError(f"bad evaluation {text!r}: use pawns for White like 1.3 or -0.5, or #3 or #-3 for a mate")


def signs_text(signs: list) -> str:
    return "".join(SYMBOLS.get(s, s) for s in signs)


def add_game_info(d: Diagram, node: chess.pgn.GameNode) -> None:
    """What goes around the board: the players, their clocks and the moves so far."""
    h = node.game().headers
    for color, name in ((chess.WHITE, "White"), (chess.BLACK, "Black")):
        rating = h.get(f"{name}Elo", "")
        d.players[color] = (h.get(f"{name}Title", ""), h.get(name, "?"), "" if rating in ("?", "-") else rating)
    base = re.fullmatch(r"(\d+)(\+\d+)?", h.get("TimeControl", ""))
    moved = not d.board.turn
    clocks = {moved: node, not moved: node.parent}
    for color, nd in clocks.items():
        if nd is not None and nd.move is not None:
            d.clocks[color] = fmt_clock(nd)
        elif base:  # they haven't moved yet
            d.clocks[color] = fmt_seconds(int(base.group(1)))
    nodes = []
    while node.parent is not None:
        nodes.append(node)
        node = node.parent
    for nd in reversed(nodes):
        before = nd.parent.board()
        d.moves.append((before.fullmove_number, before.turn, before.san(nd.move), signs_text(node_signs(nd)), True))


def clean_comment(node: chess.pgn.GameNode) -> str:
    text = " ".join(node.comments) if hasattr(node, "comments") else node.comment
    return re.sub(r"\[%[^\]]*\]", "", text).strip()


def diagram_from_node(node: chess.pgn.GameNode) -> Diagram:
    d = Diagram(board=node.board(), ply=node.ply())
    if node.move is not None:
        before = node.parent.board()
        d.lastmove = node.move
        sep = "." if before.turn == chess.WHITE else "..."
        d.title = f"After {before.fullmove_number}{sep} {before.san(node.move)}"
        d.eval = fmt_eval(node)
        d.clock = fmt_clock(node)
        d.signs = node_signs(node)
        d.heading = node_title(node)
        d.colored = bool(d.heading)
    else:
        d.title = "Starting position"
    d.arrows = list(node.arrows())
    d.icons = node_icons(node)
    d.comment = clean_comment(node)
    d.ending = ending(d.board, node)
    add_game_info(d, node)
    return d


def diagram_from_fen(fen: str) -> Diagram:
    try:
        board = chess.Board(fen)
    except ValueError as e:
        raise RenderError(f"bad FEN: {e}") from None
    side = "White" if board.turn else "Black"
    return Diagram(board=board, title=f"{side} to move", ending=ending(board))


def play_from(d: Diagram, line: str) -> Diagram:
    """The position after a line played from the diagram's. What belongs to the position it
    starts from (PGN comment, arrows, signs, eval, clock, link to the game) is left out."""
    board, moves = d.board, list(d.moves)
    for tok in line_tokens(line):  # one by one: after a pass, the board forgets the moves before it
        before, board = board, play_line(board, tok)
        san = before.san(board.peek()) if board.move_stack else "pass"
        moves.append((before.fullmove_number, before.turn, san, "", False))
    return Diagram(board=board, lastmove=board.move_stack[-1] if board.move_stack else None,
                   players=d.players, moves=moves, ending=ending(board),
                   title=f"{d.title}, then {' '.join(line.replace(',', ' ').split())}")


def build_diagram(item: dict, game: chess.pgn.Game | None) -> Diagram:
    if item.get("fen"):
        d = diagram_from_fen(item["fen"])
    elif game is not None:
        d = diagram_from_node(find_node(game, str(item.get("at", "end"))))
    else:
        raise RenderError("a diagram needs either a fen or a pgn to pick a move from")
    if item.get("line"):
        d = play_from(d, item["line"])
    if item.get("lastmove") is False:
        d.lastmove = None
    if item.get("pgn_arrows") is False:
        d.arrows, d.icons = [], []
    d.arrows += [parse_annotation(a, "green") for a in split_list(item.get("arrows"))]
    d.arrows += [parse_annotation(m, "red") for m in split_list(item.get("marks"))]
    d.icons += [parse_icon(i) for i in split_list(item.get("icons"))]
    if item.get("sign") is not None:
        d.signs = parse_signs(item["sign"])
        if d.signs and d.lastmove is None:
            raise RenderError("a sign goes on the last move, and this diagram shows none")
        d.colored = True
    if item.get("title") is not None:
        d.heading = item["title"]
        d.colored = item.get("sign") is not None
    d.note = item.get("note", "")
    d.show = set(split_list([item["show"]] if isinstance(item.get("show"), str) else item.get("show")))
    if d.show - set(SHOW):
        raise RenderError(f"can't show {' '.join(sorted(d.show - set(SHOW)))}: use {', '.join(SHOW)}")
    if item.get("eval") is not None:
        d.eval = parse_eval(str(item["eval"]))
        d.show.add("eval")
    for name, there, needed in (("players", d.players, "a game (PGN)"), ("moves", d.moves, "moves before the position"),
                                ("eval", d.eval or d.board.is_checkmate(), "an evaluation: the PGN has none here, "
                                 "so give one with --eval")):
        if name in d.show and not there:
            raise RenderError(f"to show {name}, the diagram needs {needed}")
    return d


def glyph(name: str) -> tuple[str, str]:
    """The color and the drawing, 100 by 100, of a symbol in Chessground's glyph.js."""
    name = {"+−": "whiteIsWinning", "−+": "blackIsWinning"}.get(name, name)
    found = re.search(rf"^\s*(?:const )?'?{re.escape(name)}'?(?::| =) composeGlyph\('([^']*)', '([^']*)'\)",
                      GLYPHS.read_text(encoding="utf-8"), re.M)
    if not found:
        raise RenderError(f"{GLYPHS.name} has no drawing for {name}")
    return found.group(1), found.group(2)


def glyphs(board: chess.Board, move: chess.Move | None, signs: list, icons: list,
           end: Ending | None) -> list[tuple[int, str, int]]:
    """What to draw: square, Chessground's name, and place. As on Lichess, the first one goes in the
    top right corner of the square, and the others next to it, to the left."""
    items = [(king, end.name) for king in end.kings] if end else []
    items += [(moved_square(board, move), SYMBOLS.get(s, s)) for s in signs] if move else []
    items += [(square, ICONS[name]) for square, name in icons]
    places: dict[int, int] = {}
    out = []
    for square, name in items:
        place = places[square] = places.get(square, -1) + 1
        if place < 4:  # there's no room for more
            out.append((square, name, place))
    return out


def glyphs_svg(d: Diagram, orientation: bool) -> str:
    side = chess.svg.SQUARE_SIZE
    out = []
    for square, name, place in glyphs(d.board, d.lastmove, d.signs, d.icons, d.ending):
        file, rank = chess.square_file(square), chess.square_rank(square)
        x = side * (file if orientation else 7 - file)
        y = side * (7 - rank if orientation else rank)
        x = min(x + 0.71 * side, 7.6 * side) - 0.28 * side * place  # inside the board at its edges
        y = max(y - 0.12 * side, 0)
        color, drawing = glyph(name)
        out.append(f'<g transform="translate({max(x, 0):g} {y:g}) scale({0.004 * side:g})">'
                   f'<circle cx="50" cy="50" r="50" fill="{color}"/>{drawing}</g>')
    return "".join(out)


ROW, BAR, LIST = 26, 20, 132  # heights and widths around a board of 360


def ink(name: str) -> str:
    return LOOK.picture()[name]


def text_svg(x: float, y: float, text: str, size: float, color: str = "", extra: str = "") -> str:
    font = LOOK.keys.get("font", "Noto Sans, Segoe UI, Arial, sans-serif").replace('"', "'")
    return (f'<text x="{x:g}" y="{y:g}" font-family="{font}" font-size="{size:g}" '
            f'fill="{color or ink("text")}" {extra}>{text}</text>')


def player_svg(d: Diagram, color: bool, y: float, width: float) -> str:
    title, name, rating = d.players[color]
    e = html.escape
    out = [f'<circle cx="11" cy="{y + ROW / 2:g}" r="4" fill="{"#fff" if color else "#000"}" stroke="{ink("dim")}"/>',
           text_svg(21, y + 17, (f'<tspan fill="#bf811d" font-weight="bold">{e(title)} </tspan>' if title else "")
                    + e(name if len(name) <= 20 else name[:19] + "…")
                    + (f'<tspan fill="{ink("dim")}"> {e(rating)}</tspan>' if rating else ""), 12)]
    right = width - 4
    if d.clocks.get(color):
        w = 7.2 * len(d.clocks[color]) + 12
        turn = d.board.turn == color
        out.append(f'<rect x="{right - w:g}" y="{y + 4:g}" width="{w:g}" height="{ROW - 8}" rx="3" '
                   f'fill="{ink("running" if turn else "panel")}"/>')
        out.append(text_svg(right - w / 2, y + 17, d.clocks[color], 12, ink("text" if turn else "dim"),
                            'text-anchor="middle" font-weight="bold"'))
        right -= w + 6
    # The pieces that this side has more of, as on Lichess, and how far ahead it is.
    values = {chess.QUEEN: 9, chess.ROOK: 5, chess.BISHOP: 3, chess.KNIGHT: 3, chess.PAWN: 1}
    more = {k: len(d.board.pieces(k, color)) - len(d.board.pieces(k, not color)) for k in values}
    ahead = sum(values[k] * n for k, n in more.items())
    if ahead > 0:
        out.append(text_svg(right, y + 17, f"+{ahead}", 10, ink("dim"), 'text-anchor="end"'))
        right -= 7 * len(str(ahead)) + 8
    pieces = [k for k in values for _ in range(more[k])]
    step = min(10, 90 / max(len(pieces), 1))
    for i, k in enumerate(reversed(pieces)):
        drawing = re.sub(r' id="[^"]*"', "", chess.svg.PIECES[chess.Piece(k, chess.WHITE).symbol()], count=1)
        out.append(f'<g transform="translate({right - 14 - step * i:g} {y + 6:g}) scale(.31)" opacity=".65">{drawing}</g>')
    return "".join(out)


def eval_svg(d: Diagram, orientation: bool, x: float, y: float, height: float) -> str:
    if d.board.is_checkmate():
        share, text = (0.0, "0-1") if d.board.turn else (1.0, "1-0")
    elif d.eval.startswith("#"):
        share, text = (0.0 if "-" in d.eval else 1.0), "M" + d.eval.strip("#-")
    else:
        pawns = float(d.eval)
        share = win_percent(chess.engine.Cp(round(100 * pawns))) / 100
        text = f"{abs(pawns):.1f}" if abs(pawns) < 9.95 else f"{abs(pawns):.0f}"
    white = share * height
    top = y + height - white if orientation else y
    low = (share >= 0.5) == orientation  # the number goes at the end of the side that is better
    return (f'<rect x="{x:g}" y="{y:g}" width="{BAR}" height="{height:g}" fill="#444444"/>'
            f'<rect x="{x:g}" y="{top:g}" width="{BAR}" height="{white:g}" fill="#c0c0c0"/>'
            f'<rect x="{x:g}" y="{y + height / 2 - 0.5:g}" width="{BAR}" height="1" fill="#d85000"/>'
            + text_svg(x + BAR / 2, y + height - 5 if low else y + 11, text, 8.5,
                       "#11100e" if share >= 0.5 else "#f0f0f0", 'text-anchor="middle" font-weight="bold"'))


def moves_svg(d: Diagram, x: float, y: float, height: float) -> str:
    """The list ends at the position: what comes next could be the answer to an exercise."""
    moves = list(d.moves)
    if moves[-1][4]:  # with the signs of the diagram, which may have been changed
        moves[-1] = (*moves[-1][:3], signs_text(d.signs), True)
    rows: list[list] = []
    for move in moves:
        if move[1] or not rows or rows[-1][-1][1] is False or rows[-1][0][0] != move[0]:
            rows.append([])
        rows[-1].append(move)
    line = 18
    fit = int((height - 8) // line)
    out = [f'<rect x="{x:g}" y="{y:g}" width="{LIST}" height="{height:g}" rx="3" fill="{ink("panel")}"/>']
    for i, row in enumerate(rows[-fit:]):
        base = y + 17 + line * i
        out.append(text_svg(x + 22, base, str(row[0][0]), 10, ink("dim"), 'text-anchor="end"'))
        for move in row:
            _, color, san, signs, played = move
            left = x + (28 if color else 80)
            if move is moves[-1]:
                out.append(f'<rect x="{left - 3:g}" y="{base - 13:g}" width="52" height="{line}" rx="2" fill="{ink("now")}"/>')
            text = html.escape(san + signs)
            style = "" if played else 'font-style="italic"'
            if len(san + signs) > 7:
                style += ' textLength="47" lengthAdjust="spacingAndGlyphs"'
            out.append(text_svg(left, base, text, 11.5,
                                ink("on-accent" if move is moves[-1] else "text" if played else "accent"), style))
    return "".join(out)


def framed(board: str, d: Diagram, orientation: bool, size: int | None) -> str:
    """The board with the players above and below it, and the evaluation and the moves at its right."""
    side = float(re.search(r'viewBox="0 0 ([\d.]+)', board).group(1))
    squares = 8 * chess.svg.SQUARE_SIZE  # less than `side` if the coordinates are outside
    top = ROW if "players" in d.show else 0
    width, out = side, []
    out.append(board.replace("<svg ", f'<svg x="0" y="{top}" width="{side:g}" height="{side:g}" ', 1))
    if "eval" in d.show:
        out.append(eval_svg(d, orientation, width + 4, top, squares))
        width += 4 + BAR
    if "moves" in d.show:
        out.append(moves_svg(d, width + 6, top, squares))
        width += 6 + LIST
    if "players" in d.show:
        out += [player_svg(d, not orientation, 0, side), player_svg(d, orientation, top + side, side)]
    height = side + 2 * top
    pixels = f'width="{round(width * size / side)}" height="{round(height * size / side)}" ' if size else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
            f'viewBox="0 0 {width:g} {height:g}" {pixels}><rect width="{width:g}" height="{height:g}" fill="{ink("background")}"/>'
            f'{"".join(out)}</svg>')


def board_svg(d: Diagram, orientation: bool, size: int | None, coords: bool) -> str:
    if d.show:
        return framed(plain_svg(d, orientation, None, coords), d, orientation, size)
    return plain_svg(d, orientation, size, coords)


def on_image(svg: str) -> str:
    """The theme's image under the squares, which keep only the color of the last move."""
    side, last = 8 * chess.svg.SQUARE_SIZE, LOOK.get("last-move")
    svg = re.sub(r'(class="square (?:light|dark)( lastmove)? \w\w" stroke="none") fill="[^"]*"',
                 lambda m: f'{m[1]} fill="{last[:7]}" fill-opacity="{theme.alpha(last) if m[2] else 0:.3g}"', svg)
    first = svg.index("<rect", svg.index("</defs>") if "</defs>" in svg else 0)
    return (f'{svg[:first]}<image width="{side}" height="{side}" preserveAspectRatio="none" '
            f'href="{theme.data_url(LOOK.board)}"/>{svg[first:]}')


MARGIN = 11  # for the coordinates outside the board, at its right and below it


def coordinates_svg(orientation: bool, where: bool | str) -> str:
    """Where Lichess has them. By default, the ranks at the right and the files at the left of their squares."""
    side, out = chess.svg.SQUARE_SIZE, []
    for i in range(8):
        n = i if orientation else 7 - i
        if where == "outside":
            for name, x, y in ((chess.RANK_NAMES[n], 8 * side + 0.6, (7 - i) * side + 11.5),
                               (chess.FILE_NAMES[n], i * side + 10.9, 8 * side + 1)):
                out.append(f'<g class="coordinate outside" transform="translate({x:g} {y:g}) scale(.5)" fill="{ink("dim")}" '
                           f'stroke="{ink("dim")}">{chess.svg.COORDS[name]}</g>')
            continue
        if where == "squares":
            for row in range(8):
                color = LOOK.label((i + row) % 2 == 1)
                for name, x, y in ((chess.FILE_NAMES[n], 25.4, 2.4), (chess.RANK_NAMES[row if orientation else 7 - row], 36.5, -4.5)):
                    out.append(f'<g class="coordinate" transform="translate({i * side + x:g} {(7 - row) * side + y:g}) scale(.5)" '
                               f'fill="{color}" stroke="{color}">{chess.svg.COORDS[name]}</g>')
            continue
        for name, x, y, light in ((chess.RANK_NAMES[n], 7 * side + 36.5, (7 - i) * side - 4.5, i % 2 == 0),
                                  (chess.FILE_NAMES[n], i * side - 7.5, 7 * side + 34, i % 2 == 1)):
            color = LOOK.label(light)
            out.append(f'<g class="coordinate" transform="translate({x:g} {y:g}) scale(.5)" fill="{color}" '
                       f'stroke="{color}">{chess.svg.COORDS[name]}</g>')
    return "".join(out)


def plain_svg(d: Diagram, orientation: bool, size: int | None, coords: bool) -> str:
    board = d.board
    check = board.king(board.turn) if board.is_check() else None
    chess.svg.PIECES.update(PIECES | LOOK.svg_pieces())
    svg = str(chess.svg.board(
        board,
        orientation=orientation,
        lastmove=d.lastmove,
        check=check,
        arrows=d.arrows,
        size=size,
        coordinates=False,
        colors=BOARD_COLORS | LOOK.svg_colors(),
    ))
    if LOOK.board:
        svg = on_image(svg)
    where = LOOK.coordinates("diagrams")
    outside = coords and where == "outside"
    if outside:
        side = 8 * chess.svg.SQUARE_SIZE + MARGIN
        svg = re.sub(r'viewBox="[^"]*"([^>]*>)', f'viewBox="0 0 {side} {side}"\\1<rect class="margin" width="{side}" height="{side}" '
                     f'fill="{ink("background")}"/>', svg, count=1)
    return svg.removesuffix("</svg>") + (coordinates_svg(orientation, where) if coords else "") + glyphs_svg(d, orientation) + "</svg>"


# --------------------------------------------------------------------------- output

def find_browser() -> str | None:
    for name in ("chrome", "google-chrome", "chromium", "msedge", "microsoft-edge"):
        p = shutil.which(name)
        if p:
            return p
    candidates = []
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            candidates += [Path(base, "Google/Chrome/Application/chrome.exe"),
                           Path(base, "Microsoft/Edge/Application/msedge.exe")]
    candidates += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                   Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    return next((str(c) for c in candidates if c.exists()), None)


def write_png(svg: str, out: Path) -> None:
    width, height = map(int, re.search(r'width="(\d+)" height="(\d+)"', svg[:svg.index(">")]).groups())
    try:
        import cairosvg  # type: ignore
        cairosvg.svg2png(bytestring=svg.encode(), write_to=str(out), output_width=width, output_height=height)
        return
    except Exception:
        pass  # not installed, or the cairo library is missing: fall back to a browser
    browser = find_browser()
    if not browser:
        raise RenderError("PNG output needs cairosvg or Chrome/Edge; write .svg or .html instead")
    page = (f'<!DOCTYPE html><html><head><style>html,body{{margin:0;background:transparent}}'
            f'body>svg{{display:block;width:{width}px;height:{height}px}}</style></head><body>{svg}</body></html>')
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp, "board.html")
        src.write_text(page, encoding="utf-8", newline="\n")
        dst = Path(tmp, "board.png")
        cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
               f"--user-data-dir={Path(tmp, 'profile')}",
               "--default-background-color=00000000", f"--window-size={width},{height}",
               f"--screenshot={dst}", src.as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if not dst.exists():
            raise RenderError(f"headless browser failed to render PNG: {r.stderr.strip()[-300:]}")
        shutil.copyfile(dst, out)


def game_summary(game: chess.pgn.Game | None) -> str:
    if game is None:
        return ""
    h = game.headers

    def player(c):
        name = h.get(c, "?")
        elo = h.get(f"{c}Elo")
        title = h.get(f"{c}Title")
        return " ".join(x for x in (title, name, f"({elo})" if elo and elo != "?" else None) if x)

    bits = [f"{player('White')} vs {player('Black')}", h.get("Result", "")]
    meta = [h.get("Event"), h.get("Date", "").replace(".??", ""), h.get("Opening")]
    site = h.get("Site", "")
    line = " · ".join(html.escape(x) for x in bits if x)
    meta_line = " · ".join(html.escape(x) for x in meta if x and x not in ("?", "-"))
    if site.startswith("http"):
        meta_line += f' · <a href="{html.escape(site)}">game</a>'
    return f'<p class="players">{line}</p><p class="meta">{meta_line}</p>'


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text);
         font:15px/1.5 "Noto Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }}
  main {{ max-width:1200px; margin:0 auto; padding:32px 24px 64px; }}
  h1 {{ font-size:24px; margin:0 0 4px; }}
  .players {{ margin:0; font-weight:600; }}
  .meta {{ margin:0 0 8px; color:var(--dim); font-size:13px; }}
  .intro {{ max-width:70ch; margin:12px 0 0; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(340px,1fr)); gap:20px; margin-top:24px; }}
  .card {{ background:var(--box); border:1px solid var(--line); border-radius:10px; padding:14px;
          display:flex; flex-direction:column; gap:8px; }}
  .card h2 {{ font-size:15px; margin:0; }}
  .card h2.sign {{ color:color-mix(in srgb, var(--sign) 70%, var(--text)); }}
  .card .move {{ color:var(--dim); font-size:13px; font-weight:500; }}
  .board svg {{ width:100%; height:auto; display:block; border-radius:4px; }}
  .board .margin {{ fill:none; }}
  .board .outside {{ fill:var(--dim); stroke:var(--dim); }}
  .stats {{ display:flex; gap:12px; font-size:13px; color:var(--dim); font-variant-numeric:tabular-nums; }}
  .stats b {{ color:var(--text); font-weight:600; }}
  .note {{ margin:0; }}
  .comment {{ margin:0; color:var(--dim); font-style:italic; font-size:14px; }}
  .fen {{ display:flex; gap:8px; align-items:center; margin-top:auto; padding-top:6px;
         border-top:1px solid var(--line); font-size:12px; }}
  .fen code {{ flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--dim); }}
  .fen a, .meta a {{ color:var(--accent); text-decoration:none; white-space:nowrap; }}
  .fen a:hover, .meta a:hover {{ text-decoration:underline; }}
  button {{ font:inherit; font-size:12px; border:1px solid var(--line); background:transparent; color:var(--text);
           border-radius:5px; padding:1px 7px; cursor:pointer; }}
</style>{theme}</head>
<body><main>
<h1>{title}</h1>
{summary}
{intro}
<div class="grid">
{cards}
</div>
</main>
<script>
  document.querySelectorAll("button[data-fen]").forEach(b => b.addEventListener("click", () => {{
    navigator.clipboard.writeText(b.dataset.fen).then(() => {{ b.textContent = "Copied"; setTimeout(() => b.textContent = "Copy FEN", 1200); }});
  }}));
</script>
</body></html>
"""


def card_html(d: Diagram, orientation: bool, coords: bool) -> str:
    e = html.escape
    head = f"<h2>{e(d.heading)}</h2>" if d.heading else ""
    if head and d.colored and d.signs:
        sign = SYMBOLS.get(d.signs[0], d.signs[0])
        head = f'<h2 class="sign" style="--sign:{glyph(sign)[0]}">{e(sign)} {e(d.heading)}</h2>'
    move = f'<div class="move">{e(d.title)}</div>' if d.title else ""
    stats = []
    if d.eval:
        stats.append(f"Eval <b>{e(d.eval)}</b>")
    if d.clock:
        stats.append(f"Clock <b>{e(d.clock)}</b>")
    side = "White" if d.board.turn else "Black"
    stats.append(f"{side} to move")
    if d.ending:
        stats.append(f"<b>{e(d.ending.text)}</b>")
    note = f'<p class="note">{e(d.note)}</p>' if d.note else ""
    comment = f'<p class="comment">{e(d.comment)}</p>' if d.comment else ""
    fen = d.board.fen()
    game_a = (f'<a href="{e(d.game_url)}" target="_blank" rel="noopener" '
              f'title="The game at this move">Game ↗</a>' if d.game_url else "")
    return f"""<section class="card">
  {head}{move}
  <div class="board">{board_svg(d, orientation, None, coords)}</div>
  <div class="stats">{' · '.join(stats)}</div>
  {note}{comment}
  <div class="fen"><code title="{e(fen)}">{e(fen)}</code>
    <button data-fen="{e(fen)}">Copy FEN</button>
    {game_a}<a href="{e(analysis_link(d.board, orientation))}" target="_blank" rel="noopener"
       title="This position alone on the Lichess analysis board">Analyze ↗</a></div>
</section>"""


def write_html(diagrams: list[Diagram], out: Path, *, title: str, intro: str,
               game: chess.pgn.Game | None, orientation: bool, coords: bool) -> None:
    if not title:
        title = "Positions"
        if game is not None:
            title = f"{game.headers.get('White', '?')} vs {game.headers.get('Black', '?')}"
    page = HTML_TEMPLATE.format(
        title=html.escape(title), theme=f"\n<style>\n{LOOK.page_css()}\n{LOOK.style}</style>",
        summary=game_summary(game),
        intro=f'<p class="intro">{html.escape(intro)}</p>' if intro else "",
        cards="\n".join(card_html(d, orientation, coords) for d in diagrams),
    )
    out.write_text(page, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- text

WIDE = {ord(c): ord(c) + 0xFEE0 for c in "12345678abcdefghKQRBNPkqrnp"} | {ord(" "): "\u3000", ord("·"): "・", ord("."): "・"}


# The pieces for --big: 16 by 8 dots, about twice as high as they are wide. Four make a character.
DRAWINGS = {
    "p": """................
            ................
            ......####......
            .....######.....
            ......####......
            .....######.....
            ...##########...
            ................""",
    "r": """................
            ...##..##..##...
            ...##########...
            .....######.....
            .....######.....
            ....########....
            ..############..
            ................""",
    "n": """.......#.#......
            .....#######....
            ...##.#######...
            ..############..
            ..####.#######..
            ......########..
            ....##########..
            ................""",
    "b": """.......##.......
            ......####......
            ....#####.##....
            ....########....
            ......####......
            .....######.....
            ..############..
            ................""",
    "q": """.......##.......
            ..#....##....#..
            ..##..####..##..
            ...##########...
            ....########....
            .....######.....
            ...##########...
            ................""",
    "k": """.......##.......
            .....######.....
            .......##.......
            ..############..
            ..############..
            ....########....
            ...##########...
            ................""",
}
BLOCKS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"  # by their dots: 1 top left, 2 top right, 4 bottom left, 8 bottom right


def drawing(dots: str) -> list[str]:
    """A piece in blocks, with a line for each two of its lines."""
    on = [[c == "#" for c in line] for line in dots.split()]
    return ["".join(BLOCKS[a + 2 * b + 4 * c + 8 * d] for a, b, c, d in zip(top[::2], top[1::2], low[::2], low[1::2]))
            for top, low in zip(on[::2], on[1::2])]


def painted_board(d: Diagram, ranks, files, coords: bool, kind: str, spaced: bool) -> list[str]:
    """For a terminal, with pieces that are "symbols", "letters" or "drawings"."""
    big = kind == "drawings"
    width, height = (8, 4) if big else (6, 3) if spaced else (2, 1)  # two columns are about as wide as a line is high
    side = " " * (width // 2 - 1)
    colors = LOOK.terminal_squares()
    last = {d.lastmove.from_square, d.lastmove.to_square} if d.lastmove else set()

    def paint(back: str, text: str, ink: str = "") -> str:
        r, g, b = theme.rgb(back)
        front = ";38;2;{};{};{}".format(*theme.rgb(ink)) if ink else ""
        return f"\x1b[48;2;{r};{g};{b}{front}m{text}"

    def lines(square: int) -> list[str]:
        back = colors[bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES), square in last]
        piece = d.board.piece_at(square)
        if piece is None:
            return [paint(back, " " * width)] * height
        ink = LOOK.terminal_piece(piece.color)
        if big:
            return [paint(back, line, ink) for line in drawing(DRAWINGS[piece.symbol().lower()])]
        # A full-width letter fills the two columns in the middle, and a symbol is drawn over the space after it. The
        # filled symbols are for both sides: their color tells them apart.
        text = piece.symbol().translate(WIDE) if kind == "letters" else chess.UNICODE_PIECE_SYMBOLS[piece.symbol().lower()] + " "
        empty = [paint(back, " " * width)] * (height // 2)
        return [*empty, paint(back, side + text + side, ink), *empty]

    rows = []
    for r in ranks:
        for y, parts in enumerate(zip(*(lines(chess.square(f, r)) for f in files))):
            label = f"{chess.RANK_NAMES[r] if y == (height - 1) // 2 else ' '}  " if coords else ""
            rows.append(label + "".join(parts) + "\x1b[0m")
    if coords:
        rows.append("   " + "".join(side + chess.FILE_NAMES[f].translate(WIDE) + side for f in files).rstrip())
    return rows


def letters_board(d: Diagram, ranks, files, coords: bool, style: str, spaced: bool) -> list[str]:
    """For anywhere: the pieces are letters or symbols, with no colors."""
    width, kind = style.split("-")
    side = "" if not spaced else "\u3000" if width == "wide" else "  "

    def char(c: str) -> str:
        return c.translate(WIDE) if width == "wide" else c

    def cell(square: int) -> str:
        piece = d.board.piece_at(square)
        if piece is None:
            return char("." if kind == "letters" else "·")
        return char(piece.symbol()) if kind == "letters" else piece.unicode_symbol()

    def line(label: str, cells) -> str:
        return ((char(label) + "  " if coords else "") + " ".join(side + c + side for c in cells)).rstrip()

    rows = []
    for r in ranks:
        rows += ["", ""] if spaced and rows else []
        rows.append(line(chess.RANK_NAMES[r], (cell(chess.square(f, r)) for f in files)))
    if coords:  # the gap keeps the letters apart from the pieces
        rows += ["", line(" ", (char(chess.FILE_NAMES[f]) for f in files))]
    return rows


def board_text(d: Diagram, orientation: bool, coords: bool, style: str = "narrow-letters", spaced: bool = False,
               painted: str = "") -> str:
    """The board as text. Painted, with "symbols", "letters" or "drawings", it's for a terminal."""
    ranks, files = range(7, -1, -1), range(8)
    if orientation == chess.BLACK:
        ranks, files = ranks[::-1], files[::-1]
    rows = painted_board(d, ranks, files, coords, painted, spaced) if painted else \
        letters_board(d, ranks, files, coords, style, spaced)
    title = [d.title, ""] if d.lastmove else []
    return "\n".join([*title, *rows, "", f"{'White' if d.board.turn else 'Black'} to move", f"FEN: {d.board.fen()}"])


# --------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # on Windows a pipe can't take the chess symbols
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("pgn", nargs="?", help="PGN file ('-' for stdin)")
    ap.add_argument("--fen", help="render this FEN instead of a PGN position")
    ap.add_argument("--spec", help="JSON spec describing one or more diagrams")
    ap.add_argument("--game", type=int, default=1, help="which game in a multi-game PGN (1-based)")
    ap.add_argument("--at", action="append", help="move selector; repeat for several diagrams (HTML)")
    ap.add_argument("--line", help="moves to play from there first, e.g. 'Qh5 g6 Qxe5+'")
    ap.add_argument("--arrow", action="append", help="arrow like e2e4 or e2e4:red (repeatable)")
    ap.add_argument("--mark", action="append", help="circled square like f7 or f7:green (repeatable)")
    ap.add_argument("--sign", action="append", help="sign on the last move, like ?? or zugzwang (repeatable)")
    ap.add_argument("--icon", action="append", help="icon on a piece, like f6:pin (repeatable)")
    ap.add_argument("--show", action="append", help="around the board: players, moves, eval (repeatable)")
    ap.add_argument("--eval", help="evaluation bar with this value for White, like 1.3 or #-3")
    ap.add_argument("--note", help="note shown under the diagram (HTML)")
    ap.add_argument("--title", help="page title (HTML)")
    ap.add_argument("--flip", action="store_true", help="view from Black's side")
    ap.add_argument("--orientation", choices=["white", "black", "auto"], default=None,
                    help="board orientation; 'auto' = side to move in the first diagram")
    ap.add_argument("--no-lastmove", action="store_true", help="don't highlight the last move")
    ap.add_argument("--no-coords", action="store_true", help="hide coordinates")
    ap.add_argument("--text", choices=theme.TEXT_BOARDS,
                    help="how the board as text looks (default: the theme's, or narrow-letters)")
    ap.add_argument("--spaced", action="store_true", help="more room around the pieces in the board as text")
    ap.add_argument("--color", action="store_true", help="paint the board as text, for a terminal with RGB colors")
    ap.add_argument("--big", action="store_true", help="the same as --color, but bigger, with the pieces drawn in blocks")
    ap.add_argument("--theme", metavar="FOLDER", help="try this theme instead of the user's; 'none' for no theme")
    ap.add_argument("--size", type=int, default=480, help="pixel size for SVG/PNG (default 480)")
    ap.add_argument("-o", "--out", help="output file: .svg, .png, .html or .txt; without it, prints the board as text")
    opts = ap.parse_args(argv)

    global LOOK
    try:
        LOOK = theme.current() if not opts.theme else theme.Theme(None if opts.theme == "none" else Path(opts.theme))
        spec: dict = {}
        base = Path.cwd()
        if opts.spec:
            spec_path = Path(opts.spec)
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            base = spec_path.parent

        pgn_path = opts.pgn or spec.get("pgn")
        if pgn_path and pgn_path != "-" and not Path(pgn_path).is_absolute() and not opts.pgn:
            pgn_path = str(base / pgn_path)
        game = load_game(pgn_path, opts.game if opts.pgn else spec.get("game", opts.game)) if pgn_path else None

        cli_item = {"arrows": opts.arrow, "marks": opts.mark, "sign": opts.sign, "icons": opts.icon,
                    "note": opts.note or "", "line": opts.line, "show": opts.show, "eval": opts.eval}
        if opts.no_lastmove:
            cli_item["lastmove"] = False
        if spec.get("diagrams"):
            unused = [f"--{k}" for k in ("fen", "at", "line", "arrow", "mark", "sign", "icon", "note",
                                         "show", "eval")
                      if getattr(opts, k)]
            if unused or opts.no_lastmove:
                raise RenderError(f"{', '.join(unused) or '--no-lastmove'}: put it in the spec's diagrams")
            items = spec["diagrams"]
        elif opts.fen or spec.get("fen"):
            items = [{**cli_item, "fen": opts.fen or spec.get("fen")}]
        elif game is not None:
            items = [{**cli_item, "at": a} for a in (opts.at or ["end"])]
        else:
            raise RenderError("give a PGN file, --fen, or --spec")
        diagrams = [build_diagram(it, game) for it in items]

        meta = game_meta(pgn_path)
        orient_name = "black" if opts.flip else (opts.orientation or spec.get("orientation")
                                                 or meta.get("orientation") or "white")
        if orient_name == "auto":
            orientation = diagrams[0].board.turn
        else:
            orientation = chess.WHITE if orient_name == "white" else chess.BLACK
        as_text = not opts.out or Path(opts.out).suffix.lower() == ".txt"
        coords = bool(LOOK.coordinates("text" if as_text else "diagrams")) and not opts.no_coords
        for d in diagrams:
            if d.ply is not None:
                d.game_url = game_link(game, d.ply, orientation, meta.get("url")) or ""

        if opts.big and (opts.text or opts.spaced):
            raise RenderError(f"--big has its own pieces and squares: leave out {'--text' if opts.text else '--spaced'}")
        unused = [f"--{k}" for k in ("text", "color", "spaced", "big") if getattr(opts, k)]
        if unused and not as_text:
            raise RenderError(f"{unused[0]} is for the board as text: leave out --out, or use .txt")
        if as_text:
            asked = [k for it in items for k in ("arrows", "marks", "sign", "icons", "show", "eval") if it.get(k)]
            if asked:
                raise RenderError(f"text can't show {', '.join(dict.fromkeys(asked))}: use .svg, .png or .html")
            style = opts.text or LOOK.keys.get("text-board", "narrow-letters")
            spaced = opts.spaced or (opts.color and not opts.text)
            painted = "drawings" if opts.big else (opts.text or "symbols").split("-")[-1] if opts.color else ""
            boards = "\n\n".join(board_text(d, orientation, coords, style, spaced, painted) for d in diagrams)
        if not opts.out:
            if painted and os.name == "nt" and sys.stdout.isatty():
                os.system("")  # the old Windows console only understands the colors after this
            print(boards)
            return 0

        out = Path(opts.out)
        ext = out.suffix.lower()
        if ext in (".html", ".svg", ".png", ".txt"):
            out.parent.mkdir(parents=True, exist_ok=True)
        if ext == ".html":
            write_html(diagrams, out, title=opts.title or spec.get("title", ""),
                       intro=spec.get("intro", ""), game=game, orientation=orientation, coords=coords)
        elif ext == ".txt":
            out.write_text(boards + "\n", encoding="utf-8", newline="\n")
        elif ext in (".svg", ".png"):
            if len(diagrams) != 1:
                raise RenderError(f"{ext} holds one position; use .html for {len(diagrams)} diagrams")
            svg = board_svg(diagrams[0], orientation, opts.size, coords)
            if ext == ".svg":
                out.write_text(svg, encoding="utf-8", newline="\n")
            else:
                write_png(svg, out)
        else:
            raise RenderError("output must end in .svg, .png, .html or .txt")
    except (RenderError, OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    print(f"wrote {out} ({len(diagrams)} diagram{'s' if len(diagrams) != 1 else ''})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
