#!/usr/bin/env python3
"""Search games with CQLi, a program with its own language for chess searches (optional).

Read first:
- NEVER TRUST "0 CQL matches" BEFORE TESTING THE SEARCH on a game that it must find: a search with a
  mistake often gives no error, only no matches.
- Read the parts of its guide named below before you write a search.
- Never install it without asking the user.

toolkit.py is the normal way to search, and nothing needs CQLi. It is worth it for:
- what could have been played: it tries every legal move in every position some 100 times
  faster than Python (who had a mate in one and didn't see it?);
- hundreds of thousands of games: about 14,000 to 29,000 a second;
- the games with the most of something first ("sort"), such as the longest king walk.

It finds, and toolkit.py studies what it found: the games it saves keep their headers, evals
and clocks, and have the comment {CQL} at each position found.

Commands:
  status    whether it's here, and where its guide is
  install   download it: 4 MB. When you ask the user, say that it's by Robert Gamble
            (cql64.com), free (BSD license), and that the program isn't signed. For Windows, Linux and
            macOS, but nobody has tried the macOS one here yet. If the user has their own cqli on
            the PATH, that works too
  search    look for something in some games, and save those that have it
  remove    delete it

The language: read its guide for LLMs before writing a search. It's long (118 KB), so read section
4 (types and matching), find what you need in the index (section 26), and check the common
mistakes (section 30). "status" says where it is on this computer. Online:
  https://cql64.com/llms-full.txt   the guide
  https://cql64.com/llms.txt        a short index of the documentation
  https://cql64.com/manual/         the manual, one page for each chapter. The guide covers the
                                    language, so go there only for more examples: "expository-examples/"
                                    has some 30 named mates (Arabian, Boden's, smothered...) ready to use

To test a search, use a game that you know has what you are looking for, or write a short PGN. For a single position, this is enough:
  [FEN "6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1"]
  [SetUp "1"]

  *
Look at some of what it does find, too.

Games: one or more of
  db:<name>/<group>                    other people's games (game_databases.py)
  me, lichess:<name>, chesscom:<name>  histories (player_games.py). It doesn't know which side
                                       the player had
  a PGN file

Examples:
  cqli.py search db:broadcasts/standard -q "move legal : mate  not move : mate  not mate" -o found.pgn
          (a mate in one that wasn't played)
  cqli.py search me -q search.cql -o found.pgn       # a file, for long searches
  toolkit.py -c "show((p for g in games('found.pgn') for p in g.positions() if 'CQL' in p.node.comments), 10)"

Mates in two that weren't played, for a .cql file (compared with Stockfish on 300 games):
  not move legal : mate
  move legal : { check  move legal  not move legal : { not move legal : mate } }
  child : not { move legal  not move legal : { not move legal : mate } }
Line by line: there is no mate in one, a check mates in two, and the move played doesn't. Without the
word "check" it also finds those that start with a quiet move, about 1 in 5, but it goes from some 200,000
positions a second to 1,200: 5 minutes for 6,300 games. It finds them for both sides.

Tags: a search can also write what it works out into the games it saves, and toolkit.py then reads it
from g.pgn.headers. With this one, each game has how many mates in one were missed in it:
  initial
  $n = find all { move legal : mate  not move : mate  not mate }
  $n > 0
  settag("MissedMates" str $n)

Notes:
- A range is two numbers: "find 1 3 mate". "find 1 .. 3 mate" is another search, and gives no error.
- In Windows PowerShell, double quotes inside a search get lost: put it in a .cql file.
- It replaces the file of -o if there is one.
- CQLi reads a single file, so several are first joined in a temporary one, as large as all of
  them, in .cache/cqli/. It's deleted at the end.
- CQLi's own options (section 2 of its guide) go at the end, after a "--" by itself.
- Searches run in its secure mode: they can't run programs or touch other files.
"""

from __future__ import annotations

import argparse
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
import game_databases  # noqa: E402
from fetch_user import my_accounts, parse_user, player_dir  # noqa: E402
from install_engine import fetch, safe_extract, system  # noqa: E402
from network import FetchError  # noqa: E402
from paths import CACHE, need  # noqa: E402
from progress import say  # noqa: E402

VERSION = "1.0.8"  # the one that was tried. For another: its checksums, and run the examples again
URL = f"https://cql64.com/downloads/cqli-{VERSION}-%s.zip"
SHA256 = {  # ours: the site gives none
    "windows": "0202e4a41e1ff2c3f55ff665c93053556b67808bd609fe385128abe18c019290",
    "linux": "ec634cf307c76f3df17258c85f4521df7ea3c3e0dce9b8bfc5094c4ba0395f37",
    "macos": "49805e56310cfab3cba5db7ea724ef4e0f5e04427cf2c9d07ace295eb48b22d6",
}
PROGRAMS = {"windows-x86-64": "cqli.exe", "linux-x86-64": "cqli",  # in the download
            "macos-arm64": "cqli-arm64", "macos-x86-64": "cqli-x86_64"}
NAME = "cqli.exe" if os.name == "nt" else "cqli"  # once installed
GUIDE = "https://cql64.com/llms-full.txt"
FOLDER = CACHE / "cqli"


class CqliError(Exception):
    pass


def program() -> str | None:
    """The one installed here, or the user's own."""
    ours = FOLDER / VERSION / NAME
    return str(ours.resolve()) if ours.is_file() else shutil.which(NAME)


def guide() -> Path | None:
    path = FOLDER / VERSION / "llms-full.txt"
    return path if path.is_file() else None


def status() -> str:
    exe, text = program(), guide()
    return (f"CQLi: {exe or 'not installed'}\n"
            f"its guide for LLMs: {f'{text.resolve()} (or {GUIDE})' if text else GUIDE}")


