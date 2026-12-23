import json
import unittest
from pathlib import Path

from helpers import TempDirTest, run
import lessons

PGN = """[Event "rated rapid game"]
[Site "https://lichess.org/{id}"]
[UTCDate "{date}"]
[White "Someone"]
[Black "Me"]
[Result "1-0"]
[Opening "King's Pawn Game: Wayward Queen Attack"]
[TimeControl "600+5"]

1. e4 e5 2. Qh5 Nf6 1-0
"""


class Lessons(TempDirTest):
    def setUp(self):
        super().setUp()
        Path("knowledge").mkdir()
        Path("knowledge/profile.json").write_text(json.dumps({"accounts": {"lichess": "Me"}}))

    def ok(self, *args):
        code, out, err = run(lessons.main, *args)
        self.assertEqual((code, err), (0, ""))
        return out

    def new(self, title):
        return self.ok("new", "--title", title, "--rule", "Ask first.", "--training", "pin")

    def game(self, gid="abcd1234", date="2026.01.10"):
        folder = Path("games") / f"lichess-game-{gid}"
        folder.mkdir(parents=True)
        (folder / "source.pgn").write_text(PGN.format(id=gid, date=date))
        return folder

    def text(self):
        return Path("knowledge/lessons.md").read_text(encoding="utf-8")

    def test_the_first_lesson_creates_the_file(self):
        Path("knowledge/profile.json").unlink()
        Path("knowledge").rmdir()
        self.new("Look first")
        self.assertTrue(self.text().startswith("# Lessons\n\n"))
        self.assertIn("Look first", self.ok("list"))

    def test_without_lessons_the_other_commands_say_how_to_start(self):
        for args in (["list"], ["recount"],
                     ["add", "--lesson", "x", "--game", self.game(), "--at", "2b", "--missed", "--what", "w"]):
            code, _, err = run(lessons.main, *args)
            self.assertEqual(code, 1)
            self.assertIn("lessons.py new", err)
        self.assertFalse(Path("knowledge/lessons.md").exists())


if __name__ == "__main__":
    unittest.main()
