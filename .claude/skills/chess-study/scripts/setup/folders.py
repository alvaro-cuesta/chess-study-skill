#!/usr/bin/env python3
"""Show where the user's chess and the downloads are kept, or settle it.

Read first:
- It only shows facts: which folders to use is for you to weigh, with the user or without
  (references/FILES.md, "Choosing the folders").
- Chess in two folders: don't choose. Ask the user which one is theirs, and it's remembered (below).

Two folders, which the docs call data/ and .cache/ wherever they are:
- data: games, notes, lessons, players. Small (tens of MB), and can't be got again.
- cache: engines, endgame tables, what was measured on this computer. From 100 MB to about 8 GB
  with everything, and it can be downloaded again.

Examples:
  folders.py                                  # where they are, or what can be chosen here
  folders.py --save                           # settle the proposed ones
  folders.py --save --cache E:/chess-cache    # another one; what you leave out stays, or is the proposed one
  folders.py --here                           # data/ and .cache/ in the current folder
  folders.py --ignore                         # don't use the chess in the current folder: keep the settings

What it says:
- "can't write there" comes from trying to. In a sandbox it may only mean that nobody has
  allowed that folder yet.
- The signs of a temporary machine are only signs: a container can be permanent, and having seen
  none doesn't prove that files stay.
- "Waiting in inbox/" are changes that a session couldn't make, for you to apply. The possible second
  copies go by the name: a note, or a file that the tools write under a fixed name, next to another
  one with the same name and something added. So one of them can be a file of its own: read it
  before you merge it. For both: references/SYNC.md.
- "Only online" are files that a sync app hasn't brought to this disk. The system marks them for some
  apps, such as OneDrive. Google Drive's own disk on Windows doesn't, so there it only says that they could
  be. Saying nothing doesn't prove that they are all here.
- Free space is for the drives that are connected now, without network ones on Windows.

Chess in two folders: the tools that use it stop when the current folder has a data/ with chess that
isn't the one in the settings. Ask the user which one is theirs, and it's remembered:
- the one here, from now on: --save --data data (the other one is ignored from then on)
- the one in the settings: --ignore
- both: settle first which one stays, as above. Then copy into it what it lacks: whole folders of
  games/, players/ and theme/, and the notes in knowledge/ by hand, because each side may have its own.
  After that, lessons.py recount, and player_games.py sync for what the histories lack. Don't delete
  the other one without asking.

Notes:
- --save writes a settings file with a fixed place for this user of the computer, so the tools find
  the folders from anywhere. --here writes none: the tools find them only when they are
  run from this folder, and any settings file goes first.
- $CHESS_STUDY_DATA and $CHESS_STUDY_CACHE go before both, for one command or one session: for
  example, when a sandbox lets you write in the folders but not in the settings.
- If the cache is in a git repository that doesn't ignore it, both leave it out with a .gitignore inside.
  The data folder isn't touched: whether it goes in git is up to the user.
- Games, notes and engines aren't moved. To move them, copy them yourself, settle the new folder, check
  it, and ask before deleting the old one. Maia has to be installed again instead of copied.
- --save does move two small files to where they belong now: the Lichess token, next to the
  settings, and machine.json, to the cache.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
import paths  # noqa: E402

GB = 1024 ** 3


# --------------------------------------------------------------------------- what is proposed

def documents() -> Path | None:
    """The user's Documents folder, which can have another name or be somewhere else."""
    home = Path.home()
    found = home / "Documents"
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                found = Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
        except OSError:
            pass
    elif sys.platform != "darwin":
        try:
            dirs = (Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs").read_text(encoding="utf-8")
            if m := re.search(r'^XDG_DOCUMENTS_DIR="(.+)"', dirs, re.M):
                found = Path(m[1].replace("$HOME", str(home)))
        except (OSError, ValueError):
            pass
    return found if found.is_dir() and found != home else None


def proposed() -> tuple[Path, Path]:
    data = (documents() or Path.home()) / "Chess Study Skill"
    if sys.platform in ("win32", "darwin"):  # macOS may empty ~/Library/Caches by itself
        return data, paths.SETTINGS.parent / "cache"
    return data, Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / paths.NAME


# --------------------------------------------------------------------------- the facts

# os.path and not pathlib to see what exists: pathlib raises PermissionError where a sandbox doesn't
# let us look.

def existing(path: Path) -> Path:
    """The folder itself, or the nearest one above it that exists."""
    path = Path(os.path.abspath(path))
    while not os.path.isdir(path) and path != path.parent:
        path = path.parent
    return path


def can_write(path: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=existing(path)):
            return True
    except OSError:
        return False


def repository(path: Path) -> Path | None:
    path = existing(path)
    return next((p for p in (path, *path.parents) if os.path.exists(p / ".git")), None)


def ignored(path: Path) -> bool:
    """Whether git leaves this folder out of its repository."""
    try:
        return subprocess.run(["git", "check-ignore", "-q", os.path.join(os.path.abspath(path), "x")],
                              cwd=existing(path), stdin=subprocess.DEVNULL, capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def about(path: Path) -> str:
    said = [] if os.path.isdir(path) else ["doesn't exist yet"]
    if paths.has_chess(path):
        # The mark alone means that it was settled, not that there is anything about the user in it.
        said.append("has chess data" if any(p.name != paths.MARK and p.is_file() for p in path.rglob("*"))
                    else "nothing saved in it yet")
    if not can_write(path):
        said.append("can't write there")
    if (repo := repository(path)) and repo == path:
        said.append("a git repository of its own")
    elif repo:
        said.append(f"in the git repository {repo}, " + ("which ignores it" if ignored(path) else "which doesn't ignore it"))
    return f" ({'; '.join(said)})" if said else ""


def drives() -> list[Path]:
    if sys.platform == "win32":
        import ctypes
        fixed, removable = 3, 2
        return [Path(f"{c}:\\") for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                if ctypes.windll.kernel32.GetDriveTypeW(f"{c}:\\") in (fixed, removable)]
    return [Path.home(), *(p for pattern in ("Volumes/*", "mnt/*", "media/*/*", "run/media/*/*")
                           for p in sorted(Path("/").glob(pattern)))]


def free_space(folders: list[Path]) -> list[str]:
    """One line per drive, those of `folders` first."""
    lines, seen = [], set()
    for path in [*map(existing, folders), *drives()]:
        try:
            drive, usage = path.stat().st_dev, shutil.disk_usage(path)
        except OSError:  # an empty card reader
            continue
        if drive not in seen and usage.total:
            seen.add(drive)
            name = path.anchor if sys.platform == "win32" else path
            lines.append(f"{name}  {usage.free / GB:.0f} GB free of {usage.total / GB:.0f}")
    return lines


def temporary_signs(env=os.environ) -> list[str]:
    signs = []
    if Path("/mnt/user-data").is_dir():
        signs.append("/mnt/user-data, which Claude's chats have")
    if env.get("CLAUDE_CODE_REMOTE") == "true":  # Claude's chats have it too (seen on 2026-12-28)
        signs.append("$CLAUDE_CODE_REMOTE, for Claude running in the cloud")
    if env.get("CODESPACES") == "true":
        signs.append("GitHub Codespaces")
    if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists() or env.get("container"):
        signs.append("a container")
    if Path(tempfile.gettempdir()).resolve() in (Path.cwd(), *Path.cwd().parents):
        signs.append("the current folder is inside the one for temporary files")
    return signs


FIXED = re.compile(r".+\.md|(profile|history|meta|theme)\.json|games\.jsonl|source\.pgn|\d{4}-\d\d\.pgn")


def waiting(data: Path) -> tuple[list[str], list[str]]:
    """The notes in inbox/, and the files that a sync app may have made when two places changed the same one.
    Each app adds something else to the name: " (1)", "-MYPC", ".sync-conflict-...", " (conflicted copy...)"."""
    inbox, copies = [], []
    for folder, dirs, files in os.walk(data):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        here = Path(folder).relative_to(data)
        if here.parts[:1] == ("inbox",):
            inbox += [(here / name).as_posix() for name in sorted(files)]
            continue
        originals = [os.path.splitext(name) for name in files if FIXED.fullmatch(name)]
        copies += [(here / name).as_posix() for name in sorted(files)
                   if any(name.endswith(end) and re.match(r"[ ._(-]", name[len(stem):-len(end)])
                          for stem, end in originals if name.startswith(stem))]
    return inbox, copies


def volume(path: Path) -> str:
    """The name of the drive, on Windows."""
    if sys.platform != "win32":
        return ""
    import ctypes
    name = ctypes.create_unicode_buffer(261)
    ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(existing(path).anchor), name, len(name), None, None, None, None, 0)
    return name.value


def not_here(entry: os.DirEntry) -> bool:
    """Whether the system marks a file as not on this disk. Looking at the mark doesn't download it."""
    try:
        found = entry.stat(follow_symlinks=False)
    except OSError:
        return False
    # Windows: FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS and _OFFLINE. macOS: SF_DATALESS, in Python's stat since 3.13.
    return bool(getattr(found, "st_file_attributes", 0) & 0x401000 or
                sys.platform == "darwin" and getattr(found, "st_flags", 0) & 0x40000000)


def only_online(data: Path) -> str:
    """What to say about files that a sync app may not have brought here, if anything."""
    if volume(data) == "Google Drive":
        return "on Google Drive's disk: its files can be only online, and nothing here says which ones are"
    total = away = 0
    folders = [data]
    while folders:
        try:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
                    else:
                        total, away = total + 1, away + not_here(entry)
        except OSError:
            continue
    return f"{away} of its {total} files are only online" if away else ""


def has_remote(data: Path) -> bool:
    """Whether it's a git repository of its own that is also somewhere else."""
    if repository(data) != existing(data):
        return False
    try:
        return bool(subprocess.run(["git", "remote"], cwd=data, stdin=subprocess.DEVNULL, capture_output=True,
                                   timeout=20).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return False


def report() -> None:
    how = {"environment": "by $CHESS_STUDY_DATA and $CHESS_STUDY_CACHE", "settings": f"in {paths.SETTINGS}",
           "here": "by what is in the current folder, without a settings file: from another folder, the tools won't find it"}
    print(f"Settled {how[paths.HOW]}:" if paths.HOW else "Not settled yet. Proposed:")
    data, cache = map(Path, map(os.path.abspath, (paths.DATA, paths.CACHE))) if paths.HOW else proposed()
    print(f"  data/   = {data}{about(data)}\n  .cache/ = {cache}{about(cache)}")
    if not can_write(paths.SETTINGS):
        print(f"The settings file can't be written: {paths.SETTINGS}")
    if paths.OTHER:
        print(f"\nNOT CLEAR: {paths.conflict()}")
    elif paths.HOW and paths.has_chess(paths.HERE[0]) and not paths.same(paths.HERE[0], data):
        print(f"Not used: {os.path.abspath(paths.HERE[0])} has chess too")
    if paths.HOW and paths.has_engines(paths.HERE[1]) and not paths.same(paths.HERE[1], cache):
        print(f"Not used: {os.path.abspath(paths.HERE[1])} has engines too (to use them: --save --cache .cache)")
    inbox, copies = waiting(data) if paths.HOW else ([], [])
    if inbox:
        print("\nWaiting in inbox/, to read with the notes and apply:", *inbox, sep="\n  ")
    if copies:
        print("\nPossible second copies from a sync app, which the tools ignore or count twice:", *copies, sep="\n  ")
    online = only_online(data) if paths.HOW else ""
    if online:
        print(f"\ndata/ is {online}" if online.startswith("on ") else f"\ndata/: {online}")
    print("\nFree space:", *free_space([data, cache]), sep="\n  ")
    signs = temporary_signs()
    print(f"\nSigns of a temporary machine: {'; '.join(signs) or 'none seen'}")
    repo = repository(Path.cwd())
    said = [f"in the git repository {repo}" if repo else "not in a git repository"]
    if not can_write(Path.cwd()):
        said.append("can't write there")
    print(f"Current folder: {Path.cwd()} ({'; '.join(said)})")
    print("\nBefore you save anything in this session, read references/FILES.md: "
          + ("the names and formats of what is saved" if paths.HOW in ("environment", "settings") else
             "how to choose the folders, and the names and formats of what is saved"))
    if signs:
        print("Before you use their notes or save, if this is a temporary machine, read references/SYNC.md too: "
              "they may have a shared copy, in cloud storage or in a git repository that you can reach")
    elif inbox or copies or online or paths.HOW and has_remote(data):
        print("Before you use their notes, read references/SYNC.md too: "
              + ("how to apply what is waiting" if inbox or copies else "what to do about files that are only online" if online
                 else "data/ is shared with git, so pull first, and commit and push what you save, without asking"))


# --------------------------------------------------------------------------- settling it

def make(data: Path, cache: Path) -> None:
    skill = Path(SCRIPTS).resolve().parent
    for folder in (data, cache):
        if skill in folder.resolve().parents:
            raise ValueError(f"{folder.resolve()} is in the skill's own folder, which an update replaces. "
                             "Run this from another folder, or give another one")
    for folder in (data, cache):
        folder.mkdir(parents=True, exist_ok=True)
        if not can_write(folder):
            raise OSError(f"can't write in {folder}")
    if not paths.has_chess(data):
        (data / paths.MARK).write_text("The chess-study skill keeps the user's chess in this folder.\n", encoding="utf-8",
                                       newline="\n")
    if repository(cache) and not ignored(cache):  # it's large, and may have the Lichess token
        (cache / ".gitignore").write_text("*\n", encoding="utf-8", newline="\n")


def move(old: Path, new: Path) -> None:
    if old.is_file() and not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.move(old, new)
        print(f"moved {old} to {new}")


def write_settings(data: Path, cache: Path, ignored_ones: list[str]) -> None:
    ignored_ones = [p for p in dict.fromkeys(ignored_ones) if not paths.same(Path(p), data)]
    paths.SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    tmp = paths.SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps({"data": str(data), "cache": str(cache), **({"ignored": ignored_ones} if ignored_ones else {})},
                              indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, paths.SETTINGS)


def ignore() -> None:
    if not paths.OTHER:
        raise ValueError("there is nothing to ignore: the current folder has no other chess than what is in use")
    saved = paths.saved_settings()
    write_settings(Path(saved["data"]), Path(saved["cache"]), [*saved.get("ignored", []), str(paths.OTHER)])
    print(f"{paths.OTHER} won't be used, and is left as it is. In use: {saved['data']}")


def save(data: str | None, cache: str | None) -> None:
    if paths.PROBLEM and not data:  # leaving it out would start an empty one, as if there had been nothing
        raise ValueError(f"{paths.PROBLEM}: say with --data which folder it is now")
    default = (paths.DATA, paths.CACHE) if paths.HOW else proposed()
    data, cache = (Path(os.path.abspath(os.path.expanduser(given or usual))) for given, usual in zip((data, cache), default))
    if data == cache or data in cache.parents or cache in data.parents:
        raise ValueError("one can't be inside the other: the cache can be deleted, and the data can't")
    ignored_ones = [] if paths.HOW != "settings" else paths.saved_settings().get("ignored", [])
    if paths.HOW in ("settings", "here") and paths.has_chess(paths.DATA):  # used until now, and not anymore
        ignored_ones.append(os.path.abspath(paths.DATA))
    make(data, cache)
    write_settings(data, cache, ignored_ones)
    print(f"data/   = {data}\n.cache/ = {cache}\nsaved in {paths.SETTINGS}")
    move(paths.OLD_TOKEN, paths.SETTINGS.parent / "secrets" / paths.TOKEN.name)
    move(paths.OLD_MACHINE, cache / paths.MACHINE.name)
    for old, new in ((paths.DATA, data), (paths.CACHE, cache)):
        if paths.HOW and Path(os.path.abspath(old)) != new and old.is_dir():
            print(f"note: what is in {os.path.abspath(old)} is still there, and the tools don't look in it now")
    if os.environ.get("CHESS_STUDY_DATA") or os.environ.get("CHESS_STUDY_CACHE"):
        print("note: $CHESS_STUDY_DATA or $CHESS_STUDY_CACHE is set, and goes before these settings")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--save", action="store_true", help="settle the folders for this user of the computer")
    how.add_argument("--here", action="store_true", help="use data/ and .cache/ in the current folder, without a settings file")
    how.add_argument("--ignore", action="store_true",
                     help="keep the folder in the settings, and don't ask again about the chess in the current one")
    ap.add_argument("--data", metavar="DIR", help="with --save: the folder for the user's chess")
    ap.add_argument("--cache", metavar="DIR", help="with --save: the folder for the downloads")
    sys.stdout.reconfigure(encoding="utf-8")
    opts = ap.parse_args(argv)
    if (opts.data or opts.cache) and not opts.save:
        ap.error("--data and --cache go with --save")
    try:
        if opts.save:
            save(opts.data, opts.cache)
        elif opts.ignore:
            ignore()
        elif opts.here:
            if os.path.exists(paths.SETTINGS):
                raise ValueError(f"{paths.SETTINGS} goes first. To use this folder from everywhere: "
                                 "--save --data data --cache .cache")
            make(*paths.HERE)
            print(f"data/ and .cache/ are in {Path.cwd()}: always run the tools from there")
        else:
            report()
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
