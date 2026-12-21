#!/usr/bin/env python3
"""Analyse a whole game with the local Stockfish, Lichess-style.

Evaluates every position in the main line, then for every move computes the
mover's win% drop, a Lichess judgment (inaccuracy ?! >= 5, mistake ? >= 10,
blunder ?? >= 15 win% points), move accuracy, and the engine's best line.
Per side it reports accuracy (Lichess formula, approximated), average centipawn
loss and judgment counts.

Prints a readable report to stdout. Optionally writes an annotated PGN
([%eval] on every move, NAGs and best-line variations on flagged moves; clocks
and existing comments kept) and a JSON file with every number.

Examples:
  analyse_game.py games/<id>/source.pgn
  analyse_game.py games/<id>/source.pgn --side me --depth 20 \\
      -o games/<id>/engine/annotated.pgn --json games/<id>/engine/analysis.json
  analyse_game.py game.pgn --all            # list every move, not only flagged ones
"""

from __future__ import annotations

import argparse
import io
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import (ChessError, add_engine_args, cp_of, engine_limit, engine_name,  # noqa: E402
                      fmt_pov, game_accuracy, limit_desc, judge, line_san, load_game, move_accuracy,
                      move_label, open_engine, open_engines, engine_settings, parse_side, selector, win_percent)

import chess  # noqa: E402
import chess.engine  # noqa: E402
import chess.pgn  # noqa: E402


def terminal_info(board: chess.Board) -> dict | None:
    """Score for positions the engine can't search (mate, stalemate, draws by rule)."""
    if board.is_checkmate():
        return {"score": chess.engine.PovScore(chess.engine.Mate(0), board.turn), "pv": []}
    if board.is_stalemate() or board.is_insufficient_material():
        return {"score": chess.engine.PovScore(chess.engine.Cp(0), board.turn), "pv": []}
    return None


CHUNK = 8    # positions per work unit
WARMUP = 2   # extra later positions searched first (results discarded) to seed the hash


def analyse(game: chess.pgn.Game, limit: chess.engine.Limit, workers: int, threads: int,
            hash_mb: int) -> list[dict]:
    """Evaluate every main-line position, spread over `workers` engines of `threads` each.

    Fixed-depth searches scale badly with threads (lazy SMP searches wider, not
    faster), so several engines on separate positions are usually quicker for a
    whole game. benchmark_engine.py finds the best split for this computer.

    The game is cut into chunks of consecutive positions. Each chunk starts with a
    fresh hash (ucinewgame) and is searched backwards, beginning WARMUP positions past
    its end, so refutations found in later positions are already in the hash when the
    earlier ones are searched (like Lichess's server analysis). Without that, a
    depth-18 search from scratch can miss a refutation a few moves deep. Because each
    chunk always sees the same searches in the same order, results are reproducible
    with 1 thread per engine.
    """
    nodes = [game, *game.mainline()]
    boards = [n.board() for n in nodes]
    infos: list[dict | None] = [terminal_info(b) for b in boards]
    n = len(boards)
    todo = queue.Queue()
    for start in range(0, n, CHUNK):
        todo.put(start)
    total = sum(1 for i in infos if i is None)
    done = [0]
    lock = threading.Lock()
    t0 = time.time()
    errors: list[Exception] = []

    def work(engine):
        while True:
            try:
                start = todo.get_nowait()
            except queue.Empty:
                return
            end = min(n, start + CHUNK)
            try:
                for i in range(min(n, end + WARMUP) - 1, start - 1, -1):
                    if terminal_info(boards[i]) is not None:
                        continue
                    info = engine.analyse(boards[i], limit, game=("chunk", start))
                    if i < end:
                        infos[i] = info
                        with lock:
                            done[0] += 1
                            print(f"\r  analysed {done[0]}/{total} positions ({time.time() - t0:.0f}s)",
                                  end="", file=sys.stderr)
            except Exception as e:  # keep other workers going; reported below
                errors.append(e)
                return

    engines = open_engines(max(1, min(workers, todo.qsize())), threads, hash_mb)
    try:
        ts = [threading.Thread(target=work, args=(e,)) for e in engines]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        for e in engines:
            e.quit()
    print(file=sys.stderr)
    if errors or any(i is None for i in infos):
        raise ChessError(f"engine failed: {errors[0] if errors else 'missing results'}")
    return infos  # type: ignore[return-value]


