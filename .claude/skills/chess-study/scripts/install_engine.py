#!/usr/bin/env python3
"""Download a chess engine into a local folder (no system-wide install).

Each goes into .engines/<name>/, is checked by having it play a move, and is recorded in
.engines/<name>/engine.json, where the engine tools find it. Standard library only.

Say which one: there is no default, here or in the tools that use them (--engine NAME). Choose
by what you want to know. These strengths are what their authors or users say of them, not
something we measured (small trials of our own are noted):

  stockfish     the strongest, and the one Lichess analyzes with, so the evals can be compared.
                For the best moves and lines, and for checking a move or a claim
  maia3         predicts what people of a given rating play, with the chance of each move. One
                model for all ratings (Lichess's; its authors use 600 to 2600). No search and no
                evals: it also predicts the mistakes. The largest: it brings its own Python
                packages
  lc0           Leela Chess Zero. It learned by playing itself, and looks at far fewer positions
                but judges each better: known for positional play and long-term plans, and weaker
                than Stockfish at short tactics. In a trial on 37 balanced, quiet positions, its
                move was Stockfish's first choice in 21 and among its top five in the rest. With
                an NVIDIA card (GTX 1060) it saw 11 times more, and did no better by that measure

Examples:
  install_engine.py stockfish               # the latest release
  install_engine.py stockfish --tag sf_18   # a specific one
  install_engine.py --list                  # the engines, their size, and which are installed
  install_engine.py maia3
  install_engine.py lc0 --net medium
  install_engine.py lc0 --remove
  install_engine.py stockfish --which       # print the installed engine's path
  install_engine.py stockfish --check       # see if a newer release exists

Notes:
- **Ask the user before installing one, with its size**, which --list shows.
- Nothing is installed outside .engines/, which is gitignored, and --remove deletes it. Old
  versions are removed once the new one works. They run with the user's permissions, like any
  program: they come from their authors' own pages, and are checked against a checksum where
  there is one.
- Stockfish is also found in $STOCKFISH and on PATH. Its "universal" build picks the best CPU
  code path itself. No benchmark is needed afterward (see benchmark_engine.py).
- lc0 has no download for Linux or macOS. If the user installs it themselves (Homebrew has it),
  `install_engine.py lc0` finds it on PATH and only gets a network.
- maia3 doesn't work on Macs with an Intel processor.
- lc0 has several networks (--net): small (37 MB, the default), medium (153 MB), large (191 MB,
  for a graphics card), and elite (9 MB, taught by the games of strong Lichess players instead
  of its own). maia3 has several sizes: 5m (the default), 23m and 79m, more accurate and slower.
- --build picks another file of the release, by a part of its name: `install_engine.py lc0
  --build gpu-nvidia-cuda12.zip` for an NVIDIA graphics card (582 MB).
- maia3 uses this computer's Python, so its folder can't be moved: install it again instead.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import queue
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_game import (DROPPED, USER_AGENT, FetchError, _urlopen, blocked_hint, dropped,  # noqa: E402
                        http_get_json)

ROOT = Path(".engines")

_LC0_NETS = "https://storage.lczero.org/files/networks-contrib"
# Not releases, so pinned to a commit.
_ELITE = "https://raw.githubusercontent.com/CallOn84/LeelaNets/8634ba2ca5f259bceba558865f5e1564717d9bd4/Nets/Elite%20Leela"
_MAIA3_CODE = "https://github.com/CSSLab/maia3/archive/1e13597c42d4858b7cfd7cfdae01e297263364b2.zip"
_TORCH_CPU = "https://download.pytorch.org/whl/cpu"


def _stockfish(key: str) -> list[str]:
    return [rf"-{key}.*universal", rf"-{key}.*avx2", rf"-{key}.*sse41-popcnt",
            *([] if "x86" in key else [rf"-{key}"])]


# Per engine: `about`, one line for --list; `mb`, roughly what is downloaded; `repo` and `builds`,
# a GitHub release and, for each system, its files to try, best first (maia3 has an installer of
# its own).
# `nets` are the networks to choose from, for engines that come without one; the first is the
# default. `path` is the program to look for on PATH.
ENGINES: dict[str, dict] = {
    "stockfish": {"about": "the strongest: best moves and lines, and checking moves", "mb": 110,
                  "repo": "official-stockfish/Stockfish", "path": "stockfish",
                  "builds": {**{k: _stockfish(k) for k in ("windows-x86-64", "windows-arm64", "linux-x86-64",
                                                           "linux-arm64", "linux-riscv64")},
                             "macos-x86-64": _stockfish("macos"), "macos-arm64": _stockfish("macos")}},
    "maia3": {"about": "what people of a rating would play, with chances", "mb": 200, "disk": 850,
              "nets": {"5m": ("Maia3-5M", "b6559de2398d7140b985f28fd2c19fb5e47ddabe",
                              "ba14208b2992d85502f5fb501934abf6aaaeb355e9f3fdf90e326911f562524f"),
                       "23m": ("Maia3-23M", "51a0145a8178046f7de23119160b136672deeb2b",
                               "bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569"),
                       "79m": ("Maia3-79M", "a107d6ceb7b298cb04ae1da4edffe2939858b894",
                               "3fc6181d5db789b45a15305732148757ae74efa3e0028e81ba335b462dac45c2")}},
    "lc0": {"about": "Leela: learned by itself; another view of quiet positions", "mb": 61,
            "repo": "LeelaChessZero/lc0", "path": "lc0",
            "builds": {"windows-x86-64": [r"windows-cpu-dnnl\.zip$", r"windows-cpu-openblas\.zip$"]},
            "nets": {"small": f"{_LC0_NETS}/t1-256x10-distilled-swa-2432500.pb.gz",
                     "medium": f"{_LC0_NETS}/t3-512x15x16h-distill-swa-2767500.pb.gz",
                     "large": f"{_LC0_NETS}/BT3-768x15x24h-swa-2790000.pb.gz",
                     "elite": f"{_ELITE}/Elite-Leela-v2-128x10x8h-1704000.pb.gz"}},
}


# --------------------------------------------------------------------------- locating

def installed_info(name: str, dest: Path | None = None) -> dict | None:
    try:
        return json.loads(((dest or ROOT / name) / "engine.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def engine_command(name: str, dest: Path | None = None) -> list[str] | None:
    """How to start an engine, or None if it isn't installed."""
    if name == "stockfish":
        env = os.environ.get("STOCKFISH")
        if env and Path(env).exists():
            return [env]
    folder = dest or ROOT / name
    info = installed_info(name, folder)
    if info and (folder / info["path"]).exists():  # a path on PATH is absolute, and stays as it is
        program = str((folder / info["path"]).resolve())
        if name == "maia3":
            return maia3_command(folder / info["path"], folder / info["file"], info["net"])
        return [program] + ([f"--weights={(folder / info['file']).resolve()}"] if "file" in info else [])
    found = name == "stockfish" and shutil.which(name)
    return [found] if found else None


