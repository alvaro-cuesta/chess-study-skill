"""Where everything is kept (not a command-line tool; setup/folders.py shows and changes it).

The data folder is the user's: worth keeping, and all of it can be copied or put in git. The cache
is what the tools need and can get again: engines, what was measured on this computer, the live
board's state. The docs call them data/ and .cache/, wherever they are. Each one is, in this order:

1. what $CHESS_STUDY_DATA or $CHESS_STUDY_CACHE says;
2. what the settings file says. It has a fixed place for each user of the computer, so the
   folders are found from anywhere;
3. data/ and .cache/ in the current folder, if there is chess in them already.

With none of them nothing is settled: the tools can read, and find nothing, but need() stops
the ones that would save something.

If the settings say one data folder and the current folder has another with chess in it, the tools
that use the user's chess stop, even to read (check()): with half the lessons, an answer can be
wrong. The user's choice is remembered in the settings. Two caches are no problem: nothing in them
can be lost.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

if sys.version_info < (3, 11):  # what python-chess needs, in vendor/. Every tool loads this file
    sys.exit("error: this needs Python 3.11 or later, and this is " + ".".join(map(str, sys.version_info[:2])))

NAME = "chess-study-skill"


def settings_folder(env=os.environ, platform: str = sys.platform) -> Path:
    """Windows: not Roaming, because the settings are paths of this computer."""
    if platform == "win32":
        return Path(env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / NAME
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / NAME
    return Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config") / NAME


MARK = ".chess-study"  # folders.py leaves this file in a data folder, which starts empty


def has_chess(data: Path) -> bool:
    """Whether it is a data folder of this skill, by its files: others may be called data/ too."""
    try:
        return any((data / name).is_file() for name in (
            MARK, "knowledge/profile.json", "knowledge/lessons.md")) or any(
            next(data.glob(pattern), None) for site in ("lichess", "chesscom") for pattern in (
                f"games/{site}-*/source.pgn", f"players/{site}-*/profile.json", f"players/{site}-*/games.jsonl")) or any(
            next(data.glob(f"games/{kind}-*/*.pgn"), None) for kind in ("pgn", "position"))
    except OSError:
        return False


def has_engines(cache: Path) -> bool:
    try:
        return next(cache.glob("engines/*/engine.json"), None) is not None
    except OSError:
        return False


def same(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


HERE = Path("data"), Path(".cache")
SETTINGS = settings_folder() / "settings.json"
PROBLEM: str | None = None  # why what is settled can't be used
OTHER: Path | None = None  # another data folder with chess, in the current folder


def saved_settings() -> dict:
    """{"data": path, "cache": path, "ignored": [data folders that the user said not to use]}"""
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def _find() -> tuple[Path, Path, str | None]:
    """(data, cache, how it was settled: "environment", "settings", "here" or None)"""
    global PROBLEM, OTHER
    env = os.environ.get("CHESS_STUDY_DATA"), os.environ.get("CHESS_STUDY_CACHE")
    if all(env):
        return Path(env[0]), Path(env[1]), "environment"
    try:
        saved = saved_settings()
        found, how = (Path(saved["data"]), Path(saved["cache"])), "settings"
        if not env[0]:
            # Not is_dir(), which raises PermissionError if a sandbox doesn't let us look.
            if not os.path.isdir(found[0]):
                PROBLEM = (f"the data folder, {found[0]}, isn't there or can't be read. Is its drive connected, was it moved, "
                           f"or is this a sandbox that has to allow it? "
                           f"(settled in {SETTINGS})")
            if has_chess(HERE[0]) and not any(same(HERE[0], Path(p)) for p in (found[0], *saved.get("ignored", []))):
                OTHER = Path(os.path.abspath(HERE[0]))
    except (FileNotFoundError, PermissionError):  # a sandbox may not let us look
        found, how = HERE, "here" if has_chess(HERE[0]) or has_engines(HERE[1]) else None
    except (OSError, ValueError, KeyError, TypeError) as e:
        found, how = HERE, None
        PROBLEM = f"{SETTINGS} can't be read ({type(e).__name__})"
    return Path(env[0] or found[0]), Path(env[1] or found[1]), how


DATA, CACHE, HOW = _find()
if PROBLEM:
    print(f"warning: {PROBLEM}", file=sys.stderr)


def summary(data: Path) -> str:
    """What is in a data folder, to tell it from another one."""
    studied = sum(1 for p in data.glob("games/*") if p.is_dir())
    played = 0
    for index in data.glob("players/*/games.jsonl"):
        with open(index, "rb") as f:
            played += sum(1 for line in f if line.strip())
    times = [p.stat().st_mtime for p in data.rglob("*") if p.is_file() and ".git" not in p.parts]
    last = f"last changed {dt.datetime.fromtimestamp(max(times)):%Y-%m-%d %H:%M}" if times else "empty"
    return f"{studied} games studied, {played:,} in histories, {last}"


def conflict() -> str:
    return (f"there is chess in two folders, and the user has to say which one to use:\n"
            f"  {OTHER} (the current folder): {summary(OTHER)}\n"
            f"  {DATA} (in the settings): {summary(DATA)}\n"
            "Ask them, and settle it from this same folder with scripts/setup/folders.py: --save --data data for the first, "
            "--ignore for the second. Both are remembered. To combine them, see its --help")


def check() -> None:
    """Call it before reading the user's chess: it ends the tool if that could be the wrong one."""
    if PROBLEM:
        sys.exit(f"error: {PROBLEM}. Ask the user, and settle it with scripts/setup/folders.py")
    if OTHER:
        sys.exit(f"error: {conflict()}")


def need(chess: bool = True) -> None:
    """Call it before saving anything: it ends the tool if there is no folder settled for it.
    With chess=False, for what only goes in the cache, two data folders are no obstacle."""
    if chess or PROBLEM:
        check()
    if not HOW:
        sys.exit("error: it isn't settled yet where to keep the user's chess and the downloads. Run "
                 "scripts/setup/folders.py, which shows the choices, and read references/FILES.md, which says how to choose")


GAMES = DATA / "games"
KNOWLEDGE = DATA / "knowledge"
PLAYERS = DATA / "players"
ENGINES = CACHE / "engines"
BOARD = CACHE / "board"
DATABASES = CACHE / "databases"
# Next to the settings, which only this user can read: the cache may be on a shared drive.
SECRETS = (SETTINGS.parent if HOW == "settings" else CACHE) / "secrets"

PROFILE = KNOWLEDGE / "profile.json"
TOKEN = SECRETS / "lichess_token"
MACHINE = CACHE / "machine.json"
# Where they were before 2026-12-28. folders.py --save moves them.
OLD_TOKEN = CACHE / "secrets" / "lichess_token"
OLD_MACHINE = KNOWLEDGE / "machine.json"
