"""install_stockfish.py and install_syzygy.py: downloads that fail."""

import unittest

from helpers import RawServer, TempDirTest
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


if __name__ == "__main__":
    unittest.main()
