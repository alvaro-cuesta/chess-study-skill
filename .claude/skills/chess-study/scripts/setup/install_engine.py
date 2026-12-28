#!/usr/bin/env python3
"""Download a chess engine into a local folder (no system-wide install).

Each goes into .cache/engines/<name>/, is checked by having it play a move, and is recorded in
.cache/engines/<name>/engine.json, where the engine tools find it. Standard library only.

Say which one: there is no default, here or in the tools that use them (--engine NAME). Choose
by what you want to know. These strengths are what their authors or users say of them, not
something we measured (small trials of our own are noted):

  stockfish     the strongest, and the one Lichess analyzes with, so the evals can be compared.
                For the best moves and lines, and for checking a move or a claim
  maia3         predicts what people of a given rating play, with the chance of each move. One
                model for all ratings (Lichess's; its authors use 600 to 2600). It also predicts
                the mistakes, and doesn't look ahead, so it isn't for judging moves. The
                largest: it brings its own Python packages
  lc0           Leela Chess Zero. It learned by playing itself, and looks at far fewer positions
                but judges each better: known for positional play and long-term plans, and weaker
                than Stockfish at short tactics. In a trial on 37 balanced, quiet positions, its
                move was Stockfish's first choice in 21 and among its top five in the rest, both
                on a CPU and with an NVIDIA card

Examples:
  install_engine.py stockfish               # the latest release
  install_engine.py stockfish --tag sf_18   # a specific one
  install_engine.py --list                  # the engines, their configurations and sizes, and
                                            # which are installed
  install_engine.py maia3
  install_engine.py lc0 --build nvidia      # for an NVIDIA graphics card, on Windows
  install_engine.py lc0 --net medium        # one more network
  install_engine.py lc0 --remove            # all of it, or only one --build or --net
  install_engine.py stockfish --which       # print the installed engine's path
  install_engine.py stockfish --check       # see if a newer release exists

Builds and networks (--build, --net):
- They are kept side by side, and each one you install is added to the rest. The engine tools
  take the same options to choose one: eval_position.py ... --engine lc0 --build cpu --net medium.
  Without them, lc0 uses its nvidia build if it's installed and maia3 the one for the CPU, and
  both the first network of --list that is installed.
- lc0 has a build for the CPU and one for an NVIDIA graphics card (`nvidia-smi` says if there is
  one). On a GTX 1060, nvidia saw 11 times more than a 6-core CPU, or 5 times once both had
  their best threads (see benchmark_engine.py). It can also search at the same time as
  stockfish: they kept 84% and 89% of their speed, while lc0 on the CPU kept only 41%.
- maia3 has the same two, nvidia also on Linux. The CPU is enough for asking about positions: an
  answer takes 0.1 s with the 5m network and 0.8 s with 79m. The card is an option for thousands
  of positions: asked about many at once, which no tool does yet, it was about 9 times faster
  than the CPU. The sizes in --list are for a GTX 10 card on Windows, and not measured for others.
- lc0's networks: small (the default), medium, large, and elite (taught by the games of strong
  Lichess players instead of its own). The larger ones judge better but see less in the same
  time: on a GTX 1060, medium and large found no better moves than small. Try them on a faster
  card, or with more time. maia3's, 5m (the default), 23m and
  79m, are each more accurate and slower.
- --build also takes a part of the name of any other file of the release, and that is then its
  name for the engine tools too.

Notes:
- **Ask the user before installing one, with its size**, which --list shows.
- Without --build or --net, it updates the builds that are installed, and keeps the networks.
- Nothing is installed outside .cache/engines/, which is gitignored, and --remove deletes it. Old
  versions are removed once the new one works. They run with the user's permissions, like any
  program: they come from their authors' own pages, and are checked against a checksum where
  there is one.
- Stockfish is also found in $STOCKFISH and on PATH. Its "universal" build picks the best CPU
  code path itself. No benchmark is needed afterward (see benchmark_engine.py).
- lc0 has no download for Linux or macOS. If the user installs it themselves (Homebrew has it),
  `install_engine.py lc0` finds it on PATH and only gets a network. That build is called system.
- maia3 doesn't work on Macs with an Intel processor.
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

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from fetch_game import (DROPPED, USER_AGENT, FetchError, _urlopen, blocked_hint, dropped,  # noqa: E402
                        http_get_json)
from paths import ENGINES as ENGINES_DIR  # noqa: E402

ROOT = ENGINES_DIR
NETWORKS = "networks"  # the folder for them, inside the engine's

_LC0_NETS = "https://storage.lczero.org/files/networks-contrib"
# Not releases, so pinned to a commit.
_ELITE = "https://raw.githubusercontent.com/CallOn84/LeelaNets/8634ba2ca5f259bceba558865f5e1564717d9bd4/Nets/Elite%20Leela"
_MAIA3_CODE = "https://github.com/CSSLab/maia3/archive/1e13597c42d4858b7cfd7cfdae01e297263364b2.zip"
_TORCH = "https://download.pytorch.org/whl/"  # and cpu, or the version of CUDA


def _stockfish(key: str) -> list[str]:
    return [rf"-{key}.*universal", rf"-{key}.*avx2", rf"-{key}.*sse41-popcnt",
            *([] if "x86" in key else [rf"-{key}"])]


# Per engine: `about`, one line for --list; `mb`, roughly what is downloaded by default, and `disk`,
# what it takes there if it's much more; `path`, the program to look for on PATH; `repo`, for
# those that come from a GitHub release.
# `builds` (--build): the first is the one installed by default. `prefer` is the one to use, if it's
# installed, when none is asked for; otherwise, the first. `files` are the files of the release to try on
# each system, best first (maia3 has an installer of its own).
# `nets` (--net): the networks, for engines that come without one, with their size in MB; the
# first is the default.
ENGINES: dict[str, dict] = {
    "stockfish": {"about": "the strongest: best moves and lines, and checking moves", "mb": 110,
                  "repo": "official-stockfish/Stockfish", "path": "stockfish",
                  "builds": {"default": {"mb": 110, "files": {
                      **{k: _stockfish(k) for k in ("windows-x86-64", "windows-arm64", "linux-x86-64",
                                                    "linux-arm64", "linux-riscv64")},
                      "macos-x86-64": _stockfish("macos"), "macos-arm64": _stockfish("macos")}}}},
    "maia3": {"about": "what people of a rating would play, with chances", "mb": 200, "disk": 850,
              "builds": {"cpu": {"mb": 180},
                         "nvidia": {"mb": 2600, "disk": 4400, "systems": ("windows-x86-64", "linux-x86-64")}},
              "nets": {"5m": (21, "Maia3-5M", "b6559de2398d7140b985f28fd2c19fb5e47ddabe",
                              "ba14208b2992d85502f5fb501934abf6aaaeb355e9f3fdf90e326911f562524f"),
                       "23m": (92, "Maia3-23M", "51a0145a8178046f7de23119160b136672deeb2b",
                               "bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569"),
                       "79m": (316, "Maia3-79M", "a107d6ceb7b298cb04ae1da4edffe2939858b894",
                               "3fc6181d5db789b45a15305732148757ae74efa3e0028e81ba335b462dac45c2")}},
    "lc0": {"about": "Leela: learned by itself; another view of quiet positions", "mb": 61,
            "repo": "LeelaChessZero/lc0", "path": "lc0", "prefer": "nvidia",
            "builds": {"cpu": {"mb": 24, "files": {
                           "windows-x86-64": [r"windows-cpu-dnnl\.zip$", r"windows-cpu-openblas\.zip$"]}},
                       "nvidia": {"mb": 582, "disk": 800, "files": {
                           "windows-x86-64": [r"windows-gpu-nvidia-cuda12\.zip$"]}}},
            "nets": {"small": (37, f"{_LC0_NETS}/t1-256x10-distilled-swa-2432500.pb.gz"),
                     "medium": (153, f"{_LC0_NETS}/t3-512x15x16h-distill-swa-2767500.pb.gz"),
                     "large": (191, f"{_LC0_NETS}/BT3-768x15x24h-swa-2790000.pb.gz"),
                     "elite": (9, f"{_ELITE}/Elite-Leela-v2-128x10x8h-1704000.pb.gz")}},
}
SYSTEM = "system"  # the name of a build that was found on PATH


# --------------------------------------------------------------------------- locating

# An engine with its configuration is written "lc0:nvidia:small" (engine:build:network) inside
# the tools, which call it `kind`. What is left out ("lc0", "lc0::small") is chosen here.

def base(kind: str) -> str:
    """The engine, without its configuration."""
    return kind.split(":")[0]


def joined(name: str, build: str | None = None, net: str | None = None) -> str:
    return ":".join((name, build or "", net or "")).rstrip(":")


def parts(kind: str) -> tuple[str, str | None, str | None]:
    name, build, net = (kind.split(":") + ["", ""])[:3]
    return name, build or None, net or None


def installed(name: str, dest: Path | None = None) -> dict:
    """{"builds": {name: info}, "nets": {name: info}}: what engine.json says."""
    try:
        data = json.loads(((dest or ROOT / name) / "engine.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"builds": {}, "nets": {}}
    if "builds" in data:
        return data
    # Before 2026-12-28 there was only one build and one network, in the same record.
    asset = data.get("asset")
    build = next(iter(ENGINES[name]["builds"]))
    if name == "lc0":
        build = SYSTEM if not asset else "nvidia" if "nvidia" in asset else "cpu"
    info = {k: data[k] for k in ("name", "tag", "asset", "path", "installed") if k in data}
    return {"builds": {build: info},
            "nets": {data["net"]: {"file": data["file"], "tag": data["tag"]}} if data.get("net") else {}}


def resolve(kind: str, dest: Path | None = None) -> str | None:
    """The whole configuration, with what was left out filled in, or None if it isn't installed.

    Left out, the build is one installed by the name of its file, else the `prefer` of ENGINES,
    else the first there that is installed. The network is the first in ENGINES too."""
    name, build, net = parts(kind)
    have, nets = installed(name, dest), ENGINES[name].get("nets", {})
    if not build:
        usual = sorted(ENGINES[name]["builds"], key=lambda b: b != ENGINES[name].get("prefer")) + [SYSTEM]
        order = [b for b in reversed(have["builds"]) if b not in usual] + usual
        build = next((b for b in order if b in have["builds"]), None)
    if not net:
        net = next((n for n in nets if n in have["nets"]), None)
    if build not in have["builds"] or (nets and net not in have["nets"]):
        return None
    return joined(name, build, net)


def installed_info(kind: str, dest: Path | None = None) -> dict | None:
    """What is known of an installed engine, in one configuration: name, tag, path, build..."""
    full = resolve(kind, dest)
    if not full:
        return None
    name, build, net = parts(full)
    have = installed(name, dest)
    info = {**have["builds"][build], "build": build}
    if net:
        info.update(net=net, file=have["nets"][net]["file"])
        if name == "maia3":  # its networks are what has versions
            info.update(tag=have["nets"][net]["tag"])
    return info


def engine_command(kind: str, dest: Path | None = None) -> list[str] | None:
    """How to start an engine, or None if it isn't installed in that configuration."""
    name, build, _ = parts(kind)
    if name == "stockfish" and build in (None, "default"):
        env = os.environ.get("STOCKFISH")
        if env and Path(env).exists():
            return [env]
    folder = dest or ROOT / name
    info = installed_info(kind, folder)
    if info and (folder / info["path"]).exists():  # a path on PATH is absolute, and stays as it is
        return start_command(name, folder / info["path"], folder / info["file"] if "file" in info else None,
                             info.get("net"), info["build"])
    found = name == "stockfish" and build in (None, "default") and shutil.which(name)
    return [found] if found else None


