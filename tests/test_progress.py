"""progress.py: what slow tools say while they work."""

import io
import unittest
from unittest import mock

import helpers  # noqa: F401
import progress


class Terminal(io.StringIO):
    def isatty(self):
        return True


class Progress(unittest.TestCase):
    def says(self, moments, err, **options) -> list[float]:
        """At which of those seconds it says something."""
        now, said = [0.0], []
        with mock.patch.object(progress.time, "monotonic", lambda: now[0]), mock.patch("sys.stderr", err):
            p = progress.Progress(**options)
            for now[0] in moments:
                before = len(err.getvalue())
                p(lambda: f"{now[0]:.0f} s")
                if len(err.getvalue()) > before:
                    said.append(now[0])
            p.end()
        return said

    def test_quick_steps_say_nothing_and_long_ones_less_and_less(self):
        said = self.says(range(3001), err := io.StringIO())
        self.assertEqual(said[:3], [10, 20, 30])
        self.assertTrue(all(b - a <= 61 for a, b in zip(said, said[1:])), said)
        self.assertLess(len(said), 75)  # 50 minutes: an agent reads all of it
        self.assertEqual(err.getvalue().splitlines()[0], "  10 s")
        self.assertEqual(self.says(range(10), io.StringIO()), [])

    def test_one_line_in_a_terminal_only_if_asked(self):
        self.says(range(5), err := Terminal(), one_line=True)
        self.assertEqual(err.getvalue().count("\n"), 1)
        self.assertIn("\r  4 s", err.getvalue())
        self.says(range(31), err := io.StringIO(), one_line=True)  # nobody would see it change
        self.assertEqual(err.getvalue(), "  10 s\n  20 s\n  30 s\n")

    def test_what_it_would_say_is_only_worked_out_when_it_is_said(self):
        progress.Progress()(lambda: self.fail("asked too early"))


if __name__ == "__main__":
    unittest.main()
