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
  measure.py people people.json                  # the same people's ratings, by speed and site: 1 hour or more
  measure.py speeds more.json --add people.json  # more people who play blitz and rapid on Chess.com, of every rating
  measure.py jumps people.json                   # is one number enough for a person?
  measure.py table people.json li-maia.jsonl li-clock-maia.jsonl cc-clock-maia.jsonl li-long-maia.jsonl cc-long-maia.jsonl
                                                 # ratings.csv
  graphs.py people.json li-maia.jsonl cc-maia.jsonl li-clock-maia.jsonl cc-clock-maia.jsonl     # METHOD.md's graphs

`games`, `people` and `speeds` save what they get as it arrives. If they stop halfway, or if you want more, give the same
command again and they go on from there, with --minutes more. What they need for that is in a file next to the
other, out.progress, with usernames: delete it when you don't want more. eval_many.py answers in order: if it was
cut, give it only the rows that lack an answer, and add them at the end. All of them say how far they got, and when they wait.

Be gentle with both sites: this asks for one thing at a time and stops if Chess.com refuses. Put the files
outside the repository. The ones from `games` have public games without names, and the ones from `people`
and `speeds` have only ratings.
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
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path[:0] = [str(d) for d in SCRIPTS.iterdir() if d.is_dir()]
sys.path.insert(0, str(SCRIPTS / "vendor"))
from game_databases import DatabaseError, split, unzstd  # noqa: E402
from network import USER_AGENT, FetchError, http_get_json, urlopen  # noqa: E402
from progress import Progress, say  # noqa: E402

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
NAMED = {"classical+0": ("25+0", "30+0"), "classical+10": ("20+10", "30+20")}  # the time controls that they stand for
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
SAME_PEOPLE = "blitz", "rapid"  # what nearly everybody plays on Chess.com
EVERY = 5000            # games of Lichess's file between one note of how far it got and the next
# How much each signal counts. METHOD.md, "How the signals become the table", says why
BY_PEOPLE = {"bullet": 1, "blitz": 0.5, "rapid": 0.5}  # between the sites: the people on both, and the rest the moves
BY_BLITZ = {"bullet": 0.75, "rapid": 0.5}  # on Chess.com: who plays them and blitz there, and the rest the step above
LEAST, LEAST_GAMES = 200, 400  # the lowest ratings in the table: there are people down to the first, and games down to the second
ENOUGH = 50             # games from people up to 100 points above a rating, and as many from 100 below it up
PUZZLES = 50            # rated ones that somebody must have done for their puzzle rating to count
SETTLED = 12            # a game that moves a rating by more points than this says that it hadn't settled
UNLIKELY = 1e-4         # the chance given to a move that Maia didn't expect at all


# --------------------------------------------------------------------------- going on from before

def whole_lines(path: Path) -> list:
    """What a file of JSON lines has. If it was cut while writing, the last piece of a line is removed from it."""
    if not path.exists():
        return []
    data = path.read_bytes()
    whole = data[:data.rfind(b"\n") + 1]
    if whole != data:
        with open(path, "r+b") as f:
            f.truncate(len(whole))
    return [json.loads(line) for line in whole.splitlines()]


class Kept:
    """The answers of a slow step, saved one by one in out.progress, so that it can go on from there."""

    def __init__(self, out: str | Path, job: str, month: str | None):
        self.path = Path(f"{out}.progress")
        self.found: dict[str, object] = dict(whole_lines(self.path))
        empty = not Path(out).exists() or not Path(out).stat().st_size
        if not self.found or (len(self.found) == 1 and empty):  # nothing yet: any month will do
            if not empty:
                sys.exit(f"{out} already exists, and there is nothing to go on from ({self.path.name}): choose another name")
            self.add("job", [job, month or last_month()])
        before, self.month = self.found["job"]
        if before != job or month not in (None, self.month):
            sys.exit(f"{self.path} is from `{before}` with --month {self.month}: give the same to go on, or choose another name")
        if len(self.found) > 1 and job.startswith("games") and not Path(out).exists():
            sys.exit(f"{out} is gone, and {self.path.name} says what it had: delete that one too to start again")

    def add(self, key: str, value) -> None:
        self.found[key] = value
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps([key, value]) + "\n")

    def __call__(self, key: str, ask):
        """The answer from before, or a new one. None is no answer, so it will be asked again another time."""
        if key not in self.found:
            if (value := ask()) is None:
                return None
            self.add(key, value)
        return self.found[key]