def start_command(name: str, program: Path, weights: Path | None, net: str | None,
                  build: str | None = None) -> list[str]:
    if name == "maia3":
        return maia3_command(program, weights, net, build)
    return [str(program.resolve())] + ([f"--weights={weights.resolve()}"] if weights else [])


def label(kind: str) -> str:
    """How to say the configuration, for the engines that have several: " (nvidia, small)"."""
    name, build, net = parts(kind)
    said = [build] if build and (len(ENGINES[name]["builds"]) > 1 or build not in ENGINES[name]["builds"]) else []
    said += [net] if net else []
    return f" ({', '.join(said)})" if said else ""


def missing(kind: str) -> str:
    """What to say when an engine isn't installed, or not in that configuration."""
    name, build, net = parts(kind)
    e, have = ENGINES[name], installed(name)
    options = (f" --build {build}" if build else "") + (f" --net {net}" if net else "")
    if not have["builds"]:
        size = f"{e['mb']} MB to download" + (f", {e['disk']} MB on disk" if "disk" in e else "")
        if options:
            size = f"by default {size}; --list has the size of each build and network"
        return f"{name} isn't installed. Ask the user first ({size}), then run scripts/setup/install_engine.py {name}{options}"
    here = "; ".join(f"{what}: {', '.join(have[k])}" for what, k in (("builds", "builds"), ("networks", "nets")) if have[k])
    return (f"{name} isn't installed as asked ({here}). Ask the user first (--list has the sizes), then run "
            f"scripts/setup/install_engine.py {name}{options}")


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
    return bool(builds_here(name)) or bool(shutil.which(e["path"]))


