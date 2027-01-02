"""Shared helpers for the chess-study scripts (not a command-line tool).

- PGN loading and move selectors (start, end, 12w, 12b, 12..., ply numbers)
- Picking a position from --fen / PGN --at command-line arguments
- Engine startup and score formatting
- Lichess win% / accuracy math
- Profile lookups (which side the user played) and the Lichess API token
"""

from __future__ import annotations

import argparse
import codecs
import io
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
import engines  # noqa: E402  (before chess: it says so if Python is too old)
import network  # noqa: E402
from machine import available_cpus, free_memory_mb  # noqa: E402
from paths import MACHINE as MACHINE_FILE, OLD_MACHINE, PROFILE, check  # noqa: E402

import chess  # noqa: E402
import chess.engine  # noqa: E402
import chess.pgn  # noqa: E402


class ChessError(Exception):
    pass


PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5,
                chess.QUEEN: 9, chess.KING: 100}
PIECE_NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
               chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}


# --------------------------------------------------------------------------- PGN and selectors

def _as_windows_1252(e: UnicodeError) -> tuple[str, int]:
    if not isinstance(e, UnicodeDecodeError):
        raise e
    return e.object[e.start:e.end].decode("cp1252", "replace"), e.end


# For open(errors=...): PGNs from before UTF-8 are in Latin-1, which Windows-1252 includes.
OLD_PGN = "old-pgn"
codecs.register_error(OLD_PGN, _as_windows_1252)


def load_game(pgn_path: str, index: int = 1) -> chess.pgn.Game:
    if pgn_path == "-":
        text = sys.stdin.read()
    else:
        try:
            try:
                text = Path(pgn_path).read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                text = Path(pgn_path).read_text(encoding="utf-8-sig", errors=OLD_PGN)
                print(f"note: {pgn_path} isn't in UTF-8. It was read as Windows-1252: if the names or comments "
                      "look wrong, it's in another encoding", file=sys.stderr)
        except OSError as e:
            raise ChessError(f"cannot read {pgn_path}: {e.strerror}") from None
    stream = io.StringIO(text)
    game = None
    for _ in range(index):
        game = chess.pgn.read_game(stream)
        if game is None:
            raise ChessError(f"{pgn_path} has fewer than {index} game(s)")
    if game.errors:
        print(f"warning: PGN problems in game {index}: {game.errors[0]}", file=sys.stderr)
    return game


def find_node(game: chess.pgn.Game, at: str) -> chess.pgn.GameNode:
    nodes = [game, *game.mainline()]
    at = at.strip().lower()
    if at == "start":
        return nodes[0]
    if at == "end":
        return nodes[-1]
    if at.isdigit():
        ply = int(at)
        start_ply = game.board().ply()
        idx = ply - start_ply
        if not 0 <= idx < len(nodes):
            raise ChessError(f"ply {ply} is outside the game (plies {start_ply}..{start_ply + len(nodes) - 1})")
        return nodes[idx]
    m = re.fullmatch(r"(\d+)\s*(w|white|b|black|\.\.\.|\.)", at)
    if not m:
        raise ChessError(f"bad move selector {at!r} (try 12w, 12b, 12..., 31, start, end)")
    num = int(m.group(1))
    color = chess.WHITE if m.group(2) in ("w", "white", ".") else chess.BLACK
    for node in nodes[1:]:
        before = node.parent.board()
        if before.fullmove_number == num and before.turn == color:
            return node
    side = "White" if color else "Black"
    raise ChessError(f"{side} has no move {num} in this game")


def selector(node: chess.pgn.GameNode) -> str:
    """The --at selector for the position after this node's move, e.g. '23b'."""
    if node.move is None:
        return "start"
    before = node.parent.board()
    return f"{before.fullmove_number}{'w' if before.turn == chess.WHITE else 'b'}"


