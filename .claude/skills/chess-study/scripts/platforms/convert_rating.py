#!/usr/bin/env python3
"""Estimate one rating from another: Lichess, Chess.com, their speeds, and the number to give Maia-3 (--elo).

Read first:
- It's a guess about people like this one, from our own measurements (January 2027), not an official
  conversion. Say so, with how far off it can be, which it prints.
- For Maia-3, say which time control it will play (--clock): Maia has no clock, and people play worse with less.
  The same the other way around: from maia, --clock says in which one it plays like the person.
- If they have several ratings, give all of them, with how settled each is, or let it read their saved profile: each
  answer starts from the rating that says most about it. That is surer than choosing one yourself.
- Use the numbers as they are: what it knows that they miss by is already in them.
- To compare two people, turn one's rating into the other's site and speed, and say on which site the difference is:
  the same gap is more points on Chess.com. To see if somebody's own ratings agree, or which is the odd one, turn each
  one alone into the same speed, with a command for each.
- Ask only for what you need (--to, --clock): everything at once is long.

Examples:
  convert_rating.py 1010 --from chesscom-blitz --to maia --clock 3+2     # what to give maia3 as --elo
  convert_rating.py 1500 --from lichess-blitz --to chesscom-blitz        # from one site to the other
  convert_rating.py 1200 --from chesscom-blitz --to lichess-rapid --to lichess-blitz
  convert_rating.py 1200 --from chesscom-blitz --to lichess-puzzle       # which Lichess puzzles suit them
  convert_rating.py 1500 --from lichess-blitz                            # everything
  convert_rating.py --me --to maia --clock 3+2                           # from all the user's saved ratings (fetch_user.py)
  convert_rating.py --player lichess:SomeName --to chesscom-blitz        # the same for somebody else's saved profile
  convert_rating.py --from lichess-blitz=1517:48:2612 --from lichess-rapid=1632:67:2753 --to lichess-bullet

Several ratings (--from name=rating:deviation:games): the deviation is how unsure the site is of a rating, rd in the saved
profiles. It's low with many recent games, and high with few or old ones. From 90, or with fewer than 30 games, the rating
hasn't settled: then the range is wider, it counts for less or it's left out, and the output says so. For puzzles it's
fewer than 50. Leave out what you don't know (1517, 1517:48 or 1517::2612), and the rating counts as settled in that.

Ratings (--from, --to): lichess-bullet, lichess-blitz, lichess-rapid, lichess-classical, lichess-puzzle,
chesscom-bullet, chesscom-blitz, chesscom-rapid, chesscom-daily, and maia. Chess.com counts long games as rapid.

Clocks (--clock): minutes+seconds, such as 3+2 (180+2 in a PGN), or daily. One that wasn't measured goes between two
that were, or as the most similar, and the output says which.

How far to trust it:
- Half of the people are between the two numbers that it prints. The rest are further off, a few by 300 or more.
- A rating from the same speed is surer than one from another, also for Maia's number, except in 1+0 and 2+1: on Lichess
  blitz is a better start than bullet, and on Chess.com halfway between both is the best. Give both if they have them.
- It's weakest at both ends, above all under 700 on Chess.com and in bullet. Daily varies the most from
  person to person.
- A puzzle rating says less about how somebody plays than a bullet, blitz, rapid or classical rating: start from one of
  those if they have it. Chess.com's daily says the least.
- It says nothing about Chess.com's puzzle ratings, FIDE or other federations, variants, or correspondence ratings on
  Lichess. Don't estimate those from its numbers either: say that it isn't known, and ask for an online rating. If they
  have none and want to play Maia, start somewhere reasonable, say that it's a guess, and change it after a game or two.

How it was measured: data/ratings/METHOD.md, in the skill's own folder. You don't need it to use this.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import functools
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from fetch_user import load_json, my_accounts, parse_user, player_dir  # noqa: E402
from helptext import from_docstring  # noqa: E402
from network import FetchError  # noqa: E402

TABLES = Path(SCRIPTS).parent / "data" / "ratings"
MAIA = "maia"
MAIA_RANGE = 600, 2600
OTHER = {"lichess": "chesscom", "chesscom": "lichess"}
PUZZLE = "lichess-puzzle"
DAILY = "chesscom-daily"
BOTH_THERE = "chesscom-bullet", "chesscom-blitz"  # for Maia in bullet, halfway between both is the best start there
RATINGS = 100, 3500 # what it takes
SURE = 500          # the largest deviation that a site gives
LOWEST = 200        # few people below it were found
HIGHEST = 3000      # and hardly any above it
LOWEST_GAMES = 400  # no games below it were measured, so Maia's number is a guess there
ROW = 100           # from one level to the next
TYPICAL = 50        # the deviation of most settled ratings, which the margins already have in them
UNSETTLED = 90      # from this deviation a rating hasn't settled, nor with fewer games than ENOUGH. As in what we measured
ENOUGH = 30
ENOUGH_PUZZLES = 50
AVERAGE = 75        # "give or take 50 to 100", to add it to the rest
TOGETHER = 1.06     # blitz from bullet and rapid is this much further off than if their errors had nothing in common
LITTLE = 0.1        # a rating that would count for less than this isn't used
HELPS = 0.4         # the same for one that hasn't settled, in its own speed: averaging it was worse for people under this
OLD = 150           # days without playing a speed
OLD_PROFILE = 30    # days since a profile was saved
NO_PUZZLES = "Chess.com's puzzle ratings can't be converted: start from a game rating. "
CLOCK = re.compile(r"(\d+)\+(\d+)")
SITES = {"lichess": "Lichess", "chesscom": "Chess.com"}
ALL = [f"{site}-{speed}" for site, speeds in (("lichess", ("bullet", "blitz", "rapid", "classical", "puzzle")),
                                              ("chesscom", ("bullet", "blitz", "rapid", "daily"))) for speed in speeds] + [MAIA]


class Rating(NamedTuple):
    rating: int
    deviation: float | None = None
    games: int | None = None
    last_played: str | None = None  # only if it was long ago
    saved_on: str | None = None     # the same


class Tables(NamedTuple):
    columns: dict  # the rating of each level in each column
    plays: dict    # the Maia that plays like it at each time control of each site
    within: dict   # how far half of the people are from one rating to another
    maias: dict    # how far Maia's number is in the second one's speed
    more: dict     # what people usually have more than the table says
    heights: dict  # as `within`, where it isn't the same at every rating
    borrowed: set  # the site and time control of what was only measured on the other site


@functools.cache
def tables() -> Tables:
    """METHOD.md, next to the files, says what each one has."""
    def read(name: str) -> list[dict]:
        with open(TABLES / f"{name}.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def points(rows: list[dict], x: str, y: str) -> dict[tuple[str, str], list[tuple[int, int]]]:
        found: dict[tuple[str, str], list[tuple[int, int]]] = {}
        for r in rows:
            found.setdefault((r["from"], r["to"]), []).append((int(r[x]), int(r[y])))
        return found
    rows, margins = read("ratings"), read("margins")
    columns = {c: [(int(r["level"]), int(r[c])) for r in rows if r[c]] for c in rows[0] if c != "level"}
    # "maia-lichess-3+2" is the Maia that plays like the person there, and the rest are the person's ratings
    measured = {tuple(c.split("-")[1:]): columns.pop(c) for c in list(columns) if c.startswith(f"{MAIA}-")}
    clocks = list(dict.fromkeys(clock for _, clock in measured))
    plays = {site: {clock: measured.get((site, clock)) or from_the_other(site, clock, measured) for clock in clocks} for site in SITES}
    within, maias = ({(r["from"], r["to"]): int(r[c]) for r in margins if r[c] and not r["at"]} for c in ("within", "maia"))
    return Tables(columns, plays, within, maias, points(read("corrections"), "at", "more"), points([r for r in margins if r["at"]], "at", "within"),
                  {(site, clock) for site in SITES for clock in clocks if (site, clock) not in measured})


def from_the_other(site: str, clock: str, measured: dict) -> list[tuple[int, int]]:
    """A time control that was only measured on the other site, moved by what the sites differ at the others of its speed."""
    both = [(dict(measured[site, c]), dict(measured[OTHER[site], c])) for s, c in measured
            if s == site and (OTHER[site], c) in measured and speed_at(c, site) == speed_at(clock, site)]
    found = []
    for level, number in measured[OTHER[site], clock]:
        by = []
        for here, there in both:
            near = min(here.keys() & there.keys(), key=lambda x: abs(x - level))
            by.append(here[near] - there[near])
        number += round(sum(by) / len(by)) if by else 0
        if MAIA_RANGE[0] <= number <= MAIA_RANGE[1]:
            found.append((level, number))
    return found


def between(points: list[tuple[float, float]], x: float) -> float:
    """Along the line through these points, and beyond its ends as the last part goes."""
    i = next((i for i in range(1, len(points) - 1) if x <= points[i][0]), len(points) - 1)
    (a, u), (b, v) = points[i - 1], points[i]
    return u + (x - a) * (v - u) / (b - a)


def tens(x: float) -> int:
    return math.floor(x / 10 + 0.5) * 10


def said(name: str) -> str:
    if name == MAIA:
        return "Maia-3"
    site, speed = name.split("-")
    return f"{SITES[site]} {'puzzles' if name == PUZZLE else speed}"


def correction(start: str, to: str, rating: float) -> float:
    """What people with this rating usually have more in the other one than the table says. Beyond its points, the same."""
    return along(tables().more.get((start, to)), rating) or 0


def along(points: list[tuple[int, int]] | None, x: float) -> float | None:
    return between(points, min(max(x, points[0][0]), points[-1][0])) if points else None


def how_far(a: str, b: str, rating: float | None = None) -> int | None:
    """Half of the people are within this many points: as measured, near this rating if it depends on it, or else
    through another rating, as the two errors add up if they are independent."""
    within = tables().within
    if rating is not None and (near := along(tables().heights.get((a, b)), rating)):
        return round(near / 5) * 5
    if step := within.get((a, b)):
        return step
    through = [within[a, m] ** 2 + within[m, b] ** 2 for m in ALL if (a, m) in within and (m, b) in within]
    return round(math.sqrt(min(through)) / 5) * 5 if through else None


def seconds(clock: str) -> int:
    """How long a game lasts for one player, as the sites count it."""
    minutes, increment = map(int, CLOCK.fullmatch(clock).groups())
    return 60 * minutes + 40 * increment


def speed_at(clock: str, site: str) -> str:
    """The speed whose rating a time control counts for on a site."""
    if clock == "daily":
        return clock
    limits = {"lichess": (("bullet", 180), ("blitz", 480), ("rapid", 1500)), "chesscom": (("bullet", 180), ("blitz", 600))}[site]
    return next((speed for speed, under in limits if seconds(clock) < under), "classical" if site == "lichess" else "rapid")


def in_bullet(clock: str) -> bool:
    return speed_at(clock, "lichess") == "bullet"


def played_at(clock: str, site: str) -> str:
    """The rating that a time control counts for on a site, or on the only one that has it."""
    name = f"{site}-{speed_at(clock, site)}"
    return name if name in ALL else f"{OTHER[site]}-{speed_at(clock, site)}"


def maia_within(start: str, clock: str) -> int | None:
    """How far Maia's number is for half of the people, if their rating is from another speed than the one it will play.
    Nothing if it's the same, or as good: then only the average of the people with that rating was measured."""
    to = played_at(clock, start.split("-")[0])
    if to == start or (start == "lichess-blitz" and in_bullet(clock)):
        return None
    return tables().maias.get((start, to)) or how_far(start, to)


