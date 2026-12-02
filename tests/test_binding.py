#!/usr/bin/env python3
"""A session is bound to one screen; moving it moves the overlay."""

from __future__ import annotations

import os
import unittest

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, register, run_overlay, wait_shell

SESSION = "t-bind"


class BindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx_a = cls.browser.new_context(viewport={"width": 800, "height": 500})
        cls.ctx_b = cls.browser.new_context(viewport={"width": 800, "height": 500})
        cls.a = cls.ctx_a.new_page()
        cls.b = cls.ctx_b.new_page()
        for page in (cls.a, cls.b):
            page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        cls.va = cls.a.evaluate("__OV.view")
        cls.vb = cls.b.evaluate("__OV.view")
        cls.sa = cls.a.evaluate("__OV.screen")
        cls.sb = cls.b.evaluate("__OV.screen")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx_a.close()
        cls.ctx_b.close()
        cls.browser.close()
        cls.pw.stop()

    def has(self, page, window: str) -> bool:
        page.wait_for_timeout(700)
        return page.evaluate(
            f"!!document.querySelector('.ov-box[data-name={window}]')"
        )

    def test_01_screens_are_distinct(self) -> None:
        self.assertNotEqual(self.sa, self.sb)

    def test_02_bind_to_a_then_b(self) -> None:
        register(SESSION, self.va)
        self.assertEqual(run_overlay(SESSION, "show-overlay", "--window", "onA", "A-MARK").returncode, 0)
        self.assertTrue(self.has(self.a, "onA"))
        self.assertFalse(self.has(self.b, "onA"))

        run_overlay(SESSION, "close-overlay")
        register(SESSION, self.vb)
        self.assertEqual(run_overlay(SESSION, "show-overlay", "--window", "onB", "B-MARK").returncode, 0)
        self.assertTrue(self.has(self.b, "onB"))
        self.assertFalse(self.has(self.a, "onB"))

    def test_03_two_tabs_are_two_screens(self) -> None:
        ctx = self.browser.new_context(viewport={"width": 800, "height": 500})
        one = ctx.new_page()
        two = ctx.new_page()
        for page in (one, two):
            page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        self.assertNotEqual(
            one.evaluate("__OV.screen"), two.evaluate("__OV.screen")
        )
        ctx.close()

    def test_04_sessions_reports_one_screen(self) -> None:
        out = run_overlay(SESSION, "sessions").stdout
        line = next((l for l in out.splitlines() if l.startswith(SESSION)), "")
        self.assertIn(" 1", line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
