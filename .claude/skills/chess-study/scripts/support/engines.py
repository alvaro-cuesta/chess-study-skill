"""The engines and endgame tables that can be installed, which ones are, and how to start them
(not a command-line tool). install_engine.py and install_syzygy.py install them.

Standard library only.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from paths import HERE
from paths import ENGINES as ROOT
from paths import same

_LC0_NETS = "https://storage.lczero.org/files/networks-contrib"
# Not a release, so pinned to a commit.
_ELITE = "https://raw.githubusercontent.com/CallOn84/LeelaNets/8634ba2ca5f259bceba558865f5e1564717d9bd4/Nets/Elite%20Leela"


def _stockfish(key: str) -> list[str]:
    return [rf"-{key}.*universal", rf"-{key}.*avx2", rf"-{key}.*sse41-popcnt",
            *([] if "x86" in key else [rf"-{key}"])]


# Per engine: `about`, one line for --list; `mb`, roughly what is downloaded by default, and `disk`,
# what it takes there if it's much more; `path`, the program to look for on PATH; `repo`, for
# those that come from a GitHub release; `known`, one of those releases and the SHA-256 of its
# files, to install when GitHub doesn't give the list (GitHub shows them in the release's page).
# `builds` (--build): the first is the one installed by default. `prefer` is the one to use, if it's
# installed, when none is asked for; otherwise, the first. `files` are the files of the release to try on
# each system, best first (maia3 has an installer of its own). Without `files` or `systems`, it's for all but `not_on`.
# `nets` (--net): the networks, for engines that come without one, with their size in MB; the
# first is the default. `larger_for_one`: for one position, take the largest that is installed
# instead, because it's better and still quick. `onnx` is the same networks for maia3's ONNX_BUILDS, which
# need them in another format: where they come from, and the SHA-256 of each.
ENGINES: dict[str, dict] = {
    "stockfish": {"about": "the strongest: best moves and lines, and checking moves", "mb": 110,
                  "repo": "official-stockfish/Stockfish", "path": "stockfish",
                  "builds": {"default": {"mb": 110, "files": {
                      **{k: _stockfish(k) for k in ("windows-x86-64", "windows-arm64", "linux-x86-64",
                                                    "linux-arm64", "linux-riscv64")},
                      "macos-x86-64": _stockfish("macos"), "macos-arm64": _stockfish("macos")}}},
                  "known": ("sf_19", {
                      "stockfish-windows-x86-64-universal.zip":
                          "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7",
                      "stockfish-windows-arm64-universal.zip":
                          "8372ad3f0d7276deb2c70f801f541ec7db463219fc6d9c7592864e542aa4f401",
                      "stockfish-linux-x86-64-universal.tar.gz":
                          "9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f",
                      "stockfish-linux-arm64-universal.tar.gz":
                          "fe26cfd1d9db4c8af3d21e24d9ff34cacb31c1f940085a7583da11796f2bac01",
                      "stockfish-linux-riscv64-universal.tar.gz":
                          "d4b4d118c003bc669a939d9fb208e3ef6b367730fd79a70dbc278b18475df3d1",
                      "stockfish-macos-universal.tar.gz":
                          "a1f0e3bcc5a6927a11fe6fc8e54a779754645f3c2bae2cf13420fd1957adaa77"})},
    "maia3": {"about": "what people of a rating would play, with chances", "mb": 60, "disk": 170,
              "larger_for_one": True,
              "builds": {"onnx": {"mb": 40, "disk": 150},
                         "cpu": {"mb": 180, "disk": 830, "not_on": ("macos-x86-64",)},  # PyTorch no longer supports it
                         "onnx-half": {"mb": 40, "disk": 150},
                         "nvidia": {"mb": 2600, "disk": 4400, "systems": ("windows-x86-64", "linux-x86-64")}},
              "nets": {"5m": (21, "Maia3-5M", "b6559de2398d7140b985f28fd2c19fb5e47ddabe",
                              "ba14208b2992d85502f5fb501934abf6aaaeb355e9f3fdf90e326911f562524f"),
                       "23m": (92, "Maia3-23M", "51a0145a8178046f7de23119160b136672deeb2b",
                               "bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569"),
                       "79m": (316, "Maia3-79M", "a107d6ceb7b298cb04ae1da4edffe2939858b894",
                               "3fc6181d5db789b45a15305732148757ae74efa3e0028e81ba335b462dac45c2")},
              "onnx": ("bqrio/maia3-onnx", "923df9a2e9396b54a09b168bb858ebbd5e5b76bc", {
                  "onnx": {"5m": "02944645ab2454f628aa814887e5d4bdcd1b4f58b1aed6cfdbd1bbfbc55b7e4a",
                           "23m": "b0469eda3eba7b934de4c7356768f0dc4fd640aa45ae5df031cd1efd6b63545d",
                           "79m": "fbdf7d32b41184c1fb6f352ed901c4cf1b60e93a71b6708c5e9e4c7ca0805c04"},
                  "onnx-half": {"5m": "ca22fc3031975932e693f9758149302efc177749165443ed52de828add8864fa",
                                "23m": "c093e4c54ead1ca51a4a52135c0f21f64b8639a0469d128fea0d0cdeb6fac1c7",
                                "79m": "f0a383dbca0223dd9101bcc45a4094aaecfa45d535fc89b0064cdbbe30f06243"}})},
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
ONNX_BUILDS = ("onnx", "onnx-half")  # of maia3: the same program, with networks of their own each
MAIA3_HISTORY_INPUT = "/Tile_output_0"  # in maia3's onnx networks (install_engine.py, take_history)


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
    build = "cpu" if name == "maia3" else next(iter(ENGINES[name]["builds"]))
    if name == "lc0":
        build = SYSTEM if not asset else "nvidia" if "nvidia" in asset else "cpu"
    info = {k: data[k] for k in ("name", "tag", "asset", "path", "installed") if k in data}
    return {"builds": {build: info},
            "nets": {data["net"]: {"file": data["file"], "tag": data["tag"]}} if data.get("net") else {}}


def net_for(build: str | None, net: dict) -> dict | None:
    """The file and the version of a network (as in installed()) that a build can use, or None if it isn't
    installed for it. maia3's ONNX_BUILDS have their own, inside the same record."""
    if build in ONNX_BUILDS:
        return net.get(build)
    return None if net and not set(net) - set(ONNX_BUILDS) else net


