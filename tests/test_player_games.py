import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import RawServer, TempDirTest, run
import player_games
from fetch_game import FetchError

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
        for g in sorted(self.games.values(), key=lambda g: g["createdAt"]):
            if ((g["status"] == "started") == ongoing and g["createdAt"] >= int(q.get("since", 0))
                    and q.get("perfType", g["speed"]) == g["speed"]):
                yield g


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


class Extract(TempDirTest):
    def test_a_game_in_two_histories_is_seen_from_the_users_side(self):
        Path("knowledge").mkdir()
        Path("knowledge/profile.json").write_text(json.dumps({"accounts": {"lichess": "Zoe"}}))
        for player, color in (("Abe", "white"), ("Zoe", "black")):
            h = player_games.History("lichess", player)
            h.append({"id": "abcd1234", "game_id": "lichess-game-abcd1234", "site": "lichess", "color": color,
                      "url": "https://lichess.org/abcd1234", "date": "2026-01-10T10:00:00+00:00",
                      "file": "games/2026-01.pgn"},
                     '[Event "x"]\n[Site "https://lichess.org/abcd1234"]\n\n1. e4 *')
        self.assertEqual(run(player_games.main, "extract", "abcd1234")[0], 0)
        meta = json.loads(Path("games/lichess-game-abcd1234/meta.json").read_text())
        self.assertEqual(meta["orientation"], "black")


if __name__ == "__main__":
    unittest.main()
