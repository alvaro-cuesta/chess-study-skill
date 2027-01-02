#!/usr/bin/env python3
"""Estimate one rating from another: Lichess, Chess.com, their speeds, and the number to give Maia-3 (--elo).

Read first:
- It's a guess about people like this one, from our own measurements (January 2027), not an official
  conversion. Say so, with the margin that it prints.
- For Maia-3, say which time control it will play (--clock): Maia has no clock, and people play worse with less.
  The same the other way around: from maia, --clock says in which one it plays like the person.
- If they have several ratings, give all of them, with how settled each is, or let it read their saved profile: each
  answer starts from the rating that says most about it. That is surer than choosing one yourself.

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
profiles. It's low with many recent games, and high with few or old ones: over 110 it hasn't settled. The number of games
counts too, because few games say less even when it's low. Leave out what you don't know (1517, 1517:48 or 1517::2612),
and the rating counts as settled in that.

Ratings (--from, --to): lichess-bullet, lichess-blitz, lichess-rapid, lichess-classical, lichess-puzzle,
chesscom-bullet, chesscom-blitz, chesscom-rapid, chesscom-daily, and maia. Chess.com counts long games as rapid.

Clocks (--clock): minutes+seconds, such as 3+2, or daily. One that wasn't measured goes between two that were, or as
the most similar, and the output says which.

How far to trust it:
- Half of the people are within the margin that it prints. The rest are further off, a few by 300 or more.
- A rating from the same speed is surer than one from another, also for Maia's number, except in 1+0 and 2+1: on Lichess
  blitz is a better start than bullet, and on Chess.com halfway between both is the best. Give both if they have them.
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
import datetime as dt
import functools
import json
import math
import os
import re
import sys
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from fetch_user import load_json, my_accounts, parse_user, player_dir  # noqa: E402
from helptext import from_docstring  # noqa: E402
from network import FetchError  # noqa: E402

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
# How much Maia's number usually misses where usually() says so, from a rating in another speed. METHOD.md has where
# it's from, and why Lichess blitz and low rapid have none to bullet, nor Chess.com's rapid
MAIA_MISSES = {("lichess-bullet", "blitz", "more"): 100, ("lichess-bullet", "rapid", "more"): 150,
               ("lichess-rapid", "bullet", "less"): 110,
               ("lichess-rapid", "blitz", "more"): 70, ("lichess-rapid", "blitz", "less"): 50, ("chesscom-bullet", "rapid", "less"): 135,
               ("chesscom-blitz", "rapid", "less"): 50, ("chesscom-rapid", "blitz", "more"): 45}
# In bullet on Chess.com the moves say it: from which rating and under which other, and how much more Maia's number should be
MISSES_IN_BULLET = {("chesscom-blitz", "1+0"): (600, 1400, 140), ("chesscom-rapid", "1+0"): (0, 1400, 180), ("chesscom-rapid", "2+1"): (0, 1400, 60)}
TOGETHER_THERE = "chesscom-bullet", "chesscom-blitz"  # for Maia in bullet, halfway between both is the best start there
FASTEST_FIRST = "bullet", "blitz", "rapid", "classical", "daily"
SAME = ", give or take 50 to 100"  # Maia's number from a rating in the speed that it will play
TYPICAL = 50      # the deviation of most settled ratings, which the margins already have in them
UNSETTLED = 110   # from here a rating is a guess itself. Lichess marks it with a question mark
TOGETHER = 1.06   # blitz from bullet and rapid is this much further off than if their errors had nothing in common
OLD = 150         # days without playing a speed
CLOCK = re.compile(r"(\d+)\+(\d+)")
SITES = {"lichess": "Lichess", "chesscom": "Chess.com"}


@functools.cache
def tables() -> tuple[dict, dict, dict, dict]:
    """The rating of each level in each column, the Maia that plays like it at each time control of each site, how far
    half of the people are from one rating to another, and how far Maia's number is in the second one's speed. METHOD.md,
    next to them, says what each file has."""
    def read(name: str) -> list[dict]:
        with open(TABLES / f"{name}.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    rows = read("ratings")
    columns = {c: [(int(r["level"]), int(r[c])) for r in rows if r[c]] for c in rows[0] if c != "level"}
    # "maia-lichess-3+2" is the Maia that plays like the person there, and the rest are the person's ratings
    measured = {tuple(c.split("-")[1:]): columns.pop(c) for c in list(columns) if c.startswith(f"{MAIA}-")}
    # A clock that was only measured on the other site is taken from there
    plays = {site: {clock: measured.get((site, clock)) or next(v for (_, c), v in measured.items() if c == clock)
                    for _, clock in measured} for site in SITES}
    within, maias = ({(r["from"], r["to"]): int(r[c]) for r in read("margins") if r[c]} for c in ("within", "maia"))
    return columns, plays, within, maias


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


def in_bullet(clock: str | None) -> bool:
    """Whether Maia will play bullet, or every time control. There, blitz is a better start than bullet on Lichess, and both
    together are on Chess.com. METHOD.md, "Who plays 2+1"."""
    return clock is None or speed_at(clock, "lichess") == "bullet"


def maia_within(start: str, clock: str, within: dict, maias: dict) -> int | None:
    """How far Maia's number is for half of the people, if their rating is from another speed than the one it will play.
    Nothing if it's the same, or as good: then only the average of the people with that rating was measured."""
    site, speed = start.split("-")
    if (played := speed_at(clock, site)) == speed or (start == "lichess-blitz" and in_bullet(clock)):
        return None
    to = f"{site}-{played}" if f"{site}-{played}" in ALL else f"chesscom-{played}"
    return maias.get((start, to)) or how_far(start, to, within)


