"""data/ratings/compare.py, which compares the table of ratings with ChessGoals'."""
import contextlib
import csv
import importlib.util
import io
import sys
import unittest
from unittest import mock

from helpers import SCRIPTS

spec = importlib.util.spec_from_file_location("compare", SCRIPTS.parent / "data/ratings/compare.py")
compare = importlib.util.module_from_spec(spec)
with mock.patch.object(sys, "path", sys.path[:]):
    spec.loader.exec_module(compare)


def table(*rows) -> str:
    return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def page(more: int = 0) -> str:
    """Invented ratings, which are ours plus `more`, as their page writes them."""
    at = (1100, 1500, 1900)
    rows = [{k: r + more if k == "chesscom-blitz" else compare.convert_rating.best({"chesscom-blitz": compare.convert_rating.Rating(r)}, k)["rating"] + more for k in compare.PLACES} for r in at]
    return (table(["Chess.com<br>Blitz", "Bullet<br>(+/- 9)N=9", "Rapid(+/- 9)", "FIDE(+/- 9)"],
                  *([r, p["chesscom-bullet"], p["chesscom-rapid"], "--"] for r, p in zip(at, rows)))
            + table(["Chess.comBlitz", *(f"Lichess {s}(+/- 9)" for s in ("Blitz", "Bullet", "Rapid", "Classical"))],
                    *([r, *(p[f"lichess-{s}"] for s in ("blitz", "bullet", "rapid", "classical"))] for r, p in zip(at, rows)))
            + table(["LichessBlitz", "LichessBullet"], [1, 2]))


class Compare(unittest.TestCase):
    def run_it(self, text, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(compare, "http_get", return_value=text), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = compare.main(list(args))
        return code, list(csv.DictReader(io.StringIO(out.getvalue()))), err.getvalue()

    def test_ours_less_theirs(self):
        code, rows, _ = self.run_it(page(more=50))
        self.assertEqual(code, 0)
        by = {r["chesscom-blitz"]: r for r in rows}
        self.assertEqual({v for k, v in by["1500"].items() if k != "chesscom-blitz"}, {"-50"})
        self.assertEqual({v for k, v in by["700"].items() if k != "chesscom-blitz"}, {""}, "they have nobody there")

    def test_from_another_rating(self):
        code, rows, _ = self.run_it(page(), "--from", "chesscom-rapid")
        self.assertEqual(code, 0)
        self.assertIn("chesscom-blitz", rows[0])
        for v in (v for r in rows for k, v in r.items() if k != "chesscom-rapid" and v):
            self.assertLessEqual(abs(int(v)), 80)  # not 0: at both ends, going back doesn't give quite the same

    def test_says_when_their_page_changes(self):
        code, _, err = self.run_it(table(["Something", "else"], [1, 2]))
        self.assertEqual(code, 1)
        self.assertIn("has changed", err)

    def test_the_saved_table_has_only_differences(self):
        with open(compare.FILE, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([int(r["chesscom-blitz"]) for r in rows], list(compare.RATINGS))
        for v in (v for r in rows for k, v in r.items() if k != "chesscom-blitz" and v):
            self.assertLess(abs(int(v)), 400)


if __name__ == "__main__":
    unittest.main()
