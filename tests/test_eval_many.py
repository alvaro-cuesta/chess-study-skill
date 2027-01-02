"""eval_many.py: many positions at once, with stand-ins for the engines."""

import json
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, fake_engines, run
import chess
import eval_many
import engines
import player_games

START = chess.STARTING_FEN
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
MATE = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"
MAIA = """
    import json, sys
    for line in sys.stdin:
        asked = json.loads(line)
        print("loading", len(asked["positions"]), file=sys.stderr, flush=True)
        if asked["elos"] == [666]:
            sys.exit("no kernel image")
        print(json.dumps([{str(e): {" ".join([fen.split()[1], *moves]): 1.0} for e in asked["elos"]}
                          for fen, moves in asked["positions"]]), flush=True)
"""


class EvalMany(TempDirTest):
    def ask(self, rows, *args):
        Path("rows.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        with fake_engines():
            code, out, err = run(eval_many.main, "rows.jsonl", *args)
        return code, [json.loads(x) for x in out.splitlines()], err

    def ask_maia(self, rows, *args):
        Path("maia3_many.py").write_text(textwrap.dedent(MAIA), encoding="utf-8")
        real_popen = subprocess.Popen

        def popen(command, **kw):
            self.assertTrue(Path(command[1]).is_file(), command[1])
            return real_popen([sys.executable, Path(command[1]).name], **kw)
        command = engines.maia3_command(Path("python"), Path("x"), "5m")
        with mock.patch("eval_many.engine_command", return_value=command), \
                mock.patch("eval_many.subprocess.Popen", popen):
            Path("rows.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            code, out, err = run(eval_many.main, "rows.jsonl", "--engine", "maia3", *args)
        return code, [json.loads(x) for x in out.splitlines()], err

    def test_the_answers_come_in_order_with_the_rest_of_the_row(self):
        rows = [{"fen": f, "n": n} for n, f in enumerate([START, AFTER_E4, START, MATE] * 5)]
        code, out, err = self.ask(rows, "--engine", "stockfish", "--workers", "3")
        self.assertEqual(code, 0, err)
        self.assertEqual([{k: r[k] for k in ("fen", "n")} for r in out], rows)
        best = [r["stockfish"]["lines"][0] if r["stockfish"]["lines"] else None for r in out[:4]]
        self.assertEqual([b and b["uci"] for b in best], ["g1h3", "g8h6", "g1h3", None])  # the first legal move
        self.assertEqual([b["eval"] for b in best[:2]], ["+0.10", "-0.10"])  # White's side
        self.assertEqual(best[0]["win"], best[1]["win"])                     # the side to move's

    def test_the_same_position_is_searched_once(self):
        with mock.patch("chess.engine.SimpleEngine.analyse", autospec=True,
                        side_effect=chess.engine.SimpleEngine.analyse) as analyse:
            self.assertEqual(len(self.ask([{"fen": START}] * 6 + [{"fen": AFTER_E4}], "--engine", "stockfish")[1]), 7)
        self.assertEqual(analyse.call_count, 2)

    def test_the_move_played(self):
        rows = [{"fen": START, "uci": u} for u in ("g1h3", "e2e4", None)]
        _, out, _ = self.ask(rows, "--engine", "lc0", "--played", "--multipv", "2")
        self.assertEqual([len(r["lc0"]["lines"]) for r in out], [2, 2, 2])
        self.assertEqual([r["lc0"]["played"] and r["lc0"]["played"]["uci"] for r in out], ["g1h3", "e2e4", None])
        self.assertEqual(out[0]["lc0"]["played"], out[0]["lc0"]["lines"][0])

    def test_one_leela_on_a_card_and_one_per_core_on_the_cpu(self):
        for build, copies in (("nvidia", 1), ("cpu", 4)):
            with self.subTest(build), mock.patch("eval_many.configured", return_value=f"lc0:{build}:small"), \
                    mock.patch("chesskit.available_cpus", return_value=8), \
                    mock.patch("eval_many.open_engines", side_effect=eval_many.open_engines) as opened:
                self.ask([{"fen": START}] * 9, "--engine", "lc0", "--build", build)
                self.assertEqual(opened.call_args[0][1], copies)

    def test_the_benchmark_chooses_the_build_and_the_settings(self):
        def saved(**ms):
            Path(".cache").mkdir(parents=True, exist_ok=True)
            Path(".cache/machine.json").write_text(json.dumps({"logical_cpus": 8, "engines": {
                f"maia3:{b}:5m": {"engine_tag": "v1", "single": None, "many": {"batch": 32, "ms_per_position": x}}
                for b, x in ms.items()}}))
        have = {"builds": {"cpu": {}, "nvidia": {}}, "nets": {"5m": {}}}
        for ms, build, said in (({"cpu": 4.0, "nvidia": 1.5}, "nvidia", "about 0.0 min"), ({"cpu": 1.0, "nvidia": 2.0}, "cpu", "about"),
                                ({"nvidia": 1.5}, "cpu", "")):  # the usual one, unless both are measured
            saved(**ms)
            with self.subTest(ms), mock.patch("engines.installed", return_value=have), \
                    mock.patch("engines.engine_command", return_value=["x"]), \
                    mock.patch("chesskit.installed_engine", return_value={"tag": "v1"}), \
                    mock.patch("chesskit.available_cpus", return_value=8), \
                    mock.patch("eval_many.ask_maia", return_value=iter([{}])) as asked:
                _, _, err = self.ask([{"fen": START}], "--engine", "maia3", "--elo", "1500")
                self.assertEqual((asked.call_args[0][0], asked.call_args[0][3]), (f"maia3:{build}:5m", 32 if said else 256))
                self.assertIn(said, err)

    def test_it_says_how_long_the_more_accurate_networks_take(self):
        Path(".cache").mkdir(parents=True, exist_ok=True)
        Path(".cache/machine.json").write_text(json.dumps({"logical_cpus": 8, "engines": {"maia3:nvidia:23m": {
            "engine_tag": "v1", "single": None, "many": {"batch": 32, "half": True, "ms_per_position": 60_000}}}}))
        have = {"builds": {"nvidia": {}}, "nets": {"5m": {}, "23m": {}, "79m": {}}}
        with mock.patch("engines.installed", return_value=have), mock.patch("eval_many.installed", return_value=have), \
                mock.patch("chesskit.installed_engine", return_value={"tag": "v1"}), \
                mock.patch("chesskit.available_cpus", return_value=8), \
                mock.patch("eval_many.ask_maia", side_effect=lambda *a: iter([{}])) as asked:
            _, _, err = self.ask([{"fen": START}], "--engine", "maia3", "--elo", "1500,1900")
            self.assertIn("with --net: 23m (about 2.0 min), 79m (not measured)", err)
            _, _, err = self.ask([{"fen": START}], "--engine", "maia3", "--elo", "1500", "--net", "23m")
            self.assertNotIn("with --net", err)
        self.assertEqual([(c[0][0], c[0][4]) for c in asked.call_args_list], [("maia3:nvidia:5m", False), ("maia3:nvidia:23m", True)])

    def test_maia_gets_batches_and_the_moves_before(self):
        rows = [{"fen": AFTER_E4, "history": {"fen": START, "moves": ["e2e4"]}, "n": n} for n in range(600)] + [{"fen": START}]
        code, out, err = self.ask_maia(rows, "--elo", "1500,1900")
        self.assertEqual((code, len(out)), (0, 601), err)
        self.assertEqual([r.get("n") for r in out], [*range(600), None])
        self.assertEqual(out[0]["maia3"], {"1500": {"w e2e4": 1.0}, "1900": {"w e2e4": 1.0}})
        self.assertEqual(out[-1]["maia3"]["1500"], {"w": 1.0})

    def test_half_precision_only_when_asked(self):
        """Maia's own default is to use it, so leaving the option out isn't a no."""
        for half, option in ((True, "--use-amp"), (False, "--no-use-amp")):
            with mock.patch("eval_many.engine_command", return_value=["python", "maia3_uci.py"]), \
                    mock.patch("eval_many.subprocess.Popen", side_effect=OSError) as popen:
                with self.assertRaises(OSError):
                    next(eval_many.ask_maia("maia3", [], [1500], 32, half))
                self.assertEqual(popen.call_args[0][0][-1], option)

    def test_maia_without_pytorch_has_its_own_program(self):
        command = engines.maia3_command(Path("python"), Path("x.onnx"), "5m", "onnx")
        with mock.patch("eval_many.engine_command", return_value=command), \
                mock.patch("eval_many.subprocess.Popen", side_effect=OSError) as popen:
            with self.assertRaises(OSError):
                next(eval_many.ask_maia("maia3:onnx:5m", [], [1500], 32))
        self.assertEqual([Path(c).name for c in popen.call_args[0][0][1:]], ["maia3_onnx.py", "x.onnx", "--many"])

    def test_what_maia_says_when_it_fails(self):
        code, out, err = self.ask_maia([{"fen": START}], "--elo", "666")
        self.assertEqual((code, out), (1, []))
        self.assertIn("no kernel image", err)

    def test_options_that_do_not_apply(self):
        for args, said in ((["--engine", "maia3"], "needs --elo"), (["--engine", "maia3", "--elo", "x"], "needs --elo"),
                           (["--engine", "maia3", "--elo", "1500", "--nodes", "5"], "--nodes doesn't apply"),
                           (["--engine", "stockfish", "--elo", "1500"], "only for maia3")):
            with self.subTest(args):
                code, _, err = self.ask([{"fen": START}], *args)
                self.assertEqual(code, 1)
                self.assertIn(said, err)

    def test_a_bad_row_stops_it_before_it_starts(self):
        good = {"fen": START}
        for bad, said in (({"at": "1w"}, "--positions"), ({"fen": "x"}, "line 2"), ({"fen": START, "uci": "e2e5"}, "isn't legal"),
                          ({"fen": START, "history": {"fen": START, "moves": ["e2e4"]}}, "doesn't lead to"),
                          ({"fen": "8/8/8/8/8/8/8/8 w - - 0 1"}, "isn't a possible position"), ([], "line 2")):
            with self.subTest(bad), mock.patch("eval_many.open_engines") as opened:
                code, _, err = self.ask([good, bad], "--engine", "stockfish")
                self.assertEqual((code, opened.called), (1, False))
                self.assertIn(said, err)
        self.assertIn("no rows", self.ask([], "--engine", "stockfish")[2])

    def test_it_reads_what_moves_prints(self):
        game = "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 *"
        record = {"game_id": "a", "date": "2026-01-02", "color": "white", "result": "win", "variant": "standard"}
        self.assertNotIn("fen", player_games.move_rows(game, record)[0])
        rows = player_games.move_rows(game, record, positions=True)
        self.assertEqual([len(r["history"]["moves"]) for r in rows], [0, 1, 2, 3, 4, 5, 6, 7, 7, 7])
        self.assertEqual((rows[8]["uci"], rows[8]["history"]["moves"][0]), ("e1g1", "e7e5"))
        code, out, err = self.ask(rows, "--engine", "stockfish", "--played")
        self.assertEqual(code, 0, err)
        self.assertEqual([r["stockfish"]["played"]["uci"] for r in out], [r["uci"] for r in rows])


if __name__ == "__main__":
    unittest.main()
