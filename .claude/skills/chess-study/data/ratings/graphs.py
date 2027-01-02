#!/usr/bin/env python3
"""Draw the graphs of METHOD.md again, from the files of `measure.py table` and the answers to the first
games of Chess.com (cc-maia.jsonl), which the table doesn't use.

  graphs.py people.json li-maia.jsonl cc-maia.jsonl li-clock-maia.jsonl cc-clock-maia.jsonl
"""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure  # noqa: E402

INK, SOFT, GRID, SURFACE = "#191919", "#666666", "#e4e4e4", "#ffffff"
# Told apart with any color vision, three at most in a graph
COLORS = "#257de0", "#f47230", "#00b894"
BY_MINUTES = {1: "#84b9f3", 2: "#84b9f3", 3: "#519ced", 5: "#2370cd", 10: "#1757ac", 15: "#0e3d7e"}
SIDE, GAP, LEFT, TOP, BOTTOM = 250, 84, 56, 84, 46


class Panel:
    """One graph of the row: its axes, its lines, and their names at the right end."""

    def __init__(self, place: int, title: str, x: tuple, y: tuple, size: int = SIDE):
        self.left, self.title, self.x, self.y, self.size = LEFT + place * (size + GAP), title, x, y, size
        self.shapes: list[str] = []
        self.names: list[tuple[float, str]] = []

    def at(self, x: float, y: float) -> tuple[float, float]:
        return (self.left + (x - self.x[0]) / (self.x[1] - self.x[0]) * self.size,
                TOP + SIDE - (y - self.y[0]) / (self.y[1] - self.y[0]) * SIDE)

    def path(self, points) -> str:
        inside = [p for p in points if self.y[0] <= p[1] <= self.y[1] and self.x[0] <= p[0] <= self.x[1]]
        return " ".join(f"{a:.1f},{b:.1f}" for a, b in (self.at(*p) for p in inside))

    def line(self, points, color: str, name: str = "", dashed: bool = False) -> None:
        points = [(float(a), float(b)) for a, b in points]
        style = f'stroke="{SOFT}" stroke-width="1.5" stroke-dasharray="6 4"' if dashed else f'stroke="{color}" stroke-width="2"'
        self.shapes.append(f'<polyline points="{self.path(points)}" fill="none" stroke-linejoin="round" stroke-linecap="round" {style}/>')
        if name:
            self.names.append((self.at(*[p for p in points if self.y[0] <= p[1] <= self.y[1]][-1])[1], name))

    def dots(self, points, color: str) -> None:
        for a, b in (self.at(*p) for p in points):
            self.shapes.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4" fill="{color}" stroke="{SURFACE}" stroke-width="2"/>')

    def area(self, low, high, color: str) -> None:
        self.shapes.append(f'<polygon points="{self.path(low)} {self.path(high[::-1])}" fill="{color}" fill-opacity=".18"/>')

    def svg(self, x_name: str, sign: bool) -> str:
        right, under = self.left + self.size, TOP + SIDE
        out = [text(self.left, TOP - 14, self.title, INK, weight=600)]
        for v in range(*self.y[:2], self.y[2]):
            y = self.at(self.x[0], v)[1]
            out.append(f'<line x1="{self.left}" x2="{right}" y1="{y:.1f}" y2="{y:.1f}" stroke="{SOFT if sign and v == 0 else GRID}"/>')
            out.append(text(self.left - 8, y + 4, f"{v:+d}" if sign and v else str(v), SOFT, "end"))
        for v in range(*self.x[:2], self.x[2]):
            out.append(text(self.at(v, self.y[0])[0], under + 18, str(v), SOFT, "middle"))
        out.append(text(self.left + self.size / 2, under + 38, x_name, SOFT, "middle"))
        out += self.shapes
        last = 0.0
        for y, name in sorted(self.names):  # far enough apart to be read
            last = max(y, last + 14)
            out.append(text(right + 6, last + 4, name, INK))
        return "\n".join(out)


def text(x: float, y: float, words: str, color: str, anchor: str = "start", weight: int = 400) -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{escape(words)}</text>'


def picture(title: str, y_name: str, x_name: str, panels: list[Panel], key: dict[str, str], sign: bool = False) -> str:
    width, height = panels[-1].left + panels[-1].size + GAP, TOP + SIDE + BOTTOM
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="12" role="img" aria-label="{escape(title)}">',
           f'<rect width="{width}" height="{height}" rx="8" fill="{SURFACE}"/>', text(16, 24, title, INK, weight=600)]
    x = 16.0
    out.append(text(x, 46, y_name, SOFT))
    x += 7 * len(y_name) + 16
    for name, color in key.items():
        out.append(f'<line x1="{x:.0f}" x2="{x + 16:.0f}" y1="42" y2="42" stroke="{color or SOFT}" stroke-width="2"'
                   + ('' if color else ' stroke-dasharray="6 4"') + "/>" + text(x + 22, 46, name, INK))
        x += 22 + 7 * len(name) + 16
    return "\n".join([*out, *(p.svg(x_name, sign) for p in panels), "</svg>", ""])


