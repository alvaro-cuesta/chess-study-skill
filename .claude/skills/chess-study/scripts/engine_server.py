#!/usr/bin/env python3
"""Keep a Stockfish running between tool calls, so related searches share its memory.

Every engine tool normally starts its own Stockfish (about 2 s) with an empty hash, and
that is the normal way to work. A named engine started here stays up, keeps its hash, and is
used by eval_position.py and analyse_game.py --verify when given `--engine NAME`. Searches on related positions (one game, one line) then start from what
earlier searches found. Use one engine per job: mixing games only fills the hash with
positions that don't help each other.

Each engine serves one tool at a time (others wait their turn); start a second engine
for parallel work. It stops itself after --idle seconds with no tool connected (10
minutes by default), and `stop` ends it at once.

Tools connect through engine_relay.py, which python-chess drives like a normal engine.
The server ignores what would wipe the hash: `ucinewgame` (python-chess sends it on
every new connection), and changes to Hash, Threads or Clear Hash. `clear` empties the
hash on purpose. Thread count and hash size are fixed at `start`.

Examples:
  engine_server.py start game1                  # threads and hash chosen for this computer
  engine_server.py start game1 --hash 512 --idle 1200
  eval_position.py games/<id>/source.pgn --at 16w --engine game1
  engine_server.py list
  engine_server.py clear game1                  # empty its hash
  engine_server.py stop game1                   # or: stop --all

Notes:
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
- By default it gets enough hash for 5 s searches. State and logs: .engines/servers/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SERVERS = Path(".engines") / "servers"
DEFAULT_IDLE = 600
# Commands from tools that would wipe the hash or change the engine's fixed setup.
BLOCKED_OPTIONS = ("hash", "threads", "clear hash", "syzygypath")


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
        raise OSError(f"no engine named {name!r} is running (engine_server.py start {name})")
    s = socket.create_connection(("127.0.0.1", st["port"]), timeout=timeout)
    s.sendall(f"{st['token']}\n".encode())
    return s


def control(name: str, command: str, timeout: float = 30.0) -> str:
    """Send a server command (__stop__, __clear__) and return its one-line answer."""
    with connect(name, timeout) as s:
        s.sendall(f"{command}\n".encode())
        return s.makefile("r", encoding="utf-8").readline().strip()


# --------------------------------------------------------------------------- the server

class Server:
    def __init__(self, name: str, threads: int, hash_mb: int, idle: int):
        from chesskit import syzygy_path
        from install_stockfish import find_stockfish
        path = find_stockfish()
        if not path:
            raise SystemExit("Stockfish not found: run install_stockfish.py first")
        self.name, self.idle = name, idle
        # The server has no console, so on Windows a console program it starts would get a
        # window of its own: CREATE_NO_WINDOW prevents that.
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, bufsize=1, creationflags=flags)
        self.client: socket.socket | None = None
        self.client_lock = threading.Lock()
        self.ready = threading.Event()
        self.engine_name = "?"
        threading.Thread(target=self._read_engine, daemon=True).start()
        self.send("uci")
        self.sync()
        options = {"Threads": threads, "Hash": hash_mb}
        tables = syzygy_path()
        if tables:
            options["SyzygyPath"] = tables
        for k, v in options.items():
            self.send(f"setoption name {k} value {v}")
        self.sync()
        self.setup = {"threads": threads, "hash": hash_mb, "syzygy": bool(tables)}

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
            if line.strip() == "readyok":
                self.ready.set()
            with self.client_lock:
                c = self.client
            if c is not None:
                try:
                    c.sendall(line.encode())
                except OSError:
                    pass

    def serve(self) -> None:
        token = secrets.token_hex(16)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(8)
        listener.settimeout(self.idle)
        SERVERS.mkdir(parents=True, exist_ok=True)
        state = {"name": self.name, "port": listener.getsockname()[1], "token": token,
                 "pid": os.getpid(), "engine": self.engine_name, **self.setup, "idle": self.idle,
                 "started": dt.datetime.now().isoformat(timespec="seconds")}
        state_file(self.name).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8", newline="\n")
        try:
            while True:
                try:
                    conn, _ = listener.accept()
                except socket.timeout:
                    break  # idle for too long
                if self._session(conn, token) == "stop":
                    break
        finally:
            listener.close()
            try:
                self.send("quit")
                self.proc.wait(10)
            except Exception:
                self.proc.kill()
            if (read_state(self.name) or {}).get("token") == token:
                state_file(self.name).unlink(missing_ok=True)

    def _session(self, conn: socket.socket, token: str) -> str | None:
        conn.settimeout(None)
        f = conn.makefile("r", encoding="utf-8", newline="\n")
        try:
            if f.readline().strip() != token:
                return None
            first = True
            for raw in f:
                line = raw.strip()
                if first and line in ("__stop__", "__clear__"):
                    if line == "__clear__":
                        self.send("ucinewgame")
                        self.sync()
                    conn.sendall(b"ok\n")
                    return "stop" if line == "__stop__" else None
                if first:
                    with self.client_lock:
                        self.client = conn
                first = False
                low = line.lower()
                if low == "quit":
                    break
                if low == "ucinewgame":
                    continue
                if low.startswith("setoption name ") and any(
                        low[len("setoption name "):].startswith(o + " value") or
                        low[len("setoption name "):] == o for o in BLOCKED_OPTIONS):
                    continue
                self.send(line)
        except OSError:
            pass
        finally:
            with self.client_lock:
                self.client = None
            self.send("stop")  # a search the tool abandoned must not run on
            self.sync()
            try:
                conn.close()
            except OSError:
                pass
        return None


# --------------------------------------------------------------------------- commands

def start(name: str, threads: int | None, hash_mb: int | None, idle: int) -> dict:
    st = read_state(name)
    if st:
        if alive(name):
            raise SystemExit(f"engine {name!r} is already running (port {st['port']})")
        state_file(name).unlink(missing_ok=True)  # left over from a crash
    from chesskit import engine_settings, hash_size
    threads = threads or engine_settings()["single_threads"]
    hash_mb = hash_mb or hash_size(threads, 5)
    SERVERS.mkdir(parents=True, exist_ok=True)
    log = open(SERVERS / f"{name}.log", "a", encoding="utf-8")
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                                   | subprocess.CREATE_NO_WINDOW)
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve", name, "--threads",
                      str(threads), "--hash", str(hash_mb), "--idle", str(idle)],
                     cwd=os.getcwd(), **kwargs)
    deadline = time.time() + 60
    while time.time() < deadline:
        st = read_state(name)
        if st:
            return st
        time.sleep(0.2)
    raise SystemExit(f"engine {name!r} did not start; see {SERVERS / (name + '.log')}")


def alive(name: str) -> bool:
    try:
        with connect(name, 3):
            return True
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Keep a named Stockfish running between tool calls.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    # "serve" is the background process itself, started by "start": left out of the help.
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{start,stop,clear,list}")
    for cmd in ("start", "serve"):
        p = sub.add_parser(cmd, **({"help": "start an engine"} if cmd == "start" else {}))
        p.add_argument("name")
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

    if opts.cmd == "serve":
        Server(opts.name, opts.threads, opts.hash, opts.idle).serve()
        return 0
    if opts.cmd == "start":
        st = start(opts.name, opts.threads, opts.hash, opts.idle)
        print(f"started {st['name']}: {st['engine']}, {st['threads']} threads, {st['hash']} MB hash"
              f"{', endgame tables' if st.get('syzygy') else ''}; stops after {st['idle']} s idle")
        return 0
    if opts.cmd == "list":
        names = sorted(p.stem for p in SERVERS.glob("*.json")) if SERVERS.exists() else []
        running = 0
        for n in names:
            st = read_state(n)
            if st and alive(n):
                running += 1
                print(f"{n}: {st['threads']} threads, {st['hash']} MB hash, idle limit {st['idle']} s, "
                      f"started {st['started']}")
            else:
                state_file(n).unlink(missing_ok=True)
        if not running:
            print("no engines running")
        return 0
    if opts.cmd == "clear":
        try:
            control(opts.name, "__clear__")
        except OSError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"cleared {opts.name}")
        return 0
    if opts.cmd == "stop":
        names = ([p.stem for p in SERVERS.glob("*.json")] if opts.all and SERVERS.exists()
                 else [opts.name] if opts.name else [])
        if not names:
            ap.error("give a name or --all")
        for n in names:
            try:
                control(n, "__stop__")
                print(f"stopped {n}")
            except OSError as e:
                state_file(n).unlink(missing_ok=True)
                print(f"{n}: not running ({e})")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
