#!/usr/bin/env python3
"""Benchmark an engine on this computer and save the best settings.

Read first:
- Optional: without it the tools choose the settings themselves. Worth running once on a computer that is
  used again and again, not on a temporary machine.
- Run nothing else meanwhile.

Every engine, in any installed configuration (--build, --net). What there is to measure
depends on it:

  stockfish  - Many positions at a fixed depth (analyze_game.py). Tries splitting the CPU into
               W engines x T threads each and keeps the best wall time, start-up included.
             - One position for a fixed time (eval_position.py). Tries thread counts and keeps
               the one with the highest nodes per second (the smallest count within 5% of the
               best). Then measures how fast such a search fills the hash (MB per second), from
               which the tools size it for each search's length and the memory free then.
             - Many positions as eval_many.py asks them, with the best split, to know how long
               they take.
  lc0        - One position for a fixed time, with several thread counts, as above. The best is
               used for whole games too. Its own choice can be far from the best: on a 6-core CPU
               with a GTX 1060, the best saw 1.25 times more on the card and 2.9 times on the CPU.
             - Many positions, with one copy and with several. On the CPU several do better; on a
               graphics card they only share it.
  maia3      - How long it takes to start and to answer about one position.
             - Many positions, 32 and 256 at once. On a graphics card, also in half precision (fp16),
               which on some is much faster and changes no chance by more than 0.5 points.

Of the settings within 5% of the fastest it keeps the smallest: fewest engines, threads or
positions at once.

Results go to .cache/machine.json, which chesskit.engine_settings() reads: one entry per
engine and configuration, with its version. Tools ignore an entry (and say so) with another
version or CPU. Takes about 3 minutes for stockfish (--quick: about 1), and 1 to 3 for each
configuration of the rest: 16 in all for nine of them on a 6-core CPU with a GTX 1060.

Examples:
  benchmark_engine.py --engine stockfish
  benchmark_engine.py --engine stockfish --quick   # fewer configurations, shallower
  benchmark_engine.py --engine lc0 --build nvidia --net medium
  benchmark_engine.py --engine maia3
  benchmark_engine.py --missing                    # all that is installed and not measured yet
  benchmark_engine.py --show                       # what is measured, to choose an engine by
  benchmark_engine.py --decline                    # the user doesn't want it: don't offer it again

Notes:
- The tools read the results by themselves: threads, hash, engines at the same time, and which of an
  engine's builds is faster here, when --build doesn't say. Nothing has to be copied anywhere.
- Not needed. Without it:
    lc0      chooses its own threads.
    stockfish's settings come from the CPUs and free memory this process may use, container
    limits included:
      threads  all but one. The whole-game pass uses that many one-thread engines, or fewer if
               memory is short.
      hash     sized so a search ends at most half full, from its length and thread count (a
               5 s search on 12 threads gets 256 or 512 MB, a 15 s one 1 GB). The whole-game
               pass gets 64 MB per engine, whatever the computer: a fixed depth takes about the
               same number of nodes on any, and one size keeps reports comparable. All together,
               at most half of the memory left free after the engines themselves; a note says
               when that made it smaller.
  --threads, --workers, --hash and --verify-hash override all this.
- --show is to know what a larger network or many positions would cost here, not which plays better.
- Only what is installed can be measured. For how maia3's networks compare before installing one, in
  accuracy and time, see install_engine.py --help.
- Nodes per second compare the settings of one engine, not two engines or two networks: each
  counts differently, and a larger network sees fewer but judges each better.
- Sources for stockfish's defaults: its FAQ
  (https://github.com/official-stockfish/Stockfish/wiki/Stockfish-FAQ#optimal-settings) and
  `speedtest` (src/benchmark.cpp: all threads, hash about half full).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import queue
import random
import re
import subprocess
import sys
import threading
import time
from itertools import product
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import (ANALYSIS_HASH, MACHINE_FILE, ChessError, add_engine_choice, benchmarks, configured,  # noqa: E402
                      hash_size, installed_engine, label, open_engine, open_engines, play_line)
from eval_many import NODES, Asked, ask_engines, ask_maia, start  # noqa: E402
from engines import ENGINES, base, installed, net_for, parts  # noqa: E402
from paths import need  # noqa: E402
from machine import available_cpus  # noqa: E402

import chess  # noqa: E402
import chess.engine  # noqa: E402

# Fixed, varied test positions: openings into middlegames, plus endgames.
LINES = [
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Nb8 d4 Nbd7 c4 c6",
    "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7 Qd2 O-O O-O-O Nbd7 g4 b5",
    "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4 b6 cxd5 Nxd5 Bxe7 Qxe7 Nxd5 exd5 Rc1 Be6",
    "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6 d5 Ne7 Ne1 Nd7 Nd3 f5 Bd2 Nf6",
    "e4 e6 d4 d5 Nc3 Nf6 Bg5 Be7 e5 Nfd7 Bxe7 Qxe7 f4 a6 Nf3 c5 Qd2 Nc6 dxc5 Qxc5 Bd3 b5",
    "c4 e5 Nc3 Nf6 Nf3 Nc6 g3 d5 cxd5 Nxd5 Bg2 Nb6 O-O Be7 d3 O-O a3 Be6 b4 a5 b5 Nd4",
]
ENDGAMES = [
    "8/5pk1/6p1/R7/5P2/r5P1/5K2/8 w - - 0 1",
    "8/p4k2/1p2pp2/3n4/3P4/2B2P2/PP3K2/8 w - - 0 1",
]


def test_positions() -> list[chess.Board]:
    boards = []
    for line in LINES:
        moves = line.split()
        for n in (8, 12, 16, 20, len(moves)):
            boards.append(play_line(chess.Board(), " ".join(moves[:n])))
    boards += [chess.Board(f) for f in ENDGAMES]
    return boards


def physical_cores() -> int | None:
    system = platform.system()
    try:
        if system == "Windows":
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum"],
                capture_output=True, text=True, timeout=30).stdout.strip()
            return int(out) if out.isdigit() else None
        if system == "Darwin":
            out = subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True, text=True).stdout
            return int(out.strip())
        if system == "Linux":
            text = Path("/proc/cpuinfo").read_text()
            cores = set(re.findall(r"physical id\s*:\s*(\d+).*?core id\s*:\s*(\d+)", text, re.S))
            return len(cores) or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return None


def cpu_name() -> str:
    if platform.system() == "Windows":
        try:
            return subprocess.run(["powershell", "-NoProfile", "-Command",
                                   "(Get-CimInstance Win32_Processor).Name"],
                                  capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return platform.processor() or platform.machine()


def run_analysis(kind: str, boards, workers: int, threads: int, depth: int, hash_mb: int) -> float:
    """Wall time to search every board to `depth` with `workers` engines of `threads` each.

    Includes starting the engines, as a real analyze_game.py run does.
    """
    todo = queue.Queue()
    for b in boards:
        todo.put(b)
    t0 = time.perf_counter()
    engines = open_engines(kind, workers, threads, hash_mb)

    def work(e):
        while True:
            try:
                b = todo.get_nowait()
            except queue.Empty:
                return
            e.analyse(b, chess.engine.Limit(depth=depth), game=id(b))  # fresh hash, as analyze_game

    ts = [threading.Thread(target=work, args=(e,)) for e in engines]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    elapsed = time.perf_counter() - t0
    for e in engines:
        e.quit()
    return elapsed


def run_single(kind: str, boards, threads: int, seconds: float, hash_mb: int | None) -> int:
    """Average nodes per second of a fixed-time search with `threads` threads."""
    e = open_engine(kind, threads, hash_mb)
    e.analyse(chess.Board(), chess.engine.Limit(depth=1))
    nps = []
    for b in boards:
        info = e.analyse(b, chess.engine.Limit(time=seconds), game=id(b))
        if info.get("nps"):
            nps.append(info["nps"])
        elif info.get("nodes") and info.get("time"):
            nps.append(info["nodes"] / info["time"])
    e.quit()
    return int(sum(nps) / len(nps)) if nps else 0


def run_fill(kind: str, boards, threads: int, seconds: float) -> float:
    """MB of hash filled per second by a search with `threads` threads."""
    hash_mb = hash_size(kind, threads, seconds)
    e = open_engine(kind, threads, hash_mb)
    rates = []
    for b in boards:
        info = e.analyse(b, chess.engine.Limit(time=seconds), game=id(b))
        rates.append(info.get("hashfull", 0) / 1000 * hash_mb / seconds)
    e.quit()
    return sum(rates) / len(rates)


def analysis_configs(logical: int, physical: int) -> list[tuple[int, int]]:
    configs = set()
    for total in {physical, logical}:
        for t in (1, 2, 3, 4, 6, 8, total):
            if t <= total and total % t == 0:
                configs.add((total // t, t))
    configs.add((1, 1))
    return sorted(configs)


def fewest(results: list[dict], time: str, *size: str) -> dict:
    """The smallest of those within 5% of the fastest: less than that may be chance."""
    top = min(r[time] for r in results)
    return min((r for r in results if r[time] <= 1.05 * top), key=lambda r: [r[s] for s in size])


def best_threads(kind: str, boards, candidates, seconds: float, hash_mb: int | None) -> tuple[int, list[dict]]:
    """The fewest threads within 5% of the fastest, and all that was measured."""
    print("\nSingle-position workload (nodes per second, fixed time):", file=sys.stderr)
    single = []
    for t in candidates:
        nps = run_single(kind, boards, t, seconds, hash_mb)
        single.append({"threads": t, "nps": nps})
        print(f"  {t:>2} threads: {nps:>12,} nps", file=sys.stderr)
    top = max(r["nps"] for r in single)
    return min(r["threads"] for r in single if r["nps"] >= 0.95 * top), single


def measure_stockfish(kind: str, boards, logical: int, physical: int, quick: bool) -> dict:
    depth = 14 if quick else 18
    if quick:
        boards = boards[::2]
    print(f"\nAnalysis workload (depth {depth}, {len(boards)} positions):", file=sys.stderr)
    configs = analysis_configs(logical, physical)
    if quick:
        configs = [c for c in configs if c[1] in (1, 2) or c == (1, physical)]
    analysis = []
    for w, t in configs:
        secs = run_analysis(kind, boards, w, t, depth, ANALYSIS_HASH)
        analysis.append({"workers": w, "threads": t, "seconds": round(secs, 2)})
        print(f"  {w:>2} engines x {t:>2} threads: {secs:6.1f}s", file=sys.stderr)
    best = fewest(analysis, "seconds", "workers", "threads")

    sample = boards[2::4][:3]
    threads, single = best_threads(kind, sample, thread_counts(logical, physical), 1.0 if quick else 2.0, 256)
    fill = run_fill(kind, sample, threads, 3.0 if quick else 5.0)
    print(f"  hash filled with {threads} threads: {fill:.0f} MB/s", file=sys.stderr)
    many = measure_copies(kind, boards, [(best["workers"], best["threads"])])
    return {"many": many, "analysis": {"workers": best["workers"], "threads": best["threads"], "depth": depth,
                         "positions": len(boards), "results": analysis},
            "single": {"threads": threads, "hash_mb_per_second": round(fill, 1), "results": single}}


def measure_copies(kind: str, boards, configs: list[tuple[int, int]]) -> dict:
    """The fastest way to get through many positions: how many engines, with how many threads."""
    nodes = NODES[base(kind)]
    print(f"\nMany positions ({len(boards)}, {nodes:,} nodes each):", file=sys.stderr)
    results = []
    for workers, threads in configs:
        engines = start(kind, workers, threads)
        for e in engines:  # the first search is slower, above all on a graphics card
            e.analyse(chess.Board(), chess.engine.Limit(nodes=nodes))
        t0 = time.perf_counter()
        for _ in ask_engines(engines, [Asked("", b.fen(), [], None) for b in boards], chess.engine.Limit(nodes=nodes)):
            pass
        ms = round((time.perf_counter() - t0) / len(boards) * 1000, 1)
        results.append({"workers": workers, "threads": threads, "ms_per_position": ms})
        print(f"  {workers:>2} engines x {threads:>2} threads: {ms:.0f} ms per position", file=sys.stderr)
    return {**fewest(results, "ms_per_position", "workers", "threads"), "nodes": nodes, "results": results}


def thread_counts(logical: int, physical: int) -> list[int]:
    return sorted({1, 2, 4, physical, logical} & set(range(1, logical + 1)))


def measure_lc0(kind: str, boards, logical: int, physical: int, quick: bool) -> dict:
    threads, single = best_threads(kind, boards[2::4][:3], thread_counts(logical, physical), 1.0 if quick else 2.0,
                                   None)
    # Copies that share a graphics card don't get more out of it, but two show whether that holds here.
    copies = [(physical, 1), (max(1, physical // 2), 2)] if kind.startswith("lc0:cpu") else [(2, threads)]
    nps = max(r["nps"] for r in single)
    count = max(physical, min(12 if quick else 24, 20 * nps // NODES["lc0"]))  # about 20 s for each
    return {"analysis": {"workers": 1, "threads": threads}, "single": {"threads": threads, "results": single},
            "many": measure_copies(kind, boards[:count], sorted({(1, threads), *copies}))}


def measure_maia3(kind: str, boards, logical: int, physical: int, quick: bool) -> dict:
    t0 = time.perf_counter()
    e = open_engine(kind)
    try:
        e.analyse(chess.Board(), chess.engine.Limit(nodes=1))
        start_time = time.perf_counter() - t0
        boards = boards[::4 if quick else 2]
        t0 = time.perf_counter()
        for b in boards:
            e.analyse(b, chess.engine.Limit(nodes=1), game=id(b))
        answer = (time.perf_counter() - t0) / len(boards)
    finally:
        e.quit()
    print(f"\n  {start_time:.1f} s to start, {answer:.2f} s per answer", file=sys.stderr)
    return {"single": None, "start_seconds": round(start_time, 1), "answer_seconds": round(answer, 3),
            "many": measure_batches(kind, 256 if quick else 512)}


def played_out(n: int) -> list[Asked]:
    """n positions, each with the 7 moves before it: random games that go on from LINES."""
    rng, asked = random.Random(1), []
    while len(asked) < n:
        board = play_line(chess.Board(), rng.choice(LINES))
        for _ in range(30):
            if board.is_game_over():
                break
            board.push(rng.choice(list(board.legal_moves)))
            before = board.copy()
            moves = [before.pop().uci() for _ in range(7)][::-1]
            asked.append(Asked("", before.fen(), moves, None))
    return asked[:n]


def measure_batches(kind: str, count: int) -> dict:
    print(f"\nMany positions ({count}, one rating):", file=sys.stderr)
    results, failed = [], None
    for batch, half in product((32, 256), (False, True) if parts(kind)[1] == "nvidia" else (False,)):
        how = f"{batch:>3} at once" + (", fp16" if half else "")
        answers = ask_maia(kind, played_out(batch + count), [1500], batch, half)
        try:
            for _ in range(batch):  # it starts with the first ones
                next(answers)
            t0 = time.perf_counter()
            for _ in answers:
                pass
        except ChessError as e:  # such as a card without memory for so many
            failed = e
            print(f"  {how}: {e}", file=sys.stderr)
            continue
        ms = round((time.perf_counter() - t0) / count * 1000, 2)
        results.append({"batch": batch, "half": half, "ms_per_position": ms})
        print(f"  {how}: {ms} ms per position", file=sys.stderr)
    if not results:
        raise failed
    return {**fewest(results, "ms_per_position", "half", "batch"), "results": results}


MEASURE = {"stockfish": measure_stockfish, "lc0": measure_lc0, "maia3": measure_maia3}


def save(out: Path, computer: dict, kind: str, entry: dict) -> None:
    """Add it to what was measured before on this computer."""
    try:
        data = benchmarks(out)
        engines = data["engines"] if data.get("logical_cpus") == computer["logical_cpus"] else {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        engines = {}
    engines = {k: v for k, v in engines.items() if k != base(kind)}  # from before there were configurations
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({**computer, "engines": {**engines, kind: entry}}, indent=2) + "\n",
                   encoding="utf-8", newline="\n")


def configurations() -> list[str]:
    """Every installed engine, with each of its builds and networks."""
    found = []
    for name in ENGINES:
        have = installed(name)
        found += [configured(name, build, net) for build in have["builds"] for net in list(have["nets"]) or [None]
                  if not net or net_for(build, have["nets"][net]) is not None]
    return found


def measured(kind: str, data: dict) -> dict | None:
    """What was saved of it, if it's still true: the same version, on this computer."""
    entry = data["engines"].get(kind) or data["engines"].get(base(kind))
    same = entry and data.get("logical_cpus") == available_cpus() and entry["engine_tag"] == installed_engine(kind).get("tag")
    return entry if same else None