def usually(start: str, name: str, level: float) -> str | None:
    """Which way people are from the guess at both ends, where it goes too far. METHOD.md has how much."""
    if start == PUZZLE and name in ("lichess-rapid", "lichess-classical") and level < LOW_PUZZLE:
        return "less"
    if {MAIA, PUZZLE, DAILY} & {start, name}:  # in daily it depends on how much of it they play: about_daily()
        return None
    before, (site, after) = start.split("-")[1], name.split("-")
    faster = FASTEST_FIRST.index(after) < FASTEST_FIRST.index(before)
    if (start, name) == ("chesscom-blitz", "chesscom-rapid") and level < LOW_RAPID:
        return "less"
    if (start, name) == ("lichess-rapid", "chesscom-rapid") and level < ENDS[0]:
        return "more"  # and not the other way, which is right
    if {start, name} == set(LOW_THERE) and level < LOW_THERE[start]:
        return "more" if faster else "less"
    if level < ENDS[0]:
        # Chess.com's rapid doesn't come out too low here
        return "more" if faster or (site == "lichess" and before == "bullet" and after in ("blitz", "rapid")) else None
    # Too few people were found this high on Chess.com
    return "less" if level >= ENDS[1] and faster and site == "lichess" else None


def maia_side(start: str, clock: str, level: float, rating: int) -> tuple[str, int] | None:
    """Which way Maia's number usually misses, and by how much: where the rating in the speed that it will play does."""
    nearest = max(alike(clock, tables()[1]["lichess"]), key=lambda c: c[1])[0]
    low, under, by = MISSES_IN_BULLET.get((start, nearest), (0, 0, 0))
    if low <= rating < under:
        return "more", by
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
                if side := maia_side(start, clock, level, rating):
                    answer["to"][MAIA] |= dict(zip(("usually", "usually_by"), side))
            else:
                answer["to"][MAIA] = {"by_clock": {c: elo([(c, 1.0)]) for c in plays[site]},
                                      "within": {c: maia_within(start, c, within, maias) for c in plays[site]},
                                      "usually": {c: side for c in plays[site] if (side := maia_side(start, c, level, rating))},
                                      "guesses": [c for c in plays[site] if not near([(c, 1.0)])]}
        else:
            there = round(between(ladder[name], level) / 10) * 10
            answer["to"][name] = {"rating": there if there >= LOWEST else None, "within": None if start == MAIA else how_far(start, name, within)}
            if there >= LOWEST and (side := usually(start, name, level)):
                answer["to"][name]["usually"] = side
    return answer


def unsure(within: int | None, deviation: float | None, games: int | None) -> float:
    """A margin with what the deviation of the rating and its number of games add to it. METHOD.md has how well it fits."""
    over = math.sqrt(max(0, (deviation or 0) ** 2 - TYPICAL ** 2)) / 1.48
    if games is None or not within:  # for a rating's own speed there is only what the site says
        return math.hypot(within or 0, over)
    return math.hypot(within, 0.8 * over, 500 / math.sqrt(games + 5))


