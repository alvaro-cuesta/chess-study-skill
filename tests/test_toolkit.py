import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, run
from test_player_games import pgn, record
import player_games
import toolkit
from toolkit import (ChessError, add_line, chess, comments_of, find_position, games, isolated_pawns, load_game, match,
                     material, passed_pawns, rays, runs, same_position, save_pgn, search, set_comment, squares)


def names(found) -> list[str]:
    return [chess.square_name(s) for s in found]


def after(moves: str) -> chess.Board:
    return toolkit.play_line(chess.Board(), moves)


class Patterns(unittest.TestCase):
    def test_pieces_and_squares(self):
        board = chess.Board()
        for part, want in {"N": "b1 g1", "[Nq]": "b1 g1 d8", "Ra-d1": "a1", "k": "e8", "e4": "e4", "_a2-3": "a3",
                           "A[a1,h8]": "a1", "a[a1,h8]": "h8", "b": "c8 f8", "b2": "b2", "bc8": "c8"}.items():
            with self.subTest(part):
                self.assertEqual(sorted(names(squares(board, part))), sorted(want.split()))
        self.assertEqual(len(squares(board, "_")), 32)

    def test_what_cannot_be_read_is_an_error_and_not_an_empty_answer(self):
        for part in ("", "Xe4", "Ne9", "Nh-a4", "Ne4,f5", "N e4", "[]e4"):
            with self.subTest(part), self.assertRaises(ChessError):
                squares(chess.Board(), part)
        with self.assertRaises(ChessError):
            match(chess.Board(), " ")

    def test_all_the_parts_at_once(self):
        board = after("e4 e5 Nf3")
        self.assertEqual([[names(s) for s in hit] for hit in match(board, "Nf3 pe5 _g1")], [[["f3"], ["e5"], ["g1"]]])
        self.assertEqual(match(board, "Nf3 pe6"), [])

    def test_colors_swap_the_pieces_and_turn_the_board(self):
        board = after("e4 e5 Nf3 Nc6")
        self.assertFalse(match(board, "Nc3 Pe4"))
        self.assertEqual(len(match(board, "Nc3 Pe4", colors=True)), 1)  # Black's
        self.assertEqual(len(match(chess.Board(), "Ra1", colors=True)), 2)

    def test_sides_and_symmetry(self):
        board = chess.Board("7k/8/8/8/8/8/8/K6R w - - 0 1")
        self.assertFalse(match(board, "Ra1"))
        self.assertTrue(match(board, "Ra1", sides=True))
        self.assertFalse(match(board, "Ra8", sides=True))
        self.assertTrue(match(board, "Ra8", symmetry=True))
        self.assertEqual(len(match(board, "R", symmetry=True)), 1)  # all 8 are the same one
        for square in "b1 g1 b8 g8 a2 a7 h2 h7".split():
            self.assertTrue(match(chess.Board("7k/8/8/8/8/8/8/KR6 w - - 0 1"), f"R{square}", symmetry=True), square)
        self.assertFalse(match(chess.Board("7k/8/8/8/8/8/8/KR6 w - - 0 1"), "Rc1", symmetry=True))

    def test_shift(self):
        board = chess.Board("4k3/8/8/2p5/1P6/8/8/4K2R w - - 0 1")
        self.assertEqual([[names(s) for s in hit] for hit in match(board, "Pa2 pb3", shift=True)], [[["b4"], ["c5"]]])
        self.assertFalse(match(board, "Pb2 pa3", shift=True))
        self.assertFalse(match(board, "Kf1 Rh1", shift=True))   # it would only fit off the board
        self.assertTrue(match(board, "Ka-h3 Rh3", shift=True))  # the row moves down, but stays whole

    def test_rays(self):
        board = chess.Board("4k3/8/8/b3n3/8/2N5/4R3/4K3 w - - 0 1")
        self.assertEqual([names(r) for r in rays(board, "b", "N", "K", attack=True)], [["a5", "c3", "e1"]])
        self.assertEqual([names(r) for r in rays(board, "R", "n", "k", attack=True)], [["e2", "e5", "e8"]])
        self.assertEqual(rays(board, "R", "k"), [])                   # the knight is in between
        self.assertEqual(rays(board, "N", "b", attack=True), [])      # a knight doesn't move along a line
        self.assertEqual(len(rays(board, "N", "b")), 1)
        self.assertEqual([names(r) for r in rays(board, "R", "e4", "n", attack=True)], [["e2", "e4", "e5"]])
        with self.assertRaises(ChessError):
            rays(board, "R")

    def test_pawns_and_material(self):
        board = chess.Board("4k3/p6p/8/P2P4/8/8/6PP/R3K3 w - - 0 1")
        self.assertEqual(names(passed_pawns(board, chess.WHITE)), ["d5"])
        self.assertEqual(names(passed_pawns(board, chess.BLACK)), [])
        self.assertEqual(names(isolated_pawns(board, chess.WHITE)), ["a5", "d5"])
        self.assertEqual(material(board), "KRPPPPvKPP")

    def test_same_position(self):
        self.assertTrue(same_position(after("Nf3 Nf6 Nc3"), after("Nc3 Nf6 Nf3")))
        self.assertFalse(same_position(after("Nf3 Nf6 Rg1 Rg8 Rh1 Rh8"), after("Nf3 Nf6")))        # no castling
        self.assertEqual(after("Nf3 Nf6 Nc3").epd(), after("Nc3 Nf6 Nf3").epd())  # what --help says to group by
        self.assertEqual(after("e4").epd(), chess.Board(after("e4").fen().replace("e3", "-")).epd())
        self.assertTrue(same_position(after("e4"), chess.Board(after("e4").fen().replace("e3", "-"))))  # nobody can take


