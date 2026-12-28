#!/usr/bin/env python3
"""Log in to Lichess in the browser, so that the user doesn't have to create a token by hand.

It is one of two ways to get the token that some tools need, and the user chooses. The other is
to create one at https://lichess.org/account/oauth/token and save it in the file that --where
prints (or in $LICHESS_TOKEN), pasting it in the chat if they don't mind.

When the user's browser is on this computer:
  lichess_login.py                    # run it in the background and give the user the link

  It prints the link and waits up to 10 minutes for them to press "Authorize". Nothing has to
  be copied.

When it isn't (a chat app, a container, a remote computer):
  lichess_login.py --no-wait          # prints the link and ends
  lichess_login.py --finish "<address>"

  After "Authorize", their browser goes to a 127.0.0.1 page that can't load. Warn them before
  they start: that is expected, and they have to paste that page's whole address in the chat
  within 2 minutes, because it expires. It holds a code that works once, and only together with
  a secret that stays here, so it is safe to paste. Run both commands on this computer.

Options for the link:
  --private-studies   also let the skill read their private and unlisted studies (study:read).
                      Without it, the token has no permissions: enough for explorer.py.
  --replace           needed if there is already a token

Notes:
- The token is saved in a file that other users of the computer can't read (--where), never printed.
  It lasts a year.
- It never opens the browser itself.
- The user can revoke it at https://lichess.org/account/security.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from network import DROPPED, USER_AGENT, FetchError, blocked_hint, dropped, proxy_denied, urlopen  # noqa: E402
from paths import OLD_TOKEN, SECRETS, TOKEN, need  # noqa: E402

LICHESS = "https://lichess.org"
CLIENT_ID = "chess-study-skill"  # Lichess has no registration: any name works
PENDING = SECRETS / "lichess_login.json"  # between --no-wait and --finish
WAIT = 10 * 60


class LoginError(Exception):
    pass


def write_private(path: Path, text: str) -> None:
    """Write a file that other users of this computer can't read."""
    path.parent.parent.mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.unlink(missing_ok=True)  # an existing file would keep its permissions
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8",
                   newline="\n") as f:
        f.write(text)


# --------------------------------------------------------------------------- the login (OAuth with PKCE)

def new_login(port: int) -> dict:
    return {"redirect_uri": f"http://127.0.0.1:{port}/", "state": secrets.token_urlsafe(24),
            "verifier": secrets.token_urlsafe(64)}


