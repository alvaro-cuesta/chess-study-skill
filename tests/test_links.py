import io
import json
import unittest
import urllib.parse
from pathlib import Path

from helpers import TempDirTest, run
import chess
import chess.pgn
import links

PGN = """[Site "https://lichess.org/abcd1234"]
[White "A"]
[Black "B"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *
"""


def opened(link: str) -> chess.pgn.Game:
    """The game that Lichess's analysis board reads from a /analysis/pgn/ link."""
    path = urllib.parse.urlparse(link).path.removeprefix("/analysis/pgn/")
    return chess.pgn.read_game(io.StringIO(urllib.parse.unquote(path)))


class Links(TempDirTest):
    def setUp(self):
        super().setUp()
        Path("game.pgn").write_text(PGN)

    def links(self, *args):
        code, out, err = run(links.main, *args, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_a_move_in_the_game_and_on_the_board(self):
        out = self.links("game.pgn", "--at", "2w")
        self.assertEqual(out["game"], "https://lichess.org/abcd1234#3")
        game = opened(out["board"])
        self.assertEqual([m.uci() for m in game.mainline_moves()], ["g1f3"])  # one move before
        after = game.end().board().fen()
        self.assertEqual(after, "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
        # Agents mixed the position after the move into the link when it was printed next to it.
        self.assertNotIn(after.split()[0], run(links.main, "game.pgn", "--at", "2w")[1])

    def test_before_and_from_blacks_side(self):
        out = self.links("game.pgn", "--at", "2b", "--before", "--flip")
        self.assertEqual(out["game"], "https://lichess.org/abcd1234/black#3")
        self.assertIn("color=black", out["board"])
        self.assertEqual(opened(out["board"]).end().board().turn, chess.BLACK)

    def test_line_with_alternatives(self):
        out = self.links("game.pgn", "--at", "2b", "--line", "Bc4 Bc5 O-O", "--alt", "d4 exd4", "--alt", "1: Nf6",
                         "--open", "1")
        self.assertEqual((out["line_san"], out["alt_san"]), ("3. Bc4 Bc5 4. O-O", "3. d4 exd4 | 3... Nf6"))
        game = opened(out["line"])
        self.assertEqual([m.san() for m in game.mainline()], ["Nc6", "Bc4", "Bc5", "O-O"])
        before = game.next()  # 2... Nc6, the move before the line
        self.assertEqual([v.san() for v in before.variations], ["Bc4", "d4"])
        self.assertEqual([v.san() for v in before.next().variations], ["Bc5", "Nf6"])
        self.assertTrue(out["line"].endswith("#5"))

    def test_how_many_moves_lead_to_it(self):
        def played(link):
            return [n.san() for n in opened(link).mainline()]
        self.assertEqual(played(self.links("game.pgn", "--at", "3b", "--moves", "4")["board"]), ["Nf3", "Nc6", "Bb5", "a6"])
        self.assertEqual(played(self.links("game.pgn", "--at", "3b", "--moves", "1")["board"]), ["a6"])
        self.assertEqual(played(self.links("game.pgn", "--at", "1w")["board"]), ["e4"])  # there are no more
        before = self.links("game.pgn", "--at", "3b", "--before")
        self.assertEqual(played(before["board"]), ["Bb5"])  # without the move to find
        line = ("game.pgn", "--at", "2b", "--line", "Bc4 Bc5")
        self.assertEqual(played(self.links(*line)["line"]), ["Nc6", "Bc4", "Bc5"])
        out = self.links(*line, "--moves", "3", "--open", "start")
        self.assertEqual(played(out["line"]), ["e5", "Nf3", "Nc6", "Bc4", "Bc5"])
        self.assertTrue(out["line"].endswith("#4"))  # still opens where the line starts
        for bad in ("0", "-2", "two"):
            self.assertIn("a number from 1", run(links.main, "game.pgn", f"--moves={bad}")[2])

    def test_all_starts_from_the_first_move(self):
        self.assertEqual(len(list(opened(self.links("game.pgn", "--moves", "all")["board"]).mainline_moves())), 6)

    def test_a_bare_position_and_a_pass(self):
        after_pass = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR_w_KQkq_-_1_2"
        for args, fen in ((["--fen", chess.STARTING_FEN], chess.STARTING_FEN.replace(" ", "_")),
                          (["game.pgn", "--at", "1w", "--line", "pass"], after_pass)):
            self.assertIn("/analysis/standard/" + fen, self.links(*args)["board"])

    def test_errors(self):
        for args in (["game.pgn", "--at", "9w"], ["--fen", "nonsense"], ["game.pgn", "--at", "start", "--before"],
                     ["game.pgn", "--line", "Qh8"], ["game.pgn", "--at", "1w", "--line", "e5", "--alt", "3: d5"],
                     ["game.pgn", "--at", "1w", "--line", "e5", "--open", "7"], ["missing.pgn"]):
            with self.subTest(args):
                code, _, err = run(links.main, *args)
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("error: "), err)

    def test_game_links_of_each_site(self):
        def link(known=None, **headers):
            game = chess.pgn.Game()
            game.headers.update(headers)
            return links.game_link(game, 7, True, known)
        self.assertEqual(link(Site="https://lichess.org/abcd1234wxyz"), "https://lichess.org/abcd1234#7")
        self.assertEqual(link(Site="x", ChapterURL="https://lichess.org/study/AbCdEfGh/IjKlMnOp"),
                         "https://lichess.org/study/AbCdEfGh/IjKlMnOp#7")
        self.assertEqual(link(Site="Chess.com", known="https://www.chess.com/game/live/12"),
                         "https://www.chess.com/game/live/12")
        self.assertIsNone(link(Site="Madrid"))
        # Chess.com's own PGNs name the game by another id, which can start with digits.
        self.assertIsNone(link(Site="Chess.com", Link="https://www.chess.com/game/live/845dbfe7-ed7c-11f1-a829-a0ebdd01000f"))
        self.assertIsNone(link(Site="Chess.com", Link="https://www.chess.com/game/live/84512345-ed7c-11f1-a829-a0ebdd01000f"))


if __name__ == "__main__":
    unittest.main()