def show(data: dict) -> None:
    missing, kinds = [], configurations()
    if not kinds:
        print("No engine is installed here, so there is nothing to measure (install_engine.py --list).")
    for kind in kinds:
        entry = measured(kind, data)
        if not entry or "many" not in entry:
            missing.append(base(kind) + label(kind))
        if not entry:
            continue
        said = []
        if single := entry["single"]:
            nps = next((r["nps"] for r in single.get("results", []) if r["threads"] == single["threads"]), None)
            said.append(f"one position: threads {single['threads']}" + (f", {nps:,} nodes per second" if nps else ""))
        else:
            said.append(f"one position: {entry['answer_seconds']} s, after {entry['start_seconds']} s to start")
        if many := entry.get("many"):
            how = (f"{many['batch']} at once" + (", fp16" if many.get("half") else "") if "batch" in many
                   else f"engines {many['workers']}, threads {many['threads']}, {many['nodes']:,} nodes each")
            said.append(f"many positions (eval_many.py): {many['ms_per_position'] / 6:.1f} min for 10,000 ({how})")
        print(f"{base(kind)}{label(kind)}, measured {entry['benchmarked']}", *said, sep="\n  ")
    if missing:
        print(f"Installed but not measured, or only in part: {', '.join(missing)}. The tools use their defaults.")
        if data.get("declined"):
            print(f"The user didn't want to measure them ({data['declined']}): don't offer it again.")
        else:
            print("On a computer used again and again, offer the user: benchmark_engine.py --missing")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    add_engine_choice(ap, help="which engine, needed unless you give --show")
    ap.add_argument("--quick", action="store_true", help="fewer configurations, shallower search")
    ap.add_argument("--missing", action="store_true",
                    help="measure everything that is installed and wasn't measured in its present version")
    ap.add_argument("--show", action="store_true", help="print what is measured, and what isn't, and exit")
    ap.add_argument("--decline", action="store_true", help="note that the user doesn't want to measure, and exit")
    ap.add_argument("--out", default=str(MACHINE_FILE), help=f"output file (default {MACHINE_FILE})")
    opts = ap.parse_args(argv)

    out = Path(opts.out)
    if out == MACHINE_FILE and not opts.show:
        need(chess=False)
    try:
        saved = benchmarks(out)
    except (OSError, ValueError, AttributeError):
        saved = {"engines": {}}
    try:
        if opts.show:
            show(saved)
            return 0
        if opts.decline:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({**saved, "declined": dt.date.today().isoformat()}, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
            return 0
        if opts.missing:
            kinds = [k for k in configurations() if "many" not in (measured(k, saved) or {})]
            if not kinds:
                print("everything installed is measured already", file=sys.stderr)
        elif opts.engine:
            kinds = [configured(opts.engine, opts.build, opts.net)]
        else:
            raise ChessError(f"which engine? Give --engine {', '.join(MEASURE)}, or --missing for all that isn't measured")
        logical = available_cpus()
        physical = min(logical, physical_cores() or max(1, logical // 2))
        cpu = cpu_name()
        for kind in kinds:
            engine = installed_engine(kind)
            print(f"\n{engine['name']}{label(kind)} on {cpu}: {physical} cores / {logical} threads.", file=sys.stderr)
            found = MEASURE[base(kind)](kind, test_positions(), logical, physical, opts.quick)
            save(out, {"cpu": cpu, "logical_cpus": logical, "physical_cores": physical}, kind,
                 {"engine": engine["name"], "engine_tag": engine.get("tag"),
                  "benchmarked": dt.date.today().isoformat(), **found})
            print(f"Saved to {out}.", file=sys.stderr)
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
