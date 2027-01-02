"""convert_rating.py, on the skill's own tables: they are part of what it needs to get right."""

import contextlib
import csv
import io
import itertools
import json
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
CORRECTED = "corrected already"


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
        ladder, plays, within, maias, more = convert_rating.tables()
        self.assertEqual(set(ladder), {*PLACES, "from-lichess-puzzle"})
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
        self.assertEqual(plays["lichess"]["5+3"], plays["chesscom"]["5+3"])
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
            self.assertEqual([at for at, _ in points], sorted({at for at, _ in points}), (start, to))
            self.assertTrue(all(abs(by) <= 320 for _, by in points))

    def test_a_row_gives_its_own_numbers_both_ways(self):
        ladder, plays, *_ = convert_rating.tables()
        for name in set(PLACES) - {"lichess-puzzle"}:
            level, there = ladder[name][len(ladder[name]) // 2]
            clock = {"bullet": "1+0", "blitz": "3+2", "rapid": "10+0", "classical": "30+0", "daily": "daily"}[name.split("-")[1]]
            elo = dict(plays[name.split("-")[0]][clock])[level]
            self.assertAlmostEqual(one(there, name, "maia", clock)["elo"], elo, delta=5, msg=name)
            self.assertAlmostEqual(one(elo, "maia", name, clock)["rating"], there, delta=5, msg=name)

    def test_a_higher_rating_never_gets_a_lower_answer(self):
        clocks = [*convert_rating.tables()[1]["lichess"], "2+0", "1+1", "3+1", "7+1"]
        for start, to in itertools.permutations(convert_rating.ALL, 2):
            if start == "maia":
                continue
            for clock in clocks if to == "maia" else [None]:
                got = [convert_rating.guess(r, start, to, clock) for r in range(100, 3001, 50)]
                got = [g["elo"] if to == "maia" else g["rating"] or 0 for g in got]
                self.assertEqual(got, sorted(got), (start, to, clock))


class OneRating(unittest.TestCase):
    def test_the_usual_questions(self):
        for clock, elo in ("3+2", 1540), ("1+0", 1220):
            self.assertAlmostEqual(one(1010, "chesscom-blitz", "maia", clock)["elo"], elo, delta=30)
        got = one(1500, "Lichess blitz".lower().replace(" ", "-"), "chesscom-blitz")
        self.assertEqual((got["rating"], got["within"], got["used"]), (1110, 105, ["lichess-blitz"]))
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
        order = re.findall(r"^    (\S+?)[,:]", out, re.M)
        self.assertEqual(order, sorted(order, key=lambda c: convert_rating.seconds(c) if c != "daily" else 1e9), "by time control")

    def test_says_between_which_numbers_half_of_the_people_are(self):
        self.assertIn("Chess.com blitz: 1110 (half of the people like this are between 1010 and 1220)", run(1500, "--from", "lichess-blitz", "--to", "chesscom-blitz")[1])
        out = run(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", "10+5")[1]
        elo = one(1500, "lichess-blitz", "maia", "10+5")["elo"]
        self.assertIn(f"--elo {elo} (half of the people like this need between {elo - 80} and {elo + 80})", out)
        self.assertNotIn("half", run(700, "--from", "lichess-blitz", "--to", "chesscom-bullet")[1])
        self.assertIn("between 600 and", run(450, "--from", "lichess-blitz", "--to", "maia", "--clock", "10+0")[1])

    def test_several_steps_are_less_sure_than_one(self):
        within = {k: v["within"] for k, v in data(1500, "--from", "lichess-blitz")["to"].items() if k != "maia"}
        self.assertTrue(all(within.values()))
        self.assertGreater(within["chesscom-rapid"], within["lichess-rapid"])

    def test_a_margin_that_was_measured_goes_before_several_steps(self):
        within = convert_rating.tables()[2]
        for (start, to), measured in within.items():
            self.assertEqual(convert_rating.how_far(start, to, within), measured, (start, to))

    def test_each_way_between_the_sites_has_its_own_margin(self):
        for a, b in itertools.product(("bullet", "blitz", "rapid"), repeat=2):
            there, here = (one(1400, f"{u}-{a}", f"{v}-{b}")["within"] for u, v in (("lichess", "chesscom"), ("chesscom", "lichess")))
            self.assertGreaterEqual(there, here, (a, b))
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
        for args, said in (((1500,), "--clock"), ((1500, "--clock", "3+2", "--to", "maia"), "itself"), ((590, "--clock", "3+2"), "600 to 2600"), ((2610, "--clock", "3+2"), "600 to 2600")):
            code, _, err = run(args[0], "--from", "maia", *args[1:])
            self.assertEqual(code, 1)
            self.assertIn(said, err)

    def test_maia_from_another_speed_says_how_far_people_are(self):
        ask = 1500, "lichess-blitz", "maia"
        for clock, within in ("3+2", None), ("4+0", None), ("1+0", None), ("2+1", None), ("10+5", 80):
            self.assertEqual(one(*ask, clock)["within"], within, clock)
        same, other = (run(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", k)[1] for k in ("3+2", "10+5"))
        self.assertIn("give or take 50 to 100", same)
        self.assertIn("One person can be further off", same)
        self.assertNotIn("half of the people", same)
        self.assertNotIn("surer start", same)
        self.assertIn("surer start", other)
        self.assertNotIn("ive or take", other)
        # 5+5 is rapid on Lichess, and blitz on Chess.com
        self.assertIsNone(one(1500, "chesscom-blitz", "maia", "5+5")["within"])
        self.assertTrue(one(*ask, "5+5")["within"])
        # On Lichess, 25+0 is already classical
        self.assertEqual([one(1500, "lichess-rapid", "maia", k)["within"] for k in ("20+0", "25+0")], [None, 90])
        everything = data(1500, "--from", "lichess-blitz")["to"]["maia"]["by_clock"]
        self.assertEqual((everything["3+0"]["within"], everything["10+0"]["within"]), (None, 80))
        self.assertGreater(everything["daily"]["within"], 100)

    def test_two_one_is_not_above_three_two_on_lichess_from_the_middle_up(self):
        for rating in 1400, 1600, 1900:
            self.assertLessEqual(one(rating, "lichess-blitz", "maia", "2+1")["elo"], one(rating, "lichess-blitz", "maia", "3+2")["elo"], rating)

    def test_daily_is_too_uncertain_for_one_person(self):
        depends = "too uncertain for one person"
        for ask in ((1500, "--from", "lichess-blitz"), (1300, "--from", "chesscom-daily", "--to", "chesscom-rapid"), ("--from", "lichess-blitz=1500:50", "--to", "chesscom-daily")):
            self.assertEqual(run(*ask)[1].count(depends), 1, ask)
        for ask in ((1500, "--from", "lichess-blitz", "--to", "chesscom-blitz"), ("--from", "chesscom-daily=1500:150", "--to", "chesscom-daily")):
            self.assertNotIn(depends, run(*ask)[1], ask)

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
        out = run(1800, "--from", "lichess-puzzle")[1]
        self.assertIn("if they have a game rating", out)
        self.assertNotIn("Maia", out)

    def test_maia_from_puzzles_only_if_asked_for(self):
        code, out, _ = run(1800, "--from", "lichess-puzzle", "--to", "maia", "--clock", "3+2")
        self.assertEqual(code, 0)
        self.assertIn("--elo", out)
        self.assertIn("if they have a game rating", out)
        self.assertNotIn("ive or take", out)
        self.assertNotIn("surer start", out)


class Corrections(unittest.TestCase):
    """corrections.csv: where people at both ends usually have more or less than the table says, the number has it in."""

    def test_they_are_in_the_number(self):
        ladder, _, _, _, more = convert_rating.tables()
        for (start, to), points in more.items():
            if to.startswith("maia"):
                continue
            for at, by in points:
                got, line = convert_rating.guess(at, start, to), [(r, level) for level, r in ladder.get(f"from-{start}", ladder[start])]
                plain = convert_rating.between(ladder[to], convert_rating.between(line, at))
                if got["rating"]:
                    self.assertAlmostEqual(got["rating"], plain + by, delta=5.1, msg=(start, to, at))
                    self.assertAlmostEqual(got["added"], by, delta=5.1, msg=(start, to, at))

    def test_they_fade_towards_the_middle_and_stay_the_same_beyond(self):
        got = [one(r, "lichess-rapid", "lichess-bullet")["added"] for r in (400, 600, 1100, 1600, 1800, 2000, 2300, 2600, 2800)]
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[-1], got[-2])
        self.assertEqual(got[3:6], [0, 0, 0])
        self.assertEqual(got, sorted(got, reverse=True))
        self.assertTrue(got[1] >= 200 and got[-1] <= -200)

    def test_what_people_usually_have(self):
        # What they usually have more than the table says: METHOD.md, "How far off it can be"
        for rating, start, to, by in ((800, "lichess-rapid", "lichess-bullet", 240), (900, "lichess-bullet", "lichess-rapid", 110), (2400, "lichess-rapid", "lichess-bullet", -190),
                                      (1000, "lichess-rapid", "chesscom-rapid", 140), (1000, "chesscom-rapid", "lichess-bullet", 240), (700, "chesscom-rapid", "chesscom-bullet", 100),
                                      (900, "chesscom-bullet", "chesscom-rapid", -100), (600, "chesscom-blitz", "chesscom-rapid", -60), (1200, "lichess-puzzle", "lichess-rapid", -200)):
            self.assertAlmostEqual(one(rating, start, to)["added"], by, delta=30, msg=(rating, start, to))
        for rating, start, to in ((1500, "lichess-blitz", "lichess-bullet"), (800, "lichess-blitz", "chesscom-blitz"), (500, "chesscom-blitz", "lichess-blitz"), (600, "chesscom-bullet", "lichess-bullet"),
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
                                         (2400, "lichess-rapid", "1+0", -150), (2400, "lichess-rapid", "2+1", -100), (900, "lichess-rapid", "1+0", 0), (800, "lichess-blitz", "1+0", 0),
                                         (800, "lichess-blitz", "2+1", 0), (900, "chesscom-blitz", "2+1", 0), (900, "chesscom-bullet", "1+0", 0), (1600, "chesscom-blitz", "1+0", 0), (1900, "chesscom-rapid", "1+0", 0)):
            self.assertAlmostEqual(one(rating, start, "maia", clock)["added"], by, delta=10, msg=(rating, start, clock))
        # A clock in between has its part
        for clock in "2+0", "1+1":
            self.assertTrue(30 <= one(1000, "chesscom-blitz", "maia", clock)["added"] <= 120, clock)

    def test_says_that_it_is_done(self):
        self.assertIn(CORRECTED, run(800, "--from", "lichess-rapid", "--to", "lichess-bullet")[1])
        self.assertIn(CORRECTED, run(1000, "--from", "lichess-rapid", "--to", "maia")[1])
        self.assertIn(CORRECTED, run("--from", "lichess-rapid=800:50", "--from", "lichess-bullet=300:200:3", "--to", "lichess-blitz")[1])
        self.assertNotIn(CORRECTED, run(1500, "--from", "lichess-blitz", "--to", "lichess-bullet")[1])
        self.assertNotIn("usually about", run(800, "--from", "lichess-rapid")[1])


class Clocks(unittest.TestCase):
    def test_one_that_was_not_measured(self):
        for clock, like in (("3+1", "between 3+0 and 3+2"), ("4+0", "between 3+0 and 5+0"), ("45+45", "as in 30+20"), ("60+0", "as in 30+0"), ("1+1", "between 1+0 and 2+1"), ("1+2", "between 1+0 and 2+1"),
                            ("0+3", "between 1+0 and 2+1"), ("2+0", "between 1+0 and 3+0"), ("0+1", "as in 1+0"), ("4+1", "as in 3+2"), ("6+1", "as in 5+3"), ("7+1", "as in 5+3"), ("2+2", "as in 3+2")):
            code, out, _ = run(1500, "--from", "lichess-blitz", "--to", "maia", "--clock", clock)
            self.assertEqual(code, 0)
            self.assertIn(f"not measured: {like})", out)
        for rating, start in (1000, "lichess-rapid"), (1500, "chesscom-blitz"):
            low, got, high = (one(rating, start, "maia", k)["elo"] for k in ("3+0", "3+1", "3+2"))
            self.assertTrue(low < got < high, (low, got, high))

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
        self.assertEqual([c for c, got in every.items() if not got["measured"]], ["1+0", "2+1"])
        for clock, measured in ("2+1", False), ("3+0", True):
            out = run(650, "--from", "lichess-blitz", "--to", "maia", "--clock", clock)[1]
            self.assertEqual("(rough guess)" in out, not measured)
            self.assertEqual("few games or people" in out, not measured)
        self.assertNotIn("rough guess", run(1500, "--from", "lichess-blitz", "--to", "maia")[1])
        self.assertEqual([one(r, "lichess-blitz", "maia", "30+0")["measured"] for r in (2100, 2380)], [True, False])
        # There are people under 400, but no games
        both = data(390, "--from", "chesscom-blitz", "--to", "chesscom-rapid", "--to", "maia", "--clock", "3+2")["to"]
        self.assertEqual([got["measured"] for got in both.values()], [True, False])
        self.assertTrue(one(400, "chesscom-blitz", "maia", "3+2")["measured"])

    def test_outside_what_was_measured(self):
        low, high = (one(r, "lichess-blitz", "maia", "1+0") for r in (150, 3400))
        self.assertFalse(low["measured"] or high["measured"])
        self.assertEqual(low["elo"], 600)
        self.assertEqual(one(3400, "lichess-blitz", "maia", "30+20")["elo"], 2600)
        self.assertIn("rough guess", run(150, "--from", "lichess-blitz")[1])
        self.assertIn("rough guess", run(3000, "--from", "chesscom-blitz", "--to", "lichess-blitz")[1])
        out = run(700, "--from", "lichess-blitz", "--to", "chesscom-bullet")[1]
        self.assertRegex(out, r"Chess.com bullet: under 200( \(rough guess\))?\n")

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
        self.assertEqual(margins[0], 75)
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
        for site, lower in ("lichess", 85), ("chesscom", 115):
            have = f"{site}-bullet=1400", f"{site}-rapid=1500"
            got = data(*asking(*have), "--to", f"{site}-blitz")["to"][f"{site}-blitz"]
            self.assertEqual(got["used"], [f"{site}-bullet", f"{site}-rapid"])
            self.assertLess(got["within"], lower - 10)
            self.assertGreater(got["within"], lower - 35)
            each = [one(r, f"{site}-{s}", f"{site}-blitz")["rating"] for r, s in ((1400, "bullet"), (1500, "rapid"))]
            self.assertTrue(min(each) <= got["rating"] <= max(each))
            self.assertEqual(maia("3+2", *have)["used"], [f"{site}-bullet", f"{site}-rapid"])
        # Bullet and rapid are at both ends, and averaging made them worse
        self.assertEqual(data("--from", "lichess-blitz=1500", "--from", "lichess-rapid=1600", "--to", "lichess-bullet")["to"]["lichess-bullet"]["used"], ["lichess-blitz"])

    def test_a_junk_rating_hardly_moves_the_average(self):
        alone = one(1500, "lichess-rapid", "lichess-blitz")
        got = data("--from", "lichess-rapid=1500:50:900", "--from", "lichess-bullet=2400:350:2", "--to", "lichess-blitz")["to"]["lichess-blitz"]
        self.assertLess(abs(got["rating"] - alone["rating"]), 130)
        # And what the other one is corrected by isn't lost
        low = data("--from", "lichess-rapid=800:50:900", "--from", "lichess-bullet=900:350:5", "--to", "maia", "--clock", "3+2")
        self.assertGreater(low["to"]["maia"]["added"], 50)

    def test_what_they_have_is_only_guessed_if_it_has_not_settled(self):
        have = asking("lichess-blitz=1517:48", "lichess-classical=1704:424", "lichess-bullet=1396:113")
        got = data(*have)["to"]
        self.assertNotIn("lichess-blitz", got)
        self.assertEqual(got["lichess-classical"]["used"], ["lichess-blitz"])
        self.assertEqual((got["lichess-bullet"]["used"], got["lichess-bullet"]["rating"]), (["lichess-bullet"], 1396))
        self.assertGreater(got["lichess-bullet"]["within"], 50)
        out = run(*have)[1]
        self.assertIn("Lichess bullet 1396 (deviation 113)", out)
        self.assertIn("from Lichess blitz", out)
        self.assertIn("from that rating itself", out)
        self.assertIn("Lichess bullet 1396 hasn't settled (a deviation of 113), so it counts for less", out)
        self.assertIn("Lichess classical 1704 hasn't settled (a deviation of 424), so it was left out", out)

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
        # Only if both have settled, and only in bullet
        self.assertEqual(maia("1+0", bullet, "chesscom-blitz=1300:200:9")["used"], ["chesscom-bullet"])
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

    def test_maia_uses_both_sites_if_both_have_that_speed(self):
        both = maia("3+2", "lichess-blitz=1517:48", "chesscom-blitz=850:32")
        each = {n: one(r, n, "maia", "3+2")["elo"] for n, r in (("lichess-blitz", 1517), ("chesscom-blitz", 850))}
        self.assertEqual(both["each"], each)
        self.assertAlmostEqual(both["elo"], sum(each.values()) / 2, delta=5)
        unsettled = maia("3+2", "lichess-blitz=1517:48", "chesscom-blitz=850:200")
        self.assertEqual(unsettled["used"], ["lichess-blitz"])
        self.assertNotIn("each", unsettled)
        for ask in (), ("--clock", "3+2"):
            out = run(*asking("lichess-blitz=1517:48", "chesscom-blitz=850:32"), "--to", "maia", *ask)[1]
            self.assertIn(f"from Lichess blitz ({each['lichess-blitz']}) and Chess.com blitz ({each['chesscom-blitz']})", out)
            self.assertIn("more seriously", out)

    def test_only_puzzles_do_not_give_maia(self):
        self.assertNotIn("maia", data("--from", "lichess-puzzle=1800:70")["to"])
        self.assertIn("maia", data("--from", "lichess-puzzle=1800:70", "--from", "lichess-blitz=1500")["to"])


class Profiles(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        folder = lambda site, name: str(Path(d.name) / f"{site}-{name}")
        for site, ratings in ("lichess", {"blitz": {"rating": 1517, "rd": 48, "games": 2612, "last_played": "2026-08-10T10:00:00+00:00"}, "ultraBullet": {"rating": 1900, "rd": 50}}), \
                             ("chesscom", {"rapid": {"rating": 1247, "rd": 53, "last_played": "2026-07-27T10:20:33+00:00"}, "puzzle": {"best": 1800}}):
            Path(folder(site, "someone")).mkdir()
            (Path(folder(site, "someone")) / "profile.json").write_text(json.dumps({"ratings": ratings, "fetched_at": "2027-01-01T10:00:00+00:00"}))
        for name, by in ("player_dir", folder), ("my_accounts", lambda: {"lichess": "someone", "chesscom": "someone"}):
            patch = mock.patch.object(convert_rating, name, by)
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
                           *(((1500, "--from", "lichess-blitz", "--to", "maia", "--clock", clock), "3+2") for clock in ("blitz", "", "0+0", "3"))):
            code, out, err = run(*args)
            self.assertEqual((code, out), (1, ""), args)
            self.assertIn(said, err)
        for rating in 100, 3500:
            self.assertEqual(run(rating, "--from", "lichess-blitz")[0], 0)

    def test_what_was_not_measured(self):
        for name, said in ("fide", "don't guess"), ("FIDE=1500", "don't guess"), ("chesscom-puzzles", "start from a game rating"), ("lichess-blitz=", "isn't like"), ("lichess-blitz=1500:x", "isn't like"), ("lichess-ultrabullet", "lichess-bullet"):
            code, _, err = run(1500, "--from", name)
            self.assertEqual(code, 2)
            self.assertIn(said, err)
        self.assertIn("chesscom-blitz", run(1500, "--from", "fide")[2])
        self.assertIn("don't guess", run(1500, "--from", "lichess-blitz", "--to", "fide")[2])


if __name__ == "__main__":
    unittest.main()