def last_month() -> str:
    return (datetime.date.today().replace(day=1) - datetime.timedelta(days=1)).strftime("%Y-%m")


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

    def __init__(self, site: str, by: str, games: int, out, rng: random.Random, before: list[dict] = (), only: tuple = ()):
        self.kinds = only or kinds_of(site, by)
        self.site, self.by, self.games, self.out, self.rng = site, by, games, out, rng
        self.have: dict[tuple, int] = defaultdict(int)
        self.taken: set[str] = set()
        for row in before:
            if row["game"] not in self.taken:
                self.taken.add(row["game"])
                self.have[row["kind"], band(row["rating"])] += 1

    def wants(self, kind: str | None, rating: int) -> bool:
        return bool(kind in self.kinds and band(rating)) and self.have[kind, band(rating)] < self.games

    def add(self, kind: str, rating: int, white: bool, game: str, pgn: str) -> bool:
        if game in self.taken:
            return False
        moves = list(chess.pgn.read_game(io.StringIO(pgn)).mainline_moves())
        if len(moves) < MIN_PLIES:
            return False
        self.out.write("".join(json.dumps({"site": self.site, "kind": kind, "rating": rating, "game": game, **row}) + "\n"
                               for row in positions(moves, white, self.rng)))
        self.out.flush()
        self.taken.add(game)
        self.have[kind, band(rating)] += 1
        return True

    def enough(self) -> bool:
        """The last group is rare, and also the first two on Lichess: looking for them could take the whole month."""
        first = 800 if self.site == "lichess" else 400
        return all(self.have[k, b] >= self.games for k in self.kinds for b in range(first, 2201, 200))

    def so_far(self) -> str:
        groups = range(400, 2401, 200)
        return ", ".join(f"{k} {sum(min(self.have[k, b], self.games) for b in groups):,}" for k in self.kinds) + f" of {self.games * len(groups):,} games each"

    def report(self) -> None:
        for kind in dict.fromkeys(k for k, _ in self.have):
            print(f"{self.site} {kind}: " + ", ".join(f"{b} {n}" for (k, b), n in sorted(self.have.items()) if k == kind))


def left(end: float) -> str:
    seconds = max(0, end - time.time())
    return f"at most {seconds / 60:.0f} min left" if seconds > 90 else f"at most {seconds:.0f} s left"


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


def lichess_month(month: str):
    try:
        return urlopen(urllib.request.Request(LICHESS.format(month), headers={"User-Agent": USER_AGENT}))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            sys.exit(f"Lichess has no games of {month}, or not yet: it takes some days. Try --month with the one before")
        raise


def lichess_games(sample: Sample, month: str, minutes: float, kept: Kept) -> None:
    """From the start of the month's file, without downloading the rest. What was read another time is passed over
    quickly, and doesn't count as time. Ratings that haven't settled are left out: in classical they are a third, and
    say little about how somebody plays. Chess.com's games don't tell."""
    if sample.enough():
        return
    before, end, progress = kept.found.get("read", 0), time.time() + 60 * minutes, Progress()
    with lichess_month(month) as source:
        for n, (raw, text) in enumerate(split(unzstd(source))):
            if n < before:
                progress(lambda: f"passing over the {before:,} games read before: {n:,}")
                end = time.time() + 60 * minutes
                continue
            progress(lambda: f"{sample.so_far()}; {n + 1:,} games read; {left(end)}")
            if n > before and n % EVERY == 0:
                kept.add("read", n)
            h = {k.decode(): v.decode("utf-8", "replace") for k, v in raw.items()}
            event = h.get("Event", "").lower()
            speed = next((s for s in (*SPEEDS, "classical") if s in event and "ultra" not in event), None)
            kind = kind_of(h.get("TimeControl", ""), speed, sample.by)
            try:
                ratings = {True: int(h["WhiteElo"]), False: int(h["BlackElo"])}
            except (KeyError, ValueError):
                continue
            if "BOT" not in (h.get("WhiteTitle"), h.get("BlackTitle")):
                moved = {w: abs(int(h.get(f"{'White' if w else 'Black'}RatingDiff") or 0)) for w in ratings}
                sides = [w for w, r in ratings.items() if moved[w] <= SETTLED and sample.wants(kind, r)]
                if sides:
                    white = sample.rng.choice(sides)
                    sample.add(kind, ratings[white], white, h.get("Site", "")[-8:], text.decode("utf-8", "replace"))
            if time.time() > end or sample.enough():
                kept.add("read", n + 1)
                return


