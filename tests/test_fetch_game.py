import unittest
from unittest import mock

from helpers import RawServer
import fetch_game

HEAD = b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n"


class Network(unittest.TestCase):
    def failure(self, answer, hold=False):
        with RawServer(answer, hold) as s, mock.patch("fetch_game.TIMEOUT", 0.3):
            with self.assertRaises(fetch_game.FetchError) as e:
                fetch_game.http_get_json(s.url)
        return str(e.exception)

    def test_lost_connections_are_reported_and_not_blamed_on_a_blocked_domain(self):
        for name, answer, hold in (("dropped before answering", b"", False),
                                   ("cut short", HEAD + b'{"a":', False),
                                   ("stalled before answering", b"", True),
                                   ("stalled halfway", HEAD + b'{"a":', True)):
            with self.subTest(name):
                message = self.failure(answer, hold)
                self.assertIn("connection lost", message)
                self.assertNotIn("allowlist", message)

    def test_an_answer_that_is_not_json(self):
        self.assertIn("JSON", self.failure(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\n<html>"))


if __name__ == "__main__":
    unittest.main()