def halfway(parts: list[dict]) -> dict:
    """Maia's number in the middle of several, each from one rating or already in the middle of some."""
    return {"elo": round(sum(one["elo"] for one in parts) / len(parts) / 10) * 10, "within": None, "measured": all(one["measured"] for one in parts),
            "used": [u for one in parts for u in one["used"]],
            "each": {k: elo for one in parts for k, elo in one.get("each", {one["used"][0]: one["elo"]}).items()}}


def from_several(have: dict[str, tuple[int, float | None, int | None]], to: list[str], clock: str | None) -> dict:
    """Each answer from the rating that is surest for it. Blitz, which is between bullet and rapid, from both together."""
    def best(name: str, clock: str | None = None) -> tuple[float, dict]:
        found = []
        for start, (rating, deviation, games) in have.items():
            if start == name:
                one = {"rating": rating, "within": None, "measured": True}
            else:
                whole = convert(rating, start, [name], clock)
                one = whole["to"][name] | {"measured": whole["measured"]}
            found.append((unsure(one["within"], deviation, games if start != PUZZLE else None), deviation or TYPICAL, len(found), one | {"used": [start]}))
        by_start = {one["used"][0]: (off, one) for off, _, _, one in found}
        for site in SITES:
            blitz, pair = f"{site}-blitz", [f"{site}-{s}" for s in ("bullet", "rapid")]
            if not all(p in have for p in pair) or (speed_at(clock, site) != "blitz" if name == MAIA else name != blitz):
                continue
            parts = [by_start[p] for p in pair]
            key = "elo" if name == MAIA else "rating"
            if all(one[key] for _, one in parts):
                share = [off ** -2 for off, _ in parts]
                there = round(sum(one[key] * s for (_, one), s in zip(parts, share)) / sum(share) / 10) * 10
                found.append((TOGETHER / math.sqrt(sum(share)), TYPICAL, len(found), {key: there, "measured": all(one["measured"] for _, one in parts), "used": pair}))
        if name == MAIA and in_bullet(clock):
            if "lichess-blitz" in by_start and by_start["lichess-blitz"][0] < 50:
                found = [f for f in found if f[3]["used"] != ["lichess-bullet"]]
            if all(p in have and unsure(None, *have[p][1:]) < 50 for p in TOGETHER_THERE):
                parts = [by_start[p][1] for p in TOGETHER_THERE]
                found = [f for f in found if f[3]["used"][0] not in TOGETHER_THERE]
                found.insert(0, (0, TYPICAL, -1, halfway(parts)))
        # Nothing says which site to trust if both have a settled rating in the speed that Maia will play
        same = [one for off, _, _, one in found if name == MAIA and one.get("within", 0) is None and off < 50]
        if len(same) > 1:
            return halfway(same)
        off, _, _, one = min(found, key=lambda f: f[:3])
        # A settled rating in the same speed: for Maia, only the average of the people with it was measured
        return one | {"within": None if off < 50 and one["used"] != [name] else round(off / 5) * 5}

    answer = {"have": {n: {"rating": r, "deviation": d, "games": g} for n, (r, d, g) in have.items()}, "to": {}}
    if clock:
        answer |= {"clock": clock, "clock_used": [c for c, _ in alike(clock, tables()[1]["lichess"])]}
    for name in to:
        if name != MAIA or clock:
            answer["to"][name] = best(name, clock if name == MAIA else None)
            continue
        each = {c: best(MAIA, c) for c in tables()[1]["lichess"]}
        answer["to"][MAIA] = {"by_clock": {c: one["elo"] for c, one in each.items()}, "within": {c: one["within"] for c, one in each.items()},
                              "used": {c: one["used"] for c, one in each.items()}, "guesses": [c for c, one in each.items() if not one["measured"]],
                              "each": {c: one["each"] for c, one in each.items() if "each" in one},
                              "usually": {c: (one["usually"], one["usually_by"]) for c, one in each.items() if "usually" in one}}
    return answer


