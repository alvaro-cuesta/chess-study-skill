"""data/ratings/measure.py, which makes the measurements behind the table of ratings again."""
import contextlib
import importlib.util
import io
import itertools
import json
import random
import re
import sys
import unittest
from unittest import mock
from xml.etree import ElementTree

from helpers import SCRIPTS, TempDirTest

import progress  # noqa: E402

spec = importlib.util.spec_from_file_location("measure", SCRIPTS.parent / "data/ratings/measure.py")
measure = importlib.util.module_from_spec(spec)
with mock.patch.object(sys, "path", sys.path[:]):
    spec.loader.exec_module(measure)

MOVES = "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Nb8 d4 Nbd7 Nbd2 Bb7 Bc2 Re8 Nf1 Bf8 Ng3 g6 a4 c5 d5 c4"


def pgn(white: int, black: int, clock: str = "180+0", event: str = "Rated Blitz game", headers: str = "") -> str:
    return (f'[Event "{event}"]\n[Site "https://lichess.org/abcd1234"]\n[White "someone"]\n[Black "another"]\n'
            f'[WhiteElo "{white}"]\n[BlackElo "{black}"]\n[TimeControl "{clock}"]\n{headers}\n{MOVES} *\n\n')


class Nothing(measure.Kept):
    """Nothing kept from before, and nothing written."""

    def __init__(self):
        self.found = {}

    def add(self, key, value):
        self.found[key] = value


class Games(unittest.TestCase):
    def sample(self, by="speed", games=2):
        return measure.Sample("lichess", by, games, io.StringIO(), random.Random(1))

    def lichess(self, text, sample):
        ids = itertools.count(1000)
        text = re.sub("abcd1234", lambda _: f"game{next(ids)}", text)
        with mock.patch.object(measure, "urlopen"), mock.patch.object(measure, "unzstd", return_value=[text.encode()]):
            measure.lichess_games(sample, "2026-11", 1, Nothing())
        return [json.loads(line) for line in sample.out.getvalue().splitlines()]

    def test_keeps_the_moves_of_one_side_with_those_before_and_no_names(self):
        rows = self.lichess(pgn(1350, 3000), self.sample())
        self.assertEqual({(r["site"], r["kind"], r["rating"]) for r in rows}, {("lichess", "blitz", 1350)})
        self.assertEqual(len(rows), measure.POSITIONS)
        for r in rows:
            board = measure.chess.Board(r["history"]["fen"])
            for m in r["history"]["moves"]:
                board.push_uci(m)
            self.assertEqual((board.fen(), len(r["history"]["moves"])), (r["fen"], 7))
            self.assertTrue(board.turn)
            self.assertIn(measure.chess.Move.from_uci(r["uci"]), board.legal_moves)
        self.assertNotIn("someone", json.dumps(rows))

    def test_says_how_far_it_got(self):
        with mock.patch.object(progress, "LAST", 0), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.lichess(pgn(1350, 3000) * 3, self.sample())
        self.assertRegex(err.getvalue(), r"bullet 0, blitz 2, rapid 0 of 22 games each; 3 games read; at most \d+ s left")

    def test_stops_at_enough_games_of_a_rating_and_leaves_bots_out(self):
        s = self.sample()
        self.lichess(pgn(1350, 3000) * 5 + pgn(900, 3000, headers='[WhiteTitle "BOT"]\n'), s)
        self.assertEqual({k: n for k, n in s.have.items() if n}, {("blitz", 1200): 2})

    def test_leaves_out_ratings_that_have_not_settled(self):
        moved = lambda white, black: f'[WhiteRatingDiff "{white}"]\n[BlackRatingDiff "{black}"]\n'
        # Ten of each, because it takes either side at random
        rows = self.lichess(pgn(900, 1100, headers=moved("+12", "-80")) * 10 + pgn(1300, 1500, headers=moved("-13", "+5")) * 10, self.sample(games=10))
        self.assertEqual({r["rating"] for r in rows}, {900, 1500})

    def test_by_clock(self):
        rows = self.lichess(pgn(1350, 3000, "120+1", "Rated Bullet game") + pgn(1350, 3000, "61+0"), self.sample("clock"))
        self.assertEqual({r["kind"] for r in rows}, {"2+1"})

    def test_classical_goes_by_its_increment(self):
        event = "Rated Classical game"
        rows = self.lichess(pgn(900, 3000, "1800+0", event) + pgn(1100, 3000, "1800+20", event) + pgn(1300, 3000, "1200+5", event)
                            + pgn(1500, 3000), self.sample("long"))
        self.assertEqual({(r["rating"], r["kind"]) for r in rows}, {(900, "classical+0"), (1100, "classical+10")})


