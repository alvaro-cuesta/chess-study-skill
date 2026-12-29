"""The documentation against the tools: what it names must exist."""

import importlib
import re
import sys
import unittest

from helpers import SCRIPTS, SUPPORT, run
from engines import ENGINES

SKILL = SCRIPTS.parent
FOLDERS = {p.stem: p.parent.name for p in SCRIPTS.glob("*/*.py")}
TOOLS = sorted(t for t, folder in FOLDERS.items() if folder != SUPPORT.name)
SUBCOMMANDS = {"cqli": ["status", "install", "search", "remove"], "player_games": ["sync", "stats", "moves", "list", "extract"], "lessons": ["list", "add", "new", "recount"],
               "game_databases": ["list", "add", "remove"],
               "engine_server": ["start", "stop", "clear", "list"],
               "live_board": ["open", "show", "go", "play", "setup", "back", "point", "note", "pause", "confirm", "watch",
                              "close"]}
def described(tool: str) -> str:
    """What a tool says of itself, its subcommands' own texts included."""
    m = sys.modules[tool]
    return "\n".join([m.__doc__, *(v for k, v in vars(m).items() if k.endswith("_HELP"))])


DOCS = {p.relative_to(SKILL).as_posix(): p.read_text(encoding="utf-8")
        for p in (SKILL / "SKILL.md", *sorted(SKILL.glob("references/**/*.md")))}
OPTION = re.compile(r"(?<![\w-])--[a-z][a-z-]*")


def options(tool: str) -> set[str]:
    """The options a tool really accepts, from the list that argparse writes."""
    main = importlib.import_module(tool).main
    listed = []
    for args in [["--help"]] + [[c, "--help"] for c in SUBCOMMANDS.get(tool, [])]:
        code, out, err = run(main, *args)
        assert code == 0, (tool, args, err)
        listed += re.findall(r"^  (-.*?)(?:  |$)", out.split("\noptions:\n")[1].split("\n\n")[0], re.M)
    return set(OPTION.findall(" ".join(listed)))


