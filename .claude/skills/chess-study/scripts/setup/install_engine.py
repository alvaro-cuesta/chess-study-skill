#!/usr/bin/env python3
"""Download a chess engine into a local folder (no system-wide install).

Read first:
- **Ask the user before installing one, with its size**, which --list shows. The exception is stockfish
  on a clearly temporary machine, such as a chat app's: if the answer needs it, install it and say so.
- Say which one: there is no default, here or in the tools that use them (--engine NAME).

Each goes into .cache/engines/<name>/, is checked by having it play a move, and is recorded in
.cache/engines/<name>/engine.json, where the engine tools find it. Standard library only.

Choose by what you want to know. These strengths are what their authors or users say of them, not
something we measured (small trials of our own are noted):

  stockfish     the strongest, and the one Lichess analyzes with, so the evals can be compared.
                For the best moves and lines, and for checking a move or a claim
  maia3         predicts what people of a given rating play, with the chance of each move. One
                model for all ratings (Lichess's; its authors use 600 to 2600). It also predicts
                the mistakes, and doesn't look ahead, so it isn't for judging moves. It
                brings its own Python packages
  lc0           Leela Chess Zero. It learned by playing itself, and looks at far fewer positions
                but judges each better: known for positional play and long-term plans, and weaker
                than Stockfish at short tactics. In a trial on 37 balanced, quiet positions, its
                move was Stockfish's first choice in 21 and among its top five in the rest, both
                on a CPU and with an NVIDIA card: don't count on it for plans that Stockfish misses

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
  Without them, they use the fastest build here if all were benchmarked, or else nvidia for lc0
  and onnx for maia3, and the first network of --list that is installed (maia3 has its own rule, below).
- lc0 has a build for the CPU and one for an NVIDIA graphics card (`nvidia-smi` says if there is
  one). On a GTX 1060, nvidia saw 11 times more than a 6-core CPU, or 5 times once both had
  their best threads (see benchmark_engine.py). It can also search at the same time as
  stockfish: they kept 84% and 89% of their speed, while lc0 on the CPU kept only 41%.
- maia3 has four, which give the same answers (onnx-half, within about half a point of each chance):
    onnx    the default. ONNX Runtime on the processor. It's the only one for Macs with an Intel
            processor, with an older version.
    cpu     PyTorch, also on the processor, and much larger (--list). On some computers it may be faster
            with thousands of positions.
    onnx-half   as onnx, with networks of half the size: 11, 46 and 156 MB. For who wants a larger network
            with a slow connection or little disk. Many processors can't calculate with such numbers and
            have to convert them, so it may be slower.
    nvidia  PyTorch on an NVIDIA graphics card, on Windows and Linux. For thousands of positions
            (eval_many.py, whose --help has the times): the processor is enough for asking about a few. The
            sizes in --list are for a GTX 10 card on Windows, and not measured for others.
  Which is faster depends on the computer, so don't say beforehand: once they are installed, measure
  them with benchmark_engine.py, and the tools use the fastest. onnx, onnx-half and the two of PyTorch
  need different network files: a --net goes to all the builds that are installed, or only to the one in --build.
- lc0's networks: small (the default), medium, large, and elite (taught by the games of strong
  Lichess players instead of its own). The larger ones judge better but see less in the same
  time: on a GTX 1060, medium and large found no better moves than small. Try them on a faster
  card, or with more time.
- maia3's networks: 5m (the default), 23m and 79m. The larger ones are closer to what people play, both to
  play against and to say what people of a rating do. On 5,730 moves of people of every level:

        guessed the move   from 2200 on Lichess   download, all   10,000 positions (6-core CPU)
    5m        54.6%               56.3%                60 MB               0.6 min
    23m       55.2%               59.1%               130 MB               2 min
    79m       55.8%               59.5%               350 MB               6 min

  On a computer used again and again, propose 23m, which has most of the gain, or 79m for the closest. With 5m
  too, thousands of positions can go faster. On a temporary machine, 5m is enough. About one position, all take
  0.1 s or less, so the tools use the largest installed; for many, eval_many.py uses the smallest and says
  how long the others would take.
- --build also takes a part of the name of any other file of the release, and that is then its
  name for the engine tools too.

Notes:
- Without --build or --net, it updates the builds that are installed, and keeps the networks.
- Nothing is installed outside .cache/engines/, which is gitignored, and --remove deletes it. Old
  versions are removed once the new one works. They run with the user's permissions, like any
  program: they come from their authors' own pages, and are checked against a checksum where
  there is one.
- If GitHub refuses the list of releases (Claude's chats do), a first install of stockfish gets
  the version that this skill knows, with its checksum. It says so.
- Stockfish is also found in $STOCKFISH and on PATH. Its "universal" build picks the best CPU
  code path itself. It works without a benchmark, which only
  makes it faster on this computer (benchmark_engine.py).
- lc0 has no download for Linux or macOS. If the user installs it themselves (Homebrew has it),
  `install_engine.py lc0` finds it on PATH and only gets a network. That build is called system.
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
from helptext import from_docstring  # noqa: E402
from engines import (ENGINES, MAIA3_HISTORY_INPUT, ONNX_BUILDS, ROOT, SYSTEM, engine_command, installed,  # noqa: E402
                     installed_info, joined, label, maia3_command, missing, net_for, resolve, start_command)
from network import (DROPPED, USER_AGENT, FetchError, blocked_hint, dropped, http_get_json,  # noqa: E402
                     urlopen)
from paths import need  # noqa: E402

NETWORKS = "networks"  # the folder for them, inside the engine's
# Not a release, so pinned to a commit.
_MAIA3_CODE = "https://github.com/CSSLab/maia3/archive/1e13597c42d4858b7cfd7cfdae01e297263364b2.zip"
_TORCH = "https://download.pytorch.org/whl/"  # and cpu, or the version of CUDA
# The version of ONNX Runtime, and the newest Python that it has packages for. When updating it, see if that changed.
_ONNX_RUNTIME = {"macos-x86-64": ("1.23.2", 13)}  # the last one for it
_ONNX_RUNTIME_ELSEWHERE = ("1.32.0", 14)


# --------------------------------------------------------------------------- choosing a file

def system() -> str:
    machine = platform.machine().lower()
    name = {"darwin": "macos"}.get(platform.system().lower(), platform.system().lower())
    return f"{name}-{ {'amd64': 'x86-64', 'x86_64': 'x86-64', 'aarch64': 'arm64'}.get(machine, machine) }"


def available(name: str) -> bool:
    """Whether it can be installed on this system."""
    e = ENGINES[name]
    return bool(builds_here(name)) or bool("path" in e and shutil.which(e["path"]))


def builds_here(name: str) -> dict:
    """The builds that this system has."""
    here = system()
    return {b: v for b, v in ENGINES[name]["builds"].items()
            if here in v.get("files", v.get("systems", [here])) and here not in v.get("not_on", ())}


def get_release(repo: str, tag: str | None = None) -> dict:
    return http_get_json(f"https://api.github.com/repos/{repo}/releases/{f'tags/{tag}' if tag else 'latest'}")


def known_release(name: str) -> dict:
    """The release in ENGINES, as GitHub would describe it."""
    e = ENGINES[name]
    tag, files = e["known"]
    return {"tag_name": tag, "assets": [
        {"name": f, "browser_download_url": f"https://github.com/{e['repo']}/releases/download/{tag}/{f}",
         "digest": f"sha256:{sha}"} for f, sha in files.items()]}


def candidates(name: str, tag: str | None = None, build: str | None = None, known: bool = True) -> tuple[str, list]:
    """(tag, files to try with the best first), as (address, SHA-256 or None). If GitHub
    doesn't give the list, those of the known release (with `known`), unless another was asked for."""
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
    try:
        release = get_release(e["repo"], tag)
    except FetchError as err:
        if not known or "known" not in e or tag not in (None, e["known"][0]):
            raise
        release = known_release(name)
        print(f"GitHub didn't give the list of releases ({str(err).split(': ')[0]}), so installing "
              f"{release['tag_name']}, the version that this skill knows. There may be a newer one", file=sys.stderr)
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
        resp = urlopen(req)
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
        file = Path(info.get("file", ""))  # without one if it's only for maia3's ONNX_BUILDS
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
                                      *(n["file"] for n in have["nets"].values() if "file" in n)]}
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
        for b in [build] if build else list(have["builds"]) or list(builds_here(name))[:1]:
            there = [n for n, v in have["nets"].items() if net_for(b, v) is not None]
            info = install_maia3(dest, have, b, [net] if net else there or [next(iter(nets))], force)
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
    there = have["builds"].get(build or next(iter(e["builds"])))
    try:  # the known release could be older than what there is
        tag, options = candidates(name, tag, None if build == SYSTEM else build, known=bool(tag) or not there)
    except FetchError as err:
        if tag or not there:
            raise
        raise FetchError(f"{err}\n{name} {there.get('tag')} is still installed") from None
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