def builds_here(name: str) -> dict:
    """The builds that this system has."""
    return {b: v for b, v in ENGINES[name]["builds"].items() if system() in v.get("files", v.get("systems", [system()]))}


def get_release(repo: str, tag: str | None = None) -> dict:
    return http_get_json(f"https://api.github.com/repos/{repo}/releases/{f'tags/{tag}' if tag else 'latest'}")


def candidates(name: str, tag: str | None = None, build: str | None = None) -> tuple[str, list]:
    """(tag, files to try with the best first), as (address, SHA-256 or None)."""
    e, here = ENGINES[name], system()
    build = build or next(iter(e["builds"]))
    if build in e["builds"]:
        patterns = e["builds"][build]["files"].get(here, [])
        if not patterns and build != next(iter(e["builds"])):
            raise FetchError(f"{name} has no {build} build for {here}")
    else:
        patterns = [re.escape(build)]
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
        raise FetchError(f"{name} {release['tag_name']} has no file for {here if build in e['builds'] else build}: "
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


def _write(dest: Path, have: dict) -> None:
    (dest / "engine.json").write_text(json.dumps(have, indent=2) + "\n", encoding="utf-8", newline="\n")


def _gather_nets(dest: Path, have: dict) -> None:
    """The networks in their own folder, so that a build can be replaced."""
    for info in have["nets"].values():
        file = Path(info["file"])
        if len(file.parts) > 1 and file.parts[0] != NETWORKS:  # before 2026-12-28, inside the build's
            (dest / NETWORKS).mkdir(exist_ok=True)
            try:
                (dest / file).replace(dest / NETWORKS / file.name)
            except OSError:  # in use
                continue
            info["file"] = f"{NETWORKS}/{file.name}"
    _write(dest, have)


def _tidy(dest: Path, have: dict) -> None:
    """Delete the folders that nothing uses any more."""
    _gather_nets(dest, have)
    used = {Path(p).parts[0] for p in [*(b["path"] for b in have["builds"].values()),
                                      *(n["file"] for n in have["nets"].values())]}
    for old in dest.iterdir():
        if old.is_dir() and old.name not in used:
            shutil.rmtree(old, ignore_errors=True)


def install(name: str, dest: Path | None = None, tag: str | None = None, net: str | None = None,
            build: str | None = None, force: bool = False) -> dict:
    """Add a build, a network or both to what there is, or update the builds there are."""
    e, dest = ENGINES[name], dest or ROOT / name
    nets = e.get("nets", {})
    if net and net not in nets:
        raise FetchError(f"{name} has no --net {net}" + (f": {', '.join(nets)}" if nets else ""))
    have = installed(name, dest)
    want_net = net or (None if have["nets"] else next(iter(nets), None))
    if name == "maia3":
        if tag or build not in (None, *e["builds"]):
            raise FetchError(f"maia3 has only one version here, and its builds are {', '.join(e['builds'])}")
        for b in [build] if build else list(have["builds"]) or ["cpu"]:
            info = install_maia3(dest, have, b, [want_net] if want_net else list(have["nets"]), force)
        return info
    if build == SYSTEM:
        build = None
    builds = [build] if build else [] if net and have["builds"] else list(have["builds"]) or [None]

    done = []
    for b in builds:
        b, new = _install_build(name, dest, have, b, tag, want_net, force)
        done.append(b)
        want_net = None if new else want_net
    if want_net and (force or want_net not in have["nets"]):  # a network for a build that was there
        with tempfile.TemporaryDirectory(dir=dest, ignore_cleanup_errors=True) as tmp:
            weights = _fetch_net(name, want_net, Path(tmp))
            check(start_command(name, dest / have["builds"][done[0] if done else next(iter(have["builds"]))]["path"],
                                weights, want_net))
            _keep_net(dest, have, want_net, weights)
    elif want_net:
        print(f"{name}'s {want_net} network is already installed", file=sys.stderr)
    _tidy(dest, have)
    return installed_info(joined(name, done[0] if done else None, net), dest)


def _fetch_net(name: str, net: str, tmp: Path) -> Path:
    url = ENGINES[name]["nets"][net][1]
    fetch(url, tmp / url.rsplit("/", 1)[1])
    return tmp / url.rsplit("/", 1)[1]


def _keep_net(dest: Path, have: dict, net: str, weights: Path) -> None:
    (dest / NETWORKS).mkdir(exist_ok=True)
    weights.replace(dest / NETWORKS / weights.name)
    have["nets"][net] = {"file": f"{NETWORKS}/{weights.name}"}


def _install_build(name: str, dest: Path, have: dict, build: str | None, tag: str | None, net: str | None,
                   force: bool) -> tuple[str, bool]:
    """Install one build, with a network if one is needed. Returns its name, and whether it's new."""
    e = ENGINES[name]
    tag, options = candidates(name, tag, None if build == SYSTEM else build)
    on_path = None
    if not options:
        on_path = shutil.which(e["path"])
        if not on_path:
            raise FetchError(f"{name} has no download for {system()}; install it another way (Homebrew has it) "
                             "so that it is on PATH, and run this again")
        tag, build = "on PATH", SYSTEM
    build = build or next(iter(e["builds"]))
    current = have["builds"].get(build)
    if current and current.get("tag") == tag and not force and (dest / current["path"]).exists():
        print(f"{name} {tag}{label(joined(name, build))} is already installed", file=sys.stderr)
        return build, False

    dest.mkdir(parents=True, exist_ok=True)
    folder = re.sub(r"[^\w.-]", "_", tag if build == "default" else f"{tag}-{build}")
    with tempfile.TemporaryDirectory(dir=dest, ignore_cleanup_errors=True) as tmp:
        staging, weights = Path(tmp, "unpacked"), None
        if net and (force or net not in have["nets"]):
            weights = _fetch_net(name, net, Path(tmp))
        known = resolve(joined(name, next(iter(have["builds"]), None)), dest)
        play_with = weights or (dest / installed_info(known, dest)["file"] if known and have["nets"] else None)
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
                title = check(start_command(name, exe, play_with, net))
                break
            except FetchError as err:  # e.g. a build that needs a newer processor
                print(f"  {err}", file=sys.stderr)
                problem = err
        else:
            if not on_path:
                raise FetchError(f"no build of {name} runs here: {problem}")
            staging.mkdir()
            exe, asset, title = None, None, check(start_command(name, Path(on_path), play_with, net))
        # Only now that the new one works is the old one touched.
        path = on_path
        if not on_path:
            target = dest / folder
            if target.exists():
                _gather_nets(dest, have)  # one could still be in there
                shutil.rmtree(target)
            path = (target / exe.relative_to(staging)).relative_to(dest).as_posix()
            shutil.move(str(staging), str(target))
        if weights:
            _keep_net(dest, have, net, weights)
    have["builds"][build] = {"name": title, "tag": tag, "asset": asset, "path": path,
                             "installed": dt.date.today().isoformat()}
    _write(dest, have)
    return build, True


def torch_for_the_card() -> str:
    """Which PyTorch suits the NVIDIA graphics card: none has them all."""
    try:
        said = subprocess.run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=30).stdout.split()
        # cu126 is the last for the cards before Turing (7.5), and doesn't know the newest ones.
        return "cu132" if float(said[0]) >= 7.5 else "cu126"
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        raise FetchError("there is no NVIDIA graphics card here, or its driver isn't installed "
                         "(nvidia-smi doesn't answer)") from None


