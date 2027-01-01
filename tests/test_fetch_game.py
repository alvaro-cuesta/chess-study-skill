import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, run
import fetch_game
from network import FetchError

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
        (code, _, _), tokens = self.fetch(FetchError("HTTP 403 for x"), PGN)
        self.assertEqual((code, tokens), (0, [None, "secret"]))

    def test_a_failure_says_which_scope_the_token_needs(self):
        missing = FetchError("not found (404): x")
        (code, _, err), _ = self.fetch(missing, FetchError("HTTP 403 for x"))
        self.assertEqual(code, 1)
        self.assertIn("not found (404)", err)
        self.assertIn("study:read", err)

    def test_other_failures_do_not_blame_the_token(self):
        for why in ("blocked (HTTP 403 from a proxy) for x", "network error for x"):
            with self.subTest(why):
                (code, _, err), tokens = self.fetch(FetchError(why))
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
            with self.subTest(raw), self.assertRaises(FetchError):
                fetch_game.parse_ref(raw)

    def test_the_link_of_a_puzzle_leads_to_its_tool(self):
        with self.assertRaisesRegex(FetchError, "use puzzles.py"):
            fetch_game.parse_ref("https://lichess.org/training/0XnGM")

    def test_chesscom_event_links_point_to_the_lichess_broadcast(self):
        # The round number was taken for a game id: "04" was looked up as live game 4.
        with self.assertRaisesRegex(FetchError, "lichess.org/api/broadcast/search"):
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

    def test_the_best_moves_of_lichess_are_kept_apart_from_the_game(self):
        analysis = [{"eval": 20}, {"eval": 30},
                    {"eval": -120, "best": "g1f3", "variation": "Nf3 Nc6",
                     "judgment": {"name": "Mistake", "comment": "Mistake. Nf3 was best."}},
                    {"mate": 3, "best": "b8c6", "variation": "Nc6", "judgment": {"name": "Blunder"}}]
        game = {"pgn": PGN, "status": "resign", "moves": "e4 e5 Ke2 Ke7", "analysis": analysis}
        with mock.patch("fetch_game.http_get", return_value=json.dumps(game)):
            run(fetch_game.main, "abcd1234", "--into", "data/games")
        folder = Path("data/games/lichess-game-abcd1234")
        self.assertEqual(json.loads((folder / "engine/lichess.json").read_text()), [
            {"at": "2w", "move": "Ke2", "judgment": "mistake", "eval_before": "+0.30", "eval_after": "-1.20",
             "best": "Nf3", "line": "Nf3 Nc6"},
            {"at": "2b", "move": "Ke7", "judgment": "blunder", "eval_before": "-1.20", "eval_after": "#3",
             "best": "Nc6", "line": "Nc6"}])
        self.assertNotIn("Nf3", (folder / "source.pgn").read_text())

    def test_marks_are_numbered_from_the_position_the_game_starts_in(self):
        marks = fetch_game.lichess_marks({"initialFen": "4k3/8/8/8/8/8/8/4K2R b - - 0 30", "moves": "Kd7 Rh8",
                                          "analysis": [{"eval": 500, "judgment": {"name": "Blunder"}}, {"eval": 510}]})
        self.assertEqual([(m["at"], m["eval_before"]) for m in marks], [("30b", None)])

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
                raise FetchError("not found")
            if "/callback/daily/" in url:
                return {"game": {"endTime": 1772600000, "pgnHeaders": {"White": "Zoe", "Black": "Abe",
                                                                      "Date": "2026.01.20"}}}
            return {"games": [{"url": "https://www.chess.com/game/daily/12", "pgn": PGN}]
                    if url.endswith("/zoe/games/2026/03") else [{"url": "https://www.chess.com/game/daily/912"}]}

        with mock.patch("fetch_game.http_get_json", api):
            self.assertEqual(fetch_game.fetch(("chesscom", "any", "12"), None),
                             ("chesscom-daily-12", PGN, "https://www.chess.com/game/daily/12", []))
        self.assertEqual(len(asked), 3)


if __name__ == "__main__":
    unittest.main()
