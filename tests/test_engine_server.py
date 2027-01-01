import contextlib
import json
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from helpers import FAKE_ENGINE, SUPPORT, RawServer, TempDirTest, run
import chess
import chess.engine
import chesskit
import engine_server

real_popen = subprocess.Popen


class EngineServer(TempDirTest):
    """The real server, in a thread of the test, driving fake_engine.py. Tools reach it as
    always: through chesskit.open_engine and engine_relay.py."""

    def start(self, name="e"):
        with mock.patch("engine_server.subprocess.Popen",
                        side_effect=lambda cmd, **kw: real_popen([sys.executable, str(FAKE_ENGINE)], **kw)), \
                mock.patch("engines.engine_command", return_value=["fake"]), \
                mock.patch("chesskit.syzygy_path", return_value=None):
            server = engine_server.Server(name, "stockfish", 1, 16, 60)
        thread = threading.Thread(target=server.serve, daemon=True)
        thread.start()
        def end():  # a real server's pipes close with its process
            server.stopping.set()
            thread.join(10)
            with contextlib.suppress(OSError):  # what a tool's thread couldn't send to the ended engine
                server.proc.stdin.close()
            server.proc.stdout.close()

        self.addCleanup(end)
        while not engine_server.read_state(name):
            time.sleep(0.01)
        return server, thread

    def lines(self, engine, multipv=None):
        info = engine.analyse(chess.Board(), chess.engine.Limit(depth=1), multipv=multipv)
        return len(info) if multipv else 1

    def busy(self, name="e"):
        """A tool in the middle of an endless search."""
        engine = chesskit.open_engine("stockfish", server=name)
        search = engine.analysis(chess.Board())
        search.get()

        def end():
            with contextlib.suppress(chess.engine.EngineError):
                search.stop()
                search.wait()
            engine.close()  # kills the relay without waiting for it
            engine.returncode.result(10)  # Windows can't delete the test's folder while it runs there

        self.addCleanup(end)
        return engine, search

    def test_options_go_back_to_their_defaults_for_the_next_tool(self):
        server, _ = self.start()
        sent = []
        send = server.send
        server.send = lambda line: (sent.append(line), send(line))
        first = chesskit.open_engine("stockfish", server="e")
        self.assertEqual(self.lines(first, multipv=3), 3)
        first.quit()
        second = chesskit.open_engine("stockfish", server="e")
        sent.clear()
        infos = second.analysis(chess.Board(), chess.engine.Limit(depth=1))
        infos.wait()
        self.assertEqual(len(infos.multipv), 1)
        second.quit()

    def test_a_second_tool_waits_for_its_turn_however_long_it_takes(self):
        self.start()
        first, search = self.busy()
        got = []
        with mock.patch("chess.engine.SimpleEngine.popen_uci", wraps=chess.engine.SimpleEngine.popen_uci) as popen:
            t = threading.Thread(target=lambda: got.append(chesskit.open_engine("stockfish", server="e")))
            t.start()
            time.sleep(1)
            self.assertEqual(got, [])
            self.assertIsNone(popen.call_args.kwargs["timeout"])
        search.stop()
        first.quit()
        t.join(10)
        self.assertEqual(self.lines(got[0]), 1)
        got[0].quit()

    def test_a_waiting_tool_says_so(self):
        self.start()
        self.busy()
        relay = real_popen([sys.executable, str(SUPPORT / "engine_relay.py"), "e"], text=True,
                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(relay.communicate)
        self.addCleanup(relay.kill)
        relay.stdin.write("uci\n")
        relay.stdin.flush()
        self.assertIn("waiting for another tool", relay.stderr.readline())

    def test_stop_works_in_the_middle_of_a_search(self):
        _, thread = self.start()
        _, search = self.busy()
        t0 = time.time()
        code, out, _ = run(engine_server.main, "stop", "e")
        self.assertEqual((code, out.strip()), (0, "stopped e"))
        self.assertLess(time.time() - t0, 5)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertIsNone(engine_server.read_state("e"))
        try:
            search.wait()  # the engine may still give its best move
        except chess.engine.EngineTerminatedError as e:
            self.assertIn("exit code: 0", str(e))  # the relay ended without a traceback

    def test_clear_says_when_the_engine_is_busy(self):
        self.start()
        self.busy()
        with mock.patch("engine_server.CLEAR_WAIT", 0.2):
            code, _, err = run(engine_server.main, "clear", "e")
        self.assertEqual(code, 1)
        self.assertIn("another tool", err)

    def test_tools_take_the_engine_from_the_server(self):
        self.start()
        opts = mock.Mock(server="e", engine=None, build=None, net=None)
        self.assertEqual(chesskit.chosen_engine(opts), "stockfish")
        opts.engine = "lc0"
        with self.assertRaisesRegex(chesskit.ChessError, "'e' is stockfish, not lc0"):
            chesskit.chosen_engine(opts)
        opts.engine, opts.build = "stockfish", "nvidia"
        with self.assertRaisesRegex(chesskit.ChessError, "'e' is stockfish, not nvidia"):
            chesskit.chosen_engine(opts)

    def test_starts_the_configuration_asked_for(self):
        class Started(Exception):
            pass
        with mock.patch("engines.resolve", side_effect=lambda kind, dest=None: kind), \
                mock.patch("engines.engine_command", return_value=["fake"]), \
                mock.patch("engine_server.subprocess.Popen", side_effect=Started) as popen, self.assertRaises(Started):
            engine_server.main(["start", "x", "--engine", "lc0", "--build", "cpu", "--net", "medium"])
        popen.call_args.kwargs["stdout"].close()
        self.assertEqual(popen.call_args.args[0][-6:], ["--engine", "lc0", "--build", "cpu", "--net", "medium"])
        code, _, err = run(engine_server.main, "start", "x", "--engine", "stockfish", "--net", "medium")
        self.assertIn("stockfish has no --net medium", str(code))

    def test_starting_one_needs_an_engine(self):
        code, _, err = run(engine_server.main, "start", "e")
        self.assertEqual(code, 2)
        self.assertIn("--engine", err)

    def test_clear_and_list_when_free(self):
        self.start()
        self.assertEqual(run(engine_server.main, "clear", "e")[0], 0)
        self.assertIn("e: Fake 1, 1 threads", run(engine_server.main, "list")[1])

    def test_stops_when_idle_but_not_while_in_use(self):
        server, thread = self.start()
        engine, search = self.busy()
        server.idle = 0.5  # only now: on a busy computer, the tool can take longer than that to connect
        time.sleep(1.2)
        self.assertTrue(thread.is_alive())
        search.stop()
        engine.quit()
        thread.join(5)
        self.assertFalse(thread.is_alive())

    def leftover(self, port):
        engine_server.SERVERS.mkdir(parents=True)
        engine_server.state_file("z").write_text(json.dumps(
            {"name": "z", "port": port, "token": "t", "pid": 1, "threads": 1, "hash": 1, "idle": 1, "started": ""}))

    def test_a_state_file_left_by_a_crash(self):
        with RawServer(b"HTTP/1.1 400 Bad Request\r\n") as other:  # another program has the port now
            self.leftover(other.sock.getsockname()[1])
            with self.assertRaisesRegex(chesskit.ChessError, "engine_server.py start z"):
                chesskit.open_engine("stockfish", server="z")
            self.assertIn("no engines running", run(engine_server.main, "list")[1])
        self.assertIsNone(engine_server.read_state("z"))

    def test_an_engine_that_does_not_answer_keeps_its_state_file(self):
        with RawServer(b"", hold=True) as stuck, mock.patch("engine_server.control", side_effect=TimeoutError):
            self.leftover(stuck.sock.getsockname()[1])
            code, _, err = run(engine_server.main, "stop", "z")
        self.assertEqual(code, 1)
        self.assertIn("isn't answering", err)
        self.assertIsNotNone(engine_server.read_state("z"))


if __name__ == "__main__":
    unittest.main()
