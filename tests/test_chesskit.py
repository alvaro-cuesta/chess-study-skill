import contextlib
import io
import json
import unittest
from unittest import mock

import helpers  # noqa: F401
import chess
import chess.engine
import chesskit


class Scores(unittest.TestCase):
    def test_giving_mate_is_a_win_and_being_mated_a_loss(self):
        self.assertEqual(chesskit.cp_of(chess.engine.MateGiven), 1000)
        self.assertEqual(chesskit.cp_of(chess.engine.Mate(0)), -1000)

    def test_mates_ahead_and_clamping(self):
        self.assertEqual(chesskit.cp_of(chess.engine.Mate(3)), 1000)
        self.assertEqual(chesskit.cp_of(chess.engine.Mate(-3)), -1000)
        self.assertEqual(chesskit.cp_of(chess.engine.Cp(50)), 50)
        self.assertEqual(chesskit.cp_of(chess.engine.Cp(-5000)), -1000)


class CloudEval(unittest.TestCase):
    def ask(self, board, moves):
        answer = io.BytesIO(json.dumps({"depth": 50, "knodes": 1, "pvs": [{"cp": 20, "moves": moves}]}).encode())
        with mock.patch("fetch_game._urlopen", return_value=contextlib.closing(answer)):
            return chesskit.cloud_eval(board)[0]["pv"]

    def test_castling_is_the_same_move_as_in_a_game(self):
        board = chess.Board()
        for san in "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6".split():
            board.push_san(san)
        self.assertEqual(self.ask(board, "e1h1 f6e4")[0], board.parse_san("O-O"))

    def test_a_move_that_does_not_fit_ends_the_line(self):
        self.assertEqual(self.ask(chess.Board(), "e2e4 e2e4"), [chess.Move.from_uci("e2e4")])


if __name__ == "__main__":
    unittest.main()
