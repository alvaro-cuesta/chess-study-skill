#!/usr/bin/env python3
"""Download Syzygy endgame tablebases for the local engines that can read them (optional).

With them, an engine knows the exact result of every position with 5 pieces or fewer
that its search reaches, so it judges simplifications into such endgames correctly.
tablebase.py reads them too, for positions with 5 pieces or fewer, offline (it asks
Lichess for more).

Downloads the 3-4-5 piece WDL tables (win/draw/loss, 145 files, about 400 MB) from
tablebase.lichess.org into .cache/engines/syzygy/ under the current directory; --dtz adds the
DTZ tables (about 590 MB more), which an engine only uses for the position it is
asked about. The engine tools find them through .cache/engines/syzygy/syzygy.json.
Interrupted downloads resume: files already complete are skipped. Standard library only.

Never download without asking the user: it is a large download, and pointless on a
short-lived machine. Before the first engine use in a session, run --status:
  missing                 ask the user whether to download them, saying what they are for
                          and the size. Yes: run it in the background and carry on
                          meanwhile (the tools work without them). No: run --decline, which
                          records it for this machine so nobody asks again.
  installed or declined   don't ask.

Examples:
  install_syzygy.py --status       # installed, declined, or not installed
  install_syzygy.py                # download the WDL tables (~400 MB)
  install_syzygy.py --dtz          # WDL and DTZ (~1 GB)
  install_syzygy.py --decline      # the user said no: don't ask again on this machine
  install_syzygy.py --remove       # delete the tables (and any recorded "no")

Notes:
- The engine tools print a note while the status is missing, as a reminder.
- stockfish and lc0 read them. maia3 doesn't: it predicts what people play, mistakes included.
- With stockfish, a proved win or loss shows as +TB / -TB in the tools' evals. lc0 only gives a
  very high or low number: for the exact result, use tablebase.py.
- .cache/engines/syzygy/ is gitignored.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from fetch_game import DROPPED, USER_AGENT, FetchError, _urlopen, blocked_hint, dropped  # noqa: E402
from paths import ENGINES  # noqa: E402

BASE = "https://tablebase.lichess.org/tables/standard"
SETS = {"wdl": "3-4-5-wdl", "dtz": "3-4-5-dtz"}
DEFAULT_DEST = ENGINES / "syzygy"
TABLES = "3-4-5"  # folder under DEFAULT_DEST holding the table files


# --------------------------------------------------------------------------- state

def _manifest(dest: Path = DEFAULT_DEST) -> dict:
    try:
        return json.loads((dest / "syzygy.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_syzygy(dest: Path | str = DEFAULT_DEST) -> str | None:
    """Absolute path of the installed tables, for the engine's SyzygyPath, or None."""
    dest = Path(dest)
    info = _manifest(dest)
    path = dest / info.get("path", TABLES)
    if info.get("installed") and path.is_dir() and any(path.glob("*.rtbw")):
        return str(path.resolve())
    return None


def status(dest: Path | str = DEFAULT_DEST) -> str:
    """'installed', 'declined' or 'missing'."""
    if find_syzygy(dest):
        return "installed"
    return "declined" if _manifest(Path(dest)).get("declined") else "missing"


# --------------------------------------------------------------------------- download

def listing(name: str) -> dict[str, int]:
    """File name -> size in bytes, from the server's directory index."""
    url = f"{BASE}/{name}/"
    try:
        with _urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT})) as r:
            html = r.read().decode("utf-8", "replace")
    except urllib.error.URLError as e:
        raise FetchError(f"can't list {url}: {getattr(e, 'reason', e)}{blocked_hint(url)}") from None
    except DROPPED as e:
        raise FetchError(dropped(url, e)) from None
    files = {f: int(size) for f, size in
             re.findall(r'href="([A-Za-z]+v[A-Za-z]+\.rtb[wz])">[^<]*</a>\s+\S+ \S+\s+(\d+)', html)}
    if not files:
        raise FetchError(f"no table files found at {url}")
    return files