def move_label(board_before: chess.Board, move: chess.Move) -> str:
    """'23. Nf3' or '23... Nxe4'."""
    sep = "." if board_before.turn == chess.WHITE else "..."
    return f"{board_before.fullmove_number}{sep} {board_before.san(move)}"


def line_san(board: chess.Board, moves: list[chess.Move], limit: int | None = None) -> str:
    """Numbered SAN for a line starting at board, e.g. '23... Nd5 24. Qe2 Nf4'."""
    if limit is not None:
        moves = moves[:limit]
    if not moves:
        return ""
    return board.variation_san(moves)


def comments_of(node: chess.pgn.GameNode) -> str:
    """The raw comment, with its [%...] commands."""
    return " ".join(node.comments)


def set_comment(node: chess.pgn.GameNode, comment: str) -> None:
    node.comments = [comment] if comment else []


# --------------------------------------------------------------------------- positions from CLI

def add_position_args(ap: argparse.ArgumentParser, default_at: str = "end") -> None:
    ap.add_argument("pgn", nargs="?", help="PGN file ('-' for stdin)")
    ap.add_argument("--fen", help="use this FEN instead of a PGN position")
    ap.add_argument("--game", type=int, default=1, help="which game in a multi-game PGN (1-based)")
    ap.add_argument("--at", default=default_at,
                    help=f"move selector in the PGN: start, end, 12w, 12b, 12..., or a ply number "
                         f"(default {default_at})")
    ap.add_argument("--line", help="moves to play from the chosen position first (SAN or UCI, "
                                   "space or comma separated), e.g. 'Qh5 g6 Qxe5+'")


def resolve_position(opts) -> tuple[chess.Board, chess.pgn.GameNode | None, chess.pgn.Game | None]:
    game = node = None
    if opts.fen:
        try:
            board = chess.Board(opts.fen)
        except ValueError as e:
            raise ChessError(f"bad FEN: {e}") from None
        if not board.is_valid():
            problems = [f.name.lower() for f in chess.Status if f and f in board.status()]
            raise ChessError(f"illegal position: {', '.join(problems)}")
    elif opts.pgn:
        game = load_game(opts.pgn, opts.game)
        node = find_node(game, opts.at)
        board = node.board()
    else:
        raise ChessError("give a PGN file or --fen")
    if getattr(opts, "line", None):
        board = play_line(board, opts.line)
    return board, node, game


def line_tokens(line: str) -> list[str]:
    """The moves of a line as text, without move numbers: "14... h6, 15. Bxa6" gives ["h6", "Bxa6"]."""
    return [tok for tok in (re.sub(r"^\d+\.+", "", t) for t in re.split(r"[,\s]+", line)) if tok]


def play_line(board: chess.Board, line: str) -> chess.Board:
    """Play a line of moves. "pass" (or "--") passes the turn, to see the opponent's threat."""
    board = board.copy()
    for tok in line_tokens(line):
        if tok in ("--", "pass"):
            if board.is_check():
                raise ChessError(f"can't pass while in check: {board.fen()}")
            board.push(chess.Move.null())
            board = board.copy(stack=False)  # engines don't accept null moves in a move list
            continue
        board.push(parse_move(board, tok))
    return board


def parse_move(board: chess.Board, tok: str) -> chess.Move:
    try:
        return board.parse_san(tok)
    except ValueError:
        pass
    try:
        m = chess.Move.from_uci(tok.lower())
        if m in board.legal_moves:
            return m
    except ValueError:
        pass
    raise ChessError(f"illegal or unreadable move {tok!r} in {board.fen()}")


# --------------------------------------------------------------------------- engine


def installed_engine(kind: str) -> dict:
    """{'name', 'tag', ...} of an installed engine (from .cache/engines/<kind>/engine.json)."""
    if not engines.engine_command(kind):
        raise ChessError(engines.missing(kind))
    return engines.installed_info(kind) or {"name": kind, "tag": None}


