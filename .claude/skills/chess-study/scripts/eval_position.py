#!/usr/bin/env python3
"""Evaluate one position with the local Stockfish: top lines, or specific candidate moves.

Use it to check an idea before writing it down: "is 24. Qh5 really winning?",
"what happens after 18... Ne7 19. Qf3?", "which of these three moves is best?".

Examples:
  eval_position.py --fen "<FEN>"                          # top 3 lines, 5 seconds
  eval_position.py game.pgn --at 23b --multipv 5
  eval_position.py game.pgn --at 23b --moves "Qh5,Nf3,d4"  # compare candidate moves
  eval_position.py game.pgn --at 23b --line "Qh5 g6"       # play a line first, then evaluate
  eval_position.py game.pgn --at 23b --movetime 15 --json   # think longer
  eval_position.py game.pgn --at 23b --depth 20

Scores are shown from White's point of view (like Lichess) and as win% for the
side to move.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import (ChessError, add_engine_args, add_position_args, engine_limit,  # noqa: E402
                      engine_name, fmt_pov, limit_desc, line_san, open_engine, parse_move,
                      resolve_position, win_percent)

import chess  # noqa: E402
import chess.engine  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Evaluate a position with Stockfish.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    add_position_args(ap)
    add_engine_args(ap, movetime=5)
    ap.add_argument("--multipv", type=int, default=3, help="number of lines (default 3)")
    ap.add_argument("--moves", help="only consider these moves (SAN or UCI, comma separated)")
    ap.add_argument("--pv-length", type=int, default=12, help="moves shown per line (default 12)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    opts = ap.parse_args(argv)

    try:
        board, node, game = resolve_position(opts)
        if board.is_game_over():
            outcome = board.outcome()
            print(f"game over: {outcome.termination.name.lower()}, result {outcome.result()}")
            return 0
        root_moves = None
        if opts.moves:
            root_moves = [parse_move(board, t) for t in re.split(r"[,\s]+", opts.moves.strip()) if t]
        multipv = len(root_moves) if root_moves else opts.multipv
        multipv = min(multipv, board.legal_moves.count())

        limit = engine_limit(opts)
        engine = open_engine(opts.threads, opts.hash)
        try:
            infos = engine.analyse(board, limit, multipv=multipv, root_moves=root_moves)
            name = engine_name(engine)
        finally:
            engine.quit()
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    side = "White" if board.turn else "Black"
    lines = []
    for info in infos:
        pv = info.get("pv") or []
        if not pv:
            continue
        lines.append({
            "move": board.san(pv[0]),
            "uci": pv[0].uci(),
            "eval": fmt_pov(info["score"]),
            "win_side_to_move": round(win_percent(info["score"].pov(board.turn)), 1),
            "depth": info.get("depth"),
            "line": line_san(board, pv, opts.pv_length),
        })

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps({"fen": board.fen(), "side_to_move": side.lower(),
                          "engine": f"{name}, {limit_desc(limit)}",
                          "lines": lines}, indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}")
    print(f"{side} to move. {name}, {limit_desc(limit)}"
          + (". Restricted to: " + ", ".join(board.san(m) for m in root_moves) if root_moves else "")
          + ". Evals from White's point of view.")
    for i, l in enumerate(lines, 1):
        print(f"{i}. {l['move']:8} {l['eval']:>6}  ({side} win {l['win_side_to_move']:5.1f}%, "
              f"d{l['depth']})  {l['line']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
