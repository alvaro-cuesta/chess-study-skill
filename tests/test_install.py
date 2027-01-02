"""install_engine.py and install_syzygy.py, without downloading anything."""

import json
import os
import re
import subprocess
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from helpers import FAKE_ENGINE, SCRIPTS, RawServer, TempDirTest, run
import benchmark_engine
import check_network
import chesskit
import engines
import install_engine
import install_syzygy
from network import FetchError

ONNX = b"\x0a\x0e/Tile_output_0 \x12\x0e/Tile_output_0 \x0a\x0e/Tile_output_0"  # an input's name is field 1, an output's 2
CUT = b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\nxxxxx"


class Downloads(TempDirTest):
    def test_an_engine_cut_short_is_an_error(self):
        with RawServer(CUT) as s, self.assertRaises(FetchError):
            install_engine.download(s.url, self.dir / "sf.zip")

    def test_tables_leave_no_partial_file(self):
        for name, answer in (("dropped", b""), ("cut short", CUT)):
            with self.subTest(name), RawServer(answer) as s:
                with self.assertRaises(FetchError):
                    install_syzygy.fetch(s.url, self.dir / "KQvK.rtbw", 1000)
                self.assertEqual(list(self.dir.iterdir()), [])


def release(*files):
    return {"tag_name": "v1", "assets": [{"name": f, "browser_download_url": f"https://x/{f}",
                                          "digest": "sha256:" + "0" * 64} for f in files]}


class Catalog(unittest.TestCase):
    def test_the_docs_name_every_engine(self):
        skill = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        names = set(engines.ENGINES)
        self.assertEqual(set(re.findall(r"^- `(\w+)`", skill.split("\n## Tools")[1], re.M)), names)
        self.assertEqual(set(re.findall(r"^  (\w+) {3,}\S", install_engine.__doc__, re.M)), names)
        self.assertLessEqual(names, set(check_network.FEATURES))

    def test_what_each_system_can_install(self):
        for system, missing in (("windows-x86-64", set()), ("linux-x86-64", {"lc0"}),
                                ("macos-arm64", {"lc0"}), ("macos-x86-64", {"lc0"})):
            with self.subTest(system), mock.patch("install_engine.system", return_value=system), \
                    mock.patch("install_engine.shutil.which", return_value=None):
                self.assertEqual({n for n in engines.ENGINES if not install_engine.available(n)}, missing)


class Builds(TempDirTest):
    def pick(self, name, system, files, **kw):
        with mock.patch("install_engine.system", return_value=system), \
                mock.patch("install_engine.http_get_json", return_value=release(*files)):
            return [url.rsplit("/", 1)[1] for url, _ in install_engine.candidates(name, **kw)[1]]

    def test_the_best_build_first_and_only_this_systems(self):
        names = ["stockfish-windows-x86-64-avx2.zip", "stockfish-windows-x86-64-universal.zip",
                 "stockfish-linux-arm64.tar", "stockfish-macos-universal.tar"]
        self.assertEqual(self.pick("stockfish", "windows-x86-64", names), [names[1], names[0]])
        self.assertEqual(self.pick("stockfish", "linux-arm64", names), [names[2]])
        self.assertEqual(self.pick("stockfish", "macos-arm64", names), [names[3]])
        with self.assertRaisesRegex(FetchError, "no file for linux-riscv64"):
            self.pick("stockfish", "linux-riscv64", names)
        names = ["lc0-windows-cpu-openblas.zip", "lc0-windows-gpu-nvidia-cuda12.zip", "lc0-windows-cpu-dnnl.zip"]
        self.assertEqual(self.pick("lc0", "windows-x86-64", names), [names[2], names[0]])

    def test_the_system_of_this_computer(self):
        for system, machine, expected in (("Windows", "AMD64", "windows-x86-64"), ("Linux", "aarch64", "linux-arm64"),
                                          ("Darwin", "arm64", "macos-arm64")):
            with mock.patch("platform.system", return_value=system), \
                    mock.patch("platform.machine", return_value=machine):
                self.assertEqual(install_engine.system(), expected)

    def test_another_build_by_name(self):
        files = ["lc0-windows-cpu-dnnl.zip", "lc0-windows-gpu-nvidia-cuda12.zip"]
        self.assertEqual(self.pick("lc0", "windows-x86-64", files, build="cuda12.zip"), [files[1]])
        with self.assertRaisesRegex(FetchError, "no file for vulkan"):
            self.pick("lc0", "windows-x86-64", files, build="vulkan")

    def test_the_build_for_a_graphics_card_has_a_short_name(self):
        files = ["lc0-windows-cpu-dnnl.zip", "lc0-windows-gpu-nvidia-cuda12-nodll.zip",
                 "lc0-windows-gpu-nvidia-cuda12.zip"]
        self.assertEqual(self.pick("lc0", "windows-x86-64", files, build="nvidia"), [files[2]])
        with self.assertRaisesRegex(FetchError, "lc0 has no nvidia build for linux-x86-64"):
            self.pick("lc0", "linux-x86-64", files, build="nvidia")

    def test_the_known_release_has_a_file_for_every_system(self):
        for name, e in engines.ENGINES.items():
            if "known" not in e:
                continue
            for system in e["builds"]["default"]["files"]:
                with self.subTest(name, system=system), mock.patch("install_engine.system", return_value=system), \
                        mock.patch("install_engine.http_get_json", side_effect=FetchError("HTTP 403 for x")), \
                        mock.patch("sys.stderr"):
                    tag, files = install_engine.candidates(name)
                    self.assertEqual(tag, e["known"][0])
                    self.assertRegex(files[0][0], rf"^https://github\.com/{e['repo']}/releases/download/{tag}/\S+-universal\.")
                    self.assertRegex(files[0][1], r"^[0-9a-f]{64}$")

    def test_a_changed_file_is_refused(self):
        with mock.patch("install_engine.download", side_effect=lambda url, to: Path(to).write_bytes(b"other")):
            install_engine.fetch("https://x/a", self.dir / "a")
            with self.assertRaisesRegex(FetchError, "isn't the expected file"):
                install_engine.fetch("https://x/a", self.dir / "a", "0" * 64)

    def test_an_archive_cannot_write_outside_its_folder(self):
        with zipfile.ZipFile("bad.zip", "w") as z:
            z.writestr("../escaped.txt", "x")
        Path("in").mkdir()
        with self.assertRaises(FetchError):
            install_engine.safe_extract(Path("bad.zip"), Path("in"))
        self.assertFalse(Path("escaped.txt").exists())


