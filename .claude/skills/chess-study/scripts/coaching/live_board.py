#!/usr/bin/env python3
"""A board in the user's browser that you and the user both control.

Read first:
- It runs on this computer, so it needs you to run on the user's computer too: from a chat app's sandbox
  they can't open it. Use links.py and render_board.py there.
- Commands sent together reach the user within a second, and they only see the last position. `pause` and
  `confirm` give them time.
- The page shows no evals, and nothing checks that your signs and icons fit. Check what you say with the
  engine tools, as always.

The user moves the pieces, steps through the moves, tries side lines, draws arrows (right
button) and asks about what is on the board. You set positions, add lines, notes and arrows,
and see where the user is. Every move stays in one tree, saved as a PGN after each change.

Examples:
  live_board.py open data/games/<id>/source.pgn --at 14b     # starts it, or changes what it shows
  live_board.py open --fen "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"
  live_board.py open                                    # the starting position
  live_board.py watch                                   # wait for the user (see below)
  live_board.py show                                    # what is on the board now
  live_board.py go 14b --hide                           # an exercise: the user can't see what follows
  live_board.py play "Qh5 g6 Qxe5+" --at 14b --open start   # add a line, and show its start
  live_board.py note "The queen attacks e5 and h7." --at n87 --arrow h5e5 --arrow h5h7:red
  live_board.py note "The pin is gone, so the knight can move." --at 15w --sign "?" --title "Missed chance"
  live_board.py play "pass Nxc7" --at 14b               # what if they do nothing?
  live_board.py setup --remove d5,f7 --put Nf5          # what if? The same position with changes...
  live_board.py back                                    # ...and back to the game and its lines
  live_board.py point --arrow c4f7 --icon f7:undefended   # while you talk: not saved
  live_board.py pause 6 && live_board.py go 15w         # time to look, then the next position
  live_board.py confirm                                 # a "Got it" button: the user says when to go on
  live_board.py close

`open` prints the address and doesn't open a browser: give it to the user as a link, and they
open it where they want. If they close the page, the same address brings it back.

Moves are chosen with --at as in the other tools (start, end, 12w, 12b, a ply number: the main
line), or by the name that `show` and `play` print, such as n87, which works for side lines
too. Without --at, commands apply to the position on the board.

Hearing from the user: `watch` prints one line for each thing they do: ASK (a question), MOVE,
GO (stepping through the moves), DRAW, DELETE, LOAD (they opened something else), REVEAL (the
hidden moves), OK (they pressed your button), BACK (from a what-if to the game), FLIP, and PAGE
(opened or closed). Moves, steps and arrows wait until they stop for a second or more, so that
several come together, and steps in a row make one line. Run it so that each line reaches you as
it is printed (in Claude Code, the Monitor tool with a timeout of 30 minutes). It ends by itself
after 29 minutes, or when the board closes, and says which. What the user does meanwhile isn't
lost: the next `watch` or `show` prints it. Without a way to watch, tell the user to write in
the chat when they want you to look, and run `show`.

What is saved, and where:
- For a PGN in data/games/<id>/: data/games/<id>/board.pgn, or board-2.pgn and so on if there is one
  already. The PGN you open is never changed, except a board*.pgn, which is carried on.
- For another PGN or a position: the folder in data/games/ that references/FILES.md gives it.
- For a what-if (`setup`): what-if.pgn, what-if-2.pgn..., in the same folder.
- Nothing is saved until something is added. The user's drawings aren't saved, yours are.

Notes:
- Both of you see the same position, so `go`, `play` and `open` move the user's board too.
  `note`, `point` and `play --open stay` don't.
- `play` takes "pass" as a move, for either side, except in check.
- `setup` changes the pieces as you would with your hands: --remove squares, --put pieces (as in a
  FEN: N is a white knight, n a black one), --turn, or a whole --fen. It opens a second board, whose
  positions are called x0, x1... The game waits behind it with all its lines, and `back`, or the
  user's button, returns to where it was. Another `setup` starts from the changed position.
  Castling rights that no longer make sense go. It takes more pieces than a game can have, which
  the engine tools refuse, but both kings must be there, and the side not to move not in check.
- A note on a move that you leave at once, by replying to it, say, goes unseen. `play --open stay` adds a
  line for later.
- `pause SECONDS` ends early if the user presses the button. If they do something else (play, step,
  draw, ask), it stops at once and fails, so that what follows after && doesn't take the board away
  from them: read what they did (`watch` or `show`), and go on from there.
- `confirm` shows a button under the note, "Got it" or the words you give. It stays while they look
  around, and goes when they press it (`watch` says OK) or when you move the board. It doesn't
  wait. With `pause 20` after it, the board goes on when they press it, or after 20 seconds.
- `note` replaces the note at that move, with its title, arrows and icons, with what you give. The
  PGN's own comments are shown as notes. Give nothing to remove it.
- Pointing at things, as Lichess does: --arrow, --mark (a circle on a square), --icon on a piece
  (pin undefended checkable trapped correct wrong) and, for a note, --sign on the move:
  ! ? !! ?? !? ?! only zugzwang, for the move;
  equal unclear white-slightly-better white-better white-winning (and the
  same with black), for the position; novelty development initiative attack
  counterplay time-trouble compensation idea.
  Use as many as help.
- `point` draws them on the position on the board for as long as it stays there, and saves
  nothing: for showing what you mean while you talk. Each `point` replaces the one before, and
  with nothing it erases it. With --at it only draws if that position is still on the board.
- `note` with only --sign leaves the note as it is, and without --sign it leaves the signs.
  --sign "" removes them. Signs already in the PGN (such as ?? from analyze_game.py), checkmate
  and stalemate are shown too, and after the game's last move, how it ended.
- --title is the heading of the note, next to the board, in the color of the move's sign.
- --hide hides the moves after that position until the user finds them, presses "Show the
  moves", or you use `go` without --hide. A note on a hidden move appears when they find it.
  Lines added with `play` can be seen, except from a hidden move: those stay hidden too, and the
  board doesn't move. Opening a PGN shows all its moves at once: for an
  exercise, use `open --hide`.
- Its colors, pieces and so on are the user's, if they have a theme (references/THEMING.md). An open page shows a
  change in it within a second or two.
- It only answers on this computer, and only to a page or tool with its key. It stops after 2
  hours with no page open. State and log: .cache/board/.
- Standard chess and Chess960 only.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import (OLD_PGN, ChessError, comments_of, find_node, load_game, move_label, opening_name,  # noqa: E402
                      parse_move, set_comment, user_color)
from links import analysis_link, game_meta  # noqa: E402
from paths import BOARD, GAMES, need  # noqa: E402
import theme  # noqa: E402
from render_board import (SIGNS, SYMBOLS, Arrow, clean_comment, ending, glyphs, node_icons,  # noqa: E402
                          node_signs, node_title, parse_annotation, parse_icon, parse_signs, split_list)

import chess  # noqa: E402
import chess.pgn  # noqa: E402

FOLDER = BOARD
STATE = FOLDER / "state.json"
WEB = Path(__file__).resolve().parents[2] / "web"
FILES = {"/": ("board.html", "text/html; charset=utf-8"),
         "/live.svg": ("live.svg", "image/svg+xml"),
         "/board.css": ("board.css", "text/css; charset=utf-8"),
         "/board.js": ("board.js", "text/javascript; charset=utf-8"),
         "/glyph.js": ("chessground/glyph.js", "text/javascript; charset=utf-8"),
         "/chessground.js": ("chessground/chessground.min.js", "text/javascript; charset=utf-8"),
         **{f"/chessground.{n}.css": (f"chessground/chessground.{n}.css", "text/css; charset=utf-8")
            for n in ("base", "brown", "cburnett")}}
IDLE = 2 * 60 * 60     # seconds with no page open before the server stops
PAGE_WAIT = 5          # seconds `open` gives a page left open to come back
POLL = 5               # seconds `watch` waits in each request
WATCH_MINUTES = 29     # just under the 30 that Claude Code lets a monitor run
SETTLE = 1.2           # seconds without playing, stepping or drawing before the agent hears of it
PAUSE = 4              # seconds between those, because an agent can be told only so often
KEPT = 100             # events kept while nobody watches (questions always are)
OWN_FILE = re.compile(r"(board|what-if)(-\d+)?\.pgn")
MAX_BODY = 5_000_000
MAX_BUTTON = 40
# No game gets there, but a what-if may: an extra knight, say.
IMPOSSIBLE = {"TOO_MUCH_MATERIAL", "IMPOSSIBLE_CHECK"}
MAX_TITLE = 60


# --------------------------------------------------------------------------- the tree of moves

def set_signs(node: chess.pgn.GameNode, signs: list) -> None:
    node.nags = (node.nags - set(SIGNS.values())) | {SIGNS[s] for s in signs}


def set_note(node: chess.pgn.GameNode, text: str, arrows: list, icons: list, title: str) -> None:
    """Replace the comment, its title, arrows and icons, and keep the clock, the eval and the signs."""
    kept = [c for c in re.findall(r"\[%[^\]]*\]", comments_of(node)) if not re.match(r"\[%(csl|cal|title|icon)\b", c)]
    if title:
        kept.append(f"[%title {title}]")
    if icons:
        kept.append(f"[%icon {','.join(map(icon, icons))}]")
    set_comment(node, " ".join([*kept, " ".join(text.split())]).strip())
    if arrows:
        node.set_arrows(arrows)


def shape(arrow: Arrow) -> str:
    """'e2e4:green', or 'e4:red' for a marked square: what --arrow and --mark take."""
    head = "" if arrow.head == arrow.tail else chess.square_name(arrow.head)
    return f"{chess.square_name(arrow.tail)}{head}:{arrow.color}"


def icon(item: tuple[int, str]) -> str:
    """'f6:pin': what --icon takes."""
    return f"{chess.square_name(item[0])}:{item[1]}"


def pointers(req: dict) -> tuple[list, list]:
    """The arrows (and circles) and the icons that the agent gives."""
    return ([parse_annotation(a, "green") for a in split_list(req.get("arrows"))]
            + [parse_annotation(m, "red") for m in split_list(req.get("marks"))],
            [parse_icon(i) for i in split_list(req.get("icons"))])


class Tree:
    """A game with a name for each position: n1, n2... along the main line, then the rest."""

    def __init__(self, game: chess.pgn.Game, letter: str = "n"):
        self.letter = letter
        if type(game.board()) is not chess.Board:
            raise ChessError("only standard chess and Chess960 are supported")
        self.game = game
        if game.headers.get("Result", "*") != "*" and "PlyCount" not in game.headers:
            # So that render_board.ending still knows where the game ended when moves are added after it.
            game.headers["PlyCount"] = str(sum(1 for _ in game.mainline()))
        self.nodes: dict[str, chess.pgn.GameNode] = {}
        self.names: dict[chess.pgn.GameNode, str] = {}
        self.boards: dict[str, chess.Board] = {}
        self.sans: dict[str, str] = {}
        self.user: set[str] = set()    # moves the user played in this session
        self.added: set[str] = set()   # moves anyone added in this session
        self.count = 0
        for node in [game, *game.mainline()]:
            self.register(node)
        todo = [game]
        while todo:
            node = todo.pop()
            for child in node.variations:
                if child not in self.names:
                    self.register(child)
                todo.append(child)

    def register(self, node: chess.pgn.GameNode) -> str:
        name = f"{self.letter}{self.count}"
        self.count += 1
        if node.parent is None:
            self.boards[name] = node.board()
        else:
            before = self.boards[self.names[node.parent]]
            self.sans[name] = before.san(node.move) if node.move else "pass"
            board = before.copy(stack=False)
            board.push(node.move)
            self.boards[name] = board
        self.nodes[name], self.names[node] = node, name
        return name

    def find(self, at: str) -> str:
        at = at.strip().lower()
        if re.fullmatch(r"[nx]\d+", at):
            if at not in self.nodes:
                if at[0] != self.letter:
                    raise ChessError(f"{at} is on the {'game' if at[0] == 'n' else 'what-if'} board, which isn't "
                                     "the one showing" + (": live_board.py back" if at[0] == "n" else ""))
                raise ChessError(f"no position is called {at} (live_board.py show lists them)")
            return at
        return self.names[find_node(self.game, at)]

    def play(self, name: str, move: chess.Move, by_user: bool) -> str:
        """The position after this move, added to the tree if it's new."""
        node = self.nodes[name]
        if node.has_variation(move):
            return self.names[node.variation(move)]
        name = self.register(node.add_variation(move))
        self.added.add(name)
        if by_user:
            self.user.add(name)
        return name

    def below(self, name: str) -> list[str]:
        """Every position after this one."""
        out, todo = [], list(self.nodes[name].variations)
        while todo:
            node = todo.pop()
            out.append(self.names[node])
            todo += node.variations
        return out

    def can_delete(self, name: str) -> bool:
        """Side lines, and moves added in this session: not the game that was opened."""
        node = self.nodes[name]
        return node.parent is not None and (name in self.added or not node.is_mainline())

    def delete(self, name: str) -> str:
        """Remove a move and what follows it. Returns the position before it."""
        if not self.can_delete(name):
            raise ChessError("only side lines and moves added here can be deleted")
        parent = self.nodes[name].parent
        gone = [name, *self.below(name)]
        parent.remove_variation(self.nodes[name].move)
        for n in gone:
            del self.names[self.nodes.pop(n)], self.boards[n], self.sans[n]
            self.user.discard(n)
            self.added.discard(n)
        return self.names[parent]

    def label(self, name: str) -> str:
        node = self.nodes[name]
        return "the first position" if node.parent is None else move_label(
            self.boards[self.names[node.parent]], node.move).replace("--", "pass")

    def path(self, name: str) -> str:
        """The moves from the first position to this one."""
        nodes, node = [], self.nodes[name]
        while node.parent is not None:
            nodes.insert(0, node)
            node = node.parent
        return self.line(nodes)

    def line(self, nodes: list[chess.pgn.GameNode]) -> str:
        """Moves in a row, numbered. python-chess's own refuses a pass."""
        return " ".join(self.label(name) if i == 0 or self.boards[self.names[node.parent]].turn else self.sans[name]
                        for i, node in enumerate(nodes) for name in [self.names[node]])


