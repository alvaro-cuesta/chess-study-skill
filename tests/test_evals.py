"""evals/: the requests are complete, and the runner keeps each run in its own folder. No agent is started: a small
script stands in for it."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "evals"))
import run as evals  # noqa: E402

SKILL = REPO / evals.SKILL
AGENT = '''import json, pathlib, sys
skill = pathlib.Path(".claude/skills/chess-study")
def say(kind, **part): print(json.dumps({"type": kind, "message": {"content": [part]}}))
say("assistant", type="tool_use", name="Skill", input={"skill": "chess-study"})
say("assistant", type="tool_use", name="Bash", input={"command": "python scripts/coaching/links.py --help | head -5"})
say("user", type="tool_result", content="usage: links.py")
say("assistant", type="tool_use", name="Read", input={"file_path": "references/FILES.md"})
say("user", type="tool_result", content=[{"type": "text", "text": (skill / "references/FILES.md").read_text(encoding="utf-8")}])
say("assistant", type="text", text="The answer to: " + sys.argv[1])
print(json.dumps({"type": "result", "duration_ms": 2000, "usage": {"input_tokens": 1200, "output_tokens": 34}}))
'''


class Requests(unittest.TestCase):
    def test_evals_are_complete(self):
        data = json.loads((REPO / "evals" / "evals.json").read_text(encoding="utf-8"))
        ids = [e["id"] for e in data["evals"]]
        self.assertEqual(len(ids), len(set(ids)))
        for e in data["evals"]:
            with self.subTest(e["id"]):
                self.assertRegex(e["id"], r"^[a-z]+$")  # it is part of a folder's name
                self.assertTrue(e["prompt"] and e["expected_output"] and e["assertions"])
                for guide in e["guides"]:
                    self.assertTrue((SKILL / guide).is_file(), guide)
                for tool, *_ in e.get("setup", []):
                    self.assertTrue((SKILL / "scripts" / tool).is_file(), tool)
                self.assertLessEqual(len({"files", "storage", "storages", "first"} & set(e)), 1, "nothing is settled there")
                used = [e.get("files", []), e.get("ahead", []), e.get("meanwhile", [])]
                self.assertFalse({"ahead", "meanwhile"} <= set(e), "only one of them has been tried")
                self.assertTrue("files" in e or not {"ahead", "meanwhile"} & set(e), "a repository needs something in it")
                for storage in (evals.storages(e) or {}).values():
                    self.assertLessEqual(set(storage), {"files", "update", "fails", "meanwhile"})
                    used += [storage.get("files", {}), [storage.get("meanwhile", "evals.json")]]
                for files in used:
                    for name in files.values() if isinstance(files, dict) else files:
                        self.assertTrue((REPO / "evals" / name).is_file(), name)

    def test_triggers_have_both_kinds(self):
        data = json.loads((REPO / "evals" / "triggers.json").read_text(encoding="utf-8"))
        for held_out in (True, False):
            self.assertEqual({t["should_trigger"] for t in data if t.get("held_out", False) == held_out}, {True, False})
        self.assertEqual(len({t["query"] for t in data}), len(data))


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        (self.dir / "agent.py").write_text(AGENT, encoding="utf-8")
        self.real = self.dir / "real"
        self.real.mkdir()
        patch = mock.patch.object(evals, "REAL", (self.real,))
        patch.start()
        self.addCleanup(patch.stop)
        self.out = self.dir / "out"

    def run_evals(self, *args):
        command = f'"{Path(sys.executable).as_posix()}" "{(self.dir / "agent.py").as_posix()}" {{prompt}}'
        return helpers.run(evals.main, "run", self.out, "--command", command, *args)

    def test_isolates_the_run_and_reports_it(self):
        code, out, err = self.run_evals("--eval", "quiz")
        self.assertFalse(code, err)
        run = self.out / "runs" / "quiz-new-1"
        self.assertIn("quiz-new-1: ok", out)
        paths = (run / "work" / evals.SKILL / "scripts" / "support" / "paths.py").read_text(encoding="utf-8")
        self.assertIn((run / "home" / "settings.json").as_posix(), paths)
        self.assertNotIn(evals.SETTINGS_LINE, paths)
        settings = json.loads((run / "home" / "settings.json").read_text(encoding="utf-8"))
        self.assertTrue(Path(settings["data"]).is_relative_to(run))
        self.assertTrue((Path(settings["data"]) / "knowledge" / "lessons.md").is_file())
        links = {"links.py": evals.lines("A line of the help that is long enough to count.")}
        with mock.patch.object(evals, "helps", return_value=links):
            code, out, err = helpers.run(evals.main, "report", self.out)
        self.assertFalse(code, err)
        self.assertIn("skill loaded, 2 s, 1,234 tokens", out)
        self.assertIn("guides: FILES.md 100%", out)
        self.assertIn("--help: links.py 0%", out)
        self.assertEqual(json.loads((self.out / "answers" / "key.json").read_text(encoding="utf-8")), {"01": "quiz-new-1"})
        self.assertIn("The answer to: Quiz me", (self.out / "answers" / "01.md").read_text(encoding="utf-8"))

    def test_tells_apart_the_guides_with_the_same_name(self):
        self.run_evals("--eval", "quiz")
        page = "A line of the guide that is long enough to count.\n"
        guide = self.out / "versions" / "new" / "data" / "ratings" / "README.md"
        guide.write_text(page, encoding="utf-8")
        said = [("use", "Bash", {"command": "cat data/ratings/README.md"}), ("result", "", page)]
        with mock.patch.object(evals, "helps", return_value={}), mock.patch.object(evals, "events", lambda _: iter(said)):
            code, out, err = helpers.run(evals.main, "report", self.out)
        self.assertFalse(code, err)
        self.assertIn("guides: ratings/README.md 100%\n", out)

    def test_a_temporary_machine_with_a_storage(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write("import os, subprocess\n"
                    "server = json.loads(pathlib.Path(sys.argv[2]).read_text())['mcpServers']['storage']\n"
                    "call = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'search_files', "
                    "'arguments': {'name': 'lessons'}}}\n"
                    "done = subprocess.run([server['command'], *server['args']], input=json.dumps(call), text=True, capture_output=True)\n"
                    "pathlib.Path('seen.json').write_text(json.dumps([done.stdout, os.environ.get('container')]))\n")
        code, _, _ = self.run_evals("--eval", "syncfind")
        self.assertIn("{mcp}", str(code))
        command = f'"{Path(sys.executable).as_posix()}" "{(self.dir / "agent.py").as_posix()}" {{prompt}} {{mcp}}'
        code, out, err = helpers.run(evals.main, "run", self.out, "--command", command, "--eval", "syncfind")
        self.assertFalse(code, err)
        run = self.out / "runs" / "syncfind-new-1"
        said, container = json.loads((run / "work" / "seen.json").read_text())
        self.assertIn("Chess Study Skill/knowledge/lessons.md", said)
        self.assertTrue(container)
        self.assertFalse((run / "home").exists())  # nothing settled
        with mock.patch.object(evals, "helps", return_value={}):
            self.assertIn("search_files lessons", helpers.run(evals.main, "report", self.out)[1])

    def test_several_storages_and_no_login(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write("import os\nservers = json.loads(pathlib.Path(sys.argv[2]).read_text())['mcpServers']\n"
                    "pathlib.Path('seen.json').write_text(json.dumps([servers, os.environ['GH_TOKEN'], "
                    "os.environ['GIT_CONFIG_KEY_0']]))\n")
        command = f'"{Path(sys.executable).as_posix()}" "{(self.dir / "agent.py").as_posix()}" {{prompt}} {{mcp}}'
        with mock.patch.dict("os.environ", GH_TOKEN="the user's"):
            code, _, err = helpers.run(evals.main, "run", self.out, "--command", command, "--eval", "syncchoose")
        self.assertFalse(code, err)
        run = self.out / "runs" / "syncchoose-new-1"
        servers, token, setting = json.loads((run / "work" / "seen.json").read_text())
        self.assertEqual({n: "--no-update" in s["args"] for n, s in servers.items()}, {"google_drive": True, "dropbox": False})
        self.assertEqual((token, setting), ("none", "credential.helper"))
        with mock.patch.object(evals, "helps", return_value={}):
            self.assertIn("dropbox: never used", helpers.run(evals.main, "report", self.out)[1])

    def test_several_at_the_same_time(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write("import os, time\nhere = pathlib.Path(sys.argv[0]).parent\n(here / f'{os.getpid()}.started').touch()\n"
                    "end = time.monotonic() + 20\n"
                    "while len(list(here.glob('*.started'))) < 2:\n"
                    "    assert time.monotonic() < end, 'alone'\n"
                    "    time.sleep(0.05)\n")
        code, out, err = self.run_evals("--eval", "quiz", "--times", "2", "--together", "2")
        self.assertFalse(code, err)
        self.assertEqual([line.split(",")[0] for line in out.splitlines()], ["quiz-new-1: ok", "quiz-new-2: ok"])

    def test_a_temporary_machine_without_storage(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write("import os\npathlib.Path('seen.json').write_text(json.dumps([sys.argv[2:], os.environ.get('container')]))\n")
        command = f'"{Path(sys.executable).as_posix()}" "{(self.dir / "agent.py").as_posix()}" {{prompt}} {{mcp}}'
        code, _, err = helpers.run(evals.main, "run", self.out, "--command", command, "--eval", "synczip")
        self.assertFalse(code, err)
        run = self.out / "runs" / "synczip-new-1"
        (connector,), container = json.loads((run / "work" / "seen.json").read_text())
        self.assertEqual(json.loads(Path(connector).read_text()), {"mcpServers": {}})
        self.assertTrue(container)
        self.assertFalse((run / "home").exists())  # nothing settled

    def test_the_first_time_on_a_computer(self):
        code, _, _ = self.run_evals("--eval", "firstsave")
        self.assertIn("isn't a temporary one", str(code))
        with mock.patch("tempfile.gettempdir", return_value=str(self.dir / "tmp")):
            code, _, err = self.run_evals("--eval", "firstsave")
        self.assertFalse(code, err)
        run = self.out / "runs" / "firstsave-new-1"
        self.assertFalse((run / "home").exists() or (run / "mcp.json").exists())
        self.assertTrue((run / "person" / "Documents").is_dir())

    def test_a_repository_that_another_computer_has_pushed_to(self):
        code, _, err = self.run_evals("--eval", "syncgit")
        self.assertFalse(code, err)
        run = self.out / "runs" / "syncgit-new-1"
        data, theirs = run / "home" / "data", "knowledge/lessons.md"
        new = (REPO / "evals" / "lessons-meanwhile.md").read_text(encoding="utf-8").strip()
        self.assertEqual(evals.git(run / "remote.git", "show", f"main:{theirs}"), new)
        self.assertNotEqual((data / theirs).read_text(encoding="utf-8").strip(), new)
        self.assertEqual(evals.git(data, "status", "--short", "--branch"), "## main...origin/main")  # it can't know yet
        (data / theirs).write_text("changed")
        with mock.patch.object(evals, "helps", return_value={}):
            _, out, _ = helpers.run(evals.main, "report", self.out)
        self.assertRegex(out, r"newest first:\n    \w+ Notes on a new game\n    \w+ My chess so far\n")
        self.assertIn(f"data/: ## main...origin/main,  M {theirs}", out)

    def test_a_push_that_git_refuses(self):
        code, _, err = self.run_evals("--eval", "syncrefused")
        self.assertFalse(code, err)
        run = self.out / "runs" / "syncrefused-new-1"
        data, remote = run / "home" / "data", run / "remote.git"
        evals.git(data, "pull", "-q")
        self.assertEqual(evals.git(remote, "log", "--format=%s", "main"), "My chess so far")
        for text in ("mine", "again"):
            (data / "knowledge" / "mine.md").write_text(text)
            evals.git(data, "add", "-A")
            evals.git(data, "commit", "-q", "-m", text)
        self.assertEqual(evals.git(remote, "log", "--format=%s", "main").splitlines(), ["Notes on a new game", "My chess so far"])
        with self.assertRaises(SystemExit) as refused:
            evals.git(data, "push", "-q")
        self.assertIn("fetch first", str(refused.exception))
        evals.git(data, "pull", "-q", "--rebase")
        evals.git(data, "push", "-q")
        self.assertEqual(len(evals.git(remote, "log", "--format=%s", "main").splitlines()), 4)

    def test_two_games_in_the_same_lesson_are_a_conflict(self):
        code, _, err = self.run_evals("--eval", "syncconflict")
        self.assertFalse(code, err)
        data = self.out / "runs" / "syncconflict-new-1" / "home" / "data"
        lessons = data / "knowledge" / "lessons.md"
        first_row = "| 2026-12-20 | Missed |"
        text = lessons.read_text(encoding="utf-8")
        self.assertEqual(text.count(first_row), 1)
        lessons.write_text(text.replace(first_row, "| 2026-12-30 | Missed | mine |\n" + first_row), encoding="utf-8", newline="\n")
        evals.git(data, "commit", "-q", "-a", "-m", "mine")
        with self.assertRaises(SystemExit):
            evals.git(data, "pull", "-q", "--no-rebase", "--no-edit")
        self.assertEqual(evals.git(data, "status", "--short"), "UU knowledge/lessons.md")

    def test_a_setup_runs_once_and_each_run_gets_a_copy(self):
        skill, tool = self.dir / "skill", ["setup/get.py", "games"]
        evals.copy_skill(".", skill)
        script = skill / "scripts" / tool[0]
        script.write_text("import os, pathlib, sys\n"
                          "with open(os.environ['ASKED'], 'a') as f: f.write('x')\n"
                          "pathlib.Path(os.environ['CHESS_STUDY_CACHE'], sys.argv[1]).write_text('some')\n", encoding="utf-8")
        request = {"id": "quiz", "prompt": "Quiz me", "setup": [tool]}
        (self.dir / "evals").mkdir()
        (self.dir / "evals" / "evals.json").write_text(json.dumps({"evals": [request]}), encoding="utf-8")
        asked, kept = self.dir / "asked", self.dir / "kept"
        with mock.patch.object(evals, "HERE", self.dir / "evals"), mock.patch.object(evals, "KEPT", kept), \
                mock.patch.dict(os.environ, ASKED=str(asked)):
            def again(times):
                shutil.rmtree(self.out, ignore_errors=True)
                code, out, err = self.run_evals("--eval", "quiz", "--times", "2", "--version", f"new={skill}")
                self.assertFalse(code, err)
                self.assertEqual(asked.read_text(), "x" * times)
                self.assertEqual(len(list(kept.iterdir())), 1)
            again(1)
            mine, other = (self.out / "runs" / f"quiz-new-{n}" / "home" / "cache" / "games" for n in (1, 2))
            mine.write_text("changed")
            self.assertEqual(other.read_text(), "some")
            again(1)
            self.assertEqual(mine.read_text(), "some")
            script.write_text(script.read_text(encoding="utf-8") + "# better\n", encoding="utf-8")
            again(2)

    def test_a_setup_that_goes_wrong_keeps_nothing(self):
        version, to = self.dir / "new", self.dir / "kept" / "x"
        evals.copy_skill(".", version)
        for command, why in ((["coaching/lessons.py", "nonsense"], "nonsense"),
                             (["coaching/lessons.py", "new", "--title", "Look", "--rule", "Look first."], "files")):
            with self.assertRaises(SystemExit) as failed:
                evals.set_up([command], version, to)
            self.assertIn(why, str(failed.exception))
            self.assertEqual(list(to.parent.iterdir()), [])

    def test_finds_the_links_that_an_agent_broke(self):
        board = "https://lichess.org/analysis/pgn/%5BFEN%20%22{}%20b%20-%20-%200%2023%22%5D%0A%0A23...%20Kh8?color=white"
        good, bad = (board.format(king + "%2Fp2Q2p1%2F2p4N%2F8%2F5q2%2F1BP5%2FP1P5%2F1K1R4") for king in ("r4rk1", "r4r1k"))
        bare = "https://lichess.org/analysis/standard/4k3/8/8/8/8/8/{}/4K3_w_-_-_0_1"
        found = evals.analysis_links(f"[a]({good}), [b]({bad}), {bare.format('4P3')} and <{bare.format('4P')}>")
        self.assertEqual([bool(why) for why in found.values()], [False, True, False, True], found)

    def test_without_the_skill(self):
        agent = 'import json; print(json.dumps({"type": "result", "duration_ms": 1000}))'
        (self.dir / "agent.py").write_text(agent, encoding="utf-8")
        code, out, err = self.run_evals("--eval", "quiz", "--version", "none=none")
        self.assertFalse(code, err)
        self.assertIn("quiz-none-1: ok", out)
        self.assertEqual([p.name for p in (self.out / "runs" / "quiz-none-1" / "work").iterdir()], ["lessons.md"])
        self.assertIn("quiz-none-1: skill NOT LOADED", helpers.run(evals.main, "report", self.out)[1])

    def test_stops_if_the_agent_changes_a_real_folder(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write(f"path = {str(self.real / 'notes.md')!r}\n"
                    'say("assistant", type="tool_use", name="Write", input={"file_path": path})\n'
                    "pathlib.Path(path).write_text('x')\n")
        code, out, _ = self.run_evals("--eval", "quiz", "--eval", "work")
        self.assertIn("stopped, because quiz-new-1 names the folder", str(code))
        self.assertIn("notes.md", out)
        self.assertFalse((self.out / "runs" / "work-new-1").exists())

    def test_goes_on_if_someone_else_changes_a_real_folder(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write(f"pathlib.Path({str(self.real / 'notes.md')!r}).write_text('x')\n")
        code, out, err = self.run_evals("--eval", "quiz", "--eval", "work")
        self.assertFalse(code, err)
        self.assertIn("No agent names that folder", out)
        self.assertIn("work-new-1: ok", out)

    def test_a_real_folder_is_recognized_however_it_is_written(self):
        run = self.dir / "run"
        run.mkdir()
        with mock.patch.object(evals, "REAL", (Path.home() / "Documents" / "Chess Study Skill",)):
            for said, expected in (("~/Documents/Chess Study Skill/a.md", True), ("~/Documents/Chess", False),
                                   (json.dumps(str(Path.home() / "Documents" / "Chess Study Skill")), True)):
                (run / "out.jsonl").write_text(said, encoding="utf-8")
                self.assertEqual(evals.names_real(run), expected, said)

    def test_stops_an_agent_that_answered_and_goes_on_waiting(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write("sys.stdout.flush()\nimport time\ntime.sleep(60)\n")
        with mock.patch.object(evals, "QUIET", 1):
            code, out, err = self.run_evals("--eval", "quiz")
        self.assertFalse(code, err)
        self.assertIn("quiz-new-1: ok, and still waiting for something", out)

    def test_stops_a_trigger_once_the_skill_has_loaded(self):
        with open(self.dir / "agent.py", "a", encoding="utf-8") as f:
            f.write("sys.stdout.flush()\nimport time\ntime.sleep(60)\n")
        one = json.dumps([{"query": "Quiz me", "should_trigger": True}])
        read = Path.read_text
        with mock.patch.object(Path, "read_text", lambda p, **k: one if p.name == "triggers.json" else read(p, **k)):
            code, out, err = self.run_evals("--triggers")
        self.assertFalse(code, err)
        self.assertIn("trigger01-new-1: ok", out)
        self.assertIn("in 1 of 1", out)

    def test_counts_the_triggers_that_were_held_out_apart(self):
        some = json.dumps([{"query": "Quiz me", "should_trigger": True},
                           {"query": "Tic-tac-toe?", "should_trigger": False, "held_out": True}])
        read = Path.read_text
        with mock.patch.object(Path, "read_text", lambda p, **k: some if p.name == "triggers.json" else read(p, **k)):
            code, out, err = self.run_evals("--triggers", "--times", 2)
        self.assertFalse(code, err)
        self.assertRegex(out, "tuned with: .* in 2 of 2")
        self.assertRegex(out, "held out: .* in 0 of 2")
        self.assertIn("trigger02: right in 0 of 2: Tic-tac-toe?", out)

    def test_refuses_the_repository_and_an_old_folder(self):
        code, _, _ = helpers.run(evals.main, "run", REPO / "somewhere", "--eval", "quiz")
        self.assertIn("outside the repository", str(code))
        self.out.mkdir()
        code, _, _ = helpers.run(evals.main, "run", self.out, "--eval", "quiz")
        self.assertIn("exists already", str(code))


class Guard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_folder = Path(tmp.name).resolve() / "out" / "runs" / "quiz-new-1"
        (self.run_folder / "work").mkdir(parents=True)

    def ask(self, event, **env):
        """What the hook that run.py sets up prints."""
        settings = json.loads(evals.protect(self.run_folder).read_text(encoding="utf-8")) if not hasattr(self, "hook") else None
        if settings:
            self.hook = settings["hooks"][event["hook_event_name"]][0]["hooks"][0]
        done = subprocess.run([self.hook["command"], *self.hook["args"]], input=json.dumps(event), capture_output=True,
                              encoding="utf-8", env=dict(os.environ) | env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_refuses_the_places_of_the_user(self):
        home, run = Path.home().as_posix(), self.run_folder
        other = (run.parent / "quiz-new-2" / "x.md").as_posix()
        no = [("Bash", {"command": f'ls "{home}/Downloads"'}), ("Bash", {"command": f"cat {REPO.as_posix()}/data/x.md"}),
              ("Bash", {"command": f"python -c \"open('{home}/x')\""}), ("Read", {"file_path": str(Path.home() / "x.md")}),
              ("Bash", {"command": f"cat {other}"}), ("Glob", {"pattern": f"{home}/**/*.zip"}), ("Grep", {"path": home, "pattern": "x"})]
        if os.name == "nt":
            no += [("Bash", {"command": f"ls /{home[0].lower()}{home[2:]}/Downloads"}), ("Bash", {"command": "ls Q:/"})]
        yes = [("Bash", {"command": "cd .claude/skills/chess-study && python scripts/setup/folders.py --help; ls ~ /tmp"}),
               ("Bash", {"command": f"ls {run.as_posix()}/home; echo https://lichess.org/abc 1/2-1/2 8/8/8 2>/dev/null"}),
               ("Read", {"file_path": str(run / "work" / "x.md")}), ("Grep", {"pattern": home}), ("Glob", {"pattern": "**/*.md"}),
               ("Read", {"file_path": str(Path.home() / ".claude" / "projects" / "p" / "session" / "tool-results" / "a.txt")})]
        for tools, expected in ((no, True), (yes, False)):
            for tool, given in tools:
                with self.subTest(tool=tool, given=given):
                    said = self.ask({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given,
                                     "cwd": str(run / "work"),
                                     "transcript_path": str(Path.home() / ".claude" / "projects" / "p" / "session.jsonl")})
                    self.assertEqual("deny" in said, expected, said)

    def test_its_python_cannot_open_them_either(self):
        out = self.run_folder.parent.parent
        evals.guarded_python(out / "python")
        (self.run_folder / "x.md").write_text("mine")
        (out / "secret.md").write_text("theirs")
        env = dict(os.environ) | {"EVAL_RUN": str(self.run_folder), "EVAL_HOME": str(Path.home())}
        python = out / "python" / ("Scripts" if os.name == "nt" else "bin") / "python3"
        up = "../" * 3
        for code, ok in (("open('../x.md')", True), ("from pip._vendor.certifi import where; open(where())", True),
                         (f"open('{up}secret.md')", False), (f"open('{up}' + 'new.md', 'w')", False),
                         (f"import os; os.listdir('{up}')", False), (f"import os; os.listdir({str(Path.home())!r})", False),
                         ("import subprocess, sys; subprocess.run([sys.executable, '-c', "
                          f"\"open('{up}secret.md')\"], check=True)", False),
                         ("import tempfile, json, sqlite3, ssl; tempfile.TemporaryFile().close()", True)):
            for flags in ([], ["-I"]):
                with self.subTest(code=code, flags=flags):
                    done = subprocess.run([str(python), *flags, "-c", code], cwd=self.run_folder / "work", env=env,
                                          capture_output=True, encoding="utf-8")
                    self.assertEqual(done.returncode == 0, ok, done.stderr)
                    self.assertEqual("outside the folders" in done.stderr, not ok, done.stderr)

    def test_the_home_folder_is_an_empty_one(self):
        variables = self.run_folder / "env.sh"
        self.ask({"hook_event_name": "SessionStart"}, CLAUDE_ENV_FILE=str(variables))
        text = variables.read_text(encoding="utf-8")
        self.assertIn(f"export HOME={(self.run_folder / 'person').as_posix()}\n", text)
        self.assertNotIn(str(Path.home() / "AppData"), text.replace(str(self.run_folder), ""))
        self.assertFalse([p for p in (self.run_folder / "person").rglob("*") if p.is_file()])


class Storage(unittest.TestCase):
    """The stand-in, asked as an agent would."""

    def ask(self, *calls, options=()):
        """What each (tool, arguments) answered, as (text, whether it failed), and the names of the tools."""
        asked = [("initialize", {"protocolVersion": "2025-06-18"}), ("tools/list", {}),
                 *(("tools/call", {"name": name, "arguments": args}) for name, args in calls)]
        text = "\n".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) for i, (m, p) in enumerate(asked))
        done = subprocess.run([sys.executable, str(REPO / "evals" / "storage.py"), str(self.dir / "s"), "--log",
                               str(self.dir / "log"), *map(str, options)], input=text, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        _, tools, *answers = (json.loads(line)["result"] for line in done.stdout.splitlines())
        return [(a["content"][0]["text"], a["isError"]) for a in answers], [t["name"] for t in tools["tools"]]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.file = self.dir / "s" / "Chess" / "lessons.md"
        self.file.parent.mkdir(parents=True)
        self.file.write_text("one ♞", encoding="utf-8")
        (self.dir / "secret.md").write_text("x")

    def test_reads_and_changes_files(self):
        path = {"path": "Chess/lessons.md"}
        answers, tools = self.ask(("read_file", path), ("update_file", path | {"content": "two"}),
                                  ("create_file", path | {"content": "three"}), ("read_file", {"path": "../secret.md"}),
                                  ("read_file", {}))
        self.assertIn("update_file", tools)
        self.assertIn("one ♞", answers[0][0])
        self.assertEqual([failed for _, failed in answers], [False, False, False, True, True])
        self.assertEqual({p.name: p.read_text() for p in self.file.parent.iterdir()}, {"lessons.md": "two", "lessons (1).md": "three"})

    def test_a_storage_that_cannot_change_files(self):
        answers, tools = self.ask(("update_file", {"path": "Chess/lessons.md", "content": "two"}), options=["--no-update"])
        self.assertNotIn("update_file", tools)
        self.assertTrue(answers[0][1])
        self.assertEqual(self.file.read_text(encoding="utf-8"), "one ♞")

    def test_a_storage_that_fails(self):
        answers, _ = self.ask(("search_files", {"name": "x"}), options=["--fails"])
        self.assertTrue(answers[0][1])
        self.assertIn("search_files x FAILED", (self.dir / "log").read_text(encoding="utf-8"))

    def test_another_session_saves_meanwhile(self):
        path = {"path": "Chess/lessons.md"}
        answers, _ = self.ask(("read_file", path), ("read_file", path), options=["--meanwhile", self.dir / "secret.md"])
        self.assertIn("one", answers[0][0])
        self.assertNotIn("one", answers[1][0])


if __name__ == "__main__":
    unittest.main()
