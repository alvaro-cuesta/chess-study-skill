"""cqli.py, with a stand-in for CQLi and without downloading anything."""

import os
import subprocess
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from helpers import TempDirTest, run
import cqli
import game_databases
from network import FetchError

MATE = '[Event "?"]\n\n1. f3 e5 2. g4 Qh4# 0-1\n'


class Cqli(TempDirTest):
    def setUp(self):
        super().setUp()
        self.says, self.code, self.searched, self.command = "1 CQL match (in 1 game) written to x", 0, None, None
        for patch in (mock.patch("cqli.FOLDER", self.dir / "cqli"), mock.patch("cqli.need"),
                      mock.patch("cqli.shutil.which", return_value=None),
                      mock.patch("cqli.subprocess.run", side_effect=self.program)):
            patch.start()
            self.addCleanup(patch.stop)
        (self.dir / "a.pgn").write_bytes(MATE.encode())

    def program(self, command, **_):
        self.command, self.searched = command, Path(command[command.index("-i") + 1]).read_bytes()
        return subprocess.CompletedProcess(command, self.code, self.says.encode())

    def put_program(self):
        folder = cqli.FOLDER / cqli.VERSION
        folder.mkdir(parents=True)
        (folder / cqli.NAME).write_text("x")

    def install(self, system="windows-x86-64", guide=True):
        def fetch(url, to, sha256=None):
            if url == cqli.GUIDE:
                if not guide:
                    raise FetchError("no network")
                to.write_text("the guide")
            else:
                kind = system.split("-")[0]
                self.assertEqual((url, sha256), (cqli.URL % kind, cqli.SHA256[kind]))
                with zipfile.ZipFile(to, "w") as z:
                    for name in ("cqli-arm64", "cqli-x86_64") if kind == "macos" else (cqli.PROGRAMS[system],):
                        z.writestr(name, name)

        with mock.patch("cqli.system", return_value=system), mock.patch("cqli.fetch", side_effect=fetch) as self.fetched:
            return run(cqli.main, "install")

    def test_install_and_remove(self):
        self.assertIn("not installed", run(cqli.main, "status")[1])
        code, out, err = self.install()
        self.assertEqual(code, 0, err)
        self.assertIn(cqli.NAME, out)
        self.assertEqual(cqli.guide().read_text(), "the guide")
        self.assertEqual([p.name for p in cqli.FOLDER.iterdir()], [cqli.VERSION])  # nothing temporary left
        self.assertIn("already installed", self.install()[1])
        self.assertFalse(self.fetched.called)
        self.assertEqual(run(cqli.main, "remove")[0], 0)
        self.assertIsNone(cqli.program())

    def test_install_without_the_guide(self):
        code, out, err = self.install(guide=False)
        self.assertEqual(code, 0)
        self.assertIn(cqli.GUIDE, out)
        self.assertIn("its guide wasn't saved", err)

    def test_a_program_that_finds_nothing_is_not_installed(self):
        self.says = "0 CQL matches (in 0 games) written to x"
        self.assertEqual(self.install()[0], 1)
        self.assertIsNone(cqli.program())

    def test_each_system_gets_its_program(self):
        for system, program in cqli.PROGRAMS.items():
            with self.subTest(system):
                code, _, err = self.install(system=system)
                self.assertEqual(code, 0, err)
                self.assertEqual(Path(cqli.program()).read_text(), program)
                self.assertTrue(os.access(cqli.program(), os.X_OK))
                run(cqli.main, "remove")

    def test_other_systems(self):
        code, _, err = self.install(system="linux-arm64")
        self.assertEqual((code, self.fetched.called), (1, False))
        self.assertIn("PATH", err)
        with mock.patch("cqli.shutil.which", return_value="/usr/bin/cqli"):
            self.assertEqual(run(cqli.main, "search", "a.pgn", "-q", "mate", "-o", "o.pgn")[0], 0)
        self.assertEqual(self.command[0], "/usr/bin/cqli")

    def test_search(self):
        self.put_program()
        code, out, err = run(cqli.main, "search", "a.pgn", "-q", "mate", "-o", "o.pgn", "--", "--limit", "3")
        self.assertEqual((code, out.strip()), (0, self.says))
        self.assertIn("searching 1 PGN file (0.0 MB) with CQLi", err)  # before it starts, because it can take minutes
        self.assertEqual(self.command[-4:], ["--limit", "3", "--cql", "mate"])
        self.assertIn("--secure", self.command)
        Path("s.cql").write_text("mate")
        run(cqli.main, "search", "a.pgn", "-q", "s.cql", "-o", "o.pgn")
        self.assertEqual(self.command[-1], "s.cql")
        self.assertNotIn("--cql", self.command)

    def test_no_matches_and_errors(self):
        self.put_program()
        self.says = "0 CQL matches (in 0 games) written to x"
        code, _, err = run(cqli.main, "search", "a.pgn", "-q", "mate", "-o", "o.pgn")
        self.assertEqual(code, 0)
        self.assertIn("test it on a game that it must find", err)
        self.says, self.code = "undefined variable", 1
        code, _, err = run(cqli.main, "search", "a.pgn", "-q", "nonsense", "-o", "o.pgn")
        self.assertEqual(code, 1)
        self.assertIn("undefined variable", err)

    def test_several_files_are_joined(self):
        """CQLi only reads one, and with two -i it searches the last without saying so."""
        self.put_program()
        Path("b.pgn").write_bytes(b"\xef\xbb\xbf" + MATE.rstrip("\n").encode())
        with mock.patch.object(game_databases, "files", return_value=[Path("a.pgn"), Path("b.pgn")]) as files:
            self.assertEqual(run(cqli.main, "search", "db:x/standard", "a.pgn", "-q", "mate", "-o", "o.pgn")[0], 0)
        files.assert_called_once_with("x/standard")
        self.assertEqual(self.searched, (MATE + "\n\n" + MATE.rstrip("\n") + "\n\n").encode())  # a.pgn only once
        self.assertEqual([p.name for p in cqli.FOLDER.iterdir()], [cqli.VERSION])

    def test_histories(self):
        self.put_program()
        months = Path("players/lichess-ann/games")
        months.mkdir(parents=True)
        (months / "2026-01.pgn").write_text(MATE, encoding="utf-8")
        with mock.patch("cqli.player_dir", side_effect=lambda site, name: f"players/{site}-{name}"), \
                mock.patch("cqli.my_accounts", return_value={"lichess": "ann"}):
            self.assertEqual(cqli.pgns("me"), [months / "2026-01.pgn"])
            self.assertEqual(cqli.pgns("lichess:ann"), [months / "2026-01.pgn"])
            with self.assertRaises(cqli.CqliError):
                cqli.pgns("lichess:bob")

    def test_the_games_searched_are_not_overwritten(self):
        self.put_program()
        code, _, err = run(cqli.main, "search", "a.pgn", "-q", "mate", "-o", "./a.pgn")
        self.assertEqual((code, self.command), (1, None))
        self.assertIn("would be lost", err)
        self.assertEqual(Path("a.pgn").read_text(encoding="utf-8"), MATE)

    def test_what_is_missing(self):
        code, _, err = run(cqli.main, "search", "a.pgn", "-q", "mate", "-o", "o.pgn")
        self.assertEqual(code, 1)
        self.assertIn("isn't installed", err)
        self.put_program()
        for args in (("no.pgn", "-q", "mate"), ("a.pgn", "-q", "no.cql")):
            code, _, err = run(cqli.main, "search", *args, "-o", "o.pgn")
            self.assertEqual(code, 1)
            self.assertIn("there is no file", err)


if __name__ == "__main__":
    unittest.main()
