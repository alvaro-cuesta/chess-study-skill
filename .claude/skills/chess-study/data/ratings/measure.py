#!/usr/bin/env python3
"""Measure again what the table of ratings is made from. Only for updating it: the coach doesn't need this.

METHOD.md, next to this file, says what each step is for, how the signals are put together, and what came
out the last time. Needs numpy, Maia-3 (install_engine.py maia3) and, for Lichess's games, what
game_databases.py needs to read .zst files.

  measure.py games lichess li.jsonl              # positions of people of every rating, by speed
  measure.py games lichess li-clock.jsonl --by clock      # the same for each time control (1+0, 2+1...)
  measure.py games lichess li-long.jsonl --by long        # classical there, and daily on Chess.com
  measure.py games chesscom cc.jsonl             # slow: one request at a time, 10 to 25 minutes
  eval_many.py li.jsonl --engine maia3 --elo 600,800,1000,1200,1400,1600,1800,2000,2200,2400,2600 > li-maia.jsonl
  measure.py fit li-maia.jsonl cc-maia.jsonl     # the Maia rating that plays like each group
  measure.py people people.json                  # the same people's ratings, by speed and site: 20 minutes
  measure.py jumps people.json                   # is one number enough for a person?
  measure.py table people.json li-maia.jsonl li-clock-maia.jsonl cc-clock-maia.jsonl li-long-maia.jsonl cc-long-maia.jsonl
                                                 # ratings.csv, and what each clock changes
  graphs.py people.json li-maia.jsonl cc-maia.jsonl li-clock-maia.jsonl cc-clock-maia.jsonl     # METHOD.md's graphs

Be gentle with both sites: this asks for one thing at a time and stops if Chess.com refuses. Put the files
outside the repository. The ones from `games` have public games without names, and the one from `people`
has only ratings.
"""

from __future__ import annotations

import argparse
import datetime
import io
import json
import math
import random
import re
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path[:0] = [str(d) for d in SCRIPTS.iterdir() if d.is_dir()]
sys.path.insert(0, str(SCRIPTS / "vendor"))
from game_databases import split, unzstd  # noqa: E402
from network import USER_AGENT, FetchError, http_get_json, urlopen  # noqa: E402

import chess  # noqa: E402
import chess.pgn  # noqa: E402

SPEEDS = ("bullet", "blitz", "rapid")
CLOCKS = {"60": "1+0", "120+1": "2+1", "180": "3+0", "180+2": "3+2", "300": "5+0", "300+3": "5+3",
          "600": "10+0", "600+5": "10+5", "900+10": "15+10"}
SPEED_OF = {"1+0": "bullet", "2+1": "bullet", "3+0": "blitz", "3+2": "blitz", "5+0": "blitz", "5+3": "blitz",
            "10+0": "rapid", "10+5": "rapid", "15+10": "rapid"}
# The long games: classical without and with an increment, and days for each move. Each belongs to a rating that only
# one of the sites has, and that is guessed from the same site's rapid
LONG = {"classical+0": "classical", "classical+10": "classical", "daily": "daily"}
LONG_ON = {"lichess": ("classical+0", "classical+10"), "chesscom": ("daily",)}
FROM_RAPID = {("lichess", "classical"), ("chesscom", "daily")}
LICHESS = "https://database.lichess.org/standard/lichess_db_standard_rated_{}.pgn.zst"
CHESSCOM = "https://api.chess.com/pub/"
# Its lists of the largest countries don't answer
COUNTRIES = "AD PT NO DK FI CH IE NZ UY EE LK GH".split()
FIRST_PLY = 20          # after move 10, where people are on their own
POSITIONS = 5           # from each game
MIN_PLIES = 30
ELOS = list(range(600, 2601, 200))
UNLIKELY = 1e-4         # the chance given to a move that Maia didn't expect at all


# --------------------------------------------------------------------------- games

def band(rating: int) -> int | None:
    """The group of 200 points that a rating is in: 1350 is in 1200."""
    low = rating // 200 * 200
    return low if 400 <= low <= 2400 else None


def positions(moves: list[chess.Move], white: bool, rng: random.Random) -> list[dict]:
    """Some of the positions where one side had to move, with the 7 moves before, which Maia looks at."""
    board, fens, found = chess.Board(), [chess.STARTING_FEN], []
    for i, move in enumerate(moves):
        if i >= FIRST_PLY and (i % 2 == 0) == white and board.legal_moves.count() > 1:
            start = max(0, i - 7)
            found.append({"fen": board.fen(), "uci": move.uci(),
                          "history": {"fen": fens[start], "moves": [m.uci() for m in moves[start:i]]}})
        board.push(move)
        fens.append(board.fen())
    return rng.sample(found, min(POSITIONS, len(found)))


