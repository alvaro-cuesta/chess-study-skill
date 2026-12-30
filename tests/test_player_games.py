import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import RawServer, TempDirTest, run
import player_games
from network import FetchError

CHUNKED = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"


class Stream(unittest.TestCase):
    def test_a_download_cut_short_gives_what_arrived_and_then_says_so(self):
        got = []
        with RawServer(CHUNKED + b'8\r\n{"a":1}\n\r\n50\r\n{"b":') as s:
            with self.assertRaisesRegex(FetchError, "connection lost"):
                for game in player_games.stream_ndjson(s.url, None):
                    got.append(game)
        self.assertEqual(got, [{"a": 1}])


class FakeLichess:
    """The two Lichess endpoints that sync uses, over a dictionary of games."""

    def __init__(self):
        self.games = {}
        self.asked = []

    def play(self, gid, created, over=True, speed="rapid"):
        self.games[gid] = {
            "id": gid, "createdAt": created, "speed": speed, "pgn": f"[Event \"{gid}\"]",
            "status": "resign" if over else "started", **({"winner": "white"} if over else {}),
            "players": {"white": {"user": {"id": "me", "name": "Me"}}, "black": {"user": {"id": "x", "name": "X"}}}}

    def stream(self, url, token, body=None):
        self.asked.append((url, body))
        if body is not None:
            yield from [self.games[i] for i in body.split(",") if i in self.games]
            return
        q = dict(player_games.urllib.parse.parse_qsl(player_games.urllib.parse.urlparse(url).query))
        ongoing = q.get("finished") == "false"
        games = sorted(self.games.values(), key=lambda g: g["createdAt"], reverse=q.get("sort") != "dateAsc")
        games = [g for g in games
                 if (g["status"] == "started") == ongoing and g["createdAt"] >= int(q.get("since", 0))
                 and g["speed"] in q.get("perfType", g["speed"]).split(",")]
        yield from games[:int(q.get("max", len(games)))]


class SyncLichess(TempDirTest):
    def setUp(self):
        super().setUp()
        self.site = FakeLichess()
        p = mock.patch("player_games.stream_ndjson", self.site.stream)
        p.start()
        self.addCleanup(p.stop)

    def sync(self):
        h = player_games.History("lichess", "Me")
        new = player_games.sync_lichess(h, None)
        self.assertEqual(set(player_games.History("lichess", "Me").records), set(h.records))
        return new, sorted(h.records)

    def test_a_game_that_was_being_played_at_the_last_sync(self):
        self.site.play("slow", 1000, over=False, speed="correspondence")
        self.site.play("quick", 2000)
        self.assertEqual(self.sync(), (1, ["quick"]))
        self.assertEqual(self.sync(), (0, ["quick"]))  # still being played
        self.site.play("slow", 1000, speed="correspondence")
        self.assertEqual(self.sync(), (1, ["quick", "slow"]))
        self.assertEqual(self.sync(), (0, ["quick", "slow"]))
        self.assertFalse(any(body for _, body in self.site.asked[-2:]))  # nothing left to ask by id

    def test_looking_and_finding_nothing_changes_no_file(self):
        """Or two computers that share data/ would have a conflict each time."""
        self.site.play("one", 1000)
        self.sync()
        state = Path("data/players/lichess-me/history.json")
        state.write_text(old := state.read_text().replace(json.loads(state.read_text())["synced_at"], "long ago"))
        self.sync()
        self.assertEqual(state.read_text(), old)
        self.site.play("two", 2000)
        self.sync()
        self.assertNotIn("long ago", state.read_text())

    def test_one_aborted_meanwhile_is_forgotten(self):
        self.site.play("slow", 1000, over=False)
        self.sync()
        del self.site.games["slow"]
        self.assertEqual(self.sync(), (0, []))
        self.assertEqual(player_games.History("lichess", "Me").state["ongoing"], [])

    def test_a_history_from_before_this_was_tracked_gets_what_it_missed_once(self):
        self.site.play("first", 1000)
        self.site.play("last", 3000)
        self.sync()
        h = player_games.History("lichess", "Me")
        del h.state["ongoing"]
        h.save_state()
        self.site.play("missed", 2000, speed="correspondence")
        self.assertEqual(self.sync(), (1, ["first", "last", "missed"]))
        self.site.asked.clear()
        self.sync()
        self.assertFalse(any("perfType" in url for url, _ in self.site.asked))