def alike(clock: str, measured: dict) -> list[tuple[str, float]]:
    """The measured clocks that stand for this one, and how much of each: itself, the two that it's between, or the
    most similar."""
    if clock in measured:
        return [(clock, 1.0)]
    parts = {c: tuple(map(int, c.split("+"))) for c in measured if c != "daily"}
    wanted = tuple(map(int, clock.split("+")))

    def sharing(line: list[tuple[int, str]], x: int) -> list[tuple[str, float]] | None:
        line.sort()
        for (low, a), (high, b) in zip(line, line[1:]):
            if low < x < high:
                share = (math.log(x + 1) - math.log(low + 1)) / (math.log(high + 1) - math.log(low + 1))
                return [(a, 1 - share), (b, share)]
        return None
    for same, moves in (0, 1), (1, 0):  # the same minutes and another increment, or the other way around
        if found := sharing([(at[moves], c) for c, at in parts.items() if at[same] == wanted[same]], wanted[moves]):
            return found
    lasts = seconds(clock)
    if in_bullet(clock):  # an increment counts for as much as the time that it adds, and nobody has less than 1+0 here
        return sharing([(seconds(c), c) for c in parts if in_bullet(c)], lasts) or [("1+0" if lasts < 60 else "2+1", 1.0)]
    same_kind = [(seconds(c), c) for c, at in parts.items() if bool(at[1]) == bool(wanted[1]) and not in_bullet(c)]
    return sharing(same_kind, lasts) or [(min(same_kind, key=lambda x: abs(x[0] - lasts))[1], 1.0)]  # one that lasts the same, or the last one


