#!/usr/bin/env python3
"""Estimate one rating from another: Lichess, Chess.com, their speeds, and the number to give Maia-3 (--elo).

Read first:
- It's a guess about people like this one, from our own measurements (January 2027), not an official
  conversion. Say so, with the margin that it prints.
- For Maia-3, say which time control it will play (--clock): Maia has no clock, and people play worse with less.
  The same the other way around: from maia, --clock says in which one it plays like the person.
- If they have several ratings, start from the speed they will play, if they play it often.

Examples:
  convert_rating.py 1010 --from chesscom-blitz --to maia --clock 3+2     # what to give maia3 as --elo
  convert_rating.py 1500 --from lichess-blitz --to chesscom-blitz        # from one site to the other
  convert_rating.py 1200 --from chesscom-blitz --to lichess-rapid --to lichess-blitz
  convert_rating.py 1200 --from chesscom-blitz --to lichess-puzzle       # which Lichess puzzles suit them
  convert_rating.py 1500 --from lichess-blitz                            # everything

Ratings (--from, --to): lichess-bullet, lichess-blitz, lichess-rapid, lichess-classical, lichess-puzzle,
chesscom-bullet, chesscom-blitz, chesscom-rapid, chesscom-daily, and maia. Chess.com counts long games as rapid.

Clocks (--clock): minutes+seconds, such as 3+2, or daily. One that wasn't measured goes between two that were, or as
the most similar, and the output says which.

How far to trust it:
- Half of the people are within the margin that it prints. The rest are further off, a few by 300 or more.
- A rating from the same speed is surer than one from another, also for Maia's number.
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
DAILY = "chesscom-daily"
LOWEST = 200  # few people below it were found
ROW = 100     # from one level to the next
LOWEST_GAMES = 400  # no games below it were measured, so Maia's number is a guess there
ENDS = 1000, 2200  # the rows from which guesses at another speed go too far
LOW_RAPID = 1350   # the row of 800 in Chess.com blitz: below it, the rapid there comes out too high
LOW_PUZZLE = 1400  # the row of 1500 in Lichess puzzles: below it, the rapid and classical there come out too high
LOW_THERE = {"chesscom-bullet": 1600, "chesscom-rapid": 1300}  # the rows of 1000: below them, each one misses the other
# How much Maia's number usually misses where usually() says so, from a rating in another speed. METHOD.md has where it's from
MAIA_MISSES = {("lichess-bullet", "blitz", "more"): 100, ("lichess-bullet", "rapid", "more"): 150, ("lichess-blitz", "bullet", "more"): 95,
               ("lichess-blitz", "bullet", "less"): 35, ("lichess-rapid", "bullet", "more"): 165, ("lichess-rapid", "bullet", "less"): 110,
               ("lichess-rapid", "blitz", "more"): 70, ("lichess-rapid", "blitz", "less"): 50, ("chesscom-bullet", "rapid", "less"): 135,
               ("chesscom-blitz", "rapid", "less"): 50, ("chesscom-rapid", "bullet", "more"): 80, ("chesscom-rapid", "blitz", "more"): 45}
FASTEST_FIRST = "bullet", "blitz", "rapid", "classical", "daily"
SAME = ", give or take 50 to 100"  # Maia's number from a rating in the speed that it will play
CLOCK = re.compile(r"(\d+)\+(\d+)")
SITES = {"lichess": "Lichess", "chesscom": "Chess.com"}


def tables() -> tuple[dict, dict, dict, dict]:
    """The rating of each level in each column, the Maia that plays like it at each time control of each site, how far
    half of the people are from one rating to another, and how far Maia's number is in the second one's speed. METHOD.md,
    next to them, says what each file has."""
    def read(name: str) -> list[dict]:
        with open(TABLES / f"{name}.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    def columns(name: str) -> dict[str, list]:
        rows = read(name)
        return {c: [(int(r["level"]), int(r[c])) for r in rows if r[c]] for c in rows[0] if c != "level"}
    measured = {tuple(name.split("-", 1)): points for name, points in columns("maia").items()}
    # A clock that was only measured on the other site is taken from there
    plays = {site: {clock: measured.get((site, clock)) or next(v for (_, c), v in measured.items() if c == clock)
                    for _, clock in measured} for site in SITES}
    within, maias = ({(r["from"], r["to"]): int(r[c]) for r in read("margins") if r[c]} for c in ("within", "maia"))
    return columns("ratings"), plays, within, maias


def between(points: list[tuple[float, float]], x: float) -> float:
    """Along the line through these points, and beyond its ends as the last part goes."""
    i = next((i for i in range(1, len(points) - 1) if x <= points[i][0]), len(points) - 1)
    (a, u), (b, v) = points[i - 1], points[i]
    return u + (x - a) * (v - u) / (b - a)


def how_far(a: str, b: str, within: dict) -> int | None:
    """Half of the people are within this many points: as measured, or else by several steps, which add up as
    independent errors do."""
    if step := within.get((a, b)):
        return step
    best = {a: 0.0}
    for _ in range(4):
        for one, so_far in list(best.items()):
            for other in ALL:
                step = within.get((one, other))
                if step and so_far + step ** 2 < best.get(other, math.inf):
                    best[other] = so_far + step ** 2
    return round(math.sqrt(best[b]) / 5) * 5 if b in best else None


def speed_at(clock: str, site: str) -> str:
    """The speed whose rating a time control counts for on a site, by how long its games last."""
    if not (m := CLOCK.fullmatch(clock)):
        return clock
    seconds = 60 * int(m[1]) + 40 * int(m[2])
    limits = {"lichess": (("bullet", 180), ("blitz", 480), ("rapid", 1500)), "chesscom": (("bullet", 180), ("blitz", 600))}[site]
    return next((speed for speed, under in limits if seconds < under), "classical" if site == "lichess" else "rapid")


def maia_within(start: str, clock: str, within: dict, maias: dict) -> int | None:
    """How far Maia's number is for half of the people, if their rating is from another speed than the one it will play.
    Nothing if it's the same: then only the average of the people with that rating was measured."""
    site, speed = start.split("-")
    if (played := speed_at(clock, site)) == speed:
        return None
    to = f"{site}-{played}" if f"{site}-{played}" in ALL else f"chesscom-{played}"
    return maias.get((start, to)) or how_far(start, to, within)


