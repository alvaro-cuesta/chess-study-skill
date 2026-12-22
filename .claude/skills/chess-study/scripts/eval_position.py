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
  eval_position.py game.pgn --at 11b --character        # positional or engine-deep?
  eval_position.py game.pgn --at 11b --compare "O-O,O-O-O" --then "c6 f4"   # like with like

Scores are shown from White's point of view (like Lichess) and as win% for the
side to move.

--character adds evidence for whether the best move's edge is positional or rests on
deep calculation: how many moves keep the eval, how many of the opponent's replies to
the best move keep theirs, how forcing the best line is, whether a shallow search
agrees, and which moves recur across the lines (the plan's signs). They are signs to
weigh, not a verdict.

--compare plays each candidate, then the same follow-up (--then), and evaluates both
points, so candidates are compared like with like rather than each by its own best line.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import (PIECE_VALUES, ChessError, add_engine_args, add_position_args,  # noqa: E402
                      cloud_eval, engine_limit, engine_name, fmt_pov, limit_desc, line_san, open_engine,
                      opening_name, parse_move, resolve_position, win_percent)

import chess  # noqa: E402
import chess.engine  # noqa: E402


CHARACTER_LINES = 5     # lines searched for --character
NEAR = 5.0              # win% points from the best that still "keeps the eval" (Lichess inaccuracy)
FORCING_PLIES = 10      # plies of the best line checked for checks and captures
SHALLOW_DEPTH = 8       # the quick search compared with the full one
PLAN_PLIES = 8          # plies of each line scanned for recurring moves
TACTIC_PLIES = 6        # material won this early (and kept) means a short tactic


def _material(board: chess.Board, color: chess.Color) -> int:
    return sum(PIECE_VALUES[t] * (len(board.pieces(t, color)) - len(board.pieces(t, not color)))
               for t in range(1, 6))


def _win(info: dict, color: chess.Color) -> float:
    return win_percent(info["score"].pov(color))


def character_searches(engine, board: chess.Board, infos: list[dict], limit) -> tuple:
    """The extra searches --character needs: a shallow one, and the replies to the best move."""
    shallow = engine.analyse(board, chess.engine.Limit(depth=SHALLOW_DEPTH))
    replies = []
    best = (infos[0].get("pv") or [None])[0] if infos else None
    if best is not None:
        after = board.copy()
        after.push(best)
        if not after.is_game_over():
            n = min(CHARACTER_LINES, after.legal_moves.count())
            replies = engine.analyse(after, limit, multipv=n)
    return shallow, replies


def _recurring(start: chess.Board, pvs: list[list[chess.Move]], color: chess.Color) -> list[str]:
    """Moves by `color` that appear in two or more of the lines (first PLAN_PLIES plies)."""
    seen: dict[str, set[int]] = {}
    for i, pv in enumerate(pvs):
        b = start.copy()
        for m in pv[:PLAN_PLIES]:
            if b.turn == color:
                seen.setdefault(b.san(m).rstrip("+#"), set()).add(i)
            b.push(m)
    return [f"{san} ({len(ix)} of {len(pvs)} lines)" for san, ix in
            sorted(seen.items(), key=lambda kv: -len(kv[1])) if len(ix) >= 2]


def character(board: chess.Board, infos: list[dict], shallow: dict, replies: list[dict]) -> dict:
    me = board.turn
    infos = [i for i in infos if i.get("pv")]
    best_win = _win(infos[0], me)
    near = [i for i in infos if _win(i, me) >= best_win - NEAR]
    pv = infos[0]["pv"]
    start = _material(board, me)

    def settled(n: int) -> int:
        """Material after n plies of the best line, finishing any exchange in progress."""
        b = board.copy()
        for m in pv[:n]:
            b.push(m)
        k = n
        while k < len(pv) and k < n + 4 and b.is_capture(pv[k]):
            b.push(pv[k])
            k += 1
        return _material(b, me) - start

    b, forcing = board.copy(), 0
    for m in pv[:FORCING_PLIES]:
        forcing += b.is_capture(m) or b.gives_check(m)
        b.push(m)
    plies = min(len(pv), FORCING_PLIES)
    early = settled(min(TACTIC_PLIES, plies))
    late = settled(plies)
    shallow_move = (shallow.get("pv") or [None])[0]
    shallow_win = _win(shallow, me)
    out = {
        "moves_keeping_eval": [board.san(i["pv"][0]) for i in near],
        "lines_searched": len(infos),
        "best_line_forcing": f"{forcing} of {plies} plies are checks or captures",
        "forcing_ratio": round(forcing / plies, 2) if plies else 0,
        "best_line_material": {f"after {min(TACTIC_PLIES, plies)} plies": early,
                               f"after {plies} plies": late},
        "shallow_search": {"depth": SHALLOW_DEPTH,
                           "move": board.san(shallow_move) if shallow_move else None,
                           "same_move": shallow_move == pv[0],
                           "win_difference": round(best_win - shallow_win, 1)},
    }
    after = board.copy()
    after.push(pv[0])
    replies = [r for r in replies if r.get("pv")]
    if replies:
        them = not me
        best_reply = _win(replies[0], them)
        out["replies_to_best"] = {
            "move": board.san(pv[0]),
            "replies_keeping_eval": [after.san(r["pv"][0]) for r in replies
                                     if _win(r, them) >= best_reply - NEAR],
            "replies_searched": len(replies)}
        out["recurring_after_best"] = _recurring(after, [r["pv"] for r in replies], me)
    if len(near) >= 2:
        out["recurring_in_moves_keeping_eval"] = _recurring(board, [i["pv"] for i in near], me)

    pos, deep, tactic = [], [], []
    rk = out.get("replies_to_best", {}).get("replies_keeping_eval", [])
    legal_replies = after.legal_moves.count()
    if legal_replies < 3:
        replies = []  # a check with one or two answers says nothing about how narrow the line is
    mate = infos[0]["score"].pov(me).mate()
    if mate is not None and mate > 0:
        if mate <= 3:
            tactic.append(f"forced mate in {mate}: a short tactic")
        else:
            deep.append(f"forced mate in {mate}: a long calculation")
    elif early >= 1 and late >= 1:
        tactic.append(f"the best line wins material within {min(TACTIC_PLIES, plies)} plies "
                      f"and keeps it ({late:+d}): a short tactic explains it")
    elif late >= 1 and out["forcing_ratio"] >= 0.4:
        tactic.append(f"a forcing line wins material by ply {plies} ({late:+d}), giving some "
                      "first: a combination explains it")
    if late <= -1 and best_win >= 50 + NEAR:
        pos.append(f"the best line gives material ({late:+d}) and still keeps the edge: "
                   "compensation (activity, king safety, structure) to explain")
    concrete = bool(tactic) or (mate is not None and mate > 0)
    if concrete:
        pass  # the replies and quiet-line signs below are explained by the material or the mate
    elif replies and len(rk) >= 3:
        pos.append(f"{len(rk)} of the opponent's replies keep their eval: the edge doesn't hang on one line")
    if replies and len(rk) <= 1 and len(near) <= 1:
        deep.append("one move keeps the eval and one reply holds: a narrow, concrete line")
    if not concrete:  # an exchange or a mating attack is forcing by nature
        if out["forcing_ratio"] <= 0.3:
            pos.append("the best line is mostly quiet moves")
        elif out["forcing_ratio"] >= 0.5:
            deep.append("the best line is mostly checks and captures")
        if out.get("recurring_after_best") or out.get("recurring_in_moves_keeping_eval"):
            pos.append("moves recur across the lines: look there for the plan")
    sw = out["shallow_search"]
    shallow_note = None
    if sw["same_move"] and abs(sw["win_difference"]) <= NEAR:
        shallow_note = f"a depth-{SHALLOW_DEPTH} search already agrees: it doesn't take depth to see"
    elif not sw["same_move"] or abs(sw["win_difference"]) > 2 * NEAR:
        deep.append(f"a depth-{SHALLOW_DEPTH} search disagrees: it takes depth to see")
    out["short_tactic_signs"], out["positional_signs"], out["engine_deep_signs"] = tactic, pos, deep
    out["against_engine_deep"] = shallow_note
    return out


def print_character(c: dict) -> None:
    print("\nCharacter (signs to weigh, not a verdict):")
    print(f"  Moves that keep the eval (within {NEAR:g} win%): "
          f"{', '.join(c['moves_keeping_eval'])} (of {c['lines_searched']} searched)")
    if "replies_to_best" in c:
        r = c["replies_to_best"]
        print(f"  Replies to {r['move']} that keep the opponent's eval: "
              f"{', '.join(r['replies_keeping_eval'])} (of {r['replies_searched']} searched)")
    mat = ", ".join(f"{v:+d} {k}" for k, v in c["best_line_material"].items() if v is not None)
    print(f"  Best line: {c['best_line_forcing']}; material for the side to move: {mat}")
    sw = c["shallow_search"]
    print(f"  Depth-{sw['depth']} search: {sw['move']}"
          f"{' (same move)' if sw['same_move'] else ' (different move)'}, "
          f"{sw['win_difference']:+.1f} win% from the full search")
    for key, label in (("recurring_after_best", "Recurring in the lines after the best move"),
                       ("recurring_in_moves_keeping_eval", "Recurring in the moves that keep the eval")):
        if c.get(key):
            print(f"  {label}: {', '.join(c[key])}")
    print(f"  Short-tactic signs: {'; '.join(c['short_tactic_signs']) or 'none'}")
    print(f"  Positional signs: {'; '.join(c['positional_signs']) or 'none'}")
    print(f"  Engine-deep signs: {'; '.join(c['engine_deep_signs']) or 'none'}"
          + (f" ({c['against_engine_deep']})" if c.get("against_engine_deep") else ""))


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
    except ChessError as e:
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
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    add_position_args(ap)
    add_engine_args(ap, movetime=5)
    ap.add_argument("--multipv", type=int, default=3, help="number of lines (default 3)")
    ap.add_argument("--moves", help="only consider these moves (SAN or UCI, comma separated)")
    ap.add_argument("--pv-length", type=int, default=12, help="moves shown per line (default 12)")
    ap.add_argument("--character", action="store_true",
                    help="add evidence for positional vs engine-deep (runs extra searches)")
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
        if opts.character and not root_moves:
            multipv = max(multipv, CHARACTER_LINES)
        multipv = min(multipv, board.legal_moves.count())

        limit = engine_limit(opts)
        engine = open_engine(opts.threads, opts.hash, opts.engine, limit.time)
        try:
            infos = engine.analyse(board, limit, multipv=multipv, root_moves=root_moves)
            name = engine_name(engine)
            extra = character_searches(engine, board, infos, limit) if opts.character else None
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

    char = character(board, infos, *extra) if extra else None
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
        if char:
            out["character"] = char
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
    if char:
        print_character(char)
    return 0


if __name__ == "__main__":
    sys.exit(main())