class Latest(TempDirTest):
    """Only the latest games now, and the rest with a normal sync."""

    def setUp(self):
        super().setUp()
        self.site = FakeLichess()
        for n in range(1, 7):
            self.site.play(f"g{n}", n * 86_400_000)
        p = mock.patch("player_games.stream_ndjson", self.site.stream)
        p.start()
        self.addCleanup(p.stop)

    def sync(self, *args):
        return run(player_games.main, "sync", "lichess:Me", *args)

    def ids(self):
        return sorted(player_games.History("lichess", "Me").records)

    def test_the_latest_first_and_then_the_rest(self):
        _, out, _ = self.sync("--latest", "2")
        self.assertEqual(self.ids(), ["g5", "g6"])
        self.assertIn("games before 1970-01-06 may be missing", out)
        self.assertIn("before 1970-01-06", run(player_games.main, "list", "lichess:Me")[2])
        _, out, _ = self.sync()
        self.assertEqual(self.ids(), ["g1", "g2", "g3", "g4", "g5", "g6"])
        self.assertIn("4 new, 6 total", out)
        self.assertNotIn("missing", out)
        self.assertNotIn("complete", run(player_games.main, "list", "lichess:Me")[2])
        pgns = "".join(p.read_text() for p in Path("data/players/lichess-me/games").iterdir())
        self.assertEqual(pgns.count("[Event"), 6)

    def test_when_the_latest_are_all_there_are(self):
        self.assertNotIn("missing", self.sync("--latest", "10")[1])

    def test_a_gap_after_a_whole_download(self):
        self.sync()
        self.site.play("g7", 7 * 86_400_000)
        self.assertNotIn("missing", self.sync("--latest", "2")[1])
        for n in (8, 9):
            self.site.play(f"g{n}", n * 86_400_000)
        self.site.play("ga", 10 * 86_400_000)
        self.assertIn("missing", self.sync("--latest", "2")[1])
        self.assertIn("1 new, 10 total", self.sync()[1])

    def test_a_first_download_that_was_stopped_says_so(self):
        def cut(url, token, body=None):
            for n, g in enumerate(self.site.stream(url, token, body)):
                if n == 3:
                    raise FetchError("connection lost")
                yield g

        with mock.patch("player_games.stream_ndjson", cut):
            self.assertEqual(self.sync()[0], 1)
        self.assertIn("the newest games may be missing", run(player_games.main, "list", "lichess:Me")[2])
        h = player_games.History("lichess", "Me")
        h.save_state(last_created_ms=3 * 86_400_000)  # as it saves every 100 games
        self.assertEqual(h.missing(), "the games after 1970-01-04 may be missing")
        self.sync("--latest", "1")
        self.assertEqual(player_games.History("lichess", "Me").missing(),
                         "the games between 1970-01-04 and 1970-01-07 may be missing")
        self.sync()
        self.assertEqual(len(self.ids()), 6)

    def test_reading_while_a_sync_writes(self):
        self.sync("--latest", "2")
        with open("data/players/lichess-me/games.jsonl", "a") as f:
            f.write('{"id": "g1", "da')
        self.assertEqual(self.ids(), ["g5", "g6"])

    def test_one_sync_at_a_time(self):
        with player_games.History("lichess", "Me").only_writer():
            code, _, err = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("another sync of lichess:Me is running", err)
        self.assertEqual(self.sync()[0], 0)
        self.assertFalse(Path("data/players/lichess-me/sync.lock").exists())

    def test_the_latest_of_one_speed(self):
        for n in (1, 3, 5):
            self.site.play(f"g{n}", n * 86_400_000, speed="blitz")
        _, out, _ = self.sync("--latest", "2", "--speed", "blitz")
        self.assertEqual(self.ids(), ["g3", "g5"])
        said = "games of other speeds may be missing, but every blitz game since 1970-01-04 is here"
        self.assertIn(said, out)
        self.assertIn(said, run(player_games.main, "list", "lichess:Me", "--speed", "blitz")[2])
        self.assertIn("but every blitz game is here", self.sync("--latest", "9", "--speed", "Blitz")[1])
        # Having g5 doesn't mean having the games around it.
        self.sync("--latest", "1")
        self.assertEqual(self.ids(), ["g1", "g3", "g5", "g6"])
        self.assertIn("the games before 1970-01-07 may be missing", self.sync("--latest", "1")[1])
        _, out, _ = self.sync()
        self.assertIn("2 new, 6 total", out)
        self.assertNotIn("missing", out)
        self.assertFalse({"partial", "speeds", "picked"} & set(player_games.History("lichess", "Me").state))

    def test_one_speed_after_a_whole_download(self):
        self.sync()
        self.assertNotIn("missing", self.sync("--latest", "2", "--speed", "rapid")[1])
        for n in (7, 8, 9):
            self.site.play(f"g{n}", n * 86_400_000)
        out = self.sync("--latest", "2", "--speed", "rapid,blitz")[1]
        self.assertIn("the games after 1970-01-07 may be missing, but every blitz game since 1970-01-09 is here", out)
        self.assertIn("1 new, 9 total", self.sync()[1])

    def test_daily_and_correspondence_are_the_same(self):
        self.site.play("slow", 500, speed="correspondence")
        self.sync("--latest", "1", "--speed", "daily")
        self.assertEqual(self.ids(), ["slow"])

    def test_what_is_refused(self):
        for args in (("--latest", "0"), ("--latest", "5", "--since", "2026-01-01"), ("--speed", "blitz"),
                     ("--latest", "5", "--speed", "fast")):
            self.assertEqual(self.sync(*args)[0], 2)


