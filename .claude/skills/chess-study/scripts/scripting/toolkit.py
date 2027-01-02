#!/usr/bin/env python3
"""Tools for your own scripts about chess: search games for positions and patterns, and edit PGNs.

Read first:
- A pattern only finds what it describes. Try it first on a position that it must find and on one that it
  must not, above all before you say that something never happened.
- Tell the user what you searched for, not only what it's called (a pinned knight isn't always a
  problem), in how many games, and what was left out.

It's a Python module. Start your script with these lines, then run it with python as any other:
  import sys; sys.path.insert(0, "<the folder of this file>")
  from toolkit import *
For a quick question there is no need for a file: toolkit.py -c runs code with that import already done.
Both bring everything below, and python-chess (`chess`), which has the rest: legal moves, SAN, attacks,
checks, pins, trees of variations. Don't write chess rules by hand.

Examples:
  toolkit.py -c "show(search(lambda p: match(p.board, 'Ra-h7'), 'me', result='loss', first=True))"

  # Have I been here before, by any order of moves?
  show(find_position("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "me"))

  # My blitz losses where a rook of either side was on the 7th, once per game
  show(search(lambda p: match(p.board, "Ra-h7", colors=True), "me", speed="blitz", result="loss", first=True))

  # The Greek gift, for White: a pattern in moves. The text alone doesn't say that a pawn was on h7
  show(search(lambda p: p.captured == chess.PAWN and re.match(r"Bxh7\\+ Kxh7 N\\w*g5[+#]", p.line(3)), "library"))

  # Rook endgames that lasted 20 plies or more
  for g in games("me"):
      for run in runs(g.positions(), lambda p: re.fullmatch("KRP*vKRP*", material(p.board)), 20):
          print(g, run[0].at, len(run))

Games: games(*sources, **filters) gives them one by one. Sources, one or several:
- "me": the user's whole history. "lichess:<name>", "chesscom:<name>": that player's.
- "library": every history here and every game in data/games/, each game once.
- a PGN file, with any number of games.
- "db:<name>/<group>": other people's games (game_databases.py), such as "db:broadcasts/standard".
headers=lambda h: ... leaves out the games whose PGN headers don't pass, without reading their moves:
headers=lambda h: h.get("Opening", "").startswith("Scotch"). It works with every source.
The other filters are those of player_games.py list, for histories only: speed="blitz,rapid", color="white",
result="loss", since="2026-06-01", opening="Sicilian", rated_only=True, last=200... At the end it says
on stderr how many games it went through and what it left out: say so with your answer.

A game has: id, url, white, black, date, result ("1-0"), color (the side of the player whose history
it is, or of the user in a file; None if unknown), record (its entry in the history:
"result" is win, loss or draw for that player; also speed, ratings, how it ended...), pgn (python-chess's
game: headers, variations), positions(). With positions(variations=True) the positions of side lines come
too, after the main line.

A position p, from positions(), search() or find_position():
- board: a python-chess board, with the moves that led there. Copy it before you change it.
- move, san: what was played next. prev, next: the positions before and after. All None at the ends.
- piece, captured: the type of piece that moves next and of the one it takes (chess.ROOK...), or None.
- mine: whether it's the turn of the game's color. None if that isn't known.
- win: win% (0-100) of the side to move, from the evals saved in the PGN. None without one.
- at: the --at selector of the other tools ("12b": after Black's 12th move). label: "13. Qh5", the next move.
- line(n): the next n moves, as "Bxh7+ Kxh7 Ng5+", for regular expressions. Without n, all of them.
- row(): the next move as in `player_games.py moves --positions`: time spent, win% before and after...
  Print rows with json.dumps, one per line, to ask eval_many.py about them.
- link(): the game on its site at this position. game, node (python-chess's).

Searching:
- search(test, *sources, first=False, **filters): the positions where test(p) is true. first: only the
  first one of each game.
- find_position(position, *sources, colors=False, **filters): a FEN or a board. It counts what the FEN
  says: with only the pieces, any side to move and castling rights will do. colors: also with the
  colors swapped.
- runs(positions, test, at_least=1): each stretch of consecutive positions where test is true. Give it
  only one side's positions for things like checks on several of its moves in a row.
- show(positions, limit=20): prints them, with links.

Patterns, on any board. They are written as in CQL, the search language for chess games: a piece (KQRBNP
White's, kqrbnp Black's, A any of White's, a any of Black's, _ an empty square, [Qr] one or the other),
then squares (e4, a-h7, d4-6, [c4,f4]). Either can be left out.
- squares(board, "[BN]a-h5"): the squares where there is one. len() counts them.
- match(board, "Kg1 Rf1 pg3-4"): the ways in which all of them are there at once, each one a list with
  the squares of each part; empty if there is none. Two parts can be the same piece: to ask for two
  knights, use len(squares(board, "N")). It also tries the pattern: colors=True, with the colors swapped (and
  the board turned, so White's 7th is Black's 2nd); sides=True, with left and right swapped;
  shift=True, moved to anywhere on the board (a whole row or file, as in a-h7, stays whole);
  symmetry=True, in all 8 rotations and reflections, for patterns without pawns.
- rays(board, "[BRQ]", "n", "k", attack=True): pieces on one line, in that order and with nothing else
  in between, as tuples of squares. attack: the first one moves along that line. This finds
  pins; "B N q" would be a discovered attack that is ready, and "R R" doubled rooks.
- passed_pawns, isolated_pawns, doubled_pawns(board, color).
- material(board): "KRPPvKRP", White's first. same_position(a, b): by the rules, not the move numbers.
  To group many positions in the same way, use p.board.epd() as the key.

PGNs and moves:
- load_game(path), find_node(game, "12b"), and save_pgn(game, path). It won't write a source.pgn.
- add_line(node, "Qh5 g6 Qxe5+"): adds the moves after that node, as a variation if another move
  is there already, and returns the last node. Moves that are there already aren't repeated.
- comments_of(node), set_comment(node, text): use these. node.comment = ... does nothing.
- play_line(board, "Qh5 g6"): a new board after those moves ("pass" passes the turn). parse_move(board, "Qh5").
- opening_name(board), line_san(board, moves), win_percent(score).

Many games:
- One process goes through some 300 to 400 games a second, positions included. headers= is much faster.
- For tens of thousands, share the files among several processes, about as many as the computer has cores:
    from multiprocessing import Pool
    import game_databases
    def count(path):  # a named function, not a lambda, and nothing that runs outside the last block
        return sum(1 for g in games(str(path)) if any(match(p.board, "Pd4 pd5") for p in g.positions()))
    if __name__ == "__main__":
        with Pool(6) as pool:
            print(sum(pool.map(count, game_databases.files("broadcasts/standard"))))

Notes:
- Put cheap tests before board.legal_moves and p.row().
- Keep one-off scripts in a temporary folder.
"""

