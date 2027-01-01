import json
import re
import unittest
from unittest import mock

from helpers import TempDirTest, fake_engines, run
import chess
import chesskit
import eval_position
import engines

POSITION = ("--fen", chess.STARTING_FEN, "--depth", 1)
START = (*POSITION, "--engine", "stockfish")


class Eval(TempDirTest):
    def ask(self, *args):
        with fake_engines():
            return run(eval_position.main, *args)

    def test_lines(self):
        code, out, err = self.ask(*START, "--multipv", 2, "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual([l["eval"] for l in json.loads(out)["lines"]], ["+0.10", "+0.20"])

    def test_evals_are_from_whites_side_and_win_percent_from_the_movers(self):
        _, out, _ = self.ask(*START, "--line", "e4", "--multipv", 1, "--json")
        line = json.loads(out)["lines"][0]
        self.assertEqual(line["eval"], "-0.10")
        self.assertGreater(line["win_side_to_move"], 50)

    def test_only_the_moves_asked_for(self):
        _, out, _ = self.ask(*START, "--moves", "e4, g1f3", "--json")
        self.assertEqual({l["move"] for l in json.loads(out)["lines"]}, {"e4", "Nf3"})

    def test_compare_plays_the_same_follow_up_and_says_where_it_stops(self):
        code, out, _ = self.ask(*START, "--compare", "e4,a4", "--then", "1... e5 2. Qh5", "--json")
        rows = json.loads(out)["candidates"]
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["then"], "1... e5 2. Qh5")
        self.assertEqual(rows[1]["after_then"], {"error": "Qh5 is not legal here"})

    def people(self, *args, policy="policy e2e4 0.6|policy d2d4 0.3|policy g1f3 0.1"):
        with mock.patch.dict("os.environ", FAKE_POLICY=policy), \
                mock.patch("eval_position.random.choices", side_effect=lambda moves, chances: [moves[1]]):
            code, out, err = self.ask("--fen", chess.STARTING_FEN, "--engine", "maia3", *args)
        self.assertEqual(code, 0, err)
        return out

    def test_what_people_would_play(self):
        r = json.loads(self.people("--elo", 1500, "--json"))["answers"][0]
        self.assertEqual(r["strength"], "rated 1500")
        self.assertEqual([(m["move"], m["chance"]) for m in r["moves"]], [("e4", 0.6), ("d4", 0.3), ("Nf3", 0.1)])
        self.assertEqual((r["plays"], r["others"]), ("d4", 0))

    def test_the_score_that_people_can_expect(self):
        policy = "value 600 100 300|policy e2e4 0.6|policy d2d4 0.3"
        expected = json.loads(self.people("--elo", 1500, "--json", policy=policy))["answers"][0]["expected"]
        self.assertEqual(expected, {"side": "White", "score": 0.65, "win": 0.6, "draw": 0.1, "loss": 0.3})
        self.assertIn("expected score from here: 65% for White (win 60%, draw 10%, loss 30%)",
                      self.people("--elo", 1500, policy=policy))
        self.assertIn("65% for Black", self.people("--elo", 1500, "--line", "a3",
                                                   policy="value 600 100 300|policy e7e5 0.6|policy d7d5 0.3"))
        self.assertNotIn("expected score", self.people("--elo", 1500))

    def test_maia_needs_a_rating_and_the_rest_play_at_full_strength_without_one(self):
        code, out, err = self.ask(*POSITION, "--engine", "maia3")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("maia3 needs --elo", err)
        with mock.patch("eval_position.limit_strength") as limit:
            for engine in ("stockfish", "lc0"):
                self.assertEqual(self.ask(*POSITION, "--engine", engine)[0], 0)
        self.assertFalse(limit.called)

    def test_the_build_and_the_network_can_be_chosen(self):
        with mock.patch("engines.resolve", side_effect=lambda kind, dest=None: kind), \
                mock.patch.dict("os.environ", FAKE_POLICY="policy e2e4 0.6"):
            for args, said in ((("--engine", "lc0", "--build", "cpu", "--net", "medium"), "(cpu, medium), "),
                               (("--engine", "maia3", "--net", "23m", "--elo", 1500), "Maia-3 (23m).")):
                with self.subTest(args):
                    code, out, err = self.ask(*POSITION, *args)
                    self.assertEqual(code, 0, err)
                    self.assertIn(said, out)
        for args, said in ((("lc0", "--net", "huge"), "lc0 has no --net huge: small, medium, large, elite"),
                           (("stockfish", "--build", "nvidia"), "stockfish has no --build nvidia: default")):
            code, _, err = self.ask(*POSITION, "--engine", *args)
            self.assertEqual(code, 1)
            self.assertIn(said, err)

    def test_how_likely_a_move_is_at_several_ratings(self):
        out = self.people("--elo", "700,1500", "--moves", "d4,a4")
        self.assertEqual(re.findall(r"^Rated (\d+):$", out, re.M), ["700", "1500"])
        self.assertEqual(out.count(" 30.0%  d4"), 2)
        self.assertEqual(out.count("under 10.0%  a4"), 2)  # not among the moves it gives chances for
        self.assertNotIn("e4", out)

    def test_an_engine_at_a_lower_strength(self):
        for elo, strength in ((800, "limited to 1320"), (2000, "limited to 2000")):
            with self.subTest(elo):
                code, out, err = self.ask(*POSITION, "--engine", "stockfish", "--elo", elo, "--multipv", 2, "--json")
                self.assertEqual(code, 0, err)
                r = json.loads(out)["answers"][0]
                self.assertEqual((r["strength"], len(r["lines"]), r["plays"]), (strength, 2, "Nh3"))

    def test_only_stockfish_gets_the_cloud_eval(self):
        with fake_engines(), mock.patch("eval_position.cloud_eval", return_value=None) as cloud:
            self.assertEqual(run(eval_position.main, *POSITION, "--engine", "lc0")[0], 0)
            self.assertFalse(cloud.called)
            run(eval_position.main, *START)
            self.assertTrue(cloud.called)

    def test_an_engine_that_cannot_be_limited(self):
        with self.assertRaisesRegex(chesskit.ChessError, "lc0 only plays at full strength"):
            chesskit.limit_strength(mock.Mock(options={}), "lc0", 1500)

    def test_an_engine_that_is_not_installed(self):
        code, _, err = run(eval_position.main, *POSITION, "--engine", "lc0")
        self.assertEqual(code, 1)
        self.assertIn("lc0 isn't installed. Ask the user first (61 MB", err)

    def test_there_is_no_default_engine(self):
        code, out, err = self.ask(*POSITION)
        self.assertEqual((code, out), (1, ""))
        for name in engines.ENGINES:
            self.assertIn(name, err)

    def test_the_endgame_tables_are_only_mentioned_where_they_matter(self):
        few = ("--fen", "8/8/8/8/8/4k3/4p3/R3K3 w - - 0 1", "--depth", 1, "--engine", "stockfish")
        for position, status, said in ((few, "missing", True), (few, "declined", False),
                                       (few, "installed", False), (START, "missing", False)):
            with self.subTest(position=position[1], status=status), \
                    mock.patch("eval_position.syzygy_status", return_value=status):
                code, _, err = self.ask(*position)
                self.assertEqual(code, 0, err)
                self.assertEqual("endgame tables" in err, said)

    def test_a_finished_game(self):
        code, out, _ = self.ask("--fen", "7k/5Q2/8/8/8/8/8/K7 b - - 0 1", "--engine", "stockfish")
        self.assertEqual((code, out), (0, "game over: stalemate, result 1/2-1/2\n"))
        code, out, _ = self.ask("--fen", "7k/5Q2/8/8/8/8/8/K7 b - - 0 1", "--engine", "maia3", "--elo", 1500)
        self.assertEqual((code, out), (0, "game over: stalemate, result 1/2-1/2\n"))

    def test_maia_only_answers_for_the_ratings_it_was_made_for(self):
        for elo in (100, "1500,9000"):
            code, _, err = self.ask(*POSITION, "--engine", "maia3", "--elo", elo)
            self.assertEqual(code, 1)
            self.assertIn("ratings from 600 to 2600", err)

    def test_errors(self):
        for args in ((*START, "--moves", "Qh5"), (*START, "--compare", "Qh5"), (*POSITION, "--server", "nobody"), ("--engine", "stockfish"),
                     (*START, "--compare", "e4", "--elo", 1500)):
            with self.subTest(args):
                code, _, err = self.ask(*args)
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("error: "), err)


if __name__ == "__main__":
    unittest.main()
