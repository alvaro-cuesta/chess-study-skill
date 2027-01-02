"""convert_rating.py, on the skill's own tables: they are part of what it needs to get right."""

import contextlib
import csv
import io
import itertools
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / ".claude/skills/chess-study/scripts"
sys.path[:0] = [str(d) for d in SCRIPTS.iterdir() if d.is_dir()]
import convert_rating  # noqa: E402

PLACES = [n for n in convert_rating.ALL if n != "maia"]


def rating(r: int, start: str, to: str, clock: str | None = None) -> int:
    """Only the number, without its limits."""
    return convert_rating.guess(r, start, to, clock)["number"]


def run(*args) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = convert_rating.main([str(a) for a in args])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def data(*args) -> dict:
    code, out, err = run(*args, "--json")
    assert code == 0, err
    return json.loads(out)


def asking(*have) -> list[str]:
    return [x for h in have for x in ("--from", h)]


def one(rating, start, to, clock=None) -> dict:
    """The answer from a single rating."""
    return data(rating, "--from", start, "--to", to, *(("--clock", clock) if clock else ()))["to"][to]


def maia(clock, *have) -> dict:
    """Maia's number from several ratings, each with how settled it is."""
    return data(*asking(*have), "--to", "maia", "--clock", clock)["to"]["maia"]


