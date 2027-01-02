#!/usr/bin/env python3
"""Collections of other people's games, to search on this computer with toolkit.py.

Read first:
- Ask the user before a download, with its size, except for classics: they are as small as a few games.
  What is here already is yours to use whenever it helps, without asking.
- Each database is sorted into groups (people or engines, ordinary chess or a variant): say which one
  you want in each search.
- Don't compare Lichess ratings with FIDE's: they are different scales. Nor with Chess.com's: to pick games of
  somebody's level from `online`, turn their rating into Lichess's with convert_rating.py, --to the speed that you
  download (lichess-rapid for rapid).

For what the opening explorer can't answer, because it only knows exact positions: model games for a
pawn structure, a plan or an ending; the same sacrifice where it works and where it doesn't; what
really goes wrong at a rating, instead of what is said about it; positions for exercises.

Where they come from (add NAME):
  broadcasts      Tournament games shown live on Lichess since 2020, from club players to the world's
                  best, by month. Most of the recent ones have evals and clocks, and all have links.
                  Lately 15 to 45 MB a month (1.1 GB for all), and five times that on disk without
                  filters. FIDE or national ratings. CC BY-SA 4.0
  online          Rated games played on Lichess, of every level: the one for players under 1400 or so.
                  A month is 30 GB, so it only reads its beginning, until it has the games you asked for
                  (10,000 under 1400, rapid and with evals: about 250 MB read, 30 MB kept). Lichess
                  ratings. CC0. Needs Python 3.14 or later, or the zstd program. --variant chess960, or
                  another of Lichess's variants, reads that one's games instead (8 to 125 MB a month)
  correspondence  Ajedrez Data's: days per move, and engines allowed in many of the events. 68,000 games
                  added in August 2024 (8 MB, 42 MB kept); --full adds the 1.6 million from before (186 MB,
                  about 1 GB kept, some 15 minutes to name the openings). No evals or links. Its author offers it for free
  classics        PGN Mentor's: the games of one famous player, from Morphy to today's, under 2 MB for most.
                  No evals or links. Free to download
  a file          A PGN that the user already has, also in a .zip, .7z or .zst: "add PATH --name NAME".
                  For example Lumbra's Gigabase (lumbrasgigabase.com, over 13 million games, free for
                  non-commercial use), whose page asks the user to accept its terms first

Examples:
  game_databases.py list                                        # what is here, and what there is
  game_databases.py add broadcasts --months 6 --ratings 2300-   # the last 6 months, both players 2300+
  game_databases.py add broadcasts --month 2026-10,2026-11 --name club --ratings 1400-1999
  game_databases.py add online --ratings 800-1199 --speeds rapid,classical --evals --games 10000
  game_databases.py add online --variant chess960 --ratings 1400-1799
  game_databases.py add classics --players Capablanca,Rubinstein
  game_databases.py list --players tal                          # how classics writes a name
  game_databases.py remove club

Each database is sorted into groups, so that games of different kinds don't get mixed by accident:
  standard        ordinary games between people
  chess960        and the same for each other variant, by its name (crazyhouse, atomic...)
  positions       ordinary chess from another position than the usual one
  ...-engines     the same kinds, with an engine playing: a BOT, or a rating of 2900 or more, which no
                  person has reached (standard-engines, chess960-engines...)
Nothing is left out for being of one kind: which ones to use is your choice each time. --only keeps
some of them, to save space.

Then, in a script for toolkit.py, say which group (or /all), unless there is only one:
  for g in games("db:broadcasts/standard", headers=lambda h: h.get("Opening", "").startswith("Scotch")): ...

Notes:
- Games without ECO or Opening headers get them here, from the skill's list of openings, by the last position
  in the game that has a name. Those that a game already had stay as they were, so an ECO from the source
  can disagree with an Opening from here. Only ordinary games from the usual position have openings.
- Games without moves are left out. What was left out is always counted.
- --ratings needs both players in the range, so it leaves out the games without ratings.
- --games counts the games between people, unless --only asks just for engines.
- One database has one set of filters: use --name to keep another selection of the same source.
  Adding more months or players to one that is here needs the same filters again.
- The evals of online games are there because somebody asked for them, so those games may not be
  typical. A month's beginning is also only its first hours.
- They go in .cache/databases/NAME/GROUP/, in files of up to 5,000 games. For tens of thousands
  of games, share the files among several processes (toolkit.py --help).
- These are for private study: don't publish a collection, or put one in the user's data/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import functools
import hashlib
import html
import itertools
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from network import DROPPED, USER_AGENT, FetchError, blocked_hint, dropped, http_get, urlopen  # noqa: E402
from paths import DATABASES, need  # noqa: E402
from progress import Progress  # noqa: E402
from chesskit import openings_by_position  # noqa: E402

import chess  # noqa: E402

LICHESS = "https://database.lichess.org"
AJEDREZ = "https://usc1.contabostorage.com/716916dc83654e5eb4d2059cde9bd53d:ajedrez"  # where its links lead
MENTOR = "https://www.pgnmentor.com"
SOURCES = {
    "broadcasts": "tournament games since 2020, all levels, most with evals: lately 15 to 45 MB a month",
    "online": "rated Lichess games, all levels, beginners too: reads what it needs, about 250 MB for 10,000",
    "correspondence": "days per move: 8 MB, or 194 MB with --full",
    "classics": "the games of a famous player: under 2 MB for most",
}
VARIANTS = ("antichess", "atomic", "chess960", "crazyhouse", "horde", "kingOfTheHill", "racingKings", "threeCheck")
SPEEDS = ("bullet", "blitz", "rapid", "classical")
ENGINE_RATING = 2900  # no person has reached it, and the engines in Lichess's broadcasts are all above
ANY = 9999  # --ratings 2200- has no end
PER_FILE = 5000
CHUNK = 1 << 20


class DatabaseError(Exception):
    pass


# --------------------------------------------------------------------------- what is here

def manifest(name: str) -> dict:
    try:
        return json.loads((DATABASES / name / "database.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def here() -> dict[str, dict]:
    return {p.parent.name: m for p in sorted(DATABASES.glob("*/database.json")) if (m := manifest(p.parent.name))}


def groups(info: dict) -> dict[str, int]:
    """How many games of each group, the largest first."""
    found = Counter()
    for part in info["parts"].values():
        for group, kept in part["groups"].items():
            found[group] += kept["games"]
    return dict(found.most_common())


def files(name: str) -> list[Path]:
    """The PGN files of "NAME/GROUP", "NAME/all", or "NAME" if it only has one group. Anything unclear is an
    error: with a guess, games would be mixed or missing and nobody would know."""
    name, _, group = name.partition("/")
    info = manifest(name)
    if not info:
        raise DatabaseError(f"there is no database {name!r} here ({', '.join(here()) or 'there are none'}): "
                            "see game_databases.py")
    there = groups(info)
    if not group and len(there) == 1:
        group = next(iter(there))
    if group != "all" and group not in there:
        raise DatabaseError(f"{name} has " + ", ".join(f"{name}/{g} ({n:,} games)" for g, n in there.items()) +
                            f": say which, or {name}/all")
    found = [DATABASES / name / g / f for part in info["parts"].values() for g, kept in part["groups"].items()
             if group in (g, "all") for f in kept["files"]]
    missing = [f.name for f in found if not f.is_file()]
    if missing:
        raise DatabaseError(f"{name} has lost files ({', '.join(missing[:3])}): remove it and add it again")
    return found


# --------------------------------------------------------------------------- downloading

class Download:
    """A file on the web, read in pieces. With a limit it stops there: `cut` says that it did."""

    def __init__(self, url: str, limit: int | None = None):
        self.url, self.limit, self.got, self.cut = url, limit, 0, False
        try:
            self.answer = urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}))
        except urllib.error.HTTPError as e:
            raise FetchError(f"HTTP {e.code} for {url}{blocked_hint(url) if e.code == 403 else ''}") from None
        except urllib.error.URLError as e:
            raise FetchError(f"network error for {url}: {e.reason}{blocked_hint(url)}") from None
        except DROPPED as e:
            raise FetchError(dropped(url, e)) from None
        self.size = int(self.answer.headers.get("Content-Length") or 0)

    def read(self, n: int = CHUNK) -> bytes:
        if self.limit is not None and self.got >= self.limit:
            self.cut = not self.size or self.got < self.size
            return b""
        try:
            data = self.answer.read(n if n and n > 0 else CHUNK)
        except DROPPED as e:
            raise FetchError(dropped(self.url, e)) from None
        self.got += len(data)
        if not data and self.got < self.size:  # Python says nothing about it
            raise FetchError(dropped(self.url, OSError(f"{self.got} of {self.size} bytes")))
        return data

    def save(self, to: Path, sha256: str | None = None) -> Path:
        digest, progress = hashlib.sha256(), Progress(one_line=True)
        with self.answer, open(to, "wb") as f:
            while data := self.read():
                f.write(data)
                digest.update(data)
                progress(f"downloaded {self.got / 1e6:.0f} of {self.size / 1e6:.0f} MB")
        progress.end()
        if sha256 and digest.hexdigest() != sha256:
            raise FetchError(f"{self.url}: what arrived isn't what the site says it should be (checksum); try again")
        return to


# --------------------------------------------------------------------------- unpacking, as pieces of bytes

def unpack(path: Path) -> Iterator[bytes]:
    kind = path.suffix.lower()
    if kind == ".zip":
        try:
            with zipfile.ZipFile(path) as z:
                names = [n for n in z.namelist() if n.lower().endswith(".pgn")]
                if not names:
                    raise DatabaseError(f"no PGN in {path.name}")
                for name in names:
                    with z.open(name) as f:
                        yield from iter(lambda: f.read(CHUNK), b"")
                    yield b"\n"
        except zipfile.BadZipFile as e:
            raise DatabaseError(f"{path.name} can't be read: {e}") from None
    elif kind == ".7z":
        yield from un7z(path)
    else:
        with open(path, "rb") as f:
            yield from unzstd(f) if kind == ".zst" else iter(lambda: f.read(CHUNK), b"")


def zstd_reader():
    """What can read .zst here: Python's own module, the path of the program, or None."""
    try:
        from compression import zstd  # Python 3.14
        return zstd
    except ImportError:
        return shutil.which("zstd")


