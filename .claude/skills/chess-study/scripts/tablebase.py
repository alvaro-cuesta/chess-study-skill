#!/usr/bin/env python3
"""Exact endgame results from the Lichess tablebase (positions with up to 7 pieces).

Reports the result with perfect play for the side to move (win / draw / loss,
including 50-move-rule "cursed win" / "blessed loss"), distance to mate (DTM) and
to zeroing (DTZ), and every legal move ranked by its result.

Examples:
  tablebase.py --fen "8/8/8/8/8/4k3/4p3/4K3 w - - 0 1"
  tablebase.py games/<id>/source.pgn --at 54b
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import ChessError, add_position_args, resolve_position  # noqa: E402
from fetch_game import FetchError, http_get_json  # noqa: E402

import chess  # noqa: E402

INVERT = {"win": "loss", "loss": "win", "cursed-win": "blessed-loss", "blessed-loss": "cursed-win",
          "maybe-win": "maybe-loss", "maybe-loss": "maybe-win", "syzygy-win": "syzygy-loss",
          "syzygy-loss": "syzygy-win", "draw": "draw", "unknown": "unknown"}
EXPLAIN = {
    "win": "win", "loss": "loss", "draw": "draw", "unknown": "unknown",
    "cursed-win": "win, but drawn by the 50-move rule",
    "blessed-loss": "loss, but saved by the 50-move rule",
    "maybe-win": "win or 50-move-rule draw (DTZ rounding)",
    "maybe-loss": "loss or 50-move-rule draw (DTZ rounding)",
    "syzygy-win": "win (DTM unknown)", "syzygy-loss": "loss (DTM unknown)",
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Look up a position in the Lichess endgame tablebase.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    add_position_args(ap)
    ap.add_argument("--json", action="store_true", help="print the raw tablebase answer")
    opts = ap.parse_args(argv)

    try:
        board, _, _ = resolve_position(opts)
        pieces = chess.popcount(board.occupied)
        if pieces > 7:
            raise ChessError(f"the position has {pieces} pieces; tablebases cover at most 7")
        fen = urllib.parse.quote(board.fen().replace(" ", "_"), safe="/_-")
        data = http_get_json(f"https://tablebase.lichess.ovh/standard?fen={fen}")
    except (ChessError, FetchError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps(data, indent=2))
        return 0
    side = "White" if board.turn else "Black"
    print(f"FEN: {board.fen()}")
    if data.get("checkmate"):
        print(f"{side} is checkmated.")
        return 0
    if data.get("stalemate"):
        print(f"{side} is stalemated: draw.")
        return 0
    if data.get("insufficient_material"):
        print("Insufficient material: draw.")
        return 0

    def dist(d):
        if d.get("category") == "draw" or d.get("checkmate") or d.get("stalemate"):
            return ""
        bits = []
        if d.get("dtm"):
            plies = abs(d["dtm"])
            bits.append(f"mate in {(plies + 1) // 2} moves / {plies} plies")
        if d.get("dtz"):
            bits.append(f"DTZ {abs(d['dtz'])} plies")
        return f" ({', '.join(bits)})" if bits else ""

    cat = data.get("category", "unknown")
    print(f"{side} to move: {EXPLAIN.get(cat, cat).upper()}{dist(data)} with perfect play.")
    groups: dict[str, list[str]] = {}
    for m in data.get("moves", []):
        mine = INVERT.get(m.get("category", "unknown"), "unknown")
        tag = " (mate)" if m.get("checkmate") else " (stalemate)" if m.get("stalemate") else ""
        groups.setdefault(mine, []).append(f"{m['san']}{tag}{dist(m)}")
    print("\nMoves, best first (result for the side to move):")
    for g, moves in groups.items():
        print(f"  {EXPLAIN.get(g, g)}: {', '.join(moves)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