from __future__ import annotations

import argparse
import functools
import io
import itertools
import json
import os
import re
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import (OLD_PGN, PIECE_VALUES, ChessError, comments_of, find_node, line_san, line_tokens,  # noqa: E402
                      load_game, move_label, opening_name, parse_move, play_line, set_comment, user_color, win_percent)
import game_databases  # noqa: E402
from fetch_user import PLAYERS_DIR, my_accounts, parse_user, player_dir  # noqa: E402
from inspect_position import RAYS, doubled_pawns, isolated_pawns, passed_pawns  # noqa: E402
from links import analysis_link, game_link, game_meta  # noqa: E402
from network import FetchError  # noqa: E402
from paths import DATABASES, GAMES  # noqa: E402
from player_games import History, add_filters, apply_filters, find_pgns, move_rows  # noqa: E402
from progress import Progress  # noqa: E402

import chess  # noqa: E402
import chess.pgn  # noqa: E402

__all__ = ["Game", "Position", "games", "search", "find_position", "same_position", "runs", "show",
           "squares", "match", "rays", "passed_pawns", "isolated_pawns", "doubled_pawns", "material",
           "load_game", "find_node", "save_pgn", "add_line", "comments_of", "set_comment", "play_line", "parse_move",
           "opening_name", "line_san", "win_percent", "PIECE_VALUES", "ChessError",
           "chess", "json", "re", "sys", "Path"]

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # for the scripts: on Windows a pipe can't take every character