def missing(name: str) -> str:
    """What to say when an engine isn't installed."""
    e = ENGINES[name]
    size = f"{e['mb']} MB to download" + (f", {e['disk']} MB on disk" if "disk" in e else "")
    return f"{name} isn't installed. Ask the user first ({size}), then run scripts/install_engine.py {name}"


# --------------------------------------------------------------------------- choosing a file

def system() -> str:
    machine = platform.machine().lower()
    name = {"darwin": "macos"}.get(platform.system().lower(), platform.system().lower())
    return f"{name}-{ {'amd64': 'x86-64', 'x86_64': 'x86-64', 'aarch64': 'arm64'}.get(machine, machine) }"


def available(name: str) -> bool:
    """Whether it can be installed on this system."""
    e = ENGINES[name]
    if name == "maia3":
        return system() != "macos-x86-64"  # PyTorch no longer supports it
    return system() in e["builds"] or bool(shutil.which(e["path"]))


def get_release(repo: str, tag: str | None = None) -> dict:
    return http_get_json(f"https://api.github.com/repos/{repo}/releases/{f'tags/{tag}' if tag else 'latest'}")


def candidates(name: str, tag: str | None = None, build: str | None = None) -> tuple[str, list]:
    """(tag, files to try with the best first), as (address, SHA-256 or None)."""
    e, here = ENGINES[name], system()
    patterns = [re.escape(build)] if build else e["builds"].get(here, [])
    if not patterns:
        return "", []
    release = get_release(e["repo"], tag)
    assets = [(a["name"], (a["browser_download_url"], (a.get("digest") or "").removeprefix("sha256:") or None))
              for a in release["assets"]]
    found = []
    for p in patterns:
        first = next((ref for n, ref in assets if re.search(p, n)), None)
        if first and first not in found:
            found.append(first)
    if not found:
        raise FetchError(f"{name} {release['tag_name']} has no file for {build or here}: "
                         + ", ".join(n for n, _ in assets))
    return release["tag_name"], found


