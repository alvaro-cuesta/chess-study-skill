#!/usr/bin/env python3
"""Get Lichess's own server analysis for Lichess games, then re-download them with evals.

Read first:
- Only the user can request the analysis, with one click on the game's page. This tool gives them the
  page, waits until it's ready and downloads it.
- Only single Lichess games: no studies, broadcasts or Chess.com games (import those into Lichess only
  if the user asks).

Lichess only lets its official apps request a computer analysis through the API:
the endpoint (POST /game/<id>/request-analysis) needs the "web:mobile" scope, which
personal API tokens can't have. So the request has to come from the user, with one
click on the game page ("Request a computer analysis"). This tool does the rest:

  1. checks whether each game already has a server analysis;
  2. for those that don't, prints the game link (and opens it in the browser with
     --open) so the user can request it;
  3. with --wait, polls until the analysis is ready (usually under a minute after
     the click);
  4. re-downloads the analyzed game into data/games/<id>/ (with --save), so that source.pgn
     carries Lichess's [%eval] comments and engine/lichess.json its best moves for each
     mistake (fetch_game.py --help), and prints the per-side summary (accuracy, ACPL,
     inaccuracies, mistakes, blunders).

Examples:
  lichess_analysis.py https://lichess.org/abcd1234                    # status only
  lichess_analysis.py abcd1234 --open --wait --save             # the usual way
  lichess_analysis.py data/games/lichess-game-abcd1234 --open --wait --save
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import webbrowser

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from fetch_game import fetch, lichess_export, my_side, parse_ref, save_into  # noqa: E402
from network import FetchError  # noqa: E402
from paths import GAMES, check, need  # noqa: E402


def status(game_id: str) -> dict:
    raw = lichess_export(game_id, "application/json", evals="true", moves="false", accuracy="true")
    return json.loads(raw)


def analyzed(d: dict) -> bool:
    return bool(d.get("analysis")) or any(
        "analysis" in (d.get("players") or {}).get(c, {}) for c in ("white", "black"))


def summary(d: dict) -> str:
    lines = []
    for c in ("white", "black"):
        p = (d.get("players") or {}).get(c, {})
        a = p.get("analysis") or {}
        name = (p.get("user") or {}).get("name") or ("Stockfish" if "aiLevel" in p else "?")
        acc = f"accuracy {a['accuracy']}%, " if "accuracy" in a else ""
        lines.append(f"  {c.capitalize():5} {name}: {acc}ACPL {a.get('acpl', '?')}, "
                     f"inaccuracies {a.get('inaccuracy', 0)}, mistakes {a.get('mistake', 0)}, "
                     f"blunders {a.get('blunder', 0)}")
    return "\n".join(lines)


def user_side(d: dict) -> str | None:
    """'white' / 'black' if the user (data/knowledge/profile.json) played this game."""
    names = {c: ((d.get("players") or {}).get(c, {}).get("user") or {}).get("name", "")
             for c in ("white", "black")}
    return my_side(f'[White "{names["white"]}"]\n[Black "{names["black"]}"]')


def game_id_from(raw: str) -> str:
    """Accept anything fetch_game understands, plus a data/games/lichess-game-<id> folder."""
    base = os.path.basename(raw.rstrip("/\\"))
    if base.startswith("lichess-game-"):
        return base[len("lichess-game-"):]
    if base.startswith("chesscom-"):
        raise FetchError("Chess.com game: server analysis is only for Lichess games "
                         "(importing into Lichess is a separate step, only on request)")
    ref = parse_ref(raw)
    if ref[0] == "chesscom":
        raise FetchError("Chess.com game: server analysis is only for Lichess games "
                         "(importing into Lichess is a separate step, only on request)")
    if ref[1] != "game":
        raise FetchError("only single Lichess games can get a server analysis "
                         "(not Chess.com games, studies or broadcasts)")
    return ref[2]


def refetch(game_id: str, into: str) -> str:
    class Opts:
        clocks = True
        evals = True
    cid, pgn, url, marks = fetch(("lichess", "game", game_id), Opts())
    return save_into(into, cid, pgn.strip(), f"https://lichess.org/{game_id}", url, marks=marks)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("games", nargs="+", help="Lichess game URLs or ids, or data/games/lichess-game-<id> folders")
    ap.add_argument("--open", action="store_true", help="open unanalyzed games in the browser")
    ap.add_argument("--wait", type=int, nargs="?", const=600, default=0, metavar="SECONDS",
                    help="poll until analyzed (default 600 s when given without a value)")
    ap.add_argument("--save", action="store_true", help="re-download analyzed games into data/games/<id>/")
    ap.add_argument("--into", metavar="DIR", help="the same, into DIR/<id>/ instead")
    opts = ap.parse_args(argv)
    check()  # it needs the user's accounts, for the side they played
    if opts.save and not opts.into:
        need()
        opts.into = str(GAMES)
    sys.stdout.reconfigure(encoding="utf-8")

    pending: dict[str, dict] = {}
    failures = 0
    for raw in opts.games:
        try:
            gid = game_id_from(raw)
            d = status(gid)
            saved = refetch(gid, opts.into) if opts.into and analyzed(d) else None
        except FetchError as e:
            print(f"error: {raw}: {e}", file=sys.stderr)
            failures += 1
            continue
        if d.get("status") in ("created", "started"):
            print(f"{gid}: still in progress; analysis is only possible once it's over")
            failures += 1
        elif analyzed(d):
            print(f"{gid}: has server analysis\n{summary(d)}")
            if saved:
                print(f"  saved {saved}")
        else:
            pending[gid] = d

    if pending:
        print("\nNo server analysis yet. On each game page, open the 'Computer analysis' tab and "
              "click 'Request a computer analysis' (you must be logged in to Lichess):")
        for gid in pending:
            # Open from the user's side when it's their game.
            url = f"https://lichess.org/{gid}" + ("/black" if user_side(pending[gid]) == "black" else "")
            print(f"  {url}")
            if opts.open:
                webbrowser.open(url)

    if pending and opts.wait:
        deadline = time.time() + opts.wait
        print(f"\nWaiting up to {opts.wait} s for the analysis...", file=sys.stderr)
        while pending and time.time() < deadline:
            time.sleep(15)
            for gid in list(pending):
                try:
                    d = status(gid)
                    if not analyzed(d):
                        continue
                    saved = refetch(gid, opts.into) if opts.into else None
                except FetchError as e:  # try again at the next poll
                    print(f"  {gid}: {e}", file=sys.stderr)
                    continue
                print(f"{gid}: analysis ready\n{summary(d)}")
                if saved:
                    print(f"  saved {saved}")
                del pending[gid]
        for gid in pending:
            print(f"{gid}: still no analysis after {opts.wait} s (was it requested?)")
    timed_out = bool(pending and opts.wait)
    return 1 if (failures or timed_out) else 0


if __name__ == "__main__":
    sys.exit(main())
