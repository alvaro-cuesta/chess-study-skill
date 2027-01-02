"""convert_rating.py, on the skill's own tables: they are part of what it needs to get right."""

import contextlib
import csv
import io
import itertools
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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



class SeveralRatings(unittest.TestCase):
    def test_starts_from_the_rating_that_says_most(self):
        got = data("--from", "lichess-blitz=1500:50", "--from", "lichess-rapid=1700:50", "--to", "chesscom-rapid", "--to", "chesscom-blitz", "--to", "lichess-classical")["to"]
        self.assertEqual([got[n]["used"] for n in ("chesscom-rapid", "chesscom-blitz", "lichess-classical")], [["lichess-rapid"], ["lichess-blitz"], ["lichess-rapid"]])
        self.assertEqual(got["chesscom-blitz"]["rating"], data("1500", "--from", "lichess-blitz", "--to", "chesscom-blitz")["to"]["chesscom-blitz"]["rating"])
        self.assertEqual(got["chesscom-blitz"]["within"], 105)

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

    def test_blitz_is_guessed_from_bullet_and_rapid_together(self):
        for site, lower in ("lichess", 85), ("chesscom", 115):
            ask = [x for s in ("bullet=1400", "rapid=1500") for x in ("--from", f"{site}-{s}")]
            got = data(*ask, "--to", f"{site}-blitz")["to"][f"{site}-blitz"]
            self.assertEqual(got["used"], [f"{site}-bullet", f"{site}-rapid"])
            self.assertLess(got["within"], lower - 10)
            one, other = (data(r, "--from", f"{site}-{s}", "--to", f"{site}-blitz")["to"][f"{site}-blitz"]["rating"] for r, s in (("1400", "bullet"), ("1500", "rapid")))
            self.assertTrue(min(one, other) <= got["rating"] <= max(one, other))
            maia = data(*ask, "--to", "maia", "--clock", "3+2")["to"]["maia"]
            self.assertEqual(maia["used"], [f"{site}-bullet", f"{site}-rapid"])
        # Bullet and rapid are at both ends, and averaging made them worse
        self.assertEqual(data("--from", "lichess-blitz=1500", "--from", "lichess-rapid=1600", "--to", "lichess-bullet")["to"]["lichess-bullet"]["used"], ["lichess-blitz"])

    def test_what_they_have_is_only_guessed_if_it_has_not_settled(self):
        have = "--from", "lichess-blitz=1517:48", "--from", "lichess-classical=1704:424", "--from", "lichess-bullet=1396:113"
        got = data(*have)["to"]
        self.assertNotIn("lichess-blitz", got)
        self.assertEqual(got["lichess-classical"]["used"], ["lichess-blitz"])
        self.assertEqual((got["lichess-bullet"]["used"], got["lichess-bullet"]["rating"]), (["lichess-bullet"], 1396))
        self.assertGreater(got["lichess-bullet"]["within"], 50)
        out = run(*have)[1]
        self.assertIn("Lichess bullet 1396 (deviation 113)", out)
        self.assertIn("from Lichess blitz", out)
        self.assertIn("from that rating itself", out)

    def test_maia_starts_from_the_speed_it_will_play(self):
        have = "--from", "lichess-bullet=1400:50", "--from", "lichess-rapid=1650:60", "--to", "maia"
        for clock, used in ("1+0", ["lichess-bullet"]), ("10+0", ["lichess-rapid"]), ("3+2", ["lichess-bullet", "lichess-rapid"]):
            self.assertEqual(data(*have, "--clock", clock)["to"]["maia"]["used"], used, clock)
        got = data(*have)["to"]["maia"]
        self.assertEqual(got["by_clock"]["1+0"], data("1400", "--from", "lichess-bullet", "--to", "maia", "--clock", "1+0")["to"]["maia"]["elo"])
        self.assertEqual(got["used"]["10+0"], ["lichess-rapid"])
        self.assertIsNone(got["within"]["10+0"])
        self.assertRegex(run(*have)[1], r"1\+0, give or take 50 to 100, from Lichess bullet")

    def test_in_bullet_maia_starts_from_blitz_on_lichess(self):
        def used(clock, *have):
            return data(*(x for h in have for x in ("--from", h)), "--to", "maia", "--clock", clock)["to"]["maia"]["used"]
        bullet, blitz = "lichess-bullet=1400:50:900", "lichess-blitz=1600:50:900"
        for clock in "1+0", "2+1", "1+1":
            self.assertEqual(used(clock, bullet, blitz), ["lichess-blitz"], clock)
        self.assertEqual(used("1+0", bullet, "lichess-blitz=1600:200:9"), ["lichess-bullet"], "only if blitz has settled")
        self.assertEqual(used("1+0", bullet, "lichess-rapid=1700:50:900"), ["lichess-bullet"])
        self.assertEqual(used("1+0", bullet, blitz, "chesscom-bullet=900:50:900"), ["lichess-blitz", "chesscom-bullet"])
        got = data("--from", bullet, "--from", blitz)["to"]
        self.assertEqual((got["maia"]["used"]["1+0"], got["maia"]["used"]["3+2"]), (["lichess-blitz"], ["lichess-blitz"]))
        why = "better start than a bullet one"
        self.assertIn(why, run("--from", bullet, "--from", blitz, "--to", "maia", "--clock", "1+0")[1])
        self.assertIn(why, run("1400", "--from", "lichess-bullet", "--to", "maia", "--clock", "2+1")[1])
        self.assertNotIn(why, run("1400", "--from", "lichess-bullet", "--to", "maia", "--clock", "3+2")[1])
        self.assertNotIn(why, run("900", "--from", "chesscom-bullet", "--to", "maia", "--clock", "1+0")[1])

    def test_in_bullet_maia_goes_halfway_between_bullet_and_blitz_on_chesscom(self):
        bullet, blitz = "chesscom-bullet=900:50:900", "chesscom-blitz=1300:50:900"
        def maia(clock, *have):
            return data(*(x for h in have for x in ("--from", h)), "--to", "maia", "--clock", clock)["to"]["maia"]
        for clock in "1+0", "2+1", "1+1":
            each = {n: data(r, "--from", n, "--to", "maia", "--clock", clock)["to"]["maia"]["elo"] for n, r in (("chesscom-bullet", "900"), ("chesscom-blitz", "1300"))}
            got = maia(clock, bullet, blitz)
            self.assertEqual((got["used"], got["each"], got["within"]), (list(each), each, None), clock)
            self.assertAlmostEqual(got["elo"], sum(each.values()) / 2, delta=5)
            self.assertNotIn("usually", got)
        # Only if both have settled, and only in bullet
        self.assertEqual(maia("1+0", bullet, "chesscom-blitz=1300:200:9")["used"], ["chesscom-bullet"])
        self.assertEqual(maia("1+0", "chesscom-bullet=900:300:3", blitz)["used"], ["chesscom-blitz"])
        self.assertEqual(maia("3+2", bullet, blitz)["used"], ["chesscom-blitz"])
        # Each site counts the same, however many ratings of it there are
        three = maia("1+0", bullet, blitz, "lichess-blitz=1900:50:900")
        self.assertEqual(three["used"], ["chesscom-bullet", "chesscom-blitz", "lichess-blitz"])
        self.assertAlmostEqual(three["elo"], (maia("1+0", bullet, blitz)["elo"] + three["each"]["lichess-blitz"]) / 2, delta=10)
        out = run("--from", bullet, "--from", blitz, "--to", "maia", "--clock", "1+0")[1]
        each = maia("1+0", bullet, blitz)["each"]
        self.assertIn(f"from Chess.com bullet ({each['chesscom-bullet']}) and Chess.com blitz ({each['chesscom-blitz']})", out)
        self.assertIn("halfway between what their bullet and their blitz give", out)
        self.assertNotIn("plays more seriously", out)
        everything = run("--from", bullet, "--from", blitz, "--from", "lichess-blitz=1900:50:900", "--to", "maia")[1]
        self.assertRegex(everything, r"1\+0, give or take 50 to 100, from Chess.com bullet \(\d+\), Chess.com blitz \(\d+\) and Lichess blitz \(\d+\)")
        self.assertIn("plays more seriously", everything)
        # With only one of them, it asks for the other
        for ask in (("900", "--from", "chesscom-bullet"), ("1300", "--from", "chesscom-blitz"), ("--from", bullet)):
            self.assertIn("give both", run(*ask, "--to", "maia", "--clock", "1+0")[1])
            self.assertNotIn("give both", run(*ask, "--to", "maia", "--clock", "3+2")[1])
        self.assertNotIn("give both", out)
        self.assertNotIn("start from that one", run("1300", "--from", "chesscom-blitz", "--to", "maia", "--clock", "1+0")[1], "it asks for both")

    def test_maia_uses_both_sites_if_both_have_that_speed(self):
        def maia(deviation):
            return data("--from", "lichess-blitz=1517:48", "--from", f"chesscom-blitz=850:{deviation}", "--to", "maia", "--clock", "3+2")["to"]["maia"]
        both = maia(32)
        each = {n: data(r, "--from", n, "--to", "maia", "--clock", "3+2")["to"]["maia"]["elo"] for n, r in (("lichess-blitz", "1517"), ("chesscom-blitz", "850"))}
        self.assertEqual(both["each"], each)
        self.assertAlmostEqual(both["elo"], sum(each.values()) / 2, delta=5)
        self.assertEqual(maia(200)["used"], ["lichess-blitz"])
        self.assertNotIn("each", maia(200))
        for ask in ((), ("--clock", "3+2")):
            out = run("--from", "lichess-blitz=1517:48", "--from", "chesscom-blitz=850:32", "--to", "maia", *ask)[1]
            self.assertIn(f"from Lichess blitz ({each['lichess-blitz']}) and Chess.com blitz ({each['chesscom-blitz']})", out)
            self.assertIn("plays more seriously", out)

    def test_reads_a_saved_profile(self):
        with tempfile.TemporaryDirectory() as d:
            folder = lambda site, name: str(Path(d) / f"{site}-{name}")
            for site, ratings in ("lichess", {"blitz": {"rating": 1517, "rd": 48, "games": 2612}, "ultraBullet": {"rating": 1900, "rd": 50}}), \
                                 ("chesscom", {"rapid": {"rating": 1247, "rd": 53, "last_played": "2025-12-27T10:20:33+00:00"}, "puzzle": {"best": 1800}}):
                Path(folder(site, "someone")).mkdir()
                (Path(folder(site, "someone")) / "profile.json").write_text(json.dumps({"ratings": ratings, "fetched_at": "2027-01-01T10:00:00+00:00"}))
            with mock.patch.object(convert_rating, "player_dir", folder), \
                    mock.patch.object(convert_rating, "my_accounts", return_value={"lichess": "someone", "chesscom": "someone"}):
                mine = data("--me")
                self.assertEqual(mine["have"], {"lichess-blitz": {"rating": 1517, "deviation": 48, "games": 2612}, "chesscom-rapid": {"rating": 1247, "deviation": 53, "games": None}})
                self.assertEqual(set(data("--player", "lichess:someone")["have"]), {"lichess-blitz"})
                self.assertEqual(data("--me", "--from", "lichess-blitz=1600")["have"]["lichess-blitz"]["rating"], 1600)
                out = run("--me")[1]
                self.assertIn("Chess.com rapid was last played on 2025-12-27", out)
                self.assertNotIn("someone", out)
                code, _, err = run("--player", "lichess:nobody")
            self.assertEqual(code, 1)
            self.assertIn("fetch_user.py lichess:nobody", err)
            with mock.patch.object(convert_rating, "my_accounts", return_value={}):
                self.assertIn("--set-me", run("--me")[2])

    def test_only_puzzles_do_not_give_maia(self):
        self.assertNotIn("maia", data("--from", "lichess-puzzle=1800:70")["to"])

    def test_explains_a_wrong_request(self):
        for args, said in ((("1500", "--from", "lichess-blitz", "--from", "lichess-rapid"), "lichess-blitz=1500"), (("--from", "lichess-blitz"), "lichess-blitz=1500"),
                           (("--from", "maia=1500", "--clock", "3+2"), "maia"), ((), "--from"), (("1500", "--from", "lichess-blitz=1400"), "once")):
            code, _, err = run(*args)
            self.assertEqual(code, 1, args)
            self.assertIn(said, err)
        for wrong in "lichess-blitz=", "lichess-blitz=1500:x", "fide=1500":
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                convert_rating.main(["--from", wrong])