def take_history(model: Path, half: bool = False) -> None:
    """Make a converted network of maia3 take the moves before the position.

    As published, it takes only the last position, and a step (a Tile) repeats it in place of the 7 before.
    This gives that step's result another name, so that nobody uses it, and adds an input with the name it
    had. That needs no library: an ONNX file is a Protocol Buffers message, where a name of the same length
    can be written over, and what is added at the end is merged with the rest."""
    def part(number: int, body: bytes) -> bytes:
        return bytes([number << 3 | 2, len(body)]) + body

    name = MAIA3_HISTORY_INPUT.encode()
    result = part(2, name)  # NodeProto.output
    data = model.read_bytes()
    if data.count(result) != 1:
        raise FetchError(f"{model.name} isn't made as expected, so it can't be given the moves before the position")
    shape = part(1, part(2, b"batch_size")) + part(1, bytes([1 << 3, 64])) + part(1, bytes([1 << 3, 96]))  # 8 x 12
    tensor = bytes([1 << 3, 10 if half else 1]) + part(2, shape)  # float16 or float32, what the step gave
    added = part(1, name) + part(2, part(1, tensor))  # ValueInfoProto: its name and type
    model.write_bytes(data.replace(result, part(2, name.replace(b"output", b"unused")))
                      + part(7, part(11, added)))  # ModelProto.graph, GraphProto.input