class Docs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.options = {t: options(t) for t in TOOLS}
        cls.all_options = set().union(*cls.options.values())

    def test_help_prints_on_a_windows_pipe(self):
        """There stdout is cp1252, and one character outside it stops the whole help."""
        for tool in TOOLS:
            for args in [["--help"]] + [[c, "--help"] for c in SUBCOMMANDS.get(tool, [])]:
                with self.subTest(tool, args=args):
                    code, _, err = run(sys.modules[tool].main, *args, encoding="cp1252")
                    self.assertEqual(code, 0, err)

    def test_what_to_read_first_is_above_the_options(self):
        """Agents often print only the first 30 lines of a --help."""
        for tool in TOOLS:
            for args in [["--help"]] + [[c, "--help"] for c in SUBCOMMANDS.get(tool, [])]:
                out = run(sys.modules[tool].main, *args)[1]
                with self.subTest(tool, args=args):
                    self.assertLessEqual(out.count("Read first:"), 1)
                    if "Read first:" in out:
                        block = out.index("Read first:")
                        self.assertLess(block, out.index("\noptions:"))
                        self.assertLessEqual(out[:out.index("\n\n", block)].count("\n"), 30)

    def test_skill_md_lists_every_tool(self):
        listed = re.findall(r"^- \*\*`(\w+)/(\w+)\.py`\*\*", DOCS["SKILL.md"], re.M)
        self.assertEqual({name: folder for folder, name in listed}, {t: FOLDERS[t] for t in TOOLS})

    def test_every_script_is_in_a_folder_with_a_name_of_its_own(self):
        """They import each other by name, across folders."""
        self.assertEqual(list(SCRIPTS.glob("*.py")), [])
        self.assertEqual(len(FOLDERS), len(list(SCRIPTS.glob("*/*.py"))))

    def test_paths_to_scripts_exist(self):
        for p in [*SKILL.rglob("*.md"), *SCRIPTS.glob("*/*.py")]:
            for path in re.findall(r"\bscripts/[\w/]+\.py", p.read_text(encoding="utf-8")):
                with self.subTest(p.name, path=path):
                    self.assertTrue((SKILL / path).is_file())

    def test_guides_named_exist(self):
        """From the skill's folder, or in a guide, from its own."""
        guides = {p.name for p in SKILL.glob("references/**/*.md")}
        for p in [SKILL / "SKILL.md", *SKILL.glob("references/**/*.md"), *SCRIPTS.glob("*/*.py")]:
            for path in re.findall(r"(?<![\w/])[\w/]*[A-Z]+\.md", p.read_text(encoding="utf-8")):
                if path.split("/")[-1] in guides and not (p.name == "lessons.py" and path == "COACH.md"):  # an old line
                    with self.subTest(p.name, path=path):
                        self.assertTrue((SKILL / path).is_file() or (p.parent / path).is_file())

    def test_scripts_named_in_the_docs_exist(self):
        texts = {**DOCS, **{t: described(t) for t in TOOLS}}
        for name, text in texts.items():
            for script in re.findall(r"(?<!\$)\b(\w+)\.py\b", text):
                with self.subTest(name, script=script):
                    self.assertIn(script, FOLDERS)

    def test_options_in_a_commands_example_belong_to_that_tool(self):
        """`tool.py ... --option`, up to the end of the line, code span or clause."""
        texts = {**DOCS, **{t: described(t).replace("\\\n", " ") for t in TOOLS}}
        for name, text in texts.items():
            for tool, rest in re.findall(r"\b(\w+)\.py((?: (?!and )[^`\n#;|]*)?)", text):
                if tool in self.options:
                    for option in OPTION.findall(rest):
                        with self.subTest(name, command=tool + rest):
                            self.assertIn(option, self.options[tool])

    def test_examples_name_the_engine(self):
        """No tool has a default engine, so an example without one would fail."""
        for name in TOOLS:
            for line in re.findall(r"^  (\w+\.py .*)$", described(name).replace("\\\n", " "), re.M):
                with self.subTest(name, example=line):
                    if re.match(r"(eval_position|analyze_game|benchmark_engine)\.py|engine_server\.py start", line):
                        self.assertRegex(line, r"--(engine|server|show|missing|decline)\b")
                    if "eval_position.py" in line and "--engine maia3" in line:
                        self.assertIn("--elo", line)
                    if line.startswith("install_engine.py"):
                        self.assertRegex(line, rf"--list|\b({'|'.join(ENGINES)})\b")

    def test_every_option_mentioned_exists_somewhere(self):
        for name, text in DOCS.items():
            for option in set(OPTION.findall(text)) - {"--user"}:  # pip's
                with self.subTest(name, option=option):
                    self.assertIn(option, self.all_options)
        for tool in TOOLS:
            for option in set(OPTION.findall(described(tool))):
                with self.subTest(tool, option=option):
                    self.assertIn(option, self.all_options)

    def test_tools_said_to_share_the_position_options_do(self):
        sentence = re.search(r"Position-based tools \((.*?)\)", DOCS["SKILL.md"], re.S).group(1)
        for tool in re.findall(r"`(\w+)`", sentence):
            with self.subTest(tool):
                self.assertLessEqual({"--fen", "--at", "--line"}, self.options[tool])

    def test_the_install_guide_names_what_exists(self):
        root = SKILL.parents[2]
        readme = (root / "README.md").read_text(encoding="utf-8")
        guide = root / "docs-llm" / "INSTALLING.md"
        self.assertIn(f"/main/{guide.relative_to(root).as_posix()} ", readme)
        text = guide.read_text(encoding="utf-8")
        self.assertIn(f"`{SKILL.relative_to(root).as_posix()}/`", text)
        for path in re.findall(r"`(scripts/[\w/]+\.py)`", text):
            with self.subTest(path):
                self.assertTrue((SKILL / path).is_file())
        python = re.search(r"Needs Python ([\d.]+)\+", DOCS["SKILL.md"]).group(1)
        self.assertIn(f"Python {python} or later", text)

    def test_the_docs_for_changing_the_skill_lead_to_each_other(self):
        """An agent reads one section of DECISIONS.md, and only if DEVELOPING.md names it."""
        root = SKILL.parents[2]
        folder = root / "docs-llm"
        texts = {p.name: p.read_text(encoding="utf-8") for p in folder.glob("*.md")}
        index = texts["DEVELOPING.md"].split("\n## What is already decided\n")[1].split("\n## ")[0]
        self.assertEqual(re.findall(r"^- \*\*([^*]+)\*\*", index, re.M),
                         re.findall(r"^## (.+)$", texts["DECISIONS.md"], re.M))
        for name in texts.keys() - {"DEVELOPING.md", "INSTALLING.md"}:
            self.assertIn(f"`{name}`", texts["DEVELOPING.md"])
        for page in ("AGENTS.md", "CONTRIBUTING.md"):
            self.assertIn("docs-llm/DEVELOPING.md", (root / page).read_text(encoding="utf-8"))

    def test_each_guide_can_be_read_in_one_go(self):
        """Claude Code cuts a command's output at about 30 KB, and agents carried on with what was left."""
        for name, text in DOCS.items():
            with self.subTest(name):
                self.assertLess(len(text.encode()), 28_000)

    def test_sections_referred_to_by_name_exist(self):
        headings = set(re.findall(r"^#+ (.+)$", "\n".join(DOCS.values()), re.M))
        titles = {h.split(":")[0].strip("` ") for h in headings}
        titles |= {" ".join(b.split()).rstrip(".") for b in re.findall(r"\*\*([^*]+)\*\*", "\n".join(DOCS.values()))}
        texts = {**DOCS, **{t: described(t) for t in TOOLS}}
        for name, text in texts.items():
            for title in re.findall(r'(?:COACH|REVIEW|PRACTICE|SKILL|FILES)\.md`?,\s+"([^"]+)"', text):
                with self.subTest(name, section=title):
                    self.assertIn(" ".join(title.split()), titles)


if __name__ == "__main__":
    unittest.main()