def record(gid, date, result="win", color="white", **kw):
    return {"id": gid, "game_id": f"lichess-game-{gid}", "site": "lichess", "url": f"https://lichess.org/{gid}",
            "date": f"{date}T10:00:00+00:00", "variant": "standard", "speed": "rapid", "time_control": "600+0",
            "rated": True, "white": "Me", "black": "X", "color": color, "opponent": "X", "rating": 1500,
            "opponent_rating": 1500, "result": result, "how": "resign", "eco": "B20",
            "opening": "Sicilian Defense: Something", "plies": 60, "clock_end": 100.0,
            "opponent_clock_end": 5.0, "accuracy": 80, "file": "games/2026-01.pgn", **kw}


class Filters(TempDirTest):
    def setUp(self):
        super().setUp()
        h = player_games.History("lichess", "Me")
        for r in (record("a", "2025-12-31"), record("b", "2026-01-05", "loss", speed="blitz"),
                  record("c", "2026-02-10", "draw", "black", opening="French Defense", eco="C00", rated=False),
                  record("d", "2026-11-20", variant="chess960"), record("e", "2026-11-21", "aborted")):
            h.append(r, None)

    def ids(self, *args):
        code, out, err = run(player_games.main, "list", "lichess:Me", "--json", *args)
        self.assertEqual(code, 0, err)
        return "".join(r["id"] for r in json.loads(out))

    def test_filters(self):
        for args, expected in {
            (): "cba",  # newest first, without variants or aborted games
            ("--variant", "all"): "dcba",
            ("--since", "2026-01-05"): "cb",
            ("--since", "2026-1-5"): "cb",
            ("--until", "2026-01-05"): "ba",
            ("--speed", "blitz,bullet"): "b",
            ("--color", "black"): "c",
            ("--result", "loss"): "b",
            ("--opening", "sicilian"): "ba",
            ("--opening", "c00"): "c",
            ("--opponent", "x"): "cba",
            ("--rated-only",): "ba",
            ("--last", "2"): "cb",
            ("--limit", "1"): "c",
        }.items():
            with self.subTest(args):
                self.assertEqual(self.ids(*args), expected)

    def test_time_controls_are_the_same_on_both_sites(self):
        for text, name in (("600", "10+0"), ("600+0", "10+0"), ("180+2", "3+2"), ("15+4", "0.25+4"),
                           ("3 days/move", "3 days/move"), (None, "unknown")):
            self.assertEqual(player_games.time_control(text), name)

    def test_stats_say_which_time_controls_a_speed_mixes(self):
        h = player_games.History("lichess", "Me")
        for i, tc in enumerate(("180+2", "300+3", "180+2", "300")):
            h.append(record(str(i), f"2026-03-0{i + 1}", speed="bullet", time_control=tc), None)
        _, out, _ = run(player_games.main, "stats", "lichess:Me", "--speed", "bullet")
        self.assertIn("time controls: 3+2 (2 games), 5+0 (1), 5+3 (1)", out)
        self.assertEqual(self.ids("--time-control", "3+2"), "20")
        self.assertEqual(self.ids("--time-control", "5+0,5+3"), "31")

    def test_a_date_that_is_not_one_is_refused(self):
        for cmd in ("list", "stats", "sync"):
            code, _, err = run(player_games.main, cmd, "lichess:Me", "--since", "last month")
            self.assertEqual(code, 2)
            self.assertIn("YYYY-MM-DD", err)

    def test_stats(self):
        code, out, _ = run(player_games.main, "stats", "lichess:Me")
        self.assertEqual(code, 0)
        self.assertIn("Overall: 3 games, +1 =1 -1 (score 50% ±58)", out)
        self.assertIn("    Sicilian Defense: 2 games, +1 =0 -1 (score 50% ±71)", out)
        self.assertIn("Left out of the endgames and winning chances: 3 games", out)  # these have no PGN
        self.assertIn("ended with own clock low: 0/3", out)
        self.assertIn("ended with opponent's clock low: 3/3", out)


