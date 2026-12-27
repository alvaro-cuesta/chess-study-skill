import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, run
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
        self.assertEqual(json.loads(Path("knowledge/machine.json").read_text())["engine_tag"], "sf_1")
        self.assertEqual(json.loads(Path("knowledge/machine.json").read_text())["kind"], "stockfish")
        # 2 threads are within 5% of the fastest, 4.
        self.assertEqual((s["benchmarked"], s["analysis_workers"], s["analysis_threads"], s["single_threads"]),
                         (True, 2, 1, 2))


if __name__ == "__main__":
    unittest.main()