def saved(accounts: list[tuple[str, str]]) -> tuple[dict, list[str]]:
    """The ratings in the saved profiles of these accounts, and what to say about the ones not played lately."""
    have, notes = {}, []
    for site, name in accounts:
        profile = load_json(os.path.join(player_dir(site, name), "profile.json"), None)
        if not profile:
            raise ValueError(f"there is no saved profile of {site}:{name}: fetch_user.py {site}:{name}")
        for speed, r in profile.get("ratings", {}).items():
            if (column := f"{site}-{speed}") in ALL and r.get("rating"):
                have[column] = r["rating"], r.get("rd"), r.get("games")
                if r.get("last_played") and profile.get("fetched_at"):
                    last, then = (dt.datetime.fromisoformat(d) for d in (r["last_played"], profile["fetched_at"]))
                    if (then - last).days > OLD:
                        notes.append(f"{said(column)} was last played on {last:%Y-%m-%d}, so it may say little about now.")
    return have, notes


def usual(side: str, by: int) -> str:
    return f" (usually about {by} {side})"


def not_measured(answer: dict) -> str:
    if answer.get("clock_used", [answer.get("clock")]) == [answer.get("clock")]:
        return ""
    return f" (not measured: {'between ' if len(answer['clock_used']) > 1 else 'as in '}{' and '.join(answer['clock_used'])})"


def what_usually(start: str, rating: int, side: str) -> str:
    """What "usually more" or "usually less" means for a rating guessed from this one."""
    if side == "more":
        rapid = "to bullet or to Chess.com's rapid" if start == "lichess-rapid" else "from rapid to bullet"
        return f"Where it says \"usually more\", people this low usually have 70 to 130 points more than that, or 100 to 200 {rapid}."
    if start == PUZZLE:
        return "Where it says \"usually less\", people this low in puzzles usually have 130 to 230 points less than that."
    if rating < 1000:
        return f"Where it says \"usually less\", people this low usually have about {120 if start == 'chesscom-bullet' else 50} points less than that."
    return "Where it says \"usually less\", people this high usually have 50 to 100 points less than that, or about 200 from rapid to bullet."


def about_daily(start: str) -> str:
    if start == DAILY:
        return "From Chess.com's daily it's only a rough idea: who plays a lot of it usually has less than that at the other speeds, and who doesn't has more."
    return "Chess.com's daily is only a rough idea: it's halfway between who plays a lot of it, who usually has more, and who doesn't, who has less."


def about_maia(answer: dict) -> None:
    got = answer["to"][MAIA]
    if answer.get("clock_used") == ["daily"]:
        print("In daily games people blunder less than Maia's random moves: its likeliest move is closer to them.")
    else:
        print("Play the move that Maia draws at random (\"would play\"), not its likeliest, which is stronger than the person.")
    margins = list(got["within"].values()) if isinstance(got["within"], dict) else [got["within"]]
    if None in margins:
        print("\"Give or take\" is for the average person with that rating. Each one may be further off.")
    starts = answer.get("have", [answer.get("from")])
    there = [s for s in starts if s in TOGETHER_THERE] if in_bullet(answer.get("clock")) else []
    if any(margins) and answer.get("from") != PUZZLE and not (answer.get("clock") and len(there) == 1):
        print("If they have a settled rating in the speed that Maia will play, start from that one: it's surer.")
    if "lichess-bullet" in starts and in_bullet(answer.get("clock")):
        print("In 1+0 and 2+1, a settled Lichess blitz rating is a better start than a bullet one: people's moves follow it more closely, also in bullet.")
    if there:
        print("In 1+0 and 2+1 on Chess.com, people's moves are closest to halfway between what their bullet and their blitz give"
              + (", if both have settled." if len(there) > 1 else ": give both if they have settled."))
    if got.get("usually"):
        print("Where Maia's number says \"usually\", guesses from another speed go too far for people this low or high, so lean that way.")
    if max(got.get("by_clock", {}).values() or [got["elo"]]) >= 2000:
        print("From 2000 up, Maia's larger networks (23m and 79m) may need about 50 more.")


ROUGH = "Where it says \"rough guess\", few games or none were found near that rating, or Maia doesn't go that far."
PUZZLES_DONE = "The puzzle rating is for people who have done 50 puzzles or more. Who hardly does any may be further off."
OWN_ESTIMATE = "An estimate of our own from January 2027, not an official conversion."


