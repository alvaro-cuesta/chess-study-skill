#!/usr/bin/env python3
"""Fetch player info (ratings, game counts, account details) from Lichess or Chess.com.

Prints one normalized JSON object per user, as a JSON list, and saves each to
data/players/<site>-<username>/profile.json (see player_dir()). Standard library only.

Users can be given as:
  lichess:<name>   chesscom:<name>
  https://lichess.org/@/<name>   https://www.chess.com/member/<name>   (or a page under them)
  https://www.chess.com/stats/live/rapid/<name>
  --me             the user's own accounts, listed in data/knowledge/profile.json

Examples:
  fetch_user.py lichess:DrNykterstein chesscom:hikaru
  fetch_user.py --me
  fetch_user.py lichess:MyName chesscom:MyName --set-me    # record these as the user's accounts
  fetch_user.py chesscom:hikaru --raw --no-save            # untouched API responses

Normalized output per user:
  site, username, url, title, status, created, last_seen, country,
  games {total, win, loss, draw},
  ratings {<perf>: {rating, games, provisional, rd, best, best_game, win, loss, draw, last_played}}
  (fields a site doesn't provide are omitted)

Notes:
- status is active, closed or tos-violation. Chess.com also gives the best rating with its
  game, win/loss/draw and last played date; Lichess also gives recent rating progress.
- --set-me also records the accounts as the user's own in data/knowledge/profile.json.
- Refresh the user's profile at the start of a study session if its fetched_at is more than
  a few days old. Also useful to size up an opponent.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from network import FetchError, http_get_json  # noqa: E402
from paths import PLAYERS, PROFILE, check, need  # noqa: E402

# Lichess perfs that are ratings of real games (puzzle is a rating too, kept separately).
LICHESS_GAME_PERFS = ["ultraBullet", "bullet", "blitz", "rapid", "classical", "correspondence",
                      "chess960", "crazyhouse", "antichess", "atomic", "horde", "kingOfTheHill",
                      "racingKings", "threeCheck"]
CHESSCOM_PERFS = {
    "chess_bullet": "bullet", "chess_blitz": "blitz", "chess_rapid": "rapid",
    "chess_daily": "daily", "chess960_daily": "chess960_daily",
}


def iso(ts: float | int | None, ms: bool = False) -> str | None:
    if not ts:
        return None
    return dt.datetime.fromtimestamp(ts / 1000 if ms else ts, tz=dt.timezone.utc).isoformat(timespec="seconds")


def parse_user(raw: str) -> tuple[str, str]:
    s = raw.strip()
    m = re.match(r"^(lichess|li|chesscom|chess\.com|cc):(.+)$", s, re.I)
    if m:
        site = "lichess" if m.group(1).lower() in ("lichess", "li") else "chesscom"
        return site, m.group(2)
    if "://" not in s and ("lichess.org" in s or "chess.com" in s):
        s = "https://" + s
    if "://" in s:
        u = urllib.parse.urlparse(s)
        host = (u.hostname or "").lower()
        parts = [p for p in u.path.split("/") if p]
        if host.endswith("lichess.org") and len(parts) >= 2 and parts[0] == "@":
            return "lichess", parts[1]
        if host.endswith("chess.com") and len(parts) >= 2:
            if parts[0] == "member":
                return "chesscom", parts[1]
            if parts[0] == "stats":  # /stats/live/rapid/<name>/..., /stats/overview/<name>
                name_at = 3 if parts[1] in ("live", "daily") else 2
                return "chesscom", parts[min(name_at, len(parts) - 1)]
            if parts[0] == "players":
                raise FetchError(f"{raw!r} is Chess.com's page about a famous player, not an account: "
                                 "use chesscom:<username>")
    raise FetchError(f"can't tell which site {raw!r} is on: use lichess:<name> or chesscom:<name>")


# --------------------------------------------------------------------------- Lichess

def lichess_user(name: str) -> tuple[dict, dict]:
    raw = http_get_json(f"https://lichess.org/api/user/{urllib.parse.quote(name)}")
    if raw.get("disabled"):
        status = "closed"
    elif raw.get("tosViolation"):
        status = "tos-violation"
    else:
        status = "active"
    count = raw.get("count") or {}
    ratings = {}
    perfs = raw.get("perfs") or {}
    for perf in LICHESS_GAME_PERFS + ["puzzle"]:
        p = perfs.get(perf)
        if not p or not p.get("games"):
            continue
        ratings[perf] = {
            "rating": p.get("rating"),
            "games": p.get("games"),
            "provisional": bool(p.get("prov")),
            "rd": p.get("rd"),
            "progress": p.get("prog"),
        }
    out = {
        "site": "lichess",
        "username": raw.get("username", name),
        "url": raw.get("url") or f"https://lichess.org/@/{name}",
        "title": raw.get("title"),
        "status": status,
        "created": iso(raw.get("createdAt"), ms=True),
        "last_seen": iso(raw.get("seenAt"), ms=True),
        "country": ((raw.get("profile") or {}).get("flag")),
        "games": {k: count.get(k) for k in ("all", "rated", "win", "loss", "draw") if k in count},
        "play_time_hours": round((raw.get("playTime") or {}).get("total", 0) / 3600, 1),
        "ratings": ratings,
    }
    if "all" in out["games"]:
        out["games"]["total"] = out["games"].pop("all")
    return clean(out), raw


# --------------------------------------------------------------------------- Chess.com

def chesscom_user(name: str) -> tuple[dict, dict]:
    base = f"https://api.chess.com/pub/player/{urllib.parse.quote(name.lower())}"
    prof = http_get_json(base)
    stats = http_get_json(base + "/stats")
    ratings = {}
    totals = {"win": 0, "loss": 0, "draw": 0}
    for key, perf in CHESSCOM_PERFS.items():
        s = stats.get(key)
        if not s:
            continue
        rec = s.get("record") or {}
        games = sum(rec.get(k, 0) for k in ("win", "loss", "draw"))
        for k in totals:
            totals[k] += rec.get(k, 0)
        last = s.get("last") or {}
        best = s.get("best") or {}
        ratings[perf] = {
            "rating": last.get("rating"),
            "games": games,
            "rd": last.get("rd"),
            "last_played": iso(last.get("date")),
            "best": best.get("rating"),
            "best_game": best.get("game"),
            "win": rec.get("win"), "loss": rec.get("loss"), "draw": rec.get("draw"),
        }
    tactics = (stats.get("tactics") or {}).get("highest", {}).get("rating")
    if tactics:
        ratings["puzzle"] = {"rating": None, "best": tactics}
    country = (prof.get("country") or "").rstrip("/").rsplit("/", 1)[-1] or None
    out = {
        "site": "chesscom",
        "username": prof.get("url", "").rstrip("/").rsplit("/", 1)[-1] or prof.get("username", name),
        "url": prof.get("url"),
        "title": prof.get("title"),
        "status": "closed" if str(prof.get("status", "")).startswith("closed") else "active",
        "membership": prof.get("status"),
        "league": prof.get("league"),
        "created": iso(prof.get("joined")),
        "last_seen": iso(prof.get("last_online")),
        "country": country,
        "games": {"total": sum(totals.values()), **totals},
        "fide_self_reported": stats.get("fide") or None,
        "ratings": ratings,
    }
    return clean(out), {"profile": prof, "stats": stats}


def clean(obj):
    """Drop None values recursively, so absent fields are simply missing."""
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items() if v is not None}
    return obj


# --------------------------------------------------------------------------- storage

PLAYERS_DIR = str(PLAYERS)
PROFILE_FILE = str(PROFILE)


def player_dir(site: str, username: str, root: str = PLAYERS_DIR) -> str:
    """Folder holding everything about one account: data/players/lichess-myname/ etc."""
    if root == PLAYERS_DIR:
        check()
    return os.path.join(root, f"{site}-{username.lower()}")


def load_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def my_accounts(path: str = PROFILE_FILE) -> dict[str, str]:
    """{site: username} for the user's own accounts."""
    if path == PROFILE_FILE:
        check()
    return {k: v for k, v in (load_json(path, {}).get("accounts") or {}).items() if v}