# --------------------------------------------------------------------------- where it is saved

def sha(data: str | bytes) -> str:
    return hashlib.sha1(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()[:10]


def save_folder(path: Path | None, text: str | None, fen: str) -> Path:
    """The folder for this material, by the rules in references/FILES.md ("Where output goes")."""
    games = GAMES
    if path is not None:
        with contextlib.suppress(ValueError):
            inside = path.resolve().relative_to(games.resolve())
            if len(inside.parts) > 1:
                return games / inside.parts[0]
        return games / f"pgn-{path.stem}-{sha(path.read_bytes())}"
    if text is not None:
        return games / f"pgn-pasted-{sha(text)}"
    return games / f"position-{sha(fen)}"


def free_file(folder: Path, name: str = "board") -> Path:
    n, path = 1, folder / f"{name}.pgn"
    while path.exists():
        n += 1
        path = folder / f"{name}-{n}.pgn"
    return path


def games_in(path: Path) -> int:
    n = 0
    with open(path, encoding="utf-8-sig", errors=OLD_PGN) as f:
        while chess.pgn.read_headers(f) is not None:
            n += 1
    return n


def read_fen(fen: str) -> chess.Board:
    try:
        return chess.Board(fen)
    except ValueError as e:
        raise ChessError(f"bad FEN: {e}") from None


def check_legal(board: chess.Board, allowed: set[str] = frozenset()) -> None:
    status = board.status()
    problems = [f.name.lower() for f in chess.Status if f and f in status and f.name not in allowed]
    if problems:
        raise ChessError(f"illegal position: {', '.join(problems)}"
                         + (" (the side that isn't to move is in check: see --turn)"
                            if "opposite_check" in problems else ""))


def changed_board(board: chess.Board, req: dict) -> chess.Board:
    """The position with the changes that `setup` asks for."""
    board = read_fen(req["fen"]) if req.get("fen") else board.copy(stack=False)
    remove, put = split_list(req.get("remove")), split_list(req.get("put"))
    if not (remove or put or req.get("turn") or req.get("fen")):
        raise ChessError("say what to change: --remove, --put, --turn or --fen")
    for square in remove:
        if square.lower() not in chess.SQUARE_NAMES:
            raise ChessError(f"{square!r} isn't a square")
        if board.remove_piece_at(chess.parse_square(square.lower())) is None:
            raise ChessError(f"there is nothing on {square}")
    for item in put:
        if not re.fullmatch(r"[KQRBNPkqrbnp][a-h][1-8]", item):
            raise ChessError(f"{item!r} isn't a piece and its square, like Nf5 (white) or nf5 (black)")
        board.set_piece_at(chess.parse_square(item[1:]), chess.Piece.from_symbol(item[0]))
    if req.get("turn"):
        board.turn = req["turn"] == "white"
    board.castling_rights = board.clean_castling_rights()
    if not board.has_legal_en_passant():
        board.ep_square = None
    check_legal(board, IMPOSSIBLE)
    return board


# --------------------------------------------------------------------------- the board

def when_free(action):
    """Do something with a file, and try again for a moment if another program has it: on Windows, a file can't be
    replaced while somebody reads it, nor read while it's being replaced."""
    for _ in range(20):
        try:
            return action()
        except PermissionError:
            time.sleep(0.05)
    return action()


class Live:
    """What is on the board. Every method that changes it holds the lock and wakes the pages."""

    def __init__(self):
        self.changed = threading.Condition(threading.RLock())
        self.rev = 0
        self.events: list[dict] = []   # what the user did that the agent hasn't read
        self.event_count = 0
        self.ask: str | None = None    # "sent" or "read": the user's last question
        self.watcher: str | None = None
        self.watch_seen = 0.0
        self.printed = 0.0             # when the watcher last printed something
        self.last_user = time.time()   # when the user last did something
        self.button = ""               # the label of the button that asks if they have got it
        self.acts = self.presses = 0   # what interrupts a pause, and what ends it early
        self.load({})

    # ---- what the user and the agent do

    def bump(self) -> None:
        self.rev += 1
        self.changed.notify_all()

    def load(self, req: dict) -> dict:
        path = Path(req["path"]) if req.get("path") else None
        text, fen = req.get("text"), req.get("fen")
        if text is not None and re.fullmatch(r"\s*([1-8a-zA-Z]+/){7}[1-8a-zA-Z]+(\s+\S+){0,5}\s*", text):
            fen, text = text.strip(), None
        if text is not None and not text.strip():
            text = None
        file = None
        if path is not None:
            index = req.get("game") or 1
            game = load_game(str(path), index)
            if OWN_FILE.fullmatch(path.name) and games_in(path) == 1:
                file = path
        elif text is not None:
            game = chess.pgn.read_game(io.StringIO(text))
            if game is None or (not game.variations and "FEN" not in game.headers):
                raise ChessError("this isn't a FEN or a PGN with moves")
            if game.errors:
                raise ChessError(f"this PGN has a mistake: {game.errors[0]}")
        else:
            game = chess.pgn.Game()
            if fen:
                board = read_fen(fen)
                check_legal(board)
                game.setup(board)
        tree = Tree(game)
        # The board starts where asked; from a game with no --at, at the beginning.
        current = tree.find(req.get("at") or "start")
        folder = file.parent if file else save_folder(path, text, game.board().fen())
        with self.changed:
            self.tree, self.current, self.hidden = tree, current, set()
            self.new_board()
            self.behind: tuple | None = None  # the game, while a what-if is on the board
            self.file = file or free_file(folder)
            self.earlier = sorted(p.as_posix() for p in folder.glob("board*.pgn") if p != self.file)
            self.drawn: list[Arrow] = []
            self.pointed: tuple[list, list] = ([], [])
            side = user_color(game)
            default = {chess.WHITE: "white", chess.BLACK: "black"}.get(
                side, "white" if path or text else ("white" if game.board().turn else "black"))
            self.orientation = ("black" if req.get("flip") else
                                game_meta(str(path) if path else None).get("orientation") or default)
            self.ask = None
            self.button = ""
            if req.get("hide"):
                self.hidden = set(tree.below(current))
            if req.get("by") == "user":
                self.event("load", "they opened something else: earlier names such as n5 are gone")
            self.bump()
        return {}

    def title(self) -> str:
        h = self.tree.game.headers
        if h.get("Event", "?").startswith("What if"):
            return h["Event"]
        players = [h.get(k, "?") for k in ("White", "Black")]
        return " – ".join(players) if players != ["?", "?"] else "Board"

    def setup(self, req: dict) -> dict:
        """A second board, with the pieces changed. The game waits behind it."""
        with self.changed:
            name = self.tree.find(req["at"]) if req.get("at") else self.current
            board = changed_board(self.tree.boards[name], req)
            game = chess.pgn.Game()
            game.setup(board)
            game.headers["Event"] = (self.title() if self.behind else
                                     f"What if: {self.title()}, {self.tree.label(name)}")
            if not self.behind:
                self.behind = (self.tree, self.current, self.hidden, self.file, self.earlier)
            file = free_file(self.file.parent, "what-if")
            self.tree, self.hidden, self.file, self.earlier = Tree(game, "x"), set(), file, []
            self.show_other("x0")
        return {}

    def back(self, req: dict) -> dict:
        with self.changed:
            if not self.behind:
                raise ChessError("there is no other board to go back to")
            self.tree, current, self.hidden, self.file, self.earlier = self.behind
            self.behind = None
            self.show_other(current)
            if req.get("by") == "user":
                self.event("back", "from the what-if to the game")
                self.changed.notify_all()
        return {}

    def new_board(self) -> None:
        """Names start again in each game, so the page needs this to know that it's another one. Not a
        count, because the page stays open when the server starts again."""
        self.board_id = secrets.token_hex(8)

    def show_other(self, name: str) -> None:
        self.new_board()
        self.current, self.drawn, self.pointed = name, [], ([], [])
        self.ask, self.button = None, ""
        self.bump()

    def move_to(self, name: str) -> None:
        if name != self.current:
            self.drawn, self.pointed = [], ([], [])
        self.current = name

    def go(self, req: dict) -> dict:
        with self.changed:
            name = self.tree.find(req["at"]) if req.get("at") else self.current
            if req.get("by") == "user":
                if name in self.hidden:
                    raise ChessError("that move is hidden")
                if name != self.current:
                    self.move_to(name)
                    self.event("go")
            else:
                self.hidden = set(self.tree.below(name)) if req.get("hide") else set()
                self.ask = None
                self.button = ""
            self.move_to(name)
            self.bump()
        return {}

    def play(self, req: dict) -> dict:
        user = req.get("by") == "user"
        with self.changed:
            start = name = self.tree.find(req["at"]) if req.get("at") else self.current
            names = []
            board = self.tree.boards[name]
            moves = []
            for token in re.split(r"[,\s]+", req["moves"].strip()):  # check them all before adding any
                token = re.sub(r"^\d+\.+", "", token)
                if token:
                    moves.append(self.parse(board, token))
                    board = board.copy(stack=False)
                    board.push(moves[-1])
            if not moves:
                raise ChessError("no moves given")
            where = "end" if user else str(req.get("open") or "end")
            if where not in ("start", "end", "stay") and not (where.isdigit() and int(where) <= len(moves)):
                raise ChessError(f"--open must be end, start, stay or 0 to {len(moves)}")
            before = self.tree.count
            for move in moves:
                name = self.tree.play(name, move, user)
                names.append(name)
            new = self.tree.count != before
            hidden = start in self.hidden
            if hidden:  # a line that prepares the answer to an exercise: it would give it away
                self.hidden |= set(names)
            else:
                self.hidden -= set(names)
                if where != "stay":
                    shown = {"start": 0, "end": len(names)}.get(where)
                    self.move_to([start, *names][int(where) if shown is None else shown])
                    if not user:
                        self.button = ""
            if new:
                self.save()
            if user:
                self.event("move", new=new)
            else:
                self.ask = None
            self.bump()
            return {"names": [[n, self.tree.label(n)] for n in names], "hidden": hidden}

    @staticmethod
    def parse(board: chess.Board, token: str) -> chess.Move:
        if token.lower() in ("pass", "--"):
            if board.is_check():
                raise ChessError("a side that is in check can't pass")
            return chess.Move.null()
        if re.fullmatch(r"([a-h][1-8]){2}[qrbn]?", token):
            with contextlib.suppress(ValueError):  # also reads castling onto the rook, e1h1
                return board.parse_uci(token)
        return parse_move(board, token)

    def note(self, req: dict) -> dict:
        arrows, icons = pointers(req)
        signs = None if req.get("sign") is None else parse_signs(req["sign"])
        title = " ".join((req.get("title") or "").split())
        if len(title) > MAX_TITLE or re.search(r"[\[\]{}]", title):
            raise ChessError(f"a title has at most {MAX_TITLE} characters, and no brackets")
        with self.changed:
            name = self.tree.find(req["at"]) if req.get("at") else self.current
            node = self.tree.nodes[name]
            if signs and node.parent is None:
                raise ChessError("a sign goes on a move, and this is the first position")
            if signs is None or req.get("text") or arrows or icons or title:
                set_note(node, req.get("text") or "", arrows, icons, title)
            if signs is not None:
                set_signs(node, signs)
            self.save()
            self.ask = None
            self.bump()
            return {"names": [[name, self.tree.label(name)]], "hidden": name in self.hidden}

    def point(self, req: dict) -> dict:
        """The agent's arrows and icons for now. They go away when the position changes."""
        pointed = pointers(req)
        with self.changed:
            if req.get("at") and self.tree.find(req["at"]) != self.current:
                raise ChessError(f"the board is at {self.current}, {self.tree.label(self.current)}, by now")
            self.pointed = pointed
            self.ask = None
            self.bump()
            return {"names": [[self.current, self.tree.label(self.current)]]}

    def confirm(self, req: dict) -> dict:
        """A button for the user to say that they are ready to go on."""
        label = " ".join((req.get("label") or "").split())
        if len(label) > MAX_BUTTON:
            raise ChessError(f"the button has room for {MAX_BUTTON} characters")
        with self.changed:
            self.button = label
            self.bump()
        return {}

    def confirmed(self, req: dict) -> dict:
        with self.changed:
            if self.button:
                label, self.button = self.button, ""
                self.presses += 1
                self.event("ok", f'they pressed "{label}"')
                self.bump()
        return {}

    def pause(self, req: dict) -> dict:
        """Wait up to POLL seconds of a pause. `since` is where it began."""
        end = time.time() + min(req["seconds"], POLL)
        with self.changed:
            since = req.get("since") or [self.acts, self.presses]
            while [self.acts, self.presses] == since and (left := end - time.time()) > 0:
                self.changed.wait(left)
            return {"since": since, "acted": self.acts != since[0], "pressed": self.presses != since[1]}

    def delete(self, req: dict) -> dict:
        with self.changed:
            name = self.tree.find(req["at"])
            gone = {name, *self.tree.below(name)}
            label = self.tree.label(name)
            parent = self.tree.delete(name)
            self.hidden -= gone
            if self.current in gone:
                self.move_to(parent)
            self.save()
            self.event("delete", f"deleted {name}, {label}, and what followed it")
            self.bump()
        return {}

    def draw(self, req: dict) -> dict:
        """The user's arrows. They come with the position they were drawn on, because the board
        may have moved on before they arrived."""
        with self.changed:
            if req.get("at") == self.current and req.get("board", self.board_id) == self.board_id:
                drawn = [parse_annotation(s, "green") for s in split_list(req.get("shapes"))]
                if drawn != self.drawn:
                    self.drawn = drawn
                    self.event("draw", "" if drawn else "erased the arrows")
                    self.changed.notify_all()
        return {}

    def flip(self, req: dict) -> dict:
        with self.changed:
            self.orientation = "black" if self.orientation == "white" else "white"
            self.event("flip", f"{self.orientation} at the bottom")
            self.bump()
        return {}

    def reveal(self, req: dict) -> dict:
        with self.changed:
            self.hidden = set()
            self.event("reveal", "they can see the hidden moves now")
            self.bump()
        return {}

    def question(self, req: dict) -> dict:
        with self.changed:
            self.ask = "sent"
            self.event("ask", " ".join(str(req.get("text") or "").split())[:2000])
            self.bump()
        return {}

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(f"{self.tree.game}\n\n", encoding="utf-8", newline="\n")
        when_free(lambda: os.replace(tmp, self.file))

    # ---- the agent listening

    def event(self, kind: str, text: str = "", new: bool = False) -> None:
        name, tree = self.current, self.tree
        if kind not in ("ok", "flip", "page"):
            self.acts += 1
        steps = [name]
        last = self.events[-1] if self.events else None
        if last and last["kind"] == kind and (kind == "go" or (kind == "draw" and last["at"] == name)):
            self.events.pop()  # one event for all the steps, or for the arrows as they are now
            steps = [*last["steps"], name]
        board = tree.boards[name]
        line = f"{kind.upper()} at {name}, {tree.label(name)}"
        if kind == "move":
            line += (" (new)" if new else
                     " (the main line's move)" if tree.nodes[name].is_mainline() else " (already in a side line)")
        if len(steps) > 1 and kind == "go":
            line += f" (through {' '.join(steps[:-1])})"
        if self.drawn:
            line += f" | drawn: {' '.join(map(shape, self.drawn))}"
        line += f" | FEN: {board.fen()}"
        if kind == "ask":
            line += f" | {text or '(no text: they want to know about this position)'}"
        elif text:
            line += f" | {text}"
        self.event_count += 1
        # A new id each time: the watcher may be printing the one this replaces.
        self.events.append({"id": self.event_count, "kind": kind, "line": line, "at": name, "steps": steps,
                            "time": time.time()})
        old = [e for e in self.events[:-KEPT] if e["kind"] == "ask"]
        self.events = old + self.events[-KEPT:]

    def watch(self, req: dict) -> dict:
        """Register a watcher. It takes over from an earlier one, which may be left over."""
        with self.changed:
            self.watcher = req["id"]
            self.watch_seen = time.time()
            self.bump()
        return {}

    def unwatch(self, req: dict) -> dict:
        with self.changed:
            if self.watcher == req["id"]:
                self.watcher = None
                self.bump()
            return {"quiet": int(time.time() - self.last_user)}

    def next(self, req: dict) -> dict:
        """What the watcher should print. It stays in the queue until `ack` says it was printed."""
        end = time.time() + POLL
        with self.changed:
            while self.watcher == req["id"]:
                now = self.watch_seen = time.time()
                settled = self.events and (max(self.events[-1]["time"] + SETTLE, self.printed + PAUSE) if all(
                    e["kind"] in ("move", "go", "draw", "flip") for e in self.events) else now)
                if settled and settled <= now:
                    return {"events": self.events}
                if now >= end:
                    return {"events": []}
                self.changed.wait(min(1, max(0.01, min(end, settled or end) - now)))
            return {"replaced": True}

    def ack(self, req: dict) -> dict:
        with self.changed:
            self.events = [e for e in self.events if e["id"] > req["id"]]
            self.printed = time.time()
            if self.ask == "sent" and not any(e["kind"] == "ask" for e in self.events):
                self.ask = "read"
            self.bump()
        return {}

    # ---- what they see

    def watching(self) -> bool:
        return self.watcher is not None and time.time() - self.watch_seen < POLL

    def page(self) -> dict:
        """Everything the page shows. Hidden moves aren't sent."""
        tree, name = self.tree, self.current
        node, board, h = tree.nodes[name], tree.boards[name], tree.game.headers
        dests: dict[str, list[str]] = {}
        for move in board.legal_moves:
            to = [chess.square_name(move.to_square)]
            if board.is_castling(move):  # onto the king's square, or the rook's, as on Lichess
                rook = chess.BB_CORNERS & chess.BB_RANKS[chess.square_rank(move.from_square)]
                kingside = board.is_kingside_castling(move)
                if not board.chess960:
                    to += [chess.square_name(s) for s in chess.SquareSet(rook)
                           if (chess.square_file(s) == 7) == kingside]
            here = dests.setdefault(chess.square_name(move.from_square), [])
            here += [t for t in to if t not in here]
        opening = opening_name(node.board())
        moves = []
        for n, nd in tree.nodes.items():
            if nd.parent is not None and n not in self.hidden:
                before = tree.boards[tree.names[nd.parent]]
                moves.append({"id": n, "parent": tree.names[nd.parent], "san": tree.sans[n],
                              "number": before.fullmove_number, "white": before.turn,
                              "signs": "".join(SYMBOLS.get(s, s) for s in node_signs(nd)), "user": n in tree.user,
                              "note": bool(clean_comment(nd) or node_title(nd)),
                              "order": nd.parent.variations.index(nd)})
        outcome, end = board.outcome(), ending(board, node)
        signs = node_signs(node)
        arrows, icons = self.pointed
        return {
            "rev": self.rev, "theme": theme.version(), "title": self.title(), "behind": bool(self.behind),
            "board": self.board_id, "current": name, "moves": moves, "orientation": self.orientation,
            "fen": board.fen(), "turn": "white" if board.turn else "black", "check": board.is_check(),
            "last": [chess.square_name(s) for s in (node.move.from_square, node.move.to_square)] if node.move else [],
            "dests": dests, "note": clean_comment(node), "heading": node_title(node),
            "arrows": [shape(a) for a in [*node.arrows(), *arrows]],
            "drawn": [shape(a) for a in self.drawn],
            "sign": SYMBOLS.get(signs[0], signs[0]) if signs else "",
            "glyphs": [[chess.square_name(s), name, place] for s, name, place in
                       glyphs(board, node.move, signs, [*node_icons(node), *icons], end)],
            "opening": f"{opening['eco']} {opening['name']}" if opening else "",
            "ended": f"{outcome.termination.name.capitalize().replace('_', ' ')}, {outcome.result()}" if outcome
                     else f"{end.text}, {h['Result']}" if end else "",
            "hidden": bool(self.hidden), "can_delete": tree.can_delete(name), "ask": self.ask,
            "confirm": self.button,
            "watching": self.watching(),
            "lichess": analysis_link(node.board(), self.orientation == "white"),
            "file": self.file.as_posix() if self.file.exists() else "",
        }

    def show(self, req: dict) -> dict:
        """The board as text, for the agent."""
        with self.changed:
            tree, name = self.tree, self.current
            node, board = tree.nodes[name], tree.boards[name]
            out = [f"On the board: {name}, {'after ' if node.parent else ''}{tree.label(name)}, "
                   f"{'White' if board.turn else 'Black'} to move, {self.orientation} at the bottom",
                   f"FEN: {board.fen()}"]
            if self.behind:
                out.append(f"This is a what-if. The game waits behind it at {self.behind[1]}: live_board.py back")
            if node.parent is not None and not node.is_mainline():
                out.append(f"Moves to it: {tree.path(name)}")
            drawn = [*map(shape, node.arrows()), *map(icon, node_icons(node))]
            if clean_comment(node) or drawn:
                out.append(f"Note: {clean_comment(node)} {' '.join(drawn)}".rstrip())
            if node_title(node):
                out.append(f"Title of the note: {node_title(node)}")
            if node_signs(node):
                out.append(f"Signs: {' '.join(node_signs(node))}")
            if end := ending(board, node):
                out.append(f"The game ended here: {end.text}")
            if any(self.pointed):
                out.append(f"You point at: {' '.join([*map(shape, self.pointed[0]), *map(icon, self.pointed[1])])}")
            if self.button:
                out.append(f'Button they haven\'t pressed: "{self.button}"')
            if self.drawn:
                out.append(f"The user drew: {' '.join(map(shape, self.drawn))}")
            main = list(tree.game.mainline())
            out.append(f"Main line: {tree.line(main) or 'no moves yet'}")
            if main:
                user = [n for n in tree.user if tree.nodes[n].is_mainline()]
                out.append(f"  ({tree.names[main[0]]} to {tree.names[main[-1]]}"
                           + (f"; the user played {', '.join(user)} here" if user else "") + ")")
            sides = []
            for n, nd in tree.nodes.items():
                if nd.parent is not None and nd.parent.variations[0] is not nd:
                    line = [nd]
                    while line[-1].variations:
                        line.append(line[-1].variations[0])
                    text = " ".join(f"{tree.names[x]} {tree.label(tree.names[x])}"
                                    + (" (user)" if tree.names[x] in tree.user else "") for x in line)
                    sides.append(f"  after {tree.names[nd.parent]} ({tree.label(tree.names[nd.parent])}): {text}")
            if sides:
                out += ["Side lines:", *sides]
            if self.hidden:
                out.append(f"Hidden from the user: {len(self.hidden)} moves")
            out.append(f"Saved in: {self.file.as_posix()}" if self.file.exists() else
                       f"Not saved yet: nothing was added (it will go in {self.file.as_posix()})")
            if self.earlier:
                out.append(f"Earlier boards here: {', '.join(self.earlier)}")
            if self.events:
                out += ["What the user did since you last looked:", *(f"  {e['line']}" for e in self.events)]
                self.ack({"id": self.event_count})
            return {"text": "\n".join(out)}


# --------------------------------------------------------------------------- the server

USER_ACTIONS = {"go", "play", "load", "delete", "draw", "flip", "reveal", "question", "confirmed", "back"}
AGENT_ACTIONS = {"go", "play", "load", "note", "point", "confirm", "pause", "setup", "back", "show",
                 "watch", "unwatch", "next", "ack"}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let two servers share one port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, port: int = 0, key: str | None = None):
        self.live = Live()
        self.key = key or secrets.token_urlsafe(18)
        self.pages = 0
        self.last_page = time.time()
        self.stopping = threading.Event()
        super().__init__(("127.0.0.1", port), Handler)

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a closed tab isn't an error
            super().handle_error(request, client_address)

    def tick(self) -> None:
        """Tell the pages when the agent stops listening, and stop when nobody needs this."""
        was, shown, steady = False, False, 0
        look = theme.version()
        while not self.stopping.wait(1):
            now = self.live.watching()
            if look != (look := theme.version()):  # the page shows it at once
                with self.live.changed:
                    self.live.bump()
            # Only after a few seconds, so that reloading the page isn't closing it.
            steady = steady + 1 if bool(self.pages) != shown else 0
            if steady >= 3:
                shown, steady = not shown, 0
                with self.live.changed:
                    self.live.event("page", "the user opened the page" if shown else "the user closed the page")
                    self.live.changed.notify_all()
            if now != was:
                was = now
                with self.live.changed:
                    self.live.bump()
            if self.pages or now:
                self.last_page = time.time()
            elif time.time() - self.last_page > IDLE:
                self.stop()

    def stop(self) -> None:
        self.stopping.set()
        with self.live.changed:
            self.live.changed.notify_all()
        threading.Thread(target=self.shutdown, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def answer(self, code: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.common_headers()
        self.end_headers()
        self.wfile.write(body)

    def common_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")  # the address has the key
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'")

    def json(self, code: int, data: dict) -> None:
        self.answer(code, json.dumps(data).encode("utf-8"))

    def local(self) -> bool:
        """Refuse other host names: a website could point its own at this computer."""
        port = self.server.server_address[1]
        if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return True
        self.json(403, {"error": "wrong host"})
        return False

    def allowed(self, key: str | None) -> bool:
        if secrets.compare_digest((key or "").encode(), self.server.key.encode()):
            return True
        self.json(403, {"error": "wrong key"})
        return False

    def do_GET(self) -> None:
        if not self.local():
            return
        url = urllib.parse.urlsplit(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            self.answer(200, (WEB / name).read_bytes(), kind)
        elif url.path == "/theme.css":
            look = theme.current(note=False)
            css = "\n".join((look.page_css(), look.board_css(), look.style))
            self.answer(200, css.encode("utf-8"), "text/css; charset=utf-8")
        elif url.path == "/stream":
            if self.allowed(urllib.parse.parse_qs(url.query).get("key", [""])[0]):
                self.stream()
        else:
            self.json(404, {"error": "not found"})

    def stream(self) -> None:
        """Send the page the whole state each time it changes (server-sent events)."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.common_headers()
        self.end_headers()
        self.close_connection = True
        live, sent = self.server.live, -1
        with live.changed:
            self.server.pages += 1
        try:
            while not self.server.stopping.is_set():
                with live.changed:
                    if live.rev == sent:
                        live.changed.wait(2)
                    fresh = live.rev != sent
                    sent = live.rev
                    data = json.dumps(live.page()) if fresh else None
                # The empty message is how a closed page is noticed.
                self.wfile.write(f"data: {data}\n\n".encode("utf-8") if fresh else b": \n\n")
                self.wfile.flush()
            self.wfile.write(b"event: closed\ndata: {}\n\n")
        except OSError:
            pass
        finally:
            with live.changed:
                self.server.pages -= 1

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self.close_connection = True
            self.json(413, {"error": "too long"})
            return
        body = self.rfile.read(length)
        if not self.local() or not self.allowed(self.headers.get("X-Key")):
            return
        who, _, action = self.path.strip("/").partition("/")
        live = self.server.live
        try:
            req = json.loads(body or b"{}")
            req["by"] = who
            if who == "agent" and action == "ping":
                self.json(200, {"pages": self.server.pages})
            elif who == "agent" and action == "close":
                self.json(200, {"file": live.file.as_posix() if live.file.exists() else ""})
                self.server.stop()
            elif action in {"user": USER_ACTIONS, "agent": AGENT_ACTIONS}.get(who, ()):
                if who == "user":
                    live.last_user = time.time()
                    req.pop("path", None)  # a page sends text, not the name of a file to read
                self.json(200, getattr(live, action)(req))
            else:
                self.json(404, {"error": "not found"})
        except (ChessError, OSError) as e:
            if isinstance(e, ConnectionError):
                raise
            self.json(400, {"error": str(e)})
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.json(400, {"error": f"bad request: {e!r}"})


def serve() -> int:
    """The background process. It keeps its port and key from last time, so that a page left
    open finds it again."""
    last = read_state() or {}
    try:
        server = Server(last.get("port", 0), last.get("key"))
    except OSError:  # another program has the port now
        server = Server(0, last.get("key"))
    port = server.server_address[1]
    write_state({"port": port, "key": server.key, "pid": os.getpid()})
    threading.Thread(target=server.tick, daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.2)
        time.sleep(0.5)  # let the pages hear that it closed
    finally:
        server.server_close()
        write_state({"port": port, "key": server.key, "pid": None})
    return 0


# --------------------------------------------------------------------------- the commands

def read_state() -> dict | None:
    try:
        return json.loads(when_free(lambda: STATE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def write_state(state: dict) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8", newline="\n")
    when_free(lambda: os.replace(tmp, STATE))


class NotOpen(ChessError):
    pass


def call(action: str, req: dict | None = None, timeout: float = 20) -> dict:
    """Send a command to the running board."""
    state = read_state()
    if not state or not state.get("pid"):
        raise NotOpen("no board is open: live_board.py open")
    request = urllib.request.Request(
        f"http://127.0.0.1:{state['port']}/agent/{action}", data=json.dumps(req or {}).encode("utf-8"),
        headers={"X-Key": state["key"], "Content-Type": "application/json"})
    # Never through a proxy: it's this computer.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            message = json.loads(e.read())["error"]
        except (OSError, ValueError, KeyError, TypeError):
            message = None
        if message in (None, "wrong key", "wrong host") or e.code not in (400, 413):
            raise NotOpen("no board is open: live_board.py open") from None  # another program's port
        raise ChessError(message) from None
    except TimeoutError:
        raise ChessError("the board isn't answering") from None
    except (OSError, ValueError) as e:
        if isinstance(getattr(e, "reason", None), TimeoutError):
            raise ChessError("the board isn't answering") from None
        raise NotOpen("no board is open: live_board.py open") from None


def start_server() -> None:
    need()
    FOLDER.mkdir(parents=True, exist_ok=True)
    old = read_state()
    if old:
        write_state({**old, "pid": None})
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                                   | subprocess.CREATE_NO_WINDOW)
    else:
        kwargs["start_new_session"] = True
    with open(FOLDER / "log.txt", "a", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve"], stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, close_fds=True, **kwargs)
    deadline = time.time() + 30
    while time.time() < deadline and proc.poll() is None:
        with contextlib.suppress(NotOpen):
            call("ping")
            return
        time.sleep(0.1)
    raise ChessError(f"the board didn't start: see {FOLDER / 'log.txt'}")


def cmd_open(opts) -> int:
    need()
    theme.current()  # if it has a mistake, this says so
    if opts.pgn and opts.fen:
        raise ChessError("give a PGN file or --fen, not both")
    req = {"path": os.path.abspath(opts.pgn) if opts.pgn else None, "fen": opts.fen, "game": opts.game,
           "at": opts.at, "flip": opts.flip, "hide": opts.hide}
    waited = False
    try:
        call("ping")
    except NotOpen:
        waited = read_state() is not None
        start_server()
    call("load", req)
    state = read_state()
    url = f"http://127.0.0.1:{state['port']}/?key={state['key']}"
    deadline = time.time() + (PAGE_WAIT if waited else 0)
    while not (pages := call("ping")["pages"]) and time.time() < deadline:
        time.sleep(0.25)
    print(f"Board: {url}")
    if pages:
        print("It's already open in the browser.")
    else:
        print("Nobody has it open yet: give the user the address.")
    print(call("show")["text"])
    return 0


def cmd_watch(opts) -> int:
    me = secrets.token_hex(8)
    call("watch", {"id": me})
    deadline = time.time() + opts.minutes * 60
    try:
        while time.time() < deadline:
            answer = call("next", {"id": me}, timeout=POLL + 20)
            if answer.get("replaced"):
                return 0  # another watch took over
            events = answer["events"]
            if events and all(e["kind"] in ("move", "go", "draw", "flip") for e in events):
                quiet = time.time() - events[-1]["time"]
                if quiet < opts.wait:  # they stay in the queue, and more may join them
                    time.sleep(min(1, opts.wait - quiet))
                    continue
            for event in events:
                print(event["line"], flush=True)
                call("ack", {"id": event["id"]})
        quiet = call("unwatch", {"id": me})["quiet"] // 60
    except NotOpen:
        print("CLOSED: the board was closed", flush=True)
        return 0
    print(f"STOPPED after {opts.minutes:g} minutes. The user last touched the board {quiet} min ago: "
          + ("start watch again" if quiet < 10 else
             "don't start watch again until they are back"), flush=True)
    return 0


def cmd_pause(opts) -> int:
    deadline, since = time.time() + opts.seconds, None
    while (left := deadline - time.time()) > 0:
        answer = call("pause", {"seconds": left, "since": since}, timeout=POLL + 20)
        since = answer["since"]
        if answer["acted"]:
            print("CUT SHORT: the user did something on the board. Read it (watch or show) before moving it")
            return 1
        if answer["pressed"]:
            print("They pressed the button")
            return 0
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    # "serve" is the background process itself, started by "open": left out of the help.
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{open,show,go,play,note,watch,close}")
    sub.add_parser("serve")
    p = sub.add_parser("open", help="start the board, or change what it shows, and print its address")
    p.add_argument("pgn", nargs="?", help="PGN file (default: the starting position)")
    p.add_argument("--fen", help="a position instead of a PGN")
    p.add_argument("--game", type=int, default=1, help="which game in a multi-game PGN (1-based)")
    p.add_argument("--at", help="show this position first (default: the first one)")
    p.add_argument("--hide", action="store_true", help="hide the moves after it")
    p.add_argument("--flip", action="store_true",
                   help="Black at the bottom (default: the side the user played, or the side to move of a FEN)")
    sub.add_parser("show", help="print the position on the board, the moves and any unread question")
    p = sub.add_parser("go", help="show another position")
    p.add_argument("at", help="start, end, 12w, 12b, a ply number, or a name such as n87")
    p.add_argument("--hide", action="store_true", help="hide the moves after it")
    p = sub.add_parser("play", help="add a line of moves")
    p.add_argument("moves", help="SAN or UCI, space or comma separated, e.g. 'Qh5 g6 Qxe5+'; \"pass\" passes")
    p.add_argument("--at", help="play them from here (default: the position on the board)")
    p.add_argument("--open", default="end", metavar="end|start|N|stay",
                   help="then show the end of the line (default), the position before it, the one "
                        "after its first N moves, or stay where the board is")
    p = sub.add_parser("setup", help="what if? A second board, with the pieces changed")
    p.add_argument("--at", help="start from here (default: the position on the board)")
    p.add_argument("--fen", help="start from this position instead")
    p.add_argument("--remove", action="append", metavar="SQUARES", help="take these off, e.g. d5,f7")
    p.add_argument("--put", action="append", metavar="PIECES",
                   help="put these on, e.g. Nf5 for a white knight, nf5 for a black one")
    p.add_argument("--turn", choices=("white", "black"), help="who is to move")
    sub.add_parser("back", help="from the what-if back to the game")
    pointing = argparse.ArgumentParser(add_help=False)
    pointing.add_argument("--arrow", action="append", help="arrow like e2e4 or e2e4:red (repeatable)")
    pointing.add_argument("--mark", action="append", help="circled square like f7 or f7:green (repeatable)")
    pointing.add_argument("--icon", action="append", help="icon on a piece, like f6:pin (repeatable)")
    p = sub.add_parser("point", parents=[pointing], help="point at things until the position changes")
    p.add_argument("--at", help="only if this is still the position on the board")
    p = sub.add_parser("note", parents=[pointing], help="write the note next to a move")
    p.add_argument("text", nargs="?", default="", help="the note (default: none, only what you point at)")
    p.add_argument("--at", help="the move it's about (default: the position on the board)")
    p.add_argument("--sign", action="append", help="sign on the move, like ?? or zugzwang (repeatable)")
    p.add_argument("--title", help="the heading of the note, next to the board")
    p = sub.add_parser("pause", help="give the user time to look; it fails if they do something meanwhile")
    p.add_argument("seconds", type=float)
    p = sub.add_parser("confirm", help="show a button for the user to press when they are ready to go on")
    p.add_argument("label", nargs="?", default="Got it", help='what it says (default "Got it"; "" removes it)')
    p = sub.add_parser("watch", help="print what the user does and asks, as it happens")
    p.add_argument("--wait", type=float, default=0, metavar="SECONDS",
                   help="wait until they stop playing and stepping for this long (default: about 1), "
                        "to comment on several moves at once")
    p.add_argument("--minutes", type=float, default=WATCH_MINUTES, help=f"then stop (default {WATCH_MINUTES})")
    sub.add_parser("close", help="stop the board (what was added is already saved)")
    opts = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # questions and notes can be in any language
            stream.reconfigure(encoding="utf-8")

    try:
        if opts.cmd == "serve":
            return serve()
        if opts.cmd == "open":
            return cmd_open(opts)
        if opts.cmd == "watch":
            return cmd_watch(opts)
        if opts.cmd == "pause":
            return cmd_pause(opts)
        if opts.cmd == "show":
            print(call("show")["text"])
        elif opts.cmd == "setup":
            call("setup", {"at": opts.at, "fen": opts.fen, "remove": opts.remove, "put": opts.put, "turn": opts.turn})
            print(call("show")["text"])
        elif opts.cmd == "back":
            call("back")
            print(call("show")["text"])
        elif opts.cmd == "confirm":
            call("confirm", {"label": opts.label})
            print(f'the button says "{opts.label}"' if opts.label.strip() else "no button")
        elif opts.cmd == "go":
            call("go", {"at": opts.at, "hide": opts.hide})
            print(call("show")["text"])
        elif opts.cmd == "play":
            answer = call("play", {"moves": opts.moves, "at": opts.at, "open": opts.open})
            print("  ".join(f"{n} {label}" for n, label in answer["names"]))
            if answer["hidden"]:
                print("(hidden, like the move they start from: the board didn't move)")
        elif opts.cmd == "point":
            answer = call("point", {"at": opts.at, "arrows": opts.arrow, "marks": opts.mark, "icons": opts.icon})
            (name, label), = answer["names"]
            print(f"{'pointing' if opts.arrow or opts.mark or opts.icon else 'erased'} at {name}, {label}")
        elif opts.cmd == "note":
            answer = call("note", {"text": opts.text, "at": opts.at, "arrows": opts.arrow, "marks": opts.mark,
                                   "icons": opts.icon, "sign": opts.sign, "title": opts.title})
            (name, label), = answer["names"]
            print(f"noted at {name}, {label}"
                  + (" (hidden: the user sees it when they find the move)" if answer["hidden"] else ""))
        elif opts.cmd == "close":
            file = call("close")["file"]
            deadline = time.time() + 5  # until it has gone: an `open` right after this would clash with it
            while (read_state() or {}).get("pid") and time.time() < deadline:
                time.sleep(0.1)
            print(f"closed; saved in {file}" if file else "closed; nothing had been added")
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
