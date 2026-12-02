#!/usr/bin/env python3
"""Content: HTML, SVG and images from the harness filesystem."""

from __future__ import annotations

import json
import os
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, register, run_overlay, wait_shell

LOCAL = "http://127.0.0.1:11031"
SESSION = "t-content"
FIX = Path(__file__).resolve().parent / "fixtures"
STATE = Path(os.environ.get("HDMXT_STATE", "/root/.hdmxt"))


def token() -> str:
    return (STATE / "token").read_text(encoding="ascii").strip()


def post(body: bytes, ctype: str, tok: str | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(
        LOCAL + "/hdmxt/content",
        data=body,
        method="POST",
        headers={"content-type": ctype, "x-overlay-token": tok or token()},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def get(path: str) -> tuple[int, dict[str, str], bytes]:
    with urllib.request.urlopen(LOCAL + path, timeout=10) as r:
        return r.status, dict(r.headers), r.read()


class ContentHTTPTests(unittest.TestCase):
    def test_upload_and_fetch_html(self) -> None:
        body = b"<h1>HTTP-MARK</h1>"
        status, raw = post(body, "text/html; charset=utf-8")
        self.assertEqual(status, 200)
        cid = json.loads(raw)["id"]
        status, headers, served = get(f"/hdmxt/content/{cid}")
        self.assertEqual(status, 200)
        self.assertEqual(served, body)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("sandbox", headers.get("Content-Security-Policy", ""))

    def test_image_type_preserved(self) -> None:
        png = (FIX / "dot.png").read_bytes()
        status, raw = post(png, "image/png")
        self.assertEqual(status, 200)
        cid = json.loads(raw)["id"]
        _, headers, served = get(f"/hdmxt/content/{cid}")
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(served, png)

    def test_bad_token_rejected(self) -> None:
        status, _ = post(b"x", "text/html", tok="wrong")
        self.assertEqual(status, 403)

    def test_unknown_id_404(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            get("/hdmxt/content/nope-nope")
        self.assertEqual(ctx.exception.code, 404)

    def test_oversized_rejected(self) -> None:
        status, _ = post(b"x" * (8 * 1024 * 1024 + 10), "text/html")
        self.assertEqual(status, 413)


class ContentBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx = cls.browser.new_context(viewport={"width": 1000, "height": 600})
        cls.page = cls.ctx.new_page()
        cls.page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
        cls.page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        cls.page.click(".xterm")
        cls.page.wait_for_timeout(300)
        wait_shell(cls.page)
        register(SESSION, cls.page.evaluate("__OV.view"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    def ov(self, *args: str):
        r = run_overlay(SESSION, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def sh(self, cmd: str) -> None:
        # send through the terminal input path, not the focused element
        self.page.evaluate("cmd => __OV.term.input(cmd + '\\r')", cmd)

    def wait(self, expr: str, timeout: float = 8.0) -> None:
        self.page.wait_for_function(expr, timeout=int(timeout * 1000))

    def test_01_html_in_sandboxed_iframe(self) -> None:
        self.ov("file", str(FIX / "page.html"))
        self.wait("!!document.querySelector('#ov-body iframe')")
        self.wait("!!document.querySelector('.ov-box[open]')")
        frame = self.page.frame_locator("#ov-body iframe")
        self.assertEqual(frame.locator("#mark").inner_text(), "OV-PAGE-MARK")
        # sandbox without allow-same-origin: the page cannot touch the parent
        self.assertIsNone(self.page.evaluate("window.__pwned || null"))
        self.assertEqual(frame.locator("body").get_attribute("data-ran"), "1")

    def test_02_svg_as_image(self) -> None:
        self.ov("file", str(FIX / "dot.svg"))
        self.wait("!!document.querySelector('#ov-body img.ov-img')")
        self.wait("document.querySelector('#ov-body img.ov-img').complete")
        self.assertGreater(
            self.page.evaluate("document.querySelector('#ov-body img.ov-img').naturalWidth"), 0
        )

    def test_03_png_as_image(self) -> None:
        self.ov("file", str(FIX / "dot.png"))
        self.wait("document.querySelector('#ov-body img.ov-img').complete")
        self.assertGreater(
            self.page.evaluate("document.querySelector('#ov-body img.ov-img').naturalWidth"), 0
        )

    def test_04_missing_file_errors_cleanly(self) -> None:
        r = run_overlay(SESSION, "file", str(FIX / "nope.html"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read", r.stderr)

    def test_05_unsupported_type_errors_cleanly(self) -> None:
        r = run_overlay(SESSION, "file", "/etc/hostname")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unsupported file type", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