def pgn(gid, moves, fen=None):
    return (f'[Event "x"]\n[Site "https://lichess.org/{gid}"]\n' + (f'[FEN "{fen}"]\n' if fen else "")
            + f"\n{moves} *")


SHUFFLE = ["Nf3", "Nf6", "Ng1", "Ng8"]


def shuffle(plies, evals):
    """Knights going back and forth, with these evals ({ply: eval})."""
    return " ".join(SHUFFLE[(n - 1) % 4] + (f" {{ [%eval {evals[n]}] [%clk 0:01:00] }}" if n in evals else "")
                    for n in range(1, plies + 1))


class LookInside(unittest.TestCase):
    def look(self, moves, color="white", fen=None, variant="standard"):
        return player_games.look_inside(pgn("a", moves, fen), {"color": color, "variant": variant})

    def chance(self, *args):
        c = self.look(*args)["chance"]
        return c if c is None else round(c)

    def test_evals_in_variations_are_not_the_games(self):
        self.assertEqual(self.chance("1. e4 { [%eval 9] } 1... e5?! $6 { [%eval 1.0,20] } { a (good) move } "
                                     "(1... c5 { [%eval 9] } (1... e6 { [%eval 9] }) 2. Nf3 { [%eval 9] })"), 59)
        self.assertIsNone(self.chance("1. e4 { [%eval 9] } 1... e5 (1... c5 { [%eval 9] })"))

    def test_winning_chances_after_move_10_are_the_players(self):
        moves = shuffle(24, {19: "-9", 20: "1.0", 21: "-9"})
        self.assertEqual(self.chance(moves), 59)
        self.assertEqual(self.chance(moves, "black"), 41)
        self.assertEqual(self.chance(shuffle(20, {20: "#-4"}), "black"), 98)

    def test_a_game_that_ended_before_move_10_counts_with_its_end(self):
        self.assertEqual(self.chance(shuffle(6, {5: "0.0", 6: "1.0"})), 59)
        mate = "1. f3 { [%eval -0.7] } e5 2. g4 { [%eval #-1] } Qh4# { [%eval #0] }"
        self.assertEqual((self.chance(mate), self.chance(mate, "black")), (0, 100))

    def test_no_evals_no_chances(self):
        self.assertIsNone(self.chance(shuffle(24, {})))
        self.assertIsNone(self.chance(shuffle(24, {19: "1.0", 21: "1.0"})))
        self.assertIsNone(self.chance(""))

    def test_an_endgame_starts_when_the_exchange_is_over(self):
        fen = "4k3/8/4p3/3r4/3R4/8/4P3/4K3 w - - 0 1"
        moves = "Rxd5 { [%eval 9] } exd5 { [%eval 0.0] } Kd2 Kd7 Kd3 Kd6"
        entered = {"pawns only": (0, 50.0), "any endgame": (0, 50.0)}
        self.assertEqual(self.look(moves, "white", fen, "fromPosition")["endgames"], entered)

    def test_material_is_the_players(self):
        fen = "4k3/8/8/3r4/3R4/8/4P3/4K3 w - - 0 1"
        for color, balance in (("white", 6), ("black", -6)):
            self.assertEqual(self.look("Rxd5 Ke7 Rd1 Ke8 Rd2", color, fen, "fromPosition")["endgames"],
                             {"rooks": (balance, None), "any endgame": (balance, None)})

    def test_a_type_that_does_not_last_does_not_count(self):
        fen = "4k3/8/8/3r4/3R4/8/4P3/4K3 w - - 0 1"
        self.assertEqual(self.look("Rxd5 Ke7 Rd1 Ke8", "white", fen, "fromPosition")["endgames"], {})

    def test_types(self):
        for pieces, kind in {"6": "pawns only", "R5": "rooks", "B5": "minor pieces", "RN4": "rooks and minor pieces",
                             "Q5": "queens", "QR4": "queens and other pieces", "QN4": "queens and other pieces"}.items():
            seen = self.look("Kg2 Kf8 Kg1 Kg8", "white", f"6k1/p7/8/8/8/8/P7/{pieces}K1 w - - 0 1", "fromPosition")
            with self.subTest(kind):
                self.assertEqual(set(seen["endgames"]), {kind, "any endgame"})

    def test_seven_pieces_are_not_an_endgame(self):
        fen = "rn4k1/8/8/8/8/8/8/RNBN{}K1 w - - 0 1"
        self.assertIn("any endgame", self.look("Kg2 Kg7 Kg1 Kg8", "white", fen.format("2"), "fromPosition")["endgames"])
        self.assertEqual(self.look("Kg2 Kg7 Kg1 Kg8", "white", fen.format("B1"), "fromPosition")["endgames"], {})

    def test_what_cannot_be_replayed_says_so(self):
        self.assertIsNone(self.look("e4 e5 Ke3"))
        self.assertIsNone(self.look("e4", variant="atomic"))


