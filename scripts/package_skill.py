#!/usr/bin/env python3
"""Package the chess-study skill as a .skill file, ready to upload or install elsewhere.

A .skill file is a zip archive (the format Anthropic's skill-creator produces).
Writes .dist/chess-study-<version>.skill containing the skill folder at its root:

  chess-study/SKILL.md
  chess-study/scripts/...

Caches and junk (__pycache__, node_modules, *.pyc, .DS_Store) and a top-level
evals/ folder are left out, as skill-creator does. Before zipping, SKILL.md's front matter
is checked: a name (lowercase letters, digits and hyphens, at most 64 characters)
matching the folder, a description of at most 1024 characters, and no text that YAML would
misread.

The version is the date, time and hash of the last commit that changed the skill folder
(2026-12-23_1127-490a4c3), plus "-dirty" when the folder has uncommitted changes. It uses
neither the build's time nor the latest commit, so that the same skill always gets the same
version. Outside a git repository there is only the build's local time. The version
is also written to the packaged SKILL.md as `metadata.version`, because the file name is lost
once the skill is installed; the SKILL.md in the repo isn't changed.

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
    for key, value in fm.items():
        if ": " in value or " #" in value:  # not valid, or a comment, in YAML without quotes
            problems.append(f"{key} has ': ' or ' #', which YAML reads as something else; reword it")
    if "metadata" in fm:
        problems.append("metadata is written when packaging; remove it")
    if problems:
        raise SystemExit("error: SKILL.md: " + "; ".join(problems))
    return name


def build_version(skill: Path) -> str:
    """<date>_<time>-<hash> of the last commit that changed the skill folder, plus "-dirty" with
    uncommitted changes in it, or the build time outside a git repository."""
    def git(*args):
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    folder = str(skill.relative_to(ROOT))
    time_format = "%Y-%m-%d_%H%M"  # no ':' (not allowed in Windows file names)
    # The time in the commit's own time zone, so it's the same on every machine.
    commit = git("log", "-1", f"--date=format:{time_format}", "--format=%cd-%h", "--", folder)
    if not commit:
        return dt.datetime.now().strftime(time_format)
    dirty = git("status", "--porcelain", "--", folder)
    return commit + ("-dirty" if dirty else "")


def stamp_version(skill_md: Path, version: str) -> bytes:
    """SKILL.md's content with the version added at the end of its front matter."""
    text = skill_md.read_bytes().decode("utf-8")
    end = text.index("\n---\n", 4) + 1
    # Quoted: YAML would read a commit such as 1234567 or 12e4567 as a number.
    return f'{text[:end]}metadata:\n  version: "{version}"\n{text[end:]}'.encode("utf-8")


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
    version = build_version(skill)
    out = opts.out / f"{name}-{version}.skill"
    out.parent.mkdir(parents=True, exist_ok=True)

    contents = files(skill)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in contents:
            arcname = f"{name}/{p.relative_to(skill).as_posix()}"
            if p == skill / "SKILL.md":
                info = zipfile.ZipInfo.from_file(p, arcname)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, stamp_version(p, version))
            else:
                z.write(p, arcname)
    print(f"wrote {out} ({len(contents)} files, {out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