def playing(clocks: list[tuple[str, float]], plays: dict) -> list[tuple[int, float]]:
    """The Maia that plays like each level at a clock, or between two."""
    found = [(dict(plays[c]), share) for c, share in clocks]
    return [(level, sum(points[level] * share for points, share in found)) for level in found[0][0] if all(level in points for points, _ in found)]


def way_back(start: str, clock: str | None = None) -> list[tuple[int, int]]:
    """Each rating and its level. Some have another column to start from: METHOD.md says why. Not for the Maia that
    plays like them at that same speed, which was measured by that rating."""
    columns = tables().columns
    same = start == DAILY and clock == "daily"
    return [(there, level) for level, there in (None if same else columns.get(f"from-{start}")) or columns[start]]


def guess(rating: float, start: str, name: str, clock: str | None = None) -> dict:
    """One answer from one rating. `number` has no limits yet, and `added` is the part of it that comes from
    corrections.csv."""
    columns, plays, _, _, _, _, borrowed = tables()
    site = (name if start == MAIA else start).split("-")[0]
    clocks = alike(clock, plays[site]) if clock and MAIA in (start, name) else []
    line = [(maia, level) for level, maia in playing(clocks, plays[site])] if start == MAIA else way_back(start, clock if name == MAIA else None)
    level, measured = between(line, rating), not any((site, c) in borrowed for c, _ in clocks)
    if start == MAIA:
        there = played_at(clock, site)
        own = columns[there]  # the same limits as to Maia
        measured = measured and line[0][1] - ROW < level < line[-1][1] + ROW and own[0][0] <= level <= own[-1][0] and between(own, level) >= LOWEST_GAMES
        if name == there or (name == "lichess-blitz" and in_bullet(clock)):  # as good as the one that it plays, as in maia_within
            return {"number": between(columns[name], level), "within": None, "measured": measured, "added": 0.0}
        got = guess(between(columns[there], level), there, name)  # from the rating that it plays like
        return got | {"within": round(math.hypot(got["within"], AVERAGE) / 5) * 5, "measured": got["measured"] and measured}
    measured = measured and line[0][0] <= rating <= line[-1][0]
    if name != MAIA:
        added = correction(start, name, rating)
        few = start == PUZZLE and name.startswith("chesscom")  # few people with both were found
        return {"number": between(columns[name], level) + added, "within": how_far(start, name, rating), "measured": measured and not few, "added": added}
    number = added = 0.0
    for c, share in clocks:
        rows, there, moved = plays[site][c], played_at(c, site), level
        plain = between(rows, level)
        if in_bullet(c):  # by people's moves, which don't follow their bullet rating so closely
            by = correction(start, f"{MAIA}-{c}", rating)
        else:             # the number of who has the corrected rating in the speed that it will play
            if more := correction(start, there, rating):
                moved = between([(r, at) for at, r in columns[there]], between(columns[there], level) + more)
            by = between(rows, moved) - plain
        # A row is left empty if its own rating has too few games, so what was measured ends somewhere before it
        measured = measured and rows[0][0] - ROW < moved < rows[-1][0] + ROW
        number, added = number + share * (plain + by), added + share * by
    return {"number": number, "within": maia_within(start, clock), "measured": measured and rating >= LOWEST_GAMES, "added": added}