def of_each_rating(found: dict, answers: dict) -> str:
    import numpy as np
    panels = []
    for i, (site, name) in enumerate((("lichess", "Lichess"), ("chesscom", "Chess.com"))):
        p = Panel(i, name, (400, 2601, 400), (400, 2601, 400), size=330)
        p.line([(600, 600), (2600, 2600)], "", dashed=True)
        for speed, color in zip(measure.SPEEDS, COLORS):
            ratings, losses, _ = answers[f"{site} {speed}"]
            to = [r for r in range(450, 2551, 50) if np.percentile(ratings, 2) <= r <= np.percentile(ratings, 98)]
            p.line([(r, np.polyval(found["curves"][f"{site} {speed}"], r)) for r in to], color, speed)
            for low in range(400, 2401, 200):  # each group by itself
                group = losses[(ratings >= low) & (ratings < low + 200)]
                if len(group) >= 150:
                    tried = np.arange(600, 2601, 10)
                    best = tried[np.argmin([measure.loss_at(group, np.full(len(group), e)).mean() for e in tried])]
                    if best > 600:
                        p.dots([(low + 100, best)], color)
        panels.append(p)
    return picture("The Maia-3 rating that plays like the people of each rating", "Maia-3's rating", "Rating on the site", panels,
                   {**dict(zip(measure.SPEEDS, COLORS)), "the same number": ""})


def of_each_speed(found: dict) -> str:
    import numpy as np
    p = Panel(0, "The line matches ranks, as the table does. Half of the people are in the band", (800, 2401, 400), (600, 2601, 400), size=420)
    p.line([(800, 800), (2400, 2400)], "", dashed=True)
    for speed, color in zip(("bullet", "rapid"), (COLORS[0], COLORS[2])):
        pairs = np.array([(q["blitz"], q[speed]) for q in found["people"] if "blitz" in q and speed in q], float)
        middle, low, high = range(800, 2401, 100), [], []
        for b in middle:
            near = pairs[abs(pairs[:, 0] - b) <= 100, 1]
            low.append((b, np.percentile(near, 25)))
            high.append((b, np.percentile(near, 75)))
        p.area(low, high, color)
        p.line([(b, np.polyval(found["jump"][speed], b)) for b in middle], color, speed)
    return picture("The same people's ratings at other speeds, on Lichess", "Bullet or rapid", "Blitz", [p],
                   {"bullet": COLORS[0], "rapid": COLORS[2], "the same number": ""})


def of_each_site(found: dict) -> str:
    key = dict(zip(("by the moves", "by the people", "the table"), COLORS))
    panels = []
    for i, speed in enumerate(measure.SPEEDS):
        p = Panel(i, speed.capitalize(), (400, 2401, 400), (400, 2801, 400))
        p.line([(400, 400), (2400, 2400)], "", dashed=True)
        for points, color in zip(found["signals"][speed], key.values()):
            p.line(zip(measure.LADDER, points), color)
        rows = [found["person"](maia) for maia in range(1000, 2401, 50)]
        p.line([(r["chesscom", speed], r["lichess", speed]) for r in rows], key["the table"])
        panels.append(p)
    return picture("From Chess.com to Lichess, by each signal", "Lichess", "Chess.com", panels, {**key, "the same number": ""})


def of_each_clock(found: dict, site: str) -> str:
    groups = {"No increment": lambda s: s == 0, "1 or 2 seconds more a move": lambda s: 0 < s < 3, "3 seconds or more": lambda s: s >= 3}
    panels = []
    for i, (title, belongs) in enumerate(groups.items()):
        p = Panel(i, title, (1000, 2201, 400), (-500, 401, 100))
        for clock in measure.SPEED_OF:
            minutes, increment = map(int, clock.split("+"))
            if belongs(increment) and site in found["clock"](1500, clock):
                points = [(m, found["clock"](m, clock)[site]) for m in range(1000, 2201, 100)]
                p.line(points, BY_MINUTES[minutes], clock)
        panels.append(p)
    return picture(f"What each time control changes on {'Lichess' if site == 'lichess' else 'Chess.com'}, against the level in the table", "Maia-3's rating, less the level",
                   "Level in the table", panels, {}, sign=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("people")
    ap.add_argument("answers", nargs="+", help="of both sites, by speed and by clock")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent, help="folder (default: this one)")
    opts = ap.parse_args(argv)
    found = measure.together(opts.people, opts.answers)
    for name, drawn in {"each-rating": of_each_rating(found, measure.answers(opts.answers)), "each-speed": of_each_speed(found),
                        "each-site": of_each_site(found), "each-clock-lichess": of_each_clock(found, "lichess"),
                        "each-clock-chesscom": of_each_clock(found, "chesscom")}.items():
        (opts.out / f"{name}.svg").write_text(drawn, encoding="utf-8", newline="\n")
        print(opts.out / f"{name}.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