def usually(start: str, name: str, level: float) -> str | None:
    """Which way people are from the guess at both ends, where it goes too far. METHOD.md has how much."""
    if start == PUZZLE and name in ("lichess-rapid", "lichess-classical") and level < LOW_PUZZLE:
        return "less"
    if {MAIA, PUZZLE} & {start, name}:
        return None
    if (side := daily_side(start, name)):
        return side
    before, (site, after) = start.split("-")[1], name.split("-")
    faster = FASTEST_FIRST.index(after) < FASTEST_FIRST.index(before)
    if (start, name) == ("chesscom-blitz", "chesscom-rapid") and level < LOW_RAPID:
        return "less"
    if {start, name} == set(LOW_THERE) and level < LOW_THERE[start]:
        return "more" if faster else "less"
    if level < ENDS[0]:
        # Chess.com's rapid doesn't come out too low here
        return "more" if faster or (site == "lichess" and before == "bullet" and after in ("blitz", "rapid")) else None
    # Too few people were found this high on Chess.com
    return "less" if level >= ENDS[1] and faster and site == "lichess" else None


def daily_side(start: str, name: str) -> str | None:
    """Between daily and Lichess it misses at every level: the few people found with both have less daily."""
    lichess = {"lichess-bullet", "lichess-blitz", "lichess-rapid"}
    return "less" if name == DAILY and start in lichess else "more" if start == DAILY and name in lichess else None


def maia_side(start: str, clock: str, level: float) -> tuple[str, int] | None:
    """Which way Maia's number usually misses, and by how much: where the rating in the speed that it will play does."""
    site, speed = start.split("-")[0], speed_at(clock, start.split("-")[0])
    side = usually(start, f"{site}-{speed}", level) if f"{site}-{speed}" in ALL and f"{site}-{speed}" != start else None
    return (side, by) if (by := MAIA_MISSES.get((start, speed, side))) else None


def alike(clock: str, measured: dict) -> list[tuple[str, float]]:
    """The measured clocks that stand for this one, and how much of each: itself, the two that it's between, or the
    most similar."""
    if clock in measured:
        return [(clock, 1.0)]
    m = CLOCK.fullmatch(clock)
    if not m:
        raise ValueError(f"--clock is minutes+seconds, such as 3+2, or daily, not {clock!r}")
    wanted = tuple(math.log(int(n) + 1) for n in m.groups())
    others = {c: tuple(math.log(int(n) + 1) for n in found.groups()) for c in measured if (found := CLOCK.fullmatch(c))}
    for same, moves in (0, 1), (1, 0):  # the same minutes and another increment, or the other way around
        line = sorted((at[moves], c) for c, at in others.items() if at[same] == wanted[same])
        for (low, a), (high, b) in zip(line, line[1:]):
            if low < wanted[moves] < high:
                share = (wanted[moves] - low) / (high - low)
                return [(a, 1 - share), (b, share)]
    return [(min(others, key=lambda c: abs(others[c][0] - wanted[0]) + abs(others[c][1] - wanted[1])), 1.0)]