def resolve(kind: str, dest: Path | None = None) -> str | None:
    """The whole configuration, with what was left out filled in, or None if it isn't installed.

    Left out, the build is one installed by the name of its file, else the `prefer` of ENGINES,
    else the first there that is installed. The network is the first in ENGINES too. Only those that
    go together: a network may be installed for some of the builds."""
    name, build, net = parts(kind)
    have, nets = installed(name, dest), ENGINES[name].get("nets", {})
    usual = sorted(ENGINES[name]["builds"], key=lambda b: b != ENGINES[name].get("prefer")) + [SYSTEM]
    order = [build] if build else [b for b in reversed(have["builds"]) if b not in usual] + usual
    for b in order:
        if b not in have["builds"]:
            continue
        if not nets:
            return joined(name, b)
        for n in [net] if net else nets:
            if n in have["nets"] and net_for(b, have["nets"][n]) is not None:
                return joined(name, b, n)
    return None


def installed_info(kind: str, dest: Path | None = None) -> dict | None:
    """What is known of an installed engine, in one configuration: name, tag, path, build..."""
    full = resolve(kind, dest)
    if not full:
        return None
    name, build, net = parts(full)
    have = installed(name, dest)
    info = {**have["builds"][build], "build": build}
    if net:
        found = net_for(build, have["nets"][net])
        info.update(net=net, file=found["file"])
        if name == "maia3":  # its networks are what has versions
            info.update(tag=found["tag"])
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


def maia3_command(python: Path, model: Path, net: str, build: str | None = None) -> list[str]:
    # Not resolve() on the Python: on Linux it would leave the environment, following the link.
    if build in ONNX_BUILDS:
        return [os.path.abspath(python), str(Path(__file__).resolve().with_name("maia3_onnx.py")), str(model.resolve()),
                *(["--half"] if build == "onnx-half" else [])]
    runner = Path(__file__).resolve().with_name("maia3_uci.py")
    return [os.path.abspath(python), str(runner), "--model", f"maia3-{net}", "--checkpoint-path",
            str(model.resolve()), "--use-uci-history", "--device", "cuda" if build == "nvidia" else "cpu",
            "--multipv", "20"]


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
        there = HERE[1] / "engines" / name
        if (there / "engine.json").is_file() and not same(there, ROOT / name):
            return (f"{name} isn't in the cache in use, but it is in {os.path.abspath(HERE[1])}. To use that cache instead of "
                    f"downloading it again: scripts/setup/folders.py --save --cache .cache, from this same folder")
        size = f"{e['mb']} MB to download" + (f", {e['disk']} MB on disk" if "disk" in e else "")
        if options:
            size = f"by default {size}; --list has the size of each build and network"
        unless = ", unless this machine is clearly temporary" if name == "stockfish" else ""
        return f"{name} isn't installed. Ask the user first ({size}){unless}, then run scripts/setup/install_engine.py {name}{options}"
    here = "; ".join(f"{what}: {', '.join(have[k])}" for what, k in (("builds", "builds"), ("networks", "nets")) if have[k])
    return (f"{name} isn't installed as asked ({here}). Ask the user first (--list has the sizes), then run "
            f"scripts/setup/install_engine.py {name}{options}")


# --------------------------------------------------------------------------- endgame tables

SYZYGY = ROOT / "syzygy"
SYZYGY_TABLES = "3-4-5"  # folder under SYZYGY holding the table files


def syzygy_manifest(dest: Path = SYZYGY) -> dict:
    try:
        return json.loads((dest / "syzygy.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_syzygy(dest: Path | str = SYZYGY) -> str | None:
    """Absolute path of the installed tables, for the engine's SyzygyPath, or None."""
    dest = Path(dest)
    info = syzygy_manifest(dest)
    path = dest / info.get("path", SYZYGY_TABLES)
    if info.get("installed") and path.is_dir() and any(path.glob("*.rtbw")):
        return str(path.resolve())
    return None


def syzygy_status(dest: Path | str = SYZYGY) -> str:
    """'installed', 'declined' or 'missing'."""
    if find_syzygy(dest):
        return "installed"
    return "declined" if syzygy_manifest(Path(dest)).get("declined") else "missing"
