"""install_stockfish.py and install_syzygy.py."""

import json
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from helpers import RawServer, TempDirTest, run
import install_stockfish
import install_syzygy
from fetch_game import FetchError

CUT = b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\nxxxxx"


class Downloads(TempDirTest):
    def test_stockfish_cut_short_is_an_error(self):
        with RawServer(CUT) as s, self.assertRaises(FetchError):
            install_stockfish.download(s.url, self.dir / "sf.zip")

    def test_tables_leave_no_partial_file(self):
        for name, answer in (("dropped", b""), ("cut short", CUT)):
            with self.subTest(name), RawServer(answer) as s:
                with self.assertRaises(FetchError):
                    install_syzygy.fetch(s.url, self.dir / "KQvK.rtbw", 1000)
                self.assertEqual(list(self.dir.iterdir()), [])


class Stockfish(TempDirTest):
    def test_picks_the_build_for_this_computer(self):
        names = ["stockfish-windows-x86-64-avx2.zip", "stockfish-windows-x86-64-universal.zip",
                 "stockfish-linux-arm64.tar", "stockfish-macos-universal.tar"]
        release = {"tag_name": "sf_1", "assets": [{"name": n} for n in names]}
        for system, machine, expected in (("Windows", "AMD64", names[1]), ("Linux", "aarch64", names[2]),
                                          ("Darwin", "arm64", names[3])):
            with mock.patch("platform.system", return_value=system), \
                    mock.patch("platform.machine", return_value=machine):
                self.assertEqual(install_stockfish.pick_asset(release)["name"], expected)
        with mock.patch("platform.system", return_value="Linux"), \
                mock.patch("platform.machine", return_value="riscv64"), self.assertRaises(FetchError):
            install_stockfish.pick_asset(release)

    def test_an_archive_cannot_write_outside_its_folder(self):
        with zipfile.ZipFile("bad.zip", "w") as z:
            z.writestr("../escaped.txt", "x")
        Path("in").mkdir()
        with self.assertRaises(FetchError):
            install_stockfish.safe_extract(Path("bad.zip"), Path("in"))
        self.assertFalse(Path("escaped.txt").exists())


class Tables(TempDirTest):
    def status(self):
        return run(install_syzygy.main, "--status")[1].strip()

    def test_missing_declined_installed_removed(self):
        self.assertEqual(self.status(), f"missing: none in {Path('.engines/syzygy').resolve()}")
        run(install_syzygy.main, "--decline")
        self.assertTrue(self.status().startswith("declined (on "), self.status())
        with mock.patch("install_syzygy.listing", return_value={"KQvK.rtbw": 4}), \
                mock.patch("install_syzygy.fetch", side_effect=lambda url, to, size: to.write_bytes(b"1234")) as got:
            self.assertEqual(run(install_syzygy.main)[0], 0)
            self.assertTrue(self.status().startswith("installed: 1 files"), self.status())
            self.assertIn("WDL only", self.status())
            run(install_syzygy.main)
            self.assertEqual(got.call_count, 1)  # already there
        run(install_syzygy.main, "--remove")
        self.assertEqual(self.status(), f"missing: none in {Path('.engines/syzygy').resolve()}")

    def test_one_download_at_a_time_and_none_after_a_failure(self):
        # Lichess allows one request at a time, and asks clients that it refuses to wait.
        files, running, asked = {f"K{c}vK.rtbw": 4 for c in "QRBNP"}, [], []

        def fetch(url, to, size):
            running.append(to.name)
            asked.append(len(running))
            time.sleep(0.02)
            running.remove(to.name)
            if len(asked) == 3:
                raise FetchError("Too Many Requests")
            to.write_bytes(b"1234")

        with mock.patch("install_syzygy.listing", return_value=files), \
                mock.patch("install_syzygy.fetch", side_effect=fetch):
            code, _, err = run(install_syzygy.main)
            self.assertEqual((code, asked), (1, [1, 1, 1]))
            self.assertIn("run again", err)
            self.assertEqual(run(install_syzygy.main)[0], 0)
        self.assertEqual(asked, [1] * 6)  # the 2 files it had are not downloaded again


if __name__ == "__main__":
    unittest.main()