def finished(name: str, got: dict) -> dict:
    """With the limits of what can be said, except for their own rating, which is as it is."""
    got = dict(got)
    number, own = got.pop("number"), got.get("used") == [name]
    number = number if own else tens(number)
    got["added"] = tens(got["added"])
    if name == MAIA:
        low, high = MAIA_RANGE
        outside = {"outside": "lowest" if number < low else "highest"} if not low <= number <= high else {}
        return {"elo": min(max(number, low), high)} | got | outside
    outside = None if own else f"under {LOWEST}" if number < LOWEST else f"over {HIGHEST}" if number > HIGHEST else None
    return {"rating": None if outside else number} | got | ({"outside": outside} if outside else {})


def few(name: str, r: Rating) -> bool:
    return r.games is not None and r.games < (ENOUGH_PUZZLES if name == PUZZLE else ENOUGH)


def settled(name: str, r: Rating) -> bool:
    """What isn't known counts as settled."""
    return (r.deviation or 0) < UNSETTLED and not few(name, r)


def played(name: str, games: int) -> str:
    return f"{games} {'puzzle' if name == PUZZLE else 'game'}{'s' * (games != 1)}"


def unsure(name: str, r: Rating) -> float:
    """How far off the rating itself is for half of the people, by its deviation and its games. METHOD.md has how well it fits."""
    over = math.sqrt(max(0, (r.deviation or 0) ** 2 - TYPICAL ** 2)) / 1.48
    return over if r.games is None or name == PUZZLE else math.hypot(0.8 * over, 500 / math.sqrt(r.games + 5))


def together(parts: dict[str, dict], shares: dict[str, float]) -> dict:
    """One answer from several, by how much each of them counts."""
    total = sum(shares.values())
    return {"measured": all(parts[n]["measured"] for n in shares)} | {k: sum(parts[n][k] * s for n, s in shares.items()) / total for k in ("number", "added")}


def sides(have: dict[str, Rating], clock: str) -> list[list[str]]:
    """On each site, the ratings to start from for Maia: of the speed that it will play, or what comes closest."""
    def off(name: str) -> float:
        return math.hypot(maia_within(name, clock) or 0, unsure(name, have[name]))
    found = []
    for site in SITES:
        speed = speed_at(clock, site)
        speeds = {"bullet": ("bullet", "blitz"), "classical": ("rapid", "classical")}.get(speed, (speed,))
        names = [n for n in (f"{site}-{s}" for s in speeds) if n in have]
        if site == "lichess" and len(names) == 2:  # only one: METHOD.md, "Who plays 2+1" and "Several ratings"
            other, first = names
            names = [first if settled(first, have[first]) or off(first) <= off(other) else other]
        if names:
            found.append(names)
    return found


def for_maia(have: dict[str, Rating], clock: str, found: dict[str, dict]) -> dict | None:
    """From the ratings of `sides`, each site by how sure it is, as nothing says which one to trust."""
    def weight(name: str, of: list[str]) -> float:
        within = 0 if len(of) > 1 else found[name]["within"] or 0
        return 1 / (AVERAGE ** 2 + within ** 2 + unsure(name, have[name]) ** 2)
    groups = sides(have, clock)
    while True:
        by_site = {of[0].split("-")[0]: {n: weight(n, of) for n in of} for of in groups}
        # Two of one site count as the surest of them, not as twice as sure
        shares = {n: w / sum(each.values()) * max(each.values()) for each in by_site.values() for n, w in each.items()}
        total = sum(shares.values())
        if all(s >= LITTLE * total for s in shares.values()):
            break
        least = min(shares, key=shares.get)
        groups = [left for of in groups if (left := [n for n in of if n != least])]
    if not shares:
        return None
    # As sure as the surest one: what the average is off by isn't less with two
    surest = max(shares, key=shares.get)
    pair = any(surest in of and len(of) > 1 for of in groups)  # both of Chess.com, where either one is as good
    direct = (pair or found[surest]["within"] is None) and settled(surest, have[surest])
    off = 1 / math.sqrt(max(w for each in by_site.values() for w in each.values()))
    got = together(found, shares) | {"within": None if direct else round(off / 5) * 5, "used": list(shares)}
    if len(shares) > 1:
        got |= {"each": {n: finished(MAIA, found[n])["elo"] for n in shares}, "share": {n: round(s / total, 2) for n, s in shares.items()}}
    return got


