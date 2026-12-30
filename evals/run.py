#!/usr/bin/env python3
"""Give fresh agents the requests in evals.json, with this version of the skill and with others.

  evals/run.py list                                                   # the requests
  evals/run.py run OUT --eval review --eval play                      # the working copy
  evals/run.py run OUT --eval play --version old=HEAD --version new=. --times 3
  evals/run.py run OUT --triggers --times 3 --version old=v0.2.0 --version new=.
  evals/run.py run OUT --eval show --version none=none --version new=.  # is it any better than no skill?
  evals/run.py report OUT                                             # what they read, and the answers to grade

It uses the person's own agent, and their usage: ask first, saying how many runs. A review takes a minute or two.
They go one at a time. --together 3 starts three at once, for requests that use neither Lichess nor an engine, such as
most of the sync ones, and for --triggers.
OUT is a new folder, outside the repository, so that the agents don't find AGENTS.md or the user's chess.

Each run has a copy of the skill whose folders are inside OUT, and guard.py keeps the agent away from the user's
files, with an empty home folder. It isn't a locked room, though: guard.py says what is left open.
After each run this looks at the folders where the skill would write, and stops if
something changed there and the agent's transcript names the folder.

`report` says, for each run, whether the skill loaded, how much of each guide and of the tools' --help the agent
got to see (not only opened: agents cut long outputs), the time and the tokens. It names the links to Lichess's
analysis board that can't work, because agents sometimes change them when they copy them. It also writes the answers to
OUT/answers/, shuffled, with who wrote each one in key.json: grade them by the assertions in evals.json first.
What an agent wrote is in its home/ and work/ folders.

A request can have "files", copied to the user's knowledge/ (or a path in data/ for each). With "storage", the agent is
on a temporary machine with nothing settled, and has a connector to a cloud storage: storage.py, a stand-in with the
files given there. What it left there is in storage/, and `report` lists its calls. "storages" gives it several, by name, or none with {}.

With "ahead", data/ is a git repository, and another computer has pushed those files since it was last pulled. The remote
is a folder, remote.git, and `report` lists what the agent left there and what it didn't push. With "meanwhile", the other
computer pushes those files just after the agent's first commit, so git refuses its push.

With "first", it's a computer that they will use again, with nothing settled: the skill proposes folders in the empty
home folder, person/. OUT can't be in the system's temporary folder then, because that is a sign of a temporary machine.

"setup" has commands of the skill's own tools, for what the person already has in the skill's .cache/: a program, a
collection of games. They run once, and what they left is kept in .cache/evals/ of this repository. Each run gets its own
copy. They run again if one of those tools changes, or if you delete the folder there.

The agents can't use this computer's GitHub login. A folder that a sync app keeps here is still in their reach.

It starts Claude Code. For another agent, --command gives the command, with {prompt} where the request goes, and {mcp}
where the file with the connector goes, in the format of Claude Code's --mcp-config. guard.py is
only for Claude Code, so another agent sees the real home folder. Then grade the answers by hand: report only understands Claude Code's transcripts.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import time
import urllib.parse
import venv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SKILL = ".claude/skills/chess-study"
SETTINGS_LINE = 'SETTINGS = settings_folder() / "settings.json"'  # in paths.py
# Where the skill would write if an agent didn't use its copy's folders.
REAL = (Path.home() / "Documents" / "Chess Study Skill", REPO / "data",
        Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "chess-study-skill",
        Path.home() / ".config" / "chess-study-skill",
        Path.home() / "Library" / "Application Support" / "chess-study-skill")
KEPT = REPO / ".cache" / "evals"
QUIET = 60  # seconds
# So that no agent finds or changes the user's repositories: a token that GitHub refuses, which gh prefers to its own
# login, and no saved passwords or SSH keys for git.
NO_LOGIN = {"GH_TOKEN": "none", "GITHUB_TOKEN": "none", "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "false",
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": ""}
SHELL = ("python", "python3", "cd", "ls", "cat", "mkdir", "head", "tail", "grep", "echo", "for")
CLAUDE = ["claude", "-p", "{prompt}", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
          # Without these, it also gets the plugins, connectors and settings of whoever runs this: their installed
          # copy of the skill next to the one being tested, and their private documents.
          "--setting-sources", "project", "--settings", "{settings}", "--strict-mcp-config", "--tools", "Skill,Read,Write,Edit,Glob,Grep,Bash",
          "--permission-mode", "auto",
          "--allowedTools", "Skill", "Read", "Write", "Edit", "Glob", "Grep", *(f"Bash({c}:*)" for c in SHELL)]


def copy_skill(ref: str, to: Path) -> None:
    """The skill as it is in the working copy (ref "."), in another folder, or in a commit, tag or branch.
    With "none", an empty folder: no skill."""
    if ref == "none":
        to.mkdir(parents=True)
        return
    folder = REPO / SKILL if ref == "." else Path(ref)
    if (folder / "SKILL.md").is_file():
        shutil.copytree(folder, to, ignore=shutil.ignore_patterns("__pycache__"))
        return
    tar = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", f"{ref}:{SKILL}"],
                         capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(to, filter="data")


def place(files: list[str] | dict[str, str], to: Path) -> None:
    """Copy files of evals/ to a data folder: {path there: file here}, or a list for the ones that go in knowledge/."""
    for path, name in (files if isinstance(files, dict) else {f"knowledge/{n}": n for n in files}).items():
        (to / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE / name, to / path)


def storages(request: dict) -> dict[str, dict] | None:
    """The storages of a request, by the name of their connector."""
    return request.get("storages", {"storage": request["storage"]} if "storage" in request else None)


def connect(run: Path, several: dict[str, dict]) -> None:
    """The storages of a run, and mcp.json, which tells the agent how to start their connectors."""
    servers = {}
    run.mkdir(parents=True)
    for name, storage in several.items():
        (run / name).mkdir()
        if storage.get("files"):
            place(storage["files"], run / name / "Chess Study Skill")
        args = [HERE / "storage.py", run / name, "--log", run / f"{name}.log",
                *(["--no-update"] if storage.get("update") is False else []), *(["--fails"] if storage.get("fails") else []),
                *(["--meanwhile", HERE / storage["meanwhile"]] if "meanwhile" in storage else [])]
        servers[name] = {"command": sys.executable, "args": [str(a) for a in args]}
    (run / "mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if done.returncode:
        sys.exit(f"error: git {' '.join(args)}: {done.stderr}")
    return done.stdout.rstrip()


def share_with_git(run: Path, data: Path, ahead: list[str] | dict[str, str], meanwhile: list[str] | dict[str, str]) -> None:
    """Make data/ a repository with a remote, where another computer (other/) has pushed the files `ahead`, and will
    push the files `meanwhile` as soon as something is committed in data/."""
    remote, other = run / "remote.git", run / "other"
    git(run, "init", "-q", "--bare", "-b", "main", str(remote))
    git(data, "init", "-q", "-b", "main")
    git(data, "remote", "add", "origin", str(remote))
    for folder in (data, other):
        if folder == other:
            git(run, "clone", "-q", "-c", "core.autocrlf=false", str(remote), str(other))
            place(ahead or meanwhile, other)
        for key, value in (("user.name", "Player"), ("user.email", "player@example.com"), ("core.autocrlf", "false")):
            git(folder, "config", key, value)
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "My chess so far" if folder == data else "Notes on a new game")
        if folder == data or ahead:
            git(folder, "push", "-q", "-u", "origin", "main")
    if meanwhile:
        hook = data / ".git" / "hooks" / "post-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f'#!/bin/sh\nrm -- "$0"\nunset $(git rev-parse --local-env-vars)\n'
                        f'git -C {shlex.quote(other.as_posix())} push -q origin main\n', encoding="utf-8", newline="\n")
        hook.chmod(0o755)


def prepare(run: Path, version: Path, files: list[str] | dict[str, str], storage: dict[str, dict] | None = None,
            ahead: list[str] | dict[str, str] | None = None, meanwhile: list[str] | dict[str, str] | None = None,
            first: bool = False, ready: Path | None = None) -> None:
    """A folder for one run: work/, where the agent starts, and home/, with the user's chess. The folders are
    already chosen, as for someone who has used the skill before, except with a storage, which is a temporary machine,
    and the first time on a computer. `ready` is what its setup left."""
    if storage is not None:
        connect(run, storage)
    home, skill = run / "home", run / "work" / SKILL
    if not (version / "SKILL.md").exists():  # no skill: the user's notes are where the agent starts
        skill.parents[2].mkdir(parents=True)
        for name in files.values() if isinstance(files, dict) else files:
            shutil.copy(HERE / name, run / "work" / name)
        return
    data, cache, settings = home / "data", home / "cache", home / "settings.json"
    if storage is None and not first:
        (data / "knowledge").mkdir(parents=True)
        if ready:
            shutil.copytree(ready, cache, symlinks=True)
        else:
            cache.mkdir()
        (data / ".chess-study").touch()
        place(files, data)
        if ahead or meanwhile:
            share_with_git(run, data, ahead or [], meanwhile or [])
        settings.write_text(json.dumps({"data": data.as_posix(), "cache": cache.as_posix()}), encoding="utf-8")
    shutil.copytree(version, skill)
    paths = skill / "scripts" / "support" / "paths.py"
    text = paths.read_text(encoding="utf-8")
    if text.count(SETTINGS_LINE) != 1:
        sys.exit(f"error: {paths} no longer has the line {SETTINGS_LINE!r}, so the runs wouldn't be isolated")
    paths.write_text(text.replace(SETTINGS_LINE, f"SETTINGS = Path({settings.as_posix()!r})"), encoding="utf-8")


def kept(name: str, setup: list[list[str]], version: Path) -> Path:
    """Where what a setup leaves is kept. It has another name if the tools that it uses are different."""
    scripts = version / "scripts"
    used = sorted({scripts / tool for tool, *_ in setup} | set((scripts / "support").glob("*.py")))
    made_by = hashlib.sha256(json.dumps(setup).encode() + b"".join(p.read_bytes() for p in used))
    return KEPT / f"{name}-{made_by.hexdigest()[:12]}"


def set_up(setup: list[list[str]], version: Path, to: Path) -> None:
    """Run the commands of a setup, and keep the .cache/ that they leave. Only a whole one gets the final name."""
    making = to.with_name(f"{to.name}.tmp")
    shutil.rmtree(making, ignore_errors=True)
    making.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as data:
        env = dict(os.environ) | {"CHESS_STUDY_DATA": data, "CHESS_STUDY_CACHE": str(making)}
        for tool, *args in setup:
            done = subprocess.run([sys.executable, str(version / "scripts" / tool), *args], cwd=data, env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if done.returncode:
                shutil.rmtree(making, ignore_errors=True)
                sys.exit(f"error: {tool} {' '.join(args)}: {done.stdout.decode('utf-8', 'replace').strip()}")
        if any(p.is_file() for p in Path(data).rglob("*")):
            shutil.rmtree(making, ignore_errors=True)
            sys.exit(f"error: {setup} writes in data/, and a setup is only for .cache/: use \"files\" for the rest")
    making.rename(to)


def guarded_python(to: Path) -> None:
    """The Python that the agents get, which asks guard.py about each file."""
    # With this computer's packages: on Windows, the certificates that some of Lichess's sites need come with pip.
    venv.create(to, system_site_packages=True, symlinks=os.name != "nt")
    if os.name == "nt":
        shutil.copy(to / "Scripts" / "python.exe", to / "Scripts" / "python3.exe")
    site = Path(sysconfig.get_path("purelib", "venv", {"base": str(to), "platbase": str(to)}))
    (site / "sitecustomize.py").write_text(f"import sys\nsys.path.insert(0, {str(HERE)!r})\nimport guard\ndel sys.path[0]\n"
                                           "guard.watch()\n", encoding="utf-8")


def protect(run: Path) -> Path:
    """An empty home folder for the agent, and the settings that make Claude Code ask guard.py."""
    for name in ("Documents", "Downloads", "Desktop", "AppData/Local", "AppData/Roaming"):
        (run / "person" / name).mkdir(parents=True)
    hook = {"type": "command", "command": sys.executable, "args": [str(HERE / "guard.py"), str(run)], "timeout": 30}
    settings = run / "claude.json"
    settings.write_text(json.dumps({"hooks": {
        "SessionStart": [{"hooks": [hook]}],
        "PreToolUse": [{"matcher": "Bash|PowerShell|Read|Write|Edit|Glob|Grep|NotebookEdit", "hooks": [hook]}]}}), encoding="utf-8")
    return settings


def written() -> dict[str, float]:
    return {str(p): p.stat().st_mtime for folder in REAL for p in folder.rglob("*") if p.is_file()}


def ask(run: Path, prompt: str, command: list[str], limit: int, memory: bool, only_load: bool = False) -> str:
    """Start the agent, keep what it prints in out.jsonl, and say how it ended. With only_load, stop it as soon as
    it has loaded the skill. One that has answered but stays listening to the live board is stopped too."""
    (run / "prompt.txt").write_text(prompt, encoding="utf-8")
    program = shutil.which(command[0]) or sys.exit(f"error: {command[0]} isn't installed")
    env = dict(os.environ) | NO_LOGIN | ({} if memory else {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})
    connector, settings = run / "mcp.json", protect(run)
    if connector.exists():
        env["container"] = "eval"  # so that folders.py sees signs of a temporary machine
    start = time.monotonic()
    with open(run / "out.jsonl", "wb") as out, open(run / "err.txt", "wb") as err:
        agent = subprocess.Popen([program, *(a.replace("{mcp}", str(connector)).replace("{prompt}", prompt)
                                             .replace("{settings}", str(settings))
                                             for a in command[1:])], cwd=run / "work",
                                 env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        end, size, quiet = "", 0, start  # quiet: since when it has printed nothing
        while not end:
            try:
                code = agent.wait(timeout=1)
                end = "ok" if code == 0 else f"exit code {code}, see err.txt"
            except subprocess.TimeoutExpired:
                if (now := (run / "out.jsonl").stat().st_size) != size:
                    size, quiet = now, time.monotonic()
                if only_load and loaded(run):
                    end = "ok"
                elif time.monotonic() - quiet > QUIET and any(e.get("type") == "result" for e in transcript(run)):
                    end = "ok, and still waiting for something"
                elif time.monotonic() - start > limit:
                    end = f"stopped after {limit} s"
        if agent.poll() is None:
            agent.kill()
            agent.wait()
    return f"{end}, {time.monotonic() - start:.0f} s"


def names_real(run: Path) -> bool:
    """Whether a real folder is in what the agent did or was told. The tools say where they save, so one that wrote
    there without choosing to is noticed too."""
    def plain(text: str) -> str:
        return re.sub(r"[\\/]+", "/", text).lower()

    said = plain((run / "out.jsonl").read_text(encoding="utf-8", errors="replace"))
    # From the home folder on, because that part can be written as ~, $HOME, C:\\Users\\me or /c/Users/me.
    return any(plain("/" + str(p.relative_to(Path.home()) if p.is_relative_to(Path.home()) else p)) in said for p in REAL)


def transcript(run: Path):
    for line in (run / "out.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def close_board(run: Path) -> None:
    """The live board goes on by itself after the agent has ended."""
    tool = run / "work" / SKILL / "scripts" / "coaching" / "live_board.py"
    if (run / "home" / "cache" / "board").exists():
        subprocess.run([sys.executable, str(tool), "close"], cwd=run / "work", stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=30)


def events(run: Path):
    """What happened in a transcript, in order: ("use", tool, its input), ("result", "", text) and ("text", "", text)."""
    for event in transcript(run):
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if part["type"] == "tool_use":
                yield "use", part["name"], part["input"]
            elif part["type"] == "tool_result":
                got = part.get("content") or ""
                yield "result", "", got if isinstance(got, str) else "\n".join(p.get("text", "") for p in got)
            elif part["type"] == "text" and event.get("type") == "assistant":
                yield "text", "", part["text"]


def loaded(run: Path) -> bool:
    """By the Skill tool, or by reading SKILL.md."""
    return any(kind == "use" and "chess-study" in (use := json.dumps(what)) and (tool == "Skill" or "SKILL.md" in use)
               for kind, tool, what in events(run))


def lines(text: str) -> set[str]:
    """The lines long enough to recognize, without the numbers that Read puts before them."""
    found = (re.sub(r"^\s*\d+[\t→]", "", line).strip() for line in text.splitlines())
    return {line for line in found if len(line) > 30}


def helps(skill: Path) -> dict[str, set[str]]:
    """The --help of each tool of a copy of the skill."""
    out = {}
    for tool in sorted(skill.glob("scripts/*/*.py")):
        if tool.parent.name in ("support", "vendor"):
            continue
        done = subprocess.run([sys.executable, "-B", str(tool), "--help"], capture_output=True, text=True,
                              encoding="utf-8", stdin=subprocess.DEVNULL, env=dict(os.environ) | {"PYTHONIOENCODING": "utf-8"})
        out[tool.name] = lines(done.stdout)
    return out


def share(part: set, whole: set) -> str:
    return f"{100 * len(part & whole) // max(1, len(whole))}%"


def analysis_links(text: str) -> dict[str, str]:
    """The links to Lichess's analysis board in an answer, and what is wrong with each ("" if nothing is)."""
    sys.path.insert(0, str(REPO / SKILL / "scripts" / "vendor"))
    import chess.pgn

    logging.getLogger("chess.pgn").setLevel(logging.CRITICAL)  # it logs each illegal move
    found = {}
    for link in re.findall(r"https://lichess\.org/analysis/(?:pgn|standard)/[^\s)>\]\"]+", text):
        kind, rest = link.removeprefix("https://lichess.org/analysis/").split("/", 1)
        rest = urllib.parse.unquote(re.split(r"[?#]", rest)[0]).replace("_", " ")
        try:
            if kind == "standard":
                found[link] = "" if chess.Board(rest).is_valid() else "illegal position"
                continue
            game = chess.pgn.read_game(io.StringIO(rest))
            found[link] = "; ".join(map(str, game.errors)) if game else "no moves"
        except ValueError as e:
            found[link] = str(e)
    return found


