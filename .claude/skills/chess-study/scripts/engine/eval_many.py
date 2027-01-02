#!/usr/bin/env python3
"""Ask an engine about many positions, such as all my mistakes, and get the answers as data.

Read first:
- The default search is a quick look: enough to count over many positions, not to teach one. Check any
  position that you show the user with eval_position.py.
- Standard chess only, not Chess960. maia3's ratings aren't a person's: for the number that plays like
  somebody, convert_rating.py --to maia --clock 3+2 (the time control changes it).

Reads rows (one JSON object per line) from a file or a pipe, and prints each one again with the
engine's answer added, in the same order. It is made for the rows of `player_games.py moves
--positions`: pick the ones you want with a short script, ask, and count the answers with
another. For one position, use eval_position.py; for one game, analyze_game.py.

A row needs only `fen`. These also count, if they are there:
- history: {"fen": ..., "moves": [...]}, an earlier position and the moves (UCI) from it to `fen`.
  Give it to maia3, which also looks at the 7 moves before: without them, its chance for the move
  played changed by 6 points on average (500 positions).
- uci: the move played, for --played.
The rest is kept as it is. A row that can't be read stops it before it starts.

What it adds, under the engine's name, so one row can get the answers of several engines:
- maia3: {"1500": {"g1f3": 0.4731, ...}}, the chance of every legal move at each --elo, the
  likeliest first. Not who is winning.
- stockfish, lc0: {"lines": [{"uci", "win", "eval", "depth", "line"}, ...]}, --multipv of them, the
  best first. win is the win% (0-100) of the side to move, on Lichess's scale; eval is from
  White's side. With --played, also "played": the same for the row's uci, searched on its own if it
  isn't one of the lines (null if the row has no uci). The win% lost is lines[0].win - played.win.
  It can come out slightly below 0, because they are different searches.
- A position where the game is over gets no moves and no lines.

Examples (PICK and COUNT are scripts that you write):
  player_games.py moves --me --positions | python PICK > rows.jsonl
  eval_many.py rows.jsonl --engine maia3 --elo 1500,1900 | python COUNT
  eval_many.py rows.jsonl --engine stockfish --played > answers.jsonl
  eval_many.py rows.jsonl --engine stockfish --nodes 1000000 --multipv 3 > answers.jsonl

How long it takes: benchmark_engine.py --show has it for this computer, if it was measured; it also
says how much is left while it works. For 10,000 positions on a 6-core CPU and a GTX 1060:
- maia3: 45 s for each rating with the 5m network, 13 s with its nvidia build. It gets many
  positions at once. 23m takes about 2 minutes and 79m 6, or 20 s and 45 s with nvidia.
- stockfish: 13 minutes with the default --nodes, 20 with --played. Several engines work at the same
  time, one per thread: 3 times faster than one engine with them all. A position that comes up
  again is only searched once.
- lc0: 35 to 40 minutes with its nvidia build, where more copies only share the card, and 80 to 100
  on the CPU, with several copies.

The benchmark also chooses these settings, and the build if you leave --build out: the faster one
for many positions, which may not be the one that is faster for one.

Without --net, maia3 uses the smallest network that is installed, and says how long the others would take. The
larger ones are more accurate (install_engine.py --help), so if the user is in no hurry, or it takes little,
ask again with --net. Ten thousand games are about 300,000 positions of each player, not 10,000.

Notes:
- The default --nodes (200,000 for stockfish, 200 for lc0, whose nodes aren't comparable) is a quick
  look, less than analyze_game.py's depth 20.
- With --nodes or --depth, stockfish gives the same answers each time. With --movetime it doesn't.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import SimpleQueue
from typing import Iterator, NamedTuple

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import (ChessError, add_engine_choice, configured, engine_settings, fmt_pov, hash_size,  # noqa: E402
                      label, open_engines, win_percent)
from engines import ENGINES, base, engine_command, installed, missing, net_for, parts  # noqa: E402

import chess  # noqa: E402
import chess.engine  # noqa: E402

NODES = {"stockfish": 200_000, "lc0": 200}   # quoted in --help
REPORT_EVERY = 10                            # seconds


class Asked(NamedTuple):
    row: str             # the line as it came
    fen: str             # where `moves` start
    moves: list[str]
    played: str | None

    def board(self) -> chess.Board:
        board = chess.Board(self.fen)
        for m in self.moves:
            board.push_uci(m)
        return board


def read(lines) -> list[Asked]:
    """The positions of the rows. Checks them all, so that a bad one doesn't stop a long run halfway."""
    asked = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            board = chess.Board(row["fen"])
            if board.status() != chess.STATUS_VALID:
                raise ValueError(f"{row['fen']} isn't a possible position of standard chess")
            history = row.get("history") or {"fen": row["fen"], "moves": []}
            one = Asked(line, history["fen"], history["moves"], row.get("uci"))
            if one.moves and one.board().epd() != board.epd():
                raise ValueError("its history doesn't lead to its fen")
            if one.played and chess.Move.from_uci(one.played) not in board.legal_moves:
                raise ValueError(f"{one.played} isn't legal there")
        except KeyError as e:
            raise ChessError(f"line {n} has no {e.args[0]!r}. player_games.py moves needs --positions") from None
        except (ValueError, TypeError, AttributeError) as e:
            raise ChessError(f"line {n}: {e}") from None
        asked.append(one)
    if not asked:
        raise ChessError("there are no rows to ask about")
    return asked


