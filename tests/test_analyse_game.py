import io
import unittest

import helpers  # noqa: F401
import analyse_game
import chess
import chess.engine
import chess.pgn


class Report(unittest.TestCase):
    def test_a_mating_move_loses_nothing_even_if_it_was_not_the_engines_choice(self):
        game = chess.pgn.read_game(io.StringIO("1. f3 e5 2. g4 Qh4# 0-1"))
        boards = [n.board() for n in [game, *game.mainline()]]
        infos = [analyse_game.terminal_info(b) or
                 {"score": chess.engine.PovScore(chess.engine.Cp(-60), chess.WHITE),
                  "pv": [next(iter(b.legal_moves))]} for b in boards]
        infos[3]["score"] = chess.engine.PovScore(chess.engine.Mate(-1), chess.WHITE)
        mate = analyse_game.build_report(game, infos)["moves"][-1]
        self.assertNotEqual(mate["best"], mate["san"])
        self.assertEqual((mate["win_loss"], mate["cp_loss"], mate["judgment"]), (0, 0, None))


if __name__ == "__main__":
    unittest.main()
