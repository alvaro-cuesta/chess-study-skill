"""The libraries that the skill brings with it, in scripts/vendor/."""

import base64
import csv
import hashlib
import subprocess
import sys
import unittest
from unittest import mock

from helpers import SCRIPTS, TempDirTest

VENDOR = SCRIPTS / "vendor"


class Vendor(TempDirTest):
    def test_the_files_are_the_published_ones(self):
        """RECORD is the list that the package itself brings, with the SHA-256 of each file."""
        (record,) = VENDOR.glob("chess-*.dist-info/RECORD")
        rows = [r for r in csv.reader(record.read_text(encoding="utf-8").splitlines()) if r[1]]
        for name, sha, _ in rows:
            with self.subTest(name):
                got = base64.urlsafe_b64encode(hashlib.sha256((VENDOR / name).read_bytes()).digest()).decode()
                self.assertEqual("sha256=" + got.rstrip("="), sha)
        there = {p.relative_to(VENDOR).as_posix() for d in VENDOR.iterdir() if d.is_dir()
                 for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        self.assertEqual(there - {r[0] for r in rows}, {record.relative_to(VENDOR).as_posix()})
        self.assertTrue(any("LICENSE" in n for n in there))

    def test_the_tools_use_it_and_not_another_version(self):
        """Each computer had the version that pip gave it that day."""
        other = self.dir / "chess"  # as if pip had installed one
        other.mkdir()
        (other / "__init__.py").write_text("raise SystemExit('the wrong one')")
        with mock.patch.dict("os.environ", PYTHONPATH=str(self.dir)):
            for tool in ("position/inspect_position.py", "platforms/player_games.py", "engine/eval_position.py"):
                code = ("import runpy, sys; sys.argv[1:] = ['--help']\n"
                        f"try: runpy.run_path({str(SCRIPTS / tool)!r}, run_name='__main__')\n"
                        "except SystemExit as e: assert not e.code, e.code\n"
                        "import chess; print('from', chess.__file__)")
                p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
                with self.subTest(tool):
                    self.assertIn(f"from {VENDOR}", p.stdout, p.stderr)

    def test_an_old_python_is_told_what_it_needs(self):
        """The library doesn't work there, and its error wouldn't say why."""
        for module in ("chesskit", "paths"):
            code = (f"import sys; sys.version_info = (3, 10, 4); sys.path.insert(0, {str(SCRIPTS / 'support')!r})\n"
                    f"import {module}")
            p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
            with self.subTest(module):
                self.assertEqual(p.returncode, 1)
                self.assertIn("needs Python 3.11 or later, and this is 3.10", p.stderr)


if __name__ == "__main__":
    unittest.main()