# --------------------------------------------------------------------------- downloading

def download(url: str, to: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        resp = _urlopen(req)
    except urllib.error.URLError as e:
        # GitHub redirects release downloads to release-assets.githubusercontent.com.
        also = " (github.com and release-assets.githubusercontent.com)" if "//github.com/" in url else ""
        raise FetchError(f"download failed for {url}: {getattr(e, 'reason', e)}{blocked_hint(url)}{also}") from None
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


def fetch(url: str, to: Path, sha256: str | None = None) -> None:
    """Download a file, and refuse it if it isn't the one expected."""
    print(f"downloading {url.rsplit('/', 1)[1]}", file=sys.stderr)
    download(url, to)
    if sha256:
        got = hashlib.sha256()
        with open(to, "rb") as f:
            while chunk := f.read(1 << 20):
                got.update(chunk)
        if got.hexdigest() != sha256:
            raise FetchError(f"{url} isn't the expected file (SHA-256 {got.hexdigest()}, not {sha256})")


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


def find_executable(folder: Path, name: str) -> Path:
    found = [p for p in folder.rglob("*") if p.is_file() and p.name.lower().startswith(name)
             and (p.suffix.lower() == ".exe" or (os.name != "nt" and not p.suffix))]
    if not found:
        raise FetchError(f"no {name} program in the download")
    # The package may contain helpers: prefer the shortest top-level-ish name.
    return min(found, key=lambda p: (len(p.relative_to(folder).parts), len(p.name)))


# --------------------------------------------------------------------------- installing

def check(command: list[str], seconds: float = 120) -> str:
    """Make the engine play a move, and return the name it gives itself."""
    try:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        raise FetchError(f"{command[0]} doesn't run here: {e}") from None
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in proc.stdout] + [lines.put(None)], daemon=True).start()
    name, said, end = None, [], time.monotonic() + seconds

    def send(text: str) -> None:
        proc.stdin.write(text + "\n")
        proc.stdin.flush()

    try:
        send("uci")
        while (line := lines.get(timeout=max(0.1, end - time.monotonic()))) is not None:
            said.append(line.strip())
            if line.startswith("id name "):
                name = line[8:].strip()
            elif line.startswith("uciok"):
                send("isready")
            elif line.startswith("readyok"):
                send("position startpos\ngo movetime 200")  # some ignore a limit in nodes
            elif line.startswith("bestmove "):
                return name or Path(command[0]).stem
    except (OSError, queue.Empty):
        pass
    finally:
        proc.kill()
        proc.wait()
        try:
            proc.stdin.close()
        except OSError:
            pass
    raise FetchError(f"{Path(command[0]).name} didn't answer as an engine: {' / '.join(said[-3:]) or 'no output'}")


def _write_info(dest: Path, info: dict) -> dict:
    info["installed"] = dt.date.today().isoformat()
    (dest / "engine.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")
    return info


