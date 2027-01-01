"""paths.py finds the folders when it's imported, so those tests run it in a process of its own,
with a home of its own: the settings and the Documents folder of this computer are never touched."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import SCRIPTS, SUPPORT, TempDirTest, run  # first: it says where the tools are
import folders
import paths


class Folders(TempDirTest):
    def setUp(self):
        super().setUp()
        self.dir = self.dir.resolve()
        self.home, self.work = self.dir / "home", self.dir / "work"
        self.home.mkdir()
        self.work.mkdir()
        os.chdir(self.work)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CHESS_STUDY_", "XDG_", "LICHESS_"))}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), LOCALAPPDATA=str(self.home / "local"),
                        PYTHONIOENCODING="utf-8")
        self.settings = paths.settings_folder({**self.env, "XDG_CONFIG_HOME": str(self.home / ".config")}) / "settings.json"
        if sys.platform == "darwin":
            self.settings = self.home / "Library/Application Support/chess-study-skill/settings.json"

    def python(self, *args, **env):
        r = subprocess.run([sys.executable, *map(str, args)], env={**self.env, **env}, capture_output=True,
                           text=True, encoding="utf-8")
        return r.returncode, r.stdout, r.stderr

    def tool(self, name, *args, **env):
        return self.python(SCRIPTS / name, *args, **env)

    def found(self, expression="[str(paths.DATA), str(paths.CACHE), paths.HOW]", **env):
        code, out, err = self.python("-c", f"import sys, json; sys.path.insert(0, {str(SUPPORT)!r}); import paths; "
                                           f"print(json.dumps({expression}))", **env)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def save(self, *args):
        code, out, err = self.tool("setup/folders.py", "--save", *args)
        self.assertEqual(code, 0, err)
        return out

    def chess(self, folder, name="abcd1234"):
        game = Path(folder, "games", f"lichess-game-{name}")
        game.mkdir(parents=True)
        (game / "source.pgn").write_text("1. e4 *\n")

    def two(self):
        """Chess in the settings' folder and in the current one."""
        self.save("--data", self.dir / "mine", "--cache", self.dir / "big")
        self.chess(self.dir / "mine")
        self.chess("data", "one")
        self.chess("data", "two")

    USERS = (("coaching/lessons.py", "list"), ("platforms/player_games.py", "stats", "--me"),
             ("platforms/player_games.py", "list", "lichess:me"), ("platforms/fetch_user.py", "--me", "--no-save"),
             ("platforms/fetch_game.py", "abcd1234", "--save"), ("platforms/fetch_game.py", "abcd1234", "--into", "x"),
             ("platforms/lichess_analysis.py", "abcd1234"), ("coaching/live_board.py", "open"))

    def test_chess_in_two_folders_stops_what_uses_it(self):
        self.two()
        before = sorted(self.dir.rglob("*"))
        for tool, *args in self.USERS:
            with self.subTest(tool, args=args):
                code, _, err = self.tool(tool, *args)
                self.assertEqual(code, 1, err)
                self.assertIn("chess in two folders", err)
        self.assertEqual(sorted(self.dir.rglob("*")), before)
        self.assertRegex(err, r"work.data \(the current folder\): 2 games studied, 0 in histories, last changed 20")
        self.assertRegex(err, r"mine \(in the settings\): 1 games studied")
        self.assertIn("NOT CLEAR", self.tool("setup/folders.py")[1])

    def test_chess_in_two_folders_does_not_stop_the_rest(self):
        self.two()
        fen = "4k3/8/8/8/8/8/8/4K2R w K - 0 1"
        for tool, *args in (("position/inspect_position.py", "--fen", fen), ("coaching/links.py", "--fen", fen),
                            ("coaching/lessons.py", "--help"), ("setup/install_syzygy.py", "--decline")):
            with self.subTest(tool):
                code, _, err = self.tool(tool, *args)
                self.assertEqual(code, 0, err)
        os.chdir(self.home)  # and nothing stops where there is only one
        self.assertEqual(self.tool("coaching/lessons.py", "list")[2].count("two folders"), 0)

    def test_the_choice_is_remembered(self):
        for args, want in ((["--ignore"], self.dir / "mine"), (["--save", "--data", "data"], self.work / "data")):
            with self.subTest(args):
                self.two()
                code, _, err = self.tool("setup/folders.py", *args)
                self.assertEqual(code, 0, err)
                self.assertEqual(self.found("[str(paths.DATA), paths.OTHER]"), [str(want), None])
                self.assertIn("mine" if want.name == "data" else "data", self.settings.read_text())
                for folder in (self.dir / "mine", Path("data")):  # as it was
                    self.assertTrue((folder / "games").is_dir())
                    shutil.rmtree(folder)
                self.settings.unlink()

    def test_a_new_folder_does_not_pass_for_one_with_chess(self):
        self.tool("setup/folders.py", "--save", "--data", self.home / "d", "--cache", self.home / "c")
        said = self.tool("setup/folders.py")[1]
        self.assertIn("nothing saved in it yet", said)
        self.assertNotIn("has chess data", said)
        (self.home / "d/knowledge").mkdir()
        (self.home / "d/knowledge/lessons.md").write_text("# Lessons")
        self.assertIn("has chess data", self.tool("setup/folders.py")[1])

    def test_the_folder_left_behind_is_not_asked_about(self):
        self.chess("data")
        self.save("--data", self.dir / "new", "--cache", self.dir / "big")
        self.assertEqual(self.found("[str(paths.DATA), paths.OTHER]"), [str(self.dir / "new"), None])
        self.assertIn("Not used", self.tool("setup/folders.py")[1])
        self.save("--data", "data")  # and back
        self.assertEqual(json.loads(self.settings.read_text())["ignored"], [str(self.dir / "new")])

    def test_the_same_folder_twice_is_no_conflict(self):
        self.chess("data")
        self.save("--data", "data", "--cache", ".cache")
        self.assertIsNone(self.found("paths.OTHER"))
        self.assertEqual(self.tool("setup/folders.py", "--ignore")[0], 1)

    def test_engines_in_another_cache(self):
        self.save("--data", self.dir / "mine", "--cache", self.dir / "big")
        Path(".cache/engines/lc0").mkdir(parents=True)
        Path(".cache/engines/lc0/engine.json").write_text("{}")
        self.assertIn("--save --cache .cache", self.found("__import__('engines').missing('lc0')"))
        self.assertIn("Ask the user first", self.found("__import__('engines').missing('maia3')"))
        self.assertIn("has engines too", self.tool("setup/folders.py")[1])

    def test_nothing_settled(self):
        self.assertEqual(self.found(), ["data", ".cache", None])
        for tool, *args in (("platforms/fetch_game.py", "abcd1234", "--save"), ("platforms/fetch_user.py", "lichess:me"),
                            ("platforms/player_games.py", "sync", "lichess:me"), ("setup/install_engine.py", "lc0"),
                            ("setup/install_syzygy.py", "--decline"), ("setup/lichess_login.py", "--no-wait"),
                            ("setup/benchmark_engine.py", "--decline")):
            with self.subTest(tool):
                code, _, err = self.tool(tool, *args)
                self.assertEqual(code, 1)
                self.assertIn("folders.py", err)
                self.assertIn("FILES.md", err)
        self.assertEqual(list(self.work.iterdir()), [])

    def test_saved_folders_are_found_from_anywhere(self):
        self.save("--data", self.dir / "my chess", "--cache", self.dir / "big")
        want = [str(self.dir / "my chess"), str(self.dir / "big"), "settings"]
        self.assertEqual(self.found(), want)
        os.chdir(self.home)
        self.assertEqual(self.found(), want)

    def test_what_is_left_out_stays(self):
        self.save("--data", "one", "--cache", "two")
        self.save("--cache", "three")
        self.assertEqual(self.found(), [str(self.work / "one"), str(self.work / "three"), "settings"])

    def test_the_environment_goes_first(self):
        self.save("--data", "one", "--cache", "two")
        self.assertEqual(self.found(CHESS_STUDY_DATA="x", CHESS_STUDY_CACHE="y"), ["x", "y", "environment"])
        self.assertEqual(self.found(CHESS_STUDY_CACHE="y"), [str(self.work / "one"), "y", "settings"])

    def test_chess_in_the_current_folder(self):
        Path("data/knowledge").mkdir(parents=True)
        Path("data/games").mkdir()
        self.assertIsNone(self.found()[2])  # any project can have folders with these names
        self.chess("data")
        self.assertEqual(self.found(), ["data", ".cache", "here"])
        self.assertEqual(self.found("str(paths.TOKEN)"), str(Path(".cache/secrets/lichess_token")))

    def test_here(self):
        code, _, err = self.tool("setup/folders.py", "--here")
        self.assertEqual((code, self.found()), (0, ["data", ".cache", "here"]), err)
        self.assertFalse(self.settings.exists())
        self.save("--data", "one", "--cache", "two")
        self.assertEqual(self.tool("setup/folders.py", "--here")[0], 1)

    def test_a_data_folder_that_is_gone_is_not_started_again(self):
        self.save("--data", "one", "--cache", "two")
        shutil.rmtree("one")
        code, _, err = self.tool("platforms/fetch_user.py", "lichess:me")
        self.assertEqual(code, 1)
        self.assertIn("isn't there or can't be read", err)
        self.assertEqual(self.tool("setup/folders.py", "--save", "--cache", "three")[0], 1)
        self.assertFalse(Path("one").exists())
        self.save("--data", "one")
        self.assertEqual(self.found("paths.PROBLEM"), None)

    def test_a_sandbox_that_does_not_let_us_look(self):
        """There pathlib raises PermissionError. It doesn't mean that nothing is settled."""
        refuse = ("import os, pathlib, sys; sys.path[:0] = [{!r}, {!r}]\n"
                  "def refuse(self): raise PermissionError(13, 'refused')\n"
                  "pathlib.Path.is_dir = pathlib.Path.exists = refuse\n").format(str(SUPPORT), str(SCRIPTS / "setup"))
        code, _, err = self.python("-c", refuse + "import folders; sys.exit(folders.main(['--here']))")
        self.assertEqual(code, 0, err)
        self.save("--data", self.dir / "mine", "--cache", self.dir / "big")
        shutil.rmtree(self.dir / "mine")
        code, out, err = self.python("-c", refuse + "import paths; print(paths.HOW); paths.check()")
        self.assertEqual((code, out.strip()), (1, "settings"))
        self.assertIn("can't be read", err)

    def test_settings_that_cannot_be_read(self):
        self.save("--data", "one", "--cache", "two")
        self.settings.write_text("{")
        code, _, err = self.tool("platforms/fetch_user.py", "lichess:me")
        self.assertEqual(code, 1)
        self.assertIn("can't be read", err)

    def test_saving_moves_the_token_and_the_benchmark(self):
        for path, text in ((".cache/secrets/lichess_token", "secret"), ("data/knowledge/machine.json", "{}")):
            Path(path).parent.mkdir(parents=True)
            Path(path).write_text(text)
        self.assertEqual(self.found("__import__('network').lichess_token()"), "secret")
        out = self.save("--data", "data", "--cache", ".cache")
        self.assertNotIn("secret\n", out)
        self.assertEqual((self.settings.parent / "secrets/lichess_token").read_text(), "secret")
        self.assertEqual(Path(".cache/machine.json").read_text(), "{}")
        self.assertFalse(Path(".cache/secrets/lichess_token").exists() or Path("data/knowledge/machine.json").exists())
        self.assertEqual(self.found("__import__('network').lichess_token()"), "secret")

    def test_never_inside_the_skill(self):
        """An agent may run the tools from there, and it has a data/ of its own (seen in Claude Chat)."""
        skill = self.dir / "chess-study"
        shutil.copytree(SCRIPTS, skill / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (skill / "data").mkdir()
        os.chdir(skill)
        for args in (["--here"], ["--save", "--data", "data", "--cache", self.dir / "big"],
                     ["--save", "--data", self.dir / "mine", "--cache", ".cache"]):
            with self.subTest(args):
                code, _, err = self.python(skill / "scripts/setup/folders.py", *args)
                self.assertEqual(code, 1)
                self.assertIn("the skill's own folder", err)
        self.assertEqual(list((skill / "data").iterdir()), [])
        self.assertFalse(self.settings.exists() or (skill / ".cache").exists() or (self.dir / "mine").exists())

    def test_one_folder_inside_the_other(self):
        for data, cache in (("a", "a"), ("a", "a/b"), ("a/b", "a")):
            with self.subTest(data=data, cache=cache):
                self.assertEqual(self.tool("setup/folders.py", "--save", "--data", data, "--cache", cache)[0], 1)
        self.assertFalse(self.settings.exists())

    def test_git_leaves_the_cache_out(self):
        subprocess.run(["git", "init", "-q", "."], check=True)
        self.save("--data", "data", "--cache", ".cache")
        self.assertTrue(folders.ignored(Path(".cache")))
        self.assertFalse(folders.ignored(Path("data")))
        self.assertIn("doesn't ignore it", folders.about(self.work / "data"))
        subprocess.run(["git", "init", "-q", "data"], check=True)
        self.assertIn("a git repository of its own", folders.about(self.work / "data"))

    def test_the_report_only_looks(self):
        with mock.patch.object(folders, "documents", return_value=self.home), mock.patch.object(paths, "HOW", None):
            code, out, err = run(folders.main)
        self.assertEqual(code, 0, err)
        self.assertIn(f"{self.home / 'Chess Study Skill'} (doesn't exist yet", out)
        self.assertIn("GB free of", out)
        self.assertEqual(list(self.home.iterdir()) + list(self.work.iterdir()), [])

    def test_the_report_leads_to_the_guide_for_saving(self):
        """Every session runs it, so the guide can't be missed as it could be in SKILL.md alone."""
        for how, choose in ((None, True), ("here", True), ("settings", False)):
            with self.subTest(how), mock.patch.object(folders, "documents", return_value=self.home), \
                    mock.patch.object(paths, "HOW", how):
                out = run(folders.main)[1]
                self.assertIn("read references/FILES.md", out)
                self.assertEqual("how to choose the folders" in out, choose)

    def test_what_a_sync_left_behind(self):
        data = self.dir / "mine"
        self.save("--data", data, "--cache", self.dir / "big")
        self.chess(data)
        self.assertNotIn("SYNC.md", self.tool("setup/folders.py")[1].split("Signs of a temporary")[0])
        same = ["knowledge/lessons.md", "knowledge/routine.md", "knowledge/routines/a.md", "games/x/board.pgn",
                "games/x/board-2.pgn", "games/x/engine/analysis.json", "games/x/engine/analysis-lc0.json",
                "players/lichess-me/games/2026-12.pgn", "players/lichess-me/games.jsonl", ".git/x.md", ".git/x (1).md"]
        copies = ["knowledge/lessons (1).md", "knowledge/lessons-MYPC.md", "knowledge/lessons.sync-conflict-20261230.md",
                  "knowledge/lessons (conflicted copy 2026-12-30).md", "players/lichess-me/games/2026-12 (1).pgn",
                  "players/lichess-me/games (1).jsonl"]
        for name in [*same, *copies, "inbox/2026-12-30-1200-forks.md"]:
            (data / name).parent.mkdir(parents=True, exist_ok=True)
            (data / name).write_text("x")
        inbox, found = folders.waiting(data)
        self.assertEqual(inbox, ["inbox/2026-12-30-1200-forks.md"])
        self.assertEqual(sorted(found), sorted(copies))
        out = self.tool("setup/folders.py")[1]
        for name in (*inbox, *copies):
            self.assertIn(name, out)
        self.assertIn("references/SYNC.md", out)
        self.assertIn("git repository that you can reach", out)

    def test_files_that_are_only_online(self):
        data = self.dir / "mine"
        self.chess(data)
        self.chess(data, "two")
        self.assertEqual(folders.only_online(data), "")
        with mock.patch.object(folders, "not_here", side_effect=[True, False]):
            self.assertEqual(folders.only_online(data), "1 of its 2 files are only online")
        with mock.patch.object(folders, "volume", return_value="Google Drive"), mock.patch.object(paths, "DATA", data), \
                mock.patch.object(paths, "HOW", "settings"), mock.patch.object(folders, "temporary_signs", return_value=[]):
            out = run(folders.main)[1]
        self.assertIn("data/ is on Google Drive's disk", out)
        self.assertIn("SYNC.md", out)

    def test_the_marks_of_a_file_that_is_not_here(self):
        def marked(platform, **found):
            entry = mock.Mock()
            entry.stat.return_value = mock.Mock(spec_set=list(found), **found)
            with mock.patch.object(sys, "platform", platform):
                return folders.not_here(entry)
        for attributes, away in ((0x20, False), (0x80, False), (0x400020, True), (0x1020, True), (0x80020, False)):
            self.assertEqual(marked("win32", st_file_attributes=attributes), away, hex(attributes))
        self.assertTrue(marked("darwin", st_flags=0x40000000))
        self.assertFalse(marked("darwin", st_flags=0))
        self.assertFalse(marked("linux"))

    def test_the_report_leads_to_the_guide_for_sharing(self):
        def said(signs):
            with mock.patch.object(folders, "temporary_signs", return_value=signs), \
                    mock.patch.object(folders, "documents", return_value=self.home), \
                    mock.patch.object(paths, "HOW", "settings"), mock.patch.object(paths, "DATA", data):
                return "SYNC.md" in run(folders.main)[1]
        data = self.dir / "mine"
        self.chess(data)
        self.assertTrue(said(["a container"]))
        self.assertFalse(said([]))
        subprocess.run(["git", "init", "-q", str(data)], check=True)
        self.assertFalse(said([]))  # only on this computer
        subprocess.run(["git", "-C", str(data), "remote", "add", "origin", "https://example.com/x.git"], check=True)
        self.assertTrue(said([]))

    def test_a_folder_that_cannot_be_written(self):
        with mock.patch("folders.tempfile.TemporaryFile", side_effect=PermissionError):
            self.assertIn("can't write there", folders.about(self.home))

    def test_signs_of_a_temporary_machine(self):
        self.assertIn("$CLAUDE_CODE_REMOTE, for Claude running in the cloud", folders.temporary_signs({"CLAUDE_CODE_REMOTE": "true"}))
        self.assertIn("a container", folders.temporary_signs({"container": "podman"}))


if __name__ == "__main__":
    unittest.main()