def playing(clocks: list[tuple[str, float]], plays: dict) -> list[tuple[int, float]]:
    """The Maia that plays like each level at a clock, or between two."""
    found = [(dict(plays[c]), share) for c, share in clocks]
    return [(level, sum(points[level] * share for points, share in found)) for level in found[0][0] if all(level in points for points, _ in found)]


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
    ladder, plays, within, maias = tables()
    clocks = alike(clock, plays["lichess"]) if clock else []
    answer = {"rating": rating, "from": start, "to": {}}
    if clock:
        answer |= {"clock": clock, "clock_used": [c for c, _ in clocks]}

    def points(site: str) -> list[tuple[float, int]]:
        if start == MAIA:
            return [(maia, level) for level, maia in playing(clocks, plays[site])]
        # From puzzles there is another column: METHOD.md says why
        return [(there, level) for level, there in ladder.get(f"from-{start}", ladder[start])]
    answer["measured"] = rating >= LOWEST_GAMES or MAIA not in to
    for name in to:
        site = (start if name == MAIA else name).split("-")[0]
        line = points(site)
        level = between(line, rating)
        answer["measured"] &= line[0][0] <= rating <= line[-1][0]
        if name == MAIA:
            def near(used: list) -> bool:
                # A row is left empty if its own rating has too few games, so what was measured ends somewhere before it
                rows = playing(used, plays[site])
                return rows[0][0] - ROW < level < rows[-1][0] + ROW

            def elo(used: list) -> int:
                return round(min(max(between(playing(used, plays[site]), level), MAIA_RANGE[0]), MAIA_RANGE[1]) / 10) * 10
            if clock:
                answer["measured"] &= near(clocks)
                answer["to"][MAIA] = {"elo": elo(clocks), "within": maia_within(start, clock, within, maias)}
                if side := maia_side(start, clock, level):
                    answer["to"][MAIA] |= dict(zip(("usually", "usually_by"), side))
            else:
                answer["to"][MAIA] = {"by_clock": {c: elo([(c, 1.0)]) for c in plays[site]},
                                      "within": {c: maia_within(start, c, within, maias) for c in plays[site]},
                                      "usually": {c: side for c in plays[site] if (side := maia_side(start, c, level))},
                                      "guesses": [c for c in plays[site] if not near([(c, 1.0)])]}
        else:
            there = round(between(ladder[name], level) / 10) * 10
            answer["to"][name] = {"rating": there if there >= LOWEST else None, "within": None if start == MAIA else how_far(start, name, within)}
            if there >= LOWEST and (side := usually(start, name, level)):
                answer["to"][name]["usually"] = side
    return answer