def show_several(answer: dict, notes: list[str]) -> None:
    def rated(name: str) -> str:
        r = answer["have"][name]
        known = ([f"deviation {r['deviation']:g}"] if r["deviation"] is not None else []) + ([f"{r['games']} games"] if r["games"] is not None and name != PUZZLE else [])
        return f"{said(name)} {r['rating']}" + (f" ({', '.join(known)})" if known else "")

    def half(got_within: int | None) -> str:
        return f", half of the people within {got_within}" if got_within else SAME

    def source(used: list[str], name: str = "", each: dict | None = None) -> str:
        if used == [name]:
            return ", from that rating itself"
        *first, last = (said(u) + (f" ({each[u]})" if each else "") for u in used)
        return f", from {', '.join(first)}{' and ' if first else ''}{last}"
    print(f"With {', '.join(rated(n) for n in answer['have'])}:")
    rough = False
    for name, got in answer["to"].items():
        if "by_clock" in got:
            print("  Maia-3, by the time control it will play:")
            groups: dict[tuple, list[str]] = {}
            for clock, elo in got["by_clock"].items():
                guess = clock in got["guesses"]
                rough |= guess
                key = elo, got["within"][clock] or 0, got["usually"].get(clock, ()), tuple(got["used"][clock]), tuple(got["each"].get(clock, {}).items())
                groups.setdefault(key, []).append(clock + (" (rough guess)" if guess else ""))
            for (elo, within, side, used, each), clocks in sorted(groups.items()):
                print(f"    --elo {elo}: {', '.join(clocks)}{half(within)}{usual(*side) if side else ''}{source(list(used), each=dict(each))}")
            continue
        rough |= not got["measured"]
        mark = "" if got["measured"] else " (rough guess)"
        if name == MAIA:
            print(f"  Maia-3 at {answer['clock']}: --elo {got['elo']}{not_measured(answer)}{mark}{half(got['within'])}"
                  f"{usual(got['usually'], got['usually_by']) if 'usually' in got else ''}{source(got['used'], each=got.get('each'))}")
        else:
            side = f" (usually {got['usually']})" if "usually" in got else ""
            near = f", half of the people within {got['within']}" if got["within"] else ""
            print(f"  {said(name)}: {got['rating'] or f'under {LOWEST}'}{mark}{side}{near}{source(got['used'], name)}")
    print()
    for note in notes:
        print(note)
    if rough:
        print(ROUGH)
    if MAIA in answer["to"]:
        about_maia(answer)
        each = answer["to"][MAIA].get("each") or {}
        if any(len({start.split("-")[0] for start in one}) > 1 for one in ([each] if answer.get("clock") else each.values())):
            print("With numbers from both sites in brackets, it's halfway between the sites: their ratings are as sure. The site where the person plays more seriously may be closer.")
    if PUZZLE in answer["to"]:
        print(PUZZLES_DONE)
    said_already = []
    for name, got in answer["to"].items():
        start = got["used"][0] if name != MAIA else None
        if name != MAIA and name != start and DAILY in (start, name):
            said_already.append(about_daily(start))
        if name != MAIA and "usually" in got:
            said_already.append(what_usually(start, answer["have"][start]["rating"], got["usually"]))
    for text in dict.fromkeys(said_already):
        print(text)
    print("Some people are simply better at one speed or on one site.")
    print(OWN_ESTIMATE)


def show(answer: dict) -> None:
    start, unmeasured = answer["from"], not_measured(answer)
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
        print(ROUGH)
    if MAIA in answer["to"]:
        about_maia(answer)
    if start == MAIA:
        print("It plays like them, mistakes included. That doesn't say who would win.")
    if start == PUZZLE:
        print("A puzzle rating says little about how somebody plays: if they have a game rating, start from that one.")
    if PUZZLE in answer["to"]:
        print(PUZZLES_DONE)
    if any(n not in (MAIA, PUZZLE, start) for n in answer["to"]):
        print("Some people are simply better at one speed or on one site.")
        sides = {got.get("usually") for name, got in answer["to"].items() if name != MAIA}
        if DAILY in (start, *answer["to"]):
            print(about_daily(start))
        for side in "more", "less":
            if side in sides:
                print(what_usually(start, answer["rating"], side))
    print(OWN_ESTIMATE)


