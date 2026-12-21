#!/usr/bin/env python3
"""Links for talking about a position: the game at that move, and a clean analysis board.

  game   the game on its site, at this move (Lichess: with its computer analysis, clocks
         and the move list, so the annotated context)
  board  the bare position on the Lichess analysis board, with nothing on it, to explore

Examples:
  links.py games/lichess-game-abcd1234/source.pgn --at 36b
  links.py game.pgn --at 15w --line "Qh5 g6"      # board link for the line's position
  links.py game.pgn --at 21b --before            # before 21... e4, to find the move
  links.py --fen "<FEN>" --flip
  links.py game.pgn --at 36b --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import ChessError, add_position_args, resolve_position  # noqa: E402

import chess  # noqa: E402
import chess.pgn  # noqa: E402


def analysis_link(board: chess.Board, white_bottom: bool = True) -> str:
    """The position alone on the Lichess analysis board."""
    fen = board.fen().replace(" ", "_")
    color = "white" if white_bottom else "black"
    return f"https://lichess.org/analysis/standard/{urllib.parse.quote(fen, safe='/_-')}?color={color}"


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
    m = re.search(r"chess\.com/(?:game/)?(live|daily)/(?:game/)?(\d+)", site + " " + h.get("Link", ""))
    if m:
        return f"https://www.chess.com/game/{m.group(1)}/{m.group(2)}"
    return site if site.startswith("http") else None


def game_meta(pgn_path: str | None) -> dict:
    """meta.json written by fetch_game.py --into next to the PGN, or {}."""
    if not pgn_path or pgn_path == "-":
        return {}
    for folder in (Path(pgn_path).parent, Path(pgn_path).parent.parent):
        try:
            return json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Links to a position: the game at that move, and a clean analysis board.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    add_position_args(ap)
    ap.add_argument("--before", action="store_true",
                    help="the position before the selected move (to try to find it yourself)")
    ap.add_argument("--flip", action="store_true", help="Black at the bottom")
    ap.add_argument("--json", action="store_true")
    opts = ap.parse_args(argv)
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
    out = {"game": game_link(game, node.ply() if node is not None else None, white_bottom, meta.get("url")),
           "board": analysis_link(board, white_bottom), "fen": board.fen()}
    if opts.line and out["game"]:
        out["note"] = "the game link is at the move before the line; the board link is after it"
    if opts.json:
        print(json.dumps(out, indent=2))
    else:
        for k, v in out.items():
            if v:
                print(f"{k + ':':7}{v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
