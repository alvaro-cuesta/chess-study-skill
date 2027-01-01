#!/usr/bin/env python3
"""Download chess games as PGN from Lichess or Chess.com.

Read first:
- --save puts a game in its own folder in data/games/, where the other tools and later sessions look
  for it. Without it, the PGN is only printed.
- For an analyzed Lichess game, --save also writes engine/lichess.json: Lichess's best move for each
  mistake. It's only one move per mistake, from a short search: check with an engine whether others
  hold, before you build on it.

Accepts game URLs, bare game ids, or prefixed ids, and prints PGN to stdout
(or writes it to a file with --out). Standard library only.

Examples:
  fetch_game.py https://lichess.org/abcd1234
  fetch_game.py https://lichess.org/abcd1234abcd/black#23
  fetch_game.py https://lichess.org/study/AbCdEfGh/IjKlMnOp
  fetch_game.py https://www.chess.com/game/live/12345678901
  fetch_game.py https://www.chess.com/game/daily/123456789
  fetch_game.py abcd1234 12345678901          # bare ids: alnum -> Lichess, digits -> Chess.com
  fetch_game.py lichess:abcd1234 chesscom:daily:123456789
  fetch_game.py URL1 URL2 --out games.pgn
  fetch_game.py URL --save                   # -> data/games/<id>/source.pgn + meta.json, prints the folder

Canonical ids (used as folder names with --save):
  lichess-game-<id>                     lichess-study-<study>[-<chapter>]
  lichess-broadcast-<round>[-<game>]    chesscom-live-<id>   chesscom-daily-<id>

Accepted inputs:
  Lichess game URL, any form (8- or 12-character id, /black, #ply, /embed/, /game/export/)
  Lichess study, or one chapter         https://lichess.org/study/1wzY0YmD/oOEEUJjV
  Lichess broadcast round or game       https://lichess.org/broadcast/<tour>/<round>/<roundId>/<gameId>
  Chess.com live or daily URL (/game/live/, /game/daily/, /game/<id>, /analysis/game/...)
  bare id: letters and digits means Lichess, digits only means a Chess.com live game
  explicit prefix: lichess:abcd1234, chesscom:123, chesscom:daily:123

Notes:
- With --save or --into DIR, the folder path of each input is printed on stdout, one per line.
  Without it, the PGN goes to stdout, or to a file with -o; several inputs are joined into
  one multi-game PGN.
- Lichess games include clocks ([%clk]), evals ([%eval], when the game was analyzed) and an
  Opening tag. A study export includes every chapter, with comments and variations.
- For an analyzed Lichess game, they also write engine/lichess.json: the moves that Lichess
  marked as inaccuracies, mistakes and blunders, each with its evals, Lichess's best move and a
  line. They answer "what should I have played?" there without a local engine.
  They aren't in source.pgn, so that the live board doesn't show the user the answers.
- Unlisted and private studies need a Lichess token with the study:read scope: either
  lichess_login.py --private-studies, or one that the user creates, in $LICHESS_TOKEN or
  the token that lichess_login.py saves. Public ones don't need any.
- Chess.com has no public "game by id" endpoint: the script reads the players and date from
  the site, then finds the PGN in either player's monthly archive. That needs at least one
  player's account to still be open, and the game to be finished.
- Chess.com event pages (/events/...) can't be downloaded: the error says how to find the same
  game in Lichess's broadcasts.
- Errors go to stderr, one line per failed input; the exit code is 1 if any failed, but the
  games that did download are still written.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from network import FetchError, http_get, http_get_json, lichess_token  # noqa: E402
from paths import GAMES, PROFILE, check, need  # noqa: E402

# --------------------------------------------------------------------------- input parsing

# A parsed reference is (site, kind, ids...):
#   ("lichess", "game", game_id)
#   ("lichess", "study"|"broadcast", study_or_round_id, chapter_or_game_id_or_None)
#   ("chesscom", "live"|"daily"|"any", game_id)

LICHESS_ID = re.compile(r"^[A-Za-z0-9]{8}(?:[A-Za-z0-9]{4})?$")
# Lichess pages whose name could be a game id.
LICHESS_PAGES = {"analysis", "training", "practice", "insights", "streamer", "forecast"}


def parse_ref(raw: str) -> tuple:
    s = raw.strip().strip("<>\"'")

    # Explicit prefixes: lichess:ID, chesscom:ID, chesscom:daily:ID, chesscom:live:ID
    m = re.match(r"^(lichess|li|chesscom|chess\.com|cc):(?:(live|daily):)?(.+)$", s, re.I)
    if m:
        site, kind, ident = m.group(1).lower(), (m.group(2) or "").lower(), m.group(3)
        if site in ("lichess", "li"):
            if not LICHESS_ID.match(ident):
                raise FetchError(f"not a Lichess game id: {ident!r}")
            return ("lichess", "game", ident[:8])
        if not ident.isdigit():
            raise FetchError(f"not a Chess.com game id: {ident!r}")
        return ("chesscom", kind or "any", ident)

    if "://" not in s and ("lichess.org" in s or "chess.com" in s):
        s = "https://" + s

    if "://" in s:
        u = urllib.parse.urlparse(s)
        host = (u.hostname or "").lower()
        parts = [p for p in u.path.split("/") if p]
        if host.endswith("lichess.org"):
            return parse_lichess_path(parts, raw)
        if host.endswith("chess.com"):
            return parse_chesscom_path(parts, raw)
        raise FetchError(f"unsupported site: {host or raw!r}")

    # Bare ids.
    if s.isdigit():
        return ("chesscom", "any", s)
    if LICHESS_ID.match(s):
        return ("lichess", "game", s[:8])
    raise FetchError(f"could not recognize {raw!r} as a Lichess or Chess.com game")


def parse_lichess_path(parts: list[str], raw: str) -> tuple:
    if not parts:
        raise FetchError(f"no game in Lichess URL: {raw}")
    # /study/{studyId}[/{chapterId}]
    if parts[0] == "study" and len(parts) >= 2:
        return ("lichess", "study", parts[1], parts[2] if len(parts) >= 3 else None)
    # /broadcast/{tourSlug}/{roundSlug}/{roundId}[/{gameId}]  (rounds are studies)
    if parts[0] == "broadcast" and len(parts) >= 4:
        return ("lichess", "broadcast", parts[3], parts[4] if len(parts) >= 5 else None)
    # /game/export/{id}, /game/{id}, /embed/game/{id}, /embed/{id}, /{id}[/white|/black]
    for prefix in (["game", "export"], ["game"], ["embed", "game"], ["embed"], ["api", "game"], []):
        n = len(prefix)
        if parts[:n] == prefix and len(parts) > n:
            cand = parts[n].removesuffix(".pgn")
            if LICHESS_ID.match(cand) and cand not in LICHESS_PAGES:
                return ("lichess", "game", cand[:8])
    hint = "; for a position on the analysis board, use its FEN" if parts[0] == "analysis" else "; for a puzzle, use puzzles.py" if parts[0] == "training" else ""
    raise FetchError(f"no game id found in Lichess URL: {raw}{hint}")


def parse_chesscom_path(parts: list[str], raw: str) -> tuple:
    # Known shapes (with optional leading "analysis"):
    #   /game/live/{id}  /live/game/{id}  /game/daily/{id}  /daily/game/{id}
    #   /game/{id}       /live#g={id}     /analysis/game/live/{id}
    p = [x.lower() for x in parts]
    if p and p[0] == "analysis":
        p = p[1:]
    kind = "any"
    if "daily" in p:
        kind = "daily"
    elif "live" in p:
        kind = "live"
    if p and p[0] == "events":
        raise FetchError("Chess.com event pages can't be downloaded; Lichess broadcasts most big events, so look "
                         "for the same game there: https://lichess.org/api/broadcast/search?q=<event> gives the "
                         "tournament's id, /api/broadcast/<tournament id> its rounds, /api/broadcast/-/-/<round id> "
                         "the games; then fetch https://lichess.org/broadcast/-/-/<round id>/<game id>")
    # Only right after one of these words: other pages have numbers that aren't game ids.
    ident = next((x for before, x in zip(p, p[1:]) if before in ("game", "live", "daily") and x.isdigit()), None)
    if ident is None:
        m = re.search(r"[#&?]g=(\d+)", raw)
        ident = m.group(1) if m else None
    if ident is None:
        raise FetchError(f"no game id found in Chess.com URL: {raw}")
    return ("chesscom", kind, ident)


# --------------------------------------------------------------------------- Lichess

def lichess_export(game_id: str, accept: str, **params: str) -> str:
    # Lichess's cache keeps each URL's answer for a day, and ignores "Cache-Control: no-cache".
    # Without a different URL each time, a game analyzed since the last download comes back
    # without its analysis.
    q = urllib.parse.urlencode({**params, "_": uuid.uuid4().hex})
    return http_get(f"https://lichess.org/game/export/{game_id}?{q}", accept=accept)


def fetch_lichess_game(game_id: str, opts) -> tuple[str, list[dict]]:
    """The PGN, and the moves that Lichess marked in its analysis."""
    game = json.loads(lichess_export(game_id, "application/json", pgnInJson="true", clocks=str(opts.clocks).lower(),
                                     evals=str(opts.evals).lower(), opening="true", literate="false"))
    pgn = say_abandoned(game["pgn"]) if game.get("status") == "timeout" else game["pgn"]
    return pgn, lichess_marks(game)


def lichess_marks(game: dict) -> list[dict]:
    """Lichess's judgments, with its best moves. The PGN has them only as text and side lines."""
    fen = (game.get("initialFen") or "").split()
    first = 2 * (int(fen[5]) - 1) + (fen[1] == "b") if len(fen) == 6 else 0
    sans = (game.get("moves") or "").split()

    def shown(a: dict | None) -> str | None:  # from White's side
        if a is None:
            return None
        return f"#{a['mate']}" if "mate" in a else f"{a['eval'] / 100:+.2f}" if "eval" in a else None

    marks, before = [], None
    for i, (a, san) in enumerate(zip(game.get("analysis") or [], sans)):
        if a.get("judgment"):
            n = first + i
            marks.append({"at": f"{n // 2 + 1}{'b' if n % 2 else 'w'}", "move": san,
                          "judgment": a["judgment"]["name"].lower(), "eval_before": shown(before),
                          "eval_after": shown(a), "best": (a.get("variation") or "").split(" ")[0] or a.get("best"),
                          "line": a.get("variation")})
        before = a
    return marks