def install_maia3(dest: Path, have: dict, build: str, nets: list[str], force: bool) -> dict:
    if not available("maia3"):
        raise FetchError(f"maia3 doesn't work on {system()}")
    if build not in builds_here("maia3"):
        raise FetchError(f"maia3 has no {build} build for {system()}")
    # A Python environment can't be moved, so it is made in place.
    venv = dest / ("python" if build == "cpu" else f"python-{build}")
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def run(*args: str) -> None:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise FetchError(f"{' '.join(args[-4:])} failed: {(r.stderr or r.stdout).strip()[-400:]}")

    def try_it(model: Path, net: str) -> None:
        try:
            check(maia3_command(python, model, net, build))
        except FetchError:
            if build not in have["builds"]:
                shutil.rmtree(venv, ignore_errors=True)  # it can be several GB
            raise

    works = not force and python.exists() and not subprocess.run(
        [str(python), "-c", "import maia3, torch"], capture_output=True).returncode
    dest.mkdir(parents=True, exist_ok=True)
    if not works:
        torch = "cpu" if build == "cpu" else torch_for_the_card()
        print(f"installing its Python packages into {dest} (a few minutes)", file=sys.stderr)
        shutil.rmtree(venv, ignore_errors=True)
        run(sys.executable, "-m", "venv", str(venv))
        pip = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
               "--no-cache-dir"]  # pip would keep a copy of it all in the user's cache
        # From PyPI, Linux would get the build for graphics cards, which is several GB.
        run(*pip, "torch", *([] if system().startswith("macos") else ["--index-url", _TORCH + torch]))
        run(*pip, _MAIA3_CODE)
    for net in nets:
        _, repo, revision, sha = ENGINES["maia3"]["nets"][net]
        file, tag = f"maia3-{net}.pt", revision[:7]
        if not force and have["nets"].get(net, {}).get("tag") == tag and (dest / file).exists():
            if not works or build not in have["builds"]:
                try_it(dest / file, net)
            else:
                print(f"maia3 {net} is already installed", file=sys.stderr)
            continue
        with tempfile.TemporaryDirectory(dir=dest, ignore_cleanup_errors=True) as tmp:
            new = Path(tmp, file)
            fetch(f"https://huggingface.co/UofTCSSLab/{repo}/resolve/{revision}/{file}", new, sha)
            try_it(new, net)
            new.replace(dest / file)
        have["nets"][net] = {"file": file, "tag": tag}
    have["builds"][build] = {"name": "Maia-3", "path": python.relative_to(dest).as_posix(),
                             "installed": dt.date.today().isoformat()}
    _write(dest, have)
    return installed_info(joined("maia3", build, nets[0]), dest)


