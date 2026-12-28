#!/usr/bin/env python3
"""Keep an engine running between tool calls, so related searches share its memory.

Every engine tool normally starts its own engine (about 2 s) with an empty hash, and
that is the normal way to work. A named engine started here stays up, keeps its hash, and is
used by eval_position.py and analyze_game.py --verify when given `--server NAME`. Searches
on related positions (one game, one line) then start from what earlier searches found. Use
one engine per job: mixing games only fills the hash with positions that don't help each
other.

Each engine serves one tool at a time (others wait their turn); start a second engine
for parallel work. It stops itself after --idle seconds with no tool connected (10
minutes by default), and `stop` ends it at once, even in the middle of a tool's search.

Tools connect through engine_relay.py, which python-chess drives like a normal engine.
The server ignores what would wipe the hash: `ucinewgame` (python-chess sends it on
every new connection), and changes to Hash, Threads or Clear Hash. `clear` empties the
hash on purpose. Thread count and hash size are fixed at `start`; any other option a tool
sets goes back to its default when the tool is done.

Examples:
  engine_server.py start game1 --engine stockfish   # threads and hash chosen for this computer
  engine_server.py start game1 --engine stockfish --hash 512 --idle 1200
  eval_position.py data/games/<id>/source.pgn --at 16w --server game1
  engine_server.py start leela --engine lc0 --build nvidia
  engine_server.py list
  engine_server.py clear game1                  # empty its hash
  engine_server.py stop game1                   # or: stop --all

Notes:
- `start` needs --engine (install_engine.py --help says what each is good at). Tools then take
  it from --server NAME.
- Worth it for a burst of calls on related positions (checking all the key moments of one
  game, or one line in depth). Not for a few calls, and not for --verify on its own, which
  already uses one engine throughout.
- The gain is small: about 2 s per call, and slightly better evals (1 s searches on 12
  positions were off by 0.75 win% points on average, against 1.42 with a fresh engine, but
  no better at finding the best move).
- Repeating a search to a fixed depth is not faster, whatever the hash size (so it isn't
  eviction): use --movetime with it, not --depth. Reported depth isn't comparable between
  one thread and many, or a cold and a warm hash; compare nodes too.
- Stop it when done. If a tool says it isn't running (it stopped itself), start it again.
- By default it gets enough hash for 5 s searches. State and logs: .cache/engines/servers/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from paths import ENGINES  # noqa: E402

SERVERS = ENGINES / "servers"
DEFAULT_IDLE = 600
# Commands from tools that would wipe the hash or change the engine's fixed setup.
BLOCKED_OPTIONS = ("hash", "threads", "clear hash", "syzygypath")
CLEAR_WAIT = 20  # seconds `clear` waits for a tool to finish
# Sent to a tool that has to wait. Engines may send "info string" at any time, so python-chess
# ignores it; engine_relay.py shows it to the user.
WAITING = "info string waiting for another tool to finish with this engine"


# --------------------------------------------------------------------------- state files

def state_file(name: str) -> Path:
    return SERVERS / f"{name}.json"


def read_state(name: str) -> dict | None:
    try:
        return json.loads(state_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def connect(name: str, timeout: float = 5.0) -> socket.socket:
    """An authenticated connection to a running engine (raises OSError if there is none)."""
    st = read_state(name)
    if not st:
        raise OSError(f"no engine named {name!r} is running (engine_server.py start {name} --engine ...)")
    s = socket.create_connection(("127.0.0.1", st["port"]), timeout=timeout)
    s.sendall(f"{st['token']}\n".encode())
    return s


def control(name: str, command: str, timeout: float = 30.0) -> str:
    """Send a server command (__ping__, __stop__, __clear__) and return its one-line answer."""
    with connect(name, timeout) as s:
        s.sendall(f"{command}\n".encode())
        return s.makefile("r", encoding="utf-8").readline().strip()


def ping(name: str) -> str:
    """'running', 'gone' (nothing there, or another program has its port now: the state file
    is left over), or 'silent' (something is there but doesn't answer)."""
    try:
        return "running" if control(name, "__ping__", 5) == "ok" else "gone"
    except TimeoutError:
        return "silent"
    except (OSError, ValueError):
        return "gone"


# --------------------------------------------------------------------------- the server

class Server:
    def __init__(self, name: str, kind: str, threads: int | None, hash_mb: int | None, idle: int):
        from chesskit import engine_options
        from install_engine import engine_command, missing
        command = engine_command(kind)
        if not command:
            raise SystemExit(missing(kind))
        self.name, self.idle = name, idle
        # The server has no console, so on Windows a console program it starts would get a
        # window of its own: CREATE_NO_WINDOW prevents that.
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=None,  # to the log: lc0 writes there what isn't for the tools
                                     text=True, bufsize=1, creationflags=flags)
        self.client: socket.socket | None = None
        self.client_lock = threading.Lock()
        self.ready = threading.Event()
        self.engine_name = "?"
        self.defaults: dict[str, str] = {}  # the engine's options, by lowercase name
        self.turn = threading.Lock()        # held by the tool using the engine
        self.last_used = time.monotonic()
        self.stopping = threading.Event()
        self.stoppers: list[socket.socket] = []
        threading.Thread(target=self._read_engine, daemon=True).start()
        self.send("uci")
        self.sync()
        has = {k for k in ("Threads", "Hash", "SyzygyPath") if k.lower() in self.defaults}
        options = engine_options(kind, has, threads, hash_mb, None)
        for k, v in options.items():
            self.send(f"setoption name {k} value {v}")
        self.sync()
        self.setup = {"kind": kind, "threads": options.get("Threads"), "hash": options.get("Hash"),
                      "syzygy": "SyzygyPath" in options}

    def send(self, line: str) -> None:
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def sync(self, timeout: float = 60.0) -> None:
        """Wait until the engine has processed everything sent so far."""
        self.ready.clear()
        self.send("isready")
        if not self.ready.wait(timeout):
            raise RuntimeError("engine did not answer isready")

    def _read_engine(self) -> None:
        for line in self.proc.stdout:
            if line.startswith("id name "):
                self.engine_name = line[8:].strip()
            m = re.match(r"option name (.+?) type \S+ default(?: (.*?))?(?: (?:min|max|var) .*)?$", line.strip())
            if m:
                self.defaults.setdefault(m.group(1).lower(), m.group(2) or "")
            if line.strip() == "readyok":
                self.ready.set()
            with self.client_lock:
                c = self.client
            if c is not None:
                try:
                    c.sendall(line.encode())
                except OSError:
                    pass
        self.stopping.set()  # the engine has ended

    def serve(self) -> None:
        """Accept connections until told to stop or idle for too long. Each one gets its own
        thread, so that __ping__ and __stop__ are answered while a tool is searching."""
        token = secrets.token_hex(16)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(8)
        listener.settimeout(0.25)  # how often it checks whether to end
        SERVERS.mkdir(parents=True, exist_ok=True)
        state = {"name": self.name, "port": listener.getsockname()[1], "token": token,
                 "pid": os.getpid(), "engine": self.engine_name, **self.setup, "idle": self.idle,
                 "started": dt.datetime.now().isoformat(timespec="seconds")}
        state_file(self.name).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8", newline="\n")
        self.last_used = time.monotonic()
        try:
            while not self.stopping.is_set():
                if not self.turn.locked() and time.monotonic() - self.last_used > self.idle:
                    break
                try:
                    conn, _ = listener.accept()
                except socket.timeout:
                    continue
                threading.Thread(target=self._handle, args=(conn, token), daemon=True).start()
        finally:
            self.stopping.set()
            listener.close()
            try:
                self.send("quit")  # ends a running search too
                self.proc.wait(10)
            except Exception:
                self.proc.kill()
            if (read_state(self.name) or {}).get("token") == token:
                state_file(self.name).unlink(missing_ok=True)
            for conn in self.stoppers:
                self._answer(conn, "ok")

    @staticmethod
    def _answer(conn: socket.socket, text: str) -> None:
        try:
            conn.sendall(f"{text}\n".encode())
            conn.close()
        except OSError:
            pass

    def _handle(self, conn: socket.socket, token: str) -> None:
        """One connection: a control command, answered at once, or a tool's UCI session,
        which waits for its turn with the engine."""
        conn.settimeout(None)
        f = conn.makefile("r", encoding="utf-8", newline="\n")
        try:
            if f.readline().strip() != token:
                return conn.close()
            first = f.readline().strip()
        except (OSError, ValueError):
            return conn.close()
        if not first:
            conn.close()
        elif first == "__ping__":
            self._answer(conn, "ok")
        elif first == "__stop__":
            self.stoppers.append(conn)  # answered once the engine has ended
            self.stopping.set()
        elif first == "__clear__":
            if not self.turn.acquire(timeout=CLEAR_WAIT):
                return self._answer(conn, "busy")
            try:
                self.send("ucinewgame")
                self.sync()
            finally:
                self.last_used = time.monotonic()
                self.turn.release()
            self._answer(conn, "ok")
        else:
            if not self.turn.acquire(blocking=False):
                try:
                    conn.sendall(f"{WAITING}\n".encode())
                except OSError:
                    pass
                self.turn.acquire()
            try:
                self._session(conn, f, first)
            except (OSError, RuntimeError, ValueError):  # the engine itself has ended
                self.stopping.set()
            finally:
                self.last_used = time.monotonic()
                self.turn.release()

    def _session(self, conn: socket.socket, f, first: str) -> None:
        """Pass a tool's commands to the engine until it quits or disconnects."""
        changed: set[str] = set()
        with self.client_lock:
            self.client = conn
        try:
            for raw in itertools.chain([first], f):
                line = raw.strip()
                low = line.lower()
                if low == "quit":
                    break
                if low == "ucinewgame":
                    continue
                m = re.match(r"setoption name (.+?)(?: value .*)?$", low)
                if m:
                    if m.group(1) in BLOCKED_OPTIONS:
                        continue
                    changed.add(m.group(1))
                self.send(line)
        except (ConnectionError, UnicodeDecodeError):
            pass  # the tool is gone
        finally:
            with self.client_lock:
                self.client = None
            try:
                conn.close()
            except OSError:
                pass
            self.send("stop")  # a search the tool abandoned must not run on
            # The next tool assumes a new engine's options: MultiPV would still be the last one's.
            for name in changed & set(self.defaults):
                self.send(f"setoption name {name} value {self.defaults[name]}")
            self.sync()


