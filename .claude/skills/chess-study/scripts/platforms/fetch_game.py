#!/usr/bin/env python3
"""Download chess games as PGN from Lichess or Chess.com.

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
  fetch_game.py URL --into data/games        # -> data/games/<id>/source.pgn + meta.json, prints the folder

Canonical ids (used as folder names with --into):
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
- With --into DIR, the folder path of each input is printed on stdout, one per line.
  Without it, the PGN goes to stdout, or to a file with -o; several inputs are joined into
  one multi-game PGN.
- Lichess games include clocks ([%clk]), evals ([%eval], when the game was analyzed) and an
  Opening tag. A study export includes every chapter, with comments and variations.
- Unlisted and private studies need a Lichess token with the study:read scope: either
  lichess_login.py --private-studies, or one that the user creates, in $LICHESS_TOKEN or
  .cache/secrets/lichess_token. Public ones don't need any.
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
import http.client
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from paths import PROFILE, TOKEN  # noqa: E402

# Note: chess.com 403s user agents mentioning "python-urllib".
USER_AGENT = "chess-study-skill/0.1"
TIMEOUT = 30

# What a connection can raise once it is open: urllib only turns errors into URLError while
# connecting, so a timeout or a drop while reading arrives as a plain OSError or HTTPException.
DROPPED = (OSError, http.client.HTTPException)


class FetchError(Exception):
    pass


def dropped(url: str, e: Exception) -> str:
    """Message for a DROPPED error: the site was reached, so it isn't a blocked domain."""
    return f"connection lost while downloading {url} ({e or type(e).__name__}); try again"


# --------------------------------------------------------------------------- HTTP

def lichess_token() -> str | None:
    """Lichess API token from $LICHESS_TOKEN or .cache/secrets/lichess_token, if any."""
    tok = os.environ.get("LICHESS_TOKEN")
    if tok:
        return tok.strip()
    try:
        with open(TOKEN, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def blocked_hint(url: str) -> str:
    """Advice for network failures that may come from a sandbox's domain allowlist."""
    host = urllib.parse.urlparse(url).hostname or url
    return (f"; if this runs in a sandbox with a network allowlist (e.g. Claude's code "
            f"execution), {host} may need to be allowed: run check_network.py to see every "
            f"domain the skill needs")


def proxy_denied(e: urllib.error.HTTPError) -> bool:
    """True if a 403 came from an egress proxy rather than the site itself."""
    if e.code != 403:
        return False
    if any(h.lower().startswith("x-deny") for h in (e.headers or {}).keys()):
        return True
    try:
        body = e.read(2000).decode("utf-8", "replace").lower()
    except Exception:
        return False
    return any(w in body for w in ("allowlist", "not allowed", "host_not_allowed", "egress", "proxy"))


def _fallback_ca_bundles() -> list[str]:
    """CA bundles to try when the system store can't verify a server.

    Python on Windows only sees root certificates already in the Windows store,
    which fetches missing roots lazily, so newer roots (e.g. Let's Encrypt's
    ISRG Root X2, used by *.lichess.org) may be absent. Mozilla's bundle from
    certifi (installed, or the copy vendored inside pip) fills the gap.
    """
    bundles = []
    for mod in ("certifi", "pip._vendor.certifi"):
        try:
            bundles.append(__import__(mod, fromlist=["where"]).where())
        except Exception:
            pass
    return [b for b in bundles if os.path.exists(b)]


_ssl_context: ssl.SSLContext | None = None  # the context that last worked


def _urlopen(req: urllib.request.Request):
    global _ssl_context
    try:
        return urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_context)
    except urllib.error.URLError as e:
        if not isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
            raise
        for bundle in _fallback_ca_bundles():
            ctx = ssl.create_default_context(cafile=bundle)
            try:
                resp = urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx)
            except urllib.error.URLError as e2:
                if isinstance(getattr(e2, "reason", None), ssl.SSLCertVerificationError):
                    continue
                raise
            _ssl_context = ctx
            return resp
        raise

