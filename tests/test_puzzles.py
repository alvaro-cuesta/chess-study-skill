import json
import urllib.parse
import unittest
from unittest import mock

from helpers import run
from network import FetchError
import puzzles


def answer(name="aaaaa", rating=1500, themes=("fork", "short")):
    """As Lichess gives them: the game up to the opponent's last move, and the solution from there."""
    return {"game": {"id": "abcd1234", "pgn": "e4 e5 Nf3 f6 Nxe5 fxe5"},
            "puzzle": {"id": name, "rating": rating, "plays": 1234, "solution": ["d1h5", "g7g6", "h5e5"], "themes": list(themes)}}


def row(name="ccccc", rating=1500, themes=("fork", "short"), openings=None):
    """As the collection gives them: the position before the opponent's last move, which comes first in Moves."""
    return {"row": {"PuzzleId": name, "GameId": "game/abcd1234/white#6", "Rating": rating, "NbPlays": 1234, "Themes": list(themes),
                    "FEN": "rnbqkbnr/pppp2pp/5p2/4N3/4P3/8/PPPP1PPP/RNBQKB1R b KQkq - 0 3", "Moves": "f6e5 d1h5 g7g6 h5e5",
                    "OpeningTags": openings}}


class Puzzles(unittest.TestCase):
    def ask(self, *args, given=None, rows=()):
        """`given`: Lichess's answers for each difficulty, or an error; `rows`: the collection's, or an error.
        Returns what was asked too: the themes and difficulties to Lichess, and the offsets to the collection."""
        asked = []

        def get(url):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            if "huggingface" in url:
                asked.append(int(query["offset"]))
                self.where = query["where"]
                if isinstance(rows, Exception):
                    raise rows
                start = int(query["offset"])
                return {"num_rows_total": len(rows), "rows": rows[start:start + int(query["length"])]}
            what = url.split("/api/puzzle/")[1].split("?")[0].removeprefix("batch/")
            asked.append((what, query["difficulty"]) if query else what)
            if isinstance(given, Exception):
                raise given
            return {"puzzles": (given or {}).get(query["difficulty"], [])} if query else answer()
        with mock.patch("puzzles.http_get_json", get):
            return (*run(puzzles.main, *args), asked)

    def test_the_position_comes_after_the_last_move_and_the_solution_is_apart(self):
        code, one, _, asked = self.ask("https://lichess.org/training/fork/aaaaa")
        self.assertEqual((code, asked), (0, ["aaaaa"]))
        code, other, err, _ = self.ask(rows=[row("aaaaa")])
        self.assertEqual(one, other, err)  # both sources say the same
        self.assertIn("White to move, after 3...fxe5\n  FEN: rnbqkbnr/pppp2pp/8/4p3/4P3/8/PPPP1PPP/RNBQKB1R w KQkq - 0 4", one)
        shown, for_you = one.split("For you")
        self.assertIn("4. Qh5+ g6 5. Qxe5+", for_you)
        self.assertIn("https://lichess.org/abcd1234/white#6", for_you)
        self.assertNotIn("fork", shown)
        for form in ("aaaaa", "lichess.org/training/aaaaa", "https://lichess.org/training/aaaaa/"):
            self.assertEqual(self.ask(form)[3], asked)

    def test_by_rating_alone_they_come_from_the_collection(self):
        code, out, _, asked = self.ask("--rating", "1600", "-n", "50", "--json", rows=[row(f"p{i}", 1600) for i in range(250)])
        self.assertEqual((code, len({p["id"] for p in json.loads(out)})), (0, 50))
        self.assertIn('"Rating">=1550 AND "Rating"<=1650', self.where)
        self.assertEqual(asked[0], 0)  # how many there are
        self.assertLessEqual(set(asked[1:]), {0, 100, 200})
        self.assertLessEqual(len(asked), 3)

    def test_with_a_theme_lichess_is_asked_first_and_then_the_collection(self):
        given = {"easier": [answer("low", 1190), answer("yes", 1250)], "normal": [answer("other", 1300, ["pin"]), answer("also", 1400)]}
        rows = [row("more", 1300), row("no", 1300, ["pin"])]
        args = ["--rating", "1200-1400", "--theme", "short,fork", "--json", "-n"]
        _, out, _, asked = self.ask(*args, "2", given=given, rows=rows)
        self.assertEqual({p["id"] for p in json.loads(out)}, {"yes", "also"})
        self.assertEqual(asked, [("short", d) for d in ("easier", "normal", "harder", "hardest")])
        _, out, err, asked = self.ask(*args, "4", given=given, rows=rows)
        self.assertEqual({p["id"] for p in json.loads(out)}, {"yes", "also", "more"})
        self.assertEqual([a[0] for a in asked if isinstance(a, tuple)], ["short"] * 4 + ["fork"] * 4)
        self.assertIn("found 3", err)

    def test_an_opening(self):
        rows = [row("no", 1300), row("yes", 1300, openings=["Italian_Game", "Italian_Game_Two_Knights_Defense"])]
        _, out, _, asked = self.ask("--opening", "Italian_Game", "-n", "5", "--json", rows=rows)
        self.assertEqual(([p["id"] for p in json.loads(out)], asked[0][0]), (["yes"], "Italian_Game"))

    def test_without_the_collection_lichess_still_gives_some(self):
        down = FetchError("HTTP 500")
        code, out, err, asked = self.ask("--rating", "1400-1600", given={"normal": [answer()]}, rows=down)
        self.assertEqual((code, out.count("FEN:"), asked[1][0]), (0, 1, "mix"))
        self.assertIn("fewer to choose from", err)
        code, out, err, _ = self.ask("--rating", "1400-1600", rows=down)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("found 0", err)

    def test_mistakes(self):
        missing = FetchError("not found (404): x")
        for args, given, said in ((["zzzzz"], missing, "no puzzle 'zzzzz'"), (["--theme", "forks"], missing, "training/themes"),
                                  (["https://lichess.org/abcd1234/white"], None, "isn't a Lichess puzzle"),
                                  (["aaaaa", "--theme", "fork"], None, "not both"), (["-n", "51"], None, "1 to 50"),
                                  (["--rating", "1600-1500"], None, "lower rating goes first"), (["--rating", "hard"], None, "isn't a rating")):
            with self.subTest(args):
                with mock.patch("puzzles.http_get_json", side_effect=given or AssertionError("asked")):
                    code, out, err = run(puzzles.main, *args)
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                self.assertIn(said, err)


if __name__ == "__main__":
    unittest.main()