def show(answer: dict) -> None:
    start = answer["from"]

    def usual(side: str, by: int) -> str:
        return f" (usually about {by} {side})"
    unmeasured = ""
    if answer.get("clock_used", [answer.get("clock")]) != [answer.get("clock")]:
        unmeasured = f" (not measured: {'between ' if len(answer['clock_used']) > 1 else 'as in '}{' and '.join(answer['clock_used'])})"
    if start == MAIA:
        print(f"Maia-3 at --elo {answer['rating']} plays like somebody at {answer['clock']}{unmeasured} who has about:")
    else:
        print(f"{answer['rating']} in {said(start)} is about:")
    for name, got in answer["to"].items():
        if name != MAIA:
            near = f", and half of the people are within {got['within']} points" if got["within"] else ""
            side = f" (usually {got['usually']})" if "usually" in got else ""
            print(f"  {said(name)}: {got['rating'] or f'under {LOWEST}'}{side}{near}")
        elif "elo" in got:
            print(f"  Maia-3 at {answer['clock']}: --elo {got['elo']}{unmeasured}" + (f", and half of the people are within {got['within']} points" if got["within"] else SAME) + (usual(got["usually"], got["usually_by"]) if "usually" in got else ""))
        else:
            groups: dict[tuple, list[str]] = {}
            for clock, elo in got["by_clock"].items():
                # If the rating itself wasn't measured, all of them are guesses, and that is said below
                groups.setdefault((elo, got["within"][clock] or 0, got["usually"].get(clock, ())), []).append(clock + (" (rough guess)" if answer["measured"] and clock in got["guesses"] else ""))
            print("  Maia-3, by the time control it will play:")
            for (elo, within, side), clocks in sorted(groups.items()):
                print(f"    --elo {elo}: {', '.join(clocks)}{f', half of the people within {within}' if within else SAME}{usual(*side) if side else ''}")
    print()
    if not answer["measured"]:
        print("That rating is outside what was measured, so this is only a rough guess.")
    elif answer["to"].get(MAIA, {}).get("guesses"):
        print("Where it says \"rough guess\", few games or none were found near that rating, or Maia doesn't go that far.")
    if MAIA in answer["to"]:
        if answer.get("clock_used") == ["daily"]:
            print("In daily games people blunder less than Maia's random moves: its likeliest move is closer to them.")
        else:
            print("Play the move that Maia draws at random (\"would play\"), not its likeliest, which is stronger than the person.")
        margins = answer["to"][MAIA]["within"]
        margins = margins.values() if isinstance(margins, dict) else [margins]
        if None in margins:
            print("\"Give or take\" is for the average person with that rating. Each one may be further off.")
        if any(margins) and start != PUZZLE:
            print("If they have a settled rating in the speed that Maia will play, start from that one: it's surer.")
        if answer["to"][MAIA].get("usually"):
            print("Where Maia's number says \"usually\", guesses from another speed go too far for people this low or high, so lean that way.")
        elos = answer["to"][MAIA].get("by_clock", {}).values() or [answer["to"][MAIA]["elo"]]
        if max(elos) >= 2000:
            print("From 2000 up, Maia's larger networks (23m and 79m) may need about 50 more.")
    if start == MAIA:
        print("It plays like them, mistakes included. That doesn't say who would win.")
    if start == PUZZLE:
        print("A puzzle rating says little about how somebody plays: if they have a game rating, start from that one.")
    if PUZZLE in answer["to"]:
        print("The puzzle rating is for people who have done 50 puzzles or more. Who hardly does any may be further off.")
    if any(n not in (MAIA, PUZZLE, start) for n in answer["to"]):
        print("Some people are simply better at one speed or on one site.")
        sides = {got.get("usually") for name, got in answer["to"].items() if name != MAIA and not daily_side(start, name)}
        if any(daily_side(start, name) for name in answer["to"]):
            more = start == DAILY
            print(f"Between Chess.com's daily and Lichess it's only a rough idea: the few people found with both usually have {'200 to 400 points more on Lichess' if more else '100 to 300 points less in daily'} than it says.")
        if "more" in sides:
            print("Where it says \"usually more\", people this low usually have 70 to 130 points more than that, or 100 to 200 from rapid to bullet.")
        if "less" in sides and start == PUZZLE:
            print("Where it says \"usually less\", people this low in puzzles usually have 130 to 230 points less than that.")
        elif "less" in sides and answer["rating"] < 1000:
            print(f"Where it says \"usually less\", people this low usually have about {120 if start == 'chesscom-bullet' else 50} points less than that.")
        elif "less" in sides:
            print("Where it says \"usually less\", people this high usually have 50 to 100 points less than that, or about 200 from rapid to bullet.")
    print("An estimate of our own from January 2027, not an official conversion.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("rating", type=int)
    ap.add_argument("--from", dest="start", type=column, required=True, metavar="RATING", help="what that number is, such as chesscom-blitz")
    ap.add_argument("--to", type=column, action="append", metavar="RATING", help="what to estimate; can be repeated (default: everything, but not maia from puzzles)")
    ap.add_argument("--clock", help="with maia: the time control, such as 3+2")
    ap.add_argument("--json", action="store_true", help="print it as data")
    opts = ap.parse_args(argv)
    to = list(dict.fromkeys(opts.to or [n for n in ALL if n != opts.start and (n, opts.start) != (MAIA, PUZZLE)]))
    try:
        if not 100 <= opts.rating <= 3500:
            raise ValueError("the rating must be between 100 and 3500")
        if opts.start == MAIA and not opts.clock:
            raise ValueError("from maia, say at which time control (--clock 3+2): the same Maia plays like a stronger person with less time")
        if opts.clock and MAIA not in (*to, opts.start):
            raise ValueError("--clock is for Maia-3's number: with --to maia or --from maia")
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
