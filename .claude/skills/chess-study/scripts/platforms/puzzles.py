#!/usr/bin/env python3
"""Get Lichess puzzles by rating, theme or opening, or one from its link, with the solution.

Read first:
- The solution and the themes are for you: a theme such as mateIn2 gives the puzzle away. If the user is
  going to solve it, show only the rest until they have tried.
- A puzzle's rating isn't on the scale of game ratings. People have more in puzzles: typically 1450 with
  a blitz rating of 900 on Lichess, 1650 with 1300, 1800 with 1500, 1950 with 1700 and 2200 with 2100, and half of
  them are within 130 points or so of that. fetch_user.py gives somebody's own.
- By how ratings work, someone solves about half of the puzzles of their own puzzle rating, and three of four of those
  rated 200 less. So most people of 1500 in blitz can solve one rated 1600.

No account or download is needed. If you will want several with a theme or an opening, ask for them
together (-n): Lichess repeats the same ones for a while.

Examples:
  puzzles.py --rating 1500-1600                       # one of that rating
  puzzles.py --rating 1200-1400 --theme fork -n 5
  puzzles.py --theme pin,endgame                      # with both themes
  puzzles.py --opening Italian_Game                   # from games with that opening
  puzzles.py https://lichess.org/training/0XnGM       # this one, or only its id
  puzzles.py daily                                    # Lichess's puzzle of the day

Notes:
- Themes and openings have the names of their pages: lichess.org/training/<theme>, and
  lichess.org/training/Italian_Game. references/coach/REVIEW.md, "Naming themes", has the usual ones, and
  https://lichess.org/training/themes and https://lichess.org/training/openings have them all.
- By rating alone, they come at random from Lichess's whole collection (its dataset on Hugging Face), leaving out
  those with a popularity under 80 (of 100) or fewer than 100 plays. With a theme or an opening, first from Lichess's own selection for it,
  which is small, and then from up to 500 of that rating in the collection, so a rare theme in a narrow
  range may give few.
- To count or compare thousands, there is the whole collection: https://database.lichess.org/#puzzles
  (300 MB, ask the user first).
- The FEN is the position to solve, after the opponent's last move. A puzzle that mates in one accepts
  any mate.
- It doesn't know which ones the user has solved already. They can solve them on the puzzle's page, where it
  counts for their puzzle rating if they are logged in, or here with you.
- The ratings of people come from 381 people in random games, with 50 puzzles or more (2027-01-01).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import urllib.parse
from typing import Iterable, Iterator

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from network import FetchError, http_get_json  # noqa: E402

import chess  # noqa: E402

API = "https://lichess.org/api/puzzle"
COLLECTION = "https://datasets-server.huggingface.co/filter"  # of Lichess's own dataset there
NORMAL = (1200, 1650)  # quoted in --help
PAGE, PAGES = 100, 5  # the most that it gives at once, and how many to ask for; quoted in --help
# What each difficulty of Lichess's gave without an account, over several themes (2027-01-01).
DIFFICULTIES = {"easiest": (0, 1110), "easier": (900, 1390), "normal": (1180, 1640), "harder": (1390, 1900),
                "hardest": (1390, 4000)}


def puzzle(name: str, rating: int, plays: int, themes: list[str], board: chess.Board, last: str, solution: list[str],
           game: str) -> dict:
    side = "white" if board.turn else "black"
    return {"id": name, "url": f"https://lichess.org/training/{name}", "rating": rating, "plays": plays,
            "fen": board.fen(), "to_move": side, "last_move": last,
            "solution": board.variation_san([chess.Move.from_uci(m) for m in solution]), "solution_uci": solution,
            "themes": themes, "game": f"https://lichess.org/{game}/{side}#{board.ply()}"}


def from_lichess(answer: dict) -> dict:
    """Its answer has the game up to the position to solve."""
    board, last = chess.Board(), ""
    for san in answer["game"]["pgn"].split():
        last = numbered(board, san)
        board.push_san(san)
    p = answer["puzzle"]
    return puzzle(p["id"], p["rating"], p["plays"], p["themes"], board, last, p["solution"], answer["game"]["id"])


def from_collection(row: dict) -> dict:
    """A row has the position one move earlier, and that move before the solution."""
    board = chess.Board(row["FEN"])
    first, *solution = row["Moves"].split()
    last = numbered(board, board.san(chess.Move.from_uci(first)))
    board.push_uci(first)
    return puzzle(row["PuzzleId"], row["Rating"], row["NbPlays"], row["Themes"], board, last, solution,
                  re.search(r"\w{8}", row["GameId"])[0])  # it also comes as game/DxG4M9sh/black#72


def numbered(board: chess.Board, san: str) -> str:
    return f"{board.fullmove_number}{'.' if board.turn else '...'}{san}"


def one(which: str) -> dict:
    found = re.fullmatch(r"(?:(?:https?://)?lichess\.org/training/(?:\w+/)?)?(\w+)", which.strip().rstrip("/"))
    if not found:
        raise FetchError(f"{which!r} isn't a Lichess puzzle: give its link (https://lichess.org/training/0XnGM) or its id")
    try:
        return from_lichess(http_get_json(f"{API}/{found[1]}"))
    except FetchError as e:
        if "404" in str(e):
            raise FetchError(f"Lichess has no puzzle {found[1]!r}") from None
        raise


def rating_range(text: str) -> tuple[int, int]:
    found = re.fullmatch(r"(\d+)(?:-(\d+))?", text)
    if not found:
        raise argparse.ArgumentTypeError(f"{text!r} isn't a rating (1500) or a range (1400-1600)")
    low, high = (int(found[1]), int(found[2])) if found[2] else (int(found[1]) - 50, int(found[1]) + 50)
    if low > high:
        raise argparse.ArgumentTypeError(f"{text}: the lower rating goes first")
    return low, high


def lichess(angle: str, low: int, high: int) -> Iterator[dict]:
    """Its selection for a theme or an opening, near those ratings."""
    for difficulty, (bottom, top) in DIFFICULTIES.items():
        if low < top and high > bottom:
            query = urllib.parse.urlencode({"nb": 50, "difficulty": difficulty})
            try:
                answer = http_get_json(f"{API}/batch/{urllib.parse.quote(angle)}?{query}")
            except FetchError as e:
                if "404" in str(e):
                    raise FetchError(f"Lichess has no puzzles for {angle!r}. Its themes are in https://lichess.org/training/themes, "
                                     "and its openings in https://lichess.org/training/openings") from None
                raise
            yield from map(from_lichess, answer["puzzles"])


def collection(low: int, high: int, opening: str | None) -> Iterator[list[dict]]:
    """Random pages of the puzzles with those ratings."""
    def ask(offset: int, length: int) -> dict:
        return http_get_json(COLLECTION + "?" + urllib.parse.urlencode({
            "dataset": "Lichess/chess-puzzles", "config": "default", "split": "train", "offset": offset, "length": length,
            "where": f'"Rating">={low} AND "Rating"<={high} AND "Popularity">=80 AND "NbPlays">=100'}))
    total = ask(0, 1)["num_rows_total"]
    pages = range((total + PAGE - 1) // PAGE)
    for page in random.sample(pages, min(PAGES, len(pages))):
        rows = [r["row"] for r in ask(page * PAGE, PAGE)["rows"]]
        yield [from_collection(r) for r in rows if not opening or opening in (r["OpeningTags"] or [])]


def search(count: int, low: int, high: int, themes: list[str], opening: str | None) -> list[dict]:
    """Up to `count` puzzles that fit, in any order."""
    found = {}

    def keep(some: Iterable[dict]) -> bool:
        found.update((p["id"], p) for p in some if low <= p["rating"] <= high and set(themes) <= set(p["themes"]))
        return len(found) >= count

    enough = any(keep(lichess(angle, low, high)) for angle in ([opening] if opening else themes))
    if not enough:
        try:
            any(map(keep, collection(low, high, opening)))
        except FetchError as e:
            print(f"Lichess's collection can't be searched now, so there are fewer to choose from ({e})", file=sys.stderr)
            if not themes and not opening:
                any(keep(lichess(angle, low, high)) for angle in ("mix", "short", "long"))
    return random.sample(list(found.values()), min(count, len(found)))


def show(p: dict) -> None:
    print(f"{p['url']}\n  rated {p['rating']}, played {p['plays']:,} times\n"
          f"  {p['to_move'].capitalize()} to move, after {p['last_move']}\n  FEN: {p['fen']}\n"
          f"  For you, not for whoever solves it:\n    solution: {p['solution']}\n    themes: {', '.join(p['themes'])}\n"
          f"    the game: {p['game']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("puzzle", nargs="?", help="the link or id of one, or daily")
    ap.add_argument("--rating", type=rating_range, default=NORMAL, metavar="LOW-HIGH",
                    help="the puzzle's own rating: 1400-1600, or 1500 for 1450-1550 (default: 1200-1650)")
    ap.add_argument("--theme", default="", help="a theme, or several that it must have: fork,endgame")
    ap.add_argument("--opening", help="an opening, as in its page's address: Italian_Game")
    ap.add_argument("-n", type=int, default=1, metavar="COUNT", help="how many, up to 50 (default 1)")
    ap.add_argument("--json", action="store_true", help="as data: a list")
    opts = ap.parse_args(argv)
    themes = [t.strip() for t in opts.theme.split(",") if t.strip()]
    try:
        if opts.puzzle:
            if opts.rating != NORMAL or themes or opts.opening or opts.n != 1:
                raise FetchError("give either one puzzle or what to look for, not both")
            puzzles = [one(opts.puzzle)]
        else:
            if not 1 <= opts.n <= 50:
                raise FetchError("-n goes from 1 to 50")
            puzzles = search(opts.n, *opts.rating, themes, opts.opening)
            if len(puzzles) < opts.n:
                print(f"found {len(puzzles)}. Ask for less: a wider --rating, or fewer themes (and check their names)", file=sys.stderr)
    except FetchError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if opts.json:
        print(json.dumps(puzzles, indent=2))
    else:
        for i, p in enumerate(puzzles):
            print(end="\n" if i else "")
            show(p)
    return 0 if puzzles else 1


if __name__ == "__main__":
    sys.exit(main())