# Defaults that need no benchmark. Sources: Stockfish's FAQ ("Optimal settings"), its
# "Useful data" page and `speedtest` (src/benchmark.cpp), and measurements on a 6-core CPU.
ANALYSIS_HASH = 64      # MB per engine in the whole-game pass: a depth-20 search is about 1M
                        # nodes on any computer, which fills 10% of this on average
FILL_PER_THREAD = 2.25  # MB of hash one thread fills per second (benchmark_engine.py measures it)
FILL_TARGET = 0.5       # aim to end a search with the hash at most this full
MIN_HASH = 16           # Stockfish's own default
THREAD_MB = 40          # memory per search thread besides the hash
NETWORK_MB = 110        # the network, shared by all the engines
UNKNOWN_FREE_MB = 1024  # assumed free memory where it can't be read

_noted: set[str] = set()


def _note(text: str) -> None:
    """Print a note to stderr, once per run."""
    if text not in _noted:
        print(f"note: {text}", file=sys.stderr)
        _noted.add(text)


def benchmarks(path: Path = MACHINE_FILE) -> dict:
    """What benchmark_engine.py saved: the computer, and under "engines" what it measured of
    each, by its configuration (as in install_engine: "lc0:nvidia:small")."""
    if path == MACHINE_FILE and not path.exists() and OLD_MACHINE.exists():
        path = OLD_MACHINE
    data = json.loads(path.read_text(encoding="utf-8"))
    if "engines" in data:
        return data
    # Before 2026-12-28 it held one engine, and at first only Stockfish, without saying so.
    computer = {k: data[k] for k in ("cpu", "logical_cpus", "physical_cores") if k in data}
    return {**computer, "engines": {data.get("kind", "stockfish"): {
        k: v for k, v in data.items() if k not in computer and k != "kind"}}}