# --------------------------------------------------------------------------- games and positions

class Position:
    def __init__(self, game: Game, node: chess.pgn.GameNode, board: chess.Board, prev: Position | None):
        self.game, self.node, self.board, self.prev = game, node, board, prev
        self.next: Position | None = None

    def __repr__(self) -> str:
        return f"<{self.game.id} {self.at}>"

    @property
    def move(self) -> chess.Move | None:
        return self.next.node.move if self.next else None

    @functools.cached_property  # line() asks for each one several times
    def san(self) -> str | None:
        return self.board.san(self.move) if self.next else None

    @property
    def label(self) -> str | None:
        return move_label(self.board, self.move) if self.next else None

    @property
    def at(self) -> str:
        if self.prev is None:
            return "start"
        return f"{self.prev.board.fullmove_number}{'w' if self.prev.board.turn else 'b'}"

    @property
    def piece(self) -> chess.PieceType | None:
        return self.board.piece_type_at(self.move.from_square) if self.next else None

    @property
    def captured(self) -> chess.PieceType | None:
        if not self.next or not self.board.is_capture(self.move):
            return None
        return self.board.piece_type_at(self.move.to_square) or chess.PAWN  # en passant: that square is empty

    @property
    def mine(self) -> bool | None:
        return None if self.game.color is None else self.board.turn == self.game.color

    @property
    def win(self) -> float | None:
        if self.board.is_checkmate():  # the sites give it no eval
            return 0.0
        score = self.node.eval()
        return None if score is None else round(win_percent(score.pov(self.board.turn)), 1)

    def line(self, n: int | None = None) -> str:
        moves, p = [], self
        while p.next and (n is None or len(moves) < n):
            moves.append(p.san)
            p = p.next
        return " ".join(moves)

    def row(self) -> dict:
        """Only game and fen if nothing was played next, or in a side line."""
        if self.next and self.next.node.is_mainline():
            return self.game.rows()[len(self.board.move_stack)]
        return {"game": self.game.id, "fen": self.board.fen()}

    def link(self) -> str:
        white_bottom = self.game.color is not chess.BLACK
        url = game_link(self.game.pgn, self.node.ply(), white_bottom, self.game.url) if self.node.is_mainline() else None
        return url or analysis_link(self.board, white_bottom)


class Game:
    def __init__(self, id: str, pgn: chess.pgn.Game, color: chess.Color | None, record: dict | None = None,
                 url: str | None = None, text: str | None = None):
        self.id, self.pgn, self.color, self.record, self._text = id, pgn, color, record or {}, text
        self.url = url or game_link(pgn, None)
        h = pgn.headers
        self.white, self.black, self.result = h.get("White", "?"), h.get("Black", "?"), h.get("Result", "*")
        self.date = self.record.get("date", "")[:10] or (h.get("UTCDate") or h.get("Date", "?")).replace(".", "-")
        self._rows = None

    def __repr__(self) -> str:
        return f"{self.date} {self.white} - {self.black} {self.result} ({self.id})"

    def positions(self, variations: bool = False) -> list[Position]:
        """In order, the start included: the main line, and then the side lines, from the last one to the first."""
        found, todo = [], [Position(self, self.pgn, self.pgn.board(), None)]
        while todo:
            p = todo.pop()
            found.append(p)
            after = [Position(self, child, _after(p.board, child.move), p)
                     for child in p.node.variations[:None if variations else 1]]
            if after:
                p.next = after[0]
                todo += reversed(after)
        return found

    def rows(self) -> list[dict]:
        """Every move of the main line, as player_games.py moves --positions gives them."""
        if self._rows is None:
            h = self.pgn.headers
            side = {chess.WHITE: "White", chess.BLACK: "Black", None: None}[self.color]
            scores = {"1-0": "win", "0-1": "loss", "1/2-1/2": "draw"} if self.color else \
                {"1-0": "loss", "0-1": "win", "1/2-1/2": "draw"}
            other = {"White": "Black", "Black": "White"}.get(side)

            def rating(who):
                value = h.get(f"{who}Elo", "")
                return int(value) if value.isdigit() else None

            record = self.record or {
                "game_id": self.id, "date": self.date, "time_control": h.get("TimeControl"), "opening": h.get("Opening"),
                "color": side and side.lower(), "result": scores.get(self.result) if side else None,
                "rating": rating(side), "opponent_rating": rating(other),
                "variant": "standard" if type(self.pgn.board()) is chess.Board else "other"}
            self._rows = move_rows(self._text or str(self.pgn), record, positions=True)
            if self._rows is None:
                raise ChessError(f"{self.id}: its moves can't be given as rows (a variant, or an illegal move)")
        return self._rows


