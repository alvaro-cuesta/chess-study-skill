#!/usr/bin/env python3
"""A player's game history: download it, summarize it, list games, pull games out to study.

Read first:
- Back any pattern you report with the numbers and the sample size. stats and moves have their own --help,
  with how to read them without being misled: read it before you use one.
- If the last sync is old, sync again before stats.
- To study a game, extract it and work in its folder.

Everything lives in data/players/<site>-<username>/ (shared with fetch_user.py):
  profile.json         account info and ratings (fetch_user.py)
  history.json         sync state: last game seen, games still being played, when, how many
  games.jsonl          one line per game: date, speed, color, opponent, ratings, result,
                       how it ended, opening, length, clocks left at the end, URL, study id
  games/YYYY-MM.pgn    the games themselves, one file per month
  notes.md             your own notes about this player (style, openings, weaknesses)

Subcommands (each has its own --help):
  sync     download new games: everything the first time (--since to limit), then only
           what's new, including older games that have ended since. It downloads the oldest games
           first. When the whole history would take too long for what the user wants now,
           --latest N gets only the last N, in seconds, and a normal sync adds the rest later. For a
           question about one speed, add --speed: "--latest 200" may have few of that speed. That
           one can run in the background: the other subcommands work meanwhile with what has
           arrived, and say what is missing. Wait for it only if the question needs every game.
           Lichess games come with clocks (since 2017), evals (where analyzed), opening and
           accuracy. A Lichess token makes it faster, especially for the user's own games
           (about a minute for 5,500). Without one, it was about 24 games per second.
  stats    score overall and by color, per speed with the rating trend, openings by family
           per color with the winning chances after move 10, types of endgame with what the
           player entered them with and scored, how wins and losses ended, how often the
           player's or the opponent's clock was low at the end and the score in those games,
           score against stronger / similar / weaker opponents, median length, the sites'
           average accuracy. It replays every game: about 10 s for 5,500. How to read it: stats --help
  moves    every move of the matching games, the player's and the opponent's, as data for a script:
           one JSON object per line. For questions that stats doesn't answer ("do I spend my time
           on the moves that matter?"). About 40 s for 6,300 games. With --positions, each row
           also has the position, to ask an engine about many of them (eval_many.py). What the rows have, and
           how not to misread them: moves --help
  list     matching games, newest first, with links and study ids
  extract  copy games from the history into data/games/<id>/, without a download, oriented to
           that player's side (the user's, if they played it).
           For Lichess's best moves too, fetch it with fetch_game.py --save instead.

Players are lichess:<name>, chesscom:<name>, a profile URL, or --me (the user's
own accounts from data/knowledge/profile.json).

Examples:
  player_games.py sync --me
  player_games.py sync lichess:DrNykterstein --since 2026-01-01
  player_games.py sync --me --latest 100                              # now; the rest with another sync
  player_games.py sync lichess:DrNykterstein --latest 200 --speed blitz  # the last 200 blitz games
  player_games.py stats --me --speed blitz,rapid --since 2026-06-01
  player_games.py stats chesscom:hikaru --last 200
  player_games.py moves --me --last 1                                 # see what the rows look like
  player_games.py moves --me --time-control 5+3 | python YOUR_SCRIPT  # ask them something
  player_games.py list --me --result loss --how outoftime --limit 10
  player_games.py list lichess:MyName --opening "Sicilian" --color black
  player_games.py extract lichess-game-abcd1234 chesscom-live-123456789012

Filters (stats, moves, list): --since/--until YYYY-MM-DD, --speed, --time-control (minutes+increment,
e.g. 3+2,5+3), --color, --result win|loss|draw, --how (mate, resign, outoftime, abandoned, agreed, repetition,
stalemate, insufficient, 50move, timevsinsufficient, draw), --opening (substring),
--opponent, --rated-only, --last N, --variant (default standard; 'all' for every
variant).

Notes:
- Use stats and list to find patterns and pick games worth studying, e.g. losses on time,
  the worst-scoring opening, or losses to lower-rated players.
- One speed can mix time controls, and 3+2 is not played like 5+3: compare two sites or two
  periods at the same --time-control. The score doesn't compare them either, because opponents
  are matched by rating: it stays near 50% at any level.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as dt
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict, deque

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from fetch_game import save_into, say_abandoned  # noqa: E402
from fetch_user import PLAYERS_DIR, load_json, my_accounts, parse_user, player_dir, write_json  # noqa: E402
from helptext import from_docstring  # noqa: E402
from network import (DROPPED, USER_AGENT, FetchError, blocked_hint, dropped, http_get_json,  # noqa: E402
                     lichess_token, proxy_denied, urlopen)
from paths import GAMES, need  # noqa: E402

DRAW_CODES = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}
CHESSCOM_LOSS = {"checkmated": "mate", "resigned": "resign", "timeout": "outoftime",
                 "abandoned": "abandoned", "lose": "other", "kingofthehill": "variant",
                 "threecheck": "variant", "bughousepartnerlose": "other"}
LICHESS_STATUS = {"mate": "mate", "resign": "resign", "outoftime": "outoftime", "timeout": "abandoned",
                  "stalemate": "stalemate", "draw": "draw", "cheat": "cheat", "variantEnd": "variant",
                  "aborted": "aborted", "noStart": "aborted", "unknownFinish": "other",
                  "insufficientMaterialClaim": "insufficient"}
FAMILY_WORDS = ("Defense", "Defence", "Opening", "Game", "Gambit", "Attack", "System")


# --------------------------------------------------------------------------- helpers

STATS_HELP = """Summarize the history.

Read first:
- It says where points are lost, not why: look at some of the games for that.
- "±" is two standard errors: a difference smaller than that may be chance.
- Winning chances come only from the games that someone had analyzed, which aren't a random sample. Compare
  them with the score next to them, which is from the same games, not with the score of all the games.

Reading the openings and endgames in stats:
- The "±" of a score is 100/√games, which is slightly wide.
- Winning chances are Lichess's win% for the player, from the evals saved in the games. Chess.com
  games have none. A game that ended before move 10 counts with its last position.
- Compare an opening with the "all openings" line of its color. Usual chances after move 10
  and a lower score: the points go later. Lower chances already: the opening itself.
- An endgame starts with 6 or fewer pieces on the board, both sides together, without counting
  kings and pawns. Its type is which pieces are left ("rooks": nothing but rooks, kings and
  pawns). A type counts if it lasts at least 2 moves once any exchange under way is over: games
  that end sooner are left out, and one game can be in several types.
