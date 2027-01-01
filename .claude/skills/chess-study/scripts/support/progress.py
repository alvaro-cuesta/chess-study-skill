"""How a slow step is going, for whoever waits for it (not a command-line tool).

An agent reads what a tool prints through a pipe, maybe only now and then, and pays for every line. So nothing
in a quick step, and in a long one a whole line from time to time, less often as it goes on.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable

FIRST, LAST = 10, 60  # seconds from one line to the next, at the start and in the longest steps


class Progress:
    """Call it as often as you like: it only speaks when it's time. With one_line, a terminal shows a line that changes."""

    def __init__(self, one_line: bool = False):
        self.one_line, self.open = one_line, False
        self.began = self.said = time.monotonic()

    def __call__(self, text: str | Callable[[], str]) -> None:
        now = time.monotonic()
        same_line = self.one_line and sys.stderr.isatty()
        if now - self.said < (0.2 if same_line else min(LAST, max(FIRST, (now - self.began) / 10))):
            return
        self.said, self.open = now, same_line
        text = text if isinstance(text, str) else text()
        print(f"\r  {text}   " if same_line else f"  {text}", end="" if same_line else "\n", file=sys.stderr, flush=True)

    def end(self) -> None:
        """Before printing anything else."""
        if self.open:
            print(file=sys.stderr)
        self.open = False


def say(text: str) -> None:
    """Something that happens once, such as having to wait."""
    print(f"  {text}", file=sys.stderr, flush=True)