class Sample:
    """Positions of people of every rating, until each group has enough games."""

    def __init__(self, site: str, by: str, games: int, out, rng: random.Random):
        self.site, self.by, self.games, self.out, self.rng = site, by, games, out, rng
        self.have: dict[tuple, int] = defaultdict(int)

    def wants(self, kind: str | None, rating: int) -> bool:
        return bool(kind and band(rating)) and self.have[kind, band(rating)] < self.games

    def add(self, kind: str, rating: int, white: bool, game: str, pgn: str) -> bool:
        moves = list(chess.pgn.read_game(io.StringIO(pgn)).mainline_moves())
        if len(moves) < MIN_PLIES:
            return False
        for row in positions(moves, white, self.rng):
            self.out.write(json.dumps({"site": self.site, "kind": kind, "rating": rating, "game": game, **row}) + "\n")
        self.have[kind, band(rating)] += 1
        return True

    def report(self) -> None:
        for kind in dict.fromkeys(k for k, _ in self.have):
            print(f"{self.site} {kind}: " + ", ".join(f"{b} {n}" for (k, b), n in sorted(self.have.items()) if k == kind))


def kinds_of(site: str, by: str) -> tuple:
    return {"speed": SPEEDS, "clock": tuple(CLOCKS.values()), "long": LONG_ON[site]}[by]


def kind_of(clock: str, speed: str | None, by: str) -> str | None:
    if by == "clock":
        return CLOCKS.get(clock.removesuffix("+0"))
    if by == "long":
        if speed != "classical":
            return speed if speed == "daily" else None
        increment = int(clock.partition("+")[2] or 0)
        return "classical+0" if not increment else "classical+10" if increment >= 10 else None
    return speed if speed in SPEEDS else None


def lichess_games(sample: Sample, month: str, minutes: float) -> None:
    """From the start of the month's file, without downloading the rest."""
    end = time.time() + 60 * minutes
    with urlopen(urllib.request.Request(LICHESS.format(month), headers={"User-Agent": USER_AGENT})) as source:
        for raw, text in split(unzstd(source)):
            h = {k.decode(): v.decode("utf-8", "replace") for k, v in raw.items()}
            event = h.get("Event", "").lower()
            speed = next((s for s in (*SPEEDS, "classical") if s in event and "ultra" not in event), None)
            kind = kind_of(h.get("TimeControl", ""), speed, sample.by)
            try:
                ratings = {True: int(h["WhiteElo"]), False: int(h["BlackElo"])}
            except (KeyError, ValueError):
                continue
            if "BOT" not in (h.get("WhiteTitle"), h.get("BlackTitle")):
                sides = [w for w, r in ratings.items() if sample.wants(kind, r)]
                if sides:
                    white = sample.rng.choice(sides)
                    sample.add(kind, ratings[white], white, h.get("Site", "")[-8:], text.decode("utf-8", "replace"))
            # The first and last groups are rare, and could take the whole month
            if time.time() > end or all(sample.have[k, b] >= sample.games for k in kinds_of("lichess", sample.by) for b in range(800, 2201, 200)):
                return


class ChessCom:
    """Its public API, slowly, and no more once it refuses twice."""

    def __init__(self):
        self.refused = 0

    def ask(self, path: str) -> dict:
        time.sleep(0.35)
        try:
            return http_get_json(CHESSCOM + path)
        except FetchError as e:
            if "403" in str(e) or "429" in str(e):
                self.refused += 1
                if self.refused > 1:
                    sys.exit("Chess.com refuses: stopped")
                time.sleep(60)
            return {}


