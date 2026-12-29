#!/usr/bin/env python3
"""Keep data/knowledge/lessons.md consistent: add games to lessons, add lessons, recount.

lessons.md holds one section per lesson (a rule for the board), each with a summary line
(missed and applied counts, first and last dates, the gap between misses) and a table
with one row per game; the "Not learned yet" table at the top lists the lessons missed in
two or more games. The format is in references/coach/REVIEW.md, "Remembering lessons". Editing it by
hand means recounting by hand; this tool fills in the row from the game and recounts.

  list      the lessons, with their counts
  add       a game under a lesson: the row is built from the PGN and engine/analysis.json
            (date, opening and opponent, color, speed, the move with its judgment, the
            clock, both links); you give the lesson, the result and what happened
  new       a new lesson section (the first one creates the file)
  recount   rewrite every summary line and the "Not learned yet" table from the rows, and
            how each game is named, from its PGN

Examples:
  lessons.py list
  lessons.py add --lesson "List your captures" --game data/games/lichess-game-abcd1234 --at 16w \\
      --missed --what "After 15. Bg5 Qd6, 16. Bxd8 Qxd8 wins the exchange (+3.67)."
  lessons.py add --lesson knight --game data/games/lichess-game-abc12345 --at 20b --applied \\
      --what "Saw that ...Nd4 would fork c2 and e2, and covered c2 first."
  lessons.py new --title "Castle where your rooks join your plan" \\
      --rule "Before castling, ask which files your pawn breaks need..." --training "pin,fork"
  lessons.py recount

Notes:
- One row per game per lesson. --replace rewrites this game's whole row, "What happened"
  included, and prints the old text: put what is still true into --what.
- Every command recounts. Use recount alone after a hand edit.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from chesskit import ChessError, find_node, load_game, move_label, opening_name, user_color  # noqa: E402
from links import analysis_link, game_link, game_meta  # noqa: E402
from paths import GAMES, KNOWLEDGE, check, need  # noqa: E402

import chess  # noqa: E402

LESSONS = KNOWLEDGE / "lessons.md"
HEADER = "| Date | | Game | Move | Clock | What happened | Links |"
SEPARATOR = "|---|---|---|---|---|---|---|"
NOT_LEARNED = "Not learned yet"
OLD_NOT_LEARNED = "Not learnt yet"  # its title in files written before 2026-12-27
DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
PREAMBLE = """# Lessons

Rules for the board drawn from reviewed games. Each lesson has a table of every game
where it came up, newest first. Missed in two or more games = not learned yet. Format and
rules: the skill's `references/coach/REVIEW.md`, "Remembering lessons".

"""
# Its lines in files written before 2026-12-29, and what they are now.
OLD_PREAMBLE = {
    "where it came up, newest first. Missed in two or more games = not learnt yet. Format and": PREAMBLE.splitlines()[3],
    "rules: the skill's `COACH.md`, \"Remembering lessons\".": PREAMBLE.splitlines()[4],
}
GAME_DIR = re.compile(r"\]\(\.\./games/([^/)]+)/")


# --------------------------------------------------------------------------- parsing

def anchor(title: str) -> str:
    """GitHub-style heading anchor."""
    a = re.sub(r"[^\w\- ]", "", title.lower()).strip()
    return re.sub(r" ", "-", a)


def one_line(text: str) -> str:
    """Text that is safe in a table cell or a heading: a line break or a | would end it."""
    return " ".join(text.split()).replace("|", "/")


def split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


class Lesson:
    def __init__(self, title: str, lines: list[str]):
        self.title = title
        self.lines = lines  # the section's lines, heading excluded

    @property
    def table_at(self) -> int | None:
        for i, line in enumerate(self.lines):
            if line.strip() == HEADER:
                return i
        return None

    def rows(self) -> list[list[str]]:
        i = self.table_at
        if i is None:
            return []
        out = []
        for line in self.lines[i + 2:]:
            if not line.startswith("|"):
                break
            out.append(split_row(line))
        return out

    def set_rows(self, rows: list[list[str]]) -> None:
        i = self.table_at
        end = i + 2
        while end < len(self.lines) and self.lines[end].startswith("|"):
            end += 1
        self.lines[i + 2:end] = ["|" + "|".join(f" {c} " if c else " " for c in r) + "|" for r in rows]

    def summary_span(self) -> tuple[int, int] | None:
        """Line range of the paragraph starting with **Missed."""
        for i, line in enumerate(self.lines):
            if line.startswith("**Missed"):
                j = i + 1
                while j < len(self.lines) and self.lines[j].strip() and not self.lines[j].startswith("|"):
                    j += 1
                return i, j
        return None

    def counts(self) -> dict:
        rows = self.rows()
        missed = [r for r in rows if r[1].lower() == "missed"]
        applied = [r for r in rows if r[1].lower() == "applied"]
        return {"missed": len(missed), "applied": len(applied), "rows": rows,
                "missed_dates": sorted(d for r in missed if (d := row_date(r))),
                "dates": sorted(d for r in rows if (d := row_date(r))),
                "undated": [r[0] for r in rows if r[0].lower().startswith("before")]}

    def not_learned(self) -> bool:
        """Missed in 2+ games, and not applied since the last miss."""
        c = self.counts()
        if c["missed"] < 2:
            return False
        last_missed = c["missed_dates"][-1] if c["missed_dates"] else ""
        applied_since = [r for r in c["rows"] if r[1].lower() == "applied"
                         and (row_date(r) or "") > last_missed]
        return not applied_since


def row_date(row: list[str]) -> str | None:
    if row[0].lower().startswith("before"):
        return None
    m = DATE.search(row[0])
    return m.group(1) if m else None


def row_game(row: list[str]) -> str | None:
    """The row's game folder name, which identifies the game."""
    m = GAME_DIR.search(row[2])
    return m.group(1) if m else None