class ChessCom:
    """Its public API, slowly: slower each time that it refuses, and no more if it refuses twice in a row."""

    def __init__(self):
        self.pause = 0.35
        self.refused = self.lost = 0

    def ask(self, path: str) -> dict | None:
        """{} if there is no such thing, and None if it didn't answer, so that it can be asked another time."""
        time.sleep(self.pause)
        try:
            found = http_get_json(CHESSCOM + path, retries=0)
        except FetchError as e:
            code = re.search(r"HTTP (\d+)|\((404)\)", str(e))
            code = code and (code[1] or code[2])
            if code in ("403", "429"):
                self.refused += 1
                if self.refused > 1:
                    sys.exit("Chess.com refuses: stopped. Give the same command again later to go on")
                self.pause = min(2 * self.pause, 6)
                say(f"Chess.com refuses (HTTP {code}): waiting 60 s, and then asking every {self.pause:.1f} s")
                time.sleep(60)
                return self.ask(path)
            if not code or code[0] != "4":
                self.lost += 1
                if self.lost >= 5:
                    sys.exit(f"Chess.com doesn't answer: stopped ({e}). Give the same command again later to go on")
                say(f"Chess.com didn't answer ({self.lost} in a row, and it stops at 5)")
                return None
            found = {}
        self.refused = self.lost = 0
        return found


def random_players(api: ChessCom, kept: Kept, rng: random.Random) -> list[str]:
    def of(country: str) -> list[str] | None:
        found = api.ask(f"country/{country}/players")
        return None if found is None else _some(rng, found.get("players", []), 50)
    found = [p for c in COUNTRIES for p in kept(f"country {c}", lambda: of(c)) or []]
    rng.shuffle(found)
    return found


def chesscom_games(sample: Sample, month: str, minutes: float, kept: Kept) -> None:
    """Random players first, and then the opponents of whom we have seen, for the ratings that lack games."""
    if sample.enough():
        return
    end, api, rng = time.time() + 60 * minutes, ChessCom(), sample.rng
    first = random_players(api, kept, rng)
    known: dict[tuple, list[str]] = defaultdict(list)
    seen: set[str] = set()
    for key, met in kept.found.items():
        if key.startswith("games "):
            seen.add(key.removeprefix("games "))
            for kind, group, who in met:
                known[kind, group].append(who)
    progress = Progress()
    while time.time() < end and not sample.enough():
        progress(lambda: f"{sample.so_far()}; {len(seen)} players asked; {left(end)}")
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
        found = api.ask(f"player/{name}/games/{month.replace('-', '/')}")
        if found is None:
            continue
        met = []
        for g in _some(rng, found.get("games", []), 250):
            kind = kind_of(g.get("time_control", ""), g.get("time_class"), sample.by)
            if kind not in sample.kinds or not g.get("rated") or g.get("rules") != "chess" or "[FEN " in g.get("pgn", "[FEN "):
                continue
            for side in ("white", "black"):
                rating, who = g[side]["rating"], g[side]["username"].lower()
                cell = kind, band(rating)
                if not band(rating) or (who != name and who in seen):
                    continue
                if who != name and len(known[cell]) < 400:
                    known[cell].append(who)
                    met.append([*cell, who])
                # Few from the same player, so that nobody weighs much
                if taken[cell, who == name] < (5 if who == name else 12) and sample.wants(kind, rating):
                    if sample.add(kind, rating, side == "white", g["url"].rsplit("/", 1)[1], g["pgn"]):
                        taken[cell, who == name] += 1
                        break
        kept.add(f"games {name}", met)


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

