import random
import unittest

from helpers import run
import chess
import inspect_position as ip


def inspect(fen):
    return ip.inspect(chess.Board(fen))


class Facts(unittest.TestCase):
    def test_pins_and_pieces_that_cannot_move(self):
        d = inspect("4k3/8/8/8/4r3/8/4N3/4K3 w - - 0 1")
        self.assertEqual(d["lined_up"], ["Black rook e4: knight e2, then king e1 (absolute pin)"])
        self.assertEqual(d["activity"]["white"]["pieces"], [{"piece": "Ne2", "squares": 0, "safe": 0, "pinned": True}])
        self.assertEqual(d["loose"], {"white": [], "black": ["Re4"]})

    def test_a_pinned_defender_does_not_defend(self):
        d = inspect("4r1k1/8/8/8/8/3N4/4B3/4K3 w - - 0 1")
        self.assertEqual(d["loose"]["white"], ["Nd3 (only defended by pinned Be2)"])

    def test_pawns_files_and_breaks(self):
        d = inspect("4k3/2p5/3p4/8/3PP3/8/P7/4K3 w - - 0 1")
        self.assertEqual(d["structure"]["open_files"], ["b", "f", "g", "h"])
        white, black = d["structure"]["white"], d["structure"]["black"]
        self.assertEqual((white["half_open_files"], black["half_open_files"]), (["c"], ["a", "e"]))
        self.assertEqual(white["pawn_breaks"], ["e5 hits d6 (1 move)"])
        self.assertEqual(black["pawn_breaks"], ["d5 hits e4 (1 move)", "c5 hits d4 (1 move)"])
        self.assertEqual(d["pawns"]["white"], {"passed": ["a2"], "isolated": ["a2"], "doubled": [], "islands": 2})
        self.assertEqual(d["material"]["balance"], 1)

    def test_attackers_lined_up_behind_others_count(self):
        d = inspect("3r2k1/3r4/8/3p4/8/8/3R4/3Q2K1 w - - 0 1")
        self.assertEqual([x for x in d["contested"] if x["piece"] == "pawn d5"],
                         [{"piece": "pawn d5", "color": "black", "attackers": ["Rd2", "Qd1 (behind)"],
                           "defenders": ["Rd7", "Rd8 (behind)"]}])

    def test_in_check_the_other_sides_moves_are_said_to_be_missing(self):
        fen = "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
        self.assertIsNone(inspect(fen)["forcing_moves"]["black"])
        self.assertIn("Black: not listed, because White is in check", run(ip.main, "--fen", fen)[1])

    def test_every_check_capture_and_mate_is_listed(self):
        """Against the definitions, for both sides, in positions from random games."""
        rng = random.Random(1)
        for _ in range(8):
            board = chess.Board()
            for _ in range(60):
                board.push(rng.choice(list(board.legal_moves)))
                if board.is_game_over():
                    break
                data = ip.inspect(board)["forcing_moves"]
                for color in (chess.WHITE, chess.BLACK):
                    listed = data[ip.COLOR[color].lower()]
                    b = board.copy(stack=False)
                    if color != board.turn:
                        if board.is_check():
                            self.assertIsNone(listed)
                            continue
                        b.push(chess.Move.null())
                    mates, checks, captures = set(), set(), set()
                    for m in b.legal_moves:
                        after = b.copy()
                        after.push(m)
                        if after.is_check():
                            (mates if after.is_checkmate() else checks).add(b.san(m))
                        if len(after.piece_map()) < len(b.piece_map()):
                            captures.add(b.san(m))
                    self.assertEqual((set(listed["mate_in_one"]), set(listed["checks"]), set(listed["captures"])),
                                     (mates, checks, captures), b.fen())

    def test_text_output_of_unusual_positions(self):
        for fen in (chess.STARTING_FEN, "8/8/8/8/8/4k3/4p3/4K3 w - - 0 1", "7k/5Q2/8/8/8/8/8/K7 b - - 0 1",
                    "R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1"):
            with self.subTest(fen):
                self.assertEqual(run(ip.main, "--fen", fen)[0], 0)


if __name__ == "__main__":
    unittest.main()