def ask_maia(kind: str, asked: list[Asked], elos: list[int], batch: int, half: bool = False) -> Iterator[dict]:
    command = engine_command(kind)
    if not command:
        raise ChessError(missing(kind))
    if Path(command[1]).name == "maia3_onnx.py":
        command.append("--many")
    else:
        command[1] = str(Path(command[1]).with_name("maia3_many.py"))  # instead of the one that speaks UCI
        command.append("--use-amp" if half else "--no-use-amp")  # half precision (fp16), only for a card; its default is yes
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log, \
            subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                             encoding="utf-8") as maia:
        try:
            for i in range(0, len(asked), batch):
                question = {"elos": elos, "positions": [(a.fen, a.moves) for a in asked[i:i + batch]]}
                try:
                    print(json.dumps(question), file=maia.stdin, flush=True)
                    answer = maia.stdout.readline()
                except OSError:
                    answer = ""
                if not answer:
                    maia.wait()
                    log.seek(0)
                    raise ChessError(f"maia3 stopped: {log.read().strip()[-600:]}")
                yield from json.loads(answer)
        finally:
            maia.kill()


def other_nets(kind: str, build: str | None, positions: int) -> str:
    """How long the other installed networks would take: "23m (about 2.0 min), 79m (not measured)"."""
    name, _, used = parts(kind)
    said = []
    for net in ENGINES[name]["nets"]:
        have = installed(name)["nets"].get(net)
        if net != used and have is not None and (not build or net_for(build, have) is not None):
            ms = engine_settings(configured(name, build, net, many=True))["many"]["ms_per_position"]
            said.append(f"{net} ({f'about {ms * positions / 60_000:.1f} min' if ms else 'not measured'})")
    return ", ".join(said)


def start(kind: str, workers: int, threads: int | None) -> list[chess.engine.SimpleEngine]:
    return open_engines(kind, workers, threads,
                        hash_size(kind, threads, engines=workers) if base(kind) == "stockfish" else None)