class StatsInside(TempDirTest):
    """stats, over games with their moves."""

    def stats(self, *games):
        h = player_games.History("lichess", "Me")
        for n, (result, moves) in enumerate(games):
            gid = f"game{n:04}"
            h.append(record(gid, f"2026-01-{n + 1:02}", result), pgn(gid, moves))
        code, out, err = run(player_games.main, "stats", "lichess:Me")
        self.assertEqual(code, 0, err)
        return out

    # down to king and pawns against king and pawns, White two pawns behind
    ENDGAME = ("e4 d5 exd5 Qxd5 Qf3 Qxf3 Nxf3 Bg4 Be2 Bxf3 Bxf3 Nc6 Bxc6 bxc6 Nc3 Nf6 Nd5 Nxd5 c4 Nb4 "
               "a3 Nc2 Kd1 Nxa1 b4 Nb3 Bb2 Nxd2 Kxd2 e5 Bxe5 Bxb4 axb4")

    def test_chances_come_with_the_score_of_the_same_games(self):
        out = self.stats(("win", shuffle(20, {20: "0.0"})), ("loss", shuffle(20, {20: "1.0"})),
                         ("loss", shuffle(20, {})), ("loss", "Ke2"))
        self.assertIn("    Sicilian Defense: 4 games, +1 =0 -3 (score 25% ±50)\n"
                      "      after move 10, winning chances 55%; in the same games: "
                      "2 games, +1 =0 -1 (score 50% ±71)", out)
        self.assertIn("Left out of the endgames and winning chances: 1 games", out)
        self.assertIn("  any endgame: 0 games\n  pawns only: 0 games\n  rooks: 0 games\n", out)

    def test_ten_games_get_a_margin(self):
        out = self.stats(*[("win", shuffle(20, {20: ev})) for ev in ["0.0", "1.0"] * 5])
        self.assertIn("winning chances 55% ±3; in the same games: 10 games", out)

    def test_endgames(self):
        out = self.stats(("loss", self.ENDGAME + " Rb8 Ke2 Rb6 Kf3 Rb5"), ("win", shuffle(20, {})))
        self.assertIn("  any endgame: 1 games, +0 =0 -1 (score 0% ±100)\n", out)
        self.assertIn("No winning chances after move 10: none of these games has evals saved", out)
        self.assertNotIn("Left out", out)