def _after(board: chess.Board, move: chess.Move) -> chess.Board:
    """A new board after the move. board.copy() copies each earlier move too, 10 times slower over
    a whole game; they never change, so here the boards share them."""
    new = board.copy(stack=False)
    new.move_stack = board.move_stack[:]
    new._stack = board._stack[:]
    new.push(move)
    return new


class _Reader(chess.pgn.GameBuilder):
    wanted: Callable[[chess.pgn.Headers], object] | None = None
    skipped = False

    def end_headers(self):
        self.skipped = self.wanted is not None and not self.wanted(self.game.headers)
        return chess.pgn.SKIP if self.skipped else super().end_headers()

    def result(self) -> chess.pgn.Game:
        self.game.skipped = self.skipped
        return super().result()

    def handle_error(self, error: Exception) -> None:
        self.game.errors.append(error)  # without writing each one to the log: games() counts them


def _filters(given: dict) -> argparse.Namespace:
    """The filters of player_games.py, checked by its own options."""
    class Parser(argparse.ArgumentParser):
        def error(self, message):
            raise ChessError(f"filters: {message}")

    ap = Parser(add_help=False, allow_abbrev=False)
    add_filters(ap)
    args = []
    for name, value in given.items():
        option = "--" + name.replace("_", "-")
        if value is None or value is False:
            continue
        args += [option] if value is True else [f"{option}={value}"]
    return ap.parse_args(args)


def games(*sources: str, headers: Callable[[chess.pgn.Headers], object] | None = None, **filters) -> Iterator[Game]:
    if not sources:
        raise ChessError('which games? "me", "library", "lichess:<name>", "chesscom:<name>", "db:<name>/<group>" or a PGN file')
    options = _filters(filters)  # now, not when the first game is asked for
    histories, files = [], []
    for source in sources:
        source = str(source)
        if source in ("me", "library"):
            mine = list(my_accounts().items())
            if source == "me" and not mine:
                raise ChessError("no accounts in data/knowledge/profile.json (see fetch_user.py --set-me)")
            histories += [History(site, name) for site, name in mine]
        if source == "library":  # the user's own come first: they say which side the user played
            others = [History(*folder.name.split("-", 1)) for folder in sorted(Path(PLAYERS_DIR).glob("*-*"))]
            histories += [h for h in others if h.records]
            files += sorted(GAMES.glob("*/source.pgn"))
        elif source.startswith("db:"):
            try:
                files += game_databases.files(source[3:])
            except game_databases.DatabaseError as e:
                raise ChessError(str(e)) from None
        elif source != "me":
            if os.path.isfile(source):
                files.append(Path(source))
            elif source.lower().endswith(".pgn"):
                raise ChessError(f"there is no file {source}")
            else:
                try:
                    histories.append(History(*parse_user(source)))
                except FetchError as e:
                    raise ChessError(f"{e}, or a PGN file that exists") from None
                if not histories[-1].records:
                    raise ChessError(f"no history of {source} here: player_games.py sync {source}")
    if filters and (files or "library" in sources):
        raise ChessError("filters only work on histories (\"me\", \"lichess:<name>\"...), because PGN files don't "
                         "say whose games they are. For those, use headers=")
    histories = list({player_dir(h.site, h.username): h for h in histories}.values())
    return _read(histories, files, options, headers)