class Install(TempDirTest):
    def setUp(self):
        super().setUp()
        # The same on every Python: Maia-3's onnx build isn't for the newest ones
        patch = mock.patch("install_engine.sys.version_info", (3, 13))
        patch.start()
        self.addCleanup(patch.stop)

    def install(self, *args, runs=lambda exe: True, system="windows-x86-64", tag="v1", on_path=None, refused=None):
        """Install without downloading; `runs` says whether a program works on this computer, and
        `refused` what GitHub answers instead of the list of releases."""
        def fetch(url, to, sha256=None):
            if str(to).endswith(".zip"):
                with zipfile.ZipFile(to, "w") as z:
                    z.writestr(f"sub/{Path(to).name.split('-')[0]}.exe", "x")
            else:
                Path(to).write_text(url)

        def check(command):
            if not runs(Path(command[0]).name):
                raise FetchError("illegal instruction")
            return "Checked 1"

        files = {"LeelaChessZero/lc0": ["lc0-v1-windows-cpu-openblas.zip", "lc0-v1-windows-cpu-dnnl.zip",
                                        "lc0-v1-windows-gpu-nvidia-cuda12.zip"],
                 "official-stockfish/Stockfish": ["stockfish-windows-x86-64-universal.zip"]}
        with mock.patch("install_engine.system", return_value=system), \
                mock.patch("install_engine.http_get_json", side_effect=refused and FetchError(refused) or (lambda url: {
                    **release(*files[url.split("/repos/")[1].split("/releases")[0]]), "tag_name": tag})), \
                mock.patch("install_engine.fetch", side_effect=fetch) as self.fetched, \
                mock.patch("install_engine.shutil.which", return_value=on_path), \
                mock.patch("install_engine.check", side_effect=check):
            return run(install_engine.main, *args)

    def test_an_update_replaces_the_old_version(self):
        with mock.patch.dict("os.environ", STOCKFISH=""):
            self.assertEqual(self.install("stockfish")[0], 0)
            old = Path(engines.engine_command("stockfish")[0])
            self.assertEqual(old.relative_to(Path(".cache/engines/stockfish").resolve()).as_posix(), "v1/sub/stockfish.exe")
            self.assertIn("already installed", self.install("stockfish")[2])
            self.assertFalse(self.fetched.called)
            self.assertEqual(self.install("stockfish", tag="v2")[0], 0)
            self.assertFalse(old.exists())
            self.assertTrue(Path(engines.engine_command("stockfish")[0]).exists())
            self.assertEqual(engines.installed_info("stockfish")["tag"], "v2")

    def test_the_known_release_if_the_list_is_refused(self):
        """Claude Chat refuses the list of a repository's releases, but not their files."""
        no = 'HTTP 403 for https://api.github.com/x: {"message": "use add_repo"}'
        tag, files = engines.ENGINES["stockfish"]["known"]
        file = "stockfish-windows-x86-64-universal.zip"
        code, _, err = self.install("stockfish", "--tag", "sf_1", refused=no)
        self.assertEqual((code, self.fetched.called), (1, False))  # another version isn't what was asked for
        code, out, err = self.install("stockfish", refused=no)
        self.assertEqual((code, json.loads(out)["tag"]), (0, tag), err)
        url, _, sha = self.fetched.call_args.args
        self.assertEqual((url, sha), (f"https://github.com/official-stockfish/Stockfish/releases/download/{tag}/{file}", files[file]))
        self.assertIn(f"installing {tag}, the version that this skill knows", err)
        self.assertNotIn("add_repo", err)

    def test_the_known_release_does_not_replace_what_there_is(self):
        """It could be older."""
        self.install("stockfish", tag="sf_99")
        code, _, err = self.install("stockfish", refused="HTTP 403 for x")
        self.assertEqual((code, self.fetched.called, engines.installed_info("stockfish")["tag"]), (1, False, "sf_99"))
        self.assertIn("sf_99 is still installed", err)
        known = engines.ENGINES["stockfish"]["known"][0]  # unless it's asked for
        self.assertEqual(self.install("stockfish", "--tag", known, refused="HTTP 403 for x")[0], 0)
        self.assertEqual(engines.installed_info("stockfish")["tag"], known)

    def test_falls_back_to_a_build_for_older_processors(self):
        code, out, _ = self.install("lc0", runs=mock.Mock(side_effect=[False, True]))
        self.assertEqual((code, json.loads(out)["asset"]), (0, "lc0-v1-windows-cpu-openblas.zip"))
        self.assertTrue(Path(engines.engine_command("lc0")[0]).exists())

    def test_a_failed_update_keeps_the_engine_there_was(self):
        self.install("lc0")
        before = sorted(p.name for p in Path(".cache/engines/lc0").iterdir())
        code, _, err = self.install("lc0", "--force", runs=lambda exe: False)
        self.assertEqual(code, 1)
        self.assertIn("no build of lc0 runs here", err)
        self.assertTrue(Path(engines.engine_command("lc0")[0]).exists())
        self.assertEqual(sorted(p.name for p in Path(".cache/engines/lc0").iterdir()), before)

    def test_leela_comes_with_a_network_and_can_be_removed(self):
        self.assertEqual(self.install("lc0")[0], 0)
        program, weights = engines.engine_command("lc0")
        self.assertTrue(Path(program).exists() and Path(weights.removeprefix("--weights=")).exists())
        self.install("lc0", "--net", "elite")
        self.assertIn("Elite", engines.engine_command("lc0::elite")[1])
        self.assertEqual(sorted(p.name for p in Path(".cache/engines/lc0").iterdir()), ["engine.json", "networks", "v1-cpu"])
        self.assertEqual(run(install_engine.main, "lc0", "--remove")[0], 0)
        self.assertFalse(Path(".cache/engines/lc0").exists())
        self.assertIsNone(engines.engine_command("lc0"))

    def test_leela_from_homebrew(self):
        program = self.dir / "lc0"
        program.write_text("x")
        code, out, err = self.install("lc0", system="macos-arm64", on_path=str(program))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["path"], str(program))
        command = engines.engine_command("lc0")
        self.assertEqual(command[0], str(program.resolve()))
        self.assertTrue(Path(command[1].removeprefix("--weights=")).exists())

    def install_maia3(self, *args, system="windows-x86-64", card="6.1", works=True):
        """Install without downloading; returns also the pip commands. `card` is what nvidia-smi
        says, if there is one."""
        def ran(command, **kw):
            if command[0] == "nvidia-smi":
                if not card:
                    raise FileNotFoundError(command[0])
                return mock.Mock(stdout=card + "\n")
            if "venv" in command:
                for python in ("Scripts/python.exe", "bin/python"):
                    Path(command[-1], python).parent.mkdir(parents=True)
                    Path(command[-1], python).write_text("x")
            return mock.Mock(returncode=0)

        with mock.patch("install_engine.system", return_value=system), \
                mock.patch("install_engine.subprocess.run", side_effect=ran) as runs, \
                mock.patch("install_engine.fetch",
                           side_effect=lambda url, to, sha: Path(to).write_bytes(ONNX if url.endswith(".onnx") else b"x")) as self.fetched, \
                mock.patch("install_engine.check", side_effect=None if works else FetchError("no kernel image")):
            code, _, err = run(install_engine.main, "maia3", *args)
        return code, err, [c.args[0] for c in runs.call_args_list if "pip" in c.args[0]]

    def test_maia3_is_not_downloaded_again(self):
        self.assertEqual(self.install_maia3("--build", "cpu")[0], 0)
        code, err, installs = self.install_maia3("--build", "cpu")
        self.assertEqual((code, installs, self.fetched.called), (0, [], False))
        self.assertIn("already installed", err)
        _, _, installs = self.install_maia3("--build", "cpu", "--net", "23m")  # another model, with the same packages
        self.assertEqual((installs, self.fetched.call_count), ([], 1))
        for kind, file in (("maia3", "maia3-5m.pt"), ("maia3::23m", "maia3-23m.pt")):  # and both are kept
            self.assertIn(file, " ".join(engines.engine_command(kind)))
        _, _, installs = self.install_maia3("--build", "cpu", "--net", "23m", "--force")
        self.assertEqual((len(installs), self.fetched.call_count), (2, 1))

    def test_maia3_says_at_once_that_a_system_will_not_do(self):
        code, err, installs = self.install_maia3("--build", "cpu", system="macos-x86-64")
        self.assertEqual((code, installs, self.fetched.called), (1, [], False))
        self.assertIn("maia3 has no cpu build for macos-x86-64, only onnx", err)

    def test_maia3_leaves_nothing_outside_its_folder(self):
        """pip would keep a copy of the packages, hundreds of MB, in the user's cache."""
        code, err, installs = self.install_maia3("--build", "cpu")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(installs), 2)
        for command in installs:
            self.assertIn("--no-cache-dir", command)
            self.assertTrue(command[0].startswith(str(Path(".cache/engines/maia3"))))
        self.assertEqual(sorted(p.name for p in Path(".cache/engines/maia3").iterdir()),
                         ["engine.json", "maia3-5m.pt", "python"])

    def test_maia3_for_a_graphics_card_is_an_option(self):
        self.install_maia3("--build", "cpu")
        for card, torch in (("6.1", "cu126"), ("8.9", "cu132")):
            with self.subTest(card):
                code, err, installs = self.install_maia3("--build", "nvidia", card=card)
                self.assertEqual((code, self.fetched.called), (0, False), err)  # the network was there
                self.assertTrue(installs[0][-1].endswith("/" + torch))
                device = {k: engines.engine_command(k)[engines.engine_command(k).index("--device") + 1]
                          for k in ("maia3", "maia3:cpu", "maia3:nvidia")}
                self.assertEqual(device, {"maia3": "cpu", "maia3:cpu": "cpu", "maia3:nvidia": "cuda"})
                self.assertIn("python-nvidia", engines.engine_command("maia3:nvidia")[0])
                self.assertEqual(run(install_engine.main, "maia3", "--remove", "--build", "nvidia")[0], 0)
                self.assertFalse(Path(".cache/engines/maia3/python-nvidia").exists())
                self.assertTrue(Path(engines.engine_command("maia3")[0]).exists())

    def test_maia3_without_pytorch(self):
        code, err, installs = self.install_maia3()
        self.assertEqual((code, [c[-1] for c in installs]), (0, ["onnxruntime==1.32.0"]), err)
        self.assertEqual(engines.resolve("maia3"), "maia3:onnx:5m")
        command = engines.engine_command("maia3")
        self.assertEqual([Path(c).name for c in command[1:]], ["maia3_onnx.py", "maia3-5m.onnx"])
        self.assertEqual(engines.installed_info("maia3")["tag"], self.fetched.call_args[0][0].split("/resolve/")[1][:7])
        code, err, installs = self.install_maia3()  # an update, of the builds that there are
        self.assertEqual((code, installs, self.fetched.called), (0, [], False), err)
        self.assertEqual(self.install_maia3("--build", "onnx", "--force", system="macos-x86-64")[2][0][-1], "onnxruntime==1.23.2")
        with mock.patch("install_engine.sys.version_info", (3, 14)):
            code, err, installs = self.install_maia3("--force", system="macos-x86-64")
            self.assertEqual((code, installs, "needs Python 3.11 to 3.13" in err, "--build cpu" in err), (1, [], True, False), err)
            self.assertEqual(self.install_maia3("--force", system="linux-x86-64")[0], 0)
        with mock.patch("install_engine.sys.version_info", (3, 15)):
            self.assertEqual(self.install_maia3()[0], 0)  # what is installed has a Python of its own
            code, err, installs = self.install_maia3("--force", system="linux-x86-64")
            self.assertEqual((code, installs, "needs Python 3.11 to 3.14" in err, "--build cpu" in err), (1, [], True, True), err)
            self.assertTrue(engines.engine_command("maia3"))  # and stays
            self.assertEqual(self.install_maia3("--build", "cpu", system="linux-x86-64")[0], 0)

    def test_an_old_maia3_is_the_pytorch_one(self):
        Path(".cache/engines/maia3").mkdir(parents=True)
        Path(".cache/engines/maia3/engine.json").write_text(json.dumps(
            {"name": "Maia-3", "tag": "b6559de", "path": "python/bin/python", "net": "5m", "file": "maia3-5m.pt", "installed": "2026-12-27"}))
        self.assertEqual(engines.resolve("maia3"), "maia3:cpu:5m")

    def test_maia3s_builds_side_by_side_with_different_networks(self):
        """PyTorch and ONNX Runtime read different files, and a network can be there for only one."""
        folder = Path(".cache/engines/maia3")
        self.install_maia3("--build", "cpu", "--net", "79m")
        self.install_maia3("--build", "onnx")
        self.assertEqual([engines.resolve(k) for k in ("maia3", "maia3::5m", "maia3:onnx", "maia3:cpu:5m", "maia3:onnx:79m")],
                         ["maia3:onnx:5m", "maia3:onnx:5m", "maia3:onnx:5m", None, None])
        self.assertEqual([chesskit.configured("maia3", many=many) for many in (False, True)], ["maia3:cpu:79m", "maia3:onnx:5m"])
        out = run(install_engine.main, "--list")[1]
        self.assertRegex(out, r"onnx \(installed\), cpu \(installed\).*\n.*5m \(installed for onnx\), 23m \(92 MB\), 79m \(installed for cpu\)")
        self.assertEqual(chesskit.configured("maia3", "onnx"), "maia3:onnx:5m")
        self.assertEqual(sorted(k for k in benchmark_engine.configurations()), ["maia3:cpu:79m", "maia3:onnx:5m"])
        code, _, err = run(install_engine.main, "maia3", "--remove", "--net", "5m")
        self.assertEqual((code, "the only network of maia3's onnx build" in err), (1, True), err)
        self.assertTrue((folder / "maia3-5m.onnx").exists())
        self.install_maia3("--net", "5m")  # for both
        self.assertEqual(self.fetched.call_count, 1)
        self.assertEqual(engines.resolve("maia3:cpu:5m"), "maia3:cpu:5m")
        self.assertEqual(run(install_engine.main, "maia3", "--remove", "--build", "cpu")[0], 0)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["engine.json", "maia3-5m.onnx", "python-onnx"])
        self.assertEqual(engines.installed("maia3")["nets"].keys(), {"5m"})

    def test_maia3s_half_size_networks_share_the_program(self):
        folder = Path(".cache/engines/maia3")
        self.install_maia3()
        before = engines.installed("maia3")
        self.assertEqual(self.install_maia3("--build", "onnx-half", works=False)[0], 1)  # what onnx needs stays
        self.assertEqual((engines.installed("maia3"), (folder / "python-onnx").exists()), (before, True))
        code, err, installs = self.install_maia3("--build", "onnx-half", "--net", "79m")
        self.assertEqual((code, installs), (0, []), err)
        self.assertTrue(self.fetched.call_args[0][0].endswith("/maia3-79m.fp16.onnx"))
        commands = {k: [Path(c).name for c in engines.engine_command(k)[2:]] for k in ("maia3:onnx", "maia3:onnx-half")}
        self.assertEqual(commands, {"maia3:onnx": ["maia3-5m.onnx"], "maia3:onnx-half": ["maia3-79m-half.onnx", "--half"]})
        self.assertEqual([chesskit.configured("maia3", many=many) for many in (False, True)], ["maia3:onnx-half:79m", "maia3:onnx:5m"])
        self.assertEqual(run(install_engine.main, "maia3", "--remove", "--build", "onnx")[0], 0)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["engine.json", "maia3-79m-half.onnx", "python-onnx"])
        self.assertEqual(engines.resolve("maia3"), "maia3:onnx-half:79m")

    def test_maia3s_onnx_network_takes_the_moves_before(self):
        model = self.dir / "x.onnx"
        model.write_bytes(ONNX)
        install_engine.take_history(model)
        data = model.read_bytes()
        self.assertTrue(data.startswith(ONNX.replace(b"\x12\x0e/Tile_output_0", b"\x12\x0e/Tile_unused_0")))
        added = data[len(ONNX):]
        self.assertEqual((added[0], added[1], added[2], added[3]), (7 << 3 | 2, len(added) - 2, 11 << 3 | 2, len(added) - 4))
        self.assertIn(engines.MAIA3_HISTORY_INPUT.encode(), added)
        model.write_bytes(ONNX)
        install_engine.take_history(model, half=True)
        self.assertEqual([(a, b) for a, b in zip(data, model.read_bytes()) if a != b], [(1, 10)])  # float32 and float16
        with self.assertRaisesRegex(FetchError, "isn't made as expected"):  # twice, or another file
            install_engine.take_history(model)

    def test_maia3_for_a_card_that_will_not_do_leaves_nothing(self):
        self.install_maia3("--build", "cpu")
        before = engines.installed("maia3")
        for how, said, pips in (({"card": None}, "no NVIDIA graphics card", 0), ({"works": False}, "no kernel image", 2),
                                ({"system": "macos-arm64"}, "no nvidia build for macos-arm64", 0)):
            with self.subTest(said):
                code, err, installs = self.install_maia3("--build", "nvidia", **how)
                self.assertEqual((code, len(installs)), (1, pips))
                self.assertIn(said, err)
                self.assertFalse(Path(".cache/engines/maia3/python-nvidia").exists())
                self.assertEqual(engines.installed("maia3"), before)
        code, err, _ = self.install_maia3("--build", "nvidia", "--net", "23m", works=False)
        self.assertEqual(code, 1, err)
        self.assertFalse(Path(".cache/engines/maia3/python-nvidia").exists())

    def test_builds_and_networks_side_by_side(self):
        def programs(*kinds):
            return [engines.engine_command(k) for k in kinds]
        self.install("lc0")
        cpu = engines.engine_command("lc0")
        code, out, err = self.install("lc0", "--build", "nvidia")
        self.assertEqual((code, json.loads(out)["build"], json.loads(out)["net"]), (0, "nvidia", "small"), err)
        self.assertEqual(self.fetched.call_count, 1)  # the network was there
        self.install("lc0", "--net", "medium")
        self.assertEqual(self.fetched.call_count, 1)  # and so were the builds
        nvidia, again, medium, both = programs("lc0", "lc0:cpu", "lc0::medium", "lc0:cpu:medium")
        self.assertIn("v1-nvidia", nvidia[0])  # the one used if none is asked for
        self.assertEqual(again, cpu)
        self.assertEqual((medium[0], both[0]), (nvidia[0], cpu[0]))
        self.assertEqual(medium[1], both[1])
        self.assertIn("t3-", medium[1])
        for command in (nvidia, again, medium):
            self.assertTrue(Path(command[0]).exists() and Path(command[1].removeprefix("--weights=")).exists())
        self.assertEqual(engines.resolve("lc0"), "lc0:nvidia:small")
        self.assertIsNone(engines.engine_command("lc0:cpu:large"))
        self.assertIn("isn't installed as asked (builds: cpu, nvidia; networks: small, medium)",
                      engines.missing("lc0:cpu:large"))

    def test_an_update_keeps_every_build_and_network(self):
        """It went back to the CPU build and the small network, without a word."""
        self.install("lc0", "--build", "nvidia", "--net", "medium")
        self.install("lc0", "--build", "cpu")
        self.assertIn("already installed", self.install("lc0")[2])
        self.assertFalse(self.fetched.called)
        self.assertEqual(self.install("lc0", tag="v2")[0], 0)
        have = engines.installed("lc0")
        self.assertEqual({b: i["tag"] for b, i in have["builds"].items()}, {"nvidia": "v2", "cpu": "v2"})
        self.assertEqual(list(have["nets"]), ["medium"])
        self.assertEqual(sorted(p.name for p in Path(".cache/engines/lc0").iterdir()),
                         ["engine.json", "networks", "v2-cpu", "v2-nvidia"])

    def test_a_network_that_does_not_work_is_not_kept(self):
        self.install("lc0")
        before = engines.installed("lc0")
        self.assertEqual(self.install("lc0", "--net", "medium", runs=lambda exe: False)[0], 1)
        self.assertEqual(engines.installed("lc0"), before)
        self.assertEqual(len(list(Path(".cache/engines/lc0/networks").iterdir())), 1)

    def test_removes_one_build_or_network(self):
        self.install("lc0")
        self.assertIn("only build", self.install("lc0", "--remove", "--build", "cpu")[2])
        self.assertIn("no nvidia build", self.install("lc0", "--remove", "--build", "nvidia")[2])
        self.install("lc0", "--build", "nvidia", "--net", "medium")
        self.assertIn("removed lc0 (nvidia)", self.install("lc0", "--remove", "--build", "nvidia")[1])
        self.assertIn("removed lc0 (small)", self.install("lc0", "--remove", "--net", "small")[1])
        self.assertEqual(engines.resolve("lc0"), "lc0:cpu:medium")
        self.assertTrue(Path(engines.engine_command("lc0")[0]).exists())
        self.assertEqual(sorted(p.name for p in Path(".cache/engines/lc0").iterdir()), ["engine.json", "networks", "v1-cpu"])
        self.assertEqual(len(list(Path(".cache/engines/lc0/networks").iterdir())), 1)

    def test_an_engine_from_before_there_were_several(self):
        """engine.json had one build and one network, inside the build's folder."""
        old = Path(".cache/engines/lc0/v0-small")
        old.mkdir(parents=True)
        (old / "lc0.exe").write_text("x")
        (old / "net.pb.gz").write_text("x")
        Path(".cache/engines/lc0/engine.json").write_text(json.dumps(
            {"name": "Lc0", "tag": "v0", "asset": "lc0-v0-windows-cpu-dnnl.zip", "path": "v0-small/lc0.exe",
             "net": "small", "file": "v0-small/net.pb.gz", "installed": "2026-12-27"}))
        self.assertEqual(engines.resolve("lc0"), "lc0:cpu:small")
        self.assertTrue(Path(engines.engine_command("lc0")[0]).exists())
        self.assertEqual(self.install("lc0", "--build", "nvidia")[0], 0)
        self.assertEqual(self.install("lc0", "--build", "cpu")[0], 0)
        self.assertEqual(sorted(p.name for p in Path(".cache/engines/lc0").iterdir()),
                         ["engine.json", "networks", "v1-cpu", "v1-nvidia"])
        self.assertTrue(Path(".cache/engines/lc0/networks/net.pb.gz").exists())
        self.assertEqual(self.install("lc0", "--which", "--build", "cpu")[0], 0)

    def test_another_file_of_the_release_keeps_its_name(self):
        self.install("lc0")
        self.assertEqual(self.install("lc0", "--build", "openblas")[0], 0)
        self.assertEqual(engines.resolve("lc0"), "lc0:openblas:small")  # asked for on purpose
        self.assertIn("v1-openblas", engines.engine_command("lc0:openblas")[0])
        self.assertIn("v1-cpu", engines.engine_command("lc0:cpu")[0])

    def test_the_list_shows_the_configurations(self):
        def listed(system="windows-x86-64"):
            with mock.patch("install_engine.system", return_value=system):
                return run(install_engine.main, "--list")[1]
        self.assertIn("--build  cpu (24 MB), nvidia (582 MB, 800 MB on disk)", listed())
        for system, builds in (("linux-x86-64", 1), ("macos-arm64", 0)):  # Maia's, but not Leela's
            self.assertEqual(listed(system).count("nvidia ("), builds, system)
        self.assertNotRegex(listed(), r"stockfish.*\n  --")  # nothing to choose
        self.install("lc0", "--build", "nvidia")
        self.assertRegex(listed(), r"lc0 +installed \(v1\)")
        self.assertIn("--build  cpu (24 MB), nvidia (installed)", listed())
        self.assertIn("--net    small (installed), medium (153 MB)", listed())

    def test_an_engine_in_a_linked_folder_can_be_removed(self):
        elsewhere, link = Path("elsewhere").resolve(), Path(".cache/engines/lc0").absolute()
        elsewhere.mkdir()
        link.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":  # a junction, which needs no permissions
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(elsewhere)], check=True, capture_output=True)
        else:
            link.symlink_to(elsewhere)
        self.assertEqual(self.install("lc0")[0], 0)
        self.assertTrue((elsewhere / "engine.json").exists())
        code, _, err = run(install_engine.main, "lc0", "--remove")
        self.assertEqual(code, 0, err)
        self.assertFalse(elsewhere.exists() or os.path.lexists(link))
        self.assertEqual(self.install("lc0")[0], 0)  # and it can be installed again

    def test_there_is_no_default_engine(self):
        for args in ((), ("--which",), ("--check",), ("--remove",), ("--force",)):
            with self.subTest(args):
                code, _, err = self.install(*args)
                self.assertEqual(code, 2)
                self.assertIn("stockfish, maia3, lc0", err)
                self.assertFalse(self.fetched.called)

    def test_never_touches_a_folder_with_other_things_in_it(self):
        Path("tools/mine").mkdir(parents=True)
        code, _, err = self.install("stockfish", "--dest", "tools")
        self.assertEqual(code, 1)
        self.assertIn("has other things in it", err)
        self.assertEqual(self.install("stockfish", "--dest", "tools", "--remove")[0], 1)
        self.assertTrue(Path("tools/mine").exists())
        self.assertEqual(self.install("stockfish", "--dest", "tools/new")[0], 0)
        self.assertEqual(self.install("stockfish", "--dest", "tools/new", tag="v2")[0], 0)
        self.assertEqual(self.install("stockfish", "--dest", "tools/new", "--remove")[0], 0)
        self.assertEqual([p.name for p in Path("tools").iterdir()], ["mine"])

    def test_what_a_failed_install_left_can_be_removed(self):
        Path(".cache/engines/maia3/python").mkdir(parents=True)
        self.assertEqual(self.install("maia3", "--remove")[0], 0)
        self.assertFalse(Path(".cache/engines/maia3").exists())
        self.assertEqual(self.install("maia3", "--remove")[0], 1)

    def test_what_cannot_be_installed(self):
        code, _, err = self.install("lc0", system="linux-x86-64")
        self.assertEqual(code, 1)
        self.assertIn("lc0 has no download for linux-x86-64", err)
        self.assertIn("on PATH", err)
        self.assertIn("small, medium, large, elite", self.install("lc0", "--net", "huge")[2])
        self.assertIn("stockfish has no --net small", self.install("stockfish", "--net", "small")[2])
        with mock.patch("install_engine.system", return_value="macos-x86-64"):
            out = run(install_engine.main, "--list")[1]
        self.assertRegex(out, r"maia3 +60 MB, 170 on disk")
        self.assertRegex(out, r"lc0 +no download, see --help")  # it can come from Homebrew
        self.assertIn("60 MB to download, 170 MB on disk", engines.missing("maia3"))
        self.assertNotIn("temporary", engines.missing("maia3"))
        self.assertIn("unless this machine is clearly temporary", engines.missing("stockfish"))

    def test_an_engine_that_plays_and_one_that_does_not(self):
        self.assertEqual(install_engine.check([sys.executable, str(FAKE_ENGINE)]), "Fake 1")
        with self.assertRaisesRegex(FetchError, "didn't answer as an engine: oops"):
            install_engine.check([sys.executable, "-c", "print('oops')"])

    def test_an_engine_that_only_obeys_a_time_limit(self):
        """Some ignore `go nodes` and search forever (Patricia did)."""
        engine = ("import sys\n"
                  "for line in sys.stdin:\n"
                  "    word = line.split()[0]\n"
                  "    answer = {'uci': 'uciok', 'isready': 'readyok', 'go': 'movetime' in line and 'bestmove e2e4'}\n"
                  "    if answer.get(word): print(answer[word], flush=True)\n")
        install_engine.check([sys.executable, "-c", engine], seconds=5)