def best(have: dict[str, Rating], name: str, clock: str | None = None) -> dict:
    """One answer, from the rating that is surest for it, or from several if that is surer."""
    # In a fixed order, so that the one they were given in doesn't decide between two that are as sure: first the same site
    site = DAILY.split("-")[0] if name == MAIA and clock == "daily" else name.split("-")[0]
    order = sorted(have, key=lambda n: (not n.startswith(site), ALL.index(n)))
    found = {n: {"number": have[n].rating, "within": None, "measured": True, "added": 0} if n == name else guess(have[n].rating, n, name, clock) for n in order}
    # Their own rating in that speed, or for Maia what stands for it. If it has settled, there is nothing to guess
    direct = {n for n in order if n == name or (name == MAIA and found[n]["within"] is None)}
    own = None
    if direct:
        own = for_maia(have, clock, found) if name == MAIA else found[name] | {"used": [name]}
        if any(settled(n, have[n]) for n in direct) or not direct & set(own["used"]):
            return finished(name, own)
    off = {(n,): math.hypot(found[n]["within"] or 0, unsure(n, have[n])) for n in order}
    answers = {(n,): found[n] for n in order}
    for site in SITES:  # blitz is between bullet and rapid
        pair = f"{site}-bullet", f"{site}-rapid"
        if set(pair) <= set(have) and (speed_at(clock, site) == "blitz" if name == MAIA else name == f"{site}-blitz"):
            # A correction is for who is only known by that rating. Of who is low in both, less is missing
            parts = {n: found[n] | {"number": found[n]["number"] - found[n]["added"] / 2, "added": found[n]["added"] / 2} for n in pair}
            shares = {n: off[n,] ** -2 for n in pair}
            answers[pair], off[pair] = together(parts, shares), TOGETHER / math.sqrt(sum(shares.values()))
    used = min((u for u in off if not direct & set(u)), key=off.get, default=None)
    answer, margin = (answers[used] | {"used": list(used)}, off[used]) if used else (own, None)
    if own:
        sure = min(off[n,] for n in own["used"])
        if not used or not sure or (sure <= margin and {PUZZLE, DAILY} & set(used)):  # those say too little to average them
            answer, margin = own, sure
        elif sure ** -2 >= HELPS * (sure ** -2 + margin ** -2) and not {PUZZLE, DAILY} & set(used):
            shares = {"own": sure ** -2, "others": margin ** -2}
            answer, margin = together({"own": own, "others": answer}, shares) | {"used": [*own["used"], *used]}, 1 / math.sqrt(sum(shares.values()))
    if name == MAIA:
        margin = math.hypot(margin, AVERAGE)  # what was measured is between ratings, and this is off by that too
    return finished(name, answer | {"within": round(margin / 5) * 5 or None})


def convert(have: dict[str, Rating], to: list[str], clock: str | None = None) -> dict:
    """Everything that was asked for, each from the rating that is surest for it, and what to say about it."""
    answer = {"have": {n: {k: v for k, v in r._asdict().items() if v is not None or k not in ("last_played", "saved_on")} for n, r in have.items()}, "to": {}}
    clocks = tables().plays["lichess"]
    if clock:
        answer |= {"clock": clock, "clock_used": [c for c, _ in alike(clock, clocks)]}
    for name in to:
        if name == MAIA and not clock:
            answer["to"][MAIA] = {"by_clock": {c: best(have, MAIA, c) for c in clocks}}
        else:
            answer["to"][name] = best(have, name, clock)
    return answer | {"notes": notes(have, answer)}