class Search(TempDirTest):
    def setUp(self):
        super().setUp()
        Path("data/knowledge").mkdir(parents=True)
        Path("data/knowledge/profile.json").write_text('{"accounts": {"lichess": "Me"}}')
        h = player_games.History("lichess", "Me")
        h.append(record("first001", "2026-01-01", "win"), pgn("first001", "e4 e5 Nf3 Nc6 Bb5"))
        h.append(record("second02", "2026-02-01", "loss", color="black"), pgn("second02", "Nf3 Nc6 e4 e5 d4 exd4"))
        other = player_games.History("lichess", "Other")
        other.append(record("second02", "2026-02-01", "win"), pgn("second02", "Nf3 Nc6 e4 e5 d4 exd4"))
        other.append(record("third003", "2026-03-01", "win"), pgn("third003", "d4 d5"))
        self.position = after("e4 e5 Nf3 Nc6")

    def quietly(self, call, *args, **kw):
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            result = call(*args, **kw)
            result = result if isinstance(result, list) else list(result)
        self.said = err.getvalue()
        return result

    def test_a_position_by_any_order_of_moves(self):
        found = self.quietly(find_position, self.position.fen(), "me")
        self.assertEqual([(p.game.id, p.at, p.label) for p in found],
                         [("lichess-game-first001", "2b", "3. Bb5"), ("lichess-game-second02", "2b", "3. d4")])
        self.assertIn("searched lichess:Me: 2 games", self.said)
        self.assertEqual(found[1].link(), "https://lichess.org/second02/black#4")

    def test_a_long_search_says_how_far_it_got(self):
        self.quietly(toolkit.games, "library")
        self.assertNotIn("so far", self.said)
        with mock.patch("progress.LAST", 0):
            self.quietly(toolkit.games, "library")
        self.assertIn("2 games read so far", self.said)

    def test_a_fen_counts_for_what_it_says(self):
        pieces = self.position.board_fen()
        self.assertEqual(len(self.quietly(find_position, pieces, "me")), 2)
        self.assertEqual(len(self.quietly(find_position, pieces + " w", "me")), 2)
        self.assertEqual(self.quietly(find_position, pieces + " b", "me"), [])
        self.assertEqual(self.quietly(find_position, pieces + " w -", "me"), [])  # nobody can castle
        with self.assertRaisesRegex(ChessError, "bad FEN"):
            find_position("nonsense", "me")

    def test_with_the_colors_swapped(self):
        mirrored = after("e4").mirror()
        self.assertEqual(self.quietly(find_position, mirrored, "me"), [])
        self.assertEqual(len(self.quietly(find_position, mirrored, "me", colors=True)), 1)

    def test_the_library_has_each_game_once_from_the_users_side(self):
        folder = Path("data/games/lichess-game-first001")
        folder.mkdir(parents=True)
        (folder / "source.pgn").write_text(pgn("first001", "e4 e5 Nf3 Nc6 Bb5"))
        Path("data/games/pgn-x").mkdir()
        Path("data/games/pgn-x/source.pgn").write_text("1. c4 *\n\n1. b3 *\n")
        found = self.quietly(games, "library")
        self.assertEqual([(g.id, g.color) for g in found],
                         [("lichess-game-first001", True), ("lichess-game-second02", False),
                          ("lichess-game-third003", True), ("pgn-x", None), ("pgn-x#2", None)])

    def test_files_with_the_same_name_are_all_read_and_each_one_once(self):
        for folder, move in (("p1/games", "e4"), ("p2/games", "d4")):
            Path(folder).mkdir(parents=True)
            Path(folder, "2026-01.pgn").write_text(f"1. {move} *\n")
            Path(folder, "source.pgn").write_text(f"1. {move} *\n")
        files = ["p1/games/2026-01.pgn", "p2/games/2026-01.pgn"]
        found = self.quietly(games, *files, "p1/../p1/games/2026-01.pgn", Path(files[1]).resolve())
        self.assertEqual([(g.id, g.positions()[0].san) for g in found], [("2026-01.pgn", "e4"), (files[1], "d4")])
        found = self.quietly(games, "p1/games/source.pgn", "p2/games/source.pgn")
        self.assertEqual([g.positions()[0].san for g in found], ["e4", "d4"])

    def test_a_file_that_is_not_utf_8_keeps_its_names(self):
        Path("old.pgn").write_bytes('[White "Müller"]\n\n1. e4 *\n'.encode("cp1252"))
        found = self.quietly(games, "old.pgn", headers=lambda h: h["White"] == "Müller")
        self.assertEqual([g.white for g in found], ["Müller"])

    def test_filters(self):
        self.assertEqual([g.id for g in self.quietly(games, "me", result="loss", color="black")], ["lichess-game-second02"])
        self.assertEqual([g.id for g in self.quietly(games, "me", since="2026-01-15")], ["lichess-game-second02"])
        for wrong in ({"since": "2026-1-x"}, {"colour": "white"}, {"result": "lost"}):
            with self.subTest(wrong), self.assertRaisesRegex(ChessError, "filters"):
                games("me", **wrong)
        with self.assertRaisesRegex(ChessError, "filters only work on histories"):
            games("library", color="white")

    def test_sources_that_are_not_there(self):
        for source, said in {"lichess:nobody": "no history", "x.pgn": "no file", "nonsense": "can't tell"}.items():
            with self.subTest(source), self.assertRaisesRegex(ChessError, said):
                games(source)
        with self.assertRaises(ChessError):
            games()

    def test_it_says_what_it_left_out(self):
        h = player_games.History("lichess", "Me")
        h.append(record("nopgn004", "2026-04-01", "win"), None)
        h.append(record("house005", "2026-04-02", "win", variant="crazyhouse"), None)
        h.append(record("wrong006", "2026-04-03", "win"), pgn("wrong006", "e4 e5 Ke4 Nc6"))
        self.assertEqual(len(self.quietly(games, "me")[-1].positions()), 3)
        self.assertIn("3 games; 1 left out, without a PGN; 1 of other variants left out", self.said)
        self.assertIn("1 of the games have a move that can't be read", self.said)

    def test_first_only_gives_one_for_each_game(self):
        test = lambda p: squares(p.board, "Nf3")  # noqa: E731
        self.assertEqual(len(self.quietly(search, test, "me")), 9)
        self.assertEqual([p.at for p in self.quietly(search, test, "me", first=True)], ["2w", "1w"])


