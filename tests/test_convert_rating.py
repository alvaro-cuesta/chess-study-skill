"""convert_rating.py, on the skill's own tables: they are part of what it needs to get right."""

import contextlib
import io
import itertools
import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / ".claude/skills/chess-study/scripts"
sys.path[:0] = [str(d) for d in SCRIPTS.iterdir() if d.is_dir()]
import convert_rating  # noqa: E402


def run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = convert_rating.main(list(args))
    return code, out.getvalue(), err.getvalue()


def data(*args: str) -> dict:
    code, out, err = run(*args, "--json")
    assert code == 0, err
    return json.loads(out)


class ConvertRating(unittest.TestCase):
    def test_reads_every_table(self):
        ladder, plays, within, maias = convert_rating.tables()
        self.assertEqual(set(ladder), {*convert_rating.ALL, "from-lichess-puzzle"} - {"maia"})
        for name, points in ladder.items():
            self.assertGreater(len(points), 10, name)
            self.assertEqual([p[1] for p in points], sorted(p[1] for p in points), name)
        for site, clocks in plays.items():
            self.assertEqual(set(clocks), set(plays["lichess"]), f"{site} has every clock, also those measured only on the other")
            for clock, points in clocks.items():
                self.assertGreater(len(points), 12, (site, clock))
                self.assertEqual([p[1] for p in points], sorted({p[1] for p in points}), (site, clock))
                self.assertTrue(all(600 <= maia <= 2600 for _, maia in points))
            self.assertTrue(all(fast < slow for (_, fast), (_, slow) in zip(clocks["1+0"][-10:], clocks["3+0"][-10:])))
        self.assertNotEqual(plays["lichess"]["1+0"], plays["chesscom"]["1+0"])
        self.assertEqual(plays["lichess"]["5+3"], plays["chesscom"]["5+3"])
        names = set(convert_rating.ALL) - {"maia"}
        for margins in within, maias:
            self.assertTrue(all({a, b} <= names and a != b and 50 <= n <= 450 for (a, b), n in margins.items()))
        for site in plays:
            for a, b in itertools.permutations(("bullet", "blitz", "rapid"), 2):
                self.assertIn((f"{site}-{a}", f"{site}-{b}"), maias)

    def test_a_row_gives_its_own_numbers_both_ways(self):
        ladder, plays, *_ = convert_rating.tables()
        for name in set(convert_rating.ALL) - {"maia", "lichess-puzzle"}:
            level, there = ladder[name][len(ladder[name]) // 2]
            elo = dict(plays[name.split("-")[0]]["3+2"])[level]
            self.assertAlmostEqual(data(str(there), "--from", name, "--to", "maia", "--clock", "3+2")["to"]["maia"]["elo"], elo, delta=5)
            self.assertAlmostEqual(data(str(elo), "--from", "maia", "--clock", "3+2", "--to", name)["to"][name]["rating"], there, delta=5)

    def test_from_maia_it_depends_on_the_clock(self):
        fast, slow = (data("1500", "--from", "maia", "--clock", k, "--to", "lichess-blitz")["to"]["lichess-blitz"]["rating"] for k in ("1+0", "3+2"))
        self.assertGreater(fast, slow + 200)
        code, _, err = run("1500", "--from", "maia")
        self.assertEqual(code, 1)
        self.assertIn("--clock", err)
        out = run("1500", "--from", "maia", "--clock", "3+2")[1]
        self.assertIn("plays like", out)
        self.assertIn("who would win", out)

    def test_the_usual_questions(self):
        for clock, elo in ("3+2", 1540), ("1+0", 1080):
            self.assertAlmostEqual(data("1010", "--from", "chesscom-blitz", "--to", "maia", "--clock", clock)["to"]["maia"]["elo"], elo, delta=30)
        got = data("1500", "--from", "Lichess blitz", "--to", "Chess.com blitz")["to"]["chesscom-blitz"]
        self.assertEqual(got, {"rating": 1110, "within": 105})

    def test_everything_without_to(self):
        code, out, _ = run("1500", "--from", "lichess-blitz")
        self.assertEqual(code, 0)
        for said in "Chess.com daily", "Lichess classical", "1+0", "half of the people", "not an official":
            self.assertIn(said, out)
        self.assertNotIn("Lichess blitz:", out)

    def test_several_steps_are_less_sure_than_one(self):
        within = {k: v["within"] for k, v in data("1500", "--from", "lichess-blitz")["to"].items() if k != "maia"}
        self.assertTrue(all(within.values()))
        self.assertGreater(within["chesscom-rapid"], within["lichess-rapid"])

    def test_a_margin_that_was_measured_goes_before_several_steps(self):
        within = convert_rating.tables()[2]
        for (start, to), measured in within.items():
            self.assertEqual(convert_rating.how_far(start, to, within), measured, (start, to))

    def test_each_way_between_the_sites_has_its_own_margin(self):
        for a, b in itertools.product(("bullet", "blitz", "rapid"), repeat=2):
            there, here = (data("1400", "--from", f"{u}-{a}", "--to", f"{v}-{b}")["to"][f"{v}-{b}"]["within"]
                           for u, v in (("lichess", "chesscom"), ("chesscom", "lichess")))
            self.assertGreaterEqual(there, here, (a, b))
            self.assertTrue(a != b or there > here, "Chess.com's ratings are more spread out")
        self.assertGreater(data("1500", "--from", "lichess-classical", "--to", "chesscom-rapid")["to"]["chesscom-rapid"]["within"], 85)

    def test_maia_from_another_speed_says_how_far_people_are(self):
        ask = "1500", "--from", "lichess-blitz", "--to", "maia"
        for clock, within in ("3+2", None), ("4+0", None), ("1+0", 85), ("10+5", 80):
            self.assertEqual(data(*ask, "--clock", clock)["to"]["maia"]["within"], within, clock)
        same, other = (run(*ask, "--clock", k)[1] for k in ("3+2", "1+0"))
        self.assertIn("give or take 50 to 100", same)
        self.assertNotIn("half of the people", same)
        self.assertIn("half of the people are within 85 points", other)
        self.assertIn("rating in the speed that Maia will play", other)
        self.assertNotIn("give or take", other)
        # 10+0 is rapid on both sites, and 5+5 only on Lichess
        self.assertIsNone(data("1500", "--from", "chesscom-blitz", "--to", "maia", "--clock", "5+5")["to"]["maia"]["within"])
        self.assertTrue(data(*ask, "--clock", "5+5")["to"]["maia"]["within"])
        everything = data(*ask)["to"]["maia"]["within"]
        self.assertEqual((everything["3+0"], everything["1+0"]), (None, 85))
        self.assertGreater(everything["daily"], 100)
        out = run(*ask)[1]
        self.assertRegex(out, r"--elo \d+: 3\+0, give or take 50 to 100")
        self.assertRegex(out, r"--elo \d+: 1\+0, half of the people within 85")

    def test_maia_from_another_speed_says_which_way_it_misses_at_both_ends(self):
        def maia(rating, start, clock):
            got = data(rating, "--from", start, "--to", "maia", "--clock", clock)["to"]["maia"]
            return got.get("usually"), got.get("usually_by")
        for rating, start, clock, usual in (("1000", "lichess-rapid", "1+0", ("more", 165)), ("2350", "lichess-rapid", "1+0", ("less", 110)),
                                            ("800", "lichess-bullet", "3+2", ("more", 100)), ("700", "chesscom-bullet", "10+0", ("less", 135)),
                                            ("700", "chesscom-rapid", "2+1", ("more", 80)), ("600", "chesscom-blitz", "15+10", ("less", 50))):
            self.assertEqual(maia(rating, start, clock), usual, (rating, start, clock))
        for rating, start, clock in (("1000", "lichess-rapid", "10+0"), ("1600", "lichess-rapid", "1+0"), ("1000", "lichess-rapid", "30+0"), ("1000", "lichess-rapid", "daily"),
                                     ("700", "lichess-classical", "10+0"), ("500", "chesscom-daily", "10+0"), ("900", "lichess-puzzle", "3+2")):
            self.assertEqual(maia(rating, start, clock), (None, None), (rating, start, clock))
        out = run("1000", "--from", "lichess-rapid", "--to", "maia", "--clock", "1+0")[1]
        self.assertIn("within 115 points (usually about 165 more)", out)
        self.assertIn("lean that way", out)
        out = run("1000", "--from", "lichess-rapid", "--to", "maia")[1]
        self.assertRegex(out, r"1\+0, half of the people within 115 \(usually about 165 more\)")
        self.assertRegex(out, r"10\+0, give or take 50 to 100\n")
        self.assertNotIn("lean that way", run("1600", "--from", "lichess-rapid", "--to", "maia")[1])

    def test_maias_misses_are_known_wherever_the_tool_warns(self):
        found = {(a, b.split("-")[1], side) for a, b in itertools.permutations(convert_rating.ALL, 2) if a.split("-")[0] == b.split("-")[0]
                 and {a.split("-")[-1], b.split("-")[-1]} <= {"bullet", "blitz", "rapid"}
                 for level in range(600, 2401, 50) if (side := convert_rating.usually(a, b, level))}
        # Only for who has under 400 in blitz there, where there are no games and the number is a rough guess anyway
        found.remove(("chesscom-blitz", "bullet", "more"))
        self.assertEqual(found, set(convert_rating.MAIA_MISSES))

    def test_daily_from_a_lichess_rating_is_too_high(self):
        for speed in "bullet", "blitz", "rapid":
            self.assertEqual(data("1500", "--from", f"lichess-{speed}", "--to", "chesscom-daily")["to"]["chesscom-daily"]["usually"], "less")
            self.assertEqual(data("1300", "--from", "chesscom-daily", "--to", f"lichess-{speed}")["to"][f"lichess-{speed}"]["usually"], "more")
        out = run("1500", "--from", "lichess-blitz")[1]
        self.assertIn("100 to 300 points less", out)
        self.assertNotIn("this high", out)
        out = run("1300", "--from", "chesscom-daily", "--to", "lichess-rapid")[1]
        self.assertIn("200 to 400 points more", out)
        self.assertNotIn("this low", out)
        self.assertNotIn("usually", run("1300", "--from", "chesscom-daily", "--to", "chesscom-rapid")[1])

    def test_between_speeds_it_is_less_sure_on_chesscom(self):
        for a, b in ("bullet", "blitz"), ("blitz", "rapid"), ("bullet", "rapid"):
            lichess, chesscom = (data("1500", "--from", f"{site}-{a}", "--to", f"{site}-{b}")["to"][f"{site}-{b}"]["within"]
                                 for site in ("lichess", "chesscom"))
            self.assertGreater(chesscom, lichess)

    def test_says_which_way_it_misses_at_both_ends(self):
        def usually(rating, start, to):
            return data(rating, "--from", start, "--to", to)["to"][to].get("usually")
        self.assertEqual(usually("800", "lichess-blitz", "lichess-bullet"), "more")
        self.assertEqual(usually("500", "chesscom-rapid", "lichess-blitz"), "more")
        self.assertEqual(usually("550", "chesscom-rapid", "chesscom-bullet"), "more")
        self.assertEqual(usually("700", "lichess-bullet", "lichess-rapid"), "more")
        self.assertEqual(usually("2400", "lichess-rapid", "lichess-bullet"), "less")
        for rating, start, to in (("1500", "lichess-blitz", "lichess-bullet"), ("800", "lichess-blitz", "chesscom-blitz"),
                                  ("800", "lichess-rapid", "lichess-classical"), ("800", "lichess-blitz", "lichess-rapid"), ("2400", "lichess-bullet", "lichess-rapid"), ("2400", "chesscom-rapid", "chesscom-bullet"),
                                  ("930", "lichess-bullet", "chesscom-rapid")):
            self.assertIsNone(usually(rating, start, to), (rating, start, to))
        out = run("800", "--from", "lichess-blitz", "--to", "lichess-bullet")[1]
        self.assertIn("740 (usually more)", out)
        self.assertIn("70 to 130 points more", out)
        self.assertNotIn("usually", run("1500", "--from", "lichess-blitz", "--to", "lichess-bullet")[1])

    def test_rapid_from_a_low_blitz_on_chesscom_is_too_high(self):
        ask = "--from", "chesscom-blitz", "--to"
        for rating in "300", "500", "790":
            self.assertEqual(data(rating, *ask, "chesscom-rapid")["to"]["chesscom-rapid"].get("usually"), "less", rating)
        out = run("500", *ask, "chesscom-rapid")[1]
        self.assertIn("about 50 points less", out)
        self.assertNotIn("this high", out)
        self.assertNotIn("usually", run("850", *ask, "chesscom-rapid")[1])
        self.assertNotIn("usually", run("600", *ask, "lichess-rapid")[1])
        self.assertIn("this high", run("2400", "--from", "lichess-rapid", "--to", "lichess-bullet")[1])

    def test_between_bullet_and_rapid_on_chesscom_it_misses_at_the_bottom(self):
        out = run("950", "--from", "chesscom-bullet", "--to", "chesscom-rapid")[1]
        self.assertIn("(usually less)", out)
        self.assertIn("about 120 points less", out)
        out = run("800", "--from", "chesscom-rapid", "--to", "chesscom-bullet")[1]
        self.assertIn("(usually more)", out)
        self.assertIn("100 to 200 from rapid to bullet", out)
        for rating, start, to in (("1200", "chesscom-bullet", "chesscom-rapid"), ("1200", "chesscom-rapid", "chesscom-bullet"), ("700", "chesscom-bullet", "lichess-bullet"),
                                  ("700", "chesscom-bullet", "chesscom-blitz"), ("700", "chesscom-bullet", "lichess-rapid")):
            self.assertNotIn("usually", run(rating, "--from", start, "--to", to)[1], (rating, start, to))

    def test_under_400_there_are_people_but_no_games(self):
        ask = "300", "--from", "chesscom-blitz", "--to"
        self.assertTrue(data(*ask, "chesscom-rapid")["measured"])
        self.assertFalse(data(*ask, "maia", "--clock", "3+2")["measured"])
        self.assertTrue(data("450", *ask[1:], "maia", "--clock", "3+2")["measured"])

    def test_to_puzzles(self):
        for rating, start in ("1500", "lichess-blitz"), ("1100", "chesscom-blitz"):
            got = data(rating, "--from", start, "--to", "lichess-puzzles")["to"]["lichess-puzzle"]
            self.assertAlmostEqual(got["rating"], 1790, delta=40)
            self.assertGreaterEqual(got["within"], 120)
        # Who is at either end isn't as far from the rest in puzzles as in games
        low, high = (data(r, "--from", "lichess-blitz", "--to", "lichess-puzzle")["to"]["lichess-puzzle"]["rating"] for r in ("900", "2200"))
        self.assertGreater(low, 1350)
        self.assertLess(high, 2350)
        out = run("1500", "--from", "lichess-blitz", "--to", "lichess-puzzle")[1]
        self.assertIn("50 puzzles or more", out)
        self.assertIn("  Lichess puzzles: ", out)
        self.assertNotIn("usually", out)
        self.assertNotIn("puzzles or more", run("1500", "--from", "lichess-blitz", "--to", "lichess-rapid")[1])

    def test_from_puzzles_is_not_the_same_way_back(self):
        def blitz(rating):
            return data(rating, "--from", "lichess-puzzle", "--to", "lichess-blitz")["to"]["lichess-blitz"]
        self.assertAlmostEqual(blitz("1800")["rating"], 1560, delta=50)
        self.assertGreater(blitz("1200")["rating"], 900)
        self.assertLess(blitz("2400")["rating"], 2200)
        self.assertGreater(blitz("1800")["within"], data("1500", "--from", "lichess-blitz", "--to", "lichess-puzzle")["to"]["lichess-puzzle"]["within"])
        out = run("1800", "--from", "lichess-puzzle")[1]
        self.assertIn("game rating", out)
        self.assertNotIn("Maia", out)

    def test_rapid_from_a_low_puzzle_rating_is_too_high(self):
        out = run("1200", "--from", "lichess-puzzle")[1]
        for speed, side in ("rapid", True), ("classical", True), ("blitz", False), ("bullet", False):
            line = next(x for x in out.splitlines() if x.startswith(f"  Lichess {speed}"))
            self.assertEqual("(usually less)" in line, side, line)
        self.assertIn("130 to 230 points less", out)
        self.assertNotIn("this high", out)
        self.assertNotIn("about 50 points", run("900", "--from", "lichess-puzzle")[1])
        self.assertNotIn("usually", run("1700", "--from", "lichess-puzzle")[1])

    def test_maia_from_puzzles_only_if_asked_for(self):
        code, out, _ = run("1800", "--from", "lichess-puzzle", "--to", "maia", "--clock", "3+2")
        self.assertEqual(code, 0)
        self.assertIn("--elo", out)
        self.assertIn("game rating", out)
        self.assertNotIn("give or take 50 to 100", out)

    def test_a_clock_that_was_not_measured(self):
        for clock, like in ("3+1", "between 3+0 and 3+2"), ("4+0", "between 3+0 and 5+0"), ("45+45", "as in 30+20"), ("60+0", "as in 30+0"), ("1+1", "as in "):
            code, out, _ = run("1500", "--from", "lichess-blitz", "--to", "maia", "--clock", clock)
            self.assertEqual(code, 0)
            self.assertIn(f"not measured: {like}", out)
        for rating, start in ("1000", "lichess-rapid"), ("1500", "chesscom-blitz"):
            low, got, high = (data(rating, "--from", start, "--to", "maia", "--clock", k)["to"]["maia"]["elo"] for k in ("3+0", "3+1", "3+2"))
            self.assertTrue(low < got < high, (low, got, high))

    def test_the_lowest_rows(self):
        for rating, name in ("620", "lichess-blitz"), ("760", "lichess-rapid"), ("560", "lichess-bullet"):
            self.assertTrue(data(rating, "--from", name, "--to", "maia", "--clock", "3+2")["measured"], name)

    def test_a_clock_with_few_games_that_low_is_a_rough_guess(self):
        for clock, measured in ("2+1", False), ("3+0", True):
            self.assertEqual(data("650", "--from", "lichess-blitz", "--to", "maia", "--clock", clock)["measured"], measured, clock)

    def test_the_list_of_clocks_marks_the_rough_guesses(self):
        ask = "650", "--from", "lichess-blitz", "--to", "maia"
        self.assertEqual(data(*ask)["to"]["maia"]["guesses"], ["1+0", "2+1"])
        out = run(*ask)[1]
        self.assertIn("2+1 (rough guess)", out)
        self.assertNotIn("3+0 (rough guess)", out)
        self.assertIn("few games or none", out)
        self.assertNotIn("rough guess", run("1500", *ask[1:])[1])

    def test_outside_what_was_measured(self):
        low, high = (data(r, "--from", "lichess-blitz", "--to", "maia", "--clock", "1+0") for r in ("150", "3400"))
        self.assertFalse(low["measured"] or high["measured"])
        self.assertEqual(low["to"]["maia"]["elo"], 600)
        self.assertLessEqual(high["to"]["maia"]["elo"], 2600)
        self.assertIn("rough guess", run("150", "--from", "lichess-blitz")[1])
        self.assertIn("Chess.com bullet: under 200", run("700", "--from", "lichess-blitz", "--to", "chesscom-bullet")[1])

    def test_says_how_to_use_the_number(self):
        ask = "--from", "lichess-blitz", "--to", "maia", "--clock"
        self.assertIn("at random", run("1500", *ask, "3+2")[1])
        self.assertIn("likeliest move is closer", run("1500", *ask, "daily")[1])
        self.assertNotIn("23m", run("1500", *ask, "3+2")[1])
        self.assertIn("23m", run("2200", *ask, "3+2")[1])

    def test_explains_a_wrong_request(self):
        self.assertIn("3+2", run("1500", "--from", "lichess-blitz", "--to", "maia", "--clock", "blitz")[2])
        self.assertIn("--to maia", run("1500", "--from", "lichess-blitz", "--to", "chesscom-blitz", "--clock", "3+2")[2])
        self.assertIn("between 100", run("15", "--from", "lichess-blitz")[2])
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            convert_rating.main(["1500", "--from", "fide"])
        self.assertIn("chesscom-blitz", err.getvalue())


if __name__ == "__main__":
    unittest.main()