def lichess_people(names: list[str]) -> list[tuple]:
    """Of up to 300 names, who has ratings that mean something: name, ratings, and account on Chess.com if they link to it."""
    request = urllib.request.Request("https://lichess.org/api/users", data=",".join(names).encode(),
                                     headers={"User-Agent": USER_AGENT, "Content-Type": "text/plain"})
    with urlopen(request) as answer:
        users = json.load(answer)
    time.sleep(1.5)
    return [(u["id"], r, chesscom_link(u)) for u in users if (r := lichess_ratings(u, time.time()))]


def lichess_names(month: str) -> list[str]:
    names: set[str] = set()
    progress = Progress()
    with lichess_month(month) as source:
        for raw, _ in split(unzstd(source)):
            names |= {raw[k].decode("utf-8", "replace") for k in (b"White", b"Black") if k in raw}
            progress(lambda: f"{len(names):,} of 30,000 names from Lichess's games")
            if len(names) >= 30_000:
                break
    return _some(random.Random(9), sorted(names), 7800)  # Lichess answers for 8,000 every 10 minutes


def lichess_ratings(user: dict, now: float) -> dict[str, int]:
    """The ratings that mean something: a person's, active lately, with enough games."""
    if user.get("title") == "BOT" or user.get("disabled") or user.get("tosViolation") or now - user.get("seenAt", 0) / 1000 > 120 * 86400:
        return {}
    enough = dict.fromkeys(SPEEDS, 30) | {"classical": 20, "puzzle": PUZZLES}
    return {s: p["rating"] for s, p in user.get("perfs", {}).items() if s in enough and p["games"] >= enough[s] and p["rd"] < 90}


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


def chesscom_person(api: ChessCom, name: str, kept: Kept) -> dict[str, int]:
    def ask():
        stats = api.ask(f"player/{name}/stats")
        return None if stats is None else chesscom_ratings(stats, time.time())
    return kept(f"stats {name}", ask) or {}


def daily_people(api: ChessCom, rng: random.Random, month: str, end: float, kept: Kept) -> list[dict]:
    """The ratings of random players, and of the opponents in their daily games: few people play daily."""
    def rivals(name: str) -> list[str] | None:
        games = api.ask(f"player/{name}/games/{month.replace('-', '/')}")
        return None if games is None else sorted({g[side]["username"].lower() for g in games.get("games", []) if g.get("time_class") == "daily"
                                                  for side in ("white", "black")})
    first = random_players(api, kept, rng)
    found, seen, known, progress = [], set(), [], Progress()
    while (first or known) and time.time() < end:
        progress(lambda: f"who plays daily: {len(seen)} players asked, {len(found)} with several ratings; {left(end)}")
        name = known.pop(rng.randrange(len(known))) if known else first.pop()
        if name in seen:
            continue
        seen.add(name)
        ratings = chesscom_person(api, name, kept)
        if len(ratings) > 1:
            found.append(ratings)
        if len(known) < 100:
            met = kept(f"daily {name}", lambda: rivals(name)) or []
            known += _some(rng, [p for p in met if p not in seen], 20)
    return found