def install(name: str, dest: Path | None = None, tag: str | None = None, net: str | None = None,
            build: str | None = None, force: bool = False) -> dict:
    e, dest = ENGINES[name], dest or ROOT / name
    nets = e.get("nets", {})
    if net and net not in nets:
        raise FetchError(f"{name} has no --net {net}" + (f": {', '.join(nets)}" if nets else ""))
    net = net or next(iter(nets), None)
    if name == "maia3":
        if build or tag:
            raise FetchError("maia3 has only one version here: --tag and --build don't apply")
        return install_maia3(dest, net, force)

    tag, options = candidates(name, tag, build)
    on_path = None
    if not options:
        on_path = shutil.which(e["path"])
        if not on_path:
            raise FetchError(f"{name} has no download for {system()}; install it another way (Homebrew has it) "
                             "so that it is on PATH, and run this again")
        tag = "on PATH"
    current = installed_info(name, dest)
    if current and current.get("tag") == tag and current.get("net") == net and not (force or build) \
            and (dest / current["path"]).exists():
        print(f"{name} {tag} is already installed", file=sys.stderr)
        return current

    dest.mkdir(parents=True, exist_ok=True)
    folder = re.sub(r"[^\w.-]", "_", f"{tag}-{net}" if net else tag)
    with tempfile.TemporaryDirectory(dir=dest, ignore_cleanup_errors=True) as tmp:
        staging, weights, args = Path(tmp, "unpacked"), None, []
        if net:
            weights = Path(tmp, nets[net].rsplit("/", 1)[1])
            fetch(nets[net], weights)
            args = [f"--weights={weights.resolve()}"]
        problem = None
        for url, sha in options:
            shutil.rmtree(staging, ignore_errors=True)
            staging.mkdir()
            asset = url.rsplit("/", 1)[1]
            file = staging / asset
            fetch(url, file, sha)
            exe = file
            if file.suffix in (".zip", ".tar", ".gz", ".tgz"):
                archive = Path(tmp, asset)
                file.replace(archive)
                safe_extract(archive, staging)
                archive.unlink()
                exe = find_executable(staging, name)
            if os.name != "nt":
                exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            try:
                title = check([str(exe.resolve()), *args])
                break
            except FetchError as err:  # e.g. a build that needs a newer processor
                print(f"  {err}", file=sys.stderr)
                problem = err
        else:
            if not on_path:
                raise FetchError(f"no build of {name} runs here: {problem}")
            staging.mkdir()
            exe, asset, title = None, None, check([on_path, *args])
        # Only now that the new one works is the old one touched.
        if weights:
            weights.replace(staging / weights.name)
        target = dest / folder
        if target.exists():
            shutil.rmtree(target)
        path = on_path or (target / exe.relative_to(staging)).relative_to(dest).as_posix()
        shutil.move(str(staging), str(target))
    info = {"name": title, "tag": tag, "asset": asset, "path": path}
    if net:
        info.update(net=net, file=f"{folder}/{weights.name}")
    _write_info(dest, info)
    for old in dest.iterdir():
        if old.is_dir() and old.name != folder:
            shutil.rmtree(old, ignore_errors=True)
    return info


def install_maia3(dest: Path, net: str, force: bool) -> dict:
    if not available("maia3"):
        raise FetchError(f"maia3 doesn't work on {system()}")
    repo, revision, sha = ENGINES["maia3"]["nets"][net]
    venv = dest / "python"  # a Python environment can't be moved, so it is made in place
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def run(*args: str) -> None:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise FetchError(f"{' '.join(args[-4:])} failed: {(r.stderr or r.stdout).strip()[-400:]}")

    file, tag = f"maia3-{net}.pt", revision[:7]
    works = not force and python.exists() and not subprocess.run(
        [str(python), "-c", "import maia3, torch"], capture_output=True).returncode
    current = installed_info("maia3", dest) or {}
    if works and (current.get("net"), current.get("tag")) == (net, tag) and (dest / file).exists():
        print(f"maia3 {net} is already installed", file=sys.stderr)
        return current
    dest.mkdir(parents=True, exist_ok=True)
    if not works:
        print(f"installing its Python packages into {dest} (a few minutes)", file=sys.stderr)
        shutil.rmtree(venv, ignore_errors=True)
        run(sys.executable, "-m", "venv", str(venv))
        pip = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
               "--no-cache-dir"]  # pip would keep a copy of it all in the user's cache
        # From PyPI, Linux would get the build for graphics cards, which is several GB.
        run(*pip, "torch", *([] if system().startswith("macos") else ["--index-url", _TORCH_CPU]))
        run(*pip, _MAIA3_CODE)
    with tempfile.TemporaryDirectory(dir=dest, ignore_cleanup_errors=True) as tmp:
        new = Path(tmp, file)
        fetch(f"https://huggingface.co/UofTCSSLab/{repo}/resolve/{revision}/{file}", new, sha)
        check(maia3_command(python, new, net))
        for old in dest.glob("maia3-*.pt"):
            old.unlink()
        new.replace(dest / file)
    return _write_info(dest, {"name": f"Maia-3 {net.upper()}", "tag": tag, "net": net, "file": file,
                              "path": python.relative_to(dest).as_posix()})