class Positions(TempDirTest):
    def game(self, moves: str, headers: str = "") -> toolkit.Game:
        Path("x.pgn").write_text(f"{headers}\n\n{moves}\n")
        with mock.patch("sys.stderr"):
            return list(games("x.pgn"))[0]

    def test_what_a_position_knows(self):
        ps = self.game("1. e4 { [%eval 1.0] } a6 2. e5 d5 3. exd6 *").positions()
        self.assertEqual([p.at for p in ps], ["start", "1w", "1b", "2w", "2b", "3w"])
        self.assertEqual((ps[1].win, ps[2].win), (40.9, None))  # of the side to move, Black
        self.assertEqual((ps[4].piece, ps[4].captured, ps[4].san), (chess.PAWN, chess.PAWN, "exd6"))  # en passant
        self.assertEqual((ps[-1].move, ps[-1].next, ps[-1].piece, ps[0].prev), (None, None, None, None))
        self.assertEqual((ps[1].line(2), ps[1].line()), ("a6 e5", "a6 e5 d5 exd6"))
        self.assertIsNone(ps[0].mine)

    def test_a_board_knows_the_moves_before_it(self):
        ps = self.game("1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 *").positions()
        self.assertEqual([p.board.is_repetition(2) for p in ps], [False, False, False, False, True, True])
        self.assertEqual([p.board.fen() for p in ps], [p.node.board().fen() for p in ps])

    def test_side_lines(self):
        game = self.game("1. e4 (1. d4 d5 2. c4) 1... e5 (1... c5) 2. Nf3 *")
        self.assertEqual(len(game.positions()), 4)
        ps = game.positions(variations=True)
        self.assertEqual([p.board.peek().uci() for p in ps[1:]], "e2e4 e7e5 g1f3 c7c5 d2d4 d7d5 c2c4".split())
        self.assertEqual(set(ps[5].row()), {"game", "fen"})
        self.assertTrue(ps[5].link().startswith("https://lichess.org/analysis/"))

    def test_rows_of_a_game_of_nobody_we_know_and_of_the_users(self):
        headers = '[White "Me"]\n[Black "X"]\n[Result "1-0"]\n[WhiteElo "1500"]\n[TimeControl "300+0"]'
        moves = "1. e4 { [%clk 0:05:00] } e5 { [%clk 0:05:00] } 2. Nf3 { [%clk 0:04:50] } *"
        row = self.game(moves, headers).positions()[2].row()
        self.assertEqual((row["san"], row["spent"], row["mine"], row["result"]), ("Nf3", 10.0, None, None))
        Path("data/knowledge").mkdir(parents=True)
        Path("data/knowledge/profile.json").write_text('{"accounts": {"lichess": "Me"}}')
        row = self.game(moves, headers).positions()[2].row()
        self.assertEqual((row["mine"], row["result"], row["rating"]), (True, "win", 1500))
        json.dumps(row)

    def test_runs(self):
        ps = self.game("1. e4 d5 2. exd5 Qxd5 3. Nc3 Qe5+ 4. Be2 *").positions()
        queen_out = runs(ps, lambda p: squares(p.board, "qa-h5"))
        self.assertEqual([[p.at for p in r] for r in queen_out], [["2b", "3w", "3b", "4w"]])
        self.assertEqual(runs(ps, lambda p: squares(p.board, "qa-h5"), 5), [])