class Moves(TempDirTest):
    def rows(self, moves, fen=None, **kw):
        return player_games.move_rows(pgn("a", moves, fen), record("a", "2026-01-02", **{"time_control": "300+3", **kw}))

    def column(self, name, *args, **kw):
        return [r[name] for r in self.rows(*args, **kw)]

    def test_a_row(self):
        moves = ("1. e4 { [%eval 0.0] [%clk 0:05:00] } d5 { [%eval 1.0] [%clk 0:05:00] } "
                 "2. exd5 { [%eval 1.0] [%clk 0:04:53] } Qxd5 { [%eval 1.0] [%clk 0:04:58] }")
        self.assertEqual(self.rows(moves, opponent_rating=1400)[3], {
            "game": "lichess-game-a", "date": "2026-01-02", "speed": "rapid", "time_control": "5+3",
            "opening": "Sicilian Defense: Something", "color": "white", "result": "win", "rating": 1500,
            "opponent_rating": 1400, "mine": False, "at": "2b", "san": "Qxd5", "piece": "queen", "capture": True,
            "recapture": True, "check": False, "legal": 28, "spent": 5.0, "left": 300.0, "pieces": 14,
            "balance": -1, "before": 40.9, "after": 40.9})
        self.assertEqual(self.column("spent", moves), [None, None, 10.0, 5.0])
        self.assertEqual(self.column("recapture", moves), [False, False, False, True])

    def test_chances_are_those_of_whoever_moved(self):
        moves = "1. e4 { [%eval 0.0] } e5 { [%eval 1.0] } 2. Nf3 { [%eval -1.0] } Nc6"
        for color in ("white", "black"):
            self.assertEqual(self.column("before", moves, color=color), [None, 50.0, 59.1, 59.1])
            self.assertEqual(self.column("after", moves, color=color), [50.0, 40.9, 40.9, None])
        self.assertEqual(self.column("mine", moves, color="black"), [False, True, False, True])

    def test_mate_with_and_without_an_eval(self):
        for end in ("Qh4#", "Qh4# { [%eval #0] }"):
            moves = "1. f3 { [%eval -0.7] } e5 { [%eval -0.7] } 2. g4 { [%eval #-1] } " + end
            self.assertEqual((self.column("after", moves)[-1], self.column("check", moves)[-1]), (100.0, True))
        self.assertIsNone(self.column("after", "1. f3 e5 2. g4 Qh4#")[-1])  # not analyzed

    def test_a_move_without_an_eval_leaves_the_next_without_a_before(self):
        self.assertEqual(self.column("before", "1. e4 { [%eval 0.0] } e5 2. Nf3 { [%eval 0.0] }"), [None, 50.0, None])

    def test_time_that_was_given_or_is_not_known(self):
        clocks = "1. e4 { [%clk 0:01:00] } e5 2. Nf3 { [%clk 0:01:15] } Nc6 3. Bc4 { [%clk 0:01:10] }"
        self.assertEqual(self.column("spent", clocks), [None, None, None, None, 8.0])
        self.assertEqual(self.column("spent", clocks, time_control="3 days/move"), [None] * 5)
        self.assertEqual(self.column("left", clocks), [None, None, 60.0, None, 75.0])

    def test_side_lines_are_left_out(self):
        self.assertEqual(self.column("san", "1. e4 e5 (1... c5 { [%eval 9] } 2. Nf3) 2. Nc3"), ["e4", "e5", "Nc3"])

    def test_a_position_with_black_to_move(self):
        rows = self.rows("30... Kd7 31. Kd2", "4k3/8/8/8/8/8/8/R3K3 b - - 0 30", variant="fromPosition")
        self.assertEqual([(r["at"], r["mine"], r["balance"], r["pieces"]) for r in rows],
                         [("30b", False, -5, 1), ("31w", True, 5, 1)])

    def test_what_cannot_be_replayed(self):
        self.assertIsNone(self.rows("1. Ke2"))
        self.assertIsNone(self.rows("1. e4", variant="atomic"))

    def history(self, plies=4):
        h = player_games.History("lichess", "Me")
        h.append(record("game0001", "2026-01-01", color="black"), pgn("game0001", shuffle(plies, {1: "0.0"})))
        h.append(record("game0002", "2026-01-02"), pgn("game0002", shuffle(plies, {})))
        h.append(record("game0003", "2026-01-03"), pgn("game0003", "Ke2"))

    def test_the_command(self):
        self.history()
        code, out, err = run(player_games.main, "moves", "lichess:Me")
        self.assertEqual(code, 0, err)
        self.assertEqual([(r["game"][-1], r["san"]) for r in map(json.loads, out.splitlines())],
                         [(g, m) for g in "12" for m in SHUFFLE])
        self.assertIn("8 moves from 2 games (0 with clocks, 1 with evals); left out 1 that", err)
        _, out, _ = run(player_games.main, "moves", "lichess:Me", "--color", "black")
        self.assertEqual({json.loads(l)["game"] for l in out.splitlines()}, {"lichess-game-game0001"})

    def test_whoever_reads_it_can_stop_early(self):
        self.history(plies=2000)
        p = subprocess.Popen([sys.executable, player_games.__file__, "moves", "lichess:Me"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdout.readline()
        p.stdout.close()
        err = p.stderr.read()
        p.stderr.close()
        self.assertEqual((p.wait(), err), (0, b""))


class FindPgns(TempDirTest):
    def test_each_site_and_a_missing_file(self):
        Path("games").mkdir()
        chesscom = '[Event "x"]\n[White "A"]\n[Black "B"]\n[UTCDate "2026.01.02"]\n[UTCTime "03:04:{}"]\n\n1. {} *'
        Path("games/m.pgn").write_text("\n\n".join([
            pgn("aaaaaaaa", "e4"), pgn("game/bbbbbbbb", "d4"), '[Event "x"]\n[GameId "cccccccc"]\n\n1. c4 *',
            chesscom.format("05", "f4"), chesscom.format("59", "g4")]) + "\n\n")
        rows = [{"id": i, "site": "lichess", "file": "games/m.pgn"} for i in ("aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd")]
        rows += [{"id": "1", "site": "chesscom", "file": "games/m.pgn", "white": "A", "black": "B",
                  "date": "2026-01-02T03:04:59+00:00"}, {"id": "eeeeeeee", "site": "lichess", "file": "games/none.pgn"}]
        found = player_games.find_pgns(".", rows)
        self.assertEqual({i: p.split()[-2] for i, p in found.items()},
                         {"aaaaaaaa": "e4", "bbbbbbbb": "d4", "cccccccc": "c4", "1": "g4"})

    def test_a_chesscom_opponent_who_changed_their_name(self):
        def text(white, black, moves):
            return (f'[Event "x"]\n[Site "Chess.com"]\n[White "{white}"]\n[Black "{black}"]\n'
                    f'[UTCDate "2026.01.02"]\n[UTCTime "10:00:00"]\n\n{moves} *')

        def row(gid, black):
            return record(gid, "2026-01-02", site="chesscom", white="Me", black=black, file="x.pgn")
        Path("x.pgn").write_text(text("Me", "OldName", "1. e4") + "\n\n" + text("X", "Y", "1. c4") + "\n")
        found = player_games.find_pgns(".", [row("1", "NewName")])
        self.assertIn("1. e4", found["1"])
        # Daily games can start in the same second: then the name of one player isn't enough.
        Path("x.pgn").write_text(text("Me", "OldName", "1. e4") + "\n\n" + text("Me", "Z", "1. d4") + "\n")
        found = player_games.find_pgns(".", [row("1", "NewName"), row("2", "Z")])
        self.assertEqual(list(found), ["2"])


class Records(unittest.TestCase):
    def test_plies_and_clocks_from_a_pgn(self):
        pgn = ('[Event "1. x"]\n\n1. e4 {[%clk 0:09:59]} 1... e5 {[%clk 0:09:58.5]} 2.Nf3 (2. d4 exd4) 2...Nc6 $1 '
               '{see 5. O-O} 3. O-O {[%clk 1:00:01]} 1-0')
        self.assertEqual(player_games.count_plies(pgn), 5)
        self.assertEqual(player_games.clock_ends(pgn), (3601, 598.5))

    def test_opening_family(self):
        for name, family in {"Sicilian Defense: Najdorf": "Sicilian Defense",
                             "Queen's Gambit Declined": "Queen's Gambit", "Ruy Lopez: Closed": "Ruy Lopez",
                             None: None}.items():
            self.assertEqual(player_games.opening_family(name), family)

    def test_every_way_a_lichess_game_can_end_has_a_name(self):
        finished = ("aborted mate resign stalemate timeout draw outoftime cheat noStart unknownFinish "
                    "insufficientMaterialClaim variantEnd")  # GameStatusName in Lichess's API docs
        self.assertEqual(set(finished.split()) - set(player_games.LICHESS_STATUS), set())
        self.assertEqual(player_games.LICHESS_STATUS["insufficientMaterialClaim"], "insufficient")

    def test_chesscom_results(self):
        def rec(mine, theirs):
            r = player_games.chesscom_record(
                {"white": {"username": "Me", "result": mine}, "black": {"username": "X", "result": theirs},
                 "url": "https://www.chess.com/game/daily/12", "rules": "chess", "end_time": 0,
                 "time_control": "1/259200", "pgn": '[UTCDate "2026.01.02"]\n[UTCTime "03:04:05"]\n\n1. e4 1-0'},
                "me", "2026-01")
            return r["result"], r["how"], r["game_id"], r["time_control"], r["date"]
        rest = ("chesscom-daily-12", "3 days/move", "2026-01-02T03:04:05+00:00")
        self.assertEqual(rec("win", "checkmated"), ("win", "mate", *rest))
        self.assertEqual(rec("timeout", "win"), ("loss", "outoftime", *rest))
        self.assertEqual(rec("agreed", "agreed"), ("draw", "agreed", *rest))


class SyncChesscom(TempDirTest):
    def test_the_last_two_months_are_fetched_again_and_nothing_is_doubled(self):
        months = {"2026/01": [1], "2026/02": [2]}

        def game(n):
            return {"url": f"https://www.chess.com/game/live/{n}", "rules": "chess", "time_class": "rapid",
                    "time_control": "600", "end_time": n, "pgn": f'[Event "{n}"]\n\n1. e4 1-0',
                    "white": {"username": "Me", "result": "win"}, "black": {"username": "X", "result": "resigned"}}

        def api(url):
            if url.endswith("/archives"):
                return {"archives": [url.replace("archives", m) for m in months]}
            asked.append(url[-7:])
            return {"games": [game(n) for n in months[url[-7:]]]}

        asked = []
        with mock.patch("player_games.http_get_json", api):
            self.assertEqual(run(player_games.main, "sync", "chesscom:Me")[0], 0)
            state = Path("data/players/chesscom-me/history.json")
            state.write_text(old := state.read_text().replace(json.loads(state.read_text())["synced_at"], "long ago"))
            run(player_games.main, "sync", "chesscom:Me")
            self.assertEqual(state.read_text(), old)  # it goes back a month and returns: nothing new
            months["2026/02"].append(3)
            asked.clear()
            _, out, _ = run(player_games.main, "sync", "chesscom:Me")
        self.assertIn("1 new, 3 total", out)
        # The month before too: Chess.com can take a day to add a game to its archive.
        self.assertEqual(asked, ["2026/01", "2026/02"])
        folder = Path("data/players/chesscom-me")
        self.assertEqual(len((folder / "games.jsonl").read_text().splitlines()), 3)
        self.assertEqual((folder / "games/2026-02.pgn").read_text().count("[Event"), 2)

        # Only the latest, in another folder: whole months from the newest, and then the rest.
        months = {"2025/12": [4], **months}
        Path("other").mkdir()
        with mock.patch("player_games.http_get_json", api), \
                mock.patch("player_games.player_dir", lambda *a: "other"):
            _, out, _ = run(player_games.main, "sync", "chesscom:Me", "--latest", "1")
            self.assertIn("2 new, 2 total", out)
            self.assertIn("may be missing", out)
            _, out, _ = run(player_games.main, "sync", "chesscom:Me")
        self.assertIn("2 new, 4 total", out)
        self.assertNotIn("missing", out)

        # Of one speed: it goes on until there are enough of that speed.
        Path("third").mkdir()
        with mock.patch("player_games.http_get_json", api), \
                mock.patch("player_games.player_dir", lambda *a: "third"):
            _, out, _ = run(player_games.main, "sync", "chesscom:Me", "--latest", "1", "--speed", "blitz")
        self.assertIn("4 new, 4 total", out)
        self.assertNotIn("missing", out)


class Extract(TempDirTest):
    def test_a_game_in_two_histories_is_seen_from_the_users_side(self):
        Path("data/knowledge").mkdir(parents=True)
        Path("data/knowledge/profile.json").write_text(json.dumps({"accounts": {"lichess": "Zoe"}}))
        for player, color in (("Abe", "white"), ("Zoe", "black")):
            h = player_games.History("lichess", player)
            h.append({"id": "abcd1234", "game_id": "lichess-game-abcd1234", "site": "lichess", "color": color,
                      "url": "https://lichess.org/abcd1234", "date": "2026-01-10T10:00:00+00:00",
                      "file": "games/2026-01.pgn"},
                     '[Event "x"]\n[Site "https://lichess.org/abcd1234"]\n\n1. e4 *')
        self.assertEqual(run(player_games.main, "extract", "abcd1234")[0], 0)
        meta = json.loads(Path("data/games/lichess-game-abcd1234/meta.json").read_text())
        self.assertEqual(meta["orientation"], "black")

    def test_a_lichess_game_that_a_player_left_says_so(self):
        h = player_games.History("lichess", "Abe")
        for gid, how in (("abcd1234", "abandoned"), ("efgh5678", "outoftime")):
            h.append({"id": gid, "game_id": f"lichess-game-{gid}", "site": "lichess", "color": "white", "how": how,
                      "url": f"https://lichess.org/{gid}", "date": "2026-01-10T10:00:00+00:00",
                      "file": "games/2026-01.pgn"},
                     f'[Event "x"]\n[Site "https://lichess.org/{gid}"]\n[Termination "Time forfeit"]\n\n1. e4 1-0')
        self.assertEqual(run(player_games.main, "extract", "abcd1234", "efgh5678")[0], 0)
        said = [Path(f"data/games/lichess-game-{gid}/source.pgn").read_text() for gid in ("abcd1234", "efgh5678")]
        self.assertIn('[Termination "Abandoned"]', said[0])
        self.assertIn('[Termination "Time forfeit"]', said[1])


if __name__ == "__main__":
    unittest.main()
