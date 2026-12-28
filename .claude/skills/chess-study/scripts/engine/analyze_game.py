#!/usr/bin/env python3
"""Analyze a whole game with a local engine, Lichess-style.

Evaluates every position in the main line, then for every move computes the
mover's win% drop, a Lichess judgment (inaccuracy ?! >= 5, mistake ? >= 10,
blunder ?? >= 15 win% points), move accuracy, and the engine's best line.
Per side it reports accuracy (Lichess formula, approximated), average centipawn
loss and judgment counts.

Prints a readable report to stdout. Optionally writes an annotated PGN
([%eval] on every move, NAGs and best-line variations on flagged moves; clocks
and existing comments kept) and a JSON file with every number.

Examples:
  analyze_game.py data/games/<id>/source.pgn --engine stockfish
  analyze_game.py data/games/<id>/source.pgn --engine stockfish --side me --depth 20 \\
      -o data/games/<id>/engine/annotated.pgn --json data/games/<id>/engine/analysis.json
  analyze_game.py game.pgn --engine stockfish --all   # list every move, not only flagged ones
  analyze_game.py game.pgn --engine stockfish --side me --verify   # re-search flagged moves deeper

--verify:
- Re-searches the positions before and after every flagged move, and every move within 3 win%
  points of being flagged, with one engine on all threads: to --verify-depth, at most
  --verify-time per search. Positions with a deeper Lichess cloud eval (the opening, usually)
  take that instead, with stockfish, which made them. Latest positions go first, so
  refutations carry back through the hash.
- A search that visited fewer positions than the first pass and got no deeper is tried once
  more, then dropped if still smaller; the report says how many. (Reported depth alone is no
  guide: it isn't comparable between one thread and many, or a cold and a warm hash.)
- When a judgment changes, the moves next to it are re-searched too. The report ends with
  the judgments that changed, and the JSON marks each move `verified` (with
  `first_pass_judgment` when it changed).
- About 8 minutes for a 40-move game on a 6-core CPU: run it in the background. Not exactly
  reproducible, because its searches are limited by time and use several threads.
- It takes the whole game, not one move. To look deeper at a single move, or when a verified
  mark is still in doubt, give the move played and the best one a long search:
  eval_position.py ... --engine stockfish --moves "O-O-O,O-O" --movetime 60 (from the position
  before the move).

--engine says which engine; there is no default (install_engine.py --help says what each is good
at). Not maia3: it does estimate who is winning, but without looking ahead, so it would leave
most mistakes unmarked (in a trial, 120 of the 174 that stockfish marked).
- The marks are that engine's own opinion, on its own scale. stockfish's compare with Lichess's,
  which uses it too. lc0 may judge quiet positions differently: compare which moves they mark, not
  the numbers, and check one with stockfish before you teach it.
- lc0's marks come out too harsh: its evals grow faster in a good position, and the thresholds
  are Lichess's. In a test game it gave ?? to three moves that another engine only gave ?!.
- lc0 gets 5 s per position instead of a depth, because its depth doesn't compare, and one
  position at a time, so a game takes several minutes. Its nvidia build gets 1 s: on a GTX 1060
  it saw more in 1 s than the CPU in 4 s.

Notes:
- The report lists the flagged moves with an --at selector for each, evals and win% before
  and after, time spent on the move and clock left (from [%clk]), and the best line.
- The first pass runs several engines in parallel (benchmark_engine.py --help says how
  many): about 35 s for a 75-ply game at depth 20 with stockfish on a 6-core CPU.
- The same game at the same depth and hash gives the same report. The hash size (shown in
  the report) can tip a borderline judgment, so don't read much into a mark near a
  threshold.
- Depth matters: at depth 18, a refutation 3 moves deep (15... f5 after 15. Qg4 in the test
  game) went unseen. Only lower the depth for a rough first pass.
- eval_position.py's default 5 s reaches about the same depth as the first pass, so it is
  not a deeper second opinion. Use it for the candidate moves and lines you are going to
  talk about.
- What it doesn't flag: moves in already-won or already-lost positions, where win% hardly
  moves; blunders the first pass didn't see, because --verify only re-searches moves that
  were flagged or close to it; and moments that cost nothing but teach something. No mark
  means no big drop at this depth, not that nothing happened.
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

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from chesskit import (ChessError, add_engine_args, chosen_engine, cloud_eval, cp_of, engine_limit, engine_name,  # noqa: E402
                      fmt_pov, game_accuracy, limit_desc, judge, line_san, load_game, move_accuracy,
                      move_label, open_engine, open_engines, engine_settings, hash_size, parse_side, selector, win_percent)
from install_engine import base  # noqa: E402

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


VERIFY_MIN_LOSS = 3.0  # --verify also re-searches moves this close to an inaccuracy (win% points; quoted in --help)
VERIFY_ROUNDS = 3      # rounds of "re-search the neighbors whose judgment changed"
CHUNK = 8    # positions per work unit
WARMUP = 2   # extra later positions searched first (results discarded) to seed the hash


def analyze(kind: str, game: chess.pgn.Game, limit: chess.engine.Limit, workers: int, threads: int | None,
            hash_mb: int | None) -> list[dict]:
    """Evaluate every main-line position, spread over `workers` engines of `threads` each.

    Fixed-depth searches scale badly with threads (lazy SMP searches wider, not
    faster), so several engines on separate positions are usually quicker for a
    whole game. benchmark_engine.py finds the best split for this computer.

    The game is cut into chunks of consecutive positions. Each chunk starts with a
    fresh hash (ucinewgame) and is searched backward, beginning WARMUP positions past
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
                            print(f"\r  analyzed {done[0]}/{total} positions ({time.time() - t0:.0f}s)",
                                  end="", file=sys.stderr)
            except Exception as e:  # keep other workers going; reported below
                errors.append(e)
                return

    engines = open_engines(kind, max(1, min(workers, todo.qsize())), threads, hash_mb)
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