def notes(have: dict[str, Rating], answer: dict) -> list[str]:
    """What whoever reads the answer needs to know, and nothing that doesn't apply to it."""
    found, clock = answer["to"], answer.get("clock")
    ratings = {n: one for n, one in found.items() if n != MAIA}
    maias = found[MAIA].get("by_clock") or {clock: found[MAIA]} if MAIA in found else {}
    every = [*ratings.values(), *maias.values()]
    used = {n for one in every for n in one["used"]}
    out = []
    for name, r in have.items():
        if not settled(name, r):
            why = f"only {played(name, r.games)}" if few(name, r) else f"a deviation of {r.deviation:g}"
            then = ("it was left out: the others say more" if name not in used
                    else "it counts for less" if any(name in one["used"] and any(unsure(n, have[n]) < unsure(name, r) for n in one["used"]) for one in every)
                    else "the range is wider" if unsure(name, r) else "it may say less about them than usual")
            out.append(f"{said(name)} {r.rating} hasn't settled ({why}), so {then}.")
            if name in used and name != PUZZLE and (few(name, r) or (r.deviation > 150 and (r.games or 0) < 1000)):
                out.append("A rating like that is usually too low, often by about 100: ask again when they have played more.")
        if r.last_played and name in used:
            out.append(f"{said(name)} was last played on {r.last_played}, so it may say little about now.")
    for site, day in dict.fromkeys((n.split("-")[0], r.saved_on) for n, r in have.items() if r.saved_on and n in used):
        out.append(f"Their {SITES[site]} ratings were saved on {day}: fetch_user.py gets the ones of now.")
    if any(not one["measured"] and not one.get("outside") for one in every):
        out.append("Where it says \"rough guess\", few games or people were found near that rating, or none at that time control.")
    if maias:
        if clock == "daily":
            out.append("In daily games people blunder less than Maia's random moves: the first move of its list is closer to them.")
        else:
            out.append("Play the move that it says after \"would play\", not the first of its list, which is stronger than the person.")
            if "daily" in maias:
                out.append("In daily it's the other way around: people blunder less there than Maia's random moves, so the first of its list is closer to them.")
        if any(one["within"] is None and not one.get("outside") for one in maias.values()):
            out.append("\"Give or take 50 to 100\" is for the average person with that rating. How far one person can be isn't known, and it may be more.")
        if used != {PUZZLE}:
            bullet = [one["used"] for c, one in maias.items() if in_bullet(c)]
            if any("lichess-blitz" not in u and not set(BOTH_THERE) <= {*u, *have} for u in bullet):
                out.append("For Maia in bullet, such as 1+0 or 2+1, people's moves follow a settled Lichess blitz rating best, or Chess.com's bullet and blitz together: give those if they have them.")
            if any(one["within"] and not in_bullet(c) and not any(n in (f"{s}-{speed_at(c, s)}" for s in SITES) for n in one["used"]) for c, one in maias.items()):
                out.append("A settled rating in the speed that Maia will play is a surer start: give it if they have one.")
        if "lichess-bullet" in have and any(in_bullet(c) and "lichess-blitz" in one["used"] for c, one in maias.items()):
            out.append("It leaves their Lichess bullet rating out of 1+0 and 2+1 on purpose: people's moves follow the blitz one better.")
        if max(one["elo"] for one in maias.values()) >= 2000:
            out.append("From 2000 up, Maia's larger networks (23m and 79m) may need about 50 more.")
        two = [[sum(s for n, s in one["share"].items() if n.startswith(site)) for site in SITES] for one in maias.values() if len({n.split("-")[0] for n in one.get("share", {})}) > 1]
        if two:
            out.append(("Their ratings on both sites are about as sure, so it's halfway between them" if all(max(s) <= 0.55 for s in two) else "It's between their two sites, closer to the one with the surer rating")
                       + " (in brackets, the number by each rating alone). If they play more seriously on one, its number may be closer.")
    if MAIA in have:
        if any(one["within"] is None and not one.get("outside") for one in ratings.values()):
            out.append("\"Give or take 50 to 100\" is for the average person that it plays like. How far one person can be isn't known, and it may be more.")
        out.append("It plays like them, mistakes included. That doesn't say who would win.")
    others = [[u for u in one["used"] if u != n] for n, one in ratings.items()]  # not what says it of itself
    if any(PUZZLE in u for u in [*others, *(one["used"] for one in maias.values())]):
        out.append("A puzzle rating says little about how somebody plays" + (": if they have a bullet, blitz, rapid or classical rating, start from that one." if set(have) <= {PUZZLE, DAILY} else ", but it's surer than their other ratings here."))
    if PUZZLE in ratings:
        out.append("For puzzles that they'd solve about three times out of four, take 200 less." + ("" if PUZZLE in ratings[PUZZLE]["used"] else " The number is for people who have done 50 puzzles or more: the rest may be further off."))
    from_daily = MAIA in have and clock == "daily"  # that Maia plays like their daily rating
    if any(DAILY in u for u in others) or any(DAILY in one["used"] for c, one in maias.items() if c != "daily") or (from_daily and set(ratings) != {DAILY}):
        out.append("Chess.com's daily says little about anything else. People who play a lot of it usually have less than these numbers, and the rest have more. "
                   + ("" if from_daily else "Ask for another rating. If they have none, start a bit lower if they play a lot of daily, and change it if it doesn't fit."))
    if DAILY in ratings and DAILY not in ratings[DAILY]["used"] and not from_daily:
        out.append("The Chess.com daily number is very unsure for one person: people who play a lot of daily usually have more than it says, and the rest have less.")
    if any(n != PUZZLE and one["used"] != [n] for n, one in ratings.items()) and MAIA not in have:
        out.append("Some people are simply better at one speed or on one site, so theirs can be further off.")
    return [*out, "An estimate of our own from January 2027, not an official conversion."]