class Tables(unittest.TestCase):
    def test_maias_numbers_are_in_the_same_table_with_a_name_of_their_own(self):
        with open(convert_rating.TABLES / "ratings.csv", encoding="utf-8", newline="") as f:
            names = next(csv.reader(f))
        maias = [n for n in names if n.startswith("maia-")]
        self.assertEqual(names[-len(maias):], maias, "after the ratings")
        self.assertLessEqual({"maia-lichess-3+2", "maia-chesscom-1+0", "maia-chesscom-daily"}, set(maias))
        self.assertFalse([n for n in names if "+" in n and n not in maias])

    def test_reads_every_table(self):
        ladder, plays, within, maias, more, heights, borrowed = convert_rating.tables()
        self.assertEqual(set(ladder), {*PLACES, "from-lichess-puzzle", "from-chesscom-daily"})
        for name, points in ladder.items():
            self.assertGreater(len(points), 10, name)
            self.assertEqual([p[1] for p in points], sorted(p[1] for p in points), name)
        for site, clocks in plays.items():
            self.assertEqual(set(clocks), set(plays["lichess"]), f"{site} has every clock, also those measured only on the other")
            for clock, points in clocks.items():
                self.assertGreater(len(points), 12, (site, clock))
                self.assertEqual([p[1] for p in points], sorted({p[1] for p in points}), (site, clock))
                self.assertTrue(all(600 <= number <= 2600 for _, number in points))
            self.assertTrue(all(fast < slow for (_, fast), (_, slow) in zip(clocks["1+0"][-10:], clocks["3+0"][-10:])))
        self.assertNotEqual(plays["lichess"]["1+0"], plays["chesscom"]["1+0"])
        self.assertEqual(borrowed, {("lichess", "daily"), *(("chesscom", c) for c in ("5+3", "25+0", "30+0", "20+10", "30+20"))})
        for margins in within, maias:
            self.assertTrue(all({a, b} <= set(PLACES) and a != b and 50 <= n <= 450 for (a, b), n in margins.items()))
        for site in plays:
            for a, b in itertools.permutations(("bullet", "blitz", "rapid"), 2):
                # In bullet there, Maia's number from blitz is as sure as from bullet, or more
                self.assertEqual((f"{site}-{a}", f"{site}-{b}") in maias, (site, a, b) != ("lichess", "blitz", "bullet"))
        for (start, to), points in more.items():
            self.assertIn(start, PLACES)
            self.assertTrue(to in PLACES or to in ("maia-1+0", "maia-2+1"), to)
            self.assertNotIn("chesscom-daily", (start, to), "it depends on how much of it they play")
            self.assertGreater(max(abs(by) for _, by in points), 20, (start, to))
            self.assertEqual([at for at, _ in points], sorted({at for at, _ in points}), (start, to))
            self.assertTrue(all(abs(by) <= 320 for _, by in points))

        for pair, points in heights.items():
            self.assertIn(pair, within, "also the one for everybody")
            self.assertEqual([at for at, _ in points], sorted({at for at, _ in points}), pair)
            self.assertTrue(all(50 <= n <= 300 for _, n in points), pair)
            self.assertTrue(min(n for _, n in points) <= within[pair] <= max(n for _, n in points), pair)

    def test_a_clock_of_the_other_site_is_moved_by_what_they_differ(self):
        _, plays, *_ = convert_rating.tables()
        here, there = ({c: dict(points) for c, points in plays[site].items()} for site in ("chesscom", "lichess"))
        for clock, near in ("5+3", ("3+0", "3+2", "5+0")), ("30+0", ("10+0", "10+5", "15+10")):
            for level in 1200, 1500, 1900:
                by = sum(here[c][level] - there[c][level] for c in near) / len(near)
                self.assertAlmostEqual(here[clock][level], there[clock][level] + by, delta=1, msg=(clock, level))
        self.assertEqual(plays["lichess"]["daily"], plays["chesscom"]["daily"], "nothing to compare it with")
        # So 5+3 isn't far above 3+2 and 5+0 from there either
        three, five, more = (one(850, "chesscom-blitz", "maia", c)["elo"] for c in ("3+2", "5+0", "5+3"))
        self.assertLess(more, max(three, five) + 110)
        self.assertFalse(one(850, "chesscom-blitz", "maia", "5+3")["measured"])
        self.assertTrue(one(850, "lichess-blitz", "maia", "5+3")["measured"])

    def test_a_row_gives_its_own_numbers_both_ways(self):
        ladder, plays, *_ = convert_rating.tables()
        for name in sorted(set(PLACES) - {"lichess-puzzle"}):
            level, there = ladder[name][len(ladder[name]) // 2]
            clock = {"bullet": "1+0", "blitz": "3+2", "rapid": "10+0", "classical": "30+0", "daily": "daily"}[name.split("-")[1]]
            elo = dict(plays[name.split("-")[0]][clock])[level]
            self.assertAlmostEqual(one(there, name, "maia", clock)["elo"], elo, delta=5, msg=name)
            self.assertAlmostEqual(one(elo, "maia", name, clock)["rating"], there, delta=5, msg=name)

    def test_a_higher_rating_never_gets_a_lower_answer(self):
        clocks = [*convert_rating.tables()[1]["lichess"], "2+0", "1+1", "3+1", "7+1", "7+0", "5+5", "20+0"]
        for start, to in itertools.permutations(convert_rating.ALL, 2):
            if start == "maia":
                continue
            for clock in clocks if to == "maia" else [None]:
                got = [round(rating(r, start, to, clock), 6) for r in range(100, 3501, 50)]
                self.assertEqual(got, sorted(got), (start, to, clock))


class OneRating(unittest.TestCase):
    def test_the_usual_questions(self):
        for clock, elo in ("3+2", 1540), ("1+0", 1220):
            self.assertAlmostEqual(one(1010, "chesscom-blitz", "maia", clock)["elo"], elo, delta=30)
        got = one(1500, "Lichess blitz".lower().replace(" ", "-"), "chesscom-blitz")
        self.assertEqual((got["rating"], got["used"]), (1110, ["lichess-blitz"]))
        self.assertAlmostEqual(got["within"], 105, delta=15)
        self.assertEqual(data(1500, "--from", "Lichess blitz", "--to", "Chess.com blitz")["to"]["chesscom-blitz"], got)

    def test_both_ways_to_write_it_give_the_same(self):
        for start, rating in ("lichess-blitz", 900), ("chesscom-rapid", 1500), ("lichess-puzzle", 1300):
            self.assertEqual(run(rating, "--from", start), run("--from", f"{start}={rating}"))

    def test_everything_without_to(self):
        code, out, _ = run(1500, "--from", "lichess-blitz")
        self.assertEqual(code, 0)
        for said in "Chess.com daily", "Lichess classical", "1+0", "half of the people", "not an official":
            self.assertIn(said, out)
        self.assertNotIn("Lichess blitz:", out)
        self.assertIn("simply better", out)
        self.assertNotIn("simply better", run(1500, "--from", "lichess-blitz", "--to", "lichess-puzzle")[1])
        order = re.findall(r"^    (\S+?)[,:]", out, re.M)
        self.assertEqual(order, sorted(order, key=lambda c: convert_rating.seconds(c) if c != "daily" else 1e9), "by time control")

    def test_says_between_which_numbers_half_of_the_people_are(self):
        by = one(1500, "lichess-blitz", "chesscom-blitz")["within"]
        low, high = (convert_rating.tens(1110 + x) for x in (-by, by))
        self.assertIn(f"Chess.com blitz: 1110 (half of the people like this are between {low} and {high})", run(1500, "--from", "lichess-blitz", "--to", "chesscom-blitz")[1])
        out = run(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", "10+5")[1]
        # What was measured is between ratings (80), and the Maia of the average person is off by 50 to 100 too
        elo = one(1500, "lichess-blitz", "maia", "10+5")["elo"]
        self.assertIn(f"--elo {elo} (half of the people like this need between {elo - 110} and {elo + 110})", out)
        self.assertNotIn("half", run(700, "--from", "lichess-blitz", "--to", "chesscom-bullet")[1])
        self.assertIn("between 600 and", run(480, "--from", "lichess-blitz", "--to", "maia", "--clock", "10+0")[1])
        self.assertIn("and 3200)", run("--from", "lichess-blitz=2990:400", "--to", "lichess-blitz")[1])

    def test_several_steps_are_less_sure_than_one(self):
        within = {k: v["within"] for k, v in data(1500, "--from", "lichess-blitz")["to"].items() if k != "maia"}
        self.assertTrue(all(within.values()))
        self.assertGreater(within["chesscom-rapid"], within["lichess-rapid"])

    def test_a_margin_that_was_measured_goes_before_several_steps(self):
        for (start, to), measured in convert_rating.tables().within.items():
            self.assertEqual(convert_rating.how_far(start, to), measured, (start, to))

    def test_several_steps_add_up_as_independent_errors(self):
        within = convert_rating.tables().within
        self.assertNotIn(("lichess-classical", "chesscom-rapid"), within)
        steps = [math.hypot(a, b) for (start, m), a in within.items() if start == "lichess-classical" for (n, to), b in within.items() if (n, to) == (m, "chesscom-rapid")]
        self.assertAlmostEqual(convert_rating.how_far("lichess-classical", "chesscom-rapid"), min(steps), delta=3)

    def test_how_far_it_can_be_depends_on_the_rating(self):
        heights = convert_rating.tables().heights
        for start, to in ("chesscom-rapid", "chesscom-blitz"), ("chesscom-rapid", "chesscom-bullet"), ("chesscom-blitz", "chesscom-bullet"):
            self.assertIn((start, to), heights)
            low, middle = (one(r, start, to)["within"] for r in (450, 1600))
            self.assertGreater(middle, low + 20, (start, to))
        points = heights["chesscom-rapid", "chesscom-blitz"]
        for at, n in (points[0][0] - 50, points[0][1]), (points[-1][0] + 300, points[-1][1]):
            self.assertAlmostEqual(convert_rating.how_far("chesscom-rapid", "chesscom-blitz", at), n, delta=3, msg="beyond the last one, the same")

    def test_each_way_between_the_sites_has_its_own_margin(self):
        for a, b in itertools.product(("bullet", "blitz", "rapid"), repeat=2):
            there, here = (one(1400, f"{u}-{a}", f"{v}-{b}")["within"] for u, v in (("lichess", "chesscom"), ("chesscom", "lichess")))
            self.assertTrue(a != b or there > here, "Chess.com's ratings are more spread out")
        self.assertGreater(one(1500, "lichess-classical", "chesscom-rapid")["within"], 85)

    def test_daily_is_not_surer_from_lichess_than_from_chesscom_itself(self):
        for speed in "bullet", "blitz", "rapid":
            for a, b in ("{}-" + speed, "chesscom-daily"), ("chesscom-daily", "{}-" + speed):
                lichess, there = (one(1400, a.format(site), b.format(site))["within"] for site in ("lichess", "chesscom"))
                self.assertGreaterEqual(lichess, there, (a, b))

    def test_between_speeds_it_is_less_sure_on_chesscom(self):
        for a, b in ("bullet", "blitz"), ("blitz", "rapid"), ("bullet", "rapid"):
            lichess, chesscom = (one(1500, f"{site}-{a}", f"{site}-{b}")["within"] for site in ("lichess", "chesscom"))
            self.assertGreater(chesscom, lichess)

    def test_from_maia_it_depends_on_the_clock(self):
        fast, slow = (one(1500, "maia", "lichess-blitz", k)["rating"] for k in ("1+0", "3+2"))
        self.assertGreater(fast, slow + 200)
        out = run(1500, "--from", "maia", "--clock", "3+2")[1]
        self.assertIn("plays like somebody at 3+2", out)
        self.assertIn("who would win", out)
        self.assertNotIn("would play", out)
        # As sure as Maia's number for the average person, and less for the other speeds
        got = data(1500, "--from", "maia", "--clock", "3+2")["to"]
        self.assertEqual([n for n, x in got.items() if x["within"] is None], ["lichess-blitz", "chesscom-blitz"])
        self.assertEqual(got["lichess-rapid"]["within"], round(math.hypot(convert_rating.how_far("lichess-blitz", "lichess-rapid", got["lichess-blitz"]["rating"]), 75) / 5) * 5)
        self.assertRegex(out, r"Lichess blitz: \d+, give or take 50 to 100\n")
        self.assertIn("average person that it plays like", out)
        self.assertNotIn("simply better", out)
        for args, said in (((1500,), "--clock"), ((1500, "--clock", "3+2", "--to", "maia"), "itself"), ((590, "--clock", "3+2"), "600 to 2600"), ((2610, "--clock", "3+2"), "600 to 2600")):
            code, _, err = run(args[0], "--from", "maia", *args[1:])
            self.assertEqual(code, 1)
            self.assertIn(said, err)

    def test_from_maia_to_another_speed_is_the_same_as_from_the_rating_that_it_plays_like(self):
        """Also with what is corrected, which was missing: 1900 in daily was 1810 in blitz, and a daily rating like that one 1520."""
        for site, clock, speed, others in (("chesscom", "daily", "daily", ("bullet", "blitz", "rapid")), ("lichess", "3+2", "blitz", ("bullet", "rapid", "classical", "puzzle")),
                                           ("lichess", "10+0", "rapid", ("bullet", "blitz", "puzzle")), ("chesscom", "10+0", "rapid", ("bullet", "blitz", "daily"))):
            for elo in 800, 1300, 1900, 2400:
                there = rating(elo, "maia", f"{site}-{speed}", clock)
                for other in others:
                    if 100 <= there <= 3000:
                        self.assertAlmostEqual(rating(elo, "maia", f"{site}-{other}", clock), rating(there, f"{site}-{speed}", f"{site}-{other}"), delta=0.01, msg=(site, clock, elo, other))
        # In bullet, people's moves follow Lichess blitz as well as bullet, and the number from blitz isn't corrected
        for clock in "1+0", "2+1":
            got = one(1500, "maia", "lichess-blitz", clock)
            self.assertAlmostEqual(one(got["rating"], "lichess-blitz", "maia", clock)["elo"], 1500, delta=10)
            self.assertIsNone(got["within"])
        out = run(1900, "--from", "maia", "--clock", "daily", "--to", "chesscom-blitz")[1]
        self.assertIn("says little about anything else", out)
        self.assertNotIn("Ask for another rating", out, "what was given is Maia's number")
        # 5+3 wasn't measured there, so what comes after it isn't surer
        self.assertEqual([one(1500, "maia", "chesscom-rapid", k)["measured"] for k in ("5+3", "3+2")], [False, True])
        self.assertNotIn("daily", run(1900, "--from", "maia", "--clock", "daily", "--to", "chesscom-daily")[1].split("\n\n")[1])

    def test_maia_from_another_speed_says_how_far_people_are(self):
        ask = 1500, "lichess-blitz", "maia"
        for clock, within in ("3+2", None), ("4+0", None), ("1+0", None), ("2+1", None), ("10+5", 110):
            self.assertEqual(one(*ask, clock)["within"], within, clock)
        same, other = (run(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", k)[1] for k in ("3+2", "10+5"))
        self.assertIn("give or take 50 to 100", same)
        self.assertIn("for the average person with that rating", same)
        self.assertNotIn("half of the people", same)
        self.assertNotIn("surer start", same)
        self.assertIn("surer start", other)
        self.assertNotIn("ive or take", other)
        # 5+5 is rapid on Lichess, and blitz on Chess.com
        self.assertIsNone(one(1500, "chesscom-blitz", "maia", "5+5")["within"])
        self.assertTrue(one(*ask, "5+5")["within"])
        # On Lichess, 25+0 is already classical
        self.assertEqual([one(1500, "lichess-rapid", "maia", k)["within"] for k in ("20+0", "25+0")], [None, 120])
        everything = data(1500, "--from", "lichess-blitz")["to"]["maia"]["by_clock"]
        self.assertEqual((everything["3+0"]["within"], everything["10+0"]["within"]), (None, 110))
        self.assertGreater(everything["daily"]["within"], 100)

    def test_two_one_is_not_above_three_two_on_lichess_from_the_middle_up(self):
        for rating in 1400, 1600, 1900:
            self.assertLessEqual(one(rating, "lichess-blitz", "maia", "2+1")["elo"], one(rating, "lichess-blitz", "maia", "3+2")["elo"], rating)

    def test_daily_is_too_uncertain_for_one_person(self):
        depends = "very unsure for one person"
        for ask in ((1500, "--from", "lichess-blitz"), ("--from", "lichess-blitz=1500:50", "--to", "chesscom-daily")):
            self.assertEqual(run(*ask)[1].count(depends), 1, ask)
        for ask in ((1500, "--from", "lichess-blitz", "--to", "chesscom-blitz"), ("--from", "chesscom-daily=1500:150", "--to", "chesscom-daily")):
            self.assertNotIn(depends, run(*ask)[1], ask)

    def test_daily_says_little_about_the_other_speeds(self):
        # 1700 was 2380 in blitz, and 2200 was 3880, when the column was only read backwards
        for rating, usual in (900, 990), (1500, 1780), (1800, 2170), (2200, 2650):
            self.assertAlmostEqual(one(rating, "chesscom-daily", "chesscom-rapid")["rating"], usual, delta=60)
        little = "says little about anything else"
        for ask in (["--to", "chesscom-blitz"], ["--to", "maia", "--clock", "10+0"], []):
            out = run(1500, "--from", "chesscom-daily", *ask)[1]
            self.assertEqual(out.count(little), 1, ask)
            self.assertIn("Ask for another rating", out)
            self.assertIn("If they have none, start a bit lower", out)
        self.assertNotIn(little, run(1500, "--from", "chesscom-daily", "--to", "maia", "--clock", "daily")[1])
        self.assertNotIn(little, run(1500, "--from", "chesscom-rapid", "--to", "chesscom-daily")[1])
        self.assertGreater(one(1500, "chesscom-daily", "chesscom-rapid")["within"], 200)
        # Maia's number too, except in daily: the one of the rating that they probably have in the speed that it plays
        for clock, speed in ("3+2", "blitz"), ("10+0", "rapid"):
            usual = one(1700, "chesscom-daily", f"chesscom-{speed}")["rating"]
            self.assertAlmostEqual(one(1700, "chesscom-daily", "maia", clock)["elo"], one(usual, f"chesscom-{speed}", "maia", clock)["elo"], delta=10)

    def test_the_clock_is_only_for_maia(self):
        """Asking for both at once gives the same as asking for each."""
        for rating in 1700, 2200:
            every = data(rating, "--from", "chesscom-daily", "--clock", "daily")["to"]
            self.assertEqual(set(every), {*PLACES, "maia"} - {"chesscom-daily"})
            for to, got in every.items():
                self.assertEqual(got, one(rating, "chesscom-daily", to, "daily" if to == "maia" else None), (rating, to))

    def test_daily_suits_also_who_does_not_play_a_lot_of_it(self):
        # Before, the column came only from who was found by their daily games: 1250 and 1310
        for start, rating, usual in ("chesscom-rapid", 1280, 1100), ("lichess-rapid", 1650, 1140):
            self.assertAlmostEqual(one(rating, start, "chesscom-daily")["rating"], usual, delta=30)

    def test_to_puzzles(self):
        for rating, start in (1500, "lichess-blitz"), (1100, "chesscom-blitz"):
            got = one(rating, start, "lichess-puzzle")
            self.assertAlmostEqual(got["rating"], 1790, delta=40)
            self.assertGreaterEqual(got["within"], 120)
        # Who is at either end isn't as far from the rest in puzzles as in games
        self.assertGreater(one(900, "lichess-blitz", "lichess-puzzle")["rating"], 1350)
        self.assertLess(one(2200, "lichess-blitz", "lichess-puzzle")["rating"], 2350)
        out = run(1500, "--from", "lichess-blitz", "--to", "lichess-puzzles")[1]
        for said in "50 puzzles or more", "take 200 less", "  Lichess puzzles: ":
            self.assertIn(said, out)
        self.assertNotIn("puzzles or more", run(1500, "--from", "lichess-blitz", "--to", "lichess-rapid")[1])

    def test_from_puzzles_is_not_the_same_way_back(self):
        blitz = {r: one(r, "lichess-puzzle", "lichess-blitz") for r in (1200, 1800, 2400)}
        self.assertAlmostEqual(blitz[1800]["rating"], 1560, delta=50)
        self.assertGreater(blitz[1200]["rating"], 850)
        self.assertLess(blitz[2400]["rating"], 2200)
        self.assertGreater(blitz[1800]["within"], one(1500, "lichess-blitz", "lichess-puzzle")["within"])
        for have in "lichess-puzzle=1800", "lichess-puzzle=1800:95:900":  # their own, so it isn't about people like them
            out = run("--from", have, "--from", "lichess-rapid=1500:50:900", "--to", "lichess-puzzle", "--to", "lichess-blitz")[1]
            self.assertIn("take 200 less", out)
            self.assertNotIn("puzzles or more", out)
            self.assertNotIn("says little", out, "no other answer starts from it")
        both = run("--from", "lichess-puzzle=1800:50:900", "--from", "lichess-rapid=1500:350:2", "--to", "lichess-classical")[1]
        self.assertIn("surer than their other ratings here", both)
        self.assertNotIn("if they have a bullet", both)
        out = run(1800, "--from", "lichess-puzzle")[1]
        self.assertIn("if they have a bullet, blitz, rapid or classical rating", out)
        self.assertNotIn("Maia", out)

    def test_puzzles_say_little_about_chesscom(self):
        """Few people with both were found."""
        for speed in "bullet", "blitz", "rapid":
            self.assertFalse(one(1800, "lichess-puzzle", f"chesscom-{speed}")["measured"])
        self.assertTrue(one(1800, "lichess-puzzle", "lichess-blitz")["measured"])
        self.assertTrue(one(1000, "chesscom-blitz", "lichess-puzzle")["measured"])

    def test_puzzles_from_every_speed(self):
        # What people with a low or a high rapid had less or more than the table says, which was missing
        for start, r, usual in ("lichess-rapid", 850, 1200), ("lichess-rapid", 2200, 2230), ("lichess-classical", 1800, 1950):
            self.assertAlmostEqual(one(r, start, "lichess-puzzle")["rating"], usual, delta=60, msg=(start, r))

    def test_maia_from_puzzles_only_if_asked_for(self):
        code, out, _ = run(1800, "--from", "lichess-puzzle", "--to", "maia", "--clock", "3+2")
        self.assertEqual(code, 0)
        self.assertIn("--elo", out)
        self.assertIn("if they have a bullet, blitz, rapid or classical rating", out)
        self.assertNotIn("ive or take", out)
        self.assertNotIn("surer start", out)


class Corrections(unittest.TestCase):
    """corrections.csv: where people at both ends usually have more or less than the table says, the number has it in."""

    def test_they_are_in_the_number(self):
        ladder, _, _, _, more, *_ = convert_rating.tables()
        for (start, to), points in more.items():
            if to.startswith("maia"):
                continue
            for at, by in points:
                got, line = convert_rating.guess(at, start, to), [(r, level) for level, r in ladder.get(f"from-{start}", ladder[start])]
                plain = convert_rating.between(ladder[to], convert_rating.between(line, at))
                self.assertAlmostEqual(got["number"], plain + by, msg=(start, to, at))
                self.assertAlmostEqual(got["added"], by, msg=(start, to, at))

    def test_they_fade_towards_the_middle_and_stay_the_same_beyond(self):
        got = [one(r, "lichess-rapid", "lichess-bullet")["added"] for r in (400, 600, 1100, 1600, 1700, 1800, 2200, 2600, 2800)]
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[-1], got[-2])
        self.assertEqual(got[3:6], [0, 0, 0])
        self.assertEqual(got, sorted(got, reverse=True))
        self.assertTrue(got[1] >= 200 and got[-1] <= -100)

    def test_what_people_usually_have(self):
        # What they usually have more than the table says: METHOD.md, "How far off it can be"
        for rating, start, to, by in ((800, "lichess-rapid", "lichess-bullet", 240), (900, "lichess-bullet", "lichess-rapid", 110), (2400, "lichess-rapid", "lichess-bullet", -105),
                                      (900, "lichess-rapid", "chesscom-rapid", 150), (1000, "chesscom-rapid", "lichess-bullet", 240), (700, "chesscom-rapid", "chesscom-bullet", 120),
                                      (850, "lichess-blitz", "chesscom-blitz", 80), (2400, "chesscom-rapid", "chesscom-bullet", -140),
                                      (500, "chesscom-bullet", "chesscom-rapid", -135), (600, "chesscom-blitz", "chesscom-rapid", -80), (1200, "lichess-puzzle", "lichess-rapid", -200),
                                      # On Chess.com also in the middle: the table was made with too many strong ones
                                      (1200, "chesscom-blitz", "chesscom-rapid", -80), (1100, "chesscom-bullet", "chesscom-rapid", -170), (1000, "chesscom-bullet", "chesscom-blitz", -55),
                                      (1800, "chesscom-blitz", "chesscom-bullet", -110), (1800, "chesscom-rapid", "chesscom-bullet", -100),
                                      (900, "lichess-rapid", "lichess-puzzle", -70), (2200, "lichess-rapid", "lichess-puzzle", 70), (1800, "lichess-classical", "lichess-puzzle", 120)):
            self.assertAlmostEqual(one(rating, start, to)["added"], by, delta=30, msg=(rating, start, to))
        for rating, start, to in ((1400, "lichess-blitz", "lichess-bullet"), (1300, "lichess-blitz", "chesscom-blitz"), (500, "chesscom-blitz", "lichess-blitz"), (600, "chesscom-bullet", "lichess-bullet"),
                                  (700, "chesscom-rapid", "lichess-rapid"), (900, "chesscom-rapid", "chesscom-daily"), (1700, "lichess-rapid", "lichess-blitz")):
            self.assertEqual(one(rating, start, to)["added"], 0, (rating, start, to))

    def test_maias_number_is_the_one_of_the_corrected_rating(self):
        for rating, start, there, clock in ((900, "lichess-rapid", "lichess-blitz", "3+2"), (800, "lichess-bullet", "lichess-rapid", "10+0"), (700, "chesscom-bullet", "chesscom-rapid", "10+0"),
                                            (2400, "lichess-rapid", "lichess-blitz", "3+0"), (1200, "lichess-puzzle", "lichess-rapid", "10+5")):
            got, usual = one(rating, start, "maia", clock), one(rating, start, there)
            self.assertNotEqual(got["added"], 0, (start, clock))
            self.assertEqual(got["added"] > 0, usual["added"] > 0)
            self.assertAlmostEqual(got["elo"], one(usual["rating"], there, "maia", clock)["elo"], delta=15, msg=(start, clock))

    def test_maia_in_bullet_goes_by_the_moves(self):
        # Not by the people's bullet ratings: METHOD.md, "Who plays 2+1"
        for rating, start, clock, by in ((1000, "chesscom-blitz", "1+0", 140), (500, "chesscom-blitz", "1+0", 60), (1000, "chesscom-rapid", "1+0", 180), (1000, "chesscom-rapid", "2+1", 60),
                                         (2400, "lichess-rapid", "1+0", 0), (2400, "lichess-rapid", "2+1", -100), (900, "lichess-rapid", "1+0", 0), (800, "lichess-blitz", "1+0", 0),
                                         (800, "lichess-blitz", "2+1", 0), (900, "chesscom-blitz", "2+1", 0), (900, "chesscom-bullet", "1+0", 0), (1600, "chesscom-blitz", "1+0", 0), (1900, "chesscom-rapid", "1+0", 0)):
            self.assertAlmostEqual(one(rating, start, "maia", clock)["added"], by, delta=10, msg=(rating, start, clock))
        # A clock in between has its part
        for clock in "2+0", "1+1":
            self.assertTrue(30 <= one(1000, "chesscom-blitz", "maia", clock)["added"] <= 120, clock)

    def test_what_is_low_in_both_has_half_of_it(self):
        """Each one is for who is only known by that rating."""
        for site in "lichess", "chesscom":
            have = {f"{site}-bullet": 700, f"{site}-rapid": 900 if site == "lichess" else 400}
            for to, clock in ((f"{site}-blitz", None), ("maia", "3+2")):
                got = data(*asking(*(f"{n}={r}" for n, r in have.items())), "--to", to, *(("--clock", clock) if clock else ()))["to"][to]
                each = [convert_rating.guess(r, n, to, clock) for n, r in have.items()]
                plain, full = ([e["number"] - e["added"] * (1 - part) for e in each] for part in (0, 1))
                self.assertGreater(max(e["added"] for e in each), 40)
                number = got.get("rating") or got["elo"]
                self.assertLess(got["added"], max(e["added"] for e in each) / 2 + 5.1)
                self.assertTrue(min(plain) - 5 <= number <= max(full) + 5)
                weights = [convert_rating.guess(r, n, to, clock)["within"] ** -2 for n, r in have.items()]
                halves = sum(w * (e["number"] - e["added"] / 2) for w, e in zip(weights, each)) / sum(weights)
                self.assertAlmostEqual(number, halves, delta=5.1, msg=(site, to))


class Clocks(unittest.TestCase):
    def test_one_that_was_not_measured(self):
        for clock, like in (("3+1", "between 3+0 and 3+2"), ("4+0", "between 3+0 and 5+0"), ("45+45", "as in 30+20"), ("60+0", "as in 30+0"), ("1+1", "between 1+0 and 2+1"), ("1+2", "between 1+0 and 2+1"),
                            ("0+3", "between 1+0 and 2+1"), ("2+0", "between 1+0 and 3+0"), ("0+1", "as in 1+0"), ("4+1", "between 3+2 and 5+3"), ("6+1", "between 3+2 and 5+3"), ("7+1", "between 5+3 and 10+5"), ("2+2", "as in 3+2"), ("03+2", ""), ("3 + 2", ""), ("24+1", "between 15+10 and 20+10")):
            code, out, _ = run(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", clock)
            self.assertEqual(code, 0)
            self.assertIn(f"not measured: {like})" if like else "at 3+2:", out)
        for rating, start in (1000, "lichess-rapid"), (1500, "chesscom-blitz"):
            low, got, high = (one(rating, start, "maia", k)["elo"] for k in ("3+0", "3+1", "3+2"))
            self.assertTrue(low < got < high, (low, got, high))

    def test_one_that_lasts_the_same_as_a_measured_one(self):
        for clock, like in ("1+5", "3+2"), ("3+6", "5+3"), ("8+8", "10+5"), ("12+2", "10+5"), ("5+25", "15+10"), ("10+25", "20+10"):
            got = data(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", clock)
            self.assertEqual((got["clock_used"], got["to"]["maia"]["elo"]), ([like], one(1500, "lichess-blitz", "maia", like)["elo"]), clock)
            self.assertEqual(data(1500, "--from", "maia", "--to", "lichess-blitz", "--clock", clock)["to"], data(1500, "--from", "maia", "--to", "lichess-blitz", "--clock", like)["to"], clock)

    def test_every_one_is_between_the_ones_around_it(self):
        """With what is corrected in it: where a time control counts as another speed, the number doesn't jump."""
        _, plays, *_ = convert_rating.tables()
        for start in PLACES:
            site = start.split("-")[0]
            for clock in "7+1", "7+2", "5+5", "7+0", "8+0", "9+0", "4+0", "6+1", "20+0", "23+1", "24+1", "22+0", "12+3", "2+0", "1+1", "3+1", "45+0":
                clocks = convert_rating.alike(clock, plays[site])
                self.assertAlmostEqual(sum(share for _, share in clocks), 1)
                for r in 500, 800, 1500, 2100, 2500:
                    each = [rating(r, start, "maia", c) for c, _ in clocks]
                    self.assertAlmostEqual(rating(r, start, "maia", clock), sum(x * share for x, (_, share) in zip(each, clocks)), msg=(start, r, clock))
        for start, r, clocks in ("lichess-puzzle", 1500, ("7+1", "7+2", "5+5", "8+3")), ("lichess-rapid", 2100, ("23+1", "24+1", "25+1")):
            got = [rating(r, start, "maia", c) for c in clocks]
            self.assertLess(max(abs(a - b) for a, b in zip(got, got[1:])), 45, (start, got))

    def test_one_in_between_is_closer_to_the_nearest(self):
        fast, slow = (one(1700, "lichess-blitz", "maia", k)["elo"] for k in ("5+0", "10+0"))
        six, nine = (one(1700, "lichess-blitz", "maia", k)["elo"] for k in ("6+0", "9+0"))
        self.assertTrue(fast < six < (fast + slow) / 2 < nine < slow, (fast, six, nine, slow))

    def test_a_little_increment_does_not_make_it_bullet(self):
        for clock in "4+1", "6+1", "7+1":
            self.assertGreaterEqual(one(1500, "lichess-blitz", "maia", clock)["elo"], one(1500, "lichess-blitz", "maia", "3+0")["elo"])

    def test_the_lowest_rows(self):
        for rating, name in (620, "lichess-blitz"), (760, "lichess-rapid"), (560, "lichess-bullet"):
            self.assertTrue(one(rating, name, "maia", "3+2")["measured"], name)

    def test_rough_guesses_are_marked_one_by_one(self):
        every = data(650, "--from", "lichess-blitz", "--to", "maia")["to"]["maia"]["by_clock"]
        self.assertEqual([c for c, got in every.items() if not got["measured"]], ["1+0", "2+1", "daily"])
        for clock, measured in ("2+1", False), ("3+0", True):
            out = run(650, "--from", "lichess-blitz", "--to", "maia", "--clock", clock)[1]
            self.assertEqual("(rough guess)" in out, not measured)
            self.assertEqual("few games or people" in out, not measured)
        every = data(1500, "--from", "lichess-blitz", "--to", "maia")["to"]["maia"]["by_clock"]
        self.assertEqual([c for c, got in every.items() if not got["measured"]], ["daily"], "only measured on the other site")
        self.assertEqual([one(r, "lichess-blitz", "maia", "30+0")["measured"] for r in (2100, 2600)], [True, False])
        self.assertEqual([one(r, "lichess-blitz", "maia", "30+20")["measured"] for r in (2100, 2450)], [True, False], "its rows end before")
        self.assertEqual([one(r, "lichess-rapid", "maia", "30+20")["measured"] for r in (2200, 2300)], [True, False], "and before those of the rating")
        # There are people under 400, but no games
        both = data(390, "--from", "chesscom-blitz", "--to", "chesscom-rapid", "--to", "maia", "--clock", "3+2")["to"]
        self.assertEqual([got["measured"] for got in both.values()], [True, False])
        self.assertTrue(one(400, "chesscom-blitz", "maia", "3+2")["measured"])

    def test_outside_what_was_measured(self):
        for r, start, clock, elo, limit, plays in (150, "lichess-blitz", "1+0", 600, "lowest", "better"), (3400, "lichess-blitz", "30+20", 2600, "highest", "worse"):
            got = one(r, start, "maia", clock)
            self.assertEqual((got["elo"], got["outside"], got["measured"]), (elo, limit, False))
            out = run(r, "--from", start, "--to", "maia", "--clock", clock)[1]
            self.assertIn(f"--elo {elo}, the {limit} that it has: it probably plays {plays} than they do", out)
            for said in "give or take", "ough guess", "half of":
                self.assertNotIn(said, out)
        self.assertNotIn("outside", one(1500, "lichess-blitz", "maia", "3+2"))
        self.assertIn("rough guess", run(250, "--from", "lichess-blitz", "--to", "lichess-rapid")[1])
        self.assertIn("rough guess", run(2700, "--from", "chesscom-blitz", "--to", "lichess-blitz")[1])
        for r, start, to, limit in (700, "lichess-blitz", "chesscom-bullet", "under 200"), (3500, "lichess-blitz", "chesscom-rapid", "over 3000"):
            out = run(r, "--from", start, "--to", to)[1]
            self.assertRegex(out, rf"Chess.com \w+: {limit}\n")
            self.assertNotIn("ough guess", out)
            got = one(r, start, to)
            self.assertEqual((got["rating"], got["outside"]), (None, limit))

    def test_says_how_to_use_the_number(self):
        def said(rating, clock):
            return run(rating, "--from", "lichess-blitz", "--to", "maia", "--clock", clock)[1]
        self.assertIn("after \"would play\"", said(1500, "3+2"))
        self.assertIn("first move of its list is closer", said(1500, "daily"))
        self.assertNotIn("23m", said(1500, "3+2"))
        self.assertIn("23m", said(2200, "3+2"))


class SeveralRatings(unittest.TestCase):
    def test_starts_from_the_rating_that_says_most(self):
        got = data("--from", "lichess-blitz=1500:50", "--from", "lichess-rapid=1700:50", "--to", "chesscom-rapid", "--to", "chesscom-blitz", "--to", "lichess-classical")["to"]
        self.assertEqual([got[n]["used"] for n in ("chesscom-rapid", "chesscom-blitz", "lichess-classical")], [["lichess-rapid"], ["lichess-blitz"], ["lichess-rapid"]])
        self.assertEqual(got["chesscom-blitz"], one(1500, "lichess-blitz", "chesscom-blitz"))

    def test_the_order_does_not_matter(self):
        for have in (["lichess-blitz=1500", "chesscom-rapid=1100"], ["lichess-blitz=1500:60", "chesscom-blitz=900:60", "chesscom-bullet=800:60", "lichess-rapid=1700:120:20", "lichess-puzzle=1900"]):
            found = [data(*asking(*some))["to"] for some in itertools.islice(itertools.permutations(have), 0, None, 7 if len(have) > 2 else 1)]
            for got in found[1:]:
                self.assertEqual(got, found[0])

    def test_a_rating_that_has_not_settled_counts_for_less(self):
        def rapid(blitz_deviation, *more):
            return data("--from", f"lichess-blitz=1500:{blitz_deviation}", *more, "--to", "lichess-rapid")["to"]["lichess-rapid"]
        margins = [rapid(d)["within"] for d in (45, 90, 150, 300)]
        self.assertAlmostEqual(margins[0], 75, delta=10)
        self.assertEqual(margins, sorted(set(margins)))
        for got, measured in zip(margins[1:], (95, 128, 206)):
            self.assertAlmostEqual(got, measured, delta=15)
        bullet = "--from", "lichess-bullet=1500:50"
        self.assertEqual((rapid(50, *bullet)["used"], rapid(300, *bullet)["used"]), (["lichess-blitz"], ["lichess-bullet"]))

    def test_few_games_make_it_less_sure_too(self):
        def rapid(blitz):
            return data("--from", f"lichess-blitz=1500:{blitz}", "--to", "lichess-rapid")["to"]["lichess-rapid"]["within"]
        # Measured among people with a deviation of 65 to 80, and of 150 to 220
        for blitz, measured in ("72:2000", 79), ("72:60", 108), ("185:10", 172), ("185:2000", 107):
            self.assertAlmostEqual(rapid(blitz), measured, delta=20, msg=blitz)
        self.assertGreater(rapid(":20"), rapid(":2000"))
        self.assertIn("Lichess blitz 1500 (deviation 72, 60 games)", run("--from", "lichess-blitz=1500:72:60")[1])

    def test_what_has_settled(self):
        """In the middle of the ones that have and the ones that haven't, as in what was measured."""
        for how, yes in ("89", True), ("90", False), (":30", True), (":29", False), ("50:29", False), ("90:900", False), ("", True):
            out = run("--from", f"lichess-blitz=1500:{how}".rstrip(":"), "--to", "lichess-blitz", "--to", "maia", "--clock", "3+2")[1]
            self.assertEqual("hasn't settled" in out, not yes, how)
            self.assertEqual("give or take 50 to 100" in out, yes, how)
        self.assertNotIn("settled", run("--from", "lichess-puzzle=1500:50:50")[1])
        self.assertIn("hasn't settled (only 49 puzzles)", run("--from", "lichess-puzzle=1500:50:49")[1])
        out = run("--from", "lichess-blitz=1500:300:1")[1]
        self.assertIn("(only 1 game)", out)
        self.assertNotIn("1 games", out)
        # Puzzles aren't games: their number doesn't change how sure it is
        self.assertEqual(*(data("--from", f"lichess-puzzle=1500:50:{n}", "--to", "lichess-blitz")["to"] for n in (60, 6000)))
        self.assertIn("(a deviation of 113)", run("--from", "lichess-blitz=1500:113:500")[1])

    def test_what_to_say_of_one_that_has_not_settled(self):
        for have, said, low in (("lichess-blitz=1500:95:400", "so the range is wider", False), ("lichess-blitz=1500:200:12", "so the range is wider", True), ("lichess-blitz=1500:200:400", "so the range is wider", True), ("lichess-blitz=1500:200:1000", "so the range is wider", False), \
                                ("lichess-blitz=1500:120:12", "so the range is wider", True), ("lichess-blitz=1500::12", "so the range is wider", True), ("lichess-blitz=1500:200", "so the range is wider", True), ("lichess-blitz=1500:150:400", "so the range is wider", False)):
            out = run("--from", have, "--to", "lichess-rapid")[1]
            self.assertIn(said, out)
            self.assertNotIn("counts for less", out)
            self.assertEqual("usually too low" in out, low, have)
        out = run("--from", "lichess-blitz=1500:45:400", "--from", "lichess-classical=1500:200:12", "--to", "lichess-rapid")[1]
        self.assertIn("was left out", out)
        self.assertNotIn("usually too low", out, "it wasn't used")
        # Used together with a better one, also for its own answer
        both = "lichess-bullet=1400:95:400", "lichess-rapid=1500:50:900"
        self.assertIn("so it counts for less", run(*asking(*both), "--to", "lichess-blitz")[1])
        self.assertIn("so it counts for less", run(*asking(*both), "--to", "lichess-bullet")[1])
        self.assertIn("so the range is wider", run(*asking(both[0]), "--to", "lichess-bullet")[1])

    def test_few_puzzles_do_not_make_the_range_wider(self):
        few = run("--from", "lichess-puzzle=1500:50:20", "--to", "lichess-blitz")[1]
        self.assertIn("(only 20 puzzles), so it may say less about them than usual", few)
        self.assertEqual(*(data("--from", f"lichess-puzzle=1500:50:{n}", "--to", "lichess-blitz")["to"] for n in (20, 900)))
        self.assertIn("so the range is wider", run("--from", "lichess-puzzle=1500:120:900", "--to", "lichess-blitz")[1])

    def test_few_games_are_not_believed_when_others_say_more(self):
        have = asking("lichess-blitz=1700::12", "lichess-rapid=1500::900")
        got = data(*have, "--to", "lichess-blitz", "--to", "maia", "--clock", "3+2")
        self.assertEqual(got["to"]["lichess-blitz"]["used"], ["lichess-rapid"])
        self.assertEqual(got["to"]["maia"]["used"], ["lichess-rapid"])
        self.assertLess(got["to"]["lichess-blitz"]["rating"], 1400)
        self.assertIn("Lichess blitz 1700 hasn't settled (only 12 games), so it was left out", " ".join(got["notes"]))

    def test_an_unsettled_rating_is_never_surer_than_a_settled_one(self):
        margins = [maia("3+2", f"lichess-blitz=1500:{d}:{g}")["within"] for d, g in ((80, 300), (95, 300), (150, 20), (300, 3))]
        self.assertIsNone(margins[0])
        self.assertGreater(margins[1], 75)
        self.assertEqual(margins[1:], sorted(set(margins[1:])))
        self.assertGreater(margins[3], 200)

    def test_blitz_is_guessed_from_bullet_and_rapid_together(self):
        for site in "lichess", "chesscom":
            have = f"{site}-bullet=1400", f"{site}-rapid=1500"
            got = data(*asking(*have), "--to", f"{site}-blitz")["to"][f"{site}-blitz"]
            self.assertEqual(got["used"], [f"{site}-bullet", f"{site}-rapid"])
            each = [one(r, f"{site}-{s}", f"{site}-blitz") for r, s in ((1400, "bullet"), (1500, "rapid"))]
            # Nearly as if their errors had nothing in common
            alone = 1 / math.sqrt(sum(x["within"] ** -2 for x in each))
            self.assertAlmostEqual(got["within"], 1.06 * alone, delta=2.6)
            self.assertLess(got["within"], min(x["within"] for x in each) - 10)
            each = [x["rating"] for x in each]
            self.assertTrue(min(each) <= got["rating"] <= max(each))
            self.assertEqual(maia("3+2", *have)["used"], [f"{site}-bullet", f"{site}-rapid"])
        # Bullet and rapid are at both ends, and averaging made them worse
        self.assertEqual(data("--from", "lichess-blitz=1500", "--from", "lichess-rapid=1600", "--to", "lichess-bullet")["to"]["lichess-bullet"]["used"], ["lichess-blitz"])

    def test_a_junk_rating_hardly_moves_the_average(self):
        alone = one(1500, "lichess-rapid", "lichess-blitz")
        got = data("--from", "lichess-rapid=1500:50:900", "--from", "lichess-bullet=2400:350:2", "--to", "lichess-blitz")["to"]["lichess-blitz"]
        self.assertLess(abs(got["rating"] - alone["rating"]), 130)
        # And what the other one is corrected by isn't lost
        low = data("--from", "lichess-rapid=700:50:900", "--from", "lichess-bullet=900:350:5", "--to", "maia", "--clock", "3+2")
        self.assertGreater(low["to"]["maia"]["added"], 40)

    def test_one_that_gives_very_little_still_counts(self):
        low, more = (data(*asking(f"chesscom-bullet={r}", "chesscom-rapid=900"), "--to", "chesscom-blitz")["to"]["chesscom-blitz"] for r in (150, 170))
        self.assertEqual(low["used"], ["chesscom-bullet", "chesscom-rapid"])
        self.assertFalse(low["measured"], "one of the two is under what was measured")
        self.assertTrue(0 <= more["rating"] - low["rating"] <= 20, (low, more))

    def test_what_they_have_is_only_guessed_if_it_has_not_settled(self):
        have = asking("lichess-blitz=1517:48", "lichess-classical=1704:424", "lichess-bullet=1396:113")
        got = data(*have)["to"]
        self.assertNotIn("lichess-blitz", got)
        self.assertEqual(got["lichess-classical"]["used"], ["lichess-blitz"])
        self.assertEqual((got["lichess-bullet"]["used"], got["lichess-bullet"]["rating"]), (["lichess-bullet", "lichess-blitz"], 1410))
        self.assertGreater(got["lichess-bullet"]["within"], 50)
        alone = data(*asking("lichess-bullet=1396:113"), "--to", "lichess-bullet")["to"]["lichess-bullet"]
        self.assertEqual((alone["used"], alone["rating"]), (["lichess-bullet"], 1396))
        out = run(*have)[1]
        self.assertIn("Lichess bullet 1396 (deviation 113)", out)
        self.assertIn("from Lichess blitz", out)
        self.assertIn("from Lichess bullet and Lichess blitz", out)
        self.assertIn("Lichess bullet 1396 hasn't settled (a deviation of 113), so it counts for less", out)
        self.assertIn("Lichess classical 1704 hasn't settled (a deviation of 424), so it was left out", out)

    def test_their_own_rating_has_no_limits(self):
        """Few people were found under 200 and over 3000, but what they have isn't an estimate."""
        for name, r in ("chesscom-bullet", 150), ("lichess-blitz", 3120):
            have = f"{name}={r}:45:500"
            got = data("--from", have, "--to", name)["to"][name]
            self.assertEqual((got["rating"], got["used"]), (r, [name]))
            self.assertNotIn("outside", got)
            self.assertIn(f": {r}, from that rating itself", run("--from", have, "--to", name)[1])
        for have, r in ("chesscom-bullet=110:120:500", 110), ("lichess-blitz=3300:120:500", 3300):
            name = have.split("=")[0]
            out = run("--from", have, "--to", name)[1]
            low, high = map(int, re.search(rf": {r} \(half of the people like this are between (\d+) and (\d+)\)", out).groups())
            self.assertTrue(low < r < high, out)

    def test_a_settled_rating_of_that_speed_goes_first(self):
        self.assertEqual(maia("3+2", "lichess-blitz=1500:89:30", "lichess-rapid=1700:45:5000")["used"], ["lichess-blitz"], "also if it has only just settled")

    def test_maia_starts_from_the_speed_it_will_play(self):
        have = "lichess-bullet=1400:50", "lichess-rapid=1650:60"
        for clock, used in ("1+0", ["lichess-bullet"]), ("10+0", ["lichess-rapid"]), ("3+2", ["lichess-bullet", "lichess-rapid"]):
            self.assertEqual(maia(clock, *have)["used"], used, clock)
        got = data(*asking(*have), "--to", "maia")["to"]["maia"]["by_clock"]
        self.assertEqual(got["1+0"], one(1400, "lichess-bullet", "maia", "1+0"))
        self.assertEqual((got["10+0"]["used"], got["10+0"]["within"]), (["lichess-rapid"], None))
        self.assertRegex(run(*asking(*have), "--to", "maia")[1], r"1\+0: --elo \d+, give or take 50 to 100, from Lichess bullet")

    def test_in_bullet_maia_starts_from_blitz_on_lichess(self):
        bullet, blitz = "lichess-bullet=1400:50:900", "lichess-blitz=1600:50:900"
        for clock in "1+0", "2+1", "1+1":
            self.assertEqual(maia(clock, bullet, blitz)["used"], ["lichess-blitz"], clock)
        self.assertEqual(maia("1+0", bullet, "lichess-blitz=1600:200:9")["used"], ["lichess-bullet"], "only if blitz has settled")
        self.assertEqual(maia("1+0", "lichess-bullet=1400:45:5000", "lichess-blitz=1600:85:40")["used"], ["lichess-blitz"], "however settled the other one is")
        self.assertEqual(maia("1+0", bullet, "lichess-rapid=1700:50:900")["used"], ["lichess-bullet"])
        self.assertEqual(maia("1+0", bullet, blitz, "chesscom-bullet=900:50:900")["used"], ["lichess-blitz", "chesscom-bullet"])
        self.assertEqual(maia("3+2", bullet, blitz)["used"], ["lichess-blitz"])
        better = "For Maia in bullet"
        self.assertIn(better, run(1400, "--from", "lichess-bullet", "--to", "maia", "--clock", "2+1")[1])
        for ask in ([1400, "--from", "lichess-bullet", "--to", "maia", "--clock", "3+2"], [1400, "--from", "lichess-blitz", "--to", "maia", "--clock", "1+0"], [*asking(bullet, blitz), "--to", "maia", "--clock", "1+0"]):
            self.assertNotIn(better, run(*ask)[1])

    def test_in_bullet_maia_goes_halfway_between_bullet_and_blitz_on_chesscom(self):
        bullet, blitz = "chesscom-bullet=900:50:900", "chesscom-blitz=1300:50:900"
        for clock in "1+0", "2+1", "1+1":
            each = {n: one(r, n, "maia", clock)["elo"] for n, r in (("chesscom-bullet", 900), ("chesscom-blitz", 1300))}
            got = maia(clock, bullet, blitz)
            self.assertEqual((got["used"], got["each"], got["within"]), (list(each), each, None), clock)
            self.assertAlmostEqual(got["elo"], sum(each.values()) / 2, delta=5)
        # The less it has settled, the less it counts. Only in bullet
        little = maia("1+0", bullet, "chesscom-blitz=1300:200:9")
        self.assertLess(little["share"]["chesscom-blitz"], 0.25)
        self.assertEqual(maia("1+0", bullet, "chesscom-blitz=1300:300:3")["used"], ["chesscom-bullet"])
        self.assertEqual(maia("1+0", "chesscom-bullet=900:300:3", blitz)["used"], ["chesscom-blitz"])
        self.assertEqual(maia("3+2", bullet, blitz)["used"], ["chesscom-blitz"])
        # Each site counts the same, however many ratings of it there are
        three = maia("1+0", bullet, blitz, "lichess-blitz=1900:50:900")
        self.assertEqual(three["used"], ["lichess-blitz", "chesscom-bullet", "chesscom-blitz"])
        self.assertAlmostEqual(three["elo"], (maia("1+0", bullet, blitz)["elo"] + three["each"]["lichess-blitz"]) / 2, delta=10)
        out = run(*asking(bullet, blitz), "--to", "maia", "--clock", "1+0")[1]
        each = maia("1+0", bullet, blitz)["each"]
        self.assertIn(f"from Chess.com bullet ({each['chesscom-bullet']}) and Chess.com blitz ({each['chesscom-blitz']})", out)
        self.assertNotIn("more seriously", out)
        self.assertNotIn("give those", out)
        everything = run(*asking(bullet, blitz, "lichess-blitz=1900:50:900"), "--to", "maia")[1]
        self.assertRegex(everything, r"1\+0: --elo \d+, give or take 50 to 100, from Lichess blitz \(\d+\), Chess.com bullet \(\d+\) and Chess.com blitz \(\d+\)")
        self.assertIn("more seriously", everything)
        # With only one of them, it asks for the other, and not for something else
        for ask in (900, "--from", "chesscom-bullet"), (1300, "--from", "chesscom-blitz"), asking(bullet):
            self.assertIn("Chess.com's bullet and blitz together: give those", run(*ask, "--to", "maia", "--clock", "1+0")[1])
            self.assertNotIn("surer start", run(*ask, "--to", "maia", "--clock", "1+0")[1])
            self.assertNotIn("give those", run(*ask, "--to", "maia", "--clock", "3+2")[1])

    def test_one_more_game_does_not_change_what_kind_of_range_it_has(self):
        """Both of Chess.com are as good a start for Maia in bullet, whichever one is the surer."""
        for games in (500, 501), (501, 500), (900, 40), (40, 900):
            for more in (), ("lichess-rapid=1500:50:900",):
                self.assertIsNone(maia("1+0", *(f"chesscom-{s}=1000:50:{n}" for s, n in zip(("bullet", "blitz"), games)), *more)["within"], (games, more))
        self.assertTrue(maia("1+0", "chesscom-blitz=1000:50:900")["within"])
        self.assertTrue(maia("1+0", "chesscom-bullet=1000:120:900", "chesscom-blitz=1000:120:900")["within"])

    def test_says_that_it_leaves_lichess_bullet_out_on_purpose(self):
        said = "on purpose"
        both = asking("lichess-bullet=1400:50:900", "lichess-blitz=1600:50:900")
        self.assertIn(said, run(*both, "--to", "maia", "--clock", "1+0")[1])
        for ask in ([*both, "--to", "maia", "--clock", "3+2"], [1600, "--from", "lichess-blitz", "--to", "maia", "--clock", "1+0"], asking("lichess-bullet=1400:50:900", "lichess-blitz=1600:300:3") + ["--to", "maia", "--clock", "1+0"]):
            self.assertNotIn(said, run(*ask)[1])

    def test_maia_in_bullet_when_neither_lichess_blitz_nor_bullet_has_settled(self):
        """From the surer one."""
        for bullet, blitz, used in ("150:20", "110:60", "blitz"), ("110:60", "250:5", "bullet"):
            self.assertEqual(maia("1+0", f"lichess-bullet=1400:{bullet}", f"lichess-blitz=1600:{blitz}")["used"], [f"lichess-{used}"])

    def test_maia_uses_both_sites_if_both_have_that_speed(self):
        both = maia("3+2", "lichess-blitz=1517:48", "chesscom-blitz=850:32")
        each = {n: one(r, n, "maia", "3+2")["elo"] for n, r in (("lichess-blitz", 1517), ("chesscom-blitz", 850))}
        self.assertEqual(both["each"], each)
        self.assertAlmostEqual(both["elo"], sum(each.values()) / 2, delta=5)
        unsettled = maia("3+2", "lichess-blitz=1517:48", "chesscom-blitz=850:400")
        self.assertEqual(unsettled["used"], ["lichess-blitz"])
        self.assertNotIn("each", unsettled)
        for ask in (), ("--clock", "3+2"):
            out = run(*asking("lichess-blitz=1517:48", "chesscom-blitz=850:32"), "--to", "maia", *ask)[1]
            self.assertIn(f"from Lichess blitz ({each['lichess-blitz']}) and Chess.com blitz ({each['chesscom-blitz']})", out)
            self.assertIn("more seriously", out)

    def test_each_site_counts_by_how_settled_it_is(self):
        """Without a jump where a rating starts to count as settled."""
        def got(a, b):
            return maia("3+2", f"lichess-blitz=1517:{a}", f"chesscom-blitz=850:{b}")
        around = [got(*x)["elo"] for x in ((89, 89), (89, 91), (91, 89), (91, 91))]
        self.assertLessEqual(max(around) - min(around), 20, around)
        middle, closer = got(50, 50), got("45:3000", "89:30")
        self.assertEqual(middle["share"], {"lichess-blitz": 0.5, "chesscom-blitz": 0.5})
        self.assertGreater(closer["elo"], middle["elo"] + 30)
        self.assertAlmostEqual(sum(closer["share"].values()), 1, delta=0.011)
        for have, even in ((50, 50), True), (("45:3000", "89:30"), False):
            out = run("--from", f"lichess-blitz=1517:{have[0]}", "--from", f"chesscom-blitz=850:{have[1]}", "--to", "maia", "--clock", "3+2")[1]
            self.assertEqual(("about as sure" in out, "closer to the one with the surer rating" in out), (even, not even))
        # Two that haven't settled aren't as sure as one that has
        self.assertIsNone(got(50, 300)["within"])
        self.assertGreater(got(120, 130)["within"], 80)

    def test_a_slow_game_also_starts_from_lichess_rapid(self):
        """25+0 is classical there and rapid on Chess.com, and few people have a classical rating."""
        rapid, there = "lichess-rapid=1600:50:900", "chesscom-rapid=1100:50:900"
        both = maia("25+0", rapid, there)
        self.assertEqual(both["used"], ["lichess-rapid", "chesscom-rapid"])
        self.assertLess(both["share"]["lichess-rapid"], 0.5, "it isn't of that speed")
        self.assertEqual(maia("25+0", rapid, there, "lichess-classical=1700:50:900")["used"], ["lichess-classical", "chesscom-rapid"])
        self.assertEqual(maia("25+0", rapid, there, "lichess-classical=1700:300:3")["used"], ["lichess-rapid", "chesscom-rapid"])

    def test_a_slow_game_starts_from_the_surest_of_classical_and_rapid(self):
        """With only a small jump where the classical one starts to count as settled: before, the rapid one has a little say."""
        rapid = "lichess-rapid=1500:45:1000"
        for clock in "25+0", "30+0", "30+20":
            for more in (), ("chesscom-rapid=1100:50:900",):
                around = [maia(clock, f"lichess-classical=1800:{d}:500", rapid, *more) for d in (89, 90, 91)]
                self.assertEqual([got["used"][0] for got in around], ["lichess-classical"] * 3, (clock, more))
                self.assertLessEqual(max(got["elo"] for got in around) - min(got["elo"] for got in around), 60, (clock, more))
                self.assertEqual(maia(clock, "lichess-classical=1800:250:500", rapid, *more)["used"][0], "lichess-rapid", (clock, more))
        # It takes more to leave it out if the rapid one hasn't settled either
        self.assertEqual(maia("30+0", "lichess-classical=1800:200:500", "lichess-rapid=1500:250:20")["used"], ["lichess-classical", "lichess-rapid"])

    def test_only_puzzles_do_not_give_maia(self):
        self.assertNotIn("maia", data("--from", "lichess-puzzle=1800:70")["to"])
        self.assertIn("maia", data("--from", "lichess-puzzle=1800:70", "--from", "lichess-blitz=1500")["to"])


class Contradictions(unittest.TestCase):
    """Answers that said one thing and did another, or that changed a lot with one more game."""

    def test_long_games_start_from_rapid_before_blitz_or_puzzles(self):
        for clock in ("25+0", "30+0", "20+10", "30+20"):
            for other in ("lichess-blitz=1500:50:900", "lichess-puzzle=2000:50:900", "lichess-bullet=1500:50:900"):
                got = maia(clock, other, "lichess-rapid=1900:50:900")
                self.assertEqual(got["used"], ["lichess-rapid"], (clock, other))
                self.assertEqual(got["elo"], one(1900, "lichess-rapid", "maia", clock)["elo"])

    def test_maias_ranges_are_all_measured_the_same_way(self):
        # Comparing two of them only says which one is surer if both are about Maia's number
        maias = convert_rating.tables().maias
        for clock in ("1+0", "3+2", "10+0", "30+0", "daily"):
            for start in PLACES:
                to = convert_rating.played_at(clock, start.split("-")[0])
                if start != to and (start, clock) not in {("lichess-classical", "daily"), ("lichess-puzzle", "daily"), ("lichess-blitz", "1+0")}:
                    self.assertIn((start, to), maias)

    def test_daily_starts_from_the_site_that_has_it_if_both_are_as_sure(self):
        self.assertEqual(maia("daily", "lichess-blitz=1500", "chesscom-blitz=1300")["used"], ["chesscom-blitz"])
        self.assertEqual(data(*asking("lichess-blitz=1500", "chesscom-blitz=1300"), "--to", "chesscom-daily")["to"]["chesscom-daily"]["used"], ["chesscom-blitz"])

    def test_every_clock_at_once_says_what_to_play_in_daily(self):
        every, daily, blitz = (" ".join(data(1500, "--from", "chesscom-daily", "--to", "maia", *c)["notes"]) for c in ((), ("--clock", "daily"), ("--clock", "3+2")))
        self.assertIn("would play", every)
        self.assertIn("In daily it's the other way around", every)
        self.assertNotIn("would play", daily)
        self.assertIn("first move of its list", daily)
        self.assertNotIn("daily it's", blitz)

    def test_one_that_has_not_settled_is_averaged_with_what_the_others_say(self):
        alone, other = one(1700, "lichess-blitz", "maia", "3+2")["elo"], one(1500, "lichess-rapid", "maia", "3+2")["elo"]
        got = maia("3+2", "lichess-blitz=1700::29", "lichess-rapid=1500")
        self.assertEqual(got["used"], ["lichess-blitz", "lichess-rapid"])
        self.assertTrue(other + 100 < got["elo"] < alone - 100, got)
        self.assertEqual(maia("3+2", "lichess-blitz=1700::30", "lichess-rapid=1500")["elo"], alone)
        # Their blitz rating gets the same treatment, so that both lines say the same
        both = data(*asking("lichess-blitz=1700::29", "lichess-rapid=1500"), "--to", "lichess-blitz")
        self.assertEqual(both["to"]["lichess-blitz"]["used"], ["lichess-blitz", "lichess-rapid"])
        self.assertTrue(1480 < both["to"]["lichess-blitz"]["rating"] < 1580, both)
        self.assertIn("so it counts for less", " ".join(both["notes"]))

    def test_averaging_two_is_surer_than_either(self):
        got = data(*asking("lichess-blitz=1700::29", "lichess-rapid=1500"), "--to", "lichess-blitz")["to"]["lichess-blitz"]
        own = convert_rating.unsure("lichess-blitz", convert_rating.Rating(1700, None, 29))
        self.assertAlmostEqual(got["within"], (own ** -2 + convert_rating.how_far("lichess-rapid", "lichess-blitz", 1500) ** -2) ** -.5, delta=2.6)

    def test_one_that_is_much_less_sure_is_left_out(self):
        # Averaging it was worse for people if it counted for less than about 40%
        for games, used in ((29, ["lichess-blitz", "lichess-rapid"]), (25, ["lichess-blitz", "lichess-rapid"]), (8, ["lichess-rapid"]), (1, ["lichess-rapid"])):
            self.assertEqual(maia("3+2", f"lichess-blitz=1700::{games}", "lichess-rapid=1500")["used"], used, games)

    def test_one_that_has_not_settled_is_not_averaged_with_puzzles_or_daily(self):
        self.assertEqual(maia("3+2", "lichess-blitz=1500::29", "lichess-puzzle=2200")["used"], ["lichess-blitz"])
        self.assertEqual(data(*asking("chesscom-blitz=1500::29", "chesscom-daily=1000"), "--to", "chesscom-blitz")["to"]["chesscom-blitz"]["used"], ["chesscom-blitz"])

    def test_two_that_are_as_unsettled_do_not_count_for_less(self):
        got = " ".join(data(*asking("lichess-blitz=1500:150:100", "chesscom-blitz=1000:150:100"), "--to", "maia", "--clock", "3+2")["notes"])
        self.assertNotIn("counts for less", got)
        self.assertIn("the range is wider", got)
        self.assertIn("halfway", got)

    def test_does_not_ask_for_the_two_that_they_gave(self):
        ask = "give those if they have them"
        self.assertNotIn(ask, " ".join(data(*asking("chesscom-bullet=900:50:900", "chesscom-blitz=1300:300:3"), "--to", "maia", "--clock", "1+0")["notes"]))
        self.assertIn(ask, " ".join(data(900, "--from", "chesscom-bullet", "--to", "maia", "--clock", "1+0")["notes"]))

    def test_other_ways_to_write_a_name(self):
        for text, name in (("Chess com blitz", "chesscom-blitz"), ("chess-com_rapid", "chesscom-rapid"), ("lichess puzzles", "lichess-puzzle"), ("Chess.com Daily", "chesscom-daily")):
            self.assertEqual(convert_rating.column(text), name)
        for text in ("puzzles", "puzzle"):
            _, _, err = run(1500, "--from", "lichess-blitz", "--to", text)
            self.assertIn("lichess-puzzle. Chess.com's puzzle ratings can't be converted", err)
            self.assertNotIn("FIDE", err)

    def test_maia_has_no_deviation_nor_games(self):
        for text in ("maia=1500:100", "maia=1500::10"):
            code, _, err = run("--from", text, "--clock", "3+2", "--to", "lichess-blitz")
            self.assertEqual(code, 1)
            self.assertIn("maia", err)

    def test_a_rough_guess_is_one_both_ways(self):
        checked = 0
        for site, clock in itertools.product(("lichess", "chesscom"), ("1+0", "2+1", "3+0", "3+2", "10+0", "15+10")):
            own = convert_rating.played_at(clock, site)
            to = {r: one(r, own, "maia", clock) for r in range(300, 2960, 20)}
            for r, there in to.items():
                around = [to[x] for x in (r - 20, r, r + 20) if x in to]
                if len(around) == 3 and not any("outside" in x for x in around) and len({x["measured"] for x in around}) == 1:  # not where it changes: the numbers are rounded
                    back = one(there["elo"], "maia", own, clock)
                    self.assertEqual(there["measured"], back["measured"], (own, clock, r))
                    checked += 1
        self.assertGreater(checked, 800)

    def test_the_surest_one_says_how_far_off_it_is(self):
        # Barely settled, and one that hasn't but with thousands of games: the second is surer, and two don't make it less off
        have = "lichess-blitz=1500:60:30", "chesscom-blitz=1300:95:5000"
        sure = convert_rating.unsure("chesscom-blitz", convert_rating.Rating(1300, 95, 5000))
        self.assertLess(sure, convert_rating.unsure("lichess-blitz", convert_rating.Rating(1500, 60, 30)))
        self.assertAlmostEqual(maia("3+2", *have)["within"], math.hypot(75, sure), delta=2.6)

    def test_few_puzzles_are_still_their_own(self):
        got = data(*asking("lichess-puzzle=1500:50:20", "lichess-rapid=1500"), "--to", "lichess-puzzle")["to"]["lichess-puzzle"]
        self.assertEqual((got["rating"], got["used"]), (1500, ["lichess-puzzle"]))

    def test_a_handful_of_games_give_way_to_puzzles(self):
        self.assertEqual(data(*asking("lichess-blitz=1500::5", "lichess-puzzle=2000"), "--to", "lichess-blitz")["to"]["lichess-blitz"]["used"], ["lichess-puzzle"])

    def test_what_is_said_only_from_maia(self):
        plain = " ".join(data(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", "3+2")["notes"])
        self.assertNotIn("who would win", plain)
        blitz = " ".join(data(1500, "--from", "maia", "--to", "chesscom-blitz", "--clock", "3+2")["notes"])
        self.assertNotIn("daily", blitz)
        self.assertIn("Give or take 50 to 100", blitz)
        rapid = " ".join(data(1500, "--from", "maia", "--to", "lichess-rapid", "--clock", "3+2")["notes"])
        self.assertNotIn("Give or take 50 to 100", rapid)

    def test_from_maia_either_step_can_be_a_rough_guess(self):
        self.assertFalse(one(1500, "maia", "lichess-puzzle", "daily")["measured"] and one(600, "maia", "lichess-rapid", "3+2")["measured"])
        with mock.patch.object(convert_rating, "guess", wraps=convert_rating.guess) as inner:
            inner.side_effect = lambda r, a, b, clock=None: {"number": 1500, "within": 100, "measured": False, "added": 0} if a != "maia" else mock.DEFAULT
            self.assertFalse(convert_rating.best({"maia": convert_rating.Rating(1500)}, "lichess-rapid", "3+2")["measured"])

    def test_what_the_last_numbers_are_based_on(self):
        # Each from separate groups of people: METHOD.md, "How far off it can be"
        for start, to, rating, low, high in (("lichess-puzzle", "chesscom-rapid", 1400, 760, 840), ("lichess-puzzle", "chesscom-rapid", 2200, 1870, 1930), ("lichess-puzzle", "chesscom-blitz", 1400, 740, 790),
                                             ("chesscom-rapid", "chesscom-blitz", 1700, 1390, 1410), ("chesscom-bullet", "lichess-rapid", 1400, 1850, 1880), ("chesscom-bullet", "chesscom-blitz", 2500, 2440, 2470)):
            self.assertTrue(low <= one(rating, start, to)["rating"] <= high, (start, to, rating, one(rating, start, to)))


class Profiles(unittest.TestCase):
    def today(self, day: str):
        """With this as the date, because the answer says if a profile is old."""
        return mock.patch.object(convert_rating.dt, "date", mock.Mock(today=lambda: convert_rating.dt.datetime.fromisoformat(day).date()))

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        folder = lambda site, name: str(Path(d.name) / f"{site}-{name}")
        for site, ratings in ("lichess", {"blitz": {"rating": 1517, "rd": 48, "games": 2612, "last_played": "2026-08-10T10:00:00+00:00"}, "ultraBullet": {"rating": 1900, "rd": 50}}), \
                             ("chesscom", {"rapid": {"rating": 1247, "rd": 53, "last_played": "2026-07-27T10:20:33+00:00"}, "puzzle": {"best": 1800}}):
            Path(folder(site, "someone")).mkdir()
            (Path(folder(site, "someone")) / "profile.json").write_text(json.dumps({"ratings": ratings, "fetched_at": "2027-01-01T10:00:00+00:00"}))
        for patch in (mock.patch.object(convert_rating, "player_dir", folder), self.today("2027-01-02"),
                      mock.patch.object(convert_rating, "my_accounts", lambda: {"lichess": "someone", "chesscom": "someone"})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_reads_a_saved_profile(self):
        self.assertEqual(data("--me")["have"], {"lichess-blitz": {"rating": 1517, "deviation": 48, "games": 2612},
                                                "chesscom-rapid": {"rating": 1247, "deviation": 53, "games": None, "last_played": "2026-07-27"}})
        self.assertEqual(set(data("--player", "lichess:someone")["have"]), {"lichess-blitz"})
        self.assertEqual(data("--me", "--from", "lichess-blitz=1600")["have"]["lichess-blitz"]["rating"], 1600)
        code, _, err = run("--player", "lichess:nobody")
        self.assertEqual(code, 1)
        self.assertIn("fetch_user.py lichess:nobody", err)
        with mock.patch.object(convert_rating, "my_accounts", return_value={}):
            self.assertIn("--set-me", run("--me")[2])

    def test_says_if_a_rating_that_it_used_is_old(self):
        old = "Chess.com rapid was last played on 2026-07-27"  # 158 days before, and the other one 144
        code, out, _ = run("--me")
        self.assertIn(old, out)
        self.assertEqual(out.count("last played"), 1)
        self.assertNotIn("someone", out)
        self.assertIn(old, " ".join(data("--me")["notes"]))
        self.assertNotIn("last played", run("--me", "--to", "lichess-bullet")[1], "it started from the other one")
        self.assertNotIn("last played", run("--me", "--from", "chesscom-rapid=1300")[1], "it was given again")

    def test_says_if_a_speed_was_not_played_for_long(self):
        path = Path(convert_rating.player_dir("lichess", "someone")) / "profile.json"
        for last, old in ("2026-08-04", False), ("2026-08-03", True):  # 150 and 151 days before it was saved
            path.write_text(json.dumps({"ratings": {"blitz": {"rating": 1500, "rd": 60, "games": 900, "last_played": f"{last}T10:00:00+00:00"}}, "fetched_at": "2027-01-01T10:00:00+00:00"}))
            self.assertEqual(f"last played on {last}" in run("--player", "lichess:someone", "--to", "chesscom-blitz")[1], old)

    def test_a_deviation_that_cannot_be_right_is_not_read(self):
        path = Path(convert_rating.player_dir("lichess", "someone")) / "profile.json"
        for rd, read in (500, 500), (501, None):
            path.write_text(json.dumps({"ratings": {"blitz": {"rating": 1500, "rd": rd}}}))
            self.assertEqual(data("--player", "lichess:someone", "--to", "chesscom-blitz")["have"]["lichess-blitz"]["deviation"], read)

    def test_says_if_the_profile_is_old(self):
        said = "saved on 2027-01-01"
        for today, yes in ("2027-01-31", False), ("2027-02-01", True):
            with self.today(today):
                out = run("--me")[1]
            self.assertEqual(out.count(said), 2 * yes, "once for each site")
            self.assertEqual("fetch_user.py gets the ones of now" in out, yes)

    def test_a_damaged_profile(self):
        path = Path(convert_rating.player_dir("lichess", "someone")) / "profile.json"
        good = {"rating": 1517, "rd": 48, "games": 2612}
        for ratings in ({"blitz": good, "rapid": None, "bullet": "1500", "classical": {"rating": "1500"}}, {"blitz": good, "rapid": {"rating": None}, "bullet": {"rating": 9000}},
                        {"blitz": good | {"last_played": "some day"}}, {"blitz": good | {"last_played": 5}}):
            path.write_text(json.dumps({"ratings": ratings, "fetched_at": "2027-01-01T10:00:00+00:00"}))
            self.assertEqual(data("--player", "lichess:someone")["have"], {"lichess-blitz": {"rating": 1517, "deviation": 48, "games": 2612}})
        path.write_text(json.dumps({"ratings": {"blitz": good | {"rd": "x", "games": -3}}}))
        self.assertEqual(data("--player", "lichess:someone")["have"]["lichess-blitz"], {"rating": 1517, "deviation": None, "games": None})
        for broken in ([1], {"ratings": [1]}, {"ratings": None}):
            path.write_text(json.dumps(broken))
            code, _, err = run("--player", "lichess:someone")
            self.assertEqual(code, 1)
            self.assertIn("profile.json isn't a profile that can be read: fetch_user.py lichess:someone", err)

    def test_one_person_at_a_time(self):
        for args in ("--me", "--player", "lichess:someone"), ("--player", "lichess:someone", "--player", "lichess:other"):
            code, _, err = run(*args)
            self.assertEqual(code, 1)
            self.assertIn("--player", err)


class WrongRequests(unittest.TestCase):
    def test_says_what_is_wrong(self):
        for args, said in (((1500, "--from", "lichess-blitz", "--from", "lichess-rapid"), "lichess-blitz=1500"), (("--from", "lichess-blitz"), "lichess-blitz=1500"),
                           (("--from", "maia=1500", "--from", "lichess-blitz=1500", "--clock", "3+2"), "maia"), ((), "--from"), ((1500,), "--from"), ((1500, "--from", "lichess-blitz=1400"), "once"),
                           (("--from", "lichess-blitz=1500", "--from", "lichess-blitz=1600"), "twice"), (("--from", "lichess-blitz=99"), "between 100"), (("--from", "lichess-blitz=3501"), "between 100"),
                           ((15, "--from", "lichess-blitz"), "between 100"), ((1500, "--from", "lichess-blitz", "--to", "chesscom-blitz", "--clock", "3+2"), "--to maia"),
                           ((1500, "--from", "lichess-blitz", "--to", "maia", "--clock", "3+2", "--clock", "1+0"), "one --clock at a time"),
                           *(((1500, "--from", "lichess-blitz", "--to", "maia", "--clock", clock), "3+2") for clock in ("blitz", "", "0+0", "3"))):
            code, out, err = run(*args)
            self.assertEqual((code, out), (1, ""), args)
            self.assertIn(said, err)
        for rating in 100, 3500:
            self.assertEqual(run(rating, "--from", "lichess-blitz")[0], 0)

    def test_what_was_not_measured(self):
        for name, said in ("fide", "don't guess"), ("FIDE=1500", "don't guess"), ("chesscom-puzzles", "start from a game rating"), ("lichess-blitz=", "isn't like"), ("lichess-blitz=1500:x", "isn't like"), ("lichess-ultrabullet", "lichess-bullet"), \
                           ("blitz", "lichess-blitz or chesscom-blitz"), ("classical", "lichess-classical"), ("lichess-blitz=1500:2612", "lichess-blitz=1500::2612"):
            code, _, err = run(1500, "--from", name)
            self.assertEqual(code, 2)
            self.assertIn(said, err)
        self.assertIn("chesscom-blitz", run(1500, "--from", "fide")[2])
        self.assertIn("don't guess", run(1500, "--from", "lichess-blitz", "--to", "fide")[2])
        self.assertEqual(run("--from", "lichess-blitz=1500:500")[0], 0)
        self.assertEqual(list(data(1500, "--from", "lichess-blitz", "--to", "chesscom-blitz", "--to", "chesscom-blitz")["to"]), ["chesscom-blitz"])


if __name__ == "__main__":
    unittest.main()