- Ahead, level and behind are in points (pawn 1, knight and bishop 3, rook 5, queen 9) on
  entering. The score when behind is what the opponents let slip when they are ahead: compare
  it with what the player lets slip.
"""
MOVES_HELP = """Print every move of the matching games as data, for a script.

Read first:
- Compare with the opponents (mine: false), who have about the same rating: most of what stands out is how
  everybody plays.
- What goes together isn't a cause. Quick moves have fewer mistakes because easy moves are played quickly.
- before and after are only there in the games that someone had analyzed, which aren't a random sample.

The rows that moves prints (null: not known):
- game (study id), date, speed, time_control, opening; color, result, rating: the player's, also
  in the opponent's moves; opponent_rating.
- mine: true for the player's moves, false for the opponent's. The rest is about whoever moved.
- at (24w, as --at takes it in the other tools), san, piece, capture, recapture (takes back where
  the move before captured), check (gives check), legal: how many legal moves there were (1: forced).
- left: seconds on the clock before the move. spent: seconds the move took, give or take one. Both
  are null for each side's first move.
- pieces: on the board before the move, both sides together, without kings and pawns (6 or fewer
  is an endgame in stats). balance: material before the move, in points, for whoever moved.
- before, after: Lichess's win% (0-100) before and after the move, for whoever moved. Lichess calls
  a drop of 5 an inaccuracy, 10 a mistake and 15 a blunder.
- Only with --positions: uci, the move as engines write it (g1f3); fen, the position before the move;
  history, the position up to 7 moves earlier and the moves from it to fen, which maia3 looks at.

Asking the rows a question:
- Pipe them into a script (for l in sys.stdin: json.loads(l)) and print only the answer: there are
  about 60 rows per game. They aren't kept anywhere, so they always match the games. For several
  questions in a row, a temporary file is fine, but don't keep it.
- Leave out what can't go wrong or doesn't matter: forced moves, recaptures, the first
  moves, positions already won or lost.
