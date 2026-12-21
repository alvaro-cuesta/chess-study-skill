#!/usr/bin/env python3
"""Package the chess-study skill as a .skill file, ready to upload or install elsewhere.

A .skill file is a zip archive (the format Anthropic's skill-creator produces).
Writes .dist/chess-study-<YYYY-MM-DD_HHMM>-<git commit>.skill (local time; with
"-dirty" when the skill has uncommitted changes) containing the skill folder at
its root:

  chess-study/SKILL.md
  chess-study/scripts/...

Caches and junk (__pycache__, node_modules, *.pyc, .DS_Store) and a top-level
evals/ folder are left out, as skill-creator does. Before zipping, SKILL.md's front matter
is checked: a name (lowercase letters, digits and hyphens, at most 64 characters)
matching the folder, and a description of at most 1024 characters.

Usage:
  python scripts/package_skill.py [--skill .claude/skills/chess-study] [--out .dist]
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDE_DIRS = {"__pycache__", "node_modules"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}
EXCLUDE_FILES = {".DS_Store"}
ROOT_EXCLUDE_DIRS = {"evals"}  # only directly under the skill folder


def front_matter(skill_md: Path) -> dict[str, str]:
    text = skill_md.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise SystemExit(f"error: {skill_md} has no front matter")
    fields = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


def validate(skill: Path) -> str:
    fm = front_matter(skill / "SKILL.md")
    name, desc = fm.get("name", ""), fm.get("description", "")
    problems = []
    if not re.fullmatch(r"[a-z0-9-]{1,64}", name):
        problems.append(f"name {name!r} must be 1-64 lowercase letters, digits or hyphens")
    if name != skill.name:
        problems.append(f"name {name!r} doesn't match the folder name {skill.name!r}")
    if not desc:
        problems.append("description is missing")
    elif len(desc) > 1024:
        problems.append(f"description is {len(desc)} characters (max 1024)")
    if problems:
        raise SystemExit("error: SKILL.md: " + "; ".join(problems))
    return name


def git_suffix(skill: Path) -> str:
    """'-<short commit>' plus '-dirty' if the skill folder has uncommitted changes."""
    def git(*args):
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    commit = git("rev-parse", "--short", "HEAD")
    if not commit:
        return ""
    dirty = git("status", "--porcelain", "--", str(skill.relative_to(ROOT)))
    return f"-{commit}" + ("-dirty" if dirty else "")


def files(skill: Path) -> list[Path]:
    out = []
    for p in sorted(skill.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(skill)
        if (any(part in EXCLUDE_DIRS for part in rel.parts) or p.suffix in EXCLUDE_SUFFIXES
                or p.name in EXCLUDE_FILES or (len(rel.parts) > 1 and rel.parts[0] in ROOT_EXCLUDE_DIRS)):
            continue
        out.append(p)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Package the chess-study skill as a .skill file.")
    ap.add_argument("--skill", type=Path, default=ROOT / ".claude" / "skills" / "chess-study",
                    help="skill folder (default: .claude/skills/chess-study)")
    ap.add_argument("--out", type=Path, default=ROOT / ".dist", help="output folder (default: .dist)")
    opts = ap.parse_args(argv)

    skill = opts.skill.resolve()
    name = validate(skill)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")  # no ':' (not allowed on Windows)
    out = opts.out / f"{name}-{stamp}{git_suffix(skill)}.skill"
    out.parent.mkdir(parents=True, exist_ok=True)

    contents = files(skill)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in contents:
            z.write(p, f"{name}/{p.relative_to(skill).as_posix()}")
    print(f"wrote {out} ({len(contents)} files, {out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