def _moves_to_check(report: dict, side) -> list[int]:
    """0-based indices of moves worth verifying: flagged, or close to it."""
    return [k for k, m in enumerate(report["moves"])
            if (m["judgment"] or m["win_loss"] >= VERIFY_MIN_LOSS)
            and (side is None or m["color"] == ("white" if side else "black"))]


def verify(kind: str, game, infos: list[dict], report: dict, depth: int, seconds: float, hash_mb: int | None,
           side, server: str | None = None) -> dict:
    """Re-search the positions around flagged moves deeper, in place: to `depth`, at most
    `seconds` each (twice that when the first try is a smaller search than the first
    pass). "Smaller" means fewer nodes and no more depth: depth alone doesn't compare
    one thread with many, or a cold hash with a warm one. A result that is still smaller
    is discarded.

    Move k goes from position k to position k+1, so both are re-searched. A deeper
    eval of a position also changes the move before it and the move after it; those
    moves are re-searched too when their judgment changes, for up to VERIFY_ROUNDS
    rounds. Returns a summary of what was searched and what changed."""
    boards = [n.board() for n in [game, *game.mainline()]]
    first = {k: m["judgment"] for k, m in enumerate(report["moves"])}
    searched: set[int] = set()
    depths: list[int] = []
    kept_first = 0
    pending = {p for k in _moves_to_check(report, side) for p in (k, k + 1)}
    # Lichess's cached deep evals cover the opening: use them where deeper than the target. They are
    # Stockfish's, so they don't mix with another engine's scale.
    # Ask in game order and stop at the first position Lichess doesn't have.
    cloud: dict[int, dict] = {}
    for p in sorted(pending) if base(kind) == "stockfish" else ():
        c = cloud_eval(boards[p]) if terminal_info(boards[p]) is None else None
        if not c:
            break
        if (c[0]["depth"] or 0) > depth:
            cloud[p] = c[0]
    engine = open_engine(kind, None, hash_mb, server, seconds)
    t0 = time.time()
    try:
        for _ in range(VERIFY_ROUNDS):
            todo = sorted((p for p in pending - searched if terminal_info(boards[p]) is None), reverse=True)
            if not todo:
                break
            print(f"  verifying {len(todo)} positions (depth {depth}, at most {seconds:g}s each: "
                  f"up to {len(todo) * seconds / 60:.1f} min)", file=sys.stderr)
            for n, p in enumerate(todo, 1):
                if p in cloud:
                    infos[p] = cloud[p]
                    depths.append(cloud[p]["depth"])
                    searched.add(p)
                    continue
                first_depth, first_nodes = infos[p].get("depth") or 0, infos[p].get("nodes") or 0
                info = engine.analyse(boards[p], chess.engine.Limit(depth=depth, time=seconds))
                nodes = info.get("nodes") or 0
                if nodes <= first_nodes and (info.get("depth") or 0) <= first_depth:
                    # One more try, continuing from what the first left in the hash.
                    info = engine.analyse(boards[p], chess.engine.Limit(depth=depth, time=seconds))
                    nodes += info.get("nodes") or 0
                if nodes > first_nodes or (info.get("depth") or 0) > first_depth:
                    infos[p] = info
                else:
                    kept_first += 1
                depths.append(infos[p].get("depth") or 0)
                searched.add(p)
                print(f"\r  verified {n}/{len(todo)} ({time.time() - t0:.0f}s)", end="", file=sys.stderr)
            print(file=sys.stderr)
            new = build_report(game, infos)
            changed = {k for k, m in enumerate(new["moves"]) if m["judgment"] != report["moves"][k]["judgment"]}
            report["moves"], report["sides"] = new["moves"], new["sides"]
            pending = {p for k in changed | set(_moves_to_check(report, side)) for p in (k, k + 1)}
    finally:
        engine.quit()
    changes = []
    for k, m in enumerate(report["moves"]):
        m["verified"] = k in searched and k + 1 in searched
        if m["judgment"] != first[k]:
            m["first_pass_judgment"] = first[k]
            if side is None or m["color"] == ("white" if side else "black"):
                changes.append({"at": m["at"], "label": m["label"], "before": first[k], "after": m["judgment"],
                                "eval_before": m["eval_before"], "eval_after": m["eval_after"]})
    return {"depth_target": depth, "seconds": seconds, "positions": len(searched),
            "time": round(time.time() - t0), "kept_first_pass": kept_first,
            "from_cloud": sorted(p for p in cloud if p in searched),
            "depths": [min(depths), max(depths)] if depths else None, "changes": changes}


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


