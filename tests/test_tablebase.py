import unittest
from unittest import mock

from helpers import run
import chess
import chess.syzygy
import tablebase
from fetch_game import FetchError

FEN = "4k3/8/8/8/8/8/1p6/R3K3 w - - 0 1"


class FakeTables:
    """Stands in for the Syzygy files: every position is a win for the side with the rook. The
    DTZ is made up from the move, or missing, as in a WDL-only install."""

    def __init__(self, dtz):
        self.dtz = dtz

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def probe_wdl(self, board):
        return 2 if board.turn else -2

    def probe_dtz(self, board):
        if not self.dtz:
            raise chess.syzygy.MissingTableError("KRvKP")
        return -5 if board.piece_at(chess.B1) else -9


class Lookup(unittest.TestCase):
    def look(self, *args, dtz=True, online=None):
        with mock.patch("install_syzygy.find_syzygy", return_value="tables"), \
                mock.patch("chess.syzygy.open_tablebase", return_value=FakeTables(dtz)), \
                mock.patch("tablebase.http_get_json", side_effect=online) as asked:
            code, out, err = run(tablebase.main, "--fen", FEN, *args)
        return code, out, err, asked.call_count

    ANSWER = {"category": "win", "dtz": 5, "dtm": 9, "moves": [
        {"san": "Rb1", "category": "loss", "dtz": -5}, {"san": "Ra8+", "category": "loss", "dtz": -9}]}

    def test_complete_local_tables_rank_the_moves_offline(self):
        code, out, _, asked = self.look()
        self.assertEqual((code, asked), (0, 0))
        self.assertIn("Moves, best result first:\n  win: Rb1 ", out)

    def test_without_dtz_lichess_ranks_them(self):
        code, out, _, asked = self.look(dtz=False, online=[self.ANSWER])
        self.assertEqual((code, asked), (0, 1))
        self.assertIn("Source: Lichess", out)

    def test_without_dtz_or_network_it_says_they_are_not_ranked(self):
        code, out, err, _ = self.look(dtz=False, online=FetchError("no network"))
        self.assertEqual(code, 0)
        self.assertIn("WIN with perfect play", out)
        self.assertIn("no particular order", out)
        self.assertIn("no network", err)

    def test_online_failure_without_an_answer_is_an_error(self):
        self.assertEqual(self.look("--online", online=FetchError("no network"))[0], 1)


if __name__ == "__main__":
    unittest.main()