def _read(histories: list[History], files: list[Path], options: argparse.Namespace, wanted) -> Iterator[Game]:
    seen, cut, count, skipped = set(), 0, 0, 0
    progress = Progress()

    def reader() -> _Reader:
        progress(lambda: f"{count + skipped:,} games read so far")
        builder = _Reader()
        builder.wanted = wanted
        return builder

    def new(game: Game) -> Game:
        nonlocal cut, count
        cut, count = cut + bool(game.pgn.errors), count + 1
        return game

    for h in histories:
        rows = [r for r in apply_filters(list(h.records.values()), options) if r["game_id"] not in seen]
        pgns = find_pgns(h.dir, rows)
        seen |= {r["game_id"] for r in rows if r["id"] in pgns}
        before = count
        for r in rows:
            if r["id"] in pgns:
                pgn = chess.pgn.read_game(io.StringIO(pgns[r["id"]]), Visitor=reader)
                if pgn.skipped:
                    skipped += 1
                    continue
                yield new(Game(r["game_id"], pgn, r["color"] == "white", r, r["url"].removesuffix("/black"), pgns[r["id"]]))
        notes = [f"{len(rows) - len(pgns)} left out, without a PGN"] if len(pgns) < len(rows) else []
        others = sum(r["result"] != "aborted" and r.get("variant") != options.variant for r in h.records.values())
        if options.variant != "all" and others:
            notes.append(f"{others} of other variants left out")
        if h.missing():
            notes.append(f"the history isn't complete: {h.missing()}")
        _say(f"{h.site}:{h.username}: {count - before} games" + "".join(f"; {n}" for n in notes))
    before, read, ids = count, set(), set()
    for path in files:
        name = path.parent.name if path.name == "source.pgn" else path.name
        if name in seen or path.resolve() in read:  # in a history, or the same file twice
            continue
        read.add(path.resolve())
        if DATABASES in path.parents:
            name = path.relative_to(DATABASES).as_posix()
        if name in ids:  # of another file, in another folder
            name = path.as_posix()
        ids.add(name)
        url = game_meta(str(path)).get("url")
        with open(path, encoding="utf-8-sig", errors=OLD_PGN) as f:
            for n in itertools.count(1):
                pgn = chess.pgn.read_game(f, Visitor=reader)
                if pgn is None:
                    break
                if pgn.skipped:
                    skipped += 1
                    continue
                yield new(Game(name if n == 1 else f"{name}#{n}", pgn, user_color(pgn), url=url if n == 1 else None))
    if files:
        _say(f"PGN files: {count - before} games" + (" that weren't in a history" if histories else ""))
    if skipped:
        _say(f"{skipped} more games only by their headers, which didn't pass")
    if cut:
        _say(f"{cut} of the games have a move that can't be read: only what comes before it was looked at")


def _say(text: str) -> None:
    print(f"searched {text}", file=sys.stderr)


# --------------------------------------------------------------------------- searching

def search(test: Callable[[Position], object], *sources: str, first: bool = False, **filters) -> list[Position]:
    found = []
    for game in games(*sources, **filters):
        hits = (p for p in game.positions() if test(p))
        found += itertools.islice(hits, 1) if first else hits
    return found


def _key(board: chess.Board, parts: int = 4) -> tuple:
    """What makes a position the same: pieces, turn, castling, en passant, or the first `parts` of them."""
    pieces = (board.occupied_co[chess.WHITE], board.occupied_co[chess.BLACK], board.pawns, board.knights,
              board.bishops, board.rooks, board.queens, board.kings)
    en_passant = board.ep_square if board.has_legal_en_passant() else None
    return (pieces, board.turn, board.clean_castling_rights(), en_passant)[:parts]


def same_position(a: chess.Board, b: chess.Board) -> bool:
    """As in the threefold repetition rule: the pieces, whose turn it is, castling and en passant."""
    return _key(a) == _key(b)


def find_position(position: str | chess.Board, *sources: str, colors: bool = False, first: bool = False,
                  **filters) -> list[Position]:
    parts = 4
    if isinstance(position, str):
        parts = min(4, len(position.split()))
        try:
            position = chess.Board(position)
        except ValueError as e:
            raise ChessError(f"bad FEN: {e}") from None
    either = [position, position.mirror()] if colors else [position]
    occupied, wanted = {b.occupied for b in either}, {_key(b, parts) for b in either}
    return search(lambda p: p.board.occupied in occupied and _key(p.board, parts) in wanted,
                  *sources, first=first, **filters)