def print_verification(v: dict) -> None:
    sym = {"blunder": "??", "mistake": "?", "inaccuracy": "?!", None: " (not flagged)"}
    d = f", depth {v['depths'][0]}-{v['depths'][1]}" if v["depths"] else ""
    print(f"\nVerification: {v['positions']} positions re-searched in {v['time']}s "
          f"(target depth {v['depth_target']}, at most {v['seconds']:g}s each{d}).")
    if v["from_cloud"]:
        print(f"  {len(v['from_cloud'])} opening position(s) taken from Lichess's cloud eval "
              "(deeper than the target).")
    if v["kept_first_pass"]:
        print(f"  {v['kept_first_pass']} position(s) got a smaller search than the first pass "
              "in the time given; their first-pass evals are kept.")
    if not v["changes"]:
        print("  No judgment changed.")
    for c in v["changes"]:
        print(f"  [{c['at']:>4}] {c['label']}: {sym[c['before']].strip()} → {sym[c['after']].strip()} "
              f"({c['eval_before']} → {c['eval_after']})")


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
        description="Analyze a game with a local engine, Lichess-style.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("pgn", help="PGN file ('-' for stdin)")
    ap.add_argument("--game", type=int, default=1, help="which game in a multi-game PGN (1-based)")
    add_engine_args(ap, depth=20, threads=False)
    ap.add_argument("--workers", type=int,
                    help="parallel engines (default: chosen for this computer)")
    ap.add_argument("--threads", type=int, help="threads per engine (default: chosen for this computer)")
    ap.add_argument("--side", choices=["white", "black", "me", "both"], default="both",
                    help="only list this side's moves ('me' = the account in data/knowledge/profile.json)")
    ap.add_argument("--all", action="store_true", help="list every move, not only flagged ones")
    ap.add_argument("--verify", action="store_true",
                    help="re-search the positions around flagged moves deeper with all threads, "
                         "and report judgments that change")
    ap.add_argument("--verify-depth", type=int, default=24, help="target depth for --verify (default 24)")
    ap.add_argument("--verify-time", type=float, default=15.0,
                    help="seconds per search for --verify (default 15; a position that falls short "
                         "of the first pass + 2 gets a second search)")
    ap.add_argument("--verify-hash", type=int, metavar="MB",
                    help="engine hash for --verify (default: chosen for --verify-time and the free memory)")
    ap.add_argument("-o", "--out", help="write an annotated PGN here")
    ap.add_argument("--json", help="write the full analysis as JSON here")
    opts = ap.parse_args(argv)

    try:
        game = load_game(opts.pgn, opts.game)
        side = parse_side(opts.side, game)
        if not list(game.mainline_moves()):
            raise ChessError("the game has no moves")
        kind = chosen_engine(opts)  # checks the server now, not after the first pass
        if base(kind) == "maia3":
            raise ChessError("maia3 doesn't look ahead, so it would miss most mistakes; ask it about one position: "
                             "eval_position.py --engine maia3 --elo ...")
        limit = engine_limit(opts)
        if base(kind) == "lc0" and not (opts.depth or opts.movetime):
            limit = chess.engine.Limit(time=1 if "nvidia" in kind else 5)
        probe = open_engine(kind, 1, 16)
        name = engine_name(probe, kind)
        probe.quit()
        desc = f"{name}, {limit_desc(limit)}" + ("/position" if limit.time else "")
        settings = engine_settings(kind)
        workers = opts.workers or settings["analysis_workers"]
        threads = opts.threads or settings["analysis_threads"]
        hash_mb = None
        if base(kind) == "stockfish":
            hash_mb = opts.hash or hash_size(kind, threads, engines=workers)
            desc += f", {hash_mb} MB hash"  # it can tip a borderline judgment
        infos = analyze(kind, game, limit, workers, threads, hash_mb)
        report = build_report(game, infos)
        verification = None
        if opts.verify:
            verification = verify(kind, game, infos, report, opts.verify_depth, opts.verify_time,
                                  opts.verify_hash, side, opts.server)
            desc += (f"; flagged moves re-searched to depth {opts.verify_depth} "
                     f"(at most {opts.verify_time:g}s/position)")
        sys.stdout.reconfigure(encoding="utf-8")
        print_report(game, report, desc, side, opts.all)
        if verification:
            print_verification(verification)

        if opts.out:
            Path(opts.out).parent.mkdir(parents=True, exist_ok=True)
            Path(opts.out).write_text(str(annotate(game, infos, report)) + "\n", encoding="utf-8", newline="\n")
            print(f"wrote {opts.out}", file=sys.stderr)
        if opts.json:
            Path(opts.json).parent.mkdir(parents=True, exist_ok=True)
            data = {"engine": desc, "headers": dict(game.headers), **report}
            if verification:
                data["verification"] = verification
            Path(opts.json).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8", newline="\n")
            print(f"wrote {opts.json}", file=sys.stderr)
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