def chesscom_games(sample: Sample, month: str, minutes: float) -> None:
    """Random players first, and then the opponents of whom we have seen, for the ratings that lack games."""
    end, api, rng = time.time() + 60 * minutes, ChessCom(), sample.rng
    first = [p for c in COUNTRIES for p in _some(rng, api.ask(f"country/{c}/players").get("players", []), 50)]
    rng.shuffle(first)
    kinds = kinds_of("chesscom", sample.by)
    known: dict[tuple, list[str]] = defaultdict(list)
    seen: set[str] = set()
    while time.time() < end:
        lacking = sorted((k for k, names in known.items() if names and sample.have[k] < sample.games),
                         key=lambda k: sample.have[k])
        if first and (len(seen) < 120 or not lacking):
            name = first.pop()
        elif lacking:
            names = known[lacking[0]]
            name = names.pop(rng.randrange(len(names)))
        else:
            return
        if name in seen:
            continue
        seen.add(name)
        taken: dict[tuple, int] = defaultdict(int)
        games = api.ask(f"player/{name}/games/{month.replace('-', '/')}").get("games", [])
        for g in _some(rng, games, 250):
            kind = kind_of(g.get("time_control", ""), g.get("time_class"), sample.by)
            if kind not in kinds or not g.get("rated") or g.get("rules") != "chess" or "[FEN " in g.get("pgn", "[FEN "):
                continue
            for side in ("white", "black"):
                rating, who = g[side]["rating"], g[side]["username"].lower()
                cell = kind, band(rating)
                if not band(rating) or (who != name and who in seen):
                    continue
                if who != name and len(known[cell]) < 400:
                    known[cell].append(who)
                # Few from the same player, so that nobody weighs much
                if taken[cell, who == name] < (5 if who == name else 12) and sample.wants(kind, rating):
                    if sample.add(kind, rating, side == "white", g["url"].rsplit("/", 1)[1], g["pgn"]):
                        taken[cell, who == name] += 1
                        break


def _some(rng: random.Random, items: list, n: int) -> list:
    return rng.sample(items, min(n, len(items)))


# --------------------------------------------------------------------------- fit

def loss_at(losses, elo):
    """How badly Maia at `elo` (one for each row) predicts each move, by a parabola through the nearest three."""
    import numpy as np
    x = (np.clip(elo, ELOS[0], ELOS[-1]) - ELOS[0]) / 200
    i = np.clip(np.rint(x).astype(int), 1, len(ELOS) - 2)
    t, rows = x - i, np.arange(len(losses))
    a, b, c = losses[rows, i - 1], losses[rows, i], losses[rows, i + 1]
    return b + t * (c - a) / 2 + t * t * (a + c - 2 * b) / 2


def curve(ratings, losses, start=None):
    """The second degree curve, rating -> Maia's rating, that makes the moves played the most likely."""
    import numpy as np
    knots = np.percentile(ratings, [3, 50, 97])
    values = np.array(knots if start is None else start, float)

    def cost(v):
        return loss_at(losses, np.polyval(np.polyfit(knots, v, 2), ratings)).mean()

    best, step = cost(values), 320.0
    while step >= 5:
        better = False
        for j in range(3):
            for d in (-step, step):
                tried = values.copy()
                tried[j] += d
                if (c := cost(tried)) < best - 1e-9:
                    best, values, better = c, tried, True
        if not better:
            step /= 2
    return np.polyfit(knots, values, 2), values


def answers(paths: list[str]) -> dict[str, tuple]:
    """What eval_many.py answered, for each site and speed or clock: ratings, losses and games."""
    import numpy as np
    rows: dict[str, list] = defaultdict(list)
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                rows[f"{d['site']} {d['kind']}"].append((d["rating"], d["game"], [
                    -math.log(max(d["maia3"][str(e)].get(d["uci"], 0), UNLIKELY)) for e in ELOS]))
    return {name: (np.array([r[0] for r in found], float), np.array([r[2] for r in found]), [r[1] for r in found])
            for name, found in sorted(rows.items())}