# --------------------------------------------------------------------------- commands

def start(name: str, kind: str, threads: int | None, hash_mb: int | None, idle: int) -> dict:
    st = read_state(name)
    if st:
        state = ping(name)
        if state == "running":
            raise SystemExit(f"engine {name!r} is already running (port {st['port']})")
        if state == "silent":
            raise SystemExit(f"engine {name!r} (process {st['pid']}) isn't answering; use another name")
        state_file(name).unlink(missing_ok=True)  # left over from a crash
    from chesskit import engine_settings, hash_size
    from install_engine import base, engine_command, missing, parts
    if not engine_command(kind):
        raise SystemExit(missing(kind))
    threads = threads or engine_settings(kind)["single_threads"]
    hash_mb = hash_mb or (hash_size(kind, threads, 5) if base(kind) == "stockfish" else None)
    SERVERS.mkdir(parents=True, exist_ok=True)
    log = open(SERVERS / f"{name}.log", "a", encoding="utf-8")
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                                   | subprocess.CREATE_NO_WINDOW)
    else:
        kwargs["start_new_session"] = True
    engine, build, net = parts(kind)
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve", name, "--idle", str(idle),
                      *(["--threads", str(threads)] if threads else []), *(["--hash", str(hash_mb)] if hash_mb else []),
                      "--engine", engine,
                      *(["--build", build] if build else []), *(["--net", net] if net else [])],
                     cwd=os.getcwd(), **kwargs)
    deadline = time.time() + 60
    while time.time() < deadline:
        st = read_state(name)
        if st:
            return st
        time.sleep(0.2)
    raise SystemExit(f"engine {name!r} did not start; see {SERVERS / (name + '.log')}")


