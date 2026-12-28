#!/usr/bin/env python3
"""Benchmark an engine on this computer and save the best settings.

Optional: without it the tools choose the settings themselves (see chesskit.engine_settings
and hash_size). Worth running once on a computer that is used again and again, not on a
temporary machine.

Every engine, in any installed configuration (--build, --net). What there is to measure
depends on it:

  stockfish  - Many positions at a fixed depth (analyze_game.py). Tries splitting the CPU into
               W engines x T threads each and keeps the fastest wall time, start-up included.
             - One position for a fixed time (eval_position.py). Tries thread counts and keeps
               the one with the highest nodes per second (the smallest count within 5% of the
               best). Then measures how fast such a search fills the hash (MB per second), from
               which the tools size it for each search's length and the memory free then.
  lc0        - One position for a fixed time, with several thread counts, as above. The best is
               used for whole games too, always with one engine: two or more in parallel only
               got in each other's way (on a graphics card, 4 of them saw a seventh of what 1
               did). Its own choice of threads can be far from the best: on a 6-core CPU with a
               GTX 1060, the best saw 1.25 times more on the card and 2.9 times on the CPU.
  maia3      - How long it takes to start and to answer. There is nothing to set: it's to compare
               its networks and know what they cost.

Results go to knowledge/machine.json, which chesskit.engine_settings() reads: one entry per
engine and configuration, with its version. Tools ignore an entry (and say so) with another
version or CPU. Takes about 3 minutes for stockfish (--quick: about 1), and under 1 for the rest.

Examples:
  benchmark_engine.py --engine stockfish
  benchmark_engine.py --engine stockfish --quick   # fewer configurations, shallower
  benchmark_engine.py --engine lc0 --build nvidia --net medium
  benchmark_engine.py --engine maia3
  benchmark_engine.py --show                       # print the saved settings

Notes:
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
- Worth it on a computer used again and again: offer it to the user once. Never run it on a
  temporary machine. Run nothing else meanwhile.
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
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import (ANALYSIS_HASH, MACHINE_FILE, ChessError, add_engine_choice, benchmarks, configured,  # noqa: E402
                      hash_size, installed_engine, label, open_engine, open_engines, play_line)
from install_engine import base  # noqa: E402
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
    best = min(analysis, key=lambda r: r["seconds"])

    sample = boards[2::4][:3]
    threads, single = best_threads(kind, sample, thread_counts(logical, physical), 1.0 if quick else 2.0, 256)
    fill = run_fill(kind, sample, threads, 3.0 if quick else 5.0)
    print(f"  hash filled with {threads} threads: {fill:.0f} MB/s", file=sys.stderr)
    return {"analysis": {"workers": best["workers"], "threads": best["threads"], "depth": depth,
                         "positions": len(boards), "results": analysis},
            "single": {"threads": threads, "hash_mb_per_second": round(fill, 1), "results": single}}


def thread_counts(logical: int, physical: int) -> list[int]:
    return sorted({1, 2, 4, physical, logical} & set(range(1, logical + 1)))


def measure_lc0(kind: str, boards, logical: int, physical: int, quick: bool) -> dict:
    threads, single = best_threads(kind, boards[2::4][:3], thread_counts(logical, physical), 1.0 if quick else 2.0,
                                   None)
    return {"analysis": {"workers": 1, "threads": threads}, "single": {"threads": threads, "results": single}}


def measure_maia3(kind: str, boards, logical: int, physical: int, quick: bool) -> dict:
    t0 = time.perf_counter()
    e = open_engine(kind)
    try:
        e.analyse(chess.Board(), chess.engine.Limit(nodes=1))
        start = time.perf_counter() - t0
        boards = boards[::4 if quick else 2]
        t0 = time.perf_counter()
        for b in boards:
            e.analyse(b, chess.engine.Limit(nodes=1), game=id(b))
        answer = (time.perf_counter() - t0) / len(boards)
    finally:
        e.quit()
    print(f"\n  {start:.1f} s to start, {answer:.2f} s per answer", file=sys.stderr)
    return {"single": None, "start_seconds": round(start, 1), "answer_seconds": round(answer, 3)}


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Benchmark an engine on this computer and save the best settings.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    add_engine_choice(ap, help="which engine, needed unless you give --show")
    ap.add_argument("--quick", action="store_true", help="fewer configurations, shallower search")
    ap.add_argument("--show", action="store_true", help="print the saved settings and exit")
    ap.add_argument("--out", default=str(MACHINE_FILE), help=f"output file (default {MACHINE_FILE})")
    opts = ap.parse_args(argv)

    if opts.show:
        p = Path(opts.out)
        print(p.read_text(encoding="utf-8") if p.exists() else f"no benchmark saved in {p}")
        return 0

    try:
        if not opts.engine:
            raise ChessError(f"which engine? Give --engine {', '.join(MEASURE)}")
        kind = configured(opts.engine, opts.build, opts.net)
        engine = installed_engine(kind)
        logical = available_cpus()
        physical = min(logical, physical_cores() or max(1, logical // 2))
        cpu = cpu_name()
        print(f"{engine['name']}{label(kind)} on {cpu}: {physical} cores / {logical} threads.", file=sys.stderr)
        found = MEASURE[base(kind)](kind, test_positions(), logical, physical, opts.quick)
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    save(Path(opts.out), {"cpu": cpu, "logical_cpus": logical, "physical_cores": physical}, kind,
         {"engine": engine["name"], "engine_tag": engine.get("tag"), "benchmarked": dt.date.today().isoformat(), **found})
    best = ""
    if a := found.get("analysis"):
        best = (f"Best for game analysis: {a['workers']} engine{'s' * (a['workers'] > 1)} x {a['threads']} threads. "
                f"Best for single positions: {found['single']['threads']} threads. ")
    print(f"\n{best}Saved to {opts.out}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
