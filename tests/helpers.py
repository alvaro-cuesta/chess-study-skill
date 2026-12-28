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
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "chess-study" / "scripts"
SUPPORT = SCRIPTS / "support"
sys.path[:0] = [str(d) for d in SCRIPTS.iterdir()]
# Before any tool is imported: the folders of whichever test is running, never this computer's own.
os.environ.update(CHESS_STUDY_DATA="data", CHESS_STUDY_CACHE=".cache")


class TempDirTest(unittest.TestCase):
    """Runs each test in an empty folder: the tools read and write data/games/, data/knowledge/,
    data/players/ and .cache/engines/ under the current one, and the real ones can't be recovered."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.dir = Path(tmp.name)


def run(main, *args, encoding: str = "utf-8") -> tuple[int, str, str]:
    """Call a tool's main() with these arguments: (exit code, stdout, stderr). `encoding` is
    what stdout starts with, e.g. cp1252 when Windows pipes it."""
    out, err = io.TextIOWrapper(io.BytesIO(), encoding=encoding, newline="\n"), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(a) for a in args])
        except SystemExit as e:
            code = e.code
    out.flush()
    return code, out.buffer.getvalue().decode(out.encoding), err.getvalue()


FAKE_ENGINE = Path(__file__).with_name("fake_engine.py")


@contextlib.contextmanager
def fake_engines():
    """The tools start fake_engine.py instead of any engine, and never ask Lichess's cloud."""
    import chess.engine
    real = chess.engine.SimpleEngine.popen_uci
    with mock.patch("engines.engine_command", side_effect=lambda name: [name]), \
            mock.patch("chess.engine.SimpleEngine.popen_uci",
                       lambda command, **kw: real([sys.executable, str(FAKE_ENGINE)], **kw)), \
            mock.patch("chesskit.syzygy_path", return_value=None), \
            mock.patch("eval_position.cloud_eval", return_value=None), \
            mock.patch("analyze_game.cloud_eval", return_value=None):
        yield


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