def gap_text(a: str, b: str) -> str:
    days = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
    if days < 45:
        return f"~{days} days"
    return f"~{round(days / 30.4)} months"


def parse(text: str) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """The preamble lines and (heading, lines) for each ## section."""
    pre, sections, cur = [], [], None
    for line in text.splitlines():
        if line.startswith("## "):
            title = line[3:].strip()
            cur = (NOT_LEARNED if title == OLD_NOT_LEARNED else title, [])
            sections.append(cur)
        elif cur is None:
            pre.append(OLD_PREAMBLE.get(line, line))
        else:
            cur[1].append(line)
    return pre, sections


def load() -> tuple[list[str], list[tuple[str, list[str]]]]:
    check()
    if not LESSONS.exists():  # no lessons yet: `new` creates the file
        return PREAMBLE.splitlines(), []
    return parse(LESSONS.read_text(encoding="utf-8"))


def lessons_of(sections) -> list[Lesson]:
    return [Lesson(t, ls) for t, ls in sections if t != NOT_LEARNED and any(
        line.strip() == HEADER for line in ls)]


def save(pre, sections) -> None:
    out = list(pre)
    for title, lines in sections:
        if out and out[-1].strip():
            out.append("")
        out.append(f"## {title}")
        out.extend(lines)
    need()
    LESSONS.parent.mkdir(parents=True, exist_ok=True)
    LESSONS.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- recount

def recount(pre, sections) -> list[str]:
    """Rewrite summary lines and the Not learned yet table. Returns warnings."""
    warnings = []
    lessons = lessons_of(sections)
    for les in lessons:
        rows = les.rows()
        for r in rows:
            folder = GAMES / (row_game(r) or "")
            if row_game(r) and (folder / "source.pgn").exists():
                r[2] = game_cell(load_game(str(folder / "source.pgn")), folder, r[3])
        games = [g for r in rows if (g := row_game(r))]
        dupes = {g for g in games if games.count(g) > 1}
        if dupes:
            warnings.append(f"{les.title}: more than one row for {', '.join(sorted(dupes))} (one row per game)")
        rows.sort(key=lambda r: row_date(r) or "0000", reverse=True)
        les.set_rows(rows)
        c = les.counts()
        items = [f"**Missed {c['missed']} · Applied {c['applied']}**"]
        if c["undated"]:
            items.append(f"first {c['undated'][-1]} (game not recorded)")
        elif len(c["dates"]) >= 2:
            items.append(f"first {c['dates'][0]}")
        last = c["missed_dates"][-1] if c["missed_dates"] else (c["dates"][-1] if c["dates"] else None)
        if last:
            items.append(f"last {last}")
        if len(c["missed_dates"]) >= 2:
            items.append(f"gap {gap_text(c['missed_dates'][-2], c['missed_dates'][-1])}")
        span = les.summary_span()
        if span is None:
            i = next(k for k, line in enumerate(les.lines) if line.strip() == HEADER)
            les.lines[i:i] = [" · ".join(items), ""]
            continue
        a, b = span
        # replace only the counts and dates; keep the rest (training links, notes) as written
        old = "\n".join(les.lines[a:b])
        rest = re.sub(r"^\*\*Missed[^*]*\*\*", "", old)
        rest = re.sub(r"[ \t]*·[ \t]*(first|last|gap)\b[^·\n]*?(?=[ \t]*(·|\n|$))", "", rest)
        les.lines[a:b] = (" · ".join(items) + rest).split("\n")
    # the Not learned yet table
    nl = [les for les in lessons if les.not_learned()]
    nl.sort(key=lambda les: (-les.counts()["missed"], [-int(x) for x in
                             (les.counts()["missed_dates"] or ["0000-00-00"])[-1].split("-")]))
    table = ["", "| Lesson | Missed | Applied | Last missed |", "|---|---|---|---|"]
    for les in nl:
        c = les.counts()
        table.append(f"| [{les.title}](#{anchor(les.title)}) | {c['missed']} | {c['applied']} | "
                     f"{c['missed_dates'][-1] if c['missed_dates'] else '-'} |")
    if not nl:
        table.append("| (none) | | | |")
    table.append("")
    for idx, (title, lines) in enumerate(sections):
        if title == NOT_LEARNED:
            sections[idx] = (title, table)
            break
    else:
        sections.insert(0, (NOT_LEARNED, table))
    return warnings