def link(login: dict, private_studies: bool) -> str:
    digest = hashlib.sha256(login["verifier"].encode()).digest()
    params = {"response_type": "code", "client_id": CLIENT_ID, "redirect_uri": login["redirect_uri"],
              "code_challenge_method": "S256",
              "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(), "state": login["state"]}
    if private_studies:
        params["scope"] = "study:read"
    return f"{LICHESS}/oauth?{urllib.parse.urlencode(params)}"


def code_from(query: str, login: dict) -> str:
    """The code in the address that Lichess sent the browser to."""
    q = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
    if not secrets.compare_digest(q.get("state", "").encode(), login["state"].encode()):
        raise LoginError("that address isn't from this login: use the last link")
    if q.get("error") == "access_denied":
        raise LoginError("the login was canceled on Lichess")
    if "code" not in q:
        raise LoginError(f"Lichess refused the login: {q.get('error_description') or q.get('error') or 'no reason given'}")
    return q["code"]


def get_token(code: str, login: dict) -> dict:
    """Exchange the code for the token."""
    url = f"{LICHESS}/api/token"
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID,
                                   "code_verifier": login["verifier"], "redirect_uri": login["redirect_uri"]})
    req = urllib.request.Request(url, data=body.encode(),
                                 headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(req) as resp:
            answer = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if proxy_denied(e):
            raise FetchError(f"blocked (HTTP 403 from a proxy) for {url}{blocked_hint(url)}") from None
        try:
            why = json.loads(e.read())["error_description"]
        except (ValueError, KeyError, TypeError, *DROPPED):
            why = f"HTTP {e.code}"
        raise LoginError(f"Lichess didn't accept the login ({why}); start again with a new link") from None
    except urllib.error.URLError as e:
        raise FetchError(f"network error for {url}: {e.reason}{blocked_hint(url)}") from None
    except DROPPED as e:
        raise FetchError(dropped(url, e)) from None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or not re.fullmatch(r"\w+", str(answer.get("access_token", "")), re.A):
        raise LoginError("Lichess's answer has no token in it; start again with a new link")
    return answer


def finish(query: str, login: dict) -> str:
    """Get the token and save it. Returns what to tell the user, without the token."""
    answer = get_token(code_from(query, login), login)
    write_private(TOKEN, answer["access_token"] + "\n")
    text = f"logged in: the token is saved in {TOKEN.as_posix()}"
    if isinstance(answer.get("expires_in"), int):
        text += f" and lasts until {dt.date.today() + dt.timedelta(seconds=answer['expires_in'])}"
    if os.environ.get("LICHESS_TOKEN"):
        text += "\nnote: $LICHESS_TOKEN is set, and the tools use that one instead"
    return text


# --------------------------------------------------------------------------- waiting for the browser

class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let two servers share one port.
    allow_reuse_address = os.name != "nt"

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.login = new_login(self.server_address[1])
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.result: str | Exception | None = None


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 30

    def log_message(self, *args) -> None:  # the address has the code
        pass

    def page(self, code: int, title: str, text: str) -> None:
        body = (f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>"
                f"<body style='font:1.1em system-ui;max-width:32em;margin:4em auto;padding:0 1em'>"
                f"<h1>{html.escape(title)}</h1><p>{html.escape(text)}").encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        url, srv = urllib.parse.urlsplit(self.path), self.server
        given = urllib.parse.parse_qs(url.query).get("state", [""])[0]
        if url.path != "/" or not secrets.compare_digest(given.encode(), srv.login["state"].encode()):
            # Not our login (another site, an icon, an old link): keep waiting for the real one.
            self.page(404, "Nothing here", "This page only works from the last login link.")
            return
        with srv.lock:  # a reloaded page must not use the code again
            if srv.result is None:
                try:
                    srv.result = finish(url.query, srv.login)
                except (LoginError, FetchError, OSError) as e:
                    srv.result = e
        try:
            if isinstance(srv.result, Exception):
                self.page(400, "The login didn't work", f"{srv.result}.")
            else:
                self.page(200, "You're logged in", "You can close this page and go back to your chat.")
        finally:
            srv.done.set()


def wait_for_browser(private_studies: bool, seconds: float = WAIT) -> str:
    with Server() as srv:
        threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True).start()
        try:
            print(f"Link for the user:\n{link(srv.login, private_studies)}\n"
                  f"waiting up to {seconds / 60:.0f} minutes for them to press \"Authorize\"...", flush=True)
            end = time.monotonic() + seconds
            while not srv.done.wait(0.5):  # short waits, so that Ctrl+C works on Windows
                if time.monotonic() > end:
                    raise LoginError("nobody logged in; run it again for a new link")
        finally:
            srv.shutdown()
        if isinstance(srv.result, Exception):
            raise srv.result
        return srv.result


# --------------------------------------------------------------------------- without a browser here

def start_elsewhere(private_studies: bool) -> str:
    login = new_login(49152 + secrets.randbelow(16384))  # nothing listens there
    write_private(PENDING, json.dumps(login))
    return (f"Link for the user:\n{link(login, private_studies)}\n"
            "Tell them first: after \"Authorize\" they will land on a page that can't load. That is expected.\n"
            "They have to paste its whole address in the chat within 2 minutes. Then run:\n"
            "  lichess_login.py --finish \"<address>\"")


def finish_elsewhere(address: str) -> str:
    try:
        login = json.loads(PENDING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LoginError("no login was started here: run --no-wait first") from None
    query = urllib.parse.urlsplit(address.strip().strip("<>\"'`")).query
    if not query:
        raise LoginError("that isn't the whole address: it has \"?code=\" and \"&state=\" in it")
    text = finish(query, login)
    PENDING.unlink(missing_ok=True)
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--no-wait", action="store_true", help="only print the link: the user's browser is elsewhere")
    how.add_argument("--finish", metavar="ADDRESS", help="the address the user pasted, after --no-wait")
    how.add_argument("--where", action="store_true", help="print the file where the token is or would be saved")
    ap.add_argument("--private-studies", action="store_true", help="also ask to read private and unlisted studies")
    ap.add_argument("--replace", action="store_true", help="replace the token there is now")
    a = ap.parse_args(argv)
    need(chess=False)
    try:
        if a.where:
            print(os.path.abspath(TOKEN))
            return 0
        if a.finish is not None:
            print(finish_elsewhere(a.finish))
            return 0
        there = next((t for t in (TOKEN, OLD_TOKEN) if t.exists()), None)
        if there and not a.replace:
            raise LoginError(f"there is already a token in {there.as_posix()}; --replace gets a new one instead")
        print(start_elsewhere(a.private_studies) if a.no_wait else wait_for_browser(a.private_studies), flush=True)
        return 0
    except (LoginError, FetchError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