def remove(name: str, dest: Path, build: str | None = None, net: str | None = None) -> str:
    """Delete an engine, or only one of its builds or networks. Returns what it was."""
    if not (build or net):
        shutil.rmtree(dest.resolve())
        if os.path.lexists(dest):  # a link to a folder elsewhere, such as another drive
            dest.unlink()
        return name
    have = installed(name, dest)
    for what, kind, key in (("build", "builds", build), ("network", "nets", net)):
        if key and key not in have[kind]:
            raise FetchError(f"{name} has no {key} {what} installed" + (f": {', '.join(have[kind])}" if have[kind] else ""))
        if key and len(have[kind]) == 1:
            raise FetchError(f"{key} is the only {what} of {name}, which wouldn't work without it: "
                             "remove the whole engine, or install another first")
    if build:
        del have["builds"][build]
    file = have["nets"].pop(net)["file"] if net else None
    _tidy(dest, have)
    if file:
        (dest / file).unlink(missing_ok=True)
    return f"{name}{label(joined(name, build, net))}"


def maia3_command(python: Path, model: Path, net: str, build: str | None = None) -> list[str]:
    runner = Path(SCRIPTS, "support", "maia3_uci.py")
    # Not resolve() on the Python: on Linux it would leave the environment, following the link.
    return [os.path.abspath(python), str(runner), "--model", f"maia3-{net}", "--checkpoint-path",
            str(model.resolve()), "--use-uci-history", "--device", "cuda" if build == "nvidia" else "cpu",
            "--multipv", "20"]


