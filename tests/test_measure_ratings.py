"""data/ratings/measure.py, which makes the measurements behind the table of ratings again."""
import importlib.util
import io
import json
import random
import sys
import unittest
from unittest import mock
from xml.etree import ElementTree

from helpers import SCRIPTS

spec = importlib.util.spec_from_file_location("measure", SCRIPTS.parent / "data/ratings/measure.py")
measure = importlib.util.module_from_spec(spec)
with mock.patch.object(sys, "path", sys.path[:]):
    spec.loader.exec_module(measure)

MOVES = "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Nb8 d4 Nbd7 Nbd2 Bb7 Bc2 Re8 Nf1 Bf8 Ng3 g6 a4 c5 d5 c4"


def pgn(white: int, black: int, clock: str = "180+0", event: str = "Rated Blitz game", headers: str = "") -> str:
    return (f'[Event "{event}"]\n[Site "https://lichess.org/abcd1234"]\n[White "someone"]\n[Black "another"]\n'
            f'[WhiteElo "{white}"]\n[BlackElo "{black}"]\n[TimeControl "{clock}"]\n{headers}\n{MOVES} *\n\n')


class Games(unittest.TestCase):
    def sample(self, by="speed", games=2):
        return measure.Sample("lichess", by, games, io.StringIO(), random.Random(1))

    def lichess(self, text, sample):
        with mock.patch.object(measure, "urlopen"), mock.patch.object(measure, "unzstd", return_value=[text.encode()]):
            measure.lichess_games(sample, "2026-11", 1)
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

    def test_stops_at_enough_games_of_a_rating_and_leaves_bots_out(self):
        s = self.sample()
        self.lichess(pgn(1350, 3000) * 5 + pgn(900, 3000, headers='[WhiteTitle "BOT"]\n'), s)
        self.assertEqual({k: n for k, n in s.have.items() if n}, {("blitz", 1200): 2})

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
        def get(url):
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
            measure.chesscom_games(s, "2026-11", 1)
        self.assertEqual({k: n for k, n in s.have.items() if n}, {("blitz", 800): 1})
        self.assertIn("https://api.chess.com/pub/player/first/games/2026/11", asked)
        self.assertNotIn("someone", s.out.getvalue())

    def test_finds_who_plays_daily_by_their_opponents(self):
        last = {"date": 1000, "rd": 40}
        stats = {f"chess_{s}": {"last": last | {"rating": r}, "record": {"win": 40, "loss": 0, "draw": 0}}
                 for s, r in (("rapid", 900), ("daily", 1100))}

        def get(url):
            if url.endswith("/stats"):
                return stats if "/other/" in url else {}
            if url.endswith("/players"):
                return {"players": ["first"] if "country/PT" in url else []}
            return {"games": [{"time_class": kind, "white": {"username": "First"}, "black": {"username": who}}
                              for kind, who in (("daily", "Other"), ("rapid", "Not_this"))]}
        with mock.patch.object(measure, "http_get_json", side_effect=get) as asked, mock.patch.object(measure.time, "sleep"), \
                mock.patch.object(measure.time, "time", return_value=1000):
            found = measure.daily_people(measure.ChessCom(), random.Random(1), "2026-11", 1001)
        self.assertEqual(found, [{"rapid": 900, "daily": 1100}])
        self.assertEqual(measure.chesscom_speeds(found + [{"blitz": 800, "rapid": 900, "daily": 1100}]), [{"blitz": 800, "rapid": 900}])
        self.assertNotIn("not_this", str(asked.call_args_list))

    def test_stops_when_refused(self):
        refusal = measure.FetchError("HTTP 429 for x")
        with mock.patch.object(measure, "http_get_json", side_effect=refusal) as get, mock.patch.object(measure.time, "sleep"):
            with self.assertRaises(SystemExit):
                measure.chesscom_games(self.sample(), "2026-11", 1)
        self.assertEqual(get.call_count, 2)

    def sample(self):
        return measure.Sample("chesscom", "speed", 5, io.StringIO(), random.Random(1))