def several(opts: argparse.Namespace, clock: str | None) -> int:
    if opts.rating is not None:
        raise ValueError("give each rating once: with its name (--from lichess-blitz=1500), or alone if there is only one")
    accounts = [parse_user(u) for u in opts.player]
    if opts.me:
        accounts += my_accounts().items()
        if not accounts:
            raise ValueError("the user's accounts aren't known here: fetch_user.py lichess:<name> chesscom:<name> --set-me")
    have, notes = saved(accounts)
    for name, rating, deviation, games in opts.start:
        if rating is None or name == MAIA:
            raise ValueError(f"each one needs its number, such as lichess-blitz=1500, and maia can't be one of them: {name}")
        have[name] = rating, deviation, games
    if not have:
        raise ValueError("there are no ratings in that profile to start from")
    if wrong := [n for n, (r, *_) in have.items() if not 100 <= r <= 3500]:
        raise ValueError(f"the rating must be between 100 and 3500: {', '.join(wrong)}")
    to = list(dict.fromkeys(opts.to or [n for n in ALL if (n not in have or (have[n][1] or 0) >= UNSETTLED) and (n != MAIA or set(have) != {PUZZLE})]))
    if clock and MAIA not in to:
        raise ValueError("--clock is for Maia-3's number: with --to maia")
    answer = from_several(have, to, clock)
    if opts.json:
        print(json.dumps(answer))
    else:
        show_several(answer, notes)
    return 0


def given(text: str) -> tuple[str, int | None, float | None, int | None]:
    """lichess-blitz, or lichess-blitz=1500, or with its deviation and its games, lichess-blitz=1500:48:2612."""
    name, equals, number = text.partition("=")
    if not equals:
        return column(name), None, None, None
    if not (m := re.fullmatch(r"(\d{3,4})(?::(\d+(?:\.\d+)?)?(?::(\d+))?)?", number.strip())):
        raise argparse.ArgumentTypeError(f"{text!r} isn't like lichess-blitz=1500, or lichess-blitz=1500:48:2612 with its deviation and its games")
    return column(name), int(m[1]), float(m[2]) if m[2] else None, int(m[3]) if m[3] else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("rating", type=int, nargs="?", help="one rating; --from says what it is")
    ap.add_argument("--from", dest="start", type=given, action="append", default=[], metavar="RATING", help="what that number is, such as chesscom-blitz; or several times, each with its own, and how settled it is: chesscom-blitz=1010:45:300")
    ap.add_argument("--me", action="store_true", help="start from all the ratings in the user's saved profiles")
    ap.add_argument("--player", action="append", default=[], metavar="USER", help="the same with somebody's, as in fetch_user.py; can be repeated for their account on each site")
    ap.add_argument("--to", type=column, action="append", metavar="RATING", help="what to estimate; can be repeated (default: everything, but not maia from puzzles)")
    ap.add_argument("--clock", help="with maia: the time control, such as 3+2")
    ap.add_argument("--json", action="store_true", help="print it as data")
    opts = ap.parse_args(argv)
    clock = opts.clock.lower().replace(" ", "") if opts.clock else None
    try:
        if opts.me or opts.player or any(rating for _, rating, *_ in opts.start):
            return several(opts, clock)
        if opts.rating is None or len(opts.start) != 1:
            raise ValueError("give one rating and what it is (1500 --from lichess-blitz), or each one with its own (--from lichess-blitz=1500), or --me")
    except (ValueError, FetchError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    opts.start = opts.start[0][0]
    to = list(dict.fromkeys(opts.to or [n for n in ALL if n != opts.start and (n, opts.start) != (MAIA, PUZZLE)]))
    try:
        if not 100 <= opts.rating <= 3500:
            raise ValueError("the rating must be between 100 and 3500")
        if opts.start == MAIA and not opts.clock:
            raise ValueError("from maia, say at which time control (--clock 3+2): the same Maia plays like a stronger person with less time")
        if opts.clock and MAIA not in (*to, opts.start):
            raise ValueError("--clock is for Maia-3's number: with --to maia or --from maia")
        answer = convert(opts.rating, opts.start, to, clock)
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
