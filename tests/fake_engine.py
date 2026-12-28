"""A stand-in for Stockfish: answers UCI at once with the first legal moves. `go infinite` and
a long movetime keep it "searching" until it is told to stop, like the real one. FAKE_POLICY holds
what it says before its answer, as Maia-3 does with the chances of the moves: lines separated by |."""

import os
import re
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".claude/skills/chess-study/scripts/vendor"))
import chess  # noqa: E402

board, options, searching = chess.Board(), {"multipv": "1"}, None


def say(text):
    print(text, flush=True)


def search(seconds, stop, only):
    for n, text in enumerate(filter(None, os.environ.get("FAKE_POLICY", "").split("|"))):
        if n < int(options["multipv"]):
            say(f"info string {text}")
    moves = [m for m in board.legal_moves if not only or m.uci() in only]
    for n, move in enumerate(moves[:int(options["multipv"])], 1):
        say(f"info depth 1 multipv {n} score cp {10 * n} nodes 1 pv {move.uci()}")
    stop.wait(seconds)
    say(f"bestmove {next(iter(board.legal_moves)).uci()}")


for line in sys.stdin:
    word, _, rest = line.strip().partition(" ")
    if word == "uci":
        say("id name Fake 1\noption name Threads type spin default 1 min 1 max 64\n"
            "option name Hash type spin default 16 min 1 max 1024\noption name Clear Hash type button\n"
            "option name MultiPV type spin default 1 min 1 max 256\n"
            "option name SyzygyPath type string default <empty>\n"
            "option name Elo type spin default 1500 min 0 max 5000\n"
            "option name UCI_LimitStrength type check default false\n"
            "option name UCI_Elo type spin default 1320 min 1320 max 3190\nuciok")
    elif word == "isready":
        say("readyok")
    elif word == "setoption":
        m = re.match(r"name (.+?)(?: value (.*))?$", rest)
        options[m[1].lower()] = m[2]
    elif word == "position":
        start, _, moves = rest.partition(" moves ")
        board = chess.Board() if start.startswith("startpos") else chess.Board(start.removeprefix("fen "))
        for m in moves.split():
            board.push_uci(m)
    elif word == "go":
        limit = re.search(r"movetime (\d+)", rest)
        only = rest.partition("searchmoves ")[2].split()
        stop = threading.Event()
        searching = (threading.Thread(target=search, args=(int(limit[1]) / 1000 if limit else
                                                           0 if re.search("depth|nodes", rest) else None, stop, only)), stop)
        searching[0].start()
    elif word in ("stop", "quit") and searching:
        searching[1].set()
        searching[0].join()
        searching = None
    if word == "quit":
        break
