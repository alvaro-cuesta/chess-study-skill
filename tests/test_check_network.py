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
            self.assertEqual(run(check_network.main, "--only", "lichess")[0], 0)
            data = json.loads(run(check_network.main, "--json")[1])
        self.assertEqual(data["blocked"], ["explorer.lichess.org"])

    def test_every_feature_has_a_probe(self):
        domains = {d for _, ds in check_network.FEATURES.values() for d in ds}
        self.assertEqual(domains, set(check_network.PROBES))


if __name__ == "__main__":
    unittest.main()