def say_abandoned(pgn: str) -> str:
    """For a Lichess game that a player left: its PGN says "Time forfeit", as when the time runs out."""
    return pgn.replace('[Termination "Time forfeit"]', '[Termination "Abandoned"]', 1)


def fetch_lichess_study(study_id: str, chapter_id: str | None, opts) -> str:
    q = urllib.parse.urlencode({
        "clocks": str(opts.clocks).lower(),
        "comments": "true",
        "variations": "true",
    })
    path = f"{study_id}/{chapter_id}" if chapter_id else study_id
    # Also for broadcasts, whose rounds are studies: unlike /api/broadcast/round/<id>.pgn, it has
    # one-game downloads and the comments of Lichess's analysis.
    url, accept = f"https://lichess.org/api/study/{path}.pgn?{q}", "application/x-chess-pgn"
    try:
        return http_get(url, accept=accept)
    except FetchError as e:
        if not re.search(r"\(40[14]\)|HTTP 403 for", str(e)):
            raise
        # Only now the token: Lichess refuses one without study:read, even for a public study.
        if token := lichess_token():
            try:
                return http_get(url, accept=accept, token=token)
            except FetchError:
                pass
        raise FetchError(f"{e}; if it is an unlisted or private study, it needs a Lichess token with "
                         "the study:read scope: from lichess_login.py --private-studies, or created by the user, in "
                         "$LICHESS_TOKEN or saved by lichess_login.py") from None