def unzstd(source) -> Iterator[bytes]:
    """`source` only needs read(). If its `cut` is true at the end, the data is expected to stop halfway."""
    reader = zstd_reader()
    if reader is None:
        raise DatabaseError("reading .zst files needs Python 3.14 or later, or the zstd program, and neither is here "
                            f"(this is Python {sys.version.split()[0]}). Ask the user before you install one. The other "
                            "databases don't need it")
    if not isinstance(reader, str):
        try:
            with reader.ZstdFile(source) as f:
                yield from iter(lambda: f.read(CHUNK), b"")
        except EOFError:
            if not getattr(source, "cut", False):
                raise DatabaseError("the .zst file is cut short") from None
        except reader.ZstdError as e:
            raise DatabaseError(f"the .zst file can't be read: {e}") from None
        return
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    program = subprocess.Popen([reader, "-dcq"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, creationflags=flags)
    failed: list[Exception] = []

    def feed():
        try:
            while data := source.read(CHUNK):
                program.stdin.write(data)
        except FetchError as e:
            failed.append(e)
        except (OSError, ValueError):
            pass  # we stopped reading: there were enough games
        finally:
            try:
                program.stdin.close()
            except OSError:
                pass

    feeder = threading.Thread(target=feed, daemon=True)
    feeder.start()
    try:
        yield from iter(lambda: program.stdout.read(CHUNK), b"")
        feeder.join()
        if failed:
            raise failed[0]
        if program.wait() and not getattr(source, "cut", False):
            raise DatabaseError("the .zst file is cut short or can't be read")
    finally:
        program.kill()
        program.stdout.close()
        program.wait()


def un7z(path: Path) -> Iterator[bytes]:
    """The contents of a .7z, one file after another. Only what PGN collections use: LZMA or LZMA2, no
    filters or password. By hand because Python has the compression but not the container, and the tar
    of Windows 10 fails and leaves a file full of zeros."""
    bad = DatabaseError(f"{path.name} is a kind of .7z that this can't read, or is damaged: unpack it with another "
                        "program (7-Zip) and add the PGN")
    try:
        with open(path, "rb") as f:
            start = f.read(32)
            if start[:6] != b"7z\xbc\xaf\x27\x1c":
                raise bad
            f.seek(32 + int.from_bytes(start[12:20], "little"))
            header = f.read(int.from_bytes(start[20:28], "little"))
            while header[:1] == b"\x17":  # the header is compressed too
                header = b"".join(_streams(f, header[1:]))
            if header[:2] != b"\x01\x04":
                raise bad
            yield from _streams(f, header[2:])
    except (IndexError, lzma.LZMAError):
        raise bad from None


def _streams(f, info: bytes) -> Iterator[bytes]:
    at = 0

    def byte() -> int:
        nonlocal at
        at += 1
        return info[at - 1]

    def number() -> int:  # the first byte's leading ones say how many more there are
        nonlocal at
        first, value, mask = byte(), 0, 0x80
        for i in range(8):
            if not first & mask:
                return value | (first & (mask - 1)) << 8 * i
            value |= byte() << 8 * i
            mask >>= 1
        return value

    def expect(*wanted: int) -> int:
        got = byte()
        if got not in wanted:
            raise lzma.LZMAError
        return got

    def checksums(count: int) -> list[int | None]:
        nonlocal at
        if not byte():
            raise lzma.LZMAError  # only some have one: never seen in these
        at += 4 * count
        return [int.from_bytes(info[at - 4 * (count - i):][:4], "little") for i in range(count)]

    expect(6)
    position, count = 32 + number(), number()
    expect(9)
    sizes = [number() for _ in range(count)]
    if expect(0, 10) == 10:
        checksums(count)
        expect(0)
    expect(7), expect(11)
    folders = number()
    expect(0)
    filters = []
    for _ in range(folders):
        expect(1)  # one step: no filters before the compression
        flags = byte()
        method = info[at:at + (flags & 15)]
        at += flags & 15
        if not flags & 0x20 or flags & 0x10:
            raise lzma.LZMAError
        size = number()
        options = info[at:at + size]
        at += size
        if method == b"\x21":
            n = options[0]
            filters.append({"id": lzma.FILTER_LZMA2, "dict_size": min((2 | n & 1) << (n // 2 + 11), 0xFFFFFFFF)})
        elif method == b"\x03\x01\x01":
            n = options[0]
            filters.append({"id": lzma.FILTER_LZMA1, "lc": n % 9, "lp": n // 9 % 5, "pb": n // 45,
                            "dict_size": int.from_bytes(options[1:5], "little")})
        else:
            raise lzma.LZMAError
    expect(12)
    lengths = [number() for _ in range(folders)]
    sums = checksums(folders) if expect(0, 10) == 10 else [None] * folders
    if folders != count:
        raise lzma.LZMAError
    for size, how, length, wanted in zip(sizes, filters, lengths, sums):
        f.seek(position)
        position += size
        unpacker, crc = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[how]), 0
        while length:
            packed = b""
            if unpacker.needs_input:
                packed = f.read(min(CHUNK, size))
                size -= len(packed)
            data = unpacker.decompress(packed, min(length, CHUNK))
            if not data and not packed:
                raise lzma.LZMAError
            crc = zlib.crc32(data, crc)
            length -= len(data)
            if data:
                yield data
        if wanted is not None and crc != wanted:
            raise lzma.LZMAError


# --------------------------------------------------------------------------- games

def split(pieces: Iterable[bytes], cut=lambda: False) -> Iterator[tuple[dict[bytes, bytes], bytes]]:
    """Each game, as its headers and its text. If the data was cut, without the last one: it may be half a game."""
    rest, lines, headers = b"", [], {}
    for piece in pieces:
        *whole, rest = (rest + piece).split(b"\n")
        for line in whole:
            line = line.removeprefix(b"\xef\xbb\xbf")  # some files start with this mark
            if line[:1] == b"[" and line.startswith(b"[Event "):
                if lines:
                    yield headers, b"\n".join(lines)
                lines, headers = [], {}
            if line[:1] == b"[" and b' "' in line:
                key, _, value = line[1:].partition(b' "')
                headers.setdefault(key, value.rpartition(b'"')[0])
            if headers:  # not what comes before the first game
                lines.append(line)
    if lines and not cut():
        yield headers, b"\n".join([*lines, rest])


def speed(time_control: bytes) -> str | None:
    """As Lichess names it, by how long a game of 40 moves would take."""
    m = re.fullmatch(rb"(\d+)\+(\d+)", time_control)
    if not m:
        return None
    seconds = int(m[1]) + 40 * int(m[2])
    return SPEEDS[(seconds >= 180) + (seconds >= 480) + (seconds >= 1500)]


def rating(headers: dict[bytes, bytes], who: bytes) -> int:
    value = headers.get(who + b"Elo", b"")
    return int(value) if value.isdigit() else 0


def group_of(headers: dict[bytes, bytes]) -> str:
    variant = re.sub(r"[^a-z0-9]", "", headers.get(b"Variant", b"").decode("latin-1").lower())
    group = {"": "standard", "normal": "standard", "fischerandom": "chess960", "fischerrandom": "chess960"}.get(variant, variant)
    if group == "standard" and headers.get(b"FEN", b"").split()[:4] not in ([], chess.STARTING_FEN.encode().split()[:4]):
        group = "positions"
    engine = b"BOT" in (headers.get(b"WhiteTitle"), headers.get(b"BlackTitle")) or \
        max(rating(headers, b"White"), rating(headers, b"Black")) >= ENGINE_RATING
    return group + "-engines" * engine


def moves_at(text: bytes) -> int:
    """Where the headers end."""
    return re.match(rb'(?:\s*\[\w+ +"[^\n]*(?:\n|$))*', text).end()


def left_out(headers: dict[bytes, bytes], text: bytes, filters: dict) -> str | None:
    """Why a game isn't wanted, or None if it is."""
    if filters.get("only") and (group := group_of(headers)) not in filters["only"]:
        return group
    if filters.get("ratings"):
        low, high = filters["ratings"]
        ratings = rating(headers, b"White"), rating(headers, b"Black")
        if not all(ratings):
            return "without ratings"
        if not all(low <= r <= high for r in ratings):
            return "other ratings"
    if filters.get("speeds") and speed(headers.get(b"TimeControl", b"")) not in filters["speeds"]:
        return "other speeds"
    if filters.get("evals") and b"[%eval " not in text:
        return "without evals"
    if not re.match(rb"\s*(?:\{[^}]*\}\s*)?\d+\s*\.", text[moves_at(text):]):
        return "without moves"
    return None


class Openings:
    """Names the opening of a game from the text of its moves, as chesskit.opening_name() does. Many games
    begin alike, so it remembers the boards of the first moves."""
    REMEMBER = 10

    def __init__(self):
        self.names, self.longest = openings_by_position()
        self.occupied = {chess.Board(f"{epd} 0 1").occupied for epd in self.names}  # quicker to rule out than an EPD
        self.known: dict[tuple[str, ...], tuple[chess.Board, tuple[str, str] | None]] = {(): (chess.Board(), None)}

    def of(self, moves: bytes) -> tuple[str, str] | None:
        """(ECO, name)"""
        text = re.sub(r"\{[^}]*\}|;[^\n]*", " ", moves.decode("latin-1"))
        while "(" in text and (shorter := re.sub(r"\([^()]*\)", " ", text)) != text:
            text = shorter
        sans = re.findall(r"(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O(?:-O)?|0-0(?:-0)?)", text[:1000])[:self.longest]
        start = tuple(sans[:self.REMEMBER])
        while start not in self.known:
            start = start[:-1]
        board, found = self.known[start]
        board = board.copy(stack=False)
        for i in range(len(start), len(sans)):
            try:
                board.push_san(sans[i])
            except ValueError:
                break
            if board.occupied in self.occupied:
                found = self.names.get(board.epd(), found)
            if i < self.REMEMBER:
                self.known[tuple(sans[:i + 1])] = board.copy(stack=False), found
        return found


@functools.cache
def named_openings() -> Openings:
    """Only one: it takes a moment to prepare."""
    return Openings()


def with_opening(headers: dict[bytes, bytes], text: bytes, openings: Openings) -> tuple[bytes, bool]:
    """The text with the ECO and Opening that it lacked, and whether any was added."""
    lacks = [k for k in (b"ECO", b"Opening") if headers.get(k, b"") in (b"", b"?")]
    at = moves_at(text)
    if not lacks or not (found := openings.of(text[at:])):
        return text, False
    values = {b"ECO": found[0].encode(), b"Opening": found[1].encode()}
    before = re.sub(rb'(?m)^\[(?:%s) +"\??"\]\r?\n' % b"|".join(lacks), b"", text[:at]).rstrip()
    return before + b"".join(b'\n[%s "%s"]' % (k, values[k]) for k in lacks) + b"\n\n" + text[at:].lstrip(), True


def as_utf8(text: bytes) -> bytes:
    text = text.replace(b"\r", b"").strip(b"\n") + b"\n\n"
    try:
        text.decode("utf-8")
        return text
    except UnicodeDecodeError:
        return text.decode("cp1252", "replace").encode("utf-8")


class Writer:
    """Saves the games of one part, each in its group. Nothing counts as here until keep()."""

    def __init__(self, folder: Path, part: str, openings: Openings):
        self.folder, self.part, self.openings = folder, part, openings
        self.games, self.out, self.named, self.last = Counter(), Counter(), 0, {}
        self.paths: dict[str, list[Path]] = {}
        self.open = {}

    def add(self, headers: dict[bytes, bytes], text: bytes) -> str:
        group = group_of(headers)
        if self.games[group] % PER_FILE == 0:
            if group in self.open:
                self.open[group].close()
            paths = self.paths.setdefault(group, [])
            paths.append(self.folder / group / f"{self.part}-{len(paths) + 1:02}.pgn")
            paths[-1].parent.mkdir(exist_ok=True)
            self.open[group] = open(f"{paths[-1]}.part", "wb")
        text = as_utf8(text)  # before anything is added to it
        if group.startswith("standard"):
            text, named = with_opening(headers, text, self.openings)
            self.named += named
        self.open[group].write(text)
        self.games[group] += 1
        self.last = headers
        return group

    def close(self) -> None:
        for file in self.open.values():
            file.close()

    def keep(self) -> dict:
        self.close()
        for p in itertools.chain(*self.paths.values()):
            os.replace(f"{p}.part", p)
        return {"groups": {group: {"games": self.games[group], "files": [p.name for p in paths],
                                   "bytes": sum(p.stat().st_size for p in paths)} for group, paths in self.paths.items()},
                "left_out": dict(self.out.most_common()), "openings_added": self.named, "added": dt.date.today().isoformat()}


# --------------------------------------------------------------------------- adding

def months(kind: str) -> list[str]:
    """The months that Lichess has, newest first."""
    found = re.findall(r"_(\d{4}-\d\d)\.pgn\.zst", http_get(f"{LICHESS}/{kind}/list.txt"))
    if not found:
        raise FetchError(f"{LICHESS}/{kind}/list.txt has no months: did the site change?")
    return sorted(set(found), reverse=True)


def players() -> dict[str, str]:
    """PGN Mentor's players: file name -> description."""
    page = http_get(f"{MENTOR}/files.html")
    found = {name: " ".join(html.unescape(text).split()) for name, text in
             re.findall(r'href="players/([^"/]+)\.zip" class="view".*?</td><td>(.*?)</td>', page, re.S)}
    if not found:
        raise FetchError(f"{MENTOR}/files.html has no players: did the site change?")
    return found


def chosen_months(opts, kind: str, default: int) -> list[str]:
    there = months(kind)
    if not opts.month:
        return there[:opts.months or default]
    asked = [m.strip() for m in opts.month.split(",")]
    if wrong := [m for m in asked if m not in there]:
        raise DatabaseError(f"Lichess has no {', '.join(wrong)}: it has {there[-1]} to {there[0]}, as YYYY-MM")
    return asked


def add(opts) -> None:
    source = opts.source
    path = None if source in SOURCES else Path(source)
    if path and not path.is_file():
        raise DatabaseError(f"{source!r} is neither a database ({', '.join(SOURCES)}) nor a file")
    allowed = {"broadcasts": {"months", "month"}, "online": {"month", "speeds", "max_mb", "variant"}, "correspondence": {"full"},
               "classics": {"players"}}.get(source, set())
    for option in ("months", "month", "speeds", "max_mb", "full", "players", "variant"):
        if getattr(opts, option) and option not in allowed:
            raise DatabaseError(f"--{option.replace('_', '-')} isn't for {source}")
    name = opts.name or (re.sub(r"[^\w-]+", "-", path.name.split(".")[0]).strip("-") if path else
                         f"{source}-{opts.variant}" if opts.variant else source)
    if not re.fullmatch(r"\w[\w-]*", name):
        raise DatabaseError(f"a name can only have letters, numbers, - and _: {name!r}")
    filters = {k: v for k, v in (("ratings", opts.ratings), ("speeds", opts.speeds), ("evals", opts.evals),
                                 ("only", opts.only)) if v}
    origin = path.name if path else f"{source} {opts.variant}" if opts.variant else source
    info = manifest(name) or {"source": origin, "filters": filters, "parts": {}}
    if info["source"] != origin or info["filters"] != filters:
        raise DatabaseError(f"{name} is here already, from {info['source']}, {describe(info['filters'])}. Give the same "
                            "filters to add to it, another --name to keep both, or remove it first")

    # What to read: the name of each part, and how to get its pieces of bytes.
    folder, wanted, limit = DATABASES / name, {}, opts.games
    download = folder / "download.part"
    if path:
        wanted[re.sub(r"[^\w-]+", "-", path.name)] = lambda: (unpack(path), None)
    elif source == "broadcasts":
        sums = dict(reversed(line.split()) for line in http_get(f"{LICHESS}/broadcast/sha256sums.txt").splitlines()
                    if len(line.split()) == 2)

        def month_of_broadcasts(month):
            file = f"lichess_db_broadcast_{month}.pgn.zip"
            saved = Download(f"{LICHESS}/broadcast/{file}").save(download, sums.get(file))
            return unpack(saved.replace(folder / "download.zip")), None

        for month in chosen_months(opts, "broadcast", 3):
            wanted[month] = lambda month=month: month_of_broadcasts(month)
    elif source == "online":
        limit, kind = limit or 10000, opts.variant or "standard"

        def start_of(month):
            if zstd_reader() is None:
                next(unzstd(None))  # it says what is missing, before downloading anything
            got = Download(f"{LICHESS}/{kind}/lichess_db_{kind}_rated_{month}.pgn.zst",
                           int((opts.max_mb or 500) * 1e6))
            return unzstd(got), got

        for month in chosen_months(opts, kind, 1):
            wanted[month] = lambda month=month: start_of(month)
    elif source == "correspondence":
        for number in (["001", "000"] if opts.full else ["001"]):
            wanted[number] = lambda number=number: (unpack(Download(f"{AJEDREZ}/AJ-CORR-PGN-{number}.7z").save(
                download).replace(folder / "download.7z")), None)
    else:
        there = players()
        if not opts.players:
            raise DatabaseError("whose games? --players Capablanca,Tal (list --players shows the names)")
        for asked in [p.strip() for p in opts.players.split(",")]:
            match = [p for p in there if p.lower() == asked.lower()]
            if not match:
                close = [p for p in there if asked.lower() in f"{p} {there[p]}".lower()] or \
                    difflib.get_close_matches(asked, there, 5)
                raise DatabaseError(f"no player {asked!r} in PGN Mentor" + (f": maybe {', '.join(close)}?" if close else ""))
            wanted[match[0]] = lambda p=match[0]: (unpack(Download(f"{MENTOR}/players/{p}.zip").save(
                download).replace(folder / "download.zip")), None)

    folder.mkdir(parents=True, exist_ok=True)
    total, openings = 0, named_openings()
    only_engines = bool(opts.only) and all(g.endswith("-engines") for g in opts.only)
    # Two famous players' files both have the games between them.
    seen = {_same(*g) for f in files(f"{name}/all") for g in split(unpack(f))} if source == "classics" and info["parts"] else set()
    try:
        for part, start in wanted.items():
            if part in info["parts"]:
                print(f"{part}: here already")
                continue
            if limit and total >= limit:
                print(f"{part}: not needed, there are {total:,} games already")
                continue
            pieces, got = start()
            writer, looked, enough, progress = Writer(folder, part, openings), 0, 0, Progress(one_line=True)
            try:
                for headers, text in split(pieces, lambda: bool(got and got.cut)):
                    looked += 1
                    if looked % 1000 == 0:
                        progress(lambda: f"{part}: kept {writer.games.total():,} of {looked:,} games read" +
                                 (f", {got.got / 1e6:.0f} MB" if got else ""))
                    why = left_out(headers, text, filters)
                    if not why and source == "classics":
                        same = _same(headers, text)
                        why = "here already" if same in seen else None
                        seen.add(same)
                    if why:
                        writer.out[why] += 1
                        continue
                    group = writer.add(headers, text)
                    enough += only_engines or not group.endswith("-engines")
                    if limit and total + enough >= limit:
                        break
            finally:
                writer.close()
                pieces.close()
                if got:
                    got.answer.close()
            progress.end()
            print(f"{part}: kept {writer.games.total():,} of the {looked:,} games read" + (
                "; left out: " + ", ".join(f"{n:,} {why}" for why, n in writer.out.most_common()) if writer.out else ""))
            if writer.named:
                print(f"  {writer.named:,} got their opening here")
            if got:
                when = b" ".join(writer.last.get(k, b"") for k in (b"UTCDate", b"UTCTime")).decode()
                print(f"  {got.got / 1e6:.0f} MB read of the month's {got.size / 1e6:,.0f}" + (
                    f", up to {when} UTC" if when.strip() else ""))
                if total + enough < limit:
                    print(f"  fewer than the {limit:,} asked for" + (": --max-mb was reached" if got.cut else ""))
            if not writer.games.total():
                continue
            info["parts"][part] = writer.keep()
            total += enough
            save(folder, info)
    finally:
        for leftover in [*folder.rglob("*.part"), *folder.glob("download.*")]:
            leftover.unlink(missing_ok=True)
        if not info["parts"]:
            shutil.rmtree(folder, ignore_errors=True)
    if not info["parts"]:
        raise DatabaseError("no game fits, so nothing was saved")
    print(f"\n{line_for(name, info)}\nin {folder.resolve()}\nIn toolkit.py: " +
          ", ".join(f'games("db:{name}/{g}")' for g in groups(info)))


def _same(headers: dict[bytes, bytes], text: bytes) -> bytes:
    moves = b"".join(text[moves_at(text):].split())
    return hashlib.sha1(b"|".join([headers.get(b"White", b""), headers.get(b"Black", b""), moves])).digest()


def save(folder: Path, info: dict) -> None:
    (folder / "database.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- CLI

def describe(filters: dict) -> str:
    said = []
    if filters.get("ratings"):
        low, high = filters["ratings"]
        said.append(f"both players rated {low}{f'-{high}' if high < ANY else ' or more'}")
    if filters.get("speeds"):
        said.append(", ".join(filters["speeds"]))
    if filters.get("evals"):
        said.append("only with evals")
    if filters.get("only"):
        said.append("only " + ", ".join(filters["only"]))
    return "; ".join(said) or "without filters"


def line_for(name: str, info: dict) -> str:
    parts = info["parts"]
    size = sum(kept["bytes"] for p in parts.values() for kept in p["groups"].values())
    return (f"{name}: {', '.join(f'{n:,} {g}' for g, n in groups(info).items())}; {size / 1e6:,.{0 if size > 1e7 else 1}f} MB, from {info['source']} "
            f"({', '.join(sorted(parts))}), {describe(info['filters'])}")


def rating_range(text: str) -> list[int]:
    m = re.fullmatch(r"(\d*)-(\d*)", text.strip())
    if not m or not (m[1] or m[2]):
        raise argparse.ArgumentTypeError(f"write a range, such as 1000-1399, 2200- or -1199, not {text!r}")
    low, high = int(m[1] or 0), int(m[2] or ANY)
    if low > high:
        raise argparse.ArgumentTypeError(f"{low} is more than {high}")
    return [low, high]


def speed_list(text: str) -> list[str]:
    asked = {s.strip() for s in text.split(",")}
    if wrong := asked - set(SPEEDS):
        raise argparse.ArgumentTypeError(f"not a speed: {', '.join(sorted(wrong))} (they are {', '.join(SPEEDS)})")
    return [s for s in SPEEDS if s in asked]


def group_list(text: str) -> list[str]:
    kinds = ["standard", "positions", *(v.lower() for v in VARIANTS)]
    asked = {g.strip().lower() for g in text.split(",")}
    if wrong := {g for g in asked if g.removesuffix("-engines") not in kinds}:
        raise argparse.ArgumentTypeError(f"not a group: {', '.join(sorted(wrong))} (they are {', '.join(kinds)}, and the "
                                         "same with -engines)")
    return sorted(asked)


def positive(text: str) -> int:
    if not text.isdigit() or not int(text):
        raise argparse.ArgumentTypeError(f"a number above 0, not {text!r}")
    return int(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list", help="what is here, and what can be added")
    p.add_argument("--players", nargs="?", const="", metavar="TEXT", help="the players in classics, or those with this text")
    p = sub.add_parser("add", help="download one, or add to one that is here")
    p.add_argument("source", help=f"{', '.join(SOURCES)}, or a file")
    p.add_argument("--name", help="what to call it (default: the source's name)")
    p.add_argument("--ratings", type=rating_range, metavar="LOW-HIGH", help="both players in this range; 2200- is 2200 or more")
    p.add_argument("--evals", action="store_true", help="only games with evals")
    p.add_argument("--only", type=group_list, metavar="GROUPS", help="keep only these groups, with commas (default: all)")
    p.add_argument("--games", type=positive, help="stop after this many games (default for online: 10000)")
    p.add_argument("--months", type=positive, help="broadcasts: the latest ones (default 3)")
    p.add_argument("--month", metavar="YYYY-MM", help="broadcasts, online: this one, or several with commas")
    p.add_argument("--speeds", type=speed_list, help=f"online: {','.join(SPEEDS)}")
    p.add_argument("--variant", choices=VARIANTS, help="online: the games of this variant, instead of ordinary chess")
    p.add_argument("--max-mb", type=positive, help="online: read at most this much of each month (default 500)")
    p.add_argument("--full", action="store_true", help="correspondence: the older 1.6 million games too")
    p.add_argument("--players", help="classics: whose games, with commas")
    p = sub.add_parser("remove", help="delete one from this computer")
    p.add_argument("name")
    opts = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if opts.command == "list" and opts.players is not None:
            for name, text in players().items():
                if opts.players.lower() in f"{name} {text}".lower():
                    print(f"{name}: {text}")
        elif opts.command == "list":
            print("Here:")
            for name, info in here().items():
                print(f"  {line_for(name, info)}\n    in {(DATABASES / name).resolve()}")
            if not here():
                print("  none")
            print("\nCan be added (--help says more):")
            for name, text in SOURCES.items():
                print(f"  {name}: {text}")
        elif opts.command == "add":
            need(chess=False)
            add(opts)
        else:
            need(chess=False)
            if opts.name not in here():
                raise DatabaseError(f"there is no database {opts.name!r} here ({', '.join(here()) or 'there are none'})")
            shutil.rmtree(DATABASES / opts.name)
            print(f"removed {opts.name}")
    except (FetchError, DatabaseError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
