#!/usr/bin/env python3
"""The only name is the herdr session name; register/print/target."""

from __future__ import annotations

import json
import os
import unittest
import urllib.request

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, register, run_overlay, wait_shell

SESSION = "t-sessions"


class SessionTests(unittest.TestCase):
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
        cls.view = cls.page.evaluate("__OV.view")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    def test_01_register_prints_the_session(self) -> None:
        r = run_overlay(SESSION, "register", "--view", self.view)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), SESSION)

    def test_02_view_is_labelled(self) -> None:
        with urllib.request.urlopen(BASE + "/hdmxt/views", timeout=5) as resp:
            views = json.load(resp)["views"]
        rec = next(v for v in views if v["id"] == self.view)
        self.assertEqual(rec["session"], SESSION)

    def test_03_session_targets_the_view(self) -> None:
        r = run_overlay(SESSION, "show-overlay", "--window", "sbox", "SESS-MARK")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.page.wait_for_function(
            "document.querySelector('.ov-box[data-name=sbox]')?.textContent.includes('SESS-MARK')",
            timeout=6000,
        )

    def test_04_another_session_does_not_reach_it(self) -> None:
        r = run_overlay("t-other", "show-overlay", "--window", "other", "NOPE")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no screen registered", r.stderr)
        self.assertFalse(self.page.evaluate("!!document.querySelector('.ov-box[data-name=other]')"))

    def test_05_views_lists_the_session(self) -> None:
        r = run_overlay(SESSION, "sessions")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SESSION, r.stdout)

    def test_06_re_register_overwrites(self) -> None:
        r = run_overlay("t-sessions-2", "register", "--view", self.view)
        self.assertEqual(r.returncode, 0, r.stderr)
        with urllib.request.urlopen(BASE + "/hdmxt/views", timeout=5) as resp:
            views = json.load(resp)["views"]
        rec = next(v for v in views if v["id"] == self.view)
        self.assertEqual(rec["session"], "t-sessions-2")
        # put the original back for nothing after this test
        register(SESSION, self.view)


if __name__ == "__main__":
    unittest.main(verbosity=2)
