import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, fake_engines, run
import benchmark_engine
import chesskit


class Benchmark(TempDirTest):
    def test_configurations_use_the_whole_cpu(self):
        configs = benchmark_engine.analysis_configs(12, 6)
        self.assertIn((1, 1), configs)
        self.assertTrue(all(w * t in (6, 12) for w, t in configs if (w, t) != (1, 1)))

    def test_the_positions_are_legal(self):
        self.assertTrue(all(b.is_valid() for b in benchmark_engine.test_positions()))

    def test_saves_the_best_settings_where_the_tools_read_them(self):
        engine = {"name": "Fake", "tag": "sf_1"}
        with mock.patch("benchmark_engine.installed_engine", return_value=engine), \
                mock.patch("chesskit.installed_engine", return_value=engine), \
                mock.patch("benchmark_engine.available_cpus", return_value=4), \
                mock.patch("chesskit.available_cpus", return_value=4), \
                mock.patch("chesskit.free_memory_mb", return_value=16000), \
                mock.patch("benchmark_engine.physical_cores", return_value=2), \
                mock.patch("benchmark_engine.cpu_name", return_value="CPU"), \
                mock.patch("benchmark_engine.run_analysis", side_effect=lambda k, b, w, t, d, h: abs(w - 2) + t), \
                mock.patch("benchmark_engine.run_single", side_effect=lambda k, b, t, s, h: min(t, 2) * 1000 + t), \
                mock.patch("benchmark_engine.run_fill", return_value=12.0):
            self.assertEqual(run(benchmark_engine.main)[0], 1)  # which engine?
            self.assertEqual(run(benchmark_engine.main, "--engine", "stockfish")[0], 0)
            s = chesskit.engine_settings("stockfish")
        saved = json.loads(Path("knowledge/machine.json").read_text())["engines"]
        self.assertEqual({k: v["engine_tag"] for k, v in saved.items()}, {"stockfish": "sf_1"})
        # 2 threads are within 5% of the fastest, 4.
        self.assertEqual((s["benchmarked"], s["analysis_workers"], s["analysis_threads"], s["single_threads"]),
                         (True, 2, 1, 2))

    def benchmark(self, *args, nps=lambda threads: 1000 * threads):
        """Run it on an engine that is "installed" in any configuration; returns the options it sets."""
        installed = {"name": "Fake", "tag": "v1"}
        with mock.patch("benchmark_engine.installed_engine", return_value=installed), \
                mock.patch("chesskit.installed_engine", return_value=installed), \
                mock.patch("install_engine.resolve", side_effect=lambda kind, dest=None: kind), \
                mock.patch("benchmark_engine.available_cpus", return_value=4), \
                mock.patch("chesskit.available_cpus", return_value=4), \
                mock.patch("chesskit.syzygy_path", return_value=None), \
                mock.patch("benchmark_engine.physical_cores", return_value=2), \
                mock.patch("benchmark_engine.cpu_name", return_value="CPU"), \
                mock.patch("benchmark_engine.run_single", side_effect=lambda k, b, t, s, h: nps(t)):
            code, _, err = run(benchmark_engine.main, *args)
            self.assertEqual(code, 0, err)
            return {k: (chesskit.engine_settings(k)["analysis_workers"], chesskit.engine_options(k, {"Threads"}, None, None, 5))
                    for k in ("lc0:nvidia:small", "lc0:cpu:small")}

    def test_leelas_threads_are_measured_per_configuration(self):
        got = self.benchmark("--engine", "lc0", "--build", "nvidia", "--net", "small", nps=lambda t: 900 // t)
        self.assertEqual(got, {"lc0:nvidia:small": (1, {"Threads": 1}), "lc0:cpu:small": (1, {})})
        got = self.benchmark("--engine", "lc0", "--build", "cpu", "--net", "small")
        self.assertEqual(got, {"lc0:nvidia:small": (1, {"Threads": 1}), "lc0:cpu:small": (1, {"Threads": 4})})

    def test_maia_is_timed(self):
        with fake_engines():
            self.benchmark("--engine", "maia3", "--net", "5m")
        saved = json.loads(Path("knowledge/machine.json").read_text())["engines"]["maia3::5m"]
        self.assertGreater(saved["answer_seconds"], 0)

    def test_what_was_measured_before_is_kept(self):
        """The file held one engine, so measuring another threw it away."""
        Path("knowledge").mkdir()
        old = {"cpu": "CPU", "logical_cpus": 4, "physical_cores": 2, "engine": "Stockfish 1", "engine_tag": "v1",
               "analysis": {"workers": 3, "threads": 1}, "single": {"threads": 3, "hash_mb_per_second": 9}}
        chesskit.MACHINE_FILE.write_text(json.dumps(old))
        self.benchmark("--engine", "lc0", "--build", "cpu")
        self.assertEqual(set(chesskit.benchmarks()["engines"]), {"stockfish", "lc0:cpu"})
        with mock.patch("chesskit.installed_engine", return_value={"tag": "v1"}), \
                mock.patch("chesskit.available_cpus", return_value=4):
            self.assertEqual(chesskit.engine_settings("stockfish:default")["single_threads"], 3)
        with mock.patch("chesskit.available_cpus", return_value=8):  # another computer
            benchmark_engine.save(chesskit.MACHINE_FILE, {"logical_cpus": 8}, "lc0:cpu", {})
        self.assertEqual(set(chesskit.benchmarks()["engines"]), {"lc0:cpu"})


if __name__ == "__main__":
    unittest.main()
