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
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from engines import ENGINES  # noqa: E402
from network import DROPPED, USER_AGENT, proxy_denied, refusal, urlopen  # noqa: E402

# In Claude's chats, GitHub refuses the list of releases but not their files, so ask for a file.
_release, _files = ENGINES["stockfish"]["known"]
KNOWN_FILE = f"https://github.com/{ENGINES['stockfish']['repo']}/releases/download/{_release}/{next(iter(_files))}"

# Domain -> a URL on it that normally answers (only the start of the answer is read). Any HTTP answer counts as reachable, except
# a 403: none of these gives one normally, so a proxy or the site is refusing us.
PROBES = {
    "lichess.org": "https://lichess.org/api/user/lichess",
    "explorer.lichess.org": "https://explorer.lichess.org/masters?moves=1&topGames=0",
    "tablebase.lichess.org": "https://tablebase.lichess.org/standard?fen=4k3/8/8/8/8/8/8/4K3_w_-_-_0_1",
    "www.chess.com": "https://www.chess.com/callback/live/game/12345678901",
    "api.chess.com": "https://api.chess.com/pub/player/hikaru",
    "api.github.com": "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest",
    "github.com": KNOWN_FILE,
    "codeload.github.com": "https://codeload.github.com/CSSLab/maia3/zip/HEAD",
    "release-assets.githubusercontent.com": "https://release-assets.githubusercontent.com/",
    "raw.githubusercontent.com": "https://raw.githubusercontent.com/CallOn84/LeelaNets/HEAD/README.md",
    "storage.lczero.org": "https://storage.lczero.org/",
    "huggingface.co": "https://huggingface.co/api/models/UofTCSSLab/Maia3-5M",
    "datasets-server.huggingface.co": "https://datasets-server.huggingface.co/is-valid?dataset=Lichess/chess-puzzles",
    "us.aws.cdn.hf.co": "https://us.aws.cdn.hf.co/",
    "download.pytorch.org": "https://download.pytorch.org/whl/cpu/torch/",
    "download-r2.pytorch.org": "https://download-r2.pytorch.org/",
    "pypi.org": "https://pypi.org/simple/chess/",
    "files.pythonhosted.org": "https://files.pythonhosted.org/",
    "database.lichess.org": "https://database.lichess.org/broadcast/list.txt",
    "usc1.contabostorage.com": "https://usc1.contabostorage.com/",
    "www.pgnmentor.com": "https://www.pgnmentor.com/files.html",
    "cql64.com": "https://cql64.com/llms.txt",
}

FEATURES = {
    "lichess": ("Lichess games, studies, broadcasts, players, histories, server analysis, cloud evals",
                ["lichess.org"]),
    "explorer": ("Opening explorer (explorer.py)", ["explorer.lichess.org"]),
    "tablebase": ("Endgame tablebase (tablebase.py), and downloading endgame tables "
                  "(install_syzygy.py)", ["tablebase.lichess.org"]),
    "puzzles": ("Lichess puzzles (puzzles.py)", ["lichess.org", "datasets-server.huggingface.co"]),
    "chesscom": ("Chess.com games, players and histories", ["www.chess.com", "api.chess.com"]),
    "stockfish": ("Installing Stockfish (install_engine.py stockfish)",
                  ["github.com", "release-assets.githubusercontent.com"]),  # api.github.com only for the latest
    "maia3": ("Installing Maia-3 (install_engine.py maia3)",
              ["github.com", "codeload.github.com", "huggingface.co", "us.aws.cdn.hf.co", "download.pytorch.org",
               "download-r2.pytorch.org", "pypi.org", "files.pythonhosted.org"]),
    "maia3-onnx": ("Installing Maia-3 without PyTorch (install_engine.py maia3 --build onnx)",
                   ["huggingface.co", "us.aws.cdn.hf.co", "pypi.org", "files.pythonhosted.org"]),
    "lc0": ("Installing Leela (install_engine.py lc0)",
            ["api.github.com", "github.com", "release-assets.githubusercontent.com",
             "storage.lczero.org", "raw.githubusercontent.com"]),
    "databases": ("Collections of games (game_databases.py): from Lichess, correspondence and classics, in that order",
                  ["database.lichess.org", "usc1.contabostorage.com", "www.pgnmentor.com"]),
    "cqli": ("Installing CQLi and reading its guide (cqli.py)", ["cql64.com"]),
}


def probe(domain: str) -> tuple[str, str]:
    """('ok' | 'blocked' | 'refused', detail). Refused: a 403 that doesn't say that it's for the domain."""
    req = urllib.request.Request(PROBES[domain], headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req) as resp:
            return "ok", f"HTTP {resp.status}"
    except (urllib.error.URLError, *DROPPED) as e:
        if getattr(req, "redirect_dict", None):  # it answered, and the one it sent us to has its own probe
            return "ok", "it redirects"
        return failure(e)


def failure(e: Exception) -> tuple[str, str]:
    if isinstance(e, urllib.error.HTTPError):
        if proxy_denied(e):
            return "blocked", "HTTP 403 from a proxy"
        if e.code == 403:
            said = refusal(e)
            return "refused", "HTTP 403" + (f": {said[:200]}" if said and not said.startswith("<") else "")
        return "ok", f"HTTP {e.code} (server reached)"
    return "blocked", str(getattr(e, "reason", "") or e) or type(e).__name__


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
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

    domains = sorted({d for _, ds in features.values() for d in ds})
    with ThreadPoolExecutor(max_workers=len(domains)) as pool:
        results = dict(zip(domains, pool.map(probe, domains)))

    blocked = [d for d in domains if results[d][0] == "blocked"]
    refused = [d for d in domains if results[d][0] == "refused"]
    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps({"domains": {d: {"status": s, "detail": det} for d, (s, det) in results.items()},
                          "blocked": blocked,
                          "refused": refused,
                          "features": {k: {"description": desc, "domains": ds,
                                           "ok": all(results[d][0] == "ok" for d in ds)}
                                       for k, (desc, ds) in features.items()}}, indent=2))
        return 1 if blocked or refused else 0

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
    if refused:
        print("\nThese refuse us (HTTP 403), and allowing the domain may change nothing. A chat app may limit what "
              "it lets through of a site (GitHub did this in one of Claude's chats), or the site may limit requests:")
        for d in refused:
            print(f"  {d}")
    if blocked or refused:
        print("\nWhat to do:")
        if blocked:
            print("- Tell the user which domains to add and what each one unlocks, and where they are allowed: the "
                  "environment usually says so with the error. Ask them to tell you when it's done, and run this again.")
        if refused:
            print("- Don't ask them to allow the ones that refuse us, and don't add repositories to the chat or change "
                  "its settings to get around it.")
        print("- Don't work around it: no mirrors, other hosts or proxies, and no engines from a package manager (apt, "
              "pip...), which has whatever version it has. Carry on with what works, such as an engine here without "
              "the explorer, or Lichess's analysis without an engine, and say what is missing.")
        return 1
    print("\nAll needed domains are reachable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