class Ratings(unittest.TestCase):
    def test_only_ratings_that_mean_something(self):
        good = {"rating": 1500, "games": 100, "rd": 45}
        user = {"seenAt": 1000e3, "perfs": {"blitz": good, "rapid": good | {"games": 3}, "bullet": good | {"rd": 200}}}
        self.assertEqual(measure.lichess_ratings(user, 1000), {"blitz": 1500})
        self.assertEqual(measure.lichess_ratings(user, 1000 + 365 * 86400), {})
        stats = {"chess_blitz": {"last": {"rating": 900, "date": 1000, "rd": 40}, "record": {"win": 20, "loss": 9, "draw": 1}},
                 "chess_rapid": {"last": {"rating": 900, "date": 1000, "rd": 40}, "record": {"win": 1, "loss": 0, "draw": 0}}}
        self.assertEqual(measure.chesscom_ratings(stats, 1000), {"blitz": 900})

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

    def world(self, there=0):
        """Chess.com's ratings are 300 lower, rapid is 100 above blitz, and each clock is worth the same. The
        people who play several speeds on Chess.com have `there` more in bullet than that."""
        rng = np.random.default_rng(2)

        def asked(site, kind, more):
            ratings = np.linspace(500, 2200, 150)
            losses = 1 + ((np.array(measure.ELOS)[None, :] - (ratings + more)[:, None]) / 1000) ** 2
            return ratings, losses, list(range(150))
        found = {"lichess blitz": asked("lichess", "blitz", 50)}
        for clock, speed in measure.SPEED_OF.items():
            up = 100 if speed == "rapid" else 0
            found[f"lichess {clock}"], found[f"chesscom {clock}"] = asked("", "", 50 - up), asked("", "", 350 - up)
        blitz = rng.normal(1500, 300, 1500)
        lichess = [{"blitz": b, "bullet": b, "rapid": b + 100} for b in blitz]
        both = [{"lichess": p, "chesscom": {s: r - 300 for s, r in p.items()}} for p in lichess[:200]]
        # Classical is 50 above rapid and daily 50 below, and both are worth 150 more than a blitz game
        rare = {s: [{"rapid": b, s: b + more} for b in blitz] for s, more in (("classical", 50), ("daily", -50))}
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
        row = next(line for line in text.splitlines() if line.startswith("1600,"))
        cells = [int(c) for c in row.split(",")]
        for got, right in zip(cells, [1600, 1550, 1550, 1650, 1700, 1250, 1250, 1350, 1300]):
            self.assertAlmostEqual(got, right, delta=20)
        clock = next(line for line in text.splitlines() if line.startswith("3+2,"))
        for change in clock.split(",")[2].split("/"):
            self.assertAlmostEqual(int(change), 0, delta=20)
        for kind in measure.LONG:
            line = next(line for line in text.splitlines() if line.startswith(f"{kind},"))
            self.assertAlmostEqual(int(line.split(",")[2]), 150, delta=20)

    def test_the_speeds_of_chesscom_are_half_by_who_plays_several_there(self):
        rows = []
        for there in 0, -100:
            found, people = self.world(there)
            with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
                rows.append(measure.together("people.json", [])["person"](1600))
        change = {k: rows[1][k] - rows[0][k] for k in rows[0]}
        self.assertAlmostEqual(change.pop(("chesscom", "bullet")), -50, delta=5)
        for k, v in change.items():
            self.assertAlmostEqual(v, 0, delta=1, msg=k)

    def test_draws_the_graphs(self):
        with mock.patch.object(sys, "path", sys.path[:]), mock.patch.dict(sys.modules, measure=measure):
            spec = importlib.util.spec_from_file_location("graphs", SCRIPTS.parent / "data/ratings/graphs.py")
            graphs = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(graphs)
        found, people = self.world()
        with mock.patch.object(measure, "answers", return_value=found), mock.patch.object(measure, "Path", return_value=people):
            signals = measure.together("people.json", [])
        for drawn, lines in ((graphs.of_each_rating(signals, found), 8), (graphs.of_each_speed(signals), 3),
                             (graphs.of_each_site(signals), 12), (graphs.of_each_clock(signals), len(measure.SPEED_OF))):
            svg = ElementTree.fromstring(drawn)
            self.assertEqual(len(svg.findall("{*}polyline")), lines)
            self.assertNotIn("nan", drawn)


if __name__ == "__main__":
    unittest.main()
