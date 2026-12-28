import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import RawServer, TempDirTest, run
import fetch_game

HEAD = b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n"


class Network(unittest.TestCase):
    def failure(self, answer, hold=False):
        with RawServer(answer, hold) as s, mock.patch("fetch_game.TIMEOUT", 0.3):
            with self.assertRaises(fetch_game.FetchError) as e:
                fetch_game.http_get_json(s.url)
        return str(e.exception)

    def test_lost_connections_are_reported_and_not_blamed_on_a_blocked_domain(self):
        for name, answer, hold in (("dropped before answering", b"", False),
                                   ("cut short", HEAD + b'{"a":', False),
                                   ("stalled before answering", b"", True),
                                   ("stalled halfway", HEAD + b'{"a":', True)):
            with self.subTest(name):
                message = self.failure(answer, hold)
                self.assertIn("connection lost", message)
                self.assertNotIn("allowlist", message)

    def test_an_answer_that_is_not_json(self):
        self.assertIn("JSON", self.failure(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\n<html>"))


    def test_the_reason_for_a_bad_request_is_shown(self):
        body = b"bad request: speeds: Invalid speed"
        self.assertIn("Invalid speed", self.failure(
            b"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body)))


class Study(TempDirTest):
    def fetch(self, *answers):
        with mock.patch.dict("os.environ", LICHESS_TOKEN="secret"), \
                mock.patch("fetch_game.http_get", side_effect=answers) as get:
            result = run(fetch_game.main, "https://lichess.org/study/AbCdEfGh")
        return result, [c.kwargs.get("token") for c in get.call_args_list]

    def test_a_public_study_is_asked_for_without_the_token(self):
        # Lichess refuses a token without the study:read scope, even for a public study.
        (code, _, _), tokens = self.fetch(PGN)
        self.assertEqual((code, tokens), (0, [None]))

    def test_the_token_is_tried_when_a_study_is_not_public(self):
        (code, _, _), tokens = self.fetch(fetch_game.FetchError("HTTP 403 for x"), PGN)
        self.assertEqual((code, tokens), (0, [None, "secret"]))

    def test_a_failure_says_which_scope_the_token_needs(self):
        missing = fetch_game.FetchError("not found (404): x")
        (code, _, err), _ = self.fetch(missing, fetch_game.FetchError("HTTP 403 for x"))
        self.assertEqual(code, 1)
        self.assertIn("not found (404)", err)
        self.assertIn("study:read", err)

    def test_other_failures_do_not_blame_the_token(self):
        for why in ("blocked (HTTP 403 from a proxy) for x", "network error for x"):
            with self.subTest(why):
                (code, _, err), tokens = self.fetch(fetch_game.FetchError(why))
                self.assertEqual((code, tokens), (1, [None]))
                self.assertNotIn("study:read", err)


class ParseRef(unittest.TestCase):
    def test_accepted_forms(self):
        game = ("lichess", "game", "abcd1234")
        for raw, expected in {
            "abcd1234": game, "abcd1234wxyz": game, "lichess:abcd1234": game,
            "https://lichess.org/abcd1234": game, "https://lichess.org/abcd1234wxyz/black#23": game,
            "lichess.org/abcd1234/white": game, "https://lichess.org/game/export/abcd1234.pgn?x=1": game,
            "https://lichess.org/embed/game/abcd1234?theme=auto": game,
            "https://lichess.org/study/AbCdEfGh": ("lichess", "study", "AbCdEfGh", None),
            "https://lichess.org/study/AbCdEfGh/IjKlMnOp#5": ("lichess", "study", "AbCdEfGh", "IjKlMnOp"),
            "https://lichess.org/broadcast/a-tour/round-1/AbCdEfGh/IjKlMnOp":
                ("lichess", "broadcast", "AbCdEfGh", "IjKlMnOp"),
            "123456789": ("chesscom", "any", "123456789"),
            "chesscom:daily:123": ("chesscom", "daily", "123"),
            "https://www.chess.com/game/live/123?move=4": ("chesscom", "live", "123"),
            "https://www.chess.com/analysis/game/daily/123?tab=review": ("chesscom", "daily", "123"),
            "https://www.chess.com/game/123": ("chesscom", "any", "123"),
            "https://www.chess.com/live#g=123": ("chesscom", "live", "123"),
        }.items():
            with self.subTest(raw):
                self.assertEqual(fetch_game.parse_ref(raw), expected)

    def test_links_that_are_not_games(self):
        for raw in ("https://lichess.org/analysis/standard/8/8/8/8/8/4k3/4p3/4K3_w_-_-_0_1",
                    "https://lichess.org/analysis/pgn/e4?color=black", "https://lichess.org/training/pin",
                    "https://lichess.org/@/someone", "https://lichess.org", "https://example.com/abcd1234",
                    "https://www.chess.com/member/someone", "https://www.chess.com/games/view/123",
                    "not a game", "lichess:123"):
            with self.subTest(raw), self.assertRaises(fetch_game.FetchError):
                fetch_game.parse_ref(raw)

    def test_chesscom_event_links_point_to_the_lichess_broadcast(self):
        # The round number was taken for a game id: "04" was looked up as live game 4.
        with self.assertRaisesRegex(fetch_game.FetchError, "lichess.org/api/broadcast/search"):
            fetch_game.parse_ref("https://www.chess.com/events/2026-some-open/04/Doe_Zoe-Roe_Abe")


PGN = '[White "Zoe"]\n[Black "Abe"]\n\n1. e4 {[%eval 0.2]} *'


class SaveInto(TempDirTest):
    def fetch(self, raw, pgn=PGN, status="resign"):
        with mock.patch("fetch_game.http_get", return_value=json.dumps({"pgn": pgn, "status": status})):
            code, out, err = run(fetch_game.main, raw, "--into", "data/games")
        self.assertEqual(code, 0, err)
        return json.loads((Path(out.strip()) / "meta.json").read_text())

    def test_folder_metadata_and_inputs(self):
        self.fetch("abcd1234")
        meta = self.fetch("https://lichess.org/abcd1234")
        self.assertEqual(Path("data/games/lichess-game-abcd1234/source.pgn").read_text(), PGN + "\n")
        self.assertEqual((meta["id"], meta["url"], meta["has_evals"], meta["inputs"]),
                         ("lichess-game-abcd1234", "https://lichess.org/abcd1234", True,
                          ["abcd1234", "https://lichess.org/abcd1234"]))
        self.assertNotIn("orientation", meta)

    def test_a_player_who_left_did_not_run_out_of_time(self):
        # Lichess's PGN says "Time forfeit" for both; only its JSON tells them apart.
        for status, how in (("timeout", "Abandoned"), ("outoftime", "Time forfeit")):
            with self.subTest(status):
                self.fetch("abcd1234", '[Termination "Time forfeit"]\n' + PGN, status)
                self.assertIn(f'[Termination "{how}"]', Path("data/games/lichess-game-abcd1234/source.pgn").read_text())

    def test_orientation_from_the_link_or_the_users_side(self):
        self.assertEqual(self.fetch("https://lichess.org/abcd1234/black#4")["orientation"], "black")
        Path("data/knowledge").mkdir(parents=True)
        Path("data/knowledge/profile.json").write_text('{"accounts": {"lichess": "abe"}}')
        self.assertEqual(self.fetch("efgh5678")["orientation"], "black")
        Path("data/knowledge/profile.json").write_text('{"accounts": {"lichess": "zoe"}}')
        self.assertEqual(self.fetch("ijkl9012")["orientation"], "white")


class ChessCom(unittest.TestCase):
    def test_finds_the_game_in_the_archive_of_the_month_it_ended(self):
        asked = []

        def api(url, token=None):
            asked.append(url)
            if "/callback/live/" in url:
                raise fetch_game.FetchError("not found")
            if "/callback/daily/" in url:
                return {"game": {"endTime": 1772600000, "pgnHeaders": {"White": "Zoe", "Black": "Abe",
                                                                      "Date": "2026.01.20"}}}
            return {"games": [{"url": "https://www.chess.com/game/daily/12", "pgn": PGN}]
                    if url.endswith("/zoe/games/2026/03") else [{"url": "https://www.chess.com/game/daily/912"}]}

        with mock.patch("fetch_game.http_get_json", api):
            self.assertEqual(fetch_game.fetch(("chesscom", "any", "12"), None),
                             ("chesscom-daily-12", PGN, "https://www.chess.com/game/daily/12"))
        self.assertEqual(len(asked), 3)


if __name__ == "__main__":
    unittest.main()