def sizes(st: dict) -> str:
    """Its threads and hash, for the engines that let us set them."""
    return ((f", {st['threads']} threads" if st.get("threads") else "")
            + (f", {st['hash']} MB hash" if st.get("hash") else ""))


def main(argv: list[str] | None = None) -> int:
    from chesskit import ChessError, add_engine_choice, configured, label
    ap = argparse.ArgumentParser(
        description="Keep a named engine running between tool calls.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    # "serve" is the background process itself, started by "start": left out of the help.
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{start,stop,clear,list}")
    for cmd in ("start", "serve"):
        p = sub.add_parser(cmd, **({"help": "start an engine"} if cmd == "start" else {}))
        p.add_argument("name")
        add_engine_choice(p, required=True, help="which engine")
        p.add_argument("--threads", type=int, help="engine threads (default: chosen for this computer)")
        p.add_argument("--hash", type=int, metavar="MB",
                       help="hash (default: enough for 5 s searches, if the memory is free)")
        p.add_argument("--idle", type=int, default=DEFAULT_IDLE,
                       help=f"stop after this many seconds with no tool connected (default {DEFAULT_IDLE})")
    p = sub.add_parser("stop", help="stop an engine")
    p.add_argument("name", nargs="?")
    p.add_argument("--all", action="store_true")
    sub.add_parser("clear", help="empty an engine's hash").add_argument("name")
    sub.add_parser("list", help="list running engines")
    opts = ap.parse_args(argv)

    if opts.cmd in ("start", "serve"):
        try:
            kind = configured(opts.engine, opts.build, opts.net)
        except ChessError as e:
            raise SystemExit(f"error: {e}") from None
    if opts.cmd == "serve":
        Server(opts.name, kind, opts.threads, opts.hash, opts.idle).serve()
        return 0
    if opts.cmd == "start":
        st = start(opts.name, kind, opts.threads, opts.hash, opts.idle)
        print(f"started {st['name']}: {st['engine']}{label(st['kind'])}{sizes(st)}"
              f"{', endgame tables' if st.get('syzygy') else ''}; stops after {st['idle']} s idle")
        return 0
    if opts.cmd == "list":
        names = sorted(p.stem for p in SERVERS.glob("*.json")) if SERVERS.exists() else []
        running = 0
        for n in names:
            st, state = read_state(n), ping(n)
            if state == "silent":
                running += 1
                print(f"{n}: not answering (process {st['pid'] if st else '?'})")
            elif st and state == "running":
                running += 1
                print(f"{n}: {st['engine']}{label(st['kind'])}{sizes(st)}, idle limit {st['idle']} s, "
                      f"started {st['started']}")
            else:
                state_file(n).unlink(missing_ok=True)
        if not running:
            print("no engines running")
        return 0
    if opts.cmd == "clear":
        try:
            answer = control(opts.name, "__clear__", CLEAR_WAIT + 10)
        except OSError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        if answer != "ok":
            print(f"error: {opts.name} was not cleared: another tool is using it", file=sys.stderr)
            return 1
        print(f"cleared {opts.name}")
        return 0
    if opts.cmd == "stop":
        names = ([p.stem for p in SERVERS.glob("*.json")] if opts.all and SERVERS.exists()
                 else [opts.name] if opts.name else [])
        if not names:
            ap.error("give a name or --all")
        failed = False
        for n in names:
            state = ping(n)
            if state == "running":
                try:
                    control(n, "__stop__")
                except ConnectionError:
                    pass  # it ended before it could answer
                except TimeoutError:
                    state = "silent"
            if state == "running":
                print(f"stopped {n}")
            elif state == "gone":
                state_file(n).unlink(missing_ok=True)
                print(f"{n}: not running")
            else:  # keep its state file: it's the only record of the process
                failed = True
                print(f"error: {n} (process {(read_state(n) or {}).get('pid', '?')}) isn't answering",
                      file=sys.stderr)
        return 1 if failed else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