class ChessCom(unittest.TestCase):
    def answer(self, asked):
        def get(url, **_):
            asked.append(url)
            if url.endswith("/players"):
                return {"players": ["first"] if "country/PT" in url else []}
            who = url.split("/player/")[1].split("/")[0]
            return {"games": [{"rated": True, "rules": rules, "time_class": "blitz", "time_control": "180",
                               "url": f"https://www.chess.com/game/live/{who}{i}", "pgn": pgn(900, 3000),
                               "white": {"username": who, "rating": 900}, "black": {"username": f"{who}x", "rating": 3000}}
                              for i, rules in enumerate(["chess", "chess960"])]}
        return get

    def test_takes_rated_games_and_no_names(self):
        s, asked = measure.Sample("chesscom", "speed", 5, io.StringIO(), random.Random(1)), []
        with mock.patch.object(measure, "http_get_json", side_effect=self.answer(asked)), mock.patch.object(measure.time, "sleep"):
            measure.chesscom_games(s, "2026-11", 1, Nothing())
        self.assertEqual({k: n for k, n in s.have.items() if n}, {("blitz", 800): 1})
        self.assertIn("https://api.chess.com/pub/player/first/games/2026/11", asked)
        self.assertNotIn("someone", s.out.getvalue())

    def test_says_how_far_it_got_and_that_it_waits(self):
        answers, asked = self.answer([]), []

        def get(url, **_):
            asked.append(url)
            if len(asked) == 3:
                raise measure.FetchError("HTTP 429 for https://api.chess.com/pub/player/somebody")
            return answers(url)
        with mock.patch.object(measure, "http_get_json", side_effect=get), mock.patch.object(measure.time, "sleep") as sleep, \
                mock.patch.object(progress, "LAST", 0), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            measure.chesscom_games(self.sample(), "2026-11", 1, Nothing())
        self.assertIn(mock.call(60), sleep.call_args_list)
        self.assertRegex(err.getvalue(), r"Chess.com refuses \(HTTP 429\): waiting 60 s, and then asking every 0.7 s")
        self.assertRegex(err.getvalue(), r"blitz \d+.* of 55 games each; \d+ players asked; at most \d+ s left")
        self.assertNotIn("somebody", err.getvalue())

    def test_says_when_it_does_not_answer(self):
        api = measure.ChessCom()
        with mock.patch.object(measure, "http_get_json", side_effect=measure.FetchError("timed out")), mock.patch.object(measure.time, "sleep"), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertIsNone(api.ask("player/somebody"))
        self.assertIn("Chess.com didn't answer (1 in a row, and it stops at 5)", err.getvalue())
        self.assertNotIn("somebody", err.getvalue())

    def test_stops_when_only_the_strongest_are_missing(self):
        def asked_with(lacking):
            s, asked = measure.Sample("chesscom", "clock", 2, io.StringIO(), random.Random(1), only=("10+5",)), []
            s.have.update({("10+5", g): 2 for g in range(400, 2401, 200) if g not in lacking})
            with mock.patch.object(measure, "http_get_json", side_effect=self.answer(asked)), mock.patch.object(measure.time, "sleep"):
                measure.chesscom_games(s, "2026-11", 1, Nothing())
            return asked
        self.assertEqual(asked_with({2400}), [])
        for group in 400, 1400:  # the lowest are common there
            self.assertTrue(any("/games/" in url for url in asked_with({group, 2400})), group)

    def test_finds_who_plays_daily_by_their_opponents(self):
        last = {"date": 1000, "rd": 40}
        stats = {f"chess_{s}": {"last": last | {"rating": r}, "record": {"win": 40, "loss": 0, "draw": 0}}
                 for s, r in (("rapid", 900), ("daily", 1100))}

        def get(url, **_):
            if url.endswith("/stats"):
                return stats if "/other/" in url else {}
            if url.endswith("/players"):
                return {"players": ["first"] if "country/PT" in url else []}
            return {"games": [{"time_class": kind, "white": {"username": "First"}, "black": {"username": who}}
                              for kind, who in (("daily", "Other"), ("rapid", "Not_this"))]}
        with mock.patch.object(measure, "http_get_json", side_effect=get) as asked, mock.patch.object(measure.time, "sleep"), \
                mock.patch.object(measure.time, "time", return_value=1000):
            found = measure.daily_people(measure.ChessCom(), random.Random(1), "2026-11", 1001, Nothing())
        self.assertEqual(found, [{"rapid": 900, "daily": 1100}])
        self.assertEqual(measure.chesscom_speeds(found + [{"blitz": 800, "rapid": 900, "daily": 1100}]), [{"blitz": 800, "rapid": 900}])
        self.assertNotIn("not_this", str(asked.call_args_list))

    def test_stops_when_refused(self):
        refusal = measure.FetchError("HTTP 429 for x")
        with mock.patch.object(measure, "http_get_json", side_effect=refusal) as get, mock.patch.object(measure.time, "sleep"):
            with self.assertRaises(SystemExit):
                measure.chesscom_games(self.sample(), "2026-11", 1, Nothing())
        self.assertEqual(get.call_count, 2)

    def sample(self):
        return measure.Sample("chesscom", "speed", 5, io.StringIO(), random.Random(1))