def maia3_command(python: Path, model: Path, net: str) -> list[str]:
    runner = Path(__file__).resolve().with_name("maia3_uci.py")
    # Not resolve() on the Python: on Linux it would leave the environment, following the link.
    return [os.path.abspath(python), str(runner), "--model", f"maia3-{net}", "--checkpoint-path",
            str(model.resolve()), "--use-uci-history", "--device", "cpu", "--multipv", "20"]


# --------------------------------------------------------------------------- commands

def print_list() -> None:
    for name, e in ENGINES.items():
        info = installed_info(name)
        if info:
            state = f"installed ({info['tag']}{', ' + info['net'] if info.get('net') else ''})"
        elif engine_command(name):
            state = "installed (outside .engines/)"
        elif available(name):
            state = f"{e['mb']} MB" + (f", {e['disk']} on disk" if "disk" in e else "")
        else:  # one with a `path` can still be installed another way
            state = "no download, see --help" if e.get("path") else f"not for {system()}"
        print(f"{name:10} {state:30} {e['about']}")
    print("\nMB: about what is downloaded, with the default network. What each is good at: --help")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Download a chess engine into a local folder.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("engine", nargs="?", choices=ENGINES, help="which one")
    ap.add_argument("--dest", type=Path, help="install in this folder instead, of its own (default: .engines/<engine>, where the tools look)")
    ap.add_argument("--tag", help="release tag, e.g. sf_19 (default: latest)")
    ap.add_argument("--net", help="which network: small, medium, large or elite for lc0; 5m, 23m or 79m for maia3")
    ap.add_argument("--build", metavar="TEXT", help="another file of the release: a part of its name")
    ap.add_argument("--force", action="store_true", help="reinstall even if up to date")
    ap.add_argument("--list", action="store_true", help="show the engines, their size, and which are installed")
    ap.add_argument("--which", action="store_true", help="print the engine path and exit")
    ap.add_argument("--check", action="store_true", help="compare installed and latest release")
    ap.add_argument("--remove", action="store_true", help="delete an installed engine")
    opts = ap.parse_args(argv)
    if opts.list:
        print_list()
        return 0
    if not opts.engine:
        ap.error(f"which engine? {', '.join(ENGINES)} (--list shows their size, --help what each is good at)")
    name, dest = opts.engine, opts.dest or ROOT / opts.engine

    try:
        if opts.which:
            command = engine_command(name, dest)
            if not command:
                raise FetchError(missing(name))
            print(command[0])
            return 0
        if opts.check:
            if "repo" not in ENGINES[name]:
                raise FetchError(f"{name} has only one version here, so there is nothing to compare")
            latest = get_release(ENGINES[name]["repo"])["tag_name"]
            current = (installed_info(name, dest) or {}).get("tag")
            print(json.dumps({"installed": current, "latest": latest, "up_to_date": current == latest}))
            return 0
        if opts.remove:
            # A failed install can leave a folder without engine.json. In a --dest it might not be ours.
            if not (installed_info(name, dest) or (not opts.dest and dest.exists())):
                raise FetchError(f"{name} isn't installed in {dest}")
            shutil.rmtree(dest)
            print(f"removed {name}")
            return 0
        # Installing and removing delete what is in the folder, so it must be this engine's own.
        if opts.dest and dest.exists() and any(dest.iterdir()) and not installed_info(name, dest):
            raise FetchError(f"{dest} has other things in it: give a new or empty folder")
        info = install(name, dest, opts.tag, opts.net, opts.build, opts.force)
    except (FetchError, OSError, subprocess.SubprocessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
