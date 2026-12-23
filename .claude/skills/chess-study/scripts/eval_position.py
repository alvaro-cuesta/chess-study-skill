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
  eval_position.py game.pgn --at 11b --compare "O-O,O-O-O" --then "c6 f4"   # like with like

Scores are shown from White's point of view (like Lichess) and as win% for the
side to move.

--compare plays each candidate, then the same follow-up (--then), and evaluates both
points, so candidates are compared like with like rather than each by its own best line.

Notes:
- Each line gives the eval, the win%, the depth and the moves in SAN.
- Several lines cost depth: Stockfish measured 3 lines as clearly weaker than 1 in the same
  time. When the question is only "what's the best move or eval here?", use --multipv 1.
- --moves takes even bad moves the engine wouldn't list.
- Also shows Lichess's cloud eval when it has one for the position: a cached deep
  evaluation (often depth 40-70) that exists mostly for opening and other popular
  positions; nothing once a game leaves well-trodden lines. It needs lichess.org, and it
  isn't asked with --moves.
- Names the opening (see inspect_position.py --help).
- With --compare, it says where the follow-up stops being legal for a candidate.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import (ChessError, add_engine_args, add_position_args,  # noqa: E402
                      cloud_eval, engine_limit, engine_name, fmt_pov, limit_desc, line_san, open_engine,
                      opening_name, parse_move, resolve_position, win_percent)

import chess  # noqa: E402
import chess.engine  # noqa: E402


def compare(opts) -> int:
    """--compare: each candidate, then the same follow-up, evaluated at both points."""
    try:
        board, _, _ = resolve_position(opts)
        cands = [parse_move(board, t) for t in re.split(r"[,\s]+", opts.compare.strip()) if t]
        then = [t for t in re.split(r"[,\s]+", (opts.then or "").strip())
                if t and not re.fullmatch(r"\d+\.+", t)]
        limit = engine_limit(opts)
        engine = open_engine(opts.threads, opts.hash, opts.engine, limit.time)
        rows = []
        try:
            name = engine_name(engine)
            for c in cands:
                row = {"move": board.san(c)}
                b = board.copy()
                b.push(c)
                row["after_move"] = _eval_at(engine, b, limit, opts.pv_length)
                if then:
                    played, err = [], None
                    for tok in then:
                        try:
                            m = parse_move(b, re.sub(r"^\d+\.+", "", tok))
                        except ChessError:
                            err = f"{tok} is not legal here"
                            break
                        played.append(m)
                        b.push(m)
                    start = board.copy()
                    start.push(c)
                    row["then"] = start.variation_san(played) if played else ""
                    row["after_then"] = {"error": err} if err else _eval_at(engine, b, limit, opts.pv_length)
                rows.append(row)
        finally:
            engine.quit()
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps({"fen": board.fen(), "engine": f"{name}, {limit_desc(limit)}",
                          "then": opts.then, "candidates": rows}, indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}")
    print(f"{'White' if board.turn else 'Black'} to move. {name}, {limit_desc(limit)}. "
          "Evals from White's point of view.")
    if then:
        print(f"Each candidate, then the same follow-up: {' '.join(then)}")
    for r in rows:
        a = r["after_move"]
        print(f"\n{r['move']}: {a['eval']} after the move  ({a['line']})")
        if "after_then" in r:
            t = r["after_then"]
            if "error" in t:
                print(f"  then {r['then'] or '-'}: stops, {t['error']}")
            else:
                print(f"  then {r['then']}: {t['eval']}  ({t['line']})")
    return 0


def _eval_at(engine, b: chess.Board, limit, pv_length: int) -> dict:
    if b.is_game_over():
        return {"eval": b.result(), "line": b.outcome().termination.name.lower()}
    info = engine.analyse(b, limit)
    return {"eval": fmt_pov(info["score"]), "line": line_san(b, info.get("pv") or [], pv_length)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Evaluate a position with Stockfish.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    add_position_args(ap)
    add_engine_args(ap, movetime=5)
    ap.add_argument("--multipv", type=int, default=3, help="number of lines (default 3)")
    ap.add_argument("--moves", help="only consider these moves (SAN or UCI, comma separated)")
    ap.add_argument("--pv-length", type=int, default=12, help="moves shown per line (default 12)")
    ap.add_argument("--compare", metavar="MOVES",
                    help="candidate moves (comma separated) to compare with the same follow-up")
    ap.add_argument("--then", metavar="LINE",
                    help="with --compare: the follow-up played after each candidate")
    ap.add_argument("--no-cloud", action="store_true",
                    help="don't ask Lichess for its cached deep evaluation of the position")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    opts = ap.parse_args(argv)
    if opts.then and not opts.compare:
        ap.error("--then needs --compare")
    if opts.compare:
        return compare(opts)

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
        engine = open_engine(opts.threads, opts.hash, opts.engine, limit.time)
        try:
            infos = engine.analyse(board, limit, multipv=multipv, root_moves=root_moves)
            name = engine_name(engine)
        finally:
            engine.quit()
    except (ChessError, chess.engine.EngineError) as e:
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

    # Lichess's cached deep evaluation (popular positions only), next to the local search.
    cloud = None if (opts.no_cloud or root_moves) else cloud_eval(board, min(opts.multipv, 5))
    cloud_lines = [{"move": board.san(c["pv"][0]), "uci": c["pv"][0].uci(), "eval": fmt_pov(c["score"]),
                    "win_side_to_move": round(win_percent(c["score"].pov(board.turn)), 1),
                    "depth": c["depth"], "line": line_san(board, c["pv"], opts.pv_length)}
                   for c in (cloud or []) if c["pv"]]
    opening = opening_name(board)

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        out = {"fen": board.fen(), "side_to_move": side.lower(),
               "engine": f"{name}, {limit_desc(limit)}", "lines": lines}
        if cloud_lines:
            out["cloud"] = cloud_lines
        if opening:
            out["opening"] = opening
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}")
    if opening:
        print(f"Opening: {opening['eco']} {opening['name']}"
              + ("" if opening["exact"] else f" (named after {opening['after']})"))
    print(f"{side} to move. {name}, {limit_desc(limit)}"
          + (". Restricted to: " + ", ".join(board.san(m) for m in root_moves) if root_moves else "")
          + ". Evals from White's point of view.")
    for i, l in enumerate(lines, 1):
        print(f"{i}. {l['move']:8} {l['eval']:>6}  ({side} win {l['win_side_to_move']:5.1f}%, "
              f"d{l['depth']})  {l['line']}")
    if cloud_lines:
        print(f"Lichess cloud eval (depth {cloud_lines[0]['depth']}, cached by Lichess):")
        for i, l in enumerate(cloud_lines, 1):
            print(f"{i}. {l['move']:8} {l['eval']:>6}  ({side} win {l['win_side_to_move']:5.1f}%)  {l['line']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