def fetch(url: str, to: Path, size: int) -> None:
    part = to.with_suffix(to.suffix + ".part")
    try:
        with _urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT})) as r, \
                open(part, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except urllib.error.URLError as e:
        part.unlink(missing_ok=True)
        raise FetchError(f"download failed for {url}: {getattr(e, 'reason', e)}{blocked_hint(url)}") from None
    except DROPPED as e:
        part.unlink(missing_ok=True)
        raise FetchError(dropped(url, e)) from None
    if part.stat().st_size != size:
        got = part.stat().st_size
        part.unlink(missing_ok=True)
        raise FetchError(f"{to.name}: got {got} bytes, expected {size}")
    part.replace(to)


def install(dest: Path, dtz: bool) -> dict:
    folder = dest / TABLES
    folder.mkdir(parents=True, exist_ok=True)
    wanted: list[tuple[str, str, int]] = []
    for kind in (["wdl", "dtz"] if dtz else ["wdl"]):
        for f, size in listing(SETS[kind]).items():
            wanted.append((SETS[kind], f, size))
    todo = [(s, f, size) for s, f, size in wanted
            if not ((folder / f).exists() and (folder / f).stat().st_size == size)]
    total = sum(size for *_, size in todo)
    print(f"{len(wanted)} files, {len(todo)} to download ({total / 1e6:.0f} MB)", file=sys.stderr)
    done = 0
    # Lichess allows one request at a time, and asks clients that it refuses (HTTP 429) to wait
    # a minute: so no parallel downloads, and none after a failure.
    for i, (s, f, size) in enumerate(todo):
        try:
            fetch(f"{BASE}/{s}/{f}", folder / f, size)
        except FetchError as e:
            raise FetchError(f"stopped after {i} of {len(todo)} files (wait a minute, then run again "
                             f"to resume): {e}") from None
        done += size
        print(f"\r  {done / 1e6:.0f} / {total / 1e6:.0f} MB", end="", file=sys.stderr)
    if todo:
        print(file=sys.stderr)
    info = {"path": TABLES, "pieces": 5, "dtz": dtz or _manifest(dest).get("dtz", False),
            "files": len(list(folder.glob("*.rtb?"))),
            "bytes": sum(p.stat().st_size for p in folder.glob("*.rtb?")),
            "source": BASE, "installed": dt.date.today().isoformat()}
    (dest / "syzygy.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")
    return info


# --------------------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Download Syzygy endgame tablebases for the local engines (optional).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("--dest", default=str(DEFAULT_DEST), help=f"folder (default {DEFAULT_DEST})")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--status", action="store_true", help="print installed / declined / missing")
    g.add_argument("--decline", action="store_true", help="record that the user doesn't want them here")
    g.add_argument("--remove", action="store_true", help="delete the tables and any recorded decline")
    ap.add_argument("--dtz", action="store_true", help="also download the DTZ tables (~590 MB more)")
    opts = ap.parse_args(argv)
    dest = Path(opts.dest)
    try:
        if opts.status:
            st = status(dest)
            info = _manifest(dest)
            extra = (f": {info['files']} files, {info['bytes'] / 1e6:.0f} MB, "
                     f"{'WDL+DTZ' if info.get('dtz') else 'WDL only'}, in {find_syzygy(dest)}"
                     if st == "installed" else f" (on {info['declined']})" if st == "declined"
                     else f": none in {dest.resolve()}")  # in the wrong folder, it shows
            print(st + extra)
        elif opts.decline:
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "syzygy.json").write_text(
                json.dumps({"declined": dt.date.today().isoformat()}, indent=2) + "\n",
                encoding="utf-8", newline="\n")
            print("recorded: no tablebases on this machine")
        elif opts.remove:
            shutil.rmtree(dest, ignore_errors=True)
            print(f"removed {dest}")
        else:
            info = install(dest, opts.dtz)
            print(f"installed {info['files']} files ({info['bytes'] / 1e6:.0f} MB) in {find_syzygy(dest)}")
    except FetchError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