def time_control(game) -> tuple[float, float] | None:
    """(base, increment) in seconds from the TimeControl header, if it's a clock game."""
    tc = game.headers.get("TimeControl", "")
    base, _, inc = tc.partition("+")
    try:
        return float(base), float(inc or 0)
    except ValueError:
        return None  # "-", "1/86400" (daily) ...


def fmt_clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def build_report(game, infos) -> dict:
    nodes = [game, *game.mainline()]
    start_color = game.board().turn
    tc = time_control(game)
    # Time spent is measured from each side's own previous clock, so the first move of each
    # side has none (Lichess doesn't add the increment on it, and berserk halves the clock).
    last_clock: dict[chess.Color, float] = {}
    increment: dict[chess.Color, float] = {}
    white_wins = [win_percent(info["score"].white()) for info in infos]
    moves, accs = [], []
    for i in range(1, len(nodes)):
        node, before_info, after_info = nodes[i], infos[i - 1], infos[i]
        board = nodes[i - 1].board()
        mover = board.turn
        wb = win_percent(before_info["score"].pov(mover))
        wa = win_percent(after_info["score"].pov(mover))
        loss = max(0.0, wb - wa)
        acc = move_accuracy(wb, wa)
        accs.append(acc)
        best_pv = before_info.get("pv") or []
        best = best_pv[0] if best_pv else None
        j = judge(loss) if best is not None and best != node.move else None
        cp_loss = max(0, cp_of(before_info["score"].pov(mover)) - cp_of(after_info["score"].pov(mover)))
        clock, spent = node.clock(), None
        if clock is not None and tc:
            if mover in last_clock:
                spent = round(max(0.0, last_clock[mover] + increment[mover] - clock), 1)
            else:
                # A first clock at half the base or less means a Lichess berserk: no increment.
                increment[mover] = 0.0 if tc[0] > 0 and clock <= tc[0] / 2 + 1 else tc[1]
            last_clock[mover] = clock
        moves.append({
            "ply": board.ply() + 1,
            "at": selector(node),
            "color": "white" if mover else "black",
            "label": move_label(board, node.move),
            "san": board.san(node.move),
            "uci": node.move.uci(),
            "eval_before": fmt_pov(before_info["score"]),
            "eval_after": fmt_pov(after_info["score"]),
            "win_before": round(wb, 1),
            "win_after": round(wa, 1),
            "win_loss": round(loss, 1),
            "cp_loss": cp_loss,
            "accuracy": round(acc, 1),
            "judgment": j[0] if j else None,
            "best": board.san(best) if best else None,
            "best_line": line_san(board, best_pv, 10),
            "depth": before_info.get("depth"),
            "clock": clock,
            "time_spent": spent,
        })
    sides = {}
    accuracy = game_accuracy(white_wins, accs, start_color)
    for color in ("white", "black"):
        ms = [m for m in moves if m["color"] == color]
        if not ms:
            continue
        sides[color] = {
            "player": game.headers.get(color.capitalize(), "?"),
            "accuracy": accuracy.get(color),
            "acpl": round(sum(m["cp_loss"] for m in ms) / len(ms)),
            "inaccuracies": sum(m["judgment"] == "inaccuracy" for m in ms),
            "mistakes": sum(m["judgment"] == "mistake" for m in ms),
            "blunders": sum(m["judgment"] == "blunder" for m in ms),
        }
    return {"sides": sides, "moves": moves}


def annotate(game: chess.pgn.Game, infos: list[dict], report: dict) -> chess.pgn.Game:
    """Annotated copy: [%eval] everywhere, NAG + comment + best line on flagged moves."""
    out = chess.pgn.read_game(io.StringIO(str(game)))
    nodes = [out, *out.mainline()]
    for i in range(1, len(nodes)):
        node, info, m = nodes[i], infos[i], report["moves"][i - 1]
        node.set_eval(info["score"], info.get("depth"))
        if m["judgment"]:
            name = m["judgment"].capitalize()
            node.nags.add({"blunder": chess.pgn.NAG_BLUNDER, "mistake": chess.pgn.NAG_MISTAKE,
                           "inaccuracy": chess.pgn.NAG_DUBIOUS_MOVE}[m["judgment"]])
            node.comments.append(f"{name} ({m['eval_before']} → {m['eval_after']}). "
                                 f"{m['best']} was best.")
            pv = infos[i - 1].get("pv") or []
            if pv:
                var = node.parent.add_variation(pv[0])
                for mv in pv[1:10]:
                    var = var.add_variation(mv)
    return out


