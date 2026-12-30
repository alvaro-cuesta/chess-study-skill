#!/usr/bin/env python3
"""Links for talking about a position: the game at that move, and a clean analysis board.

Read first:
- For a position from a game, give the PGN and --at, not --fen: with only a FEN, the link can't show
  the move that led there, and the user doesn't know where they are.

Prints:
  game      the game on its site at this move (Lichess games and studies: with its computer
            analysis and clocks; Chess.com: the game page). With --line, the move before the
            line.
  board     the position on the Lichess analysis board, to explore. It opens as the move
            that led there, played from the position before, so the user knows where they
            are. --moves shows more of them. A position with no such move (a bare --fen, the
            start, right after a `pass`) comes alone. With --line, the line's last position.
  line      with --line: the move before the line, then the whole line, to step through. It
            opens at the end of the line; --open changes that.
  line_san  the line as text, for the link's anchor: "14... h6 15. Bxa6 Bxa6". alt_san is
            the same for each --alt.

Examples:
  links.py data/games/lichess-game-abcd1234/source.pgn --at 36b
  links.py game.pgn --at 15w --line "Qh5 g6"      # line link, and board link after the line
  links.py game.pgn --at 15w --line "Qh5 g6" --open start   # line link opens before Qh5
  links.py game.pgn --at 15w --line "Qh5 g6 Qxe5+" --open 2  # opens after g6
  links.py game.pgn --at 15w --line "Qh5 g6" --alt "Nf3" --alt "1:Kf8"   # with variations
  links.py game.pgn --at 15w --moves 5           # board link with the last five moves
  links.py game.pgn --at 15w --moves all         # board link with the whole game up to 15. ...
  links.py game.pgn --at 21b --before            # before 21... e4, to find the move
  links.py --fen "<FEN>" --flip
  links.py game.pgn --at 36b --json

Notes:
- --moves all is for when how the game got there matters.
- For the position's FEN, use inspect_position.py.
- Orientation follows the game's meta.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import ChessError, add_position_args, parse_move, resolve_position  # noqa: E402

import chess  # noqa: E402
import chess.pgn  # noqa: E402


def position_ply(board: chess.Board) -> int:
    """Lichess's ply number for a position (0 = the start, 1 = after White's first move)."""
    return (board.fullmove_number - 1) * 2 + (board.turn == chess.BLACK)


def last_moves(board: chess.Board, moves: int | None = 1) -> tuple[chess.Board, list[chess.Move]]:
    """The board's last `moves` moves (None: all it knows) and the position before them.

    Stops at a null move (a pass): a PGN can't hold one.
    """
    before = board.copy()
    played: list[chess.Move] = []
    while before.move_stack and (moves is None or len(played) < moves) and before.move_stack[-1]:
        played.insert(0, before.pop())
    return before, played


def pgn_text(start: chess.Board, moves: list[chess.Move],
             variations: list[tuple[int, list[chess.Move]]] = ()) -> str:
    """A PGN of `moves` from `start`, with alternative lines.

    Each variation is (i, moves): an alternative to moves[i], played from the position
    before it.
    """
    game = chess.pgn.Game()
    if start.chess960 or start.fen() != chess.STARTING_FEN:
        game.setup(start)
    nodes = [game]
    for m in moves:
        nodes.append(nodes[-1].add_variation(m))
    for i, alt in variations:
        node = nodes[i]
        for m in alt:
            node = node.add_variation(m)
    tags = '[Variant "Chess960"]\n' if start.chess960 else ""
    if "FEN" in game.headers:
        tags += f'[FEN "{game.headers["FEN"]}"]\n'
    body = game.accept(chess.pgn.StringExporter(headers=False, columns=None, comments=False))
    body = re.sub(r"\s*\*$", "", body.strip())
    return (tags + "\n" if tags else "") + body


def analysis_link(board: chess.Board, white_bottom: bool = True, moves: int | None = 1,
                  open_ply: int | None = None,
                  variations: list[tuple[int, list[chess.Move]]] = ()) -> str:
    """The position on the Lichess analysis board, with the moves that led to it.

    The link is a PGN of the board's last `moves` moves (None: all it knows), from the
    position before them as a FEN tag; Lichess opens it at the end, with the last move
    highlighted, and the user can step back through those moves. `open_ply` (a ply
    number, see position_ply) opens it there instead. `variations` adds alternative lines
    (see pgn_text; indices count from the first of those moves). With no moves to show (a
    bare FEN, or right after a passed move) it is the position alone.
    """
    color = "white" if white_bottom else "black"
    before, played = last_moves(board, moves)
    if not played:
        fen = board.fen().replace(" ", "_")
        return f"https://lichess.org/analysis/standard/{urllib.parse.quote(fen, safe='/_-')}?color={color}"
    pgn = pgn_text(before, played, variations)
    anchor = f"#{open_ply}" if open_ply is not None else ""
    return f"https://lichess.org/analysis/pgn/{urllib.parse.quote(pgn, safe='')}?color={color}{anchor}"


def game_link(game: chess.pgn.Game | None, ply: int | None, white_bottom: bool = True,
              known_url: str | None = None) -> str | None:
    """The game on its site, at `ply` where the site supports it (Lichess games and studies).

    known_url (e.g. meta.json's url) is used when the PGN's own headers don't say.
    """
    h = game.headers if game is not None else {}
    site = h.get("ChapterURL") or h.get("GameURL") or h.get("Site", "")
    if not site.startswith("http") or ("chess.com" in site and known_url):
        site = known_url or site
    anchor = f"#{ply}" if ply else ""
    m = re.match(r"https?://lichess\.org/(?:game/)?([A-Za-z0-9]{8})(?:[A-Za-z0-9]{4})?/?$", site)
    if m:
        return f"https://lichess.org/{m.group(1)}{'' if white_bottom else '/black'}{anchor}"
    if re.match(r"https?://lichess\.org/(study|broadcast)/", site):
        return site.rstrip("/") + anchor
    m = re.search(r"chess\.com/(?:game/)?(live|daily)/(?:game/)?(\d+)\b(?!-)", site + " " + h.get("Link", ""))
    if m:
        return f"https://www.chess.com/game/{m.group(1)}/{m.group(2)}"
    return site if site.startswith("http") else None


def game_meta(pgn_path: str | None) -> dict:
    """meta.json written by fetch_game.py --save next to the PGN, or {}."""
    if not pgn_path or pgn_path == "-":
        return {}
    for folder in (Path(pgn_path).parent, Path(pgn_path).parent.parent):
        try:
            return json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    add_position_args(ap)
    ap.add_argument("--before", action="store_true",
                    help="the position before the selected move (to try to find it yourself)")
    ap.add_argument("--flip", action="store_true", help="Black at the bottom")
    ap.add_argument("--moves", metavar="N|all",
                    help="how many moves lead to the position in the board link, or to the line in the line link "
                         "(default: 1). all: from the game's first move")
    ap.add_argument("--open", default="end", metavar="end|start|N",
                    help="where the line link opens: the end of the line (default), its first "
                         "position, or after its first N moves")
    ap.add_argument("--alt", action="append", default=[], metavar="[N:]MOVES",
                    help="an alternative line in the line link, instead of the line's move N+1 "
                         "(default N=0: instead of its first move); repeat for several")
    ap.add_argument("--json", action="store_true")
    opts = ap.parse_args(argv)
    every = opts.moves == "all"
    if opts.moves and not every and not re.fullmatch(r"0*[1-9]\d*", opts.moves):
        print("error: --moves takes a number from 1, so that the user can see what was just played, or all",
              file=sys.stderr)
        return 1
    lead = int(opts.moves) if opts.moves and not every else None
    try:
        board, node, game = resolve_position(opts)
        if opts.before:
            if node is None or node.parent is None or opts.line:
                raise ChessError("--before needs a PGN move (and no --line)")
            node = node.parent
            board = node.board()
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    meta = game_meta(opts.pgn)
    white_bottom = not opts.flip and meta.get("orientation") != "black"
    context = None if every else lead or 1
    out = {"game": game_link(game, node.ply() if node is not None else None, white_bottom, meta.get("url")),
           "board": analysis_link(board, white_bottom, context)}
    if opts.line:
        passed = any(t in ("pass", "--") for t in re.split(r"[,\s]+", opts.line.strip()))
        if passed:  # the board only knows the moves after the last pass
            n = len(board.move_stack)
        else:
            n = len(board.move_stack) - (len(node.board().move_stack) if node is not None else 0)
        start = board.copy()
        line_moves = [start.pop() for _ in range(n)][::-1]
        out["line_san"] = start.variation_san(line_moves) if line_moves else ""
        total = None if every or passed else n + (context or 0)
        _, played = last_moves(board, total)
        offset = len(played) - n  # moves before the line (context)
        variations, alt_sans = [], []
        for alt in opts.alt:
            m = re.match(r"\s*(\d+)\s*:(.*)$", alt)
            at, text = (int(m.group(1)), m.group(2)) if m else (0, alt)
            if not 0 <= at < n:
                print(f"error: --alt {alt!r}: N must be 0 to {n - 1} (moves into the line)", file=sys.stderr)
                return 1
            b = start.copy()
            for mv in line_moves[:at]:
                b.push(mv)
            alt_moves = []
            try:
                for tok in re.split(r"[,\s]+", text.strip()):
                    tok = re.sub(r"^\d+\.+", "", tok)
                    if tok:
                        alt_moves.append(parse_move(b, tok))
                        b.push(alt_moves[-1])
            except ChessError as e:
                print(f"error: --alt {alt!r}: {e}", file=sys.stderr)
                return 1
            b2 = start.copy()
            for mv in line_moves[:at]:
                b2.push(mv)
            alt_sans.append(b2.variation_san(alt_moves))
            variations.append((offset + at, alt_moves))
        if opts.open == "end":
            open_ply = None
        elif opts.open == "start":
            open_ply = position_ply(start)
        elif opts.open.isdigit() and int(opts.open) <= n:
            open_ply = position_ply(start) + int(opts.open)
        else:
            print(f"error: --open must be end, start or 0 to {n}", file=sys.stderr)
            return 1
        out["line"] = analysis_link(board, white_bottom, total, open_ply, variations)
        if alt_sans:
            out["alt_san"] = " | ".join(alt_sans)
        if out["game"]:
            out["note"] = ("the game link is at the move before the line; the board link is the "
                           "line's last move; the line link has the whole line")
    # Don't print the position's FEN here: agents mixed it into the links when they wrote them again.
    if opts.json:
        print(json.dumps(out, indent=2))
    else:
        for k, v in out.items():
            if v:
                print(f"{k + ':':7}{v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
