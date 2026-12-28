"""support/network.py: what a tool says when a site doesn't answer as it should."""

import unittest
from unittest import mock

from helpers import RawServer
import network

HEAD = b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n"


class Network(unittest.TestCase):
    def failure(self, answer, hold=False):
        with RawServer(answer, hold) as s, mock.patch("network.TIMEOUT", 0.3):
            with self.assertRaises(network.FetchError) as e:
                network.http_get_json(s.url)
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

    def test_the_reason_for_a_bad_request_is_shown(self):
        body = b"bad request: speeds: Invalid speed"
        self.assertIn("Invalid speed", self.failure(
            b"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body)))

    def test_the_reason_for_a_refusal_is_shown(self):
        body = b'{"message": "this repository is not in the session"}'
        head = b"HTTP/1.1 403 Forbidden\r\nContent-Length: %d\r\n\r\n"
        message = self.failure(head % len(body) + body)
        self.assertIn("HTTP 403 for", message)
        self.assertIn("not in the session", message)
        self.assertNotIn("<html", self.failure(head % 17 + b"<html>x</html>   "))


if __name__ == "__main__":
    unittest.main()
