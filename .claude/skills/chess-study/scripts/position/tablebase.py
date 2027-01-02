#!/usr/bin/env python3
"""Exact endgame results from the tablebases (up to 7 pieces, and many positions with 8).

Read first:
- With 8 pieces, not every position is there, and the wins don't take the 50-move rule into account.
  The output says which source answered, and what it lacks.

Reports the result with perfect play for the side to move (win / draw / loss,
including 50-move-rule "cursed win" / "blessed loss"), distance to mate (DTM) and
to zeroing (DTZ), and every legal move ranked by its result.

Positions with 5 pieces or fewer are read from the local tables when they are
installed (install_syzygy.py): offline and instant, but without the distance to mate,
which Syzygy doesn't store. Everything else, and --online, asks the Lichess tablebase. So do
local tables without the DTZ part (installed without --dtz): they know each move's result,
but not which of two winning moves makes progress. If Lichess can't be reached, they answer,
and the output says that moves with the same result aren't ranked.

Examples:
  tablebase.py --fen "8/8/8/8/8/4k3/4p3/4K3 w - - 0 1"
  tablebase.py data/games/<id>/source.pgn --at 54b
  tablebase.py data/games/<id>/source.pgn --at 54b --online    # Lichess, with distance to mate

Notes:
- With 8 pieces, Lichess only has positions with a pair of opposing pawns and more than one
  pawn of material for each side; the output says so when it doesn't have one. It gives the
  distance to conversion (DTC: moves to the next capture, promotion or mate) instead of DTM
  and DTZ.
- The moves since the last capture or pawn move count for the 50-move rule: a PGN has them, and a
  FEN says them in its fifth field.
- With local tables, DTZ is sometimes one ply off (Syzygy stores it rounded in some
  positions), and moves are ranked by DTZ. If that ply could decide whether the 50-move rule
  makes it a draw, the result says so, and --online may settle it. Other results are exact.
- Positions with castling rights always go to Lichess.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import ChessError, add_position_args, resolve_position  # noqa: E402
import engines  # noqa: E402
from network import FetchError, http_get_json  # noqa: E402

import chess  # noqa: E402
import chess.syzygy  # noqa: E402

INVERT = {"win": "loss", "loss": "win", "cursed-win": "blessed-loss", "blessed-loss": "cursed-win",
          "maybe-win": "maybe-loss", "maybe-loss": "maybe-win", "syzygy-win": "syzygy-loss",
          "syzygy-loss": "syzygy-win", "draw": "draw", "unknown": "unknown"}
EXPLAIN = {
    "win": "win", "loss": "loss", "draw": "draw", "unknown": "unknown",
    "cursed-win": "win, but drawn by the 50-move rule",
    "blessed-loss": "loss, but saved by the 50-move rule",
    # Both can turn out a draw. "syzygy": only if earlier moves since the last capture or pawn move
    # weren't the tablebase's (its DTZ is rounded). "maybe": the DTZ isn't known at all.
    "syzygy-win": "win, unless the 50-move rule saves the opponent (rounded DTZ)",
    "syzygy-loss": "loss, unless the 50-move rule saves it (rounded DTZ)",
    "maybe-win": "win, or a draw by the 50-move rule (DTZ unknown)",
    "maybe-loss": "loss, or a draw by the 50-move rule (DTZ unknown)",
}


WDL_CATEGORY = {2: "win", 1: "cursed-win", 0: "draw", -1: "blessed-loss", -2: "loss"}
# The opponent's result after our move, best for us first.
ORDER = {"loss": 0, "syzygy-loss": 1, "maybe-loss": 1, "blessed-loss": 2, "draw": 3, "cursed-win": 4,
         "maybe-win": 5, "syzygy-win": 5, "win": 6}


def with_clock(category: str, dtz: int | None, clock: int) -> str:
    """The result when `clock` plies have gone by since the last capture or pawn move. Syzygy's own
    result takes for granted that there are none."""
    if not clock or category not in ("win", "loss"):
        return category
    if dtz is None:
        return f"maybe-{category}"
    plies = abs(dtz) + clock
    if plies == 100:  # one more, if the DTZ was rounded, is too many
        return f"syzygy-{category}"
    return category if plies < 100 else {"win": "cursed-win", "loss": "blessed-loss"}[category]


def _probe(tb: chess.syzygy.Tablebase, board: chess.Board) -> dict:
    """One position, in the Lichess answer's shape (no DTM: Syzygy doesn't store it)."""
    d = {"checkmate": board.is_checkmate(), "stalemate": board.is_stalemate(),
         "insufficient_material": board.is_insufficient_material(), "dtm": None}
    if d["checkmate"]:
        return {**d, "category": "loss", "dtz": 0}
    if d["stalemate"] or d["insufficient_material"]:
        return {**d, "category": "draw", "dtz": 0}
    wdl = tb.probe_wdl(board)
    try:
        dtz = tb.probe_dtz(board)
    except chess.syzygy.MissingTableError:  # WDL-only install
        dtz = None
    return {**d, "category": with_clock(WDL_CATEGORY[wdl], dtz, board.halfmove_clock), "dtz": dtz}


def local_lookup(board: chess.Board) -> dict | None:
    """The answer from the local tables, or None when they can't give it (not installed,
    more than 5 pieces, castling rights, a missing table)."""
    path = engines.find_syzygy()
    if not path or chess.popcount(board.occupied) > 5 or board.castling_rights:
        return None
    try:
        with chess.syzygy.open_tablebase(path) as tb:
            data = _probe(tb, board)
            moves = []
            for mv in board.legal_moves:
                after = board.copy(stack=False)
                after.push(mv)
                m = _probe(tb, after)
                m.update(uci=mv.uci(), san=board.san(mv), zeroing=board.is_zeroing(mv))
                moves.append(m)
    except (chess.syzygy.MissingTableError, KeyError):
        return None

    def key(m):
        dtz = abs(m["dtz"]) if m["dtz"] is not None else 0
        # Mate first; win fast (short DTZ), lose slowly (long DTZ).
        return (not m["checkmate"], ORDER[m["category"]],
                -dtz if m["category"].endswith("win") else dtz)
    data["moves"] = sorted(moves, key=key)
    if data["category"].startswith(("syzygy-", "maybe-")):  # a move can settle it, such as a capture that wins
        data["category"] = INVERT[data["moves"][0]["category"]]
    data["ranked"] = all(m["dtz"] is not None for m in moves)
    data["source"] = f"local Syzygy tables ({path})"
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    add_position_args(ap)
    ap.add_argument("--json", action="store_true", help="print the raw tablebase answer")
    ap.add_argument("--online", action="store_true",
                    help="ask the Lichess tablebase even when the local tables have the position "
                         "(it adds the distance to mate)")
    opts = ap.parse_args(argv)

    try:
        board, _, _ = resolve_position(opts)
        pieces = chess.popcount(board.occupied)
        if pieces > 8:
            raise ChessError(f"the position has {pieces} pieces; tablebases cover at most 8")
        data = local = None if opts.online else local_lookup(board)
        if not local or not local["ranked"]:
            fen = urllib.parse.quote(board.fen().replace(" ", "_"), safe="/_-")
            try:
                data = http_get_json(f"https://tablebase.lichess.org/standard?fen={fen}")
                data["source"] = "Lichess tablebase"
            except FetchError as e:
                if not local:
                    raise
                print(f"note: {e}", file=sys.stderr)
    except (ChessError, FetchError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps(data, indent=2))
        return 0
    side = "White" if board.turn else "Black"
    print(f"FEN: {board.fen()}")
    print(f"Source: {data['source']}" + ("; no distance to mate (--online for it)"
                                          if data["source"].startswith("local") else ""))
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
        if d.get("dtc"):
            bits.append(f"DTC {abs(d['dtc'])} moves")
        return f" ({', '.join(bits)})" if bits else ""

    cat = data.get("category", "unknown")
    if cat == "unknown":
        print(f"{side} to move: this position is not in the tablebase; judge it with the engine. "
              "Moves listed with a result lead to one that is.")
    else:
        print(f"{side} to move: {EXPLAIN.get(cat, cat).upper()}{dist(data)} with perfect play.")
    groups: dict[str, list[str]] = {}
    for m in data.get("moves", []):
        mine = INVERT.get(m.get("category", "unknown"), "unknown")
        tag = " (mate)" if m.get("checkmate") else " (stalemate)" if m.get("stalemate") else ""
        groups.setdefault(mine, []).append(f"{m['san']}{tag}{dist(m)}")
    print("\nMoves, best result first" + (":" if data.get("ranked", True) else
          "; those with the same result are in no particular order (no DTZ tables):"))
    for g, moves in groups.items():
        print(f"  {EXPLAIN.get(g, g)}: {', '.join(moves)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