def run_cqli(exe: str, pgn: Path, query: list[str], found: Path, extra: list[str]) -> str:
    """What it says. An error of its own is a CqliError."""
    try:
        done = subprocess.run([exe, "-i", str(pgn), "-o", str(found), "--noheader", "--secure", *extra, *query],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        raise CqliError(f"can't run {exe}: {e}") from None
    said = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()
    if done.returncode:
        raise CqliError(f"CQLi stopped (exit code {done.returncode}):\n{said}")
    return said


def install() -> None:
    if (FOLDER / VERSION / NAME).is_file():
        print("already installed")
        return
    if system() not in PROGRAMS:
        raise CqliError(f"there is no CQLi for {system()} to download, only for {', '.join(PROGRAMS)}. If the user has "
                        "their own, it has to be on the PATH, as cqli")
    kind = system().split("-")[0]
    FOLDER.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=FOLDER) as tmp:
        new, zipped, game = Path(tmp) / "new", Path(tmp) / "cqli.zip", Path(tmp) / "game.pgn"
        fetch(URL % kind, zipped, SHA256[kind])
        safe_extract(zipped, new)
        exe = (new / PROGRAMS[system()]).rename(new / NAME)
        exe.chmod(0o755)  # a ZIP opened by Python loses it
        game.write_text('[Event "?"]\n\n1. f3 e5 2. g4 Qh4# 0-1\n', encoding="utf-8")
        said = run_cqli(str(exe), game, ["--cql", "mate"], Path(tmp) / "found.pgn", [])
        if matches(said) != 1:
            raise CqliError(f"it doesn't find a mate in a game that has one, so it wasn't installed:\n{said}")
        try:
            fetch(GUIDE, new / "llms-full.txt")
        except FetchError as e:  # it works without it
            (new / "llms-full.txt").unlink(missing_ok=True)
            print(f"note: its guide wasn't saved: {e}", file=sys.stderr)
        new.rename(FOLDER / VERSION)


def matches(said: str) -> int | None:
    m = re.search(r"^([\d,]+) CQL match", said, re.M)
    return int(m[1].replace(",", "")) if m else None


def pgns(source: str) -> list[Path]:
    if source.startswith("db:"):
        return game_databases.files(source[3:])
    if os.path.isfile(source):
        return [Path(source)]
    if source.lower().endswith(".pgn"):
        raise CqliError(f"there is no file {source}")
    who = list(my_accounts().items()) if source == "me" else [parse_user(source)]
    if not who:
        raise CqliError("no accounts in data/knowledge/profile.json (see fetch_user.py --set-me)")
    found = [p for site, name in who for p in sorted(Path(player_dir(site, name), "games").glob("*.pgn"))]
    if not found:
        raise CqliError(f"no history of {source} here: see player_games.py sync")
    return found


def join(files: list[Path], into: Path) -> None:
    with open(into, "wb") as out:
        for path in files:
            with open(path, "rb") as f:
                out.write(f.read(3).removeprefix(b"\xef\xbb\xbf"))
                shutil.copyfileobj(f, out, 1 << 20)
            out.write(b"\n\n")  # so that a file's last game doesn't run into the next one


def search(sources: list[str], query: str, found: Path, extra: list[str]) -> None:
    exe = program()
    if not exe:
        raise CqliError("CQLi isn't installed. Offer it to the user (see install in --help), or use toolkit.py")
    files = list(dict.fromkeys(p for s in sources for p in pgns(s)))
    if found.exists() and any(found.samefile(p) for p in files):
        raise CqliError(f"{found} is one of the files to search, and it would be lost: use another name for -o")
    if query.lower().endswith(".cql"):
        if not os.path.isfile(query):
            raise CqliError(f"there is no file {query}")
        last = [query]
    else:
        last = ["--cql", query]
    say(f"searching {len(files)} PGN file{'s' if len(files) > 1 else ''} ({sum(p.stat().st_size for p in files) / 1e6:.1f} MB) "
        "with CQLi, which says nothing until it ends")
    if len(files) == 1:
        said = run_cqli(exe, files[0], last, found, extra)
    else:
        need(chess=False)
        FOLDER.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=FOLDER) as tmp:
            join(files, Path(tmp) / "games.pgn")
            said = run_cqli(exe, Path(tmp) / "games.pgn", last, found, extra)
    print(said)
    if matches(said) == 0:
        print("note: no matches may mean a mistake in the search. Before you say that there are none, test it on a "
              "game that it must find", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    at = argv.index("--") if "--" in argv else len(argv)
    argv, extra = argv[:at], argv[at + 1:]
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="whether it's here, and where its guide is")
    sub.add_parser("install", help="download it (4 MB): ask the user first")
    sub.add_parser("remove", help="delete it from this computer")
    p = sub.add_parser("search", help="search games, and save those found",
                       epilog="Options of CQLi itself go at the end, after --")
    p.add_argument("games", nargs="+", help="db:<name>/<group>, me, lichess:<name>, chesscom:<name> or a PGN file")
    p.add_argument("-q", "--query", required=True, help="the search, or a .cql file with it")
    p.add_argument("-o", "--output", required=True, type=Path, metavar="PGN", help="where to save the games found")
    opts = ap.parse_args(argv)
    if extra and opts.command != "search":
        ap.error("only search takes options of CQLi")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if opts.command == "search":
            search(opts.games, opts.query, opts.output, extra)
        elif opts.command == "status":
            print(status())
        else:
            need(chess=False)
            if opts.command == "install":
                install()
                print(status())
            else:
                shutil.rmtree(FOLDER, ignore_errors=True)
                print(f"removed {FOLDER}")
    except (CqliError, FetchError, game_databases.DatabaseError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