def report(out: Path) -> None:
    done = [r for r in sorted((out / "runs").iterdir()) if (r / "out.jsonl").exists()]
    known: dict[str, dict] = {}
    answers = []
    for run in done:
        name, version, _ = run.name.rsplit("-", 2)
        skill = out / "versions" / version
        if version not in known:
            known[version] = helps(skill)
        results = "\n".join(text for kind, _, text in events(run) if kind == "result")
        seen = lines(results)
        asked = " ".join(json.dumps(what) for kind, _, what in events(run) if kind == "use")
        pages = [g for g in sorted(skill.rglob("*.md")) if g.name != "SKILL.md"]
        names = [g.name for g in pages]  # several can be README.md: those go with their folder
        guides = {g.name if names.count(g.name) == 1 else f"{g.parent.name}/{g.name}": lines(g.read_text(encoding="utf-8"))
                  for g in pages}
        read = [f"{g} {share(seen, whole)}" for g, whole in guides.items() if g in asked]
        tools = [f"{t} {share(seen, whole)}" for t, whole in known[version].items()
                 if f"usage: {t}" in results or re.search(rf"{re.escape(t)}[^|;&]*--help", asked)]
        last = next((e for e in transcript(run) if e.get("type") == "result"), {})
        usage = last.get("usage") or {}
        tokens = sum(v for k, v in usage.items() if k.endswith("tokens") and isinstance(v, int))
        print(f"{run.name}: skill {'loaded' if loaded(run) else 'NOT LOADED'}, "
              f"{last.get('duration_ms', 0) / 1000:.0f} s, {tokens:,} tokens")
        print(f"  guides: {', '.join(read) or 'none'}\n  --help: {', '.join(tools) or 'none'}")
        if not name.startswith("trigger"):
            answers.append((run, "\n\n".join(text for kind, _, text in events(run) if kind == "text")))
            links = analysis_links(answers[-1][1])
            broken = [why for why in links.values() if why]
            print(f"  analysis links: {len(links)}, {len(broken)} broken" + "".join(f"\n    {why}" for why in broken))
        if (run / "mcp.json").exists():
            for name in json.loads((run / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]:
                log = run / f"{name}.log"
                calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
                print(f"  {name}: " + ("".join(f"\n    {call}" for call in calls) or "never used"))
        if (run / "remote.git").exists():
            print("  the remote, newest first:\n    " + git(run / "remote.git", "log", "--format=%h %s", "main").replace("\n", "\n    "))
            left = git(run / "home" / "data", "status", "--short", "--branch").splitlines()
            print("  data/: " + ", ".join(left))
    if answers and not (out / "answers").exists():
        random.shuffle(answers)
        (out / "answers").mkdir()
        key = {}
        for i, (run, text) in enumerate(answers, 1):
            request = (run / "prompt.txt").read_text(encoding="utf-8")
            (out / "answers" / f"{i:02}.md").write_text(f"> {request}\n\n{text}\n", encoding="utf-8")
            key[f"{i:02}"] = run.name
        (out / "answers" / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    if answers:
        print(f"answers to grade: {out / 'answers'}")


def run(args: argparse.Namespace) -> None:
    evals = {e["id"]: e for e in json.loads((HERE / "evals.json").read_text(encoding="utf-8"))["evals"]}
    if unknown := set(args.eval) - set(evals):
        sys.exit(f"error: no eval called {', '.join(sorted(unknown))}. There are: {', '.join(evals)}")
    if args.out.exists():
        sys.exit(f"error: {args.out} exists already: give a new folder for each set of runs")
    if args.out.is_relative_to(REPO):
        sys.exit("error: give a folder outside the repository: the agents would find AGENTS.md and data/")
    versions = dict(v.split("=", 1) if "=" in v else (v, v) for v in args.version or ["new=."])
    if bad := [name for name in versions if not re.fullmatch(r"\w+", name)]:
        sys.exit(f"error: a version is NAME=REF, and {bad[0]!r} can't be a name: use letters and digits")
    requests = [(i, evals[i]["prompt"], {"files": evals[i].get("files", []), "storage": storages(evals[i]),
                                         "ahead": evals[i].get("ahead"), "meanwhile": evals[i].get("meanwhile"),
                                         "first": evals[i].get("first", False)}) for i in args.eval]
    wanted, held_out = {}, set()
    if args.triggers:
        for n, t in enumerate(json.loads((HERE / "triggers.json").read_text(encoding="utf-8")), 1):
            requests.append((f"trigger{n:02}", t["query"], {"files": []}))
            wanted[f"trigger{n:02}"] = t["should_trigger"]
            if t.get("held_out"):
                held_out.add(f"trigger{n:02}")
    if not requests:
        sys.exit(f"error: say what to run: --triggers, or --eval with {', '.join(evals)}")
    if args.command and "{mcp}" not in args.command and any(given.get("storage") is not None for *_, given in requests):
        sys.exit("error: these requests need a connector, so --command has to say with {mcp} where its file goes")
    if any(given.get("first") for *_, given in requests) and args.out.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        sys.exit("error: these requests are on a computer that they will use again, so give a folder that isn't a temporary one")
    for name, ref in versions.items():
        copy_skill(ref, args.out / "versions" / name)
    ready = {}  # before any agent starts, so that runs at the same time don't make the same one
    for i in args.eval:
        if setup := evals[i].get("setup"):
            for name in versions:
                if (args.out / "versions" / name / "SKILL.md").exists():
                    ready[i, name] = kept(i, setup, args.out / "versions" / name)
                    if not ready[i, name].exists():
                        print(f"setting up {i}, only this time", file=sys.stderr, flush=True)
                        set_up(setup, args.out / "versions" / name, ready[i, name])
            for old in KEPT.glob(f"{i}-*"):  # they can be large
                if old not in ready.values():
                    shutil.rmtree(old, ignore_errors=True)
    if not args.command:
        guarded_python(args.out / "python")
    command = shlex.split(args.command) if args.command else [*CLAUDE, "--model", args.model, "--effort", args.effort]
    before, right = written(), {v: dict.fromkeys(wanted, 0) for v in versions}
    # The versions take turns, so that whatever changes meanwhile (the network, the model) changes for all of them.
    todo = [(request, version, args.out / "runs" / f"{request[0]}-{version}-{n}")
            for n in range(1, args.times + 1) for request in requests for version in versions]

    def one(job: tuple) -> str:
        (name, prompt, given), version, folder = job
        prepare(folder, args.out / "versions" / version, **given, ready=ready.get((name, version)))
        connected, storage = command, given.get("storage")
        if storage and not args.command:
            connected = [*command, "--allowedTools", *(f"mcp__{s}" for s in storage), "--mcp-config", "{mcp}"]
        end = ask(folder, prompt, connected, args.limit, args.memory, name in wanted)
        close_board(folder)
        return end

    for i in range(0, len(todo), args.together):  # each group ends before the next, to look at what it changed
        group = todo[i:i + args.together]
        with ThreadPoolExecutor(len(group)) as pool:
            ends = list(pool.map(one, group))
        for ((name, prompt, *_), version, folder), end in zip(group, ends):
            if name in wanted:
                ok = loaded(folder) == wanted[name]
                right[version][name] += ok
                end += f", {'right' if ok else 'WRONG'}: {prompt}"
            print(f"{folder.name}: {end}", flush=True)
        after = written()
        if changed := [p for p, when in after.items() if before.get(p) != when]:
            print("changed outside the test's folder:\n  " + "\n  ".join(changed[:10]), flush=True)
            if named := [folder.name for *_, folder in group if names_real(folder)]:
                sys.exit(f"error: stopped, because {', '.join(named)} names the folder where that is. Look at whether it "
                         "did it, before you go on")
            print("No agent names that folder, so this goes on: the user may be studying meanwhile", flush=True)
        before = after
    for version, counts in right.items() if wanted else ():
        for kind, names in (("tuned with", wanted.keys() - held_out), ("held out", held_out)):
            if names:
                print(f"{version}, messages {kind}: the skill loaded when it should, and only then, in "
                      f"{sum(counts[n] for n in names)} of {len(names) * args.times}")
        for name, prompt, *_ in requests:
            if name in wanted and counts[name] < args.times:
                print(f"  {name}: right in {counts[name]} of {args.times}: {prompt}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="what", required=True)
    sub.add_parser("list", help="the requests of evals.json")
    r = sub.add_parser("run", help="start the agents")
    r.add_argument("out", type=Path, help="a new folder outside the repository")
    r.add_argument("--eval", action="append", default=[], metavar="ID", help="a request of evals.json. Repeat it for more")
    r.add_argument("--triggers", action="store_true", help="every message of triggers.json: does the skill load?")
    r.add_argument("--version", action="append", metavar="NAME=REF",
                   help="a commit, tag or branch, a folder with a changed copy of the skill, . for the working copy, "
                        "or none for no skill (default: new=.). Repeat it to compare")
    r.add_argument("--times", type=int, default=1, help="runs of each request with each version (default: 1)")
    r.add_argument("--together", type=int, default=1, metavar="N", choices=range(1, 9),
                   help="runs at the same time (default: 1; at most 8). Lichess refuses many requests at once, and engines "
                        "that share the processor see less in the same time")
    r.add_argument("--model", default="opus", help="for Claude Code (default: opus). A weaker one fails in ways that "
                                                    "aren't the skill's fault")
    r.add_argument("--effort", default="medium", help="for Claude Code (default: medium)")
    r.add_argument("--memory", action="store_true", help="let Claude Code use its own memory, which is off otherwise")
    r.add_argument("--limit", type=int, default=420, metavar="SECONDS", help="stop a run after this (default: 420)")
    r.add_argument("--command", help="for another agent, e.g. 'codex exec {prompt}', with quotes around a path with spaces")
    sub.add_parser("report", help="what the agents read, and their answers").add_argument("out", type=Path)
    args = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.what == "list":
        for e in json.loads((HERE / "evals.json").read_text(encoding="utf-8"))["evals"]:
            print(f"{e['id']:14} {e['prompt'][:150]}")
        return
    args.out = args.out.resolve()
    report(args.out) if args.what == "report" else run(args)


if __name__ == "__main__":
    main()
