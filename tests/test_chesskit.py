import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest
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
        with mock.patch("network.urlopen", return_value=contextlib.closing(answer)):
            return chesskit.cloud_eval(board)[0]["pv"]

    def test_castling_is_the_same_move_as_in_a_game(self):
        board = chess.Board()
        for san in "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6".split():
            board.push_san(san)
        self.assertEqual(self.ask(board, "e1h1 f6e4")[0], board.parse_san("O-O"))

    def test_a_move_that_does_not_fit_ends_the_line(self):
        self.assertEqual(self.ask(chess.Board(), "e2e4 e2e4"), [chess.Move.from_uci("e2e4")])


class Reading(TempDirTest):
    def load(self, data: bytes):
        Path("x.pgn").write_bytes(data)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            game = chesskit.load_game("x.pgn")
        return game.headers["White"], [n.san() for n in game.mainline()], err.getvalue()

    def test_old_files_that_are_not_utf_8(self):
        text = '[White "Müller, José"]\r\n\r\n1. e4 { “sí” } e5 *\r\n'
        for encoding in ("utf-8", "utf-8-sig", "cp1252"):
            with self.subTest(encoding):
                white, moves, err = self.load(text.encode(encoding))
                self.assertEqual((white, moves), ("Müller, José", ["e4", "e5"]))
                self.assertEqual("Windows-1252" in err, encoding == "cp1252")

    def test_a_byte_of_no_encoding_does_not_stop_it(self):
        self.assertEqual(self.load(b'[White "A\x81\xfc"]\n\n1. e4 *\n')[:2], ("A\ufffdü", ["e4"]))


if __name__ == "__main__":
    unittest.main()