def http_get(url: str, accept: str | None = None, retries: int = 2,
             token: str | None = None) -> str:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(retries + 1):
        try:
            with _urlopen(req) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:
                # Lichess asks clients to wait a full minute after a 429.
                wait = 60 if "lichess" in url else 5
                print(f"rate limited by {urllib.parse.urlparse(url).netloc}, waiting {wait}s...",
                      file=sys.stderr)
                time.sleep(wait)
                continue
            if e.code == 401:
                raise FetchError(f"authorization required (401): {url}; set a Lichess token "
                                 "in $LICHESS_TOKEN or .cache/secrets/lichess_token") from None
            if e.code == 404:
                raise FetchError(f"not found (404): {url}") from None
            if proxy_denied(e):
                raise FetchError(f"blocked (HTTP 403 from a proxy) for {url}{blocked_hint(url)}") from None
            why = ""
            if e.code == 400 and e.headers.get_content_type() == "text/plain":
                why = ": " + e.read(300).decode("utf-8", "replace").strip()
            raise FetchError(f"HTTP {e.code} for {url}{why}") from None
        except urllib.error.URLError as e:
            raise FetchError(f"network error for {url}: {e.reason}{blocked_hint(url)}") from None
        except DROPPED as e:
            raise FetchError(dropped(url, e)) from None
    raise FetchError(f"giving up on {url}")


def http_get_json(url: str, token: str | None = None) -> dict:
    raw = http_get(url, accept="application/json", token=token)
    try:
        return json.loads(raw)
    except ValueError:
        raise FetchError(f"{url} did not answer with JSON: {raw[:80]!r}") from None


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
    hint = "; for a position on the analysis board, use its FEN" if parts[0] == "analysis" else ""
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


def fetch_lichess_game(game_id: str, opts) -> str:
    game = json.loads(lichess_export(game_id, "application/json", pgnInJson="true", clocks=str(opts.clocks).lower(),
                                     evals=str(opts.evals).lower(), opening="true", literate="false"))
    return say_abandoned(game["pgn"]) if game.get("status") == "timeout" else game["pgn"]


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
                         "$LICHESS_TOKEN or .cache/secrets/lichess_token") from None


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

def fetch(ref: tuple, opts) -> tuple[str, str, str]:
    """Returns (canonical id, pgn, canonical url)."""
    site, kind = ref[0], ref[1]
    if site == "lichess" and kind == "game":
        gid = ref[2]
        return f"lichess-game-{gid}", fetch_lichess_game(gid, opts), f"https://lichess.org/{gid}"
    if site == "lichess" and kind in ("study", "broadcast"):
        sid, chapter = ref[2], ref[3]
        cid = f"lichess-{kind}-{sid}" + (f"-{chapter}" if chapter else "")
        base = "https://lichess.org/" + ("study/" if kind == "study" else "broadcast/-/-/")
        url = base + sid + (f"/{chapter}" if chapter else "")
        return cid, fetch_lichess_study(sid, chapter, opts), url
    if site == "chesscom":
        real_kind, pgn = fetch_chesscom_game(kind, ref[2], opts)
        return (f"chesscom-{real_kind}-{ref[2]}", pgn,
                f"https://www.chess.com/game/{real_kind}/{ref[2]}")
    raise FetchError(f"unsupported reference {ref}")


def orientation_hint(raw: str) -> str | None:
    """'black' if a Lichess URL asked for Black's view (/black), else None."""
    path = urllib.parse.urlparse(raw if "://" in raw else "https://" + raw).path.rstrip("/")
    return "black" if path.endswith("/black") else None


def my_side(pgn: str) -> str | None:
    """'white' / 'black' if exactly one player is one of the user's accounts."""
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
              orientation: str | None = None) -> str:
    """Write <root>/<cid>/source.pgn and meta.json.

    Board orientation, in order: the caller's, a /black link, the user's side in the
    game (from data/knowledge/profile.json). render_board.py uses it.
    """
    folder = os.path.join(root, cid)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "source.pgn"), "w", encoding="utf-8", newline="\n") as f:
        f.write(pgn + "\n")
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
    ap = argparse.ArgumentParser(
        description="Download chess games as PGN from Lichess or Chess.com.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("games", nargs="+", help="game URL, id, or prefixed id (lichess:ID, chesscom:ID)")
    ap.add_argument("-o", "--out", help="write PGN to this file instead of stdout")
    ap.add_argument("--into", metavar="DIR",
                    help="save each input to DIR/<id>/source.pgn (+ meta.json) and print the folders")
    ap.add_argument("--no-clocks", dest="clocks", action="store_false",
                    help="omit clock comments (Lichess only; Chess.com PGNs always include them)")
    ap.add_argument("--no-evals", dest="evals", action="store_false",
                    help="omit engine eval comments (Lichess only)")
    opts = ap.parse_args(argv)

    sys.stdout.reconfigure(encoding="utf-8")
    pgns: list[str] = []
    failures = 0
    for raw in opts.games:
        try:
            ref = parse_ref(raw)
            cid, pgn, url = fetch(ref, opts)
            pgn = pgn.strip()
            pgns.append(pgn)
            if opts.into:
                print(save_into(opts.into, cid, pgn, raw.strip(), url))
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
