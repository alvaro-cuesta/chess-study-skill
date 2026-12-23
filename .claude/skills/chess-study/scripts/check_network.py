#!/usr/bin/env python3
"""Check that every web domain the skill uses is reachable, and say what to allow if not.

Sandboxes such as Claude's code execution only reach domains on an allowlist.
This probes each domain with a small request and reports, per feature, which
domains are blocked or unreachable, ending with the exact list to allow.
Standard library only.

Examples:
  check_network.py              # everything
  check_network.py --only lichess,explorer,tablebase
  check_network.py --json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_game import DROPPED, USER_AGENT, _urlopen, proxy_denied  # noqa: E402

# Domain -> a small URL on it that normally answers (any HTTP answer from the real
# server counts as reachable; a 403 from a proxy or a connection failure does not).
PROBES = {
    "lichess.org": "https://lichess.org/api/user/lichess",
    "explorer.lichess.ovh": "https://explorer.lichess.ovh/masters?moves=1&topGames=0",
    "tablebase.lichess.ovh": "https://tablebase.lichess.ovh/standard?fen=4k3/8/8/8/8/8/8/4K3_w_-_-_0_1",
    "www.chess.com": "https://www.chess.com/callback/live/game/12345678901",
    "api.chess.com": "https://api.chess.com/pub/player/hikaru",
    "api.github.com": "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest",
    "github.com": "https://github.com/official-stockfish/Stockfish",
    "release-assets.githubusercontent.com": "https://release-assets.githubusercontent.com/",
    "pypi.org": "https://pypi.org/simple/chess/",
    "files.pythonhosted.org": "https://files.pythonhosted.org/",
}

FEATURES = {
    "lichess": ("Lichess games, studies, broadcasts, players, histories, server analysis, cloud evals",
                ["lichess.org"]),
    "explorer": ("Opening explorer (explorer.py)", ["explorer.lichess.ovh"]),
    "tablebase": ("Endgame tablebase (tablebase.py), and downloading tables for Stockfish "
                  "(install_syzygy.py)", ["tablebase.lichess.ovh"]),
    "chesscom": ("Chess.com games, players and histories", ["www.chess.com", "api.chess.com"]),
    "stockfish": ("Installing / updating Stockfish (install_stockfish.py)",
                  ["api.github.com", "github.com", "release-assets.githubusercontent.com"]),
    "python-chess": ("Installing python-chess with pip (only if it's missing)",
                     ["pypi.org", "files.pythonhosted.org"]),
}


def probe(domain: str) -> tuple[str, str]:
    """('ok' | 'blocked', detail)."""
    req = urllib.request.Request(PROBES[domain], headers={"User-Agent": USER_AGENT})
    try:
        with _urlopen(req) as resp:
            return "ok", f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        if proxy_denied(e):
            return "blocked", "HTTP 403 from a proxy"
        return "ok", f"HTTP {e.code} (server reached)"
    except urllib.error.URLError as e:
        return "blocked", str(e.reason)
    except DROPPED as e:
        return "blocked", str(e) or type(e).__name__


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Check the web domains the chess-study skill needs.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("--only", help=f"comma separated features: {', '.join(FEATURES)}")
    ap.add_argument("--json", action="store_true")
    opts = ap.parse_args(argv)

    features = dict(FEATURES)
    if opts.only:
        wanted = {f.strip() for f in opts.only.split(",")}
        unknown = wanted - set(FEATURES)
        if unknown:
            ap.error(f"unknown feature(s): {', '.join(sorted(unknown))}")
        features = {k: v for k, v in FEATURES.items() if k in wanted}
    elif importlib.util.find_spec("chess") is not None:
        features.pop("python-chess")  # already installed: pip not needed

    domains = sorted({d for _, ds in features.values() for d in ds})
    with ThreadPoolExecutor(max_workers=len(domains)) as pool:
        results = dict(zip(domains, pool.map(probe, domains)))

    blocked = [d for d in domains if results[d][0] == "blocked"]
    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps({"domains": {d: {"status": s, "detail": det} for d, (s, det) in results.items()},
                          "blocked": blocked,
                          "features": {k: {"description": desc, "domains": ds,
                                           "ok": all(results[d][0] == "ok" for d in ds)}
                                       for k, (desc, ds) in features.items()}}, indent=2))
        return 1 if blocked else 0

    for key, (desc, ds) in features.items():
        ok = all(results[d][0] == "ok" for d in ds)
        print(f"{'OK     ' if ok else 'BLOCKED'} {desc}")
        for d in ds:
            status, detail = results[d]
            print(f"          {d}: {status} ({detail})")
    if blocked:
        print("\nAllow these domains in the sandbox's network settings, then try again:")
        for d in blocked:
            print(f"  {d}")
        return 1
    print("\nAll needed domains are reachable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
