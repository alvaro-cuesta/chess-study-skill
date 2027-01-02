#!/usr/bin/env python3
"""Compare the table of ratings with ChessGoals', made from the same people's ratings on both sites.

It's another signal, not the truth: a difference doesn't say which of the two is wrong (METHOD.md).

  compare.py --save                      # writes chessgoals.csv, next to this script
  compare.py --from chesscom-rapid       # from another rating, only to read

Each row is a person, by one of their ratings, and each number is our guess for their other ratings less ChessGoals'.
Empty: one of the two has none. It reads the page again each time and keeps nothing of it, because their tables have
no license. So the file only has the differences, rounded to 10.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path[:0] = [str(d) for d in SCRIPTS.iterdir() if d.is_dir()]
import convert_rating  # noqa: E402
from network import FetchError, http_get  # noqa: E402

PAGE = "https://chessgoals.com/rating-comparison/"
FILE = Path(__file__).resolve().parent / "chessgoals.csv"
PLACES = ("chesscom-bullet", "chesscom-blitz", "chesscom-rapid", "lichess-bullet", "lichess-blitz", "lichess-rapid", "lichess-classical")
RATINGS = range(500, 2301, 200)


def theirs(page: str) -> dict[str, list[int]]:
    """Their ratings in each place, in the same order of people. Every table there starts with Chess.com's blitz or
    Lichess's, and a column without a site in its name belongs to the site of the first one."""
    def words(cell: str) -> str:
        return html.unescape(re.sub(r"<[^>]+>", " ", cell))
    found: dict[str, list[int]] = {}
    for table in re.findall(r"<table.*?</table>", page, re.S):
        rows = [[words(c) for c in re.findall(r"<t[hd]\b.*?</t[hd]>", r, re.S)] for r in re.findall(r"<tr.*?</tr>", table, re.S)]
        rows = [r for r in rows if r]
        if not rows or not re.match(r"\s*Chess\.com\s*Blitz", rows[0][0]):
            continue
        for i, name in enumerate(rows[0]):
            m = re.match(r"\s*(Chess\.com|Lichess)?\s*(Bullet|Blitz|Rapid|Classical)\b", name)
            if m:
                site = "lichess" if m[1] == "Lichess" else "chesscom"
                found[f"{site}-{m[2].lower()}"] = [int(r[i]) for r in rows[1:]]
    if set(found) != set(PLACES) or len({len(v) for v in found.values()}) != 1:
        raise ValueError(f"{PAGE} has changed: its tables can't be read as before")
    return found


def compare(found: dict[str, list[int]], start: str) -> str:
    to = [p for p in PLACES if p != start]
    lines = [",".join([start, *to])]
    for rating in RATINGS:
        ours = {place: convert_rating.best({start: convert_rating.Rating(rating)}, place) for place in to}
        row = [str(rating)]
        for place in to:
            known = found[start][0] <= rating <= found[start][-1] and ours[place]["rating"]
            less = known and ours[place]["rating"] - convert_rating.between(list(zip(found[start], found[place])), rating)
            row.append(str(round(less / 10) * 10) if known else "")
        lines.append(",".join(row))
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="start", choices=PLACES, default="chesscom-blitz", help="the rating of each row (default: %(default)s)")
    ap.add_argument("--save", action="store_true", help="write chessgoals.csv, which is from chesscom-blitz")
    opts = ap.parse_args(argv)
    if opts.save and opts.start != "chesscom-blitz":
        ap.error("--save is only for chesscom-blitz, as the file always has the same rows")
    try:
        text = compare(theirs(http_get(PAGE)), opts.start)
    except (FetchError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if opts.save:
        FILE.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