def save_player(user: dict) -> str:
    path = os.path.join(player_dir(user["site"], user["username"]), "profile.json")
    write_json(path, {**user, "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    return path


def set_me(users: list[dict], path: str = PROFILE_FILE) -> None:
    prof = load_json(path, {})
    accounts = prof.get("accounts") or {}
    for u in users:
        accounts[u["site"]] = u["username"]
    prof["accounts"] = accounts
    prof["updated"] = dt.date.today().isoformat()
    write_json(path, prof)


# --------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Fetch player info from Lichess or Chess.com.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("users", nargs="*", help="lichess:<name>, chesscom:<name>, or a profile URL")
    ap.add_argument("--me", action="store_true", help="fetch the user's own accounts (data/knowledge/profile.json)")
    ap.add_argument("--set-me", action="store_true",
                    help="record these accounts as the user's own in data/knowledge/profile.json")
    ap.add_argument("--no-save", action="store_true", help="don't save to data/players/<site>-<name>/profile.json")
    ap.add_argument("--raw", action="store_true", help="print the raw API responses instead")
    opts = ap.parse_args(argv)

    targets: list[tuple[str, str]] = []
    failures = 0
    if opts.me:
        targets += list(my_accounts().items())
        if not targets:
            print(f"error: no accounts stored in {PROFILE_FILE}", file=sys.stderr)
            failures += 1
    for raw in opts.users:
        try:
            targets.append(parse_user(raw))
        except FetchError as e:
            print(f"error: {e}", file=sys.stderr)
            failures += 1
    if not targets and not failures:
        ap.error("give at least one user, or --me")
    if not opts.no_save or opts.set_me:
        need()

    results, raws = [], []
    for site, name in targets:
        try:
            norm, raw = (lichess_user if site == "lichess" else chesscom_user)(name)
            results.append(norm)
            raws.append(raw)
        except FetchError as e:
            print(f"error: {site}:{name}: {e}", file=sys.stderr)
            failures += 1

    if not opts.no_save:
        for u in results:
            print(f"saved {save_player(u)}", file=sys.stderr)
    if opts.set_me and results:
        set_me(results)
        print(f"updated {PROFILE_FILE}", file=sys.stderr)

    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(raws if opts.raw else results, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
