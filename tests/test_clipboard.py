#!/usr/bin/env python3
"""OSC 52 -> browser clipboard, including the blocked fallback."""

from __future__ import annotations

import base64
import os
import subprocess
import unittest

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, wait_shell



def osc52(text: str) -> str:
    return "printf '\\033]52;c;" + base64.b64encode(text.encode()).decode() + "\\007'"


class HelperTests(unittest.TestCase):
    def emit(self, cmd: str) -> str:
        return subprocess.run(
            ["script", "-qec", cmd, "/dev/null"], capture_output=True, text=True
        ).stdout

    def test_stdin(self) -> None:
        out = self.emit(f"printf 'abc' | {OSC52}")
        self.assertIn("\x1b]52;c;YWJj\x07", out)

    def test_args(self) -> None:
        out = self.emit(f"{OSC52} hello")
        self.assertIn("\x1b]52;c;aGVsbG8=\x07", out)


class ClipboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx = cls.browser.new_context(viewport={"width": 900, "height": 500})
        cls.page = cls.ctx.new_page()
        cls.page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
        cls.page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        cls.page.click(".xterm")
        wait_shell(cls.page)
        # The harness page is http://, so navigator.clipboard does not exist.
        # Mock it and record what the handler asks the browser to write.
        cls.page.evaluate(
            """() => {
              window.__clip = [];
              Object.defineProperty(navigator, 'clipboard', {
                configurable: true,
                value: { writeText: async (t) => { window.__clip.push(t); } },
              });
            }"""
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    def sh(self, cmd: str) -> None:
        self.page.evaluate("cmd => __OV.term.input(cmd + '\\r')", cmd)

    def wait(self, expr: str, timeout: float = 5.0) -> None:
        self.page.wait_for_function(expr, timeout=int(timeout * 1000))

    def reset(self) -> None:
        self.page.evaluate("window.__clip = []")

    def test_01_plain_text(self) -> None:
        self.reset()
        self.sh(osc52("hello"))
        self.wait("window.__clip.length === 1")
        self.assertEqual(self.page.evaluate("window.__clip[0]"), "hello")

    def test_02_utf8(self) -> None:
        self.reset()
        self.sh(osc52("héllo ✓"))
        self.wait("window.__clip.length === 1")
        self.assertEqual(self.page.evaluate("window.__clip[0]"), "héllo ✓")

    def test_03_query_is_ignored(self) -> None:
        self.reset()
        self.sh("printf '\\033]52;c;?\\007'")
        self.page.wait_for_timeout(400)
        self.assertEqual(self.page.evaluate("window.__clip.length"), 0)

    def test_04_blocked_shows_toast_and_click_copies(self) -> None:
        self.page.evaluate(
            """() => {
              window.__clip = [];
              Object.defineProperty(navigator, 'clipboard', {
                configurable: true,
                value: { writeText: async () => { throw new Error('denied'); } },
              });
              document.execCommand = () => false;
            }"""
        )
        self.sh(osc52("toast-me"))
        self.wait("!!document.getElementById('ov-clip-toast')")
        self.assertIn("click to copy", self.page.inner_text("#ov-clip-toast"))

        # a click is a user gesture: the retry succeeds
        self.page.evaluate(
            """() => Object.defineProperty(navigator, 'clipboard', {
                 configurable: true,
                 value: { writeText: async (t) => { window.__clip.push(t); } },
               })"""
        )
        self.page.click("#ov-clip-toast")
        self.wait("window.__clip.includes('toast-me')")
        self.wait("!document.getElementById('ov-clip-toast')")


if __name__ == "__main__":
    unittest.main(verbosity=2)
