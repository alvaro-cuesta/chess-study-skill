#!/usr/bin/env python3
"""Fetch player info (ratings, game counts, account details) from Lichess or Chess.com.

Prints one normalised JSON object per user, as a JSON list. Standard library only.

Users can be given as:
  lichess:<name>   chesscom:<name>
  https://lichess.org/@/<name>   https://www.chess.com/member/<name>
  --me             the accounts stored in knowledge/profile.json

Examples:
  fetch_user.py lichess:DrNykterstein chesscom:hikaru
  fetch_user.py --me
  fetch_user.py lichess:MyName chesscom:MyName --update-profile  # also save to knowledge/profile.json
  fetch_user.py chesscom:hikaru --raw                            # untouched API responses

Normalised output per user:
  site, username, url, title, status, created, last_seen, country,
  games {total, win, loss, draw},
  ratings {<perf>: {rating, games, provisional, rd, best, best_game, win, loss, draw, last_played}}
  (fields a site doesn't provide are omitted)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_game import FetchError, http_get_json  # noqa: E402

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
        if host.endswith("chess.com") and len(parts) >= 2 and parts[0] in ("member", "players", "stats"):
            return "chesscom", parts[-1]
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


# --------------------------------------------------------------------------- profile

def load_profile(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"accounts": {}, "ratings": {}}


def update_profile(path: str, users: list[dict]) -> None:
    prof = load_profile(path)
    prof.setdefault("accounts", {})
    prof.setdefault("ratings", {})
    for u in users:
        site = u["site"]
        prof["accounts"][site] = u["username"]
        # Replace this site's ratings wholesale so stale perfs don't linger.
        prof["ratings"] = {k: v for k, v in prof["ratings"].items() if not k.startswith(site + "-")}
        for perf, r in u.get("ratings", {}).items():
            if r.get("rating") is None:
                continue
            entry = {"rating": r["rating"], "games": r.get("games")}
            if r.get("provisional"):
                entry["provisional"] = True
            prof["ratings"][f"{site}-{perf}"] = clean(entry)
    prof["updated"] = dt.date.today().isoformat()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(prof, f, indent=2)
        f.write("\n")


# --------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Fetch player info from Lichess or Chess.com.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    ap.add_argument("users", nargs="*", help="lichess:<name>, chesscom:<name>, or a profile URL")
    ap.add_argument("--me", action="store_true", help="fetch the accounts in the profile file")
    ap.add_argument("--profile", default=os.path.join("knowledge", "profile.json"),
                    help="profile file (default: knowledge/profile.json)")
    ap.add_argument("--update-profile", action="store_true",
                    help="store these accounts and their ratings in the profile file")
    ap.add_argument("--raw", action="store_true", help="print the raw API responses instead")
    opts = ap.parse_args(argv)

    targets: list[tuple[str, str]] = []
    failures = 0
    if opts.me:
        accounts = load_profile(opts.profile).get("accounts") or {}
        targets += [(site, name) for site, name in accounts.items() if name]
        if not targets:
            print(f"error: no accounts stored in {opts.profile}", file=sys.stderr)
            failures += 1
    for raw in opts.users:
        try:
            targets.append(parse_user(raw))
        except FetchError as e:
            print(f"error: {e}", file=sys.stderr)
            failures += 1
    if not targets and not failures:
        ap.error("give at least one user, or --me")

    results, raws = [], []
    for site, name in targets:
        try:
            norm, raw = (lichess_user if site == "lichess" else chesscom_user)(name)
            results.append(norm)
            raws.append(raw)
        except FetchError as e:
            print(f"error: {site}:{name}: {e}", file=sys.stderr)
            failures += 1

    if opts.update_profile and results:
        update_profile(opts.profile, results)
        print(f"updated {opts.profile}", file=sys.stderr)

    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(raws if opts.raw else results, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