# --------------------------------------------------------------------------- Chess.com
#
# Chess.com's public API has no "game by id" endpoint. We look the game up on the
# website's callback endpoint (gives players + end time), then pull the PGN from
# the player's monthly archive on the public API and match it by id.

def chesscom_callback(kind: str, game_id: str) -> tuple[str, dict]:
    kinds = [kind] if kind != "any" else ["live", "daily"]
    last: Exception | None = None
    for k in kinds:
        try:
            return k, http_get_json(f"https://www.chess.com/callback/{k}/game/{game_id}")
        except FetchError as e:
            last = e
    raise FetchError(f"Chess.com game {game_id} not found ({last})")


def month_candidates(game: dict) -> list[tuple[int, int]]:
    months: list[tuple[int, int]] = []

    def add(d: dt.date):
        ym = (d.year, d.month)
        if ym not in months:
            months.append(ym)

    end = game.get("endTime")
    if end:
        d = dt.datetime.fromtimestamp(int(end), tz=dt.timezone.utc).date()
        add(d)
    date_hdr = (game.get("pgnHeaders") or {}).get("Date", "")
    m = re.match(r"(\d{4})\.(\d{2})\.(\d{2})", date_hdr)
    if m:
        d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        add(d)
        # Daily games can end months after they start: walk forward a bit.
        for _ in range(3):
            d = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
            add(d)
    if not months:
        add(dt.datetime.now(dt.timezone.utc).date())
    return months


