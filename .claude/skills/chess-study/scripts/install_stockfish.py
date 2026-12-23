#!/usr/bin/env python3
"""Download Stockfish into a local folder (no system-wide install).

Fetches an official release from GitHub (latest by default), unpacks it into
<dest>/<tag>/, checks that it answers UCI, and records it in <dest>/engine.json so
other tools can find it. Standard library only.

Examples:
  install_stockfish.py                      # latest release into .engines/stockfish/
  install_stockfish.py --tag sf_18          # a specific release
  install_stockfish.py --which              # print the installed engine's path
  install_stockfish.py --check              # see if a newer release exists

Other scripts locate the engine with find_stockfish(): $STOCKFISH, then
.engines/stockfish/engine.json under the current directory, then `stockfish` on PATH.

Notes:
- Uses the "universal" build, which picks the best CPU code path itself. Nothing is
  installed system-wide, and .engines/ is gitignored. Old versions are removed once the new
  one works.
- With python-chess: chess.engine.SimpleEngine.popen_uci(find_stockfish()).
- No benchmark is needed afterwards (see benchmark_engine.py).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_game import (DROPPED, USER_AGENT, FetchError, _urlopen, blocked_hint, dropped,  # noqa: E402
                        http_get_json)

REPO = "official-stockfish/Stockfish"
DEFAULT_DEST = Path(".engines") / "stockfish"


# --------------------------------------------------------------------------- locating

def find_stockfish(dest: Path | str = DEFAULT_DEST) -> str | None:
    env = os.environ.get("STOCKFISH")
    if env and Path(env).exists():
        return env
    manifest = Path(dest) / "engine.json"
    if manifest.exists():
        info = json.loads(manifest.read_text(encoding="utf-8"))
        exe = Path(dest) / info["path"]
        if exe.exists():
            return str(exe)
    return shutil.which("stockfish")


def installed_info(dest: Path) -> dict | None:
    manifest = dest / "engine.json"
    if manifest.exists():
        return json.loads(manifest.read_text(encoding="utf-8"))
    return None


# --------------------------------------------------------------------------- release selection

def platform_key() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = {"amd64": "x86-64", "x86_64": "x86-64", "arm64": "arm64", "aarch64": "arm64",
            "riscv64": "riscv64"}.get(machine, machine)
    if system == "darwin":
        return "macos"
    if system not in ("windows", "linux"):
        raise FetchError(f"unsupported system {system}")
    return f"{system}-{arch}"


def pick_asset(release: dict) -> dict:
    key = platform_key()
    assets = [a for a in release.get("assets", []) if f"-{key}" in a["name"]]
    # Prefer the "universal" build (picks the best CPU code path at runtime), then
    # the most portable explicit build.
    for pref in ("universal", "x86-64-avx2", "x86-64-sse41-popcnt", ""):
        for a in assets:
            if pref in a["name"]:
                return a
    names = ", ".join(a["name"] for a in release.get("assets", []))
    raise FetchError(f"no {key} build in {release.get('tag_name')}: {names}")


def get_release(tag: str | None) -> dict:
    path = f"tags/{tag}" if tag else "latest"
    return http_get_json(f"https://api.github.com/repos/{REPO}/releases/{path}")


# --------------------------------------------------------------------------- install

def download(url: str, to: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        resp = _urlopen(req)
    except urllib.error.URLError as e:
        # GitHub redirects release downloads to release-assets.githubusercontent.com.
        raise FetchError(f"download failed for {url}: {getattr(e, 'reason', e)}"
                         f"{blocked_hint(url)} (github.com and release-assets.githubusercontent.com)") from None
    except DROPPED as e:
        raise FetchError(dropped(url, e)) from None
    total = int(resp.headers.get("Content-Length") or 0)
    done = 0
    try:
        with resp, open(to, "wb") as f:
            while chunk := resp.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r  {done >> 20} / {total >> 20} MiB", end="", file=sys.stderr)
    except DROPPED as e:
        raise FetchError(dropped(url, e)) from None
    finally:
        print(file=sys.stderr)
    if total and done != total:  # reading in chunks doesn't notice a connection cut short
        raise FetchError(f"got {done} of {total} bytes of {url}; try again")


def safe_extract(archive: Path, into: Path) -> None:
    root = into.resolve()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not (root / name).resolve().is_relative_to(root):
                    raise FetchError(f"refusing unsafe path in archive: {name}")
            z.extractall(into)
    else:
        with tarfile.open(archive) as t:
            t.extractall(into, filter="data")


def find_executable(folder: Path) -> Path:
    candidates = []
    for p in folder.rglob("stockfish*"):
        if p.is_file() and (p.suffix == ".exe" or (os.name != "nt" and not p.suffix)):
            candidates.append(p)
    if not candidates:
        raise FetchError(f"no stockfish executable found in {folder}")
    # The universal package may contain helpers: prefer the shortest top-level-ish name.
    candidates.sort(key=lambda p: (len(p.relative_to(folder).parts), len(p.name)))
    return candidates[0]


def uci_check(exe: Path) -> str:
    """Run a short search; returns the engine's id name."""
    r = subprocess.run([str(exe)], input="uci\nisready\nposition startpos\ngo depth 12\n",
                       capture_output=True, text=True, timeout=60)
    name = next((l[len("id name "):] for l in r.stdout.splitlines() if l.startswith("id name ")), None)
    if not name or "bestmove" not in r.stdout:
        raise FetchError(f"{exe} did not answer UCI correctly (exit {r.returncode}): "
                         f"{(r.stderr or r.stdout).strip()[-300:]}")
    return name