def wrap(text: str, width: int = 88) -> list[str]:
    """Wrap at ' · ' boundaries and spaces, without breaking markdown links."""
    words, lines, cur = re.split(r"(?<=\)) |(?<=·) | (?=·)| (?!\S*\))", text), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        lines.append(cur)
    return lines


# --------------------------------------------------------------------------- add / new

def speed_of(headers) -> str:
    tc = headers.get("TimeControl", "")
    if "/" in tc:
        return "correspondence"
    m = re.fullmatch(r"(\d+)(?:\+(\d+))?", tc)
    if not m:
        event = headers.get("Event", "").lower()
        return next((s for s in ("bullet", "blitz", "rapid", "classical", "correspondence")
                     if s in event), "?")
    est = int(m.group(1)) + 40 * int(m.group(2) or 0)
    return ("ultrabullet" if est < 30 else "bullet" if est < 180 else "blitz" if est < 480
            else "rapid" if est < 1500 else "classical")


def fmt_clock(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def game_cell(game, game_dir: Path, move: str) -> str:
    """The Game column: "[Scotch Game vs <opponent>](review) (<id>), White, rapid". When no
    account of the user's is saved, or both players are, they are whoever played the lesson's `move`."""
    h = game.headers
    opening = h.get("Opening") or (opening_name(game.end().board()) or {}).get("name") or "Unnamed opening"
    me = user_color(game)
    if me is None and (m := re.match(r"\W*\d+(\.\.\.|\.)", move)):
        me = chess.BLACK if m[1] == "..." else chess.WHITE
    white, black = h.get("White", "?"), h.get("Black", "?")
    players = {chess.WHITE: f"vs {black}", chess.BLACK: f"vs {white}", None: f"{white} vs {black}"}[me]
    gid = game_meta(str(game_dir / "source.pgn")).get("id") or game_dir.name
    short = re.sub(r"^(lichess|chesscom)-(game|live|daily)-", "", gid)
    color = {chess.WHITE: "White", chess.BLACK: "Black", None: "?"}[me]
    name = f"{opening.split(':')[0]} {players}".replace("|", "/")
    return f"[{name}](../games/{game_dir.name}/review/review.md) ({short}), {color}, {speed_of(h)}"


def build_row(game_dir: Path, at: str, result: str, what: str) -> list[str]:
    pgn = game_dir / "source.pgn"
    game = load_game(str(pgn))
    node = find_node(game, at)
    if node.move is None:
        raise ChessError("--at must select a move (e.g. 16w), not the start")
    h = game.headers
    date = (h.get("UTCDate") or h.get("Date") or "").replace(".", "-")
    if not DATE.fullmatch(date):
        raise ChessError(f"no usable date in the PGN ({date!r})")
    before = node.parent.board()
    label = move_label(before, node.move)
    timing = "?" if node.clock() is None else f"{fmt_clock(node.clock())} left"
    analysis = game_dir / "engine" / "analysis.json"
    if analysis.exists():
        moves = json.loads(analysis.read_text(encoding="utf-8")).get("moves", [])
        m = next((x for x in moves if x.get("ply") == node.ply()), None)
        if m:
            label += {"blunder": "??", "mistake": "?", "inaccuracy": "?!"}.get(
                (m.get("judgment") or "").lower(), "")
            spent, left = m.get("time_spent"), m.get("clock")
            if spent is not None or left is not None:
                timing = f"{int(round(spent))} s, {fmt_clock(left)} left" if spent is not None \
                    else f"{fmt_clock(left)} left"
    meta = game_meta(str(pgn))
    white_bottom = meta.get("orientation") != "black"
    glink = game_link(game, node.parent.ply(), white_bottom, meta.get("url"))
    blink = analysis_link(before, white_bottom)
    links = " · ".join(x for x in (f"[game]({glink})" if glink else "", f"[explore]({blink})") if x)
    return [date, result.capitalize(), game_cell(game, game_dir, label),
            label, timing, one_line(what), links]


def find_lesson(lessons: list[Lesson], key: str) -> Lesson:
    k = key.lower().lstrip("#")
    exact = [les for les in lessons if les.title.lower() == k or anchor(les.title) == k]
    if exact:
        return exact[0]
    hits = [les for les in lessons if k in les.title.lower()]
    if len(hits) == 1:
        return hits[0]
    names = ", ".join(f'"{les.title}"' for les in (hits or lessons))
    raise ChessError(f"{'several' if hits else 'no'} lessons match {key!r}: {names}")


def new_section(title: str, rule: str, training: list[str]) -> list[str]:
    quote = ["> " + line for line in wrap(rule, 86)]
    summary = "**Missed 0 · Applied 0**"
    if training:
        summary += " · Training: " + ", ".join(f"[{t}](https://lichess.org/training/{t})" for t in training)
    return [*quote, "", summary, "", HEADER, SEPARATOR, ""]


# --------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Keep data/knowledge/lessons.md consistent.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n", 1)[1].strip())
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="the lessons and their counts")
    a = sub.add_parser("add", help="add a game under a lesson")
    a.add_argument("--lesson", required=True, help="title, anchor, or a unique part of the title")
    a.add_argument("--game", required=True, help="the game's folder, e.g. data/games/lichess-game-abcd1234")
    a.add_argument("--at", required=True, help="the move, e.g. 16w or 22b")
    r = a.add_mutually_exclusive_group(required=True)
    r.add_argument("--missed", action="store_true")
    r.add_argument("--applied", action="store_true")
    a.add_argument("--what", required=True, help="what happened, with the better move and its short line")
    a.add_argument("--replace", action="store_true", help="replace this game's existing row, its text included")
    n = sub.add_parser("new", help="add a lesson")
    n.add_argument("--title", required=True)
    n.add_argument("--rule", required=True, help="the rule, as a question or habit for the board")
    n.add_argument("--training", default="", help="Lichess puzzle themes, comma separated")
    sub.add_parser("recount", help="rewrite the summaries and the Not learned yet table")
    opts = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        pre, sections = load()
        lessons = lessons_of(sections)
        if not lessons and opts.cmd != "new":
            raise ChessError(f"no lessons in {LESSONS}: add the first with `lessons.py new` "
                             "(from the folder that has data/)")
        if opts.cmd == "list":
            for les in lessons:
                c = les.counts()
                flag = "  (not learned yet)" if les.not_learned() else ""
                print(f"Missed {c['missed']} · Applied {c['applied']}  {les.title}{flag}")
            return 0
        if opts.cmd == "add":
            les = find_lesson(lessons, opts.lesson)
            row = build_row(Path(opts.game), opts.at, "missed" if opts.missed else "applied", opts.what)
            rows = les.rows()
            same = [i for i, x in enumerate(rows) if row_game(x) == row_game(row)]
            if same and not opts.replace:
                raise ChessError(f'"{les.title}" already has a row for {Path(opts.game).name} (one row per game; '
                                 "--replace to overwrite it)")
            for i in reversed(same):
                print(f"Replaced text: {rows.pop(i)[5]}")
            rows.append(row)
            les.set_rows(rows)
            print(f'Added to "{les.title}": ' + " | ".join(row[:5]))
        if opts.cmd == "new":
            opts.title, opts.rule = one_line(opts.title), " ".join(opts.rule.split())
            if any(les.title.lower() == opts.title.lower() for les in lessons):
                raise ChessError(f'a lesson "{opts.title}" already exists')
            training = [t.strip() for t in opts.training.split(",") if t.strip()]
            pos = next((i for i, (t, _) in enumerate(sections) if t.startswith("Seen once")), len(sections))
            sections.insert(pos, (opts.title, new_section(opts.title, opts.rule, training)))
            print(f'New lesson "{opts.title}" (#{anchor(opts.title)}); add its game with `lessons.py add`')
        warnings = recount(pre, sections)
        save(pre, sections)
        for w in warnings:
            print(f"warning: {w}", file=sys.stderr)
        if opts.cmd == "recount":
            print(f"Recounted {len(lessons_of(sections))} lessons in {LESSONS}")
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