def install_maia3(dest: Path, have: dict, build: str, nets: list[str], force: bool) -> dict:
    if build not in builds_here("maia3"):
        raise FetchError(f"maia3 has no {build} build for {system()}, only {', '.join(builds_here('maia3'))}")
    onnx = build in ONNX_BUILDS
    # A Python environment can't be moved, so it is made in place.
    venv = dest / {"cpu": "python", "onnx-half": "python-onnx"}.get(build, f"python-{build}")
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def run(*args: str) -> None:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise FetchError(f"{' '.join(args[-4:])} failed: {(r.stderr or r.stdout).strip()[-400:]}")

    def try_it(model: Path, net: str) -> None:
        try:
            check(maia3_command(python, model, net, build))
        except FetchError:
            if all(Path(b["path"]).parts[0] != venv.name for b in have["builds"].values()):
                shutil.rmtree(venv, ignore_errors=True)  # it can be several GB
            raise

    version, newest = _ONNX_RUNTIME.get(system(), _ONNX_RUNTIME_ELSEWHERE)
    test = f"import onnxruntime as o; assert o.__version__ == '{version}'" if onnx else "import maia3, torch"
    works = not force and python.exists() and not subprocess.run(
        [str(python), "-c", test], capture_output=True).returncode
    if onnx and not works and sys.version_info >= (3, newest + 1):
        other = (". Or ask the user about --build cpu, with the same answers but larger (--list has the sizes), which may "
                 "have one for it") if "cpu" in builds_here("maia3") else ""
        raise FetchError(f"on {system()}, maia3's {build} build needs Python 3.11 to 3.{newest}, and this is "
                         f"{platform.python_version()}: run this with one of those, if there is one{other}")
    dest.mkdir(parents=True, exist_ok=True)
    if not works:
        torch = None if onnx else "cpu" if build == "cpu" else torch_for_the_card()
        print(f"installing its Python packages into {dest} ({'about a minute' if onnx else 'a few minutes'})", file=sys.stderr)
        shutil.rmtree(venv, ignore_errors=True)
        run(sys.executable, "-m", "venv", str(venv))
        pip = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
               "--no-cache-dir"]  # pip would keep a copy of it all in the user's cache
        if onnx:
            run(*pip, f"onnxruntime=={version}")
        else:
            # From PyPI, Linux would get the build for graphics cards, which is several GB.
            run(*pip, "torch", *([] if system().startswith("macos") else ["--index-url", _TORCH + torch]))
            run(*pip, _MAIA3_CODE)
    for net in nets:
        if onnx:
            repo, revision, files = ENGINES["maia3"]["onnx"]
            half = build == "onnx-half"
            sha, file = files[build][net], f"maia3-{net}{'-half' if half else ''}.onnx"
            remote = f"maia3-{net}.fp{16 if half else 32}.onnx"
        else:
            _, repo, revision, sha = ENGINES["maia3"]["nets"][net]
            repo, file = f"UofTCSSLab/{repo}", f"maia3-{net}.pt"
            remote = file
        tag = revision[:7]
        there = net_for(build, have["nets"].get(net, {})) or {}
        if not force and there.get("tag") == tag and (dest / file).exists():
            if not works or build not in have["builds"]:
                try_it(dest / file, net)
            else:
                print(f"maia3 {net} is already installed", file=sys.stderr)
            continue
        with tempfile.TemporaryDirectory(dir=dest, ignore_cleanup_errors=True) as tmp:
            new = Path(tmp, file)
            fetch(f"https://huggingface.co/{repo}/resolve/{revision}/{remote}", new, sha)
            if onnx:
                take_history(new, half)
            try_it(new, net)
            new.replace(dest / file)
        info = {"file": file, "tag": tag}
        have["nets"].setdefault(net, {}).update({build: info} if onnx else info)
    have["builds"][build] = {"name": "Maia-3", "path": python.relative_to(dest).as_posix(),
                             "installed": dt.date.today().isoformat()}
    _write(dest, have)
    return installed_info(joined("maia3", build, nets[0]), dest)