def runs(positions: Iterable[Position], test: Callable[[Position], object], at_least: int = 1) -> list[list[Position]]:
    found = [list(group) for true, group in itertools.groupby(positions, lambda p: bool(test(p))) if true]
    return [group for group in found if len(group) >= at_least]


def show(positions: Iterable[Position], limit: int = 20) -> None:
    positions = list(positions)
    for p in positions[:limit]:
        where = f"after {move_label(p.prev.board, p.node.move)}" if p.prev else "at the start"
        print(f"{p.game}: {where}{f', then {p.label}' if p.next else ', the last move'}  {p.link()}")
    if len(positions) > limit:
        print(f"... and {len(positions) - limit} more")
    print(f"{len(positions)} positions in {len({p.game.id for p in positions})} games")


# --------------------------------------------------------------------------- patterns

_FILES, _RANKS = "abcdefgh", "12345678"
_SQUARES = r"[a-h](?:-[a-h])?[1-8](?:-[1-8])?"
_PART = re.compile(rf"(?P<pieces>[KQRBNPkqrbnpAa_]|\[[KQRBNPkqrbnpAa_]+\])?"
                   rf"(?P<squares>{_SQUARES}|\[{_SQUARES}(?:,{_SQUARES})*\])?")
_ALL = chess.BB_ALL


@functools.lru_cache(maxsize=None)
def _part(text: str) -> tuple[str, int]:
    """'[BN]a-h5' as the letters of its pieces (all of them if there are none) and a mask of squares."""
    squares_only = re.fullmatch(rf"{_SQUARES}|\[{_SQUARES}(?:,{_SQUARES})*\]", text)
    m = _PART.fullmatch(text)
    if not text or not (m or squares_only):
        raise ChessError(f"can't read {text!r} in a pattern: write a piece, squares or both, as in "
                         "'Kg1', '[BN]a-h5', 'p', '_[f3,g3]'")
    pieces, where = (None, text) if squares_only else (m["pieces"], m["squares"])
    mask = 0
    for one in re.findall(_SQUARES, where or "a-h1-8"):
        f = [_FILES.index(c) for c in re.findall("[a-h]", one)]
        r = [_RANKS.index(c) for c in re.findall("[1-8]", one)]
        if f[0] > f[-1] or r[0] > r[-1]:
            raise ChessError(f"{one!r} goes backwards: write a-h, 1-8")
        for file, rank in itertools.product(range(f[0], f[-1] + 1), range(r[0], r[-1] + 1)):
            mask |= chess.BB_SQUARES[chess.square(file, rank)]
    return "".join(sorted(set((pieces or "Aa_").strip("[]")))), mask


def _where(board: chess.Board, letters: str) -> int:
    """The mask of the squares with any of these pieces."""
    mask = 0
    for c in letters:
        if c == "_":
            mask |= _ALL & ~board.occupied
        elif c in "Aa":
            mask |= board.occupied_co[c == "A"]
        else:
            mask |= board.pieces_mask(chess.PIECE_SYMBOLS.index(c.lower()), c.isupper())
    return mask


def squares(board: chess.Board, part: str) -> chess.SquareSet:
    letters, mask = _part(part)
    return chess.SquareSet(_where(board, letters) & mask)


def _shifted(mask: int, right: int, up: int) -> int:
    """As CQL does it: a whole row doesn't move sideways, nor a whole file up or down. What leaves the board is lost."""
    for step, whole in ((right, chess.BB_RANKS), (8 * up, chess.BB_FILES)):
        if not step:
            continue
        kept = sum(line for line in whole if mask & line == line)
        moved = 0
        for s in chess.scan_forward(mask & ~kept):
            to = s + step
            if 0 <= to < 64 and (step % 8 == 0 or chess.square_rank(to) == chess.square_rank(s)):
                moved |= chess.BB_SQUARES[to]
        mask = kept | moved
    return mask


