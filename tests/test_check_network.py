import json
import unittest
from unittest import mock

from helpers import RawServer, run
import check_network


class Probe(unittest.TestCase):
    def test_blocked_or_reached(self):
        for name, answer, expected in (
                ("an answer", b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n", "ok"),
                ("an error from the site", b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n", "ok"),
                ("a proxy's refusal", b"HTTP/1.1 403 Forbidden\r\nX-Deny-Reason: x\r\nContent-Length: 0\r\n\r\n", "blocked"),
                ("a refusal that doesn't say whose it is",
                 b'HTTP/1.1 403 Forbidden\r\nContent-Length: 21\r\n\r\n{"message": "no way"}', "refused"),
                ("no answer", b"", "blocked")):
            with self.subTest(name), RawServer(answer) as s, \
                    mock.patch.dict("check_network.PROBES", {"lichess.org": s.url}):
                self.assertEqual(check_network.probe("lichess.org")[0], expected)

    def test_report_names_the_domains_to_allow(self):
        with mock.patch("check_network.probe",
                        side_effect=lambda d: ("blocked", "x") if d.startswith("explorer") else ("ok", "x")):
            code, out, _ = run(check_network.main)
            self.assertEqual(code, 1)
            self.assertIn("BLOCKED Opening explorer", out)
            self.assertIn("try again:\n  explorer.lichess.org\n", out)
            self.assertIn("Don't work around it", out)  # said here, where it can't be missed
            self.assertIn("which domains to add", out)
            self.assertEqual(run(check_network.main, "--only", "lichess")[0], 0)
            data = json.loads(run(check_network.main, "--json")[1])
        self.assertEqual(data["blocked"], ["explorer.lichess.org"])

    def test_a_refusal_is_not_ok(self):
        """In Claude Chat, GitHub answered 403 and this said that all was well."""
        with mock.patch("check_network.probe",
                        side_effect=lambda d: ("refused", "HTTP 403: no way") if d == "api.github.com" else ("ok", "x")):
            code, out, _ = run(check_network.main)
            data = json.loads(run(check_network.main, "--json")[1])
        self.assertEqual(code, 1)
        self.assertIn("BLOCKED Installing Leela", out)
        self.assertIn("OK      Installing Stockfish", out)  # it has a known release, so it does without the list
        self.assertIn("no way", out)
        self.assertNotIn("Allow these domains", out)  # it may be allowed already
        self.assertNotIn("which domains to add", out)
        self.assertIn("Don't ask them to allow the ones that refuse us", out)
        self.assertEqual((data["blocked"], data["refused"], data["features"]["lc0"]["ok"]), ([], ["api.github.com"], False))

    def test_a_failure_after_a_redirect_is_of_the_other_domain(self):
        to = b"HTTP/1.1 302 Found\r\nLocation: %sfile\r\nContent-Length: 0\r\n\r\n"
        with RawServer(b"") as other, RawServer(to % other.url.encode()) as s, \
                mock.patch.dict("check_network.PROBES", {"github.com": s.url}):
            self.assertEqual(check_network.probe("github.com")[0], "ok")

    def test_stockfish_is_probed_with_the_file_that_is_downloaded(self):
        self.assertIn("/releases/download/", check_network.PROBES["github.com"])

    def test_where_pytorch_keeps_its_files(self):
        """download.pytorch.org only has the list: with just that allowed, it couldn't be installed."""
        self.assertIn("download-r2.pytorch.org", check_network.FEATURES["maia3-pytorch"][1])

    def test_every_feature_has_a_probe(self):
        domains = {d for _, ds in check_network.FEATURES.values() for d in ds}
        self.assertEqual(domains, set(check_network.PROBES))


if __name__ == "__main__":
    unittest.main()