def people_of_every_rating(api: ChessCom, rng: random.Random, month: str, end: float, kept: Kept, wanted: int) -> list[dict]:
    """Who plays blitz and rapid on Chess.com: `wanted` of each group of 200 points in each speed, found among the
    opponents of others. As many by one speed as by the other: somebody chosen for a very high or low blitz usually has
    a less extreme rapid, and the other way around, so choosing by only one would bend the curve between them."""
    def rivals(name: str) -> list | None:
        games = api.ask(f"player/{name}/games/{month.replace('-', '/')}")
        if games is None:
            return None
        met = {(g["time_class"], g[side]["rating"], g[side]["username"].lower()) for g in games.get("games", []) for side in ("white", "black")
               if g.get("time_class") in SAME_PEOPLE and g.get("rated") and g.get("rules") == "chess"}
        return _some(rng, sorted(m for m in met if m[2] != name), 60)

    first = random_players(api, kept, rng)
    have: dict[tuple, int] = {(s, g): 0 for s in SAME_PEOPLE for g in range(0, 2401, 200)}
    known: dict[tuple, list] = {cell: [] for cell in have}  # not asked yet for their ratings
    places: dict[str, dict[str, int]] = {}                  # not asked yet for their games: their rating by speed
    found, seen, met_by, progress = [], set(), set(), Progress()
    while time.time() < end and (lacking := [c for c in have if have[c] < wanted]):
        progress(lambda: f"who plays blitz and rapid: {len(found)} found, {len(seen)} players asked, {len(lacking)} of {len(have)} groups "
                 f"not full; {left(end)}")
        cell = min(lacking, key=lambda c: (have[c], not known[c], rng.random()))
        if len(known[cell]) < 10:  # look for more around that rating, or as near as we can get
            speed, group = cell
            near = sorted((abs(rating - group - 100) // 100, name) for name, by in places.items() if (rating := by.get(speed)) is not None)
            near = [name for off, name in near if off == near[0][0]]
            name = rng.choice(near) if near else first.pop() if first else None
            if name:
                places.pop(name, None)
                met_by.add(name)
                for s, rating, who in kept(f"rivals {name}", lambda: rivals(name)) or []:
                    if who not in met_by and s not in places.setdefault(who, {}):
                        places[who][s] = rating
                        if who not in seen:
                            known[s, min(rating // 200 * 200, 2400)].append(who)
            elif not known[cell]:
                have[cell] = wanted  # there is nobody else
        if known[cell]:
            who = known[cell].pop(rng.randrange(len(known[cell])))
            if who not in seen:
                seen.add(who)
                ratings = chesscom_person(api, who, kept)
                if all(s in ratings for s in SAME_PEOPLE):
                    found.append(ratings)
                    have[cell] += 1
    return found


def chesscom_speeds(found: list[dict]) -> list[dict]:
    """Who plays several speeds there."""
    return [r for p in found if len(r := {s: p[s] for s in SPEEDS if s in p}) > 1]


def chesscom_daily(found: list[dict]) -> list[dict]:
    return [{s: p[s] for s in ("rapid", "daily")} for p in found if "rapid" in p and "daily" in p]


def people(out: str, month: str, minutes: float, kept: Kept) -> None:
    """Active Lichess players, and their accounts on Chess.com: linked, or with the same long name."""
    rng, api = random.Random(9), ChessCom()
    names, users, progress = kept("names", lambda: lichess_names(month)), [], Progress()
    for i in range(0, len(names), 300):
        progress(f"{i:,} of {len(names):,} names looked up on Lichess")
        users += kept(f"lichess {i}", lambda: lichess_people(names[i:i + 300]))
    result = {"puzzle": [{s: r[s] for s in ("blitz", "puzzle")} for _, r, _ in users if "blitz" in r and "puzzle" in r]}
    users = [(u, games, link) for u, r, link in users if (games := {s: v for s, v in r.items() if s != "puzzle"})]
    result |= {"lichess": [r for _, r, _ in users if len(r) > 1], "both": [],
              "classical": [{s: r[s] for s in ("rapid", "classical")} for _, r, _ in users if "rapid" in r and "classical" in r]}
    linked = [(link, r, "link") for _, r, link in users if link]
    same = [(u, r, "name") for u, r, link in users if not link and len(u) >= 9]
    rng.shuffle(same)
    end = time.time() + 60 * minutes
    for n, (name, ratings, how) in enumerate(linked + same):
        if time.time() > end:
            break
        progress(lambda: f"on both sites: {len(result['both'])} found, {n:,} of {len(linked + same):,} names looked up on Chess.com; {left(end)}")
        if there := chesscom_person(api, name, kept):
            result["both"].append({"lichess": ratings, "chesscom": there, "how": how})
    there = daily_people(api, rng, month, time.time() + 60 * minutes, kept)
    result["daily"] = chesscom_daily(there)
    others = [p["chesscom"] for p in result["both"]] + people_of_every_rating(api, rng, month, time.time() + 60 * minutes, kept, 25)
    result["some daily"] = chesscom_daily(others)
    result["chesscom"] = chesscom_speeds(others + there)
    Path(out).write_text(json.dumps(result), encoding="utf-8")
    print(f"{len(result['lichess'])} with several speeds on Lichess, {len(result['both'])} on both sites, "
          f"{len(result['classical'])} with classical, {len(result['daily'])} found by their daily games and {len(result['some daily'])} others with daily, {len(result['puzzle'])} with puzzles, "
          f"{len(result['chesscom'])} with several speeds on Chess.com")


def speeds(out: str, minutes: float, kept: Kept, wanted: int, add: str | None) -> None:
    found = people_of_every_rating(ChessCom(), random.Random(11), kept.month, time.time() + 60 * minutes, kept, wanted)
    result = json.loads(Path(add).read_text(encoding="utf-8")) if add else {}
    result["chesscom"] = result.get("chesscom", []) + chesscom_speeds(found)
    result["some daily"] = result.get("some daily", []) + chesscom_daily(found)
    Path(out).write_text(json.dumps(result), encoding="utf-8")
    print(f"{len(found)} with blitz and rapid on Chess.com, and {len(result['chesscom'])} in all. By group of 200 points:")
    for s in SAME_PEOPLE:
        groups = [p[s] // 200 * 200 for p in found]
        print(f"  {s}: " + ", ".join(f"{g} {groups.count(g)}" for g in sorted(set(groups))))


def same_rank(pairs, degree: int = 2):
    """A curve from one rating to the other, by matching ranks: the best quarter with the best quarter."""
    import numpy as np
    pairs, q = np.array(pairs, float), np.linspace(0.02, 0.98, 60)
    return np.polyfit(np.quantile(pairs[:, 0], q), np.quantile(pairs[:, 1], q), degree)


def evenly(*groups: list) -> list:
    """The people of several groups together, so that each group counts the same, however many there are in it."""
    groups = [g for g in groups if g]
    return [p for g in groups for p in g * (math.prod(map(len, groups)) // len(g))]


def typical(pairs, degree: int = 2):
    """A curve to the usual rating of the people who have each one, which isn't the same as matching ranks where the two
    ratings have less to do with each other: who is among the worst at one is rarely so at the other."""
    import numpy as np
    return np.polyfit(*np.array(pairs, float).T, degree)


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
    asked = answers(paths)
    curves = {name: curve(ratings, losses)[0] for name, (ratings, losses, _) in asked.items()}
    games = {name: np.array(list(dict(zip(game, ratings)).values())) for name, (ratings, _, game) in asked.items()}
    found = json.loads(Path(people_path).read_text(encoding="utf-8"))
    ladder = np.array(LADDER)

    jump = {s: [1, 0] if s == "blitz" else same_rank([(p["blitz"], p[s]) for p in found["lichess"] if "blitz" in p and s in p])
            for s in SPEEDS}
    site, signals = {}, {}  # from Chess.com to Lichess: by the moves with the same clock, and by the same people
    for s in SPEEDS:
        by_moves = np.mean([[back(curves[f"lichess {c}"], np.polyval(curves[f"chesscom {c}"], r)) for r in ladder]
                            for c, of in SPEED_OF.items() if of == s and f"chesscom {c}" in curves], 0)
        pairs = [(p["chesscom"][s], p["lichess"][s]) for p in found["both"] if s in p["chesscom"] and s in p["lichess"]]
        by_people = np.polyval(same_rank(pairs, 1), ladder)
        site[s], signals[s] = np.polyfit(ladder, by_moves + BY_PEOPLE[s] * (by_people - by_moves), 2), (by_moves, by_people)

    # Bullet and rapid on Chess.com also come from its blitz, by the people who play both there
    jump_there = {s: same_rank([(p["blitz"], p[s]) for p in found["chesscom"] if "blitz" in p and s in p]) for s in BY_BLITZ}

    # The others, by the people who also play rapid there. Who plays a lot of daily is better at it than the rest, so
    # it's half by who was found by their daily games and half by who was found in other ways
    rare = {(w, s): same_rank([(p["rapid"], p[s]) for p in evenly(found[s], found.get(f"some {s}", []))]) for w, s in sorted(FROM_RAPID) if found.get(s)}

    # What daily says about the rest is apart, because it has less to do with them
    from_daily = [typical([(p["daily"], p["rapid"]) for p in group], 1) for group in (found["daily"], found.get("some daily")) if group] if found.get("daily") else []

    # Puzzles, by who also plays blitz there, and the way back apart
    puzzles = [(p["blitz"], p["puzzle"]) for p in found.get("puzzle", [])]
    to_puzzles, from_puzzles = (typical(puzzles), typical([p[::-1] for p in puzzles], 1)) if puzzles else (None, None)

    def person(maia: float) -> dict[tuple, float]:
        blitz = back(curves["lichess blitz"], maia)
        there = {("lichess", s): float(np.polyval(jump[s], blitz)) for s in SPEEDS}
        there |= {("chesscom", s): back(site[s], there["lichess", s]) for s in SPEEDS}
        there |= {("chesscom", s): (1 - BY_BLITZ[s]) * there["chesscom", s] + BY_BLITZ[s] * float(np.polyval(poly, there["chesscom", "blitz"]))
                  for s, poly in jump_there.items()}
        if puzzles:
            there |= {("lichess", "puzzle"): float(np.polyval(to_puzzles, blitz)), ("from-lichess", "puzzle"): back(from_puzzles, blitz)}
        if from_daily:
            there["from-chesscom", "daily"] = back(np.mean(from_daily, 0), there["chesscom", "rapid"])
        return there | {(w, s): float(np.polyval(poly, there[w, "rapid"])) for (w, s), poly in rare.items()}

    def clock(maia: float, c: str) -> dict[str, float]:
        """What to add to Maia's number for a time control, on each site where it was measured."""
        ratings = person(maia)
        speed = (SPEED_OF | LONG)[c]
        return {w: float(np.polyval(curves[f"{w} {c}"], ratings[w, speed])) - maia
                for w in ("lichess", "chesscom") if f"{w} {c}" in curves and (w, speed) in ratings}

    def enough(where: str, c: str, rating: float) -> bool:
        """Whether there are games near this rating, or the curve only goes on from further away."""
        there = games[f"{where} {c}"]
        return rating >= LEAST_GAMES and min((there <= rating + 100).sum(), (there >= rating - 100).sum()) >= ENOUGH

    return {"enough": enough, "curves": curves, "jump": jump, "site": site, "signals": signals, "person": person, "clock": clock,
            "people": found["lichess"]}


def less_for_who_plays_it(where: str, c: str, level: float) -> float:
    """Who plays 2+1 on Lichess plays better than others with the same bullet rating, and the table is for everybody.
    METHOD.md, "Who plays 2+1", has how much."""
    return 80 * min(max((2000 - level) / 400, 0), 1) if (where, c) == ("lichess", "2+1") else 0


def table(people_path: str, paths: list[str]) -> str:
    """A row for each level: the person's ratings, and then the Maia that plays like them at each time control."""
    all_of_it = together(people_path, paths)
    person, clock, enough = (all_of_it[k] for k in ("person", "clock", "enough"))
    cells = [c for w in ("lichess", "chesscom", "from-lichess", "from-chesscom") for c in ((w, s) for s in (*SPEEDS, "classical", "daily", "puzzle"))
             if c in person(1500)]
    speeds = SPEED_OF | LONG
    plays = [(w, c, name) for w in ("lichess", "chesscom") for c in speeds if w in clock(1500, c) for name in NAMED.get(c, (c,))]
    lines = [",".join(["level", *(f"{w}-{s}" for w, s in cells), *(f"maia-{w}-{name}" for w, _, name in plays)])]
    for level in range(600, 2401, 100):
        ratings = person(level)
        maia = [round((level + clock(level, c)[w] - less_for_who_plays_it(w, c, level)) / 10) * 10 if enough(w, c, ratings[w, speeds[c]]) else 0 for w, c, _ in plays]
        lines.append(",".join([str(level), *(str(round(ratings[c] / 10) * 10) if ratings[c] >= LEAST else "" for c in cells),
                               *(str(m) if ELOS[0] <= m <= ELOS[-1] else "" for m in maia)]))
    return "\n".join(lines)


# --------------------------------------------------------------------------- command line

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    g = sub.add_parser("games", help="positions of people of every rating")
    g.add_argument("site", choices=["lichess", "chesscom"])
    g.add_argument("out")
    g.add_argument("--by", choices=["speed", "clock", "long"], default="speed",
                   help="bullet, blitz and rapid; 1+0, 2+1...; or classical (Lichess) and daily (Chess.com)")
    g.add_argument("--games", type=int, default=160, help="for each group of 200 points (default 160)")
    g.add_argument("--only", metavar="KINDS", help="only some of them, such as 1+0,2+1 with --by clock")
    p = sub.add_parser("people", help="the ratings of the same people")
    p.add_argument("out")
    m = sub.add_parser("speeds", help="more people who play blitz and rapid on Chess.com, as many of every rating")
    m.add_argument("out")
    m.add_argument("--people", type=int, default=25, help="for each group of 200 points in each speed (default 25)")
    m.add_argument("--add", metavar="PEOPLE", help="a file from `people`, to write all of them together")
    for x in (g, p, m):
        x.add_argument("--month", help="YYYY-MM (default: the last one, or the same as before when it goes on)")
        x.add_argument("--minutes", type=float, default=20, help="stop each part after this long (default 20)")
    sub.add_parser("fit", help="the Maia rating of each group").add_argument("answers", nargs="+")
    sub.add_parser("jumps", help="from one speed to another").add_argument("people")
    t = sub.add_parser("table", help="print ratings.csv")
    t.add_argument("people")
    t.add_argument("answers", nargs="+", help="of Lichess by speed, and of both sites by clock")
    opts = ap.parse_args(argv)
    if opts.command in ("games", "people", "speeds"):
        job, only = opts.command, ()
        if job == "games":
            only = tuple(opts.only.split(",")) if opts.only else ()
            if wrong := set(only) - set(kinds_of(opts.site, opts.by)):
                ap.error(f"--only {', '.join(sorted(wrong))}: with --by {opts.by} there is {', '.join(kinds_of(opts.site, opts.by))}")
            job = " ".join(["games", opts.site, opts.by, *sorted(only)])
        kept = Kept(opts.out, job, opts.month)
        try:
            if opts.command == "people":
                people(opts.out, kept.month, opts.minutes, kept)
                return 0
            if opts.command == "speeds":
                speeds(opts.out, opts.minutes, kept, opts.people, opts.add)
                return 0
            before = whole_lines(Path(opts.out))
            with open(opts.out, "a", encoding="utf-8", newline="\n") as f:
                sample = Sample(opts.site, opts.by, opts.games, f, random.Random(1), before, only)
                (lichess_games if opts.site == "lichess" else chesscom_games)(sample, kept.month, opts.minutes, kept)
            sample.report()
        except (FetchError, DatabaseError, OSError) as e:
            print(f"error: {e}. What it had is saved: give the same command again to go on", file=sys.stderr)
            return 1
    elif opts.command == "fit":
        fit(opts.answers)
    elif opts.command == "table":
        print(table(opts.people, opts.answers))
    else:
        jumps(opts.people)
    return 0


if __name__ == "__main__":
    sys.exit(main())