class ConvertRating(unittest.TestCase):
    def test_maias_numbers_are_in_the_same_table_with_a_name_of_their_own(self):
        with open(convert_rating.TABLES / "ratings.csv", encoding="utf-8", newline="") as f:
            names = next(csv.reader(f))
        maias = [n for n in names if n.startswith("maia-")]
        self.assertEqual(names[-len(maias):], maias, "after the ratings")
        self.assertLessEqual({"maia-lichess-3+2", "maia-chesscom-1+0", "maia-chesscom-daily"}, set(maias))
        self.assertFalse([n for n in names if "+" in n and n not in maias])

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
                # In bullet there, Maia's number from blitz is as sure as from bullet, or more
                self.assertEqual((f"{site}-{a}", f"{site}-{b}") in maias, (site, a, b) != ("lichess", "blitz", "bullet"))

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
        for clock, within in ("3+2", None), ("4+0", None), ("1+0", None), ("10+5", 80):
            self.assertEqual(data(*ask, "--clock", clock)["to"]["maia"]["within"], within, clock)
        same, other = (run(*ask, "--clock", k)[1] for k in ("3+2", "10+5"))
        self.assertIn("give or take 50 to 100", same)
        self.assertNotIn("half of the people", same)
        self.assertIn("half of the people are within 80 points", other)
        self.assertIn("rating in the speed that Maia will play", other)
        self.assertNotIn("give or take", other)
        # 10+0 is rapid on both sites, and 5+5 only on Lichess
        self.assertIsNone(data("1500", "--from", "chesscom-blitz", "--to", "maia", "--clock", "5+5")["to"]["maia"]["within"])
        self.assertTrue(data(*ask, "--clock", "5+5")["to"]["maia"]["within"])
        everything = data(*ask)["to"]["maia"]["within"]
        self.assertEqual((everything["3+0"], everything["10+0"]), (None, 80))
        self.assertGreater(everything["daily"], 100)
        out = run(*ask)[1]
        self.assertRegex(out, r"--elo \d+: 3\+0, give or take 50 to 100")
        self.assertRegex(out, r"--elo \d+: 10\+0, half of the people within 80")

    def test_maia_from_another_speed_says_which_way_it_misses_at_both_ends(self):
        def maia(rating, start, clock):
            got = data(rating, "--from", start, "--to", "maia", "--clock", clock)["to"]["maia"]
            return got.get("usually"), got.get("usually_by")
        for rating, start, clock, usual in (("1000", "lichess-rapid", "3+2", ("more", 70)), ("2350", "lichess-rapid", "1+0", ("less", 110)),
                                            ("800", "lichess-bullet", "3+2", ("more", 100)), ("700", "chesscom-bullet", "10+0", ("less", 135)),
                                            ("600", "chesscom-blitz", "15+10", ("less", 50)),
                                            # In bullet on Chess.com, by the moves, and further up than in the rest
                                            ("700", "chesscom-blitz", "1+0", ("more", 140)), ("1350", "chesscom-blitz", "1+0", ("more", 140)),
                                            ("500", "chesscom-rapid", "1+0", ("more", 180)), ("1350", "chesscom-rapid", "1+0", ("more", 180)), ("700", "chesscom-rapid", "2+1", ("more", 60)), ("1350", "chesscom-rapid", "2+1", ("more", 60))):
            self.assertEqual(maia(rating, start, clock), usual, (rating, start, clock))
        for rating, start, clock in (("1000", "lichess-rapid", "10+0"), ("1600", "lichess-rapid", "1+0"), ("1000", "lichess-rapid", "1+0"), ("800", "lichess-blitz", "2+1"), ("1000", "lichess-rapid", "30+0"), ("1000", "lichess-rapid", "daily"),
                                     ("1450", "chesscom-rapid", "2+1"), ("900", "chesscom-blitz", "2+1"), ("1450", "chesscom-blitz", "1+0"), ("1450", "chesscom-rapid", "1+0"), ("900", "chesscom-bullet", "1+0"),
                                     ("700", "lichess-classical", "10+0"), ("500", "chesscom-daily", "10+0"), ("900", "lichess-puzzle", "3+2")):
            self.assertEqual(maia(rating, start, clock), (None, None), (rating, start, clock))
        out = run("1000", "--from", "lichess-rapid", "--to", "maia", "--clock", "3+0")[1]
        self.assertIn("within 80 points (usually about 70 more)", out)
        self.assertIn("lean that way", out)
        out = run("1000", "--from", "lichess-rapid", "--to", "maia")[1]
        self.assertRegex(out, r"3\+0, half of the people within 80 \(usually about 70 more\)")
        self.assertRegex(out, r"1\+0, half of the people within 115\n")
        self.assertRegex(out, r"10\+0, give or take 50 to 100\n")
        self.assertNotIn("lean that way", run("1600", "--from", "lichess-rapid", "--to", "maia")[1])

    def test_maias_misses_are_known_wherever_the_tool_warns(self):
        found = {(a, b.split("-")[1], side) for a, b in itertools.permutations(convert_rating.ALL, 2) if a.split("-")[0] == b.split("-")[0]
                 and {a.split("-")[-1], b.split("-")[-1]} <= {"bullet", "blitz", "rapid"}
                 for level in range(600, 2401, 50) if (side := convert_rating.usually(a, b, level))}
        # On Chess.com the moves say it, by time control (MISSES_IN_BULLET)
        found -= {("chesscom-blitz", "bullet", "more"), ("chesscom-rapid", "bullet", "more")}
        # The moves of low-rated people don't say which way it misses there, whatever their ratings say
        found -= {("lichess-blitz", "bullet", "more"), ("lichess-blitz", "bullet", "less"), ("lichess-rapid", "bullet", "more")}
        self.assertEqual(found, set(convert_rating.MAIA_MISSES))

    def test_two_one_is_not_above_three_two_on_lichess_from_the_middle_up(self):
        for rating in "1400", "1600", "1900":
            fast, slow = (data(rating, "--from", "lichess-blitz", "--to", "maia", "--clock", k)["to"]["maia"]["elo"] for k in ("2+1", "3+2"))
            self.assertLessEqual(fast, slow, rating)

    def test_daily_says_that_it_depends_on_how_much_they_play_it(self):
        for start in "lichess-bullet", "lichess-blitz", "lichess-rapid", "chesscom-rapid", "chesscom-blitz":
            for rating in "700", "1500", "2300":
                self.assertNotIn("usually", data(rating, "--from", start, "--to", "chesscom-daily")["to"]["chesscom-daily"], (start, rating))
                self.assertNotIn("usually", data(rating, "--from", "chesscom-daily", "--to", start)["to"][start], (start, rating))
        depends = "who plays a lot of it"
        for ask in (("1500", "--from", "lichess-blitz"), ("1300", "--from", "chesscom-daily", "--to", "chesscom-rapid"), ("--from", "lichess-blitz=1500:50", "--to", "chesscom-daily")):
            self.assertEqual(run(*ask)[1].count(depends), 1, ask)
        for ask in (("1500", "--from", "lichess-blitz", "--to", "chesscom-blitz"), ("--from", "chesscom-daily=1500:150", "--to", "chesscom-daily")):
            self.assertNotIn(depends, run(*ask)[1], ask)

    def test_daily_suits_also_who_does_not_play_a_lot_of_it(self):
        # Before, the column came only from who was found by their daily games: 1250 and 1310
        for start, rating, usual in ("chesscom-rapid", "1280", 1100), ("lichess-rapid", "1650", 1140):
            self.assertAlmostEqual(data(rating, "--from", start, "--to", "chesscom-daily")["to"]["chesscom-daily"]["rating"], usual, delta=30)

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

    def test_rapid_from_a_low_rapid_on_lichess_is_too_low_on_chesscom(self):
        ask = "--from", "lichess-rapid", "--to", "chesscom-rapid"
        for rating, side in (("950", "more"), ("1100", "more"), ("1150", None), ("1650", None), ("2400", None)):
            self.assertEqual(data(rating, *ask)["to"]["chesscom-rapid"].get("usually"), side, rating)
        self.assertIn("100 to 200 to bullet or to Chess.com's rapid", run("1000", *ask)[1])
        self.assertNotIn("usually", run("400", "--from", "chesscom-rapid", "--to", "lichess-rapid")[1], "the other way it's right")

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
        self.assertNotIn("(usually", run("1700", "--from", "lichess-puzzle")[1])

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