# --------------------------------------------------------------------------- commands

def print_list() -> None:
    for name, e in ENGINES.items():
        have = installed(name)
        if have["builds"]:
            info = installed_info(name) or {}
            state = f"installed ({info.get('tag')})"
        elif engine_command(name):
            state = "installed (outside .cache/engines/)"
        elif available(name):
            state = f"{e['mb']} MB" + (f", {e['disk']} on disk" if "disk" in e else "")
        else:  # one with a `path` can still be installed another way
            state = "no download, see --help" if e.get("path") else f"not for {system()}"
        print(f"{name:10} {state:30} {e['about']}")
        if not available(name):
            continue
        # The ones to choose from, for the engines that have several.
        builds = {**builds_here(name), **have["builds"]}
        for option, there, sizes in (
                ("--build", have["builds"], {b: _size(e["builds"].get(b, {})) for b in builds}),
                ("--net", have["nets"], {n: f"{v[0]} MB" for n, v in e.get("nets", {}).items()})):
            if len(sizes) > 1:
                print(f"  {option:8} " + ", ".join(f"{x} ({'installed' if x in there else size})"
                                                   for x, size in sizes.items()))
    print("\nMB: about what is downloaded, on the first line with the default build and network. "
          "What each is good at: --help")


def _size(build: dict) -> str:
    return f"{build.get('mb')} MB" + (f", {build['disk']} MB on disk" if "disk" in build else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Download a chess engine into a local folder.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
    )
    ap.add_argument("engine", nargs="?", choices=ENGINES, help="which one")
    ap.add_argument("--dest", type=Path, help="install in this folder instead, of its own (default: .cache/engines/<engine>, where the tools look)")
    ap.add_argument("--tag", help="release tag, e.g. sf_19 (default: latest)")
    ap.add_argument("--net", help="which network: small, medium, large or elite for lc0; 5m, 23m or 79m for maia3")
    ap.add_argument("--build", metavar="BUILD",
                    help="which build: cpu or nvidia for lc0 and maia3, or a part of the name of another file of the release")
    ap.add_argument("--force", action="store_true", help="reinstall even if up to date")
    ap.add_argument("--list", action="store_true", help="show the engines, their size, and which are installed")
    ap.add_argument("--which", action="store_true", help="print the engine path and exit")
    ap.add_argument("--check", action="store_true", help="compare installed and latest release")
    ap.add_argument("--remove", action="store_true", help="delete an installed engine, or only its --build or --net")
    opts = ap.parse_args(argv)
    if opts.list:
        print_list()
        return 0
    if not opts.engine:
        ap.error(f"which engine? {', '.join(ENGINES)} (--list shows their size, --help what each is good at)")
    name, dest = opts.engine, opts.dest or ROOT / opts.engine

    try:
        if opts.which:
            kind = joined(name, opts.build, opts.net)
            command = engine_command(kind, dest)
            if not command:
                raise FetchError(missing(kind))
            print(command[0])
            return 0
        if opts.check:
            if "repo" not in ENGINES[name]:
                raise FetchError(f"{name} has only one version here, so there is nothing to compare")
            latest = get_release(ENGINES[name]["repo"])["tag_name"]
            tags = sorted({b["tag"] for b in installed(name, dest)["builds"].values()})
            print(json.dumps({"installed": tags[0] if len(tags) == 1 else tags or None, "latest": latest,
                              "up_to_date": tags == [latest]}))
            return 0
        if opts.remove:
            # A failed install can leave a folder without engine.json. In a --dest it might not be ours.
            if not (installed_info(name, dest) or (not opts.dest and dest.exists())):
                raise FetchError(f"{name} isn't installed in {dest}")
            print(f"removed {remove(name, dest, opts.build, opts.net)}")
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