@functools.lru_cache(maxsize=None)
def _versions(pattern: str, colors: bool, sides: bool, symmetry: bool, shift: bool) -> list[tuple[tuple[str, int], ...]]:
    """The pattern as given, and every other way of placing it that was asked for, each one once."""
    parts = tuple(_part(p) for p in pattern.split())
    if not parts:
        raise ChessError("the pattern is empty")
    found = [parts]
    if colors:
        found += [tuple(("".join(sorted(p.swapcase())), chess.flip_vertical(m)) for p, m in v) for v in found]
    # The three reflections together give all 8.
    turns = [chess.flip_horizontal, chess.flip_vertical, chess.flip_diagonal] if symmetry else \
        [chess.flip_horizontal] if sides else []
    for turn in turns:
        found += [tuple((p, turn(m)) for p, m in v) for v in found]
    if shift:
        found = [tuple((p, _shifted(m, right, up)) for p, m in v)
                 for v in found for right in range(-7, 8) for up in range(-7, 8)]
    return [v for v in dict.fromkeys(found) if all(m for _, m in v)]


def match(board: chess.Board, pattern: str, *, colors: bool = False, sides: bool = False, symmetry: bool = False,
          shift: bool = False) -> list[list[chess.SquareSet]]:
    where, found = {}, []
    for version in _versions(pattern, colors, sides, symmetry, shift):
        hit = []
        for letters, mask in version:
            if letters not in where:
                where[letters] = _where(board, letters)
            if not where[letters] & mask:
                break
            hit.append(chess.SquareSet(where[letters] & mask))
        else:
            found.append(hit)
    return found


def rays(board: chess.Board, *parts: str, attack: bool = False) -> list[tuple[chess.Square, ...]]:
    if len(parts) < 2:
        raise ChessError('rays needs two pieces or more, each on its own: rays(board, "B", "n", "k")')
    wanted = [squares(board, p) for p in parts]
    found = []

    def walk(sq: int, direction: tuple[int, int], line: tuple[int, ...]) -> None:
        if len(line) == len(wanted):
            found.append(line)
            return
        file, rank = chess.square_file(sq) + direction[0], chess.square_rank(sq) + direction[1]
        if not (0 <= file < 8 and 0 <= rank < 8):
            return
        to = chess.square(file, rank)
        if to in wanted[len(line)]:
            walk(to, direction, (*line, to))
        if not board.piece_type_at(to):
            walk(to, direction, line)

    for sq in wanted[0]:
        for direction in RAYS.get(board.piece_type_at(sq), []) if attack else RAYS[chess.QUEEN]:
            walk(sq, direction, (sq,))
    return found


def material(board: chess.Board) -> str:
    def side(color):
        return "".join(chess.piece_symbol(t).upper() * len(board.pieces(t, color)) for t in range(6, 0, -1))
    return f"{side(chess.WHITE)}v{side(chess.BLACK)}"


# --------------------------------------------------------------------------- editing PGNs

def add_line(node: chess.pgn.GameNode, line: str) -> chess.pgn.GameNode:
    board, moves = node.board(), []
    for token in line_tokens(line):  # read them all first: a bad one then adds nothing
        moves.append(parse_move(board, token))
        board.push(moves[-1])
    for move in moves:
        node = node.variation(move) if node.has_variation(move) else node.add_variation(move)
    return node


def save_pgn(game: chess.pgn.Game, path: str | Path) -> None:
    path = Path(path)
    if path.name == "source.pgn":
        raise ChessError("source.pgn is the game as downloaded: save it under another name")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{game}\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("-c", dest="code", metavar="CODE", required=True, help="run this code, for a quick question")
    ap.add_argument("args", nargs=argparse.REMAINDER, help="passed on to it, in sys.argv")
    sys.stdout.reconfigure(encoding="utf-8")
    o = ap.parse_args(argv)
    names, before = {"__name__": "__main__"}, sys.argv
    exec("from toolkit import *", names)
    try:
        sys.argv = ["-c", *o.args]
        exec(compile(o.code, "<code>", "exec"), names)
    finally:
        sys.argv = before
    return 0


if __name__ == "__main__":
    sys.exit(main())