def fetch_chesscom_game(kind: str, game_id: str, opts) -> tuple[str, str]:
    """Returns (kind, pgn), where kind is the resolved "live" or "daily"."""
    real_kind, data = chesscom_callback(kind, game_id)
    game = data.get("game") or {}
    if not game.get("isFinished", True):
        raise FetchError(f"Chess.com game {game_id} is still in progress; "
                         "archives only contain finished games")
    headers = game.get("pgnHeaders") or {}
    players = [headers.get("White"), headers.get("Black")]
    players = [p for p in players if p]
    if not players:
        top = ((data.get("players") or {}).get("top") or {}).get("username")
        bottom = ((data.get("players") or {}).get("bottom") or {}).get("username")
        players = [p for p in (top, bottom) if p]
    if not players:
        raise FetchError(f"could not determine players for Chess.com game {game_id}")

    suffix = f"/{game_id}"
    errors = []
    for user in players:
        for year, month in month_candidates(game):
            url = f"https://api.chess.com/pub/player/{user.lower()}/games/{year}/{month:02d}"
            try:
                archive = http_get_json(url)
            except FetchError as e:
                errors.append(str(e))
                continue
            for g in archive.get("games", []):
                if (g.get("url") or "").rstrip("/").endswith(suffix) and g.get("pgn"):
                    return real_kind, g["pgn"]
    detail = "; ".join(errors[-2:]) if errors else "no archive contained it"
    raise FetchError(f"Chess.com {real_kind} game {game_id} ({' vs '.join(players)}) "
                     f"not found in player archives ({detail})")


# --------------------------------------------------------------------------- main

def fetch(ref: tuple, opts) -> tuple[str, str, str, list[dict]]:
    """Returns (canonical id, pgn, canonical url, the moves that Lichess marked)."""
    site, kind = ref[0], ref[1]
    if site == "lichess" and kind == "game":
        gid = ref[2]
        pgn, marks = fetch_lichess_game(gid, opts)
        return f"lichess-game-{gid}", pgn, f"https://lichess.org/{gid}", marks
    if site == "lichess" and kind in ("study", "broadcast"):
        sid, chapter = ref[2], ref[3]
        cid = f"lichess-{kind}-{sid}" + (f"-{chapter}" if chapter else "")
        base = "https://lichess.org/" + ("study/" if kind == "study" else "broadcast/-/-/")
        url = base + sid + (f"/{chapter}" if chapter else "")
        return cid, fetch_lichess_study(sid, chapter, opts), url, []
    if site == "chesscom":
        real_kind, pgn = fetch_chesscom_game(kind, ref[2], opts)
        return (f"chesscom-{real_kind}-{ref[2]}", pgn,
                f"https://www.chess.com/game/{real_kind}/{ref[2]}", [])
    raise FetchError(f"unsupported reference {ref}")