def ask_engines(engines: list[chess.engine.SimpleEngine], asked: list[Asked], limit: chess.engine.Limit,
                multipv: int = 1, played: bool = False) -> Iterator[dict]:
    """Each position goes to the first of the engines that is free. Stops them at the end."""
    def line(board: chess.Board, info: dict) -> dict:
        return {"uci": info["pv"][0].uci(), "win": round(win_percent(info["score"].relative), 1),
                "eval": fmt_pov(info["score"]), "depth": info.get("depth"), "line": [m.uci() for m in info["pv"][:8]]}

    def search(board: chess.Board, move: str | None) -> dict:
        engine = free.get()
        try:
            found = {"lines": []}
            if any(board.legal_moves):
                infos = engine.analyse(board, limit, multipv=min(multipv, board.legal_moves.count()), game=object())
                found["lines"] = [line(board, i) for i in infos if i.get("pv")]
            if played:
                found["played"] = next((x for x in found["lines"] if x["uci"] == move), None)
                if move and not found["played"]:
                    found["played"] = line(board, engine.analyse(
                        board, limit, root_moves=[chess.Move.from_uci(move)], game=object()))
            return found
        finally:
            free.put(engine)

    before, lock = {}, threading.Lock()  # what was asked already: openings repeat a lot

    def answer(a: Asked):
        board = a.board()
        key = board.epd(), board.halfmove_clock, played and a.played
        with lock:
            if key not in before:
                before[key] = pool.submit(search, board, a.played)
            return before[key]

    free = SimpleQueue()
    for e in engines:
        free.put(e)
    pool = ThreadPoolExecutor(len(engines))
    try:
        for future in [answer(a) for a in asked]:
            yield future.result()
    finally:
        pool.shutdown(cancel_futures=True)
        for e in engines:
            e.quit()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("rows", nargs="?", default="-", help="file with one JSON object per line (default: stdin)")
    add_engine_choice(ap, required=True, help="which engine (install_engine.py --help says what each is good at)")
    ap.add_argument("--elo", help="maia3: the rating of the players, or several (1500,1900)")
    limits = ap.add_mutually_exclusive_group()
    limits.add_argument("--nodes", type=int, help="positions that each search looks at (default 200000, lc0 200)")
    limits.add_argument("--depth", type=int, help="search to this depth instead")
    limits.add_argument("--movetime", type=float, help="search for this many seconds instead")
    ap.add_argument("--multipv", type=int, help="number of lines (default 1)")
    ap.add_argument("--played", action="store_true", help="also evaluate the move played, the row's uci")
    ap.add_argument("--workers", type=int, help="engines at the same time (default: chosen for this computer)")
    opts = ap.parse_args(argv)

    try:
        name = opts.engine
        searches = {f"--{o}": getattr(opts, o) for o in ("nodes", "depth", "movetime", "multipv", "played", "workers")}
        if name == "maia3":
            if wrong := [o for o, v in searches.items() if v]:
                raise ChessError(f"maia3 doesn't search, so {', '.join(wrong)} doesn't apply")
            try:
                elos = [int(e) for e in opts.elo.split(",")]
            except (AttributeError, ValueError):
                raise ChessError("maia3 needs --elo: the rating of the players, or several (1500,1900)") from None
        elif opts.elo:
            raise ChessError(f"--elo is only for maia3: {name} plays at full strength here")
        kind = configured(name, opts.build, opts.net, many=True)
        if opts.rows == "-":
            sys.stdin.reconfigure(encoding="utf-8")
            asked = read(sys.stdin)
        else:
            with open(opts.rows, encoding="utf-8") as f:
                asked = read(f)
        many = engine_settings(kind)["many"]
        nodes = None if opts.depth or opts.movetime else opts.nodes or NODES.get(name)
        cost = len(elos) if name == "maia3" else (nodes or 0) / NODES[name]  # against what the benchmark measured
        guess = (many["ms_per_position"] or 0) * cost * len(asked) / 60_000
        print(f"{len(asked)} positions for {name}{label(kind)}"
              + (f", about {guess:.1f} min by the benchmark" if guess else ""), file=sys.stderr, flush=True)
        if name == "maia3":
            if not opts.net and (others := other_nets(kind, opts.build, cost * len(asked))):
                print(f"  more accurate, with --net: {others}", file=sys.stderr, flush=True)
            answers = ask_maia(kind, asked, elos, many["batch"], many["half"])
        else:
            engines = start(kind, min(opts.workers or many["workers"], len(asked)), many["threads"])
            answers = ask_engines(engines, asked, chess.engine.Limit(depth=opts.depth, time=opts.movetime, nodes=nodes),
                                  opts.multipv or 1, opts.played)
        began = said = time.monotonic()
        for n, (a, answer) in enumerate(zip(asked, answers), 1):
            try:
                print(json.dumps({**json.loads(a.row), name: answer}), flush=n % many.get("batch", 1) == 0)
            except OSError:  # whatever was reading them has stopped, such as head
                answers.close()
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
                return 0
            if (now := time.monotonic()) - said >= REPORT_EVERY:
                said = now
                print(f"  {n}/{len(asked)}, about {(now - began) / n * (len(asked) - n) / 60:.1f} min left",
                      file=sys.stderr)
        print(f"done in {time.monotonic() - began:.0f} s", file=sys.stderr)
    except (ChessError, chess.engine.EngineError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
