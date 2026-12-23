import unittest
from unittest import mock

from helpers import RawServer
import player_games
from fetch_game import FetchError

CHUNKED = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"


class Stream(unittest.TestCase):
    def test_a_download_cut_short_gives_what_arrived_and_then_says_so(self):
        got = []
        with RawServer(CHUNKED + b'8\r\n{"a":1}\n\r\n50\r\n{"b":') as s:
            with self.assertRaisesRegex(FetchError, "connection lost"):
                for game in player_games.stream_ndjson(s.url, None):
                    got.append(game)
        self.assertEqual(got, [{"a": 1}])


if __name__ == "__main__":
    unittest.main()