def show(answer: dict) -> None:
    have, clock = answer["have"], answer.get("clock")
    alone = len(have) == 1

    def rated(name: str) -> str:
        r = have[name]
        known = ([f"deviation {r['deviation']:g}"] if r["deviation"] is not None else []) + ([played(name, r["games"])] if r["games"] is not None else [])
        return f"{said(name)} {r['rating']}" + (f" ({', '.join(known)})" if known else "")

    def half(number: int, got: dict, verb: str, ends: tuple[int, int]) -> str:
        low, high = (min(max(tens(number + by), ends[0]), ends[1]) for by in (-got["within"], got["within"]))
        return f" (half of the people like this {verb} between {low} and {high})"

    def source(name: str, got: dict) -> str:
        if got["used"] == [name]:
            return ", from that rating itself"
        if alone:
            return ""
        *first, last = (said(n) + (f" ({got['each'][n]})" if "each" in got else "") for n in got["used"])
        return f", from {', '.join(first)}{' and ' if first else ''}{last}"

    def maia(got: dict) -> str:
        if limit := got.get("outside"):
            return f"--elo {got['elo']}, the {limit} that it has: it probably plays {'better' if limit == 'lowest' else 'worse'} than they do" + source(MAIA, got)
        return f"--elo {got['elo']}{rough(got)}" + (half(got["elo"], got, "need", MAIA_RANGE) if got["within"] else ", give or take 50 to 100") + source(MAIA, got)

    def rating(got: dict) -> str:
        if got.get("outside"):
            return got["outside"]
        ends = (LOWEST - 100, HIGHEST + 200) if LOWEST <= got["rating"] <= HIGHEST else RATINGS  # beyond, it's their own rating
        return f"{got['rating']}{rough(got)}" + (half(got["rating"], got, "are", ends) if got["within"] else ", give or take 50 to 100" if MAIA in have else "")

    def rough(got: dict) -> str:
        return "" if got["measured"] else " (rough guess)"
    like = "" if not clock or answer["clock_used"] == [clock] else f" (not measured: {'between ' if len(answer['clock_used']) > 1 else 'as in '}{' and '.join(answer['clock_used'])})"
    if MAIA in have:
        print(f"Maia-3 at --elo {have[MAIA]['rating']} plays like somebody at {clock}{like} who has about:")
    else:
        print(f"With {', '.join(map(rated, have))}:")
    for name, got in answer["to"].items():
        if name != MAIA:
            print(f"  {said(name)}: {rating(got)}{source(name, got)}")
        elif clock:
            print(f"  Maia-3 at {clock}{like}: {maia(got)}")
        else:
            print("  Maia-3, by the time control it will play:")
            same: dict[str, list[str]] = {}
            for c, one in got["by_clock"].items():
                same.setdefault(maia(one), []).append(c)
            for text, clocks in same.items():
                print(f"    {', '.join(clocks)}: {text}")
    print()
    print("\n".join(answer["notes"]))


def column(text: str) -> str:
    name = re.sub(r"[\s_-]+", "-", text.lower().replace(".", "").strip()).replace("chess-com", "chesscom")
    name = {"maia3": MAIA, "maia-3": MAIA}.get(name, re.sub("puzzles$", "puzzle", name))
    if name not in ALL:
        why = (f"Say on which site: {' or '.join(n for n in ALL if n.endswith(f'-{name}'))}. {NO_PUZZLES if name == 'puzzle' else ''}" if any(n.endswith(f"-{name}") for n in ALL)
               else NO_PUZZLES if name.startswith("chesscom-puzzle")
               else "FIDE, national and other sites' ratings weren't measured, so don't guess one from this either. " if not name.startswith(tuple(SITES)) else "")
        raise argparse.ArgumentTypeError(f"{text!r} isn't one of {', '.join(ALL)}. {why}".strip())
    return name


def given(text: str) -> tuple[str, Rating | None]:
    """lichess-blitz, or lichess-blitz=1500, or with its deviation and its games, lichess-blitz=1500:48:2612."""
    name, equals, number = text.partition("=")
    if not equals:
        return column(name), None
    if not (m := re.fullmatch(r"(\d+)(?::(\d+(?:\.\d+)?)?(?::(\d+))?)?", number.strip())):
        raise argparse.ArgumentTypeError(f"{text!r} isn't like lichess-blitz=1500, or lichess-blitz=1500:48:2612 with its deviation and its games")
    if m[2] and float(m[2]) > SURE:
        raise argparse.ArgumentTypeError(f"{text!r}: a deviation is {SURE} at most. The games go after a second colon, such as lichess-blitz=1500::2612")
    return column(name), Rating(int(m[1]), float(m[2]) if m[2] else None, int(m[3]) if m[3] else None)


def number(value, low: float, high: float) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high else None


def day(value) -> dt.date | None:
    try:
        return dt.datetime.fromisoformat(value).date()
    except (TypeError, ValueError):
        return None