def orientation_hint(raw: str) -> str | None:
    """'black' if a Lichess URL asked for Black's view (/black), else None."""
    path = urllib.parse.urlparse(raw if "://" in raw else "https://" + raw).path.rstrip("/")
    return "black" if path.endswith("/black") else None


def my_side(pgn: str) -> str | None:
    """'white' / 'black' if exactly one player is one of the user's accounts."""
    check()
    try:
        with open(PROFILE, encoding="utf-8") as f:
            names = {n.lower() for n in (json.load(f).get("accounts") or {}).values() if n}
    except (OSError, ValueError):
        return None
    w = re.search(r'^\[White "([^"]*)"\]', pgn, re.M)
    b = re.search(r'^\[Black "([^"]*)"\]', pgn, re.M)
    is_w = bool(w and w.group(1).lower() in names)
    is_b = bool(b and b.group(1).lower() in names)
    if is_w != is_b:
        return "white" if is_w else "black"
    return None


def save_into(root: str, cid: str, pgn: str, raw: str, url: str,
              orientation: str | None = None, marks: list[dict] | None = None) -> str:
    """Write <root>/<cid>/source.pgn and meta.json, and engine/lichess.json if there are `marks`.

    Board orientation, in order: the caller's, a /black link, the user's side in the
    game (from data/knowledge/profile.json). render_board.py uses it.
    """
    folder = os.path.join(root, cid)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "source.pgn"), "w", encoding="utf-8", newline="\n") as f:
        f.write(pgn + "\n")
    if marks:
        os.makedirs(os.path.join(folder, "engine"), exist_ok=True)
        with open(os.path.join(folder, "engine", "lichess.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write("[\n" + ",\n".join(json.dumps(m, ensure_ascii=False) for m in marks) + "\n]\n")
    meta_path = os.path.join(folder, "meta.json")
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
    inputs = meta.get("inputs", [])
    if raw not in inputs:
        inputs.append(raw)
    meta.update({
        "id": cid,
        "url": url,
        "inputs": inputs,
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        # Lichess games carry [%eval] only once Lichess has analyzed them (lichess_analysis.py).
        "has_evals": "[%eval" in pgn,
    })
    orientation = orientation or orientation_hint(raw) or my_side(pgn)
    if orientation:
        meta["orientation"] = orientation
    with open(meta_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")
    return folder


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("games", nargs="+", help="game URL, id, or prefixed id (lichess:ID, chesscom:ID)")
    ap.add_argument("-o", "--out", help="write PGN to this file instead of stdout")
    ap.add_argument("--save", action="store_true",
                    help="save each input to data/games/<id>/source.pgn (+ meta.json) and print the folders")
    ap.add_argument("--into", metavar="DIR", help="the same, in DIR/<id>/ instead")
    ap.add_argument("--no-clocks", dest="clocks", action="store_false",
                    help="omit clock comments (Lichess only; Chess.com PGNs always include them)")
    ap.add_argument("--no-evals", dest="evals", action="store_false",
                    help="omit engine eval comments (Lichess only)")
    opts = ap.parse_args(argv)
    if opts.save and not opts.into:
        need()
        opts.into = str(GAMES)
    elif opts.into:
        check()  # it needs the user's accounts, for the side they played

    sys.stdout.reconfigure(encoding="utf-8")
    pgns: list[str] = []
    failures = 0
    for raw in opts.games:
        try:
            ref = parse_ref(raw)
            cid, pgn, url, marks = fetch(ref, opts)
            pgn = pgn.strip()
            pgns.append(pgn)
            if opts.into:
                print(save_into(opts.into, cid, pgn, raw.strip(), url, marks=marks))
        except FetchError as e:
            failures += 1
            print(f"error: {raw}: {e}", file=sys.stderr)

    if pgns and (opts.out or not opts.into):
        text = "\n\n".join(pgns) + "\n"
        if opts.out:
            with open(opts.out, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print(f"wrote {len(pgns)} PGN document(s) to {opts.out}", file=sys.stderr)
        else:
            sys.stdout.write(text)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
