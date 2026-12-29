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
        Path("data/knowledge").mkdir(parents=True)
        Path("data/knowledge/profile.json").write_text(json.dumps({"accounts": {"lichess": "Me"}}))

    def ok(self, *args):
        code, out, err = run(lessons.main, *args)
        self.assertEqual((code, err), (0, ""))
        return out

    def new(self, title):
        return self.ok("new", "--title", title, "--rule", "Ask first.", "--training", "pin")

    def game(self, gid="abcd1234", date="2026.01.10"):
        folder = Path("data/games") / f"lichess-game-{gid}"
        folder.mkdir(parents=True)
        (folder / "source.pgn").write_text(PGN.format(id=gid, date=date))
        return folder

    def text(self):
        return Path("data/knowledge/lessons.md").read_text(encoding="utf-8")

    def test_the_first_lesson_creates_the_file(self):
        Path("data/knowledge/profile.json").unlink()
        Path("data/knowledge").rmdir()
        self.new("Look first")
        self.assertTrue(self.text().startswith("# Lessons\n\n"))
        self.assertIn("Look first", self.ok("list"))

    def test_without_lessons_the_other_commands_say_how_to_start(self):
        for args in (["list"], ["recount"],
                     ["add", "--lesson", "x", "--game", self.game(), "--at", "2b", "--missed", "--what", "w"]):
            code, _, err = run(lessons.main, *args)
            self.assertEqual(code, 1)
            self.assertIn("lessons.py new", err)
        self.assertFalse(Path("data/knowledge/lessons.md").exists())

    def test_without_an_account_the_user_is_who_played_the_move(self):
        Path("data/knowledge/profile.json").unlink()
        self.new("Look first")
        pgn = self.game() / "source.pgn"
        pgn.write_text(pgn.read_text().replace("Qh5 Nf6", "Qh5 { [%clk 0:09:50] } Nf6"))
        self.ok("add", "--lesson", "look", "--game", pgn.parent, "--at", "2w", "--missed", "--what", "x")
        self.new("Count")
        self.ok("add", "--lesson", "count", "--game", pgn.parent, "--at", "2b", "--missed", "--what", "x")
        self.ok("recount")
        self.assertIn("vs Me](", self.text())
        self.assertIn(", White, rapid | 2. Qh5 | 9:50 left |", self.text())
        self.assertIn(", Black, rapid | 2... Nf6 | ? |", self.text())

    def test_line_breaks_and_bars_do_not_break_the_table(self):
        self.new("Look first")
        self.ok("add", "--lesson", "look", "--game", self.game(), "--at", "2b", "--missed",
                "--what", "Lost e5.\nBetter: 2... Nc6 | d6")
        rows = [r for r in self.text().splitlines() if r.startswith("| 2026")]
        self.assertEqual(len(rows), 1)
        self.assertEqual(lessons.split_row(rows[0])[5], "Lost e5. Better: 2... Nc6 / d6")

    def test_counts_and_not_learned_yet(self):
        self.new("Look first")
        self.new("Another one")
        for gid, date in (("aaaa1111", "2026.01.10"), ("bbbb2222", "2026.01.20")):
            self.ok("add", "--lesson", "look", "--game", self.game(gid, date), "--at", "2b", "--missed", "--what", "w")
        text = self.text()
        self.assertIn("**Missed 2 · Applied 0** · first 2026-01-10 · last 2026-01-20 · gap ~10 days", text)
        self.assertIn("| [Look first](#look-first) | 2 | 0 | 2026-01-20 |", text)
        self.assertLess(text.index("bbbb2222"), text.index("aaaa1111"))  # newest first
        self.assertIn("King's Pawn Game vs Someone](../games/lichess-game-bbbb2222/review/review.md) "
                      "(bbbb2222), Black, rapid", text)
        self.ok("add", "--lesson", "look", "--game", self.game("cccc3333", "2026.02.01"), "--at", "2b",
                "--applied", "--what", "w")
        self.assertIn("| (none) | | | |", self.text())

    def test_the_table_with_its_old_spelling_is_renamed_not_repeated(self):
        self.new("Look first")
        path = Path("data/knowledge/lessons.md")
        path.write_text(self.text().replace("## Not learned yet", "## Not learnt yet"), encoding="utf-8")
        self.ok("recount")
        self.assertEqual(self.text().count("## Not learned yet"), 1)
        self.assertNotIn("learnt", self.text())

    def test_old_opening_lines_are_updated_and_your_own_are_kept(self):
        self.new("Look first")
        now = self.text()
        old = (now.replace("= not learned yet", "= not learnt yet").replace("`references/coach/REVIEW.md`", "`COACH.md`")
               .replace("# Lessons\n", "# Lessons\n\nMy own line about `COACH.md`.\n", 1))
        Path("data/knowledge/lessons.md").write_text(old, encoding="utf-8")
        self.ok("recount")
        self.assertEqual(self.text(), now.replace("# Lessons\n", "# Lessons\n\nMy own line about `COACH.md`.\n", 1))

    def test_recount_changes_nothing_when_nothing_changed(self):
        self.new("Look first")
        self.ok("add", "--lesson", "look", "--game", self.game(), "--at", "2b", "--missed", "--what", "w")
        before = self.text()
        self.ok("recount")
        self.assertEqual(self.text(), before)

    def test_one_row_per_game_unless_replaced(self):
        self.new("Look first")
        args = ["add", "--lesson", "look", "--game", self.game(), "--at", "2b", "--missed", "--what"]
        self.ok(*args, "old text")
        self.assertEqual(run(lessons.main, *args, "new text")[0], 1)
        self.assertIn("old text", self.ok(*args, "new text", "--replace"))
        self.assertNotIn("old text", self.text())


if __name__ == "__main__":
    unittest.main()