def saved(accounts: list[tuple[str, str]]) -> dict[str, Rating]:
    """The ratings in the saved profiles of these accounts."""
    have = {}
    for site, name in accounts:
        profile = load_json(path := os.path.join(player_dir(site, name), "profile.json"), None)
        if not profile:
            raise ValueError(f"there is no saved profile of {site}:{name}: fetch_user.py {site}:{name}")
        ratings = profile.get("ratings", {}) if isinstance(profile, dict) else None
        if not isinstance(ratings, dict):
            raise ValueError(f"{path} isn't a profile that can be read: fetch_user.py {site}:{name} saves it again")
        fetched = day(profile.get("fetched_at"))
        for speed, r in ratings.items():
            # One that can't be right is skipped, and the rest are still good
            if (column := f"{site}-{speed}") in ALL and isinstance(r, dict) and (rating := number(r.get("rating"), *RATINGS)):
                last = day(r.get("last_played"))
                old = last and fetched and (fetched - last).days > OLD
                have[column] = Rating(round(rating), number(r.get("rd"), 0, SURE), number(r.get("games"), 0, math.inf), str(last) if old else None,
                                      str(fetched) if fetched and (dt.date.today() - fetched).days > OLD_PROFILE else None)
    return have


def asked(opts: argparse.Namespace) -> tuple[dict[str, Rating], list[str], str | None]:
    """What they have, what to estimate and the time control."""
    have: dict[str, Rating] = {}
    if opts.me and opts.player:
        raise ValueError("--me and --player are two people: ask about one at a time")
    accounts = [parse_user(u) for u in opts.player]
    if len({site for site, _ in accounts}) < len(accounts):
        raise ValueError("--player twice on one site: give one account on each, of the same person")
    if opts.me and not (accounts := list(my_accounts().items())):
        raise ValueError("the user's accounts aren't known here: fetch_user.py lichess:<name> chesscom:<name> --set-me")
    if accounts:
        have = saved(accounts)
    if opts.rating is not None:
        if len(opts.start) != 1 or opts.start[0][1] or accounts:
            raise ValueError("give each rating once: with its name (--from lichess-blitz=1500), or alone if there is only one (1500 --from lichess-blitz)")
        opts.start = [(opts.start[0][0], Rating(opts.rating))]
    names = [name for name, _ in opts.start]
    if twice := [n for n in dict.fromkeys(names) if names.count(n) > 1]:
        raise ValueError(f"{twice[0]} is there twice: give each rating once")
    for name, r in opts.start:
        if r is None:
            raise ValueError(f"each one needs its number, such as 1500 --from {name}, or --from {name}=1500")
        have[name] = r
    if not have:
        raise ValueError("there are no ratings in that profile to start from" if accounts else
                         "give one rating and what it is (1500 --from lichess-blitz), or each one with its own (--from lichess-blitz=1500), or --me")
    if wrong := [n for n, r in have.items() if not RATINGS[0] <= r.rating <= RATINGS[1]]:
        raise ValueError("the rating must be between {} and {}: {}".format(*RATINGS, ", ".join(wrong)))

    clock = None
    if len(opts.clock) > 1:
        raise ValueError("one --clock at a time: ask again for the other one, or leave it out to get them all")
    for text in opts.clock:
        clock = re.sub(r"\s", "", text.lower())
        if clock != "daily" and not (CLOCK.fullmatch(clock) and seconds(clock)):
            raise ValueError(f"--clock is minutes+seconds, such as 3+2, or daily, not {text!r}")
        clock = clock if clock == "daily" else "+".join(str(int(n)) for n in clock.split("+"))
    to = opts.to or [n for n in ALL if (n not in have or not settled(n, have[n])) and (n != MAIA or set(have) != {PUZZLE})]
    if MAIA in have:
        if len(have) > 1 or MAIA in to:
            raise ValueError("maia can't be one of several ratings, nor be converted to itself: from maia, ask for people's ratings")
        if have[MAIA].deviation is not None or have[MAIA].games is not None:
            raise ValueError("maia's number has no deviation nor games: --from maia=1500")
        if not MAIA_RANGE[0] <= have[MAIA].rating <= MAIA_RANGE[1]:
            raise ValueError("Maia-3 goes from {} to {}".format(*MAIA_RANGE))
        if not clock:
            raise ValueError("from maia, say at which time control (--clock 3+2): the same Maia plays like a stronger person with less time")
    elif clock and MAIA not in to:
        raise ValueError("--clock is for Maia-3's number: with --to maia or --from maia")
    return have, to, clock


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("rating", type=int, nargs="?", help="one rating; --from says what it is")
    ap.add_argument("--from", dest="start", type=given, action="append", default=[], metavar="RATING", help="what that number is, such as chesscom-blitz; or several times, each with its own, and how settled it is: chesscom-blitz=1010:45:300")
    ap.add_argument("--me", action="store_true", help="start from all the ratings in the user's saved profiles")
    ap.add_argument("--player", action="append", default=[], metavar="USER", help="the same with somebody's, as in fetch_user.py; once more for their account on the other site")
    ap.add_argument("--to", type=column, action="append", metavar="RATING", help="what to estimate; can be repeated (default: everything, but not maia from puzzles)")
    ap.add_argument("--clock", action="append", default=[], help="with maia: the time control, such as 3+2")
    ap.add_argument("--json", action="store_true", help="print it as data")
    opts = ap.parse_args(argv)
    try:
        answer = convert(*asked(opts))
    except (ValueError, FetchError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if opts.json:
        print(json.dumps(answer))
    else:
        show(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
