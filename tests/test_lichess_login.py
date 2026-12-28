import base64
import hashlib
import json
import os
import re
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from helpers import TempDirTest, run
import lichess_login

TOKEN = Path(".cache/secrets/lichess_token")


class FakeLichess(HTTPServer):
    """Answers POST /api/token, and checks the code's secret as Lichess does."""

    def __init__(self):
        self.answer, self.asked, self.challenge = {"token_type": "Bearer", "access_token": "lio_new",
                                                   "expires_in": 86400 * 365}, [], None
        super().__init__(("127.0.0.1", 0), self.Handler)
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            srv = self.server
            form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
            srv.asked.append((self.path, form))
            digest = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest())
            ok = digest.rstrip(b"=").decode() == srv.challenge and form["code"] == "good"
            body = json.dumps(srv.answer if ok else {"error": "invalid_grant", "error_description": "code expired"})
            self.send_response(200 if ok else 400)
            self.end_headers()
            self.wfile.write(body.encode())


class LoginTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.lichess = FakeLichess()
        self.addCleanup(self.lichess.server_close)
        self.addCleanup(self.lichess.shutdown)
        for patch in (mock.patch("lichess_login.LICHESS", f"http://127.0.0.1:{self.lichess.server_port}"),
                      mock.patch.dict("os.environ")):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("LICHESS_TOKEN", None)

    def params(self, text):
        """What the link asks Lichess for."""
        q = {k: v[0] for k, v in parse_qs(urlsplit(re.search(r"http\S+/oauth\?\S+", text)[0]).query).items()}
        self.lichess.challenge = q["code_challenge"]
        return q


class Elsewhere(LoginTest):
    def start(self, *args):
        code, out, err = run(lichess_login.main, "--no-wait", *args)
        self.assertEqual((code, err), (0, ""))
        return self.params(out), out

    def finish(self, q, **answer):
        query = "&".join(f"{k}={v}" for k, v in {"state": q["state"], **answer}.items())
        return run(lichess_login.main, "--finish", f"{q['redirect_uri']}?{query}")

    def test_the_pasted_address_gets_the_token_without_showing_it(self):
        q, out = self.start()
        self.assertNotIn(json.loads(Path(".cache/secrets/lichess_login.json").read_text())["verifier"], out)
        code, out, err = self.finish(q, code="good")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(TOKEN.read_text(), "lio_new\n")
        self.assertNotIn("lio_new", out)
        path, form = self.lichess.asked[0]
        self.assertEqual((path, form["redirect_uri"], form["client_id"]), ("/api/token", q["redirect_uri"], q["client_id"]))
        self.assertEqual(os.listdir(".cache/secrets"), ["lichess_token"])  # nothing is left of the login

    def test_no_permissions_unless_asked_for(self):
        self.assertNotIn("scope", self.start()[0])
        self.assertEqual(self.start("--private-studies")[0]["scope"], "study:read")

    def test_what_can_go_wrong_with_the_pasted_address(self):
        q, _ = self.start()
        for answer, why in (({"state": "other", "code": "good"}, "isn't from this login"),
                            ({"error": "access_denied"}, "canceled"), ({"code": "late"}, "code expired")):
            with self.subTest(why):
                code, _, err = self.finish(q, **answer)
                self.assertEqual(code, 1)
                self.assertIn(why, err)
        self.assertIn("whole address", run(lichess_login.main, "--finish", "good")[2])
        self.assertFalse(TOKEN.exists())
        self.assertEqual(self.finish(q, code="good")[0], 0)  # and it can still be finished

    def test_finish_without_a_login(self):
        code, _, err = run(lichess_login.main, "--finish", "http://127.0.0.1:50000/?code=good&state=x")
        self.assertEqual(code, 1)
        self.assertIn("--no-wait", err)

    def test_an_answer_without_a_token_is_not_saved(self):
        for answer in ({}, [], {"access_token": "two\nlines"}):
            with self.subTest(answer):
                self.lichess.answer = answer
                self.assertEqual(self.finish(self.start()[0], code="good")[0], 1)
                self.assertFalse(TOKEN.exists())

    def test_the_token_there_is_now_is_kept_unless_told_to_replace_it(self):
        TOKEN.parent.mkdir(parents=True)
        TOKEN.write_text("lio_mine")
        for args in ([], ["--no-wait"]):
            code, out, err = run(lichess_login.main, *args)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("--replace", err)
        q, _ = self.start("--replace")
        self.assertEqual(TOKEN.read_text(), "lio_mine")  # until the new one is here
        self.finish(q, code="good")
        self.assertEqual(TOKEN.read_text(), "lio_new\n")

    @unittest.skipIf(os.name == "nt", "Windows has no such permissions")
    def test_other_users_cannot_read_it(self):
        self.finish(self.start()[0], code="good")
        self.assertEqual(TOKEN.stat().st_mode & 0o077, 0)


class Here(LoginTest):
    """The browser is on this computer: it brings the code itself."""

    def login(self, *visits):
        """Visit these addresses (dicts of parameters) as the browser would: (exit code, output, errors, pages)."""
        pages, shown = [], threading.Event()
        real, texts = print, []

        def spy(*args, **kw):
            real(*args, **kw)
            texts.append(" ".join(map(str, args)))
            shown.set()

        def browser():
            shown.wait(5)
            q = self.params(texts[0])
            for visit in visits:
                query = "&".join(f"{k}={v}" for k, v in {"state": q["state"], **visit}.items())
                try:
                    with urllib.request.urlopen(f"{q['redirect_uri']}?{query}", timeout=5) as r:
                        pages.append((r.status, r.read().decode()))
                except urllib.error.HTTPError as e:
                    pages.append((e.code, e.read().decode()))

        t = threading.Thread(target=browser)
        t.start()
        with mock.patch("lichess_login.print", spy, create=True):
            result = run(lichess_login.main)
        t.join()
        return *result, pages

    def test_pressing_authorize_is_enough(self):
        code, out, err, pages = self.login({"code": "good"})
        self.assertEqual((code, err, pages[0][0]), (0, "", 200))
        self.assertEqual(TOKEN.read_text(), "lio_new\n")
        self.assertNotIn("lio_new", out + pages[0][1])

    def test_a_visit_from_somewhere_else_does_not_end_the_login(self):
        code, _, _, pages = self.login({"state": "guess", "code": "bad"}, {"code": "good"})
        self.assertEqual((code, [p[0] for p in pages]), (0, [404, 200]))
        self.assertEqual(len(self.lichess.asked), 1)

    def test_canceling_ends_it_at_once(self):
        start = time.monotonic()
        code, _, err, pages = self.login({"error": "access_denied"})
        self.assertEqual((code, pages[0][0]), (1, 400))
        self.assertIn("canceled", err)
        self.assertLess(time.monotonic() - start, 5)

    def test_it_stops_waiting(self):
        with mock.patch("lichess_login.wait_for_browser",
                        lambda studies, real=lichess_login.wait_for_browser: real(studies, seconds=0)):
            code, _, err = run(lichess_login.main)
        self.assertEqual(code, 1)
        self.assertIn("nobody logged in", err)


if __name__ == "__main__":
    unittest.main()
