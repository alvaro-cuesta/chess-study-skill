#!/usr/bin/env python3
"""Opening explorer: what masters (or Lichess players) play in a position, and where a game left theory.

Read first:
- If there is no token for the lichess database, tell the user how to get one instead of skipping it:
  they can log in with lichess_login.py or give you a token of their own. masters needs none.
- A rating in --ratings is a group that runs up to the next one: 1400 alone is 1400-1599. They are Lichess's:
  for a Chess.com rating, convert_rating.py --to lichess-blitz (or the speed that you ask about) first. The same person
  can be in another group at each speed. If their rating is near the edge of a group, take the next one too.

Databases:
  masters  games of 2200+ players (works without a token). Not only over the board: it has correspondence
           games too (ICCF), where engines are allowed. In a sharp line they can be nearly all the recent
           ones, and then its draws say little about a game over the board. The Site in the PGN tells:
           https://explorer.lichess.org/masters/pgn/<id>
  lichess  all rated Lichess games, filterable by rating and speed
           (needs a Lichess token: see lichess_login.py)

Examples:
  explorer.py --fen "<FEN>"
  explorer.py data/games/<id>/source.pgn --at 6b                     # position after 6... b5
  explorer.py data/games/<id>/source.pgn --deviation                 # where did the game leave the book?
  explorer.py --fen "<FEN>" --line "d4 d5 Bf4" --since 2024           # what is played lately
  explorer.py game.pgn --deviation --db lichess --ratings 1400,1600 --speeds blitz,rapid   # 1400-1799

Rating groups (--ratings): 0, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500. Any other number is refused: Lichess would quietly
use the group below it.

Notes:
- Lists the moves played with game counts, results and average rating, the opening name, and
  notable games with Lichess links.
- masters can be some months behind: for the latest tournament games, see "broadcasts" in game_databases.py.
- --deviation walks the game until the played move is out of book, and shows the last book
  move and the popular alternatives at that point.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import (ChessError, add_position_args, load_game, move_label, resolve_position,  # noqa: E402
                      selector)
from network import FetchError, http_get_json, lichess_token  # noqa: E402

import chess  # noqa: E402

BASE = "https://explorer.lichess.org"


RATING_GROUPS = ("0", "1000", "1200", "1400", "1600", "1800", "2000", "2200", "2500")
ALL_MOVES = 100  # more than a position has in practice: --deviation must not miss a rare move


def query(board: chess.Board, opts, moves: int | None = None) -> dict:
    # With the moves, not only the position: without them Lichess names the opening only in the
    # positions that have a name of their own.
    params = {"fen": board.root().fen(), "play": ",".join(m.uci() for m in board.move_stack),
              "moves": moves or opts.moves, "topGames": opts.top_games}
    for name, date in (("since", opts.since), ("until", opts.until)):
        if date:
            if not re.fullmatch(r"\d{4}(-(0[1-9]|1[0-2]))?", date):
                raise ChessError(f"--{name} takes a year or a month, 2024 or 2024-06, not {date}")
            params[name] = date
    # A year is all of it, so 2024-06 to 2024 is June to December
    if opts.since and opts.until and (opts.since + "-01")[:7] > (opts.until + "-12")[:7]:
        raise ChessError(f"--since {opts.since} is later than --until {opts.until}")
    token = lichess_token()  # Lichess's docs ask for one for masters too, but it answers without
    if opts.db == "lichess":
        if not token:
            raise ChessError("the Lichess database needs a Lichess token, and the user can choose how to get it: "
                             "log in with lichess_login.py, or create one at "
                             "https://lichess.org/account/oauth/token (no scopes needed) and put it in "
                             "$LICHESS_TOKEN or saved by lichess_login.py")
        if opts.ratings:
            wrong = [r for r in opts.ratings.split(",") if r.strip() not in RATING_GROUPS]
            if wrong:
                raise ChessError(f"not a rating group: {', '.join(wrong)} (they are {', '.join(RATING_GROUPS)})")
            params["ratings"] = opts.ratings
        if opts.speeds:
            params["speeds"] = opts.speeds
        params["recentGames"] = 0
    url = f"{BASE}/{opts.db}?{urllib.parse.urlencode(params)}"
    return http_get_json(url, token=token)


def total(d: dict) -> int:
    return d.get("white", 0) + d.get("draws", 0) + d.get("black", 0)


def pct(d: dict) -> str:
    n = total(d) or 1
    return (f"White {100 * d.get('white', 0) / n:.0f}% / draw {100 * d.get('draws', 0) / n:.0f}% / "
            f"Black {100 * d.get('black', 0) / n:.0f}%")


def database(opts) -> str:
    return (f"{opts.db.capitalize()} database" + (f" since {opts.since}" if opts.since else "")
            + (f" until {opts.until}" if opts.until else ""))


def print_position(board: chess.Board, d: dict, opts) -> None:
    op = d.get("opening") or {}
    print(f"FEN: {board.fen()}")
    if op:
        print(f"Opening: {op.get('eco', '')} {op.get('name', '')}".rstrip())
    print(f"{database(opts)}: {total(d):,} games, {pct(d)}")
    moves = d.get("moves", [])
    if not moves:
        print("No games from this position.")
        return
    print("\nMoves:")
    for m in moves:
        avg = f", avg rating {m['averageRating']}" if m.get("averageRating") else ""
        print(f"  {m['san']:7} {total(m):>9,} games  {pct(m)}{avg}")
    games = d.get("topGames") or []
    if games:
        print("\nTop games:")
        for g in games:
            w, b = g.get("white", {}), g.get("black", {})
            print(f"  {w.get('name')} ({w.get('rating')}) - {b.get('name')} ({b.get('rating')}), "
                  f"{g.get('year', '')}, {g.get('winner') or 'draw'} won  https://lichess.org/{g['id']}"
                  .replace("draw won", "draw"))


def deviation(game, opts) -> None:
    """Walk the main line until the played move is rare or absent in the database."""
    node = game
    last_book = None
    for _ in range(opts.max_plies):
        nxt = node.next()
        if nxt is None:
            print("The whole game is in the database." if last_book else "The game has no moves.")
            return
        board = node.board()
        d = query(board, opts, ALL_MOVES)
        # The explorer writes castling as king takes rook (e8a8); parse_uci turns it into e8c8.
        played = next((m for m in d.get("moves", []) if board.parse_uci(m["uci"]) == nxt.move), None)
        n_played = total(played) if played else 0
        unlisted = 0 if played else total(d) - sum(total(m) for m in d.get("moves", []))
        if n_played < opts.min_games:
            label = move_label(board, nxt.move)
            op = (d.get("opening") or {})
            print(f"{database(opts)}, threshold {opts.min_games} game(s).")
            if last_book:
                print(f"Last book move: {last_book}")
            if op:
                print(f"Opening at that point: {op.get('eco', '')} {op.get('name', '')}")
            print(f"Left the book with {label} [{selector(nxt)}]: "
                  f"{n_played} game(s) in {total(d):,} from this position."
                  + (f" The database left {unlisted:,} game(s) here without naming the move, so it "
                     "may be among them." if unlisted > 0 else ""))
            print("Later moves aren't checked: the game can come back to known positions by transposition.")
            print()
            d["moves"] = d.get("moves", [])[:opts.moves]
            print_position(board, d, opts)
            return
        last_book = f"{move_label(board, nxt.move)} [{selector(nxt)}] ({n_played:,} games, {pct(played)})"
        node = nxt
        time.sleep(0.3)  # be gentle with the explorer
    print(f"Still in the book after {opts.max_plies} plies. Last book move: {last_book}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    add_position_args(ap, default_at="start")
    ap.add_argument("--db", choices=["masters", "lichess"], default="masters")
    ap.add_argument("--ratings", help="lichess db: rating groups, each up to the next (1400 = 1400-1599)")
    ap.add_argument("--speeds", help="lichess db: e.g. blitz,rapid,classical")
    ap.add_argument("--since", metavar="YEAR", help="only games from this year on, or from a month (2024-06)")
    ap.add_argument("--until", metavar="YEAR", help="only games up to the end of this year, or of a month")
    ap.add_argument("--moves", type=int, default=10, help="moves to list (default 10)")
    ap.add_argument("--top-games", type=int, default=4, help="example games to list (default 4)")
    ap.add_argument("--deviation", action="store_true", help="find where the PGN's game left the book")
    ap.add_argument("--min-games", type=int, default=1,
                    help="with --deviation: a move played fewer times than this is out of book")
    ap.add_argument("--max-plies", type=int, default=40, help="with --deviation: stop after this many plies")
    ap.add_argument("--json", action="store_true", help="print the raw explorer answer")
    opts = ap.parse_args(argv)

    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if opts.deviation:
            if not opts.pgn:
                raise ChessError("--deviation needs a PGN")
            deviation(load_game(opts.pgn, opts.game), opts)
            return 0
        board, _, _ = resolve_position(opts)
        d = query(board, opts)
    except (ChessError, FetchError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if opts.json:
        print(json.dumps(d, indent=2, ensure_ascii=False))
    else:
        print_position(board, d, opts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