class GoesOn(TempDirTest):
    """A slow step that was cut goes on from what it had, without asking for it again."""

    def setUp(self):
        super().setUp()
        self.out = self.dir / "out.jsonl"
        patch = mock.patch.object(measure.time, "sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def measure(self, *args, **answers):
        out, err, code = io.StringIO(), io.StringIO(), 0
        with contextlib.ExitStack() as stack:
            for name, how in answers.items():
                stack.enter_context(mock.patch.object(measure, name, side_effect=how))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            try:
                code = measure.main([args[0], *args[1:-1], str(self.out), *args[-1]])
            except SystemExit as e:
                code = 1
                err.write(str(e))
        return code, out.getvalue(), err.getvalue()

    def rows(self):
        return [json.loads(line) for line in self.out.read_text(encoding="utf-8").splitlines()]

    def lichess(self, games, cut=False, *more):
        def unzstd(_):
            yield "".join(pgn(r, 3000).replace("abcd1234", f"game{i:04}") for i, r in enumerate(games)).encode()
            if cut:
                raise measure.DatabaseError("the .zst file is cut short")
        return self.measure("games", "lichess", ["--games", "2", *more], unzstd=unzstd, urlopen=lambda _: mock.MagicMock())

    def test_lichess_games(self):
        code, _, err = self.lichess([900, 1100, 1300], cut=True)
        self.assertEqual(code, 1)
        self.assertIn("again to go on", err)
        before = {r["game"] for r in self.rows()}
        self.assertEqual(before, {"game0000", "game0001"})
        with open(self.out, "a", encoding="utf-8") as f:
            f.write('{"site": "lichess", "ki')  # it was writing when it was killed
        self.assertEqual(self.lichess([900, 1100, 1300, 1310, 1320])[0], 0)
        games = [r["game"] for r in self.rows()]
        self.assertEqual(set(games), before | {"game0002", "game0003"})
        self.assertEqual(len(games), 4 * measure.POSITIONS)

    def test_only_some_time_controls(self):
        def unzstd(_):
            yield "".join(pgn(1350, 3000, c, e).replace("abcd1234", f"game{i:04}") for i, (c, e) in enumerate(
                (("60+0", "Rated Bullet game"), ("180+0", "Rated Blitz game"), ("120+1", "Rated Bullet game"), ("60+0", "Rated Bullet game")))).encode()
        ask = {"unzstd": unzstd, "urlopen": lambda _: mock.MagicMock()}
        code, _, err = self.measure("games", "lichess", ["--by", "clock", "--only", "1+0,2+1"], **ask)
        self.assertEqual(code, 0, err)
        self.assertEqual({r["kind"] for r in self.rows()}, {"1+0", "2+1"})
        code, _, err = self.measure("games", "lichess", ["--by", "clock"], **ask)
        self.assertEqual(code, 1, "the others would be missing from the games already read")
        self.out = self.dir / "another.jsonl"
        code, _, err = self.measure("games", "lichess", ["--by", "clock", "--only", "1+0,7+7"], **ask)
        self.assertEqual((code, self.out.exists()), (1, False))
        self.assertIn("7+7", err)

    def test_what_was_already_read_does_not_count_as_time(self):
        with mock.patch.object(measure, "EVERY", 1):
            self.lichess([900, 1100, 1300, 1500], cut=True)
        kept = measure.Kept(self.out, "games lichess speed", None)
        self.assertGreaterEqual(kept.found["read"], 1)

    def test_the_month_stays_the_same(self):
        self.lichess([900], False, "--month", "2026-10")
        self.assertEqual(measure.Kept(self.out, "games lichess speed", None).month, "2026-10")
        code, _, err = self.lichess([900], False, "--month", "2026-11")
        self.assertEqual(code, 1)
        self.assertIn("2026-10", err)
        code, _, err = self.measure("games", "lichess", ["--by", "clock"])
        self.assertEqual(code, 1)
        self.assertIn("games lichess speed", err)

    def test_never_writes_over_a_file_that_it_cannot_go_on_from(self):
        self.out.write_text("mine", encoding="utf-8")
        code, _, err = self.lichess([900])
        self.assertEqual((code, self.out.read_text(encoding="utf-8")), (1, "mine"))
        self.assertIn("already exists", err)

    def test_a_month_that_lichess_has_not_published(self):
        missing = measure.urllib.error.HTTPError("x", 404, "Not Found", {}, None)
        code, _, err = self.measure("games", "lichess", ["--month", "2026-12"], urlopen=missing)
        self.assertEqual(code, 1)
        self.assertIn("2026-12", err)
        self.assertEqual(self.lichess([900, 1100], False, "--month", "2026-11")[0], 0)
        self.assertEqual(measure.Kept(self.out, "games lichess speed", None).month, "2026-11")

    def test_says_when_the_games_are_gone(self):
        self.lichess([900, 1100, 1300])
        measure.Kept(self.out, "games lichess speed", None).add("read", 2)
        self.out.unlink()
        code, _, err = self.lichess([900, 1100, 1300])
        self.assertEqual(code, 1)
        self.assertIn("is gone", err)

    def chesscom(self, asked, fails=()):
        """First has played Second, and Second has played Third."""
        rivals = {"first": "second", "second": "third", "third": "first"}

        def get(url, **_):
            asked.append(url.split("/pub/")[1])
            if url.endswith("/players"):
                return {"players": ["first"] if "country/PT" in url else []}
            who = url.split("/player/")[1].split("/")[0]
            if who in fails:
                raise fails[who]
            if url.endswith("/stats"):
                last = {"date": measure.time.time(), "rd": 40, "rating": 900}
                return {f"chess_{s}": {"last": last, "record": {"win": 40, "loss": 0, "draw": 0}} for s in ("blitz", "rapid", "daily")}
            return {"games": [{"rated": True, "rules": "chess", "time_class": c, "time_control": "180", "pgn": pgn(900, 1000),
                               "url": f"https://www.chess.com/game/live/{who}{c}", "white": {"username": rivals[who], "rating": 1000},
                               "black": {"username": who, "rating": 900}} for c in ("blitz", "daily")]}
        return get

    def test_chesscom_games(self):
        asked, refused = [], measure.FetchError("HTTP 429 for x")
        code, _, err = self.measure("games", "chesscom", ["--month", "2026-11"], http_get_json=self.chesscom(asked, {"second": refused, "third": refused}))
        self.assertIn("player/second/games/2026/11", asked)
        # Refused only once: there is nobody else to ask for
        code, _, err = self.measure("games", "chesscom", [], http_get_json=self.chesscom(again := []))
        self.assertEqual(code, 0, err)
        self.assertEqual(again, ["player/second/games/2026/11", "player/third/games/2026/11"])
        self.assertEqual({r["game"] for r in self.rows()}, {"firstblitz", "secondblitz", "thirdblitz"})
        self.assertNotIn("second\"", self.out.read_text(encoding="utf-8"))

    def test_people(self):
        good = {"rating": 1500, "games": 100, "rd": 45}

        def lichess(request):
            if request.data is None:
                return mock.MagicMock()
            ids = request.data.decode().split(",")
            sent.append(ids)
            answer = io.BytesIO(json.dumps([{"id": i, "seenAt": measure.time.time() * 1000, "perfs": {"blitz": good, "rapid": good, "puzzle": good | {"rating": 1800}},
                                             "profile": {"links": "chess.com/member/first" if i == "someone" else ""}} for i in ids]).encode())
            return contextlib.nullcontext(answer)
        lost = measure.FetchError("connection lost while downloading x")
        ask = {"urlopen": lichess, "unzstd": lambda _: [pgn(900, 1000).encode()]}
        sent, asked = [], []
        self.measure("people", ["--month", "2026-11"], http_get_json=self.chesscom(asked, {"second": lost, "third": lost}), **ask)
        self.out.unlink()
        again = []
        code, _, err = self.measure("people", [], http_get_json=self.chesscom(again), **ask)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(sent), 1, "Lichess isn't asked again")
        self.assertIn("player/second/stats", again, "a lost connection isn't an answer")
        self.assertFalse([u for u in again if u in asked and "second" not in u])
        found = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(found["both"], [{"lichess": {"blitz": 1500, "rapid": 1500}, "chesscom": {"blitz": 900, "rapid": 900, "daily": 900}, "how": "link"}])
        self.assertEqual(found["daily"], [{"rapid": 900, "daily": 900}] * 3)
        self.assertIn({"rapid": 900, "daily": 900}, found["some daily"], "also who was found in other ways")
        self.assertEqual(found["puzzle"], [{"blitz": 1500, "puzzle": 1800}] * len(found["lichess"]))
        self.assertEqual(found["lichess"][0], {"blitz": 1500, "rapid": 1500})
        self.assertNotIn("first", json.dumps(found))

    def site(self, asked, fails=()):
        """People from 100 to 2300 by name, such as p0700, whose blitz is 100 less than their rapid. Each one plays
        with who is a bit better and a bit worse, and who ends in 50 doesn't play enough."""
        def rating(who, speed):
            return int(who[1:]) + (100 if speed == "rapid" else 0)

        def get(url, **_):
            asked.append(url.split("/pub/")[1])
            if len(asked) in fails:
                raise measure.FetchError("network error for x")
            if url.endswith("/players"):
                return {"players": ["p1000"] if "country/PT" in url else []}
            who = url.split("/player/")[1].split("/")[0]
            if url.endswith("/stats"):
                games = 3 if who.endswith("50") else 40
                return {f"chess_{s}": {"last": {"date": measure.time.time(), "rd": 40, "rating": rating(who, s)},
                                       "record": {"win": games, "loss": 0, "draw": 0}} for s in ("blitz", "rapid")}
            near = [f"p{n:04}" for n in range(int(who[1:]) - 150, int(who[1:]) + 151, 50) if 100 <= n <= 2300]
            return {"games": [{"rated": True, "rules": "chess", "time_class": s, "white": {"username": who.upper(), "rating": rating(who, s)},
                               "black": {"username": p, "rating": rating(p, s)}} for p in near for s in ("blitz", "rapid", "bullet")]}
        return get

    def test_people_of_every_rating_by_either_speed(self):
        asked = []
        code, out, err = self.measure("speeds", ["--month", "2026-11", "--people", "1"], http_get_json=self.site(asked))
        self.assertEqual(code, 0, err)
        found = json.loads(self.out.read_text(encoding="utf-8"))["chesscom"]
        self.assertTrue(all(p["rapid"] - p["blitz"] == 100 for p in found))
        self.assertEqual({p["blitz"] // 200 for p in found} | {p["rapid"] // 200 for p in found}, set(range(13)))
        self.assertEqual(len(found), len({p["blitz"] for p in found}), "nobody twice")
        self.assertEqual(len(asked), len(set(asked)))
        self.assertNotIn("p1", json.dumps(found))
        self.assertIn("blitz", out)

    def test_people_of_every_rating_goes_on_and_adds_to_others(self):
        asked, old = [], self.dir / "old.json"
        old.write_text(json.dumps({"both": [], "chesscom": [{"blitz": 1, "rapid": 2}]}), encoding="utf-8")
        code, _, err = self.measure("speeds", ["--month", "2026-11", "--people", "1"], http_get_json=self.site(asked, range(40, 60)))
        self.assertEqual(code, 1, err)
        code, _, err = self.measure("speeds", ["--people", "1", "--add", str(old)], http_get_json=self.site(again := []))
        self.assertEqual(code, 0, err)
        self.assertFalse(set(again) & set(asked[:39]))
        found = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual((found["both"], found["chesscom"][0]), ([], {"blitz": 1, "rapid": 2}))
        self.assertGreater(len(found["chesscom"]), 10)

    def test_goes_slower_each_time_that_it_is_refused(self):
        refused = measure.FetchError("HTTP 429 for x")
        api = measure.ChessCom()
        with mock.patch.object(measure, "http_get_json", side_effect=[{}, refused, {"a": 1}, refused, {}, {}]) as get:
            self.assertEqual([api.ask("x") for _ in range(4)], [{}, {"a": 1}, {}, {}], "it asks for the same again")
        self.assertTrue(all(c.kwargs == {"retries": 0} for c in get.call_args_list), "network.py would insist too soon")
        waits = [c.args[0] for c in measure.time.sleep.call_args_list]
        self.assertEqual(waits.count(60), 2)
        self.assertEqual([w / waits[0] for w in waits if w != 60], [1, 1, 2, 2, 4, 4])
        with mock.patch.object(measure, "http_get_json", side_effect=refused) as get, self.assertRaises(SystemExit):
            api.ask("x")
        self.assertEqual(get.call_count, 2)

    def test_what_counts_as_refused(self):
        api = measure.ChessCom()
        for said, answer in (("not found (404): https://api.chess.com/pub/player/bob403", {}), ("HTTP 410 for player/x429", {}),
                             ("HTTP 503 for x", None), ("network error for x403", None)):
            with mock.patch.object(measure, "http_get_json", side_effect=measure.FetchError(said)):
                self.assertEqual(api.ask("x"), answer, said)
        self.assertEqual(api.refused, 0)
        with mock.patch.object(measure, "http_get_json", side_effect=measure.FetchError("network error")) as get, self.assertRaises(SystemExit):
            for _ in range(20):
                api.ask("x")
        self.assertLess(get.call_count, 10)


class Ratings(unittest.TestCase):
    def test_only_ratings_that_mean_something(self):
        good = {"rating": 1500, "games": 100, "rd": 45}
        user = {"seenAt": 1000e3, "perfs": {"blitz": good, "rapid": good | {"games": 3}, "bullet": good | {"rd": 200}}}
        self.assertEqual(measure.lichess_ratings(user, 1000), {"blitz": 1500})
        self.assertEqual(measure.lichess_ratings(user, 1000 + 365 * 86400), {})
        self.assertEqual(measure.lichess_ratings(user | {"title": "GM"}, 1000), {"blitz": 1500})
        self.assertEqual(measure.lichess_ratings(user | {"title": "BOT"}, 1000), {}, "an engine account isn't a person")
        stats = {"chess_blitz": {"last": {"rating": 900, "date": 1000, "rd": 40}, "record": {"win": 20, "loss": 9, "draw": 1}},
                 "chess_rapid": {"last": {"rating": 900, "date": 1000, "rd": 40}, "record": {"win": 1, "loss": 0, "draw": 0}}}
        self.assertEqual(measure.chesscom_ratings(stats, 1000), {"blitz": 900})

    def test_a_puzzle_rating_needs_some_puzzles(self):
        for games, got in (50, {"puzzle": 1800}), (49, {}):
            user = {"seenAt": 1000e3, "perfs": {"puzzle": {"rating": 1800, "games": games, "rd": 45}}}
            self.assertEqual(measure.lichess_ratings(user, 1000), got)

    def test_finds_the_link_to_the_other_site(self):
        for links, name in (("https://www.chess.com/member/Some_One", "some_one"), ("chess.com/es/players/x-y-z", "x-y-z"),
                            ("https://example.com", None), (None, None)):
            self.assertEqual(measure.chesscom_link({"profile": {"links": links}}), name)


try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipUnless(np, "numpy isn't installed")
class Fit(unittest.TestCase):
    def test_finds_the_rating_that_predicts_the_moves_best(self):
        ratings = np.linspace(700, 2200, 400)
        # Each move is the most likely for a Maia 200 points above the player
        losses = 1 + ((np.array(measure.ELOS)[None, :] - (ratings + 200)[:, None]) / 1000) ** 2
        poly, _ = measure.curve(ratings, losses)
        for r in (900, 1500, 2100):
            self.assertAlmostEqual(np.polyval(poly, r), r + 200, delta=15)

    def test_matches_ranks(self):
        rng = np.random.default_rng(1)
        a = rng.normal(1500, 300, 2000)
        poly = measure.same_rank(np.stack([a, 0.9 * a + 300 + rng.normal(0, 20, 2000)], 1))
        self.assertAlmostEqual(np.polyval(poly, 1500), 1650, delta=20)

    def test_the_typical_rating_does_not_match_ranks(self):
        rng = np.random.default_rng(1)
        a = rng.normal(1500, 300, 5000)
        b = a + 300 + rng.normal(0, 300, 5000)
        self.assertAlmostEqual(np.polyval(measure.typical(np.stack([a, b], 1)), 900), 1200, delta=40)
        self.assertLess(np.polyval(measure.same_rank(np.stack([a, b], 1)), 900), 1050)

    def world(self, there=0, both_more=0):
        """Chess.com's ratings are 300 lower, rapid is 100 above blitz, and each clock is worth the same. The
        people who play several speeds on Chess.com have `there` more in bullet than that, and the ones on both
        sites have `both_more` more at every speed of Chess.com."""
        rng = np.random.default_rng(2)

        def asked(site, kind, more):
            ratings = np.linspace(500, 2600, 700)
            losses = 1 + ((np.array(measure.ELOS)[None, :] - (ratings + more)[:, None]) / 1000) ** 2
            return ratings, losses, list(range(700))
        found = {"lichess blitz": asked("lichess", "blitz", 50)}
        for clock, speed in measure.SPEED_OF.items():
            up = 100 if speed == "rapid" else 0
            found[f"lichess {clock}"], found[f"chesscom {clock}"] = asked("", "", 50 - up), asked("", "", 350 - up)
        blitz = rng.normal(1500, 300, 1500)
        lichess = [{"blitz": b, "bullet": b, "rapid": b + 100} for b in blitz]
        both = [{"lichess": p, "chesscom": {s: r - 300 + both_more for s, r in p.items()}} for p in lichess[:200]]
        # Classical is 50 above rapid and daily 50 below, and both are worth 150 more than a blitz game
        rare = {s: [{"rapid": b, s: b + more} for b in blitz] for s, more in (("classical", 50), ("daily", -50))}
        # Puzzle ratings are 300 above blitz, give or take as much as people differ: so who has 900 more in
        # puzzles than most people has only 450 more in blitz
        rare["puzzle"] = [{"blitz": b, "puzzle": b + 300 + off} for b, off in zip(blitz, rng.normal(0, 300, 1500))]
        rare["chesscom"] = [{"blitz": b - 300, "bullet": b - 300 + there, "rapid": b - 200} for b in blitz]
        for kind, more in (("lichess classical+0", 50), ("lichess classical+10", 50), ("chesscom daily", 450)):
            found[kind] = asked("", "", more)
        people = mock.Mock(read_text=lambda **_: json.dumps({"lichess": lichess, "both": both} | rare))
        for speed in measure.SPEEDS:
            up = 100 if speed == "rapid" else 0
            found[f"lichess {speed}"], found[f"chesscom {speed}"] = asked("", "", 50 - up), asked("", "", 350 - up)
        return found, people

    def test_the_table_puts_the_signals_together(self):
        found, people = self.world()
        with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
            text = measure.table("people.json", [])
        head, *rows = [line.split(",") for line in text.splitlines()]
        self.assertEqual([r[0] for r in rows], [str(n) for n in range(600, 2401, 100)])
        ratings = next(i for i, name in enumerate(head) if name.startswith("maia-"))
        cells = [int(c) for c in rows[10][:ratings]]
        for got, right in zip(cells, [1600, 1550, 1550, 1650, 1700, 1850, 1250, 1250, 1350, 1300, 1900, 1300], strict=True):
            self.assertAlmostEqual(got, right, delta=45 if right in (1850, 1900) else 20)
        self.assertEqual(head[5:ratings:5] + [head[ratings - 1]], ["lichess-puzzle", "from-lichess-puzzle", "from-chesscom-daily"])
        plays = {name.removeprefix("maia-"): {int(r[0]): r[i] for r in rows} for i, name in enumerate(head) if i >= ratings}
        for name, more in ("lichess-3+2", 0), ("chesscom-3+2", 0), ("lichess-25+0", 150), ("lichess-30+20", 150), ("chesscom-daily", 150):
            for level in 1000, 1400, 1800, 2200:
                self.assertAlmostEqual(int(plays[name][level]), level + more, delta=25, msg=(name, level))
        for level, less in (1000, 80), (1600, 80), (1800, 40), (2000, 0):
            self.assertAlmostEqual(int(plays["lichess-2+1"][level]), int(plays["chesscom-2+1"][level]) - less, delta=35, msg=level)
        self.assertNotIn("lichess-daily", plays)
        self.assertEqual(plays["chesscom-3+2"][600], "", "under 400 there are no games")
        self.assertEqual(plays["lichess-30+20"][2400][:2], "25")

    def test_a_clock_with_few_games_near_a_level_is_left_empty(self):
        found, people = self.world()
        ratings, losses, games = found["lichess 2+1"]
        found["lichess 2+1"] = ratings[ratings >= 900], losses[ratings >= 900], games[-int((ratings >= 900).sum()):]
        with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
            head, *rows = [line.split(",") for line in measure.table("people.json", []).splitlines()]
        few, many = head.index("maia-lichess-2+1"), head.index("maia-lichess-1+0")
        self.assertEqual([bool(r[few]) for r in rows if r[0] in ("800", "900", "1100", "1200")], [False, False, True, True])
        self.assertTrue(all(r[many] for r in rows if r[0] in ("800", "900", "1100", "1200")))

    def test_bullet_on_chesscom_is_mostly_by_who_plays_several_speeds_there(self):
        rows = []
        for there in 0, -100:
            found, people = self.world(there)
            with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
                rows.append(measure.together("people.json", [])["person"](1600))
        change = {k: rows[1][k] - rows[0][k] for k in rows[0]}
        self.assertAlmostEqual(change.pop(("chesscom", "bullet")), -75, delta=5)
        for k, v in change.items():
            self.assertAlmostEqual(v, 0, delta=1, msg=k)

    def test_daily_is_halfway_between_who_plays_a_lot_and_who_does_not(self):
        rows = []
        for less in None, 200:
            found, people = self.world()
            saved = json.loads(people.read_text())
            if less:  # a few people, who count as much as the many
                saved["some daily"] = [{"rapid": p["rapid"], "daily": p["daily"] - less} for p in saved["daily"][:300]]
            with mock.patch.object(measure, "answers", return_value=found), \
                    mock.patch.object(measure, "Path", return_value=mock.Mock(read_text=lambda **_: json.dumps(saved))):
                rows.append(measure.together("people.json", [])["person"](1600))
        change = {k: rows[1][k] - rows[0][k] for k in rows[0]}
        self.assertAlmostEqual(change.pop(("chesscom", "daily")), -100, delta=25)
        self.assertAlmostEqual(change.pop(("from-chesscom", "daily")), -100, delta=25)
        self.assertEqual(set(change.values()), {0})

    def test_who_is_far_from_the_middle_in_daily_is_not_so_far_in_the_rest(self):
        found, people = self.world()
        saved = json.loads(people.read_text())
        off = np.random.default_rng(4).normal(0, 300, len(saved["daily"]))
        saved["daily"] = [{"rapid": p["rapid"], "daily": p["rapid"] + by} for p, by in zip(saved["daily"], off)]
        with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=mock.Mock(read_text=lambda **_: json.dumps(saved))):
            person = measure.together("people.json", [])["person"]
        low, high = (person(level)["from-chesscom", "daily"] for level in (1200, 2000))
        rapid = person(2000)["chesscom", "rapid"] - person(1200)["chesscom", "rapid"]
        self.assertAlmostEqual((high - low) / rapid, 2, delta=0.25, msg="half of what makes daily ratings differ is only daily")

    def test_between_the_sites_bullet_goes_only_by_the_people(self):
        sites = []
        for more in 0, 100:
            found, people = self.world(both_more=more)
            with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
                sites.append(measure.together("people.json", [])["site"])
        for speed, change in ("bullet", -100), ("blitz", -50), ("rapid", -50):
            self.assertAlmostEqual(np.polyval(sites[1][speed], 1300) - np.polyval(sites[0][speed], 1300), change, delta=10, msg=speed)

    def test_people_saved_without_puzzles_give_a_table_without_them(self):
        found, people = self.world()
        saved = json.loads(people.read_text())
        del saved["puzzle"]
        with mock.patch.object(measure, "answers", return_value=found), \
                mock.patch.object(measure, "Path", return_value=mock.Mock(read_text=lambda **_: json.dumps(saved))):
            self.assertNotIn("puzzle", measure.table("people.json", []))

    def test_draws_the_graphs(self):
        with mock.patch.object(sys, "path", sys.path[:]), mock.patch.dict(sys.modules, measure=measure):
            spec = importlib.util.spec_from_file_location("graphs", SCRIPTS.parent / "data/ratings/graphs.py")
            graphs = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(graphs)
        found, people = self.world()
        with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
            signals = measure.together("people.json", [])
        for drawn, lines in ((graphs.of_each_rating(signals, found), 8), (graphs.of_each_speed(signals), 3),
                             (graphs.of_each_site(signals), 12), (graphs.of_each_clock(signals, "lichess"), len(measure.SPEED_OF)),
                             (graphs.of_each_clock(signals, "chesscom"), len(measure.SPEED_OF))):
            svg = ElementTree.fromstring(drawn)
            self.assertEqual(len(svg.findall("{*}polyline")), lines)
            self.assertNotIn("nan", drawn)


if __name__ == "__main__":
    unittest.main()
