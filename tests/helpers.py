"""Shared by the tests: makes the skill's scripts importable, and a few stand-ins."""

import contextlib
import io
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "chess-study" / "scripts"
sys.path.insert(0, str(SCRIPTS))


class TempDirTest(unittest.TestCase):
    """Runs each test in an empty folder: the tools read and write games/, knowledge/,
    players/ and .engines/ under the current one, and the real ones can't be recovered."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.dir = Path(tmp.name)


def run(main, *args) -> tuple[int, str, str]:
    """Call a tool's main() with these arguments: (exit code, stdout, stderr)."""
    out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n"), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(a) for a in args])
        except SystemExit as e:
            code = e.code
    out.flush()
    return code, out.buffer.getvalue().decode("utf-8"), err.getvalue()


class RawServer:
    """A local web server that sends exactly these bytes, or nothing at all, to every
    request. With hold=True it then keeps the connection open, without sending more."""

    def __init__(self, answer: bytes, hold: bool = False):
        self.answer, self.hold = answer, hold
        self.release = threading.Event()
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}/"
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                conn.recv(65536)
                conn.sendall(self.answer)
                if self.hold:
                    self.release.wait(10)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release.set()
        self.sock.close()