def fit(paths: list[str], times: int = 60) -> None:
    import numpy as np
    rng = np.random.default_rng(4)
    for name, (ratings, losses, game) in answers(paths).items():
        games, which = np.unique(game, return_inverse=True)
        by_game = [np.where(which == i)[0] for i in range(len(games))]
        poly, values = curve(ratings, losses)
        again = []
        for _ in range(times):  # whole games: the moves of one game go together
            pick = np.concatenate([by_game[i] for i in rng.integers(0, len(games), len(games))])
            again.append(curve(ratings[pick], losses[pick], values)[0])
        print(f"{name}: {len(ratings):,} positions from {len(games):,} games")
        for r in range(int(np.percentile(ratings, 2)) // 200 * 200 + 100, int(np.percentile(ratings, 98)) + 1, 200):
            spread = np.percentile([np.polyval(p, r) for p in again], [2.5, 97.5])
            print(f"  {r}: Maia {np.polyval(poly, r):.0f} ({spread[0]:.0f} to {spread[1]:.0f})")


# --------------------------------------------------------------------------- people

def lichess_people(names: list[str]) -> list[dict]:
    found = []
    for i in range(0, len(names), 300):
        request = urllib.request.Request("https://lichess.org/api/users", data=",".join(names[i:i + 300]).encode(),
                                         headers={"User-Agent": USER_AGENT, "Content-Type": "text/plain"})
        with urlopen(request) as answer:
            found += json.load(answer)
        time.sleep(1.5)
    return found


def lichess_ratings(user: dict, now: float) -> dict[str, int]:
    """The ratings that mean something: active lately, with enough games."""
    if user.get("disabled") or user.get("tosViolation") or now - user.get("seenAt", 0) / 1000 > 120 * 86400:
        return {}
    return {s: p["rating"] for s, p in user.get("perfs", {}).items()
            if s in (*SPEEDS, "classical") and p["games"] >= (20 if s == "classical" else 30) and p["rd"] < 90}


def chesscom_ratings(stats: dict, now: float) -> dict[str, int]:
    found = {}
    for s in (*SPEEDS, "daily"):
        last, record = (stats.get(f"chess_{s}", {}).get(k) or {} for k in ("last", "record"))
        if (last and now - last["date"] < 150 * 86400 and last.get("rd", 999) < (110 if s == "daily" else 90)
                and sum(record.get(k, 0) for k in ("win", "loss", "draw")) >= (20 if s == "daily" else 30)):
            found[s] = last["rating"]
    return found


def chesscom_link(user: dict) -> str | None:
    """The Chess.com account that a Lichess profile links to: surely the same person."""
    m = re.search(r"chess\.com/(?:[a-z]{2}/)?(?:members?|players?)/([\w-]{3,25})",
                  (user.get("profile") or {}).get("links") or "", re.I)
    return m[1].lower() if m else None


def daily_people(api: ChessCom, rng: random.Random, month: str, end: float) -> list[dict]:
    """The ratings of random players, and of the opponents in their daily games: few people play daily."""
    first = [p for c in COUNTRIES for p in _some(rng, api.ask(f"country/{c}/players").get("players", []), 50)]
    rng.shuffle(first)
    found, seen, known = [], set(), []
    while (first or known) and time.time() < end:
        name = known.pop(rng.randrange(len(known))) if known else first.pop()
        if name in seen:
            continue
        seen.add(name)
        ratings = chesscom_ratings(api.ask(f"player/{name}/stats"), time.time())
        if len(ratings) > 1:
            found.append(ratings)
        if len(known) < 100:
            games = api.ask(f"player/{name}/games/{month.replace('-', '/')}").get("games", [])
            met = {g[side]["username"].lower() for g in games if g.get("time_class") == "daily" for side in ("white", "black")}
            known += _some(rng, sorted(met - seen), 20)
    return found


def chesscom_speeds(found: list[dict]) -> list[dict]:
    """Who plays several speeds there."""
    return [r for p in found if len(r := {s: p[s] for s in SPEEDS if s in p}) > 1]


def people(out: str, month: str, minutes: float) -> None:
    """Active Lichess players, and their accounts on Chess.com: linked, or with the same long name."""
    rng, now, api, names = random.Random(9), time.time(), ChessCom(), set()
    with urlopen(urllib.request.Request(LICHESS.format(month), headers={"User-Agent": USER_AGENT})) as source:
        for raw, _ in split(unzstd(source)):
            names |= {raw[k].decode("utf-8", "replace") for k in (b"White", b"Black") if k in raw}
            if len(names) >= 30_000:
                break
    # Lichess answers for 8,000 names every 10 minutes
    users = [(u, r) for u in lichess_people(_some(rng, sorted(names), 7800)) if (r := lichess_ratings(u, now))]
    result = {"lichess": [r for _, r in users if len(r) > 1], "both": [],
              "classical": [{s: r[s] for s in ("rapid", "classical")} for _, r in users if "rapid" in r and "classical" in r]}
    linked = [(link, r, "link") for u, r in users if (link := chesscom_link(u))]
    same = [(u["id"], r, "name") for u, r in users if not chesscom_link(u) and len(u["id"]) >= 9]
    rng.shuffle(same)
    for name, ratings, how in linked + same:
        if time.time() - now > 60 * minutes:
            break
        if there := chesscom_ratings(api.ask(f"player/{name}/stats"), now):
            result["both"].append({"lichess": ratings, "chesscom": there, "how": how})
    there = daily_people(api, rng, month, time.time() + 60 * minutes)
    result["daily"] = [{s: p[s] for s in ("rapid", "daily")} for p in there if "rapid" in p and "daily" in p]
    result["chesscom"] = chesscom_speeds([p["chesscom"] for p in result["both"]] + there)
    Path(out).write_text(json.dumps(result), encoding="utf-8")
    print(f"{len(result['lichess'])} with several speeds on Lichess, {len(result['both'])} on both sites, "
          f"{len(result['classical'])} with classical, {len(result['daily'])} with daily, "
          f"{len(result['chesscom'])} with several speeds on Chess.com")


def same_rank(pairs, degree: int = 2):
    """A curve from one rating to the other, by matching ranks: the best quarter with the best quarter."""
    import numpy as np
    pairs, q = np.array(pairs, float), np.linspace(0.02, 0.98, 60)
    return np.polyfit(np.quantile(pairs[:, 0], q), np.quantile(pairs[:, 1], q), degree)


def jumps(path: str) -> None:
    """Half of the people make the curves, and the other half tests them."""
    import numpy as np
    found = json.loads(Path(path).read_text(encoding="utf-8"))["lichess"]
    np.random.default_rng(8).shuffle(found)
    half, curves = len(found) // 2, {}
    for a in SPEEDS:
        for b in SPEEDS:
            known, test = ([(p[a], p[b]) for p in part if a in p and b in p] for part in (found[:half], found[half:]))
            if a == b or len(known) < 100:
                continue
            curves[a, b] = same_rank(known)
            test = np.array(test, float)
            off = abs(test[:, 1] - np.polyval(curves[a, b], test[:, 0]))
            print(f"{a} -> {b}: half of the people within {np.median(off):.0f}, 80% within {np.percentile(off, 80):.0f}"
                  f" ({np.median(abs(test[:, 1] - test[:, 0])):.0f} with the same number); at "
                  + ", ".join(f"{r}: {np.polyval(curves[a, b], r):.0f}" for r in range(800, 2401, 400)))
    full = [p for p in found if all(s in p for s in SPEEDS)]
    if len(curves) == 6 and full:
        z = np.array([[np.polyval(curves["bullet", "blitz"], p["bullet"]), p["blitz"],
                       np.polyval(curves["rapid", "blitz"], p["rapid"])] for p in full])
        parts = np.linalg.eigvalsh(np.cov(z.T))
        print(f"{len(full)} with the three: one number explains {100 * parts[-1] / parts.sum():.0f}% of the differences")


# --------------------------------------------------------------------------- table

def back(poly, value: float) -> float:
    """The rating at which a curve reaches a value."""
    import numpy as np
    ratings = np.arange(100, 3201)
    return float(np.interp(value, np.maximum.accumulate(np.polyval(poly, ratings)), ratings))


LADDER = range(500, 2301, 100)


def together(people_path: str, paths: list[str]) -> dict:
    """All the signals together. METHOD.md says why it's done like this."""
    import numpy as np
    curves = {name: curve(ratings, losses)[0] for name, (ratings, losses, _) in answers(paths).items()}
    found = json.loads(Path(people_path).read_text(encoding="utf-8"))
    ladder = np.array(LADDER)

    jump = {s: [1, 0] if s == "blitz" else same_rank([(p["blitz"], p[s]) for p in found["lichess"] if "blitz" in p and s in p])
            for s in SPEEDS}
    site, signals = {}, {}  # from Chess.com to Lichess: half by the moves with the same clock, half by the same people
    for s in SPEEDS:
        by_moves = np.mean([[back(curves[f"lichess {c}"], np.polyval(curves[f"chesscom {c}"], r)) for r in ladder]
                            for c, of in SPEED_OF.items() if of == s and f"chesscom {c}" in curves], 0)
        pairs = [(p["chesscom"][s], p["lichess"][s]) for p in found["both"] if s in p["chesscom"] and s in p["lichess"]]
        by_people = np.polyval(same_rank(pairs, 1), ladder)
        site[s], signals[s] = np.polyfit(ladder, (by_moves + by_people) / 2, 2), (by_moves, by_people)

    # Bullet and rapid on Chess.com also come from its blitz, by the people who play both there
    jump_there = {s: same_rank([(p["blitz"], p[s]) for p in found["chesscom"] if "blitz" in p and s in p]) for s in SPEEDS if s != "blitz"}

    # The others, by the people who also play rapid there
    rare = {(w, s): same_rank([(p["rapid"], p[s]) for p in found[s]]) for w, s in sorted(FROM_RAPID) if found.get(s)}

    def person(maia: float) -> dict[tuple, float]:
        blitz = back(curves["lichess blitz"], maia)
        there = {("lichess", s): float(np.polyval(jump[s], blitz)) for s in SPEEDS}
        there |= {("chesscom", s): back(site[s], there["lichess", s]) for s in SPEEDS}
        there |= {("chesscom", s): (there["chesscom", s] + float(np.polyval(poly, there["chesscom", "blitz"]))) / 2
                  for s, poly in jump_there.items()}
        return there | {(w, s): float(np.polyval(poly, there[w, "rapid"])) for (w, s), poly in rare.items()}

    def clock(maia: float, c: str) -> list[float]:
        """What to add to Maia's number for a time control: by Lichess, and by Chess.com if it was measured there."""
        ratings = person(maia)
        speed = (SPEED_OF | LONG)[c]
        return [float(np.polyval(curves[f"{w} {c}"], ratings[w, speed])) - maia
                for w in ("lichess", "chesscom") if f"{w} {c}" in curves and (w, speed) in ratings]

    return {"curves": curves, "jump": jump, "site": site, "signals": signals, "person": person, "clock": clock,
            "people": found["lichess"]}


def table(people_path: str, paths: list[str]) -> str:
    all_of_it = together(people_path, paths)
    person, clock = all_of_it["person"], all_of_it["clock"]
    cells = [c for w in ("lichess", "chesscom") for c in ((w, s) for s in (*SPEEDS, "classical", "daily")) if c in person(1500)]
    lines = [",".join(["maia", *(f"{w}-{s}" for w, s in cells)])]
    for maia in range(800, 2401, 100):
        ratings = person(maia)
        # Nobody below 400 was looked at
        lines.append(",".join([str(maia), *(str(round(ratings[c] / 10) * 10) if ratings[c] >= 400 else "" for c in cells)]))
    at = range(1000, 2201, 400)
    lines += ["", ",".join(["clock", *map(str, at)])]
    for c in (c for c in SPEED_OF | LONG if clock(1500, c)):
        lines.append(",".join([c, *("/".join(f"{x:+.0f}" for x in clock(m, c)) for m in at)]))
    return "\n".join(lines)


# --------------------------------------------------------------------------- command line

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    last_month = (datetime.date.today().replace(day=1) - datetime.timedelta(days=1)).strftime("%Y-%m")
    g = sub.add_parser("games", help="positions of people of every rating")
    g.add_argument("site", choices=["lichess", "chesscom"])
    g.add_argument("out")
    g.add_argument("--by", choices=["speed", "clock", "long"], default="speed",
                   help="bullet, blitz and rapid; 1+0, 2+1...; or classical (Lichess) and daily (Chess.com)")
    g.add_argument("--games", type=int, default=160, help="for each group of 200 points (default 160)")
    p = sub.add_parser("people", help="the ratings of the same people")
    p.add_argument("out")
    for x in (g, p):
        x.add_argument("--month", default=last_month, help="YYYY-MM (default: the last one)")
        x.add_argument("--minutes", type=float, default=20, help="stop after this long (default 20)")
    sub.add_parser("fit", help="the Maia rating of each group").add_argument("answers", nargs="+")
    sub.add_parser("jumps", help="from one speed to another").add_argument("people")
    t = sub.add_parser("table", help="ratings.csv, and what each clock changes: by Lichess/by Chess.com")
    t.add_argument("people")
    t.add_argument("answers", nargs="+", help="of Lichess by speed, and of both sites by clock")
    opts = ap.parse_args(argv)
    if opts.command == "games":
        with open(opts.out, "w", encoding="utf-8", newline="\n") as f:
            sample = Sample(opts.site, opts.by, opts.games, f, random.Random(1))
            (lichess_games if opts.site == "lichess" else chesscom_games)(sample, opts.month, opts.minutes)
        sample.report()
    elif opts.command == "people":
        people(opts.out, opts.month, opts.minutes)
    elif opts.command == "fit":
        fit(opts.answers)
    elif opts.command == "table":
        print(table(opts.people, opts.answers))
    else:
        jumps(opts.people)
    return 0


if __name__ == "__main__":
    sys.exit(main())
