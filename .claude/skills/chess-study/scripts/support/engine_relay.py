#!/usr/bin/env python3
"""Pass a UCI conversation between stdin/stdout and a named engine_server.py engine.

python-chess starts this like an engine executable (chesskit.open_engine(..., server=NAME)),
so tools talk to the running engine without changes. Not meant to be run by hand.
"""

from __future__ import annotations

import os
import sys
import threading

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from engine_server import WAITING, connect  # noqa: E402


def main() -> int:
    try:
        sock = connect(sys.argv[1], timeout=None)
    except (OSError, IndexError) as e:
        print(f"info string relay error: {e}", flush=True)
        return 1
    sock.settimeout(None)

    def upstream():
        for line in sys.stdin:
            try:
                sock.sendall(line.encode())
            except OSError:
                break
        try:
            sock.shutdown(1)  # tells the server this tool is done
        except OSError:
            pass

    threading.Thread(target=upstream, daemon=True).start()
    out = sys.stdout.buffer
    while True:
        try:
            data = sock.recv(65536)
        except OSError:
            break  # the engine was stopped: python-chess reports that it ended
        if not data:
            break
        if data.startswith(WAITING.encode()):
            print(f"note: {WAITING.removeprefix('info string ')}", file=sys.stderr, flush=True)
        out.write(data)
        out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