def install(dest: Path, tag: str | None, force: bool) -> dict:
    release = get_release(tag)
    tag = release["tag_name"]
    current = installed_info(dest)
    target = dest / tag
    if current and current.get("tag") == tag and not force and (dest / current["path"]).exists():
        print(f"{release.get('name', tag)} is already installed", file=sys.stderr)
        return current

    asset = pick_asset(release)
    print(f"downloading {asset['name']} ({release.get('name', tag)})", file=sys.stderr)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        archive = Path(tmp, asset["name"])
        download(asset["browser_download_url"], archive)
        staging = Path(tmp, "unpacked")
        staging.mkdir()
        safe_extract(archive, staging)
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(staging), str(target))

    exe = find_executable(target)
    if os.name != "nt":
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    name = uci_check(exe)
    info = {
        "name": name,
        "tag": tag,
        "asset": asset["name"],
        "path": exe.relative_to(dest).as_posix(),
        "installed": dt.date.today().isoformat(),
    }
    (dest / "engine.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")
    # Remove other versions only after the new one works.
    for old in dest.iterdir():
        if old.is_dir() and old.name != tag:
            shutil.rmtree(old, ignore_errors=True)
    return info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Download Stockfish into a local folder.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST,
                    help="install folder (default: .engines/stockfish)")
    ap.add_argument("--tag", help="release tag, e.g. sf_19 (default: latest)")
    ap.add_argument("--force", action="store_true", help="reinstall even if up to date")
    ap.add_argument("--which", action="store_true", help="print the engine path and exit")
    ap.add_argument("--check", action="store_true", help="compare installed and latest release")
    opts = ap.parse_args(argv)

    try:
        if opts.which:
            path = find_stockfish(opts.dest)
            if not path:
                print("error: Stockfish not installed; run install_stockfish.py", file=sys.stderr)
                return 1
            print(path)
            return 0
        if opts.check:
            latest = get_release(None)["tag_name"]
            current = (installed_info(opts.dest) or {}).get("tag")
            print(json.dumps({"installed": current, "latest": latest,
                              "up_to_date": current == latest}))
            return 0
        info = install(opts.dest, opts.tag, opts.force)
    except (FetchError, OSError, subprocess.SubprocessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(info, indent=2))
    print("optional, on a computer used regularly: benchmark_engine.py tunes the engine settings", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