def drop_unused_nets(dest: Path, have: dict) -> None:
    """Delete the networks of maia3 in a format that none of its builds uses any more."""
    for net, info in list(have["nets"].items()):
        for b in set(ONNX_BUILDS) & set(info) - set(have["builds"]):
            (dest / info.pop(b)["file"]).unlink(missing_ok=True)
        if "file" in info and set(have["builds"]) <= set(ONNX_BUILDS):
            (dest / info.pop("file")).unlink(missing_ok=True)
            del info["tag"]
        if not info:
            del have["nets"][net]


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
    gone = have["nets"].pop(net) if net else {}
    if build:
        del have["builds"][build]
    alone = next((b for b in have["builds"] if have["nets"] and all(net_for(b, v) is None for v in have["nets"].values())), None)
    if alone:
        raise FetchError(f"{net} is the only network of {name}'s {alone} build, which wouldn't work without it: "
                         "remove that build, or install another network for it first")
    if name == "maia3":
        drop_unused_nets(dest, have)
    _tidy(dest, have)
    for file in (gone.get("file"), *(gone.get(b, {}).get("file") for b in ONNX_BUILDS)):
        if file:
            (dest / file).unlink(missing_ok=True)
    return f"{name}{label(joined(name, build, net))}"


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
                print(f"  {option:8} " + ", ".join(f"{x} ({_state(have, there[x]) if x in there else size})"
                                                   for x, size in sizes.items()))
    print("\nMB: about what is downloaded, on the first line with the default build and network. "
          "What each is good at: --help")


def _state(have: dict, what: dict) -> str:
    """That it's installed, and for which builds if it's a network that not all of them have."""
    some = [b for b in have["builds"] if net_for(b, what) is not None]
    return "installed" if what in have["builds"].values() or len(some) == len(have["builds"]) else f"installed for {', '.join(some)}"


def _size(build: dict) -> str:
    return f"{build.get('mb')} MB" + (f", {build['disk']} MB on disk" if "disk" in build else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    ap.add_argument("engine", nargs="?", choices=ENGINES, help="which one")
    ap.add_argument("--dest", type=Path, help="install in this folder instead, of its own (default: .cache/engines/<engine>, where the tools look)")
    ap.add_argument("--tag", help="release tag, e.g. sf_19 (default: latest)")
    ap.add_argument("--net", help="which network: small, medium, large or elite for lc0; 5m, 23m or 79m for maia3")
    ap.add_argument("--build", metavar="BUILD",
                    help="which build: cpu or nvidia for lc0; onnx, cpu, onnx-half or nvidia for maia3; or a part of the name of another file of the release")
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
    if not (opts.dest or opts.which or opts.check):
        need(chess=False)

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