- The moves of a game aren't independent, so count games too, and get the margin from whole games.
- Give the user a few of the games behind the answer, and say what you left out.
"""


def iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).isoformat(timespec="seconds")


def clock_ends(pgn: str, white_first: bool = True) -> tuple[float | None, float | None]:
    """Seconds left on (White's, Black's) clock after their last moves, from [%clk]."""
    clocks = [int(h) * 3600 + int(m) * 60 + float(s)
              for h, m, s in re.findall(r"\[%clk (\d+):(\d+):(\d+(?:\.\d+)?)\]", pgn)]
    if not white_first:
        clocks = [None] + clocks
    white = [c for c in clocks[0::2] if c is not None]
    black = [c for c in clocks[1::2] if c is not None]
    return (white[-1] if white else None, black[-1] if black else None)


def count_plies(pgn: str) -> int:
    body = pgn.split("\n\n", 1)[-1]
    body = re.sub(r"\{[^}]*\}|\([^)]*\)|\$\d+", " ", body)
    return sum(1 for t in body.split()
               if not re.fullmatch(r"\d+\.+|1-0|0-1|1/2-1/2|\*", t) and not re.fullmatch(r"\d+\.+\S+", t)) + \
        len(re.findall(r"\d+\.+[A-Za-z]", body))


def header(pgn: str, name: str) -> str | None:
    m = re.search(rf'^\[{name} "([^"]*)"\]', pgn, re.M)
    return m.group(1) if m else None


def opening_family(name: str | None) -> str | None:
    if not name:
        return None
    base = name.split(":")[0].strip()
    words = base.split()
    for i, w in enumerate(words):
        if w.rstrip(",") in FAMILY_WORDS:
            return " ".join(words[:i + 1])
    return base


def chesscom_opening(eco_url: str | None) -> str | None:
    if not eco_url:
        return None
    slug = eco_url.rstrip("/").rsplit("/", 1)[-1]
    slug = re.split(r"[-.]+\d", slug, maxsplit=1)[0]
    return slug.replace("-", " ").strip() or None


def base_seconds(tc: str | None) -> float | None:
    if not tc or "/" in tc or tc in ("-", "?"):
        return None
    try:
        return float(tc.split("+")[0])
    except ValueError:
        return None


def time_control(tc: str | None) -> str:
    """As players write it, minutes+increment: Chess.com's "600" and Lichess's "600+0" are both 10+0."""
    base = base_seconds(tc)
    if base is None:
        return tc or "unknown"
    return f"{base / 60:g}+{tc.partition('+')[2] or 0}"


# --------------------------------------------------------------------------- normalized records

def lichess_record(g: dict, me: str) -> dict:
    pw, pb = g["players"]["white"], g["players"]["black"]

    def name(p):
        if "user" in p:
            return p["user"]["name"]
        return f"Stockfish level {p['aiLevel']}" if "aiLevel" in p else "?"

    color = "white" if (pw.get("user", {}).get("id") == me.lower()) else "black"
    mine, theirs = (pw, pb) if color == "white" else (pb, pw)
    winner = g.get("winner")
    how = LICHESS_STATUS.get(g.get("status", ""), g.get("status"))
    if how == "aborted":
        result = "aborted"
    elif winner is None:
        result = "draw"
    else:
        result = "win" if winner == color else "loss"
    pgn = g.get("pgn", "")
    wclk, bclk = clock_ends(pgn)
    clock = g.get("clock") or {}
    tc = f"{clock['initial']}+{clock['increment']}" if clock else (
        f"{g['daysPerTurn']} days/move" if g.get("daysPerTurn") else None)
    op = g.get("opening") or {}
    return {
        "id": g["id"], "game_id": f"lichess-game-{g['id']}", "site": "lichess",
        "url": f"https://lichess.org/{g['id']}" + ("/black" if color == "black" else ""),
        "date": iso(g["createdAt"] / 1000), "variant": g.get("variant", "standard"),
        "speed": g.get("speed"), "time_control": tc, "rated": bool(g.get("rated")),
        "white": name(pw), "black": name(pb), "color": color, "opponent": name(theirs),
        "rating": mine.get("rating"), "opponent_rating": theirs.get("rating"),
        "rating_diff": mine.get("ratingDiff"), "result": result, "how": how,
        "eco": op.get("eco"), "opening": op.get("name"), "plies": len((g.get("moves") or "").split()),
        "clock_end": wclk if color == "white" else bclk,
        "opponent_clock_end": bclk if color == "white" else wclk,
        "accuracy": (mine.get("analysis") or {}).get("accuracy"),
        "file": f"games/{iso(g['createdAt'] / 1000)[:7]}.pgn",
    }


def chesscom_record(g: dict, me: str, month: str) -> dict:
    w, b = g["white"], g["black"]
    color = "white" if w["username"].lower() == me.lower() else "black"
    mine, theirs = (w, b) if color == "white" else (b, w)
    code = mine["result"]
    if code == "win":
        result, how = "win", CHESSCOM_LOSS.get(theirs["result"], theirs["result"])
    elif code in DRAW_CODES:
        result, how = "draw", code
    else:
        result, how = "loss", CHESSCOM_LOSS.get(code, code)
    pgn = g.get("pgn", "")
    wclk, bclk = clock_ends(pgn)
    gid = g["url"].rstrip("/").rsplit("/", 1)[-1]
    kind = "daily" if "/daily/" in g["url"] else "live"
    date, tm = header(pgn, "UTCDate"), header(pgn, "UTCTime")
    when = f"{date.replace('.', '-')}T{tm}+00:00" if date and tm else iso(g["end_time"])
    tc = g.get("time_control")
    if tc and tc.startswith("1/"):
        tc = f"{int(tc[2:]) // 86400} days/move"
    return {
        "id": gid, "game_id": f"chesscom-{kind}-{gid}", "site": "chesscom", "url": g["url"],
        "date": when, "variant": "standard" if g.get("rules") == "chess" else g.get("rules"),
        "speed": g.get("time_class"), "time_control": tc, "rated": bool(g.get("rated")),
        "white": w["username"], "black": b["username"], "color": color, "opponent": theirs["username"],
        "rating": mine.get("rating"), "opponent_rating": theirs.get("rating"), "rating_diff": None,
        "result": result, "how": how, "eco": header(pgn, "ECO"),
        "opening": chesscom_opening(header(pgn, "ECOUrl") or g.get("eco")),
        "plies": count_plies(pgn),
        "clock_end": wclk if color == "white" else bclk,
        "opponent_clock_end": bclk if color == "white" else wclk,
        "accuracy": (g.get("accuracies") or {}).get(color),
        "file": f"games/{month}.pgn",
    }


# --------------------------------------------------------------------------- storage

class History:
    def __init__(self, site: str, username: str):
        self.site, self.username = site, username
        self.dir = player_dir(site, username)
        self.index_path = os.path.join(self.dir, "games.jsonl")
        self.state_path = os.path.join(self.dir, "history.json")
        self.state = load_json(self.state_path, {"site": site, "username": username})
        self.found = copy.deepcopy(self.state)
        self.records: dict[str, dict] = {}
        if os.path.exists(self.index_path):
            with open(self.index_path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:  # blank, or cut short: a sync is writing it, or was stopped
                        continue
                    self.records[r["id"]] = r

    def missing(self) -> str | None:
        """What isn't here yet, if the whole history has never been downloaded. "partial" in the
        state is the date from which every game is here (--latest), or "" if there is none."""
        since = self.state.get("partial")
        if since is None:
            return None
        return self.missing_games(since) + "".join(
            f", but every {speed} game " + (f"since {day[:10]} is here" if day else "is here")
            for speed, day in sorted(self.state.get("speeds", {}).items()))

    def missing_games(self, since: str) -> str:
        # How far a whole download has got: it goes from the oldest game to the newest.
        ms, month = self.state.get("last_created_ms"), self.state.get("last_month")
        done = iso(ms / 1000)[:10] if ms else month
        if done and since:
            return f"the games between {done} and {since[:10]} may be missing"
        return f"the games before {since[:10]} may be missing" if since else \
            f"the games after {done} may be missing" if done else \
            "games of other speeds may be missing" if self.state.get("speeds") else "the newest games may be missing"

    def complete(self) -> None:
        """Every game is here: forget what was missing."""
        for key in ("partial", "speeds", "picked"):
            self.state.pop(key, None)

    def got_latest(self, rows: list[dict], known: set[str], everything: bool, speeds: list[str]) -> None:
        """Note what is missing after downloading only the latest games, `rows`, of these speeds if there are any.

        In the state, "speeds" has the date from which every game of a speed is here ("" for all of them), and
        "picked" the games that came that way: having them doesn't mean having the others of their time."""
        picked = set(self.state.get("picked", []))
        if speeds:
            if self.state.get("partial") is None and (
                    not self.state.get("last_created_ms") and not self.state.get("last_month")
                    or not known & {r["id"] for r in rows}):
                self.state["partial"] = ""
            if self.state.get("partial") is not None:
                since = "" if everything else min(r["date"] for r in rows)
                self.state.setdefault("speeds", {}).update(dict.fromkeys(speeds, since))
                self.state["picked"] = sorted(picked | {r["id"] for r in rows} - known)
            return
        known = known - picked
        if picked:
            self.state["picked"] = sorted(picked - {r["id"] for r in rows})
        if everything:
            self.complete()
        elif not known & {r["id"] for r in rows} or self.state.get("partial") == "":
            self.state["partial"] = min(r["date"] for r in rows)

    @contextlib.contextmanager
    def only_writer(self):
        """Two syncs at once would save games twice. The system drops the lock if this one dies."""
        os.makedirs(self.dir, exist_ok=True)
        path = os.path.join(self.dir, "sync.lock")
        with open(path, "w") as f:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise FetchError(f"another sync of {self.site}:{self.username} is running. What it has "
                                 "downloaded can be used already") from None
            try:
                yield
            finally:
                f.close()  # Windows doesn't remove an open file
                with contextlib.suppress(OSError):
                    os.remove(path)

    def append(self, rec: dict, pgn: str | None) -> None:
        """Add a game: its PGN to the month file, its record to the index."""
        if pgn is not None:
            path = os.path.join(self.dir, rec["file"])
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(pgn.strip() + "\n\n")
        os.makedirs(self.dir, exist_ok=True)
        with open(self.index_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.records[rec["id"]] = rec

    def compact(self) -> None:
        """Rewrite the index sorted by date, one line per game."""
        rows = sorted(self.records.values(), key=lambda r: r["date"])
        with open(self.index_path, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)

    def save_state(self, **kw) -> None:
        self.state.update(kw, games=len(self.records), synced_at=self.found.get("synced_at"))
        if self.state != self.found:  # a new time alone would be a conflict between two computers that share data/
            self.state["synced_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        write_json(self.state_path, self.state)


# --------------------------------------------------------------------------- sync

def stream_ndjson(url: str, token: str | None, body: str | None = None):
    """The JSON objects of an answer with one per line. With `body`, a POST request."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/x-ndjson"}
    data = None
    if body is not None:
        headers["Content-Type"] = "text/plain"
        data = body.encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(3):
        try:
            with urlopen(urllib.request.Request(url, data=data, headers=headers)) as resp:
                for line in resp:
                    if line.strip():
                        yield json.loads(line)
            return
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                print("rate limited by Lichess, waiting 60s...", file=sys.stderr)
                time.sleep(60)
                continue
            hint = blocked_hint(url) if proxy_denied(e) else ""
            raise FetchError(f"HTTP {e.code} for {url}{hint}") from None
        except urllib.error.URLError as e:
            raise FetchError(f"network error for {url}: {e.reason}{blocked_hint(url)}") from None
        except (*DROPPED, ValueError) as e:  # ValueError: the last line was cut short
            raise FetchError(dropped(url, e) + " (what arrived is saved)") from None


IDS_PER_REQUEST = 300  # Lichess's limit


def sync_lichess(h: History, since: dt.datetime | None, latest: int | None = None, speeds: list[str] = ()) -> int:
    """Lichess gives finished games by the date they *started*, so asking for what started
    after the last one we have misses any game that was still being played then (mostly
    correspondence). Those are remembered in the state ("ongoing") and asked for by id."""
    token = lichess_token()
    user = f"https://lichess.org/api/games/user/{urllib.parse.quote(h.username)}"
    fields = {"pgnInJson": "true", "clocks": "true", "evals": "true", "opening": "true", "accuracy": "true"}
    last_ms = h.state.get("last_created_ms")
    newest = last_ms or 0
    new = 0
    t0 = time.time()

    def add(g: dict) -> None:
        nonlocal new
        if g["id"] in h.records:
            return
        h.append(lichess_record(g, h.username), g.get("pgn", ""))
        new += 1
        if new % 100 == 0:
            print(f"\r  {new} new games ({time.time() - t0:.0f}s)", end="", file=sys.stderr)

    if latest:
        known = set(h.records)
        got = []
        only = {"perfType": ",".join(speeds)} if speeds else {}
        for g in stream_ndjson(f"{user}?{urllib.parse.urlencode({**fields, **only, 'max': latest})}", token):
            add(g)
            got.append(h.records[g["id"]])
        h.got_latest(got, known, everything=len(got) < latest, speeds=speeds)
        return new  # last_created_ms stays as it was, so the next sync gets everything else

    if last_ms and "ongoing" not in h.state and h.records:
        # Synced before ongoing games were remembered: look for the ones missed, once.
        oldest = min(dt.datetime.fromisoformat(r["date"]) for r in h.records.values())
        params = {**fields, "perfType": "correspondence", "since": int(oldest.timestamp() * 1000)}
        for g in stream_ndjson(f"{user}?{urllib.parse.urlencode(params)}", token):
            add(g)

    # Before the finished games, so that one ending meanwhile is in one list or the other.
    before = set(h.state.get("ongoing") or [])
    now = {g["id"] for g in stream_ndjson(f"{user}?ongoing=true&finished=false&moves=false", token)}
    if not last_ms:
        h.state.setdefault("partial", "")
    h.save_state(ongoing=sorted(before | now))

    start = last_ms + 1 if last_ms else (int(since.timestamp() * 1000) if since else None)
    params = {**fields, "sort": "dateAsc", **({"since": start} if start else {})}
    for n, g in enumerate(stream_ndjson(f"{user}?{urllib.parse.urlencode(params)}", token), 1):
        add(g)
        newest = max(newest, g["createdAt"])
        if n % 100 == 0:
            h.save_state(last_created_ms=newest)  # resume from here if interrupted
    h.complete()
    h.save_state(last_created_ms=newest or None)

    ended = sorted(before - now - set(h.records))
    for i in range(0, len(ended), IDS_PER_REQUEST):
        url = f"https://lichess.org/api/games/export/_ids?{urllib.parse.urlencode(fields)}"
        for g in stream_ndjson(url, token, body=",".join(ended[i:i + IDS_PER_REQUEST])):
            add(g)
    if new >= 100:
        print(file=sys.stderr)
    h.save_state(ongoing=sorted(now - set(h.records)))
    return new


def sync_chesscom(h: History, since: dt.datetime | None, latest: int | None = None, speeds: list[str] = ()) -> int:
    base = f"https://api.chess.com/pub/player/{urllib.parse.quote(h.username.lower())}/games"
    archives = http_get_json(f"{base}/archives").get("archives", [])
    months = [a.rstrip("/").split("/")[-2] + "-" + a.rstrip("/").split("/")[-1] for a in archives]
    last = h.state.get("last_month")
    known = set(h.records)
    got: list[dict] = []
    if latest:
        months.reverse()  # whole months, the newest first, until there are enough games (of those speeds)
    elif last:
        # Refetch the last month, which may have grown, and the one before: Chess.com can take a
        # day to add a game to its archive, and by then a new month may have started.
        oldest = min((r["file"][len("games/"):-len(".pgn")] for r in h.records.values()), default=last)
        before = max((m for m in months if m < last), default=last)
        months = [m for m in months if m >= last or m == before >= oldest]
    elif since:
        months = [m for m in months if m >= since.strftime("%Y-%m")]
    if not latest and not last:
        h.state.setdefault("partial", "")
    new = 0
    for m in months:
        y, mo = m.split("-")
        data = http_get_json(f"{base}/{y}/{mo}")
        games = data.get("games", [])
        # Rewrite this month's PGN file whole: the archive is authoritative for the month.
        path = os.path.join(h.dir, "games", f"{m}.pgn")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for g in games:
                if g.get("pgn"):
                    f.write(g["pgn"].strip() + "\n\n")
        for g in games:
            if not g.get("pgn"):
                continue
            rec = chesscom_record(g, h.username, m)
            if rec["id"] not in h.records:
                new += 1
            h.append(rec, None)
            got.append(rec)
        if not latest:
            h.save_state(last_month=m)
        print(f"  {m}: {len(games)} games", file=sys.stderr)
        if latest and sum(not speeds or r["speed"] in speeds for r in got) >= latest:
            # Whole months, so every speed is here from there on.
            h.got_latest(got, known, everything=m == months[-1], speeds=[])
            return new
    h.complete()
    return new


# --------------------------------------------------------------------------- the games' PGNs

def split_pgns(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n(?=\[Event )", text) if p.strip()]


def find_pgns(folder: str, rows: list[dict]) -> dict[str, str]:
    """The PGN of each of these games, by id, from the player's month files."""
    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)
    found = {}
    for file, rs in by_file.items():
        path = os.path.join(folder, file)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            pgns = split_pgns(f.read())
        index = {}
        for p in pgns:
            site = re.search(r"lichess\.org/(?:game/)?(\w{8})", header(p, "Site") or "")
            index[header(p, "GameId") or (site and site[1])] = p
            # Chess.com's PGN Link uses a UUID; match by players and start time instead.
            start = f"{header(p, 'UTCDate')}T{header(p, 'UTCTime')}".replace(".", "-")
            white, black = header(p, "White"), header(p, "Black")
            index[white, black, start] = p
            for side in ((white, None, start), (None, black, start)):
                index[side] = None if side in index else p  # None: more than one game
        for r in rs:
            keys = [r["id"]]
            if r["site"] != "lichess":
                # A player who has changed their name has the old one in the PGN: then the other one is enough.
                white, black, start = r["white"], r["black"], r["date"][:19]
                keys = [(white, black, start), (white, None, start), (None, black, start)]
            pgn = next((index[k] for k in keys if index.get(k)), None)
            if pgn:
                found[r["id"]] = pgn
    return found


AFTER_PLIES = 20     # "after move 10"
ENDGAME_PIECES = 6   # besides kings and pawns, both sides together; where Lichess draws the line too
ENDGAME_LASTS = 4    # plies a type has to stay on the board to count
ANY_ENDGAME = "any endgame"
# (queens, rooks, minor pieces) on the board, of either side
ENDGAMES = {(False, False, False): "pawns only", (False, True, False): "rooks",
            (False, False, True): "minor pieces", (False, True, True): "rooks and minor pieces",
            (True, False, False): "queens", (True, True, False): "queens and other pieces",
            (True, False, True): "queens and other pieces", (True, True, True): "queens and other pieces"}


def eval_chances(comment: str, turn: bool) -> float | None:
    """White's winning chances (0-100) from a comment's [%eval], with `turn` to move. None without one."""
    import chess.engine
    from chesskit import win_percent

    m = re.search(r"\[%eval (#?)([^\],]+)", comment)
    if not m:
        return None
    if m[1] and int(m[2]) == 0:  # mate on the board: whoever has just moved won
        return 0.0 if turn == chess.WHITE else 100.0
    return win_percent(chess.engine.Mate(int(m[2])) if m[1] else chess.engine.Cp(round(100 * float(m[2]))))


def look_inside(pgn: str, rec: dict) -> dict | None:
    """Replay a game, from the player's side:
      chance    winning chances (0-100) after move 10, or at the end if it came before
      endgames  {type: (material balance, winning chances) on entering it}
    Chances are None without evals. None if the game can't be replayed."""
    import chess.pgn
    from chesskit import PIECE_VALUES

    if rec.get("variant") not in ("standard", "chess960", "fromPosition"):
        return None
    mine = chess.WHITE if rec["color"] == "white" else chess.BLACK
    seen = []  # per position: [type of endgame or None, men on the board, material balance, winning chances]

    class Reader(chess.pgn.BaseVisitor):
        """Fills `seen` while python-chess reads the main line, so the moves are played only once."""

        def begin_variation(self):
            return chess.pgn.SKIP

        def visit_board(self, board):
            self.turn = board.turn
            minor = board.knights | board.bishops
            kind = balance = None
            if (board.queens | board.rooks | minor).bit_count() <= ENDGAME_PIECES:
                kind = ENDGAMES[bool(board.queens), bool(board.rooks), bool(minor)]
                balance = sum(v * (len(board.pieces(p, mine)) - len(board.pieces(p, not mine)))
                              for p, v in PIECE_VALUES.items() if p != chess.KING)
            seen.append([kind, board.occupied.bit_count(), balance, None])

        def visit_comment(self, comment):
            white = eval_chances(comment, self.turn)
            if white is not None:
                seen[-1][3] = white if mine == chess.WHITE else 100 - white

        def result(self):
            return None

    try:
        chess.pgn.read_game(io.StringIO(pgn), Visitor=Reader)
    except ValueError:  # a move or a position that isn't legal
        return None

    last = len(seen) - 1
    endgames = {}
    for kinds in ([k for k, *_ in seen], [k and ANY_ENDGAME for k, *_ in seen]):
        start = 0
        while start <= last:
            end = start
            while end < last and kinds[end + 1] == kinds[start]:
                end += 1
            if kinds[start]:
                # Not in the middle of an exchange: the next move doesn't capture.
                at = next((i for i in range(start, end + 1) if i == last or seen[i + 1][1] == seen[i][1]), last)
                if end - at >= ENDGAME_LASTS:
                    endgames.setdefault(kinds[start], tuple(seen[at][2:]))
            start = end + 1
    return {"chance": seen[min(AFTER_PLIES, last)][3], "endgames": endgames}


def look_inside_all(folder: str, rows: list[dict]) -> dict[str, dict]:
    """look_inside() for each game that has a PGN and can be replayed, by id."""
    by_id = {r["id"]: r for r in rows}
    seen = {gid: look_inside(pgn, by_id[gid]) for gid, pgn in find_pgns(folder, rows).items()}
    return {gid: s for gid, s in seen.items() if s}


# --------------------------------------------------------------------------- moves

def move_rows(pgn: str, rec: dict, positions: bool = False) -> list[dict] | None:
    """One row per move of the game, as --help describes. None if the game can't be replayed."""
    import chess.pgn
    from chesskit import PIECE_NAMES, PIECE_VALUES

    if rec.get("variant") not in ("standard", "chess960", "fromPosition"):
        return None
    mine = {"white": chess.WHITE, "black": chess.BLACK}.get(rec["color"])  # None: a game of nobody we know
    control = rec.get("time_control")
    increment = None if base_seconds(control) is None else float(control.partition("+")[2] or 0)
    game = {"game": rec["game_id"], "date": rec["date"][:10], "speed": rec.get("speed"),
            "time_control": time_control(control), "opening": rec.get("opening"), "color": rec["color"],
            "result": rec["result"], "rating": rec.get("rating"), "opponent_rating": rec.get("opponent_rating")}
    rows = []
    fens, moves = deque(maxlen=8), deque(maxlen=7)  # what Maia-3 looks at: this position and 7 before

    class Reader(chess.pgn.BaseVisitor):
        clocks = {chess.WHITE: None, chess.BLACK: None}
        white = None       # White's winning chances in the position on the board
        captured = None    # where the last move captured

        def begin_variation(self):
            return chess.pgn.SKIP

        def visit_move(self, board, move):
            self.side, capture = board.turn, board.is_capture(move)
            rows.append({
                **game, "mine": None if mine is None else self.side == mine, "at": f"{board.fullmove_number}{'w' if self.side else 'b'}",
                "san": board.san(move), "piece": PIECE_NAMES[board.piece_type_at(move.from_square)],
                "capture": capture, "recapture": capture and move.to_square == self.captured,
                "check": False, "legal": board.legal_moves.count(), "spent": None, "left": self.clocks[self.side],
                "pieces": (board.queens | board.rooks | board.knights | board.bishops).bit_count(),
                "balance": sum(v * (len(board.pieces(p, self.side)) - len(board.pieces(p, not self.side)))
                               for p, v in PIECE_VALUES.items() if p != chess.KING),
                "before": self.chances(), "after": None})
            if positions:
                fens.append(board.fen())
                rows[-1] |= {"uci": move.uci(), "fen": fens[-1], "history": {"fen": fens[0], "moves": list(moves)}}
                moves.append(move.uci())
            self.captured = move.to_square if capture else None
            self.white = None

        def visit_board(self, board):
            if rows and board.is_check():
                rows[-1]["check"] = True
                if rows[-1]["before"] is not None and board.is_checkmate():  # Lichess gives mate no eval
                    rows[-1]["after"] = 100.0

        def visit_comment(self, comment):
            if not rows:
                return
            white, clock = eval_chances(comment, not self.side), clock_ends(comment)[0]
            if white is not None:
                self.white = white
                rows[-1]["after"] = self.chances()
            if clock is not None:
                left, self.clocks[self.side] = self.clocks[self.side], clock
                if left is not None and increment is not None and left + increment - clock >= -1:  # or they were given time
                    rows[-1]["spent"] = max(0.0, round(left + increment - clock, 1))

        def chances(self):
            return None if self.white is None else round(self.white if self.side else 100 - self.white, 1)

        def result(self):
            return None

    try:
        chess.pgn.read_game(io.StringIO(pgn), Visitor=Reader)
    except ValueError:  # a move or a position that isn't legal
        return None
    return rows


def print_moves(folder: str, games: list[dict], who: str, positions: bool = False) -> None:
    pgns = find_pgns(folder, games)
    used = moves = clocks = evals = 0
    for g in games:
        rows = move_rows(pgns[g["id"]], g, positions) if g["id"] in pgns else None
        if rows is None:
            continue
        try:
            print("\n".join(map(json.dumps, rows)), end="\n" if rows else "", flush=True)
        except OSError:  # whatever was reading them has stopped, such as head
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            sys.exit(0)
        used, moves = used + 1, moves + len(rows)
        clocks += any(r["spent"] is not None for r in rows)
        evals += any(r["after"] is not None for r in rows)
    print(f"{who}: {moves} moves from {used} games ({clocks} with clocks, {evals} with evals)"
          + (f"; left out {len(games) - used} that have no PGN or can't be replayed" if used < len(games) else ""),
          file=sys.stderr)


# --------------------------------------------------------------------------- filters and stats

def day(text: str) -> str:
    """A date for argparse. Dates are compared as text, so 2026-1-5 would sort after 2026-01-31."""
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date (YYYY-MM-DD)") from None


def count(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("at least 1")
    return n


def speed_list(text: str) -> list[str]:
    known = {s.lower(): s for s in ("ultraBullet", "bullet", "blitz", "rapid", "classical", "correspondence", "daily")}
    names = [s.strip().lower() for s in text.split(",") if s.strip()]
    if bad := [s for s in names if s not in known]:
        raise argparse.ArgumentTypeError(f"{bad[0]!r} is not one of {', '.join(known.values())}")
    return [known[s] for s in names]


def add_filters(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--since", type=day, help="from this date (YYYY-MM-DD)")
    ap.add_argument("--until", type=day, help="up to this date (YYYY-MM-DD, inclusive)")
    ap.add_argument("--speed", help="comma separated, e.g. blitz,rapid")
    ap.add_argument("--time-control", help="minutes+increment, comma separated, e.g. 3+2,5+3")
    ap.add_argument("--color", choices=["white", "black"])
    ap.add_argument("--result", choices=["win", "loss", "draw"])
    ap.add_argument("--how", help="how the game ended, e.g. outoftime,resign,mate")
    ap.add_argument("--opening", help="substring of the opening name or ECO code")
    ap.add_argument("--opponent", help="opponent's username")
    ap.add_argument("--rated-only", action="store_true")
    ap.add_argument("--variant", default="standard", help="'all' for every variant")
    ap.add_argument("--last", type=int, help="only the most recent N games (after the other filters)")


def apply_filters(rows: list[dict], o) -> list[dict]:
    rows = [r for r in rows if r["result"] != "aborted"]
    if o.variant != "all":
        rows = [r for r in rows if r.get("variant") == o.variant]
    if o.since:
        rows = [r for r in rows if r["date"][:10] >= o.since]
    if o.until:
        rows = [r for r in rows if r["date"][:10] <= o.until]
    if o.speed:
        speeds = {s.strip() for s in o.speed.split(",")}
        rows = [r for r in rows if r.get("speed") in speeds]
    if o.time_control:
        controls = {s.strip() for s in o.time_control.split(",")}
        rows = [r for r in rows if time_control(r.get("time_control")) in controls]
    if o.color:
        rows = [r for r in rows if r["color"] == o.color]
    if o.result:
        rows = [r for r in rows if r["result"] == o.result]
    if o.how:
        hows = {s.strip() for s in o.how.split(",")}
        rows = [r for r in rows if r.get("how") in hows]
    if o.opening:
        q = o.opening.lower()
        rows = [r for r in rows if q in (r.get("opening") or "").lower() or q == (r.get("eco") or "").lower()]
    if o.opponent:
        rows = [r for r in rows if (r.get("opponent") or "").lower() == o.opponent.lower()]
    if o.rated_only:
        rows = [r for r in rows if r.get("rated")]
    rows.sort(key=lambda r: r["date"])
    if o.last:
        rows = rows[-o.last:]
    return rows


def score(rows: list[dict]) -> str:
    n = len(rows)
    if not n:
        return "0 games"
    c = Counter(r["result"] for r in rows)
    pts = c["win"] + 0.5 * c["draw"]
    return (f"{n} games, +{c['win']} ={c['draw']} -{c['loss']} "
            f"(score {100 * pts / n:.0f}% ±{100 / n ** 0.5:.0f})")


def chances(games: list[tuple[dict, float | None]]) -> str | None:
    """The average winning chances of the games that have them, and the score in those same games."""
    games = [(r, c) for r, c in games if c is not None]
    if not games:
        return None
    values = [c for _, c in games]
    margin = f" ±{2 * statistics.stdev(values) / len(values) ** 0.5:.0f}" if len(values) >= 10 else ""
    return f"winning chances {statistics.mean(values):.0f}%{margin}; in the same games: {score([r for r, _ in games])}"


def endgame_stats(rows: list[dict], inside: dict[str, dict]) -> None:
    print(f"\nEndgames ({ENDGAME_PIECES} or fewer pieces besides kings and pawns; "
          "a game counts in every type it went through):")
    for kind in (ANY_ENDGAME, *dict.fromkeys(ENDGAMES.values())):
        games = [(r, *inside[r["id"]]["endgames"][kind]) for r in rows
                 if kind in inside.get(r["id"], {"endgames": ()})["endgames"]]
        print(f"  {kind}: {score([r for r, *_ in games])}")
        if not games:
            continue
        for label, cond in (("ahead", lambda b: b > 0), ("level", lambda b: b == 0), ("behind", lambda b: b < 0)):
            print(f"    entered {label} in material: {score([r for r, b, _ in games if cond(b)])}")
        entering = chances([(r, c) for r, _, c in games])
        if entering:
            print(f"    on entering, {entering}")


def stats(rows: list[dict], who: str, top: int, inside: dict[str, dict] | None) -> None:
    """`inside` is what look_inside_all() gives for these rows."""
    if not rows:
        print(f"{who}: no games match")
        return
    print(f"{who}: {rows[0]['date'][:10]} to {rows[-1]['date'][:10]}")
    print(f"Overall: {score(rows)}")
    for c in ("white", "black"):
        print(f"  as {c}: {score([r for r in rows if r['color'] == c])}")

    print("\nBy speed (rating first → last game in range):")
    by_speed = defaultdict(list)
    for r in rows:
        by_speed[r.get("speed")].append(r)
    for sp, rs in sorted(by_speed.items(), key=lambda kv: -len(kv[1])):
        rated = [r for r in rs if r.get("rating")]
        trend = f", rating {rated[0]['rating']} → {rated[-1]['rating']}" if rated else ""
        print(f"  {sp}: {score(rs)}{trend}")
        controls = sorted(Counter(time_control(r.get("time_control")) for r in rs).items(),
                          key=lambda kv: (-kv[1], kv[0]))
        print("    time controls: " + ", ".join(f"{tc} ({n}{' games' if i == 0 else ''})"
                                                for i, (tc, n) in enumerate(controls)))

    print(f"\nOpenings (top {top} per color, grouped by family):")
    for c in ("white", "black"):
        fam = defaultdict(list)
        for r in rows:
            if r["color"] == c:
                fam[opening_family(r.get("opening")) or "?"].append(r)
        print(f"  As {c}:")
        everything = [r for rs in fam.values() for r in rs]
        for name, rs in [("all openings", everything)] + sorted(fam.items(), key=lambda kv: -len(kv[1]))[:top]:
            print(f"    {name}: {score(rs)}")
            after = chances([(r, inside[r["id"]]["chance"]) for r in rs if r["id"] in inside]) if inside else None
            if after:
                print(f"      after move 10, {after}")

    if all(s["chance"] is None for s in inside.values()):
        print("  No winning chances after move 10: none of these games has evals saved")
    endgame_stats(rows, inside)
    if len(inside) < len(rows):
        print(f"  Left out of the endgames and winning chances: {len(rows) - len(inside)} games "
              "whose moves are missing or can't be replayed")

    print("\nHow games ended:")
    for res, label in (("win", "wins"), ("loss", "losses"), ("draw", "draws")):
        rs = [r for r in rows if r["result"] == res]
        if rs:
            c = Counter(r.get("how") for r in rs)
            print(f"  {label} ({len(rs)}): " + ", ".join(f"{k} {v} ({100 * v / len(rs):.0f}%)"
                                                     for k, v in c.most_common()))

    timed = [r for r in rows if r.get("clock_end") is not None and base_seconds(r.get("time_control"))]
    if timed:
        low = [r for r in timed if r["clock_end"] < max(10.0, 0.1 * base_seconds(r["time_control"]))]
        opp_low = [r for r in timed if r.get("opponent_clock_end") is not None
                   and r["opponent_clock_end"] < max(10.0, 0.1 * base_seconds(r["time_control"]))]
        print("\nClock (games with clock data; 'low' = under 10% of base time or 10 s at the end):")
        print(f"  ended with own clock low: {len(low)}/{len(timed)} "
              f"({100 * len(low) / len(timed):.0f}%), in those: {score(low)}")
        print(f"  ended with opponent's clock low: {len(opp_low)}/{len(timed)}, in those: {score(opp_low)}")

    rated = [r for r in rows if r.get("rating") and r.get("opponent_rating")]
    if rated:
        avg = sum(r["opponent_rating"] for r in rated) / len(rated)
        print(f"\nOpponents: average rating {avg:.0f}")
        for label, cond in (("much stronger (+100 or more)", lambda d: d >= 100),
                            ("similar (within 100)", lambda d: -100 < d < 100),
                            ("much weaker (-100 or less)", lambda d: d <= -100)):
            rs = [r for r in rated if cond(r["opponent_rating"] - r["rating"])]
            print(f"  vs {label}: {score(rs)}")

    lengths = [r["plies"] for r in rows if r.get("plies")]
    if lengths:
        print(f"\nGame length: median {sorted(lengths)[len(lengths) // 2] // 2} moves")
    acc = [r["accuracy"] for r in rows if r.get("accuracy") is not None]
    if acc:
        print(f"Accuracy (games the site analyzed: {len(acc)}): average {sum(acc) / len(acc):.0f}%")


def list_games(rows: list[dict], limit: int) -> None:
    rows = list(reversed(rows))[:limit]
    for r in rows:
        opp = f"{r['opponent']} ({r.get('opponent_rating') or '?'})"
        clk = f" clock {r['clock_end']:.0f}s" if r.get("clock_end") is not None else ""
        print(f"{r['date'][:10]} {r.get('speed') or '':8} {r['color']:5} {r['result']:4} {r.get('how') or '':10} "
              f"vs {opp:28} {(r.get('opening') or '?')[:45]:45} {r['plies'] // 2:>3} mv{clk}  "
              f"{r['game_id']}  {r['url']}")


# --------------------------------------------------------------------------- extract

def extract(ids: list[str], root: str, into: str) -> int:
    """Copy games from any player's history into data/games/<id>/ (no network)."""
    wanted = set(ids)
    failures = 0
    # The user's own histories first: a game against another player with a history here is in
    # both, and it's theirs that says which side the user played.
    mine = [os.path.basename(player_dir(site, name)) for site, name in my_accounts().items()]
    for d in sorted(os.listdir(root), key=lambda d: (d not in mine, d)) if os.path.isdir(root) else []:
        idx = os.path.join(root, d, "games.jsonl")
        if not os.path.exists(idx) or not wanted:
            continue
        with open(idx, encoding="utf-8") as f:
            recs = [json.loads(l) for l in f if l.strip()]
        for r in recs:
            if r["game_id"] not in wanted and r["id"] not in wanted:
                continue
            pgn = find_pgns(os.path.join(root, d), [r]).get(r["id"])
            if pgn is None:
                continue
            if r["site"] == "lichess" and r.get("how") == "abandoned":
                pgn = say_abandoned(pgn)
            # Orient the board to the player whose history this is.
            folder = save_into(into, r["game_id"], pgn, f"history:{d}", r["url"].removesuffix("/black"),
                               orientation=r["color"])
            print(folder)
            wanted -= {r["game_id"], r["id"]}
    for w in sorted(wanted):
        print(f"error: {w} not found in any player history under {root}/", file=sys.stderr)
        failures += 1
    return 1 if failures else 0


# --------------------------------------------------------------------------- main

def resolve_players(o) -> list[tuple[str, str]]:
    targets = []
    if getattr(o, "me", False):
        targets += list(my_accounts().items())
        if not targets:
            raise FetchError("no accounts in data/knowledge/profile.json (see fetch_user.py --set-me)")
    for raw in getattr(o, "players", []) or []:
        targets.append(parse_user(raw))
    if not targets:
        raise FetchError("give a player (lichess:<name>, chesscom:<name>) or --me")
    return targets


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    sub = ap.add_subparsers(dest="cmd", required=True)

    def players_args(p):
        p.add_argument("players", nargs="*", help="lichess:<name>, chesscom:<name>, or a profile URL")
        p.add_argument("--me", action="store_true", help="the user's own accounts")

    p = sub.add_parser("sync", help="download new games")
    players_args(p)
    p.add_argument("--since", type=day, help="first sync only: start from this date (YYYY-MM-DD); default: everything")
    p.add_argument("--latest", type=count, metavar="N",
                   help="only the last N games (on Chess.com, whole months until there are N); "
                        "a later sync without it gets the rest")
    p.add_argument("--speed", type=speed_list, default=[], metavar="SPEED[,SPEED]",
                   help="with --latest: the last N games of these speeds, e.g. blitz,rapid (ultraBullet, bullet, blitz, "
                        "rapid, classical, correspondence; on Chess.com: bullet, blitz, rapid, daily)")
    p = sub.add_parser("stats", help="summarize the history", **from_docstring(STATS_HELP))
    players_args(p)
    add_filters(p)
    p.add_argument("--top", type=int, default=6, help="openings to list per color (default 6)")
    p = sub.add_parser("moves", help="print every move of the matching games as data, for a script", **from_docstring(MOVES_HELP))
    players_args(p)
    add_filters(p)
    p.add_argument("--positions", action="store_true",
                   help="also the position before each move, for eval_many.py")
    p = sub.add_parser("list", help="list matching games, newest first")
    players_args(p)
    add_filters(p)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true", help="print the index records as JSON")
    p = sub.add_parser("extract", help="copy games from the history into data/games/<id>/")
    p.add_argument("ids", nargs="+", help="study ids (lichess-game-X, chesscom-live-N) or site game ids")
    p.add_argument("--into", metavar="DIR", default=str(GAMES), help="another folder instead of data/games/")
    sys.stdout.reconfigure(encoding="utf-8")  # before parsing: --help prints there too
    o = ap.parse_args(argv)

    if o.cmd == "sync" and o.since and o.latest:
        ap.error("--since and --latest can't be used together")
    if o.cmd == "sync" and o.speed and not o.latest:
        ap.error("--speed needs --latest N: a sync without it downloads every speed")
    if o.cmd == "sync" or (o.cmd == "extract" and o.into == str(GAMES)):
        need()

    try:
        if o.cmd == "extract":
            return extract(o.ids, PLAYERS_DIR, o.into)
        targets = resolve_players(o)
        since = (dt.datetime.fromisoformat(o.since).replace(tzinfo=dt.timezone.utc)
                 if o.cmd == "sync" and o.since else None)
        for site, name in targets:
            h = History(site, name)
            who = f"{site}:{name}"
            if o.cmd == "sync":
                # The slowest games have another name on each site.
                other, own = ("daily", "correspondence") if site == "lichess" else ("correspondence", "daily")
                speeds = [own if s == other else s for s in o.speed]
                with h.only_writer():
                    h = History(site, name)  # as the last writer left it
                    print(f"{who}: syncing (have {len(h.records)} games)...", file=sys.stderr)
                    new = (sync_lichess if site == "lichess" else sync_chesscom)(h, since, o.latest, speeds)
                    h.compact()
                    h.save_state()
                print(f"{who}: {new} new, {len(h.records)} total in {h.dir}"
                      + (f"; {h.missing()}: sync without --latest gets them" if h.missing() else ""))
                continue
            if not h.records:
                print(f"{who}: no history yet; run: player_games.py sync {site}:{name}", file=sys.stderr)
                continue
            if h.missing():
                print(f"note: {who} isn't complete: {h.missing()}. A sync gets them, unless one is running already",
                      file=sys.stderr)
            rows = apply_filters(list(h.records.values()), o)
            if o.cmd == "stats":
                stats(rows, who, o.top, look_inside_all(h.dir, rows))
                print()
            elif o.cmd == "moves":
                print_moves(h.dir, rows, who, o.positions)
            elif o.cmd == "list":
                if o.json:
                    print(json.dumps(rows[::-1][:o.limit], indent=2, ensure_ascii=False))
                else:
                    print(f"{who}: {len(rows)} matching, newest {min(o.limit, len(rows))}:")
                    list_games(rows, o.limit)
    except FetchError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
