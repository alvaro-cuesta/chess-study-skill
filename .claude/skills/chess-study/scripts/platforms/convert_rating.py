#!/usr/bin/env python3
"""Estimate one rating from another: Lichess, Chess.com, their speeds, and the number to give Maia-3 (--elo).

Read first:
- It's a guess about people like this one, from our own measurements (January 2027), not an official
  conversion. Say so, with the margin that it prints.
- For Maia-3, say which time control it will play (--clock): Maia has no clock, and people play worse with less.
- If they have several ratings, start from the speed they will play, if they play it often.

Examples:
  convert_rating.py 1010 --from chesscom-blitz --to maia --clock 3+2     # what to give maia3 as --elo
  convert_rating.py 1500 --from lichess-blitz --to chesscom-blitz        # from one site to the other
  convert_rating.py 1200 --from chesscom-blitz --to lichess-rapid --to lichess-blitz
  convert_rating.py 1200 --from chesscom-blitz --to lichess-puzzle       # which Lichess puzzles suit them
  convert_rating.py 1500 --from lichess-blitz                            # everything

Ratings (--from, --to): lichess-bullet, lichess-blitz, lichess-rapid, lichess-classical, lichess-puzzle,
chesscom-bullet, chesscom-blitz, chesscom-rapid, chesscom-daily, and maia. Chess.com counts long games as rapid.

Clocks (--clock): minutes+seconds, such as 3+2, or daily. One that wasn't measured gets the most similar, and
the output says which.

How far to trust it:
- Half of the people are within the margin that it prints. The rest are further off, a few by 300 or more.
- It's weakest at both ends, above all under 700 on Chess.com and in bullet. Daily varies the most from
  person to person.
- A puzzle rating says less about how somebody plays than any game rating: start from a game rating if they have one.
- It says nothing about Chess.com's puzzle ratings, FIDE or other federations, variants, correspondence ratings on
  Lichess, or new accounts, whose rating hasn't settled.

How it was measured: data/ratings/METHOD.md, in the skill's own folder. You don't need it to use this.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402

TABLES = Path(SCRIPTS).parent / "data" / "ratings"
MAIA = "maia"
MAIA_RANGE = 600, 2600
PUZZLE = "lichess-puzzle"
LOWEST = 400  # nobody below it was measured
ENDS = 1000, 2200  # the rows from which guesses at another speed go too far
LOW_RAPID = 1350   # the row of 800 in Chess.com blitz: below it, the rapid there comes out too high
LOW_PUZZLE = 1400  # the row of 1500 in Lichess puzzles: below it, the rapid and classical there come out too high
LOW_BULLET = 1620  # the row of 1100 in Chess.com bullet: below it, Lichess's bullet comes out too low
FASTEST_FIRST = "bullet", "blitz", "rapid", "classical", "daily"
BETWEEN_BULLETS = "chesscom-bullet", "lichess-bullet"
CLOCK = re.compile(r"(\d+)\+(\d+)")
SITES = {"lichess": "Lichess", "chesscom": "Chess.com"}


def tables() -> tuple[dict, dict, dict]:
    """The rating of each row in each column, what each clock adds on each site at some of Maia's ratings, and how far
    half of the people are between two ratings. METHOD.md, next to them, says what each file has."""
    def read(name: str) -> list[dict]:
        with open(TABLES / f"{name}.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    rows = read("ratings")
    ladder = {name: [(int(r[MAIA]), int(r[name])) for r in rows if r[name]] for name in rows[0]}
    measured = {(r.pop("clock"), r.pop("site")): [(int(maia), int(more)) for maia, more in r.items()] for r in read("clocks")}
    # A clock that was only measured on the other site is taken from there
    adds = {site: {clock: measured.get((clock, site)) or next(v for (c, _), v in measured.items() if c == clock)
                   for clock, _ in measured} for site in SITES}
    within = {(r["speed"], r["other"], r["site"]): int(r["within"]) for r in read("margins")}
    # The same both ways, unless the other way has its own row
    return ladder, adds, {(b, a, site): n for (a, b, site), n in within.items()} | within


def between(points: list[tuple[float, float]], x: float) -> float:
    """Along the line through these points, and beyond its ends as the last part goes."""
    i = next((i for i in range(1, len(points) - 1) if x <= points[i][0]), len(points) - 1)
    (a, u), (b, v) = points[i - 1], points[i]
    return u + (x - a) * (v - u) / (b - a)


def how_far(a: str, b: str, within: dict) -> int | None:
    """Half of the people are within this many points: as measured, or else by several steps, which add up as
    independent errors do."""
    def measured(one: str, other: str) -> int | None:
        (site, speed), (site2, speed2) = one.split("-"), other.split("-")
        return within.get((speed, speed2, site if site == site2 else "other"))
    if step := measured(a, b):
        return step
    best = {a: 0.0}
    for _ in range(4):
        for one, so_far in list(best.items()):
            for other in ALL:
                if MAIA in (one, other):
                    continue
                step = measured(one, other)
                if step and so_far + step ** 2 < best.get(other, math.inf):
                    best[other] = so_far + step ** 2
    return round(math.sqrt(best[b]) / 5) * 5 if b in best else None


def usually(start: str, name: str, row: float) -> str | None:
    """Which way people are from the guess at both ends, where it goes too far. METHOD.md has how much."""
    if start == PUZZLE and name in ("lichess-rapid", "lichess-classical") and row < LOW_PUZZLE:
        return "less"
    if {MAIA, PUZZLE} & {start, name}:
        return None
    before, (site, after) = start.split("-")[1], name.split("-")
    faster = FASTEST_FIRST.index(after) < FASTEST_FIRST.index(before)
    if (start, name) == ("chesscom-blitz", "chesscom-rapid") and row < LOW_RAPID:
        return "less"
    if (start, name) == BETWEEN_BULLETS and row < LOW_BULLET:
        return "more"
    if row < ENDS[0]:
        # Chess.com's blitz and bullet are under 400 here, and its rapid doesn't come out too low
        return "more" if faster or (site == "lichess" and before == "bullet" and after in ("blitz", "rapid")) else None
    # Too few people were found this high on Chess.com
    return "less" if row >= ENDS[1] and faster and site == "lichess" else None


def nearest_clock(clock: str, adds: dict) -> str:
    if clock in adds:
        return clock
    m = CLOCK.fullmatch(clock)
    if not m:
        raise ValueError(f"--clock is minutes+seconds, such as 3+2, or daily, not {clock!r}")
    minutes, seconds = map(int, m.groups())

    def unlike(other: str) -> float:
        a, b = map(int, CLOCK.fullmatch(other).groups())
        return abs(math.log((minutes + 1) / (a + 1))) + abs(math.log((seconds + 1) / (b + 1)))
    return min((c for c in adds if CLOCK.fullmatch(c)), key=unlike)


def said(name: str) -> str:
    if name == MAIA:
        return "Maia-3"
    site, speed = name.split("-")
    return f"{SITES[site]} {'puzzles' if name == PUZZLE else speed}"


ALL = [f"{site}-{speed}" for site, speeds in (("lichess", ("bullet", "blitz", "rapid", "classical", "puzzle")),
                                              ("chesscom", ("bullet", "blitz", "rapid", "daily"))) for speed in speeds] + [MAIA]


def column(text: str) -> str:
    name = re.sub(r"[\s_-]+", "-", text.lower().replace(".", "").strip())
    name = {"maia3": MAIA, "maia-3": MAIA, "lichess-puzzles": PUZZLE}.get(name, name)
    if name not in ALL:
        raise argparse.ArgumentTypeError(f"{text!r} isn't one of {', '.join(ALL)}")
    return name


def convert(rating: int, start: str, to: list[str], clock: str | None) -> dict:
    ladder, adds, within = tables()
    # From puzzles there is another column: METHOD.md says why
    points = [(there, maia) for maia, there in ladder.get(f"from-{start}", ladder[start])]
    adds = adds.get(start.split("-")[0], {})
    row = between(points, rating)
    answer = {"rating": rating, "from": start, "to": {},
              "measured": points[0][0] <= rating <= points[-1][0]}
    for name in to:
        if name == MAIA:
            by_clock = {c: round(min(max(row + between(p, min(max(row, p[0][0]), p[-1][0])), MAIA_RANGE[0]), MAIA_RANGE[1]) / 10) * 10
                        for c, p in adds.items()}
            used = nearest_clock(clock, adds) if clock else None
            answer["to"][MAIA] = {"elo": by_clock[used]} if used else {"by_clock": by_clock}
            answer |= {"clock": clock, "clock_used": used} if used else {}
        else:
            there = round(between(ladder[name], row) / 10) * 10
            answer["to"][name] = {"rating": there if there >= LOWEST else None, "within": None if start == MAIA else how_far(start, name, within)}
            if there >= LOWEST and (side := usually(start, name, row)):
                answer["to"][name]["usually"] = side
    return answer


def show(answer: dict) -> None:
    start = answer["from"]
    give_or_take = "" if start == PUZZLE else ", give or take 50 to 100"
    print(f"{answer['rating']} in {said(start)} is about:")
    for name, got in answer["to"].items():
        if name != MAIA:
            near = f", and half of the people are within {got['within']} points" if got["within"] else ""
            side = f" (usually {got['usually']})" if "usually" in got else ""
            print(f"  {said(name)}: {got['rating'] or f'under {LOWEST}'}{side}{near}")
        elif "elo" in got:
            like = "" if answer["clock"] == answer["clock_used"] else f" (not measured: as in {answer['clock_used']}, the most similar)"
            print(f"  Maia-3 at {answer['clock']}: --elo {got['elo']}{like}{give_or_take}")
        else:
            groups: dict[int, list[str]] = {}
            for clock, elo in got["by_clock"].items():
                groups.setdefault(elo, []).append(clock)
            print(f"  Maia-3, by the time control it will play{give_or_take}:")
            for elo, clocks in sorted(groups.items()):
                print(f"    --elo {elo}: {', '.join(clocks)}")
    print()
    if not answer["measured"]:
        print("That rating is outside what was measured, so this is only a rough guess.")
    if MAIA in answer["to"]:
        if answer.get("clock_used") == "daily":
            print("In daily games people blunder less than Maia's random moves: its likeliest move is closer to them.")
        else:
            print("Play the move that Maia draws at random (\"would play\"), not its likeliest, which is stronger than the person.")
        elos = answer["to"][MAIA].get("by_clock", {}).values() or [answer["to"][MAIA]["elo"]]
        if max(elos) >= 2000:
            print("From 2000 up, Maia's larger networks (23m and 79m) may need about 50 more.")
    if start == PUZZLE:
        print("A puzzle rating says little about how somebody plays: if they have a game rating, start from that one.")
    if PUZZLE in answer["to"]:
        print("The puzzle rating is for people who have done 50 puzzles or more. Who hardly does any may be further off.")
    if any(n not in (MAIA, PUZZLE, start) for n in answer["to"]):
        print("Some people are simply better at one speed or on one site.")
        sides = {got.get("usually") for name, got in answer["to"].items() if (start, name) != BETWEEN_BULLETS}
        if "usually" in answer["to"].get(BETWEEN_BULLETS[1], {}) and start == BETWEEN_BULLETS[0]:
            print("People this low in Chess.com bullet usually have more Lichess bullet than that. We found too few to say how much.")
        if "more" in sides:
            print("Where it says \"usually more\", people this low usually have 70 to 130 points more than that, or 100 to 200 from rapid to bullet.")
        if "less" in sides and start == PUZZLE:
            print("Where it says \"usually less\", people this low in puzzles usually have 130 to 230 points less than that.")
        elif "less" in sides and answer["rating"] < 1000:
            print("Where it says \"usually less\", people this low usually have about 50 points less than that.")
        elif "less" in sides:
            print("Where it says \"usually less\", people this high usually have 50 to 100 points less than that, or about 200 from rapid to bullet.")
    print("An estimate of our own from January 2027, not an official conversion.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("rating", type=int)
    ap.add_argument("--from", dest="start", type=column, required=True, metavar="RATING", help="what that number is, such as chesscom-blitz")
    ap.add_argument("--to", type=column, action="append", metavar="RATING", help="what to estimate; can be repeated (default: everything, but not maia from puzzles)")
    ap.add_argument("--clock", help="with maia: the time control that it will play, such as 3+2")
    ap.add_argument("--json", action="store_true", help="print it as data")
    opts = ap.parse_args(argv)
    to = list(dict.fromkeys(opts.to or [n for n in ALL if n != opts.start and (n, opts.start) != (MAIA, PUZZLE)]))
    try:
        if not 100 <= opts.rating <= 3500:
            raise ValueError("the rating must be between 100 and 3500")
        if opts.clock and (MAIA not in to or opts.start == MAIA):
            raise ValueError("--clock is for the number to give Maia-3, from a person's rating (--to maia)")
        answer = convert(opts.rating, opts.start, to, opts.clock.lower().replace(" ", "") if opts.clock else None)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if opts.json:
        print(json.dumps(answer))
    else:
        show(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