class Editing(TempDirTest):
    def test_lines_are_added_once_and_saved(self):
        Path("x.pgn").write_text("1. e4 e5 2. Nf3 *\n")
        game = load_game("x.pgn")
        node = toolkit.find_node(game, "1b")
        self.assertEqual(add_line(node, "2. Nf3 Nc6").san(), "Nc6")
        set_comment(add_line(node, "Bc4, g8f6"), "a side line")
        with self.assertRaises(ChessError):
            add_line(node, "d4 Kxe4")
        save_pgn(game, "new/y.pgn")
        again = load_game("new/y.pgn")
        self.assertEqual(again.accept(chess.pgn.StringExporter(headers=False, comments=False)).split(),
                         "1. e4 e5 2. Nf3 ( 2. Bc4 Nf6 ) 2... Nc6 *".split())
        self.assertEqual(comments_of(again.next().next().variations[1].next()), "a side line")

    def test_the_downloaded_game_is_not_overwritten(self):
        with self.assertRaises(ChessError):
            save_pgn(chess.pgn.Game(), "source.pgn")
        self.assertFalse(Path("source.pgn").exists())


class Runner(TempDirTest):
    def test_a_script_that_imports_it_and_uses_several_processes(self):
        folder = str(Path(toolkit.__file__).parent)
        Path("a.pgn").write_text("1. e4 e5 *\n")
        Path("b.pgn").write_text("1. d4 *\n\n1. c4 *\n")
        Path("mine.py").write_text(f"import sys; sys.path.insert(0, {folder!r})\n"
                                   "from toolkit import *\n"
                                   "from multiprocessing import Pool\n"
                                   "def count(path):\n    return sum(len(g.positions()) for g in games(path))\n"
                                   "if __name__ == '__main__':\n"
                                   "    with Pool(2) as pool:\n        print('\\u2654', pool.map(count, sys.argv[1:]))\n")
        env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # as in a pipe on Windows
        done = subprocess.run([sys.executable, "mine.py", "a.pgn", "b.pgn"], capture_output=True, encoding="utf-8", env=env)
        self.assertEqual((done.returncode, done.stdout), (0, "\u2654 [3, 4]\n"), done.stderr)

    def test_code(self):
        self.assertEqual(run(toolkit.main, "-c", "def f(): return len(squares(chess.Board(), 'P'))\nprint('\u2654', f(), sys.argv)",
                             "a", "--last", "3", encoding="cp1252"), (0, "\u2654 8 ['-c', 'a', '--last', '3']\n", ""))

    def test_nothing_to_run(self):
        for args in ([], ["mine.py"]):
            with self.subTest(args):
                self.assertEqual(run(toolkit.main, *args)[0], 2)

    def test_show(self):
        Path("x.pgn").write_text("1. e4 e5 2. Nf3 *\n")
        code, out, _ = run(toolkit.main, "-c", "show(search(lambda p: p.board.turn, 'x.pgn'), limit=1)")
        self.assertIn("(x.pgn): at the start, then 1. e4  https://lichess.org/analysis/", out)
        self.assertIn("... and 1 more\n2 positions in 1 games\n", out)


if __name__ == "__main__":
    unittest.main()