def print_report(game, report: dict, engine_desc: str, side, show_all: bool) -> None:
    h = game.headers
    print(f"{h.get('White', '?')} vs {h.get('Black', '?')}  {h.get('Result', '')}  "
          f"({h.get('Event', '')}, {h.get('Date', '')})")
    print(f"Engine: {engine_desc}. Evals are from White's point of view.")
    print()
    for color, s in report["sides"].items():
        acc = f"{s['accuracy']}%" if s.get("accuracy") is not None else "?"
        print(f"{color.capitalize():5} {s['player']:20} accuracy {acc:>6}  ACPL {s['acpl']:>3}  "
              f"inaccuracies {s['inaccuracies']}  mistakes {s['mistakes']}  blunders {s['blunders']}")
    print()
    sym = {"blunder": "??", "mistake": "?", "inaccuracy": "?!"}
    shown = [m for m in report["moves"]
             if (show_all or m["judgment"]) and (side is None or m["color"] == ("white" if side else "black"))]
    title = "All moves" if show_all else "Flagged moves"
    if side is not None:
        title += f" ({'White' if side else 'Black'} only)"
    print(f"{title}:" if shown else f"{title}: none")
    for m in shown:
        mark = sym.get(m["judgment"], "")
        line = f"  [{m['at']:>4}] {m['label'] + mark:16} {m['eval_before']:>6} → {m['eval_after']:<6}"
        line += f" win {m['win_before']:5.1f}% → {m['win_after']:5.1f}%"
        if m.get("time_spent") is not None:
            line += f"  {m['time_spent']:>4.0f}s, {fmt_clock(m['clock'])} left"
        if m["judgment"] or show_all:
            if m["best"] and m["best"] != m["san"]:
                line += f"  best {m['best']}: {m['best_line']}"
        print(line)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Analyse a game with Stockfish, Lichess-style.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    ap.add_argument("pgn", help="PGN file ('-' for stdin)")
    ap.add_argument("--game", type=int, default=1, help="which game in a multi-game PGN (1-based)")
    add_engine_args(ap, depth=20, threads=False, hash_mb=64)
    ap.add_argument("--workers", type=int,
                    help="parallel engines (default: from knowledge/machine.json, see benchmark_engine.py)")
    ap.add_argument("--threads", type=int, help="threads per engine (default: from knowledge/machine.json)")
    ap.add_argument("--side", choices=["white", "black", "me", "both"], default="both",
                    help="only list this side's moves ('me' = the account in knowledge/profile.json)")
    ap.add_argument("--all", action="store_true", help="list every move, not only flagged ones")
    ap.add_argument("-o", "--out", help="write an annotated PGN here")
    ap.add_argument("--json", help="write the full analysis as JSON here")
    opts = ap.parse_args(argv)

    try:
        game = load_game(opts.pgn, opts.game)
        side = parse_side(opts.side, game)
        if not list(game.mainline_moves()):
            raise ChessError("the game has no moves")
        limit = engine_limit(opts)
        probe = open_engine(1, 16)
        name = engine_name(probe)
        probe.quit()
        desc = f"{name}, {limit_desc(limit)}" + ("/position" if limit.time else "")
        settings = engine_settings()
        workers = opts.workers or settings["analysis_workers"]
        threads = opts.threads or settings["analysis_threads"]
        infos = analyse(game, limit, workers, threads, opts.hash)
        report = build_report(game, infos)
        sys.stdout.reconfigure(encoding="utf-8")
        print_report(game, report, desc, side, opts.all)

        if opts.out:
            Path(opts.out).parent.mkdir(parents=True, exist_ok=True)
            Path(opts.out).write_text(str(annotate(game, infos, report)) + "\n", encoding="utf-8")
            print(f"wrote {opts.out}", file=sys.stderr)
        if opts.json:
            Path(opts.json).parent.mkdir(parents=True, exist_ok=True)
            data = {"engine": desc, "headers": dict(game.headers), **report}
            Path(opts.json).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
            print(f"wrote {opts.json}", file=sys.stderr)
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
