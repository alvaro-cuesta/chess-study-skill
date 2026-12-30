#!/usr/bin/env python3
"""Keep the agents of run.py away from the user's files. Claude Code runs it as a hook (run.py writes its settings).

When a session starts, it gives the agent's commands an empty home folder, person/ in the run's folder. Before each
command or file tool, it refuses the ones that name a place of the user's: the real home folder, this repository,
other drives and other runs. The agent's Python (OUT/python, made by run.py) also asks it about each file that it
opens and each folder that it lists, with an audit hook, so a path that a script works out is refused too.

It stops an agent that looks around, not one that wants to get out. Left open: a way up with ".." in cat, ls and
other programs, asking Python only whether a file exists, and python -S.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = Path.home()  # when the agent's Python imports this, it's the one in $EVAL_HOME
# A path from the top, in a command: C:\x, C:/x, /c/x or /x, but not the end of a link or of another path.
PATHS = re.compile(r"""(?<![\w./\\:~-])(?:[A-Za-z]:[\\/]|/)[^\s"'`|;&<>()*?$,]*""")


def places(run: Path, transcript: str | None) -> dict[Path, bool]:
    """Which places it may use. The deepest one that a path is in decides, and what is in none of them is allowed."""
    out = run.parent.parent
    found = {Path(os.environ.get("EVAL_HOME", HOME)): False, REPO: False, Path(tempfile.gettempdir()): True,
             Path(sys.prefix): True, Path(sys.base_prefix): True, out.parent: False, out / "python": True, run: True}
    if transcript:  # long outputs are saved next to it, for the agent to read
        found[Path(transcript).with_suffix("")] = True
    return {path.resolve(): allowed for path, allowed in found.items()}


def allowed(path: str, cwd: str, rules: dict[Path, bool]) -> bool:
    if os.name == "nt" and (drive := re.match(r"/([A-Za-z])(/|$)", path)):  # as Git Bash writes them
        path = f"{drive[1]}:/{path[3:]}"
    full = Path(cwd, path).resolve()
    inside = [place for place in rules if full.is_relative_to(place)]
    if inside:
        return rules[max(inside, key=lambda place: len(place.parts))]
    if os.name == "nt":
        return full.drive.lower() == HOME.drive.lower() or not re.match("[A-Za-z]:", full.drive)
    return not any(full.is_relative_to(other) for other in ("/mnt", "/media", "/Volumes"))


def refused(tool: str, given: dict, cwd: str, rules: dict[Path, bool]) -> str | None:
    """The first path that it may not use."""
    if tool in ("Bash", "PowerShell"):
        named = PATHS.findall(given.get("command", ""))
    else:
        named = [given[key] for key in ("file_path", "path", "notebook_path") if given.get(key)]
        if tool == "Glob" and os.path.isabs(given.get("pattern", "")):
            named.append(re.split(r"[*?\[{]", given["pattern"])[0])
    return next((path for path in named if not allowed(path, cwd, rules)), None)


def home(person: Path) -> dict[str, str]:
    return {"HOME": person.as_posix(), "USERPROFILE": str(person), "APPDATA": str(person / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(person / "AppData" / "Local"), "XDG_CONFIG_HOME": (person / ".config").as_posix(),
            "XDG_DATA_HOME": (person / ".local" / "share").as_posix(), "XDG_CACHE_HOME": (person / ".cache").as_posix()}


def watch() -> None:
    """Called when the agent's Python starts: from here on, it can't open what is refused."""
    if "EVAL_RUN" not in os.environ:
        return
    rules = places(Path(os.environ["EVAL_RUN"]), os.environ.get("EVAL_TRANSCRIPT"))
    ask = lru_cache(maxsize=None)(lambda path, cwd: allowed(path, cwd, rules))

    def hook(event: str, args: tuple) -> None:
        if event in ("open", "os.listdir", "os.scandir", "os.mkdir", "os.remove", "os.rename", "os.rmdir"):
            for path in args[:2 if event == "os.rename" else 1]:
                if isinstance(path, (str, bytes, os.PathLike)) and not ask(os.fsdecode(path), os.getcwd()):
                    raise PermissionError(f"{os.fsdecode(path)} is outside the folders of this session")

    sys.addaudithook(hook)


def main() -> None:
    run, event = Path(sys.argv[1]).resolve(), json.loads(sys.stdin.buffer.read())
    if event["hook_event_name"] == "SessionStart":
        given = home(run / "person") | {"EVAL_RUN": str(run), "EVAL_HOME": str(HOME), "EVAL_TRANSCRIPT": event.get("transcript_path", "")}
        programs = (run.parent.parent / "python" / ("Scripts" if os.name == "nt" else "bin")).as_posix()
        if os.name == "nt":  # as Git Bash needs it in PATH, where ":" separates
            programs = f"/{programs[0].lower()}{programs[2:]}"
        with open(os.environ["CLAUDE_ENV_FILE"], "a", encoding="utf-8", newline="\n") as f:
            f.writelines(f"export {name}={shlex.quote(value)}\n" for name, value in given.items())
            f.write(f'export PATH={shlex.quote(programs)}:"$PATH"\n')
        return
    path = refused(event["tool_name"], event["tool_input"], event["cwd"], places(run, event.get("transcript_path")))
    if path:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": f"{path} is outside the folders of this session"}}))


if __name__ == "__main__":
    main()