def engine_settings(kind: str) -> dict:
    """An engine's settings for this computer: benchmarked if benchmark_engine.py was run here
    with that engine, otherwise, for stockfish, derived from the CPUs this process may use.
    The rest choose their own threads (None) and work best one at a time.

    Returns {"analysis_workers", "analysis_threads", "single_threads", "fill_per_second",
    "benchmarked", "speed", "many"}; fill_per_second is the hash (MB) a single_threads search
    fills. speed only compares the builds of one engine, for one position: the nodes it sees per
    second, or how soon it starts and answers if it doesn't search. None unless measured.
    "many" is for eval_many.py: {"workers", "threads", "batch", "half", "ms_per_position"}, the
    last one None unless it was measured.
    """
    cpus = available_cpus()
    ours = engines.base(kind) == "stockfish"
    n = cpus - 1 if cpus > 2 else cpus  # Stockfish's FAQ: all threads, minus 1 or 2 for the rest
    settings = {"analysis_workers": n if ours else 1, "analysis_threads": 1 if ours else None,
                "single_threads": n if ours else None, "fill_per_second": n * FILL_PER_THREAD, "benchmarked": False}
    many, speed = {}, None
    try:
        data = benchmarks()
        found = data["engines"].get(kind) or data["engines"].get(engines.base(kind))
        if not found:
            pass
        elif found["engine_tag"] == installed_engine(kind).get("tag") and data["logical_cpus"] == cpus:
            many = found.get("many", {})  # not in the older ones
            if single := found["single"]:  # maia3 has nothing to set
                threads = single["threads"]
                settings = {"analysis_workers": found["analysis"]["workers"],
                            "analysis_threads": found["analysis"]["threads"], "single_threads": threads,
                            "fill_per_second": single.get("hash_mb_per_second") or threads * FILL_PER_THREAD,
                            "benchmarked": True}
                speed = next((r["nps"] for r in single.get("results", []) if r["threads"] == threads), None)
            else:
                speed = 1 / max(0.001, found["start_seconds"] + found["answer_seconds"])
        else:
            _note(f"ignoring {MACHINE_FILE}: it was made for a different version or CPU "
                  f"(benchmark_engine.py --engine {engines.base(kind)} replaces it; the tools work without it)")
    except FileNotFoundError:
        pass  # the benchmark is optional
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ChessError):
        _note(f"ignoring {MACHINE_FILE}: it can't be read")
    settings["speed"] = speed
    if not ours:
        # On the CPU, one lc0 per core gets through more than one with them all. A graphics card is
        # shared well by one, and may be what a build we don't know uses.
        per_core = engines.parts(kind)[:2] == ("lc0", "cpu")
        settings["many"] = {"workers": max(1, cpus // 2) if per_core else 1,
                            "threads": 1 if per_core else settings["single_threads"],
                            "batch": 256, "half": False, "ms_per_position": None, **many}
        return settings
    # Each engine needs its thread's memory plus twice the smallest hash (see hash_size).
    fits = (_free_mb() - NETWORK_MB) // (THREAD_MB * settings["analysis_threads"] + 2 * MIN_HASH)
    settings["analysis_workers"] = max(1, min(settings["analysis_workers"], fits))
    settings["many"] = {"workers": settings["analysis_workers"], "threads": settings["analysis_threads"],
                        "ms_per_position": many.get("ms_per_position")}
    return settings


def _free_mb() -> int:
    free = free_memory_mb()
    return UNKNOWN_FREE_MB if free is None else free


def hash_size(kind: str, threads: int, seconds: float | None = None, engines: int = 1) -> int:
    """Hash in MB for each of `engines` engines with `threads` threads.

    With `seconds`, enough for a search that long to end at most FILL_TARGET full;
    without, ANALYSIS_HASH. All hashes together get at most half of the memory left free
    after the engines themselves. Powers of two, so small changes in free memory don't
    change the size (and with it, slightly, the results)."""
    want = ANALYSIS_HASH
    if seconds:
        s = engine_settings(kind)
        need = s["fill_per_second"] * threads / s["single_threads"] * seconds / FILL_TARGET
        want = max(MIN_HASH, 2 ** math.ceil(math.log2(max(1.0, need))))
    free = _free_mb()
    room = (free - NETWORK_MB - THREAD_MB * threads * engines) / 2 / engines
    size = want
    while size > max(room, MIN_HASH):
        size //= 2
    size = max(size, MIN_HASH)
    if size < want:
        _note(f"using {size} MB of hash{' per engine' if engines > 1 else ''} instead of {want}: "
              f"only {free} MB of memory is free")
    return size


def check_server(name: str) -> None:
    """Raise ChessError unless this engine_server.py engine is running."""
    from engine_server import ping
    state = ping(name)
    if state != "running":
        raise ChessError(f"no engine named {name!r} is running: engine_server.py start {name} --engine ..."
                         if state == "gone" else f"engine {name!r} isn't answering")


def chosen_engine(opts) -> str:
    """Which engine --engine, --build and --net ask for, or the one of --server, as in
    engines.py: "stockfish", "lc0:nvidia:small"."""
    if not (opts.server or opts.engine):
        raise ChessError(f"which engine? Give --engine {', '.join(engines.ENGINES)} (install_engine.py --help says what "
                         "each is good at), or --server NAME for one that is running")
    if not opts.server:
        return configured(opts.engine, opts.build, opts.net)
    check_server(opts.server)
    from engine_server import read_state
    running = read_state(opts.server)["kind"]
    for asked, there in zip((opts.engine, opts.build, opts.net), engines.parts(running)):
        if asked and asked != there:
            raise ChessError(f"the engine running as {opts.server!r} is {engines.base(running)}{label(running)}, not {asked}")
    return running


def configured(name: str, build: str | None = None, net: str | None = None, many: bool = False) -> str:
    """An engine with its configuration, filled in from what is installed. If it isn't
    installed, that is for open_engine to say.

    With no build, the one that benchmark_engine.py found faster here, if it measured them all:
    for `many` positions, or for one. With no network, see `nets` in engines.py."""
    nets = engines.ENGINES[name].get("nets", {})
    if net and net not in nets:
        raise ChessError(f"{name} has no --net {net}" + (f": {', '.join(nets)}" if nets else ""))
    builds = list(dict.fromkeys([*engines.ENGINES[name]["builds"], *engines.installed(name)["builds"]]))
    if build and build not in builds:
        raise ChessError(f"{name} has no --build {build}: {', '.join(builds)}")
    if not net and not many and engines.ENGINES[name].get("larger_for_one"):
        net = next((n for n in reversed(nets) if engines.resolve(engines.joined(name, build, n))), None)
    kind = engines.joined(name, build, net)
    kind = engines.resolve(kind) or kind
    net = engines.parts(kind)[2]
    there = [b for b in engines.installed(name)["builds"] if engines.resolve(engines.joined(name, b, net))]
    if build or len(there) < 2:
        return kind
    speed = {}
    for k in (engines.joined(name, b, net) for b in there):
        s = engine_settings(k)
        speed[k] = 1 / (s["many"]["ms_per_position"] or math.inf) if many else s["speed"]
    return max(speed, key=speed.get) if all(speed.values()) else kind


def label(kind: str) -> str:
    return engines.label(kind)


def open_engine(kind: str, threads: int | None = None, hash_mb: int | None = None, server: str | None = None,
                seconds: float | None = None) -> chess.engine.SimpleEngine:
    """Start an engine (`kind`, from chosen_engine). threads=None uses this computer's
    single-position setting, and hash_mb=None sizes the hash for searches of `seconds` (default 5).

    With `server`, connect instead to that engine_server.py engine, which keeps its hash
    between tools; its threads and hash were fixed when it was started."""
    if server:
        check_server(server)
        relay = os.path.join(SCRIPTS, "support", "engine_relay.py")
        # No time limit until it answers: another tool may be using it.
        engine = chess.engine.SimpleEngine.popen_uci([sys.executable, relay, server], timeout=None)
        engine.timeout = 10.0  # python-chess's default
        return engine
    command = engines.engine_command(kind)
    if not command:
        raise ChessError(engines.missing(kind))
    # Some take long to start, and lc0 prints a banner.
    engine = chess.engine.SimpleEngine.popen_uci(command, timeout=60, stderr=subprocess.DEVNULL)
    engine.timeout = 10.0  # python-chess's default
    engine.configure(engine_options(kind, engine.options, threads, hash_mb, seconds))
    return engine


def engine_options(kind: str, has, threads: int | None, hash_mb: int | None, seconds: float | None) -> dict:
    """The options to start an engine with, of those that it has (`has`)."""
    threads = threads or engine_settings(kind)["single_threads"]
    options: dict = {}
    if "Threads" in has and threads:  # without a benchmark, lc0 chooses its own
        options["Threads"] = threads
    if "Hash" in has and engines.base(kind) == "stockfish":
        options["Hash"] = hash_mb or hash_size(kind, threads, seconds or 5)
    if "SyzygyPath" in has and (tables := syzygy_path()):
        options["SyzygyPath"] = tables
    return options


def limit_strength(engine: chess.engine.SimpleEngine, kind: str, elo: int) -> str:
    """Make an engine play like this rating, or as near as it can. Returns how to say it."""
    has = engine.options
    if engines.base(kind) == "maia3":
        engine.configure({"Elo": elo})
        return f"rated {elo}"
    if "UCI_Elo" in has:
        value = max(has["UCI_Elo"].min, min(has["UCI_Elo"].max, elo))
        engine.configure({"UCI_LimitStrength": True, "UCI_Elo": value})
        return f"limited to {value}"
    raise ChessError(f"{engines.base(kind)} only plays at full strength: --elo doesn't apply")


def syzygy_path() -> str | None:
    """The local Syzygy tables, if installed (install_syzygy.py)."""
    return engines.find_syzygy()


def open_engines(kind: str, n: int, threads: int | None, hash_mb: int | None) -> list[chess.engine.SimpleEngine]:
    """Start n engines in parallel (each loads its network, which takes a moment)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(lambda _: open_engine(kind, threads, hash_mb), range(n)))


def add_engine_args(ap: argparse.ArgumentParser, depth: int | None = None,
                    movetime: float | None = None, threads: bool = True) -> None:
    """Search limit flags. Give the tool's default as either depth or movetime."""
    dflt = f"default {depth}" if depth else "default: time-limited"
    ap.add_argument("--depth", type=int, default=None, help=f"search depth ({dflt})")
    ap.add_argument("--movetime", type=float,
                    help=f"seconds per position{f' (default {movetime})' if movetime else ''}")
    if threads:
        ap.add_argument("--threads", type=int,
                        help="engine threads (default: chosen for this computer)")
    ap.add_argument("--hash", type=int, metavar="MB",
                    help=f"engine hash{' per engine' if not threads else ''} "
                         "(default: chosen for the search and the free memory)")
    add_engine_choice(ap, help="which engine, needed unless you give --server (install_engine.py --help says what "
                               "each is good at)")
    ap.add_argument("--server", metavar="NAME",
                    help="use this running engine_server.py engine (keeps its hash between calls; "
                         "its threads and hash were set at its start)")
    ap.set_defaults(default_depth=depth, default_movetime=movetime)


def add_engine_choice(ap: argparse.ArgumentParser, **kw) -> None:
    """--engine and its configuration."""
    ap.add_argument("--engine", choices=engines.ENGINES, **kw)
    ap.add_argument("--build", help="which of its installed builds: cpu or nvidia for lc0; onnx, cpu, onnx-half or nvidia for maia3 (default: the "
                                    "fastest one here, if benchmark_engine.py measured them all; else, nvidia for lc0 and "
                                    "onnx for maia3, or cpu if it isn't there). install_engine.py --list shows them")
    ap.add_argument("--net", help="which of its installed networks, for lc0 and maia3 (default: the first that "
                                  "install_engine.py --list shows as installed; for one position, maia3 takes the last)")


def engine_limit(opts) -> chess.engine.Limit:
    if opts.depth:
        return chess.engine.Limit(depth=opts.depth)
    if opts.movetime:
        return chess.engine.Limit(time=opts.movetime)
    if opts.default_movetime:
        return chess.engine.Limit(time=opts.default_movetime)
    return chess.engine.Limit(depth=opts.default_depth)


def limit_desc(limit: chess.engine.Limit) -> str:
    return f"{limit.time:g}s" if limit.time else f"depth {limit.depth}"


def engine_name(engine: chess.engine.SimpleEngine, kind: str) -> str:
    """The name it gives itself, and its configuration if it has several."""
    return engine.id.get("name", "engine") + label(kind)


TB_CP = 19000  # Stockfish's tablebase wins are reported as 20000 cp minus the plies to the tables


def fmt_score(score: chess.engine.Score) -> str:
    """Format a score from one side's point of view: '+0.35', '-1.20', '#3', '#-2', and
    '+TB' / '-TB' for a win or loss Stockfish proved with the Syzygy tables (it reports
    those as 20000 centipawns minus the plies to reach the tables)."""
    if score.is_mate():
        m = score.mate()
        return f"#{m}" if m else "#0"
    if abs(score.score()) >= TB_CP:
        return "+TB" if score.score() > 0 else "-TB"
    return f"{score.score() / 100:+.2f}"


def fmt_pov(pov: chess.engine.PovScore) -> str:
    """White's point of view, as Lichess shows it."""
    return fmt_score(pov.white())


# --------------------------------------------------------------------------- Lichess math
# Ported from lila (modules/analyse, AccuracyPercent / WinPercent / Advice).

def cp_of(score: chess.engine.Score) -> int:
    """Centipawns clamped to +-1000; mates count as +-1000."""
    if score.is_mate():
        # Not mate() > 0: it is 0 both for the side that was mated and the side that mated.
        return 1000 if score > chess.engine.Cp(0) else -1000
    return max(-1000, min(1000, score.score()))


def win_percent(score: chess.engine.Score) -> float:
    cp = cp_of(score)
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def move_accuracy(win_before: float, win_after: float) -> float:
    """Accuracy of one move from the mover's win% before and after (Lichess formula)."""
    diff = max(0.0, win_before - win_after)
    raw = 103.1668100711649 * math.exp(-0.04354415386753951 * diff) - 3.166924740191411
    return max(0.0, min(100.0, raw + 1))  # lila adds a 1-point uncertainty bonus


JUDGMENTS = [(15.0, "blunder", "??", chess.pgn.NAG_BLUNDER),
             (10.0, "mistake", "?", chess.pgn.NAG_MISTAKE),
             (5.0, "inaccuracy", "?!", chess.pgn.NAG_DUBIOUS_MOVE)]


def judge(win_loss: float) -> tuple[str, str, int] | None:
    """Lichess thresholds: a drop of 0.1/0.2/0.3 in winning chances = 5/10/15 win% points."""
    for threshold, name, symbol, nag in JUDGMENTS:
        if win_loss >= threshold:
            return name, symbol, nag
    return None


def game_accuracy(white_wins: list[float], move_accs: list[float], start_color: chess.Color) -> dict:
    """Per-side game accuracy, as Lichess computes it.

    white_wins: White's win% for every position (initial + after each move).
    move_accs:  accuracy of each move, in game order.
    """
    import statistics
    n = len(white_wins)
    if len(move_accs) == 0:
        return {}
    window = max(2, min(8, n // 10))
    windows = [white_wins[:window]] * max(0, min(window, n) - 2)
    windows += [white_wins[i:i + window] for i in range(0, max(1, n - window + 1))]
    weights = [max(0.5, min(12.0, statistics.pstdev(w) if len(w) > 1 else 0.5)) for w in windows]
    result = {}
    for color in (chess.WHITE, chess.BLACK):
        pairs = [(acc, weights[i] if i < len(weights) else 0.5)
                 for i, acc in enumerate(move_accs)
                 if (i % 2 == 0) == (color == start_color)]
        if not pairs:
            continue
        wmean = sum(a * w for a, w in pairs) / sum(w for _, w in pairs)
        hmean = len(pairs) / sum(1 / max(a, 0.01) for a, _ in pairs)
        result["white" if color else "black"] = round((wmean + hmean) / 2, 1)
    return result


# --------------------------------------------------------------------------- profile and secrets

def load_profile(path: str | Path = PROFILE) -> dict:
    if path == PROFILE:
        check()
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def user_color(game: chess.pgn.Game, profile: dict | None = None) -> chess.Color | None:
    """Which side the user played, from the accounts in data/knowledge/profile.json."""
    profile = profile if profile is not None else load_profile()
    names = {n.lower() for n in (profile.get("accounts") or {}).values() if n}
    white = game.headers.get("White", "").lower()
    black = game.headers.get("Black", "").lower()
    if white in names and black not in names:
        return chess.WHITE
    if black in names and white not in names:
        return chess.BLACK
    return None


def parse_side(side: str | None, game: chess.pgn.Game | None) -> chess.Color | None:
    """'white' / 'black' / 'me' (from the profile) / None for both."""
    if not side or side == "both":
        return None
    if side == "white":
        return chess.WHITE
    if side == "black":
        return chess.BLACK
    if side == "me":
        if game is None:
            raise ChessError("--side me needs a PGN")
        c = user_color(game)
        if c is None:
            raise ChessError("can't tell which side you played: neither player matches "
                             "the accounts in data/knowledge/profile.json")
        return c
    raise ChessError(f"bad side {side!r}")


# --------------------------------------------------------------------------- openings

OPENINGS_FILE = Path(__file__).resolve().parents[2] / "data" / "openings.tsv"
_openings: dict[str, tuple[str, str]] | None = None


def _opening_index() -> dict[str, tuple[str, str]]:
    global _openings
    if _openings is None:
        _openings = {}
        with open(OPENINGS_FILE, encoding="utf-8") as f:
            next(f)
            for line in f:
                eco, name, _pgn, epd = line.rstrip("\n").split("\t")
                _openings[epd] = (eco, name)
    return _openings


def openings_by_position() -> tuple[dict[str, tuple[str, str]], int]:
    """EPD -> (ECO, name) for all the named openings, and how many moves of both sides the longest one has."""
    with open(OPENINGS_FILE, encoding="utf-8") as f:
        next(f)
        longest = max(sum(not token.endswith(".") for token in line.split("\t")[2].split()) for line in f)
    return _opening_index(), longest


def opening_name(board: chess.Board) -> dict | None:
    """The named opening of this position, offline (Lichess's list of named openings,
    data/openings.tsv). Matches the position itself, so transpositions count; when the
    board has its moves, falls back to the last named position on the way there.
    Returns {"eco", "name", "ply", "after" (the move that reached it, e.g. "1...b6"),
    "exact"} or None."""
    index = _opening_index()
    b = board.copy()
    while True:
        hit = index.get(b.epd())
        if hit:
            after = None
            if b.move_stack:
                mv = b.pop()
                after = move_label(b, mv)
                b.push(mv)
            return {"eco": hit[0], "name": hit[1], "ply": b.ply(), "after": after,
                    "exact": b.ply() == board.ply()}
        if not b.move_stack:
            return None
        b.pop()


# --------------------------------------------------------------------------- Lichess cloud eval

CLOUD_URL = "https://lichess.org/api/cloud-eval"
_cloud_off = False


def cloud_eval(board: chess.Board, multipv: int = 1) -> list[dict] | None:
    """Lichess's cached deep evaluation of this position, if it has one (mostly opening
    and other popular positions, often depth 40-60), as engine-style infos: score
    (PovScore), pv (moves), depth, plus "source": "cloud". None when there's none with
    at least `multipv` lines, or Lichess can't be reached (then it stops asking)."""
    global _cloud_off
    if _cloud_off:
        return None
    import urllib.error
    import urllib.parse
    import urllib.request
    url = f"{CLOUD_URL}?{urllib.parse.urlencode({'fen': board.fen(), 'multiPv': multipv})}"
    try:
        with network.urlopen(urllib.request.Request(url, headers={"User-Agent": network.USER_AGENT})) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code != 404:  # 404 = no cloud eval for this position
            _cloud_off = True
            print(f"note: Lichess cloud eval unavailable (HTTP {e.code}); using the local engine only",
                  file=sys.stderr)
        return None
    except (*network.DROPPED, ValueError) as e:
        _cloud_off = True
        print(f"note: Lichess cloud eval unreachable ({getattr(e, 'reason', e)}); using the local engine only",
              file=sys.stderr)
        return None
    infos = []
    for pv in data.get("pvs", [])[:multipv]:
        b = board.copy(stack=False)
        moves = []
        for uci in pv.get("moves", "").split():
            try:
                mv = b.parse_uci(uci)  # not Move.from_uci: Lichess writes castling as e1h1
            except ValueError:
                break
            moves.append(mv)
            b.push(mv)
        if "mate" in pv:
            score = chess.engine.PovScore(chess.engine.Mate(pv["mate"]), chess.WHITE)
        else:
            score = chess.engine.PovScore(chess.engine.Cp(pv["cp"]), chess.WHITE)
        infos.append({"score": score, "pv": moves, "depth": data.get("depth"),
                      "nodes": (data.get("knodes") or 0) * 1000, "source": "cloud"})
    return infos if len(infos) >= multipv else None
