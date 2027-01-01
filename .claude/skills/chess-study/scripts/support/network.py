"""Connecting to the sites, for every tool that downloads something (not a command-line tool).

FetchError is what a tool shows the user: its message says whether the site refused, the
connection dropped, or a sandbox blocks the domain. Standard library only.
"""

from __future__ import annotations

import http.client
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from paths import OLD_TOKEN, TOKEN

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


def lichess_token() -> str | None:
    """Lichess API token from $LICHESS_TOKEN or the file that lichess_login.py saves, if any."""
    tok = os.environ.get("LICHESS_TOKEN")
    if tok:
        return tok.strip()
    for path in (TOKEN, OLD_TOKEN):
        try:
            return path.read_text(encoding="utf-8").strip() or None
        except OSError:
            pass
    return None


def blocked_hint(url: str) -> str:
    """Advice for network failures that may come from a sandbox's domain allowlist."""
    host = urllib.parse.urlparse(url).hostname or url
    return (f"; if this runs in a sandbox with a network allowlist (e.g. Claude's code "
            f"execution), {host} may need to be allowed: run check_network.py to see every "
            f"domain the skill needs")


def refusal(e: urllib.error.HTTPError) -> str:
    """What came with an HTTP error, if it's text, on one line. It can be asked for more than once."""
    if not hasattr(e, "refusal"):
        try:
            text = " ".join(e.read(2000).decode("utf-8", "replace").split())
        except Exception:
            text = ""
        e.refusal = text
    return e.refusal


def proxy_denied(e: urllib.error.HTTPError) -> bool:
    """True if a 403 came from an egress proxy rather than the site itself."""
    if e.code != 403:
        return False
    if any(h.lower().startswith("x-deny") for h in (e.headers or {}).keys()):
        return True
    return any(w in refusal(e).lower() for w in ("allowlist", "not allowed", "host_not_allowed", "egress", "proxy"))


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


def urlopen(req: urllib.request.Request):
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
            with urlopen(req) as resp:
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
                                 "in $LICHESS_TOKEN or saved by lichess_login.py") from None
            if e.code == 404:
                raise FetchError(f"not found (404): {url}") from None
            if proxy_denied(e):
                raise FetchError(f"blocked (HTTP 403 from a proxy) for {url}{blocked_hint(url)}") from None
            why = ""
            if e.code == 400 and e.headers.get_content_type() == "text/plain":
                why = ": " + e.read(300).decode("utf-8", "replace").strip()
            if e.code == 403 and refusal(e) and not refusal(e).startswith("<"):  # not a web page
                why = ": " + refusal(e)[:300]
            raise FetchError(f"HTTP {e.code} for {url}{why}") from None
        except urllib.error.URLError as e:
            raise FetchError(f"network error for {url}: {e.reason}{blocked_hint(url)}") from None
        except DROPPED as e:
            raise FetchError(dropped(url, e)) from None
    raise FetchError(f"giving up on {url}")


def http_get_json(url: str, token: str | None = None, retries: int = 2) -> dict:
    raw = http_get(url, accept="application/json", token=token, retries=retries)
    try:
        return json.loads(raw)
    except ValueError:
        raise FetchError(f"{url} did not answer with JSON: {raw[:80]!r}") from None
