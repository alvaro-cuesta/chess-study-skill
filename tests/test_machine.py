"""machine.py, and the engine settings chesskit derives from it."""

import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest
import chesskit
import engines
import machine


class Containers(TempDirTest):
    def files(self, contents):
        for path, text in contents.items():
            p = self.dir / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)

    def test_limits_of_a_parent_group_apply_too(self):
        self.files({"proc/self/cgroup": "0::/a/b\n",
                    "sys/fs/cgroup/a/b/cpu.max": "max 100000", "sys/fs/cgroup/a/cpu.max": "250000 100000",
                    "sys/fs/cgroup/a/b/memory.max": "max",
                    "sys/fs/cgroup/a/memory.max": str(1000 * machine.MB),
                    "sys/fs/cgroup/a/memory.current": str(700 * machine.MB),
                    "sys/fs/cgroup/a/memory.stat": f"anon 1\ninactive_file {100 * machine.MB}\n"})
        self.assertEqual(machine._cgroup_cpus(self.dir), 2.5)
        self.assertEqual(machine._cgroup_free_mb(self.dir), 400)

    def test_version_1_groups(self):
        self.files({"proc/self/cgroup": "4:memory:/x\n3:cpu,cpuacct:/x\n",
                    "sys/fs/cgroup/cpu/x/cpu.cfs_quota_us": "150000",
                    "sys/fs/cgroup/cpu/x/cpu.cfs_period_us": "100000",
                    "sys/fs/cgroup/memory/memory.limit_in_bytes": str(1 << 62),
                    "sys/fs/cgroup/memory/memory.usage_in_bytes": "1"})
        self.assertEqual(machine._cgroup_cpus(self.dir), 1.5)
        self.assertIsNone(machine._cgroup_free_mb(self.dir))

    def test_no_limits(self):
        self.assertIsNone(machine._cgroup_cpus(self.dir))
        self.assertIsNone(machine._cgroup_free_mb(self.dir))

    def test_this_computer(self):
        self.assertGreaterEqual(machine.available_cpus(), 1)
        free = machine.free_memory_mb()
        self.assertTrue(free is None or free > 0)


class Settings(TempDirTest):
    def setUp(self):
        super().setUp()
        for name, value in (("available_cpus", lambda: 8), ("free_memory_mb", lambda: self.free),
                            ("installed_engine", lambda kind: {"tag": {"stockfish": "sf_1"}.get(kind, "1")}), ("_note", lambda text: None)):
            p = mock.patch(f"chesskit.{name}", value)
            p.start()
            self.addCleanup(p.stop)
        self.free = 16000

    def test_all_cpus_but_one(self):
        s = chesskit.engine_settings("stockfish")
        self.assertEqual((s["analysis_workers"], s["analysis_threads"], s["single_threads"]), (7, 1, 7))

    def test_a_benchmark_counts_only_for_the_same_engine_and_cpu(self):
        Path(".cache").mkdir(parents=True)
        bench = {"engine_tag": "sf_1", "logical_cpus": 8, "analysis": {"workers": 3, "threads": 2},
                 "single": {"threads": 4, "hash_mb_per_second": 10}}
        for change, benchmarked in (({}, True), ({"engine_tag": "sf_0"}, False), ({"logical_cpus": 4}, False),
                                    ({"single": None}, False)):
            with self.subTest(change):
                chesskit.MACHINE_FILE.write_text(json.dumps({**bench, **change}))
                s = chesskit.engine_settings("stockfish")
                self.assertEqual((s["benchmarked"], s["single_threads"]), (benchmarked, 4 if benchmarked else 7))

    def test_a_benchmark_of_one_engine_is_not_used_for_the_rest(self):
        Path(".cache").mkdir(parents=True)
        chesskit.MACHINE_FILE.write_text(json.dumps(
            {"engine_tag": "sf_1", "logical_cpus": 8, "analysis": {"workers": 3, "threads": 2},
             "single": {"threads": 4, "hash_mb_per_second": 10}}))
        with mock.patch("chesskit._note") as note:
            used = {k: chesskit.engine_settings(k)["benchmarked"] for k in engines.ENGINES}
        self.assertEqual(used, {"stockfish": True, "lc0": False, "maia3": False})
        self.assertFalse(note.called)  # nothing is wrong with the file: it's just another engine's

    def test_the_faster_build_is_the_default(self):
        """The same for every engine: for one position by its speed, and for many by the time each took."""
        have = {"builds": {"cpu": {}, "nvidia": {}}, "nets": {"small": {}, "5m": {}}}

        def chosen(name, net, **measured):
            chesskit.MACHINE_FILE.write_text(json.dumps({"logical_cpus": 8, "engines": {
                f"{name}:{b}:{net}": {"engine_tag": "1", "analysis": {"workers": 1, "threads": 1}, "many": {"ms_per_position": ms},
                                      **({"single": {"threads": 1, "results": [{"threads": 1, "nps": one}]}} if name == "lc0" else
                                         {"single": None, "start_seconds": 2, "answer_seconds": one})}
                for b, (one, ms) in measured.items()}}))
            return [chesskit.configured(name, None, net, many).split(":")[1] for many in (False, True)]

        Path(".cache").mkdir(parents=True)
        with mock.patch("engines.installed", return_value=have):
            self.assertEqual(chosen("lc0", "small", cpu=(300, 400), nvidia=(200, 600)), ["cpu", "cpu"])
            self.assertEqual(chosen("lc0", "small", cpu=(300, 400), nvidia=(900, 600)), ["nvidia", "cpu"])
            self.assertEqual(chosen("lc0", "small", cpu=(300, 400)), ["nvidia", "nvidia"])  # only one is measured
            self.assertEqual(chosen("maia3", "5m", cpu=(1, 4), nvidia=(2, 1)), ["cpu", "nvidia"])
            self.assertEqual(chosen("maia3", "5m", cpu=(2, 4), nvidia=(1, 1)), ["nvidia", "nvidia"])
            self.assertEqual(chosen("maia3", "5m", nvidia=(1, 1)), ["cpu", "cpu"])

    def test_the_network_when_none_is_asked_for(self):
        """Maia's larger ones are better and still quick for one position. Leela's aren't clearly better."""
        have = {"builds": {"cpu": {}}, "nets": {"large": {}, "small": {}, "23m": {}, "5m": {}}}
        with mock.patch("engines.installed", return_value=have):
            self.assertEqual([chesskit.configured(name, many=many) for name in ("maia3", "lc0") for many in (False, True)],
                             ["maia3:cpu:23m", "maia3:cpu:5m", "lc0:cpu:small", "lc0:cpu:small"])
            self.assertEqual(chesskit.configured("maia3", net="5m"), "maia3:cpu:5m")

    def test_hash_grows_with_the_search_and_shrinks_with_the_memory(self):
        self.assertEqual(chesskit.hash_size("stockfish", 1), chesskit.ANALYSIS_HASH)
        self.assertEqual(chesskit.hash_size("stockfish", 7, 5), 256)
        self.assertEqual(chesskit.hash_size("stockfish", 7, 15), 512)
        self.free = 700
        self.assertEqual(chesskit.hash_size("stockfish", 7, 15), 128)
        self.free = 10
        self.assertEqual(chesskit.hash_size("stockfish", 7, 15), chesskit.MIN_HASH)
        self.assertEqual(chesskit.engine_settings("stockfish")["analysis_workers"], 1)


if __name__ == "__main__":
    unittest.main()