class Tables(TempDirTest):
    def status(self):
        return run(install_syzygy.main, "--status")[1].strip()

    def test_missing_declined_installed_removed(self):
        self.assertEqual(self.status(), f"missing: none in {Path('.cache/engines/syzygy').resolve()}")
        run(install_syzygy.main, "--decline")
        self.assertTrue(self.status().startswith("declined (on "), self.status())
        with mock.patch("install_syzygy.listing", return_value={"KQvK.rtbw": 4}), \
                mock.patch("install_syzygy.fetch", side_effect=lambda url, to, size: to.write_bytes(b"1234")) as got:
            self.assertEqual(run(install_syzygy.main)[0], 0)
            self.assertTrue(self.status().startswith("installed: 1 files"), self.status())
            self.assertIn("WDL only", self.status())
            run(install_syzygy.main)
            self.assertEqual(got.call_count, 1)  # already there
        run(install_syzygy.main, "--remove")
        self.assertEqual(self.status(), f"missing: none in {Path('.cache/engines/syzygy').resolve()}")

    def test_one_download_at_a_time_and_none_after_a_failure(self):
        # Lichess allows one request at a time, and asks clients that it refuses to wait.
        files, running, asked = {f"K{c}vK.rtbw": 4 for c in "QRBNP"}, [], []

        def fetch(url, to, size):
            running.append(to.name)
            asked.append(len(running))
            time.sleep(0.02)
            running.remove(to.name)
            if len(asked) == 3:
                raise FetchError("Too Many Requests")
            to.write_bytes(b"1234")

        with mock.patch("install_syzygy.listing", return_value=files), \
                mock.patch("install_syzygy.fetch", side_effect=fetch):
            code, _, err = run(install_syzygy.main)
            self.assertEqual((code, asked), (1, [1, 1, 1]))
            self.assertIn("run again", err)
            self.assertEqual(run(install_syzygy.main)[0], 0)
        self.assertEqual(asked, [1] * 6)  # the 2 files it had are not downloaded again


if __name__ == "__main__":
    unittest.main()
