#!/usr/bin/env python3
"""Session-targeted push: the only delivery path for overlay commands."""

from __future__ import annotations

import os
import subprocess
import unittest

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, register, run_overlay, wait_shell

SESSION = "t-push"


class PushTests(unittest.TestCase):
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
        register(SESSION, cls.view)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    def ov(self, *args: str):
        r = run_overlay(SESSION, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def wait(self, expr: str, timeout: float = 6.0) -> None:
        self.page.wait_for_function(expr, timeout=int(timeout * 1000))

    def test_01_push_show(self) -> None:
        self.ov("show-overlay", "--window", "pushed", "PUSH-MARK")
        self.wait("document.querySelector('.ov-box[data-name=pushed]')?.textContent.includes('PUSH-MARK')")

    def test_02_toggle_hides_and_restores_last(self) -> None:
        self.ov("toggle-overlay")
        self.wait("!document.querySelector('.ov-box[open]')")
        self.ov("toggle-overlay")
        self.wait("!!document.querySelector('.ov-box[data-name=pushed]')")

    def test_03_cycle_and_terminal(self) -> None:
        self.ov("cycle-overlay")
        self.wait("!!document.activeElement.closest('.ov-box')")
        self.ov("focus-terminal")
        self.wait("document.activeElement.classList.contains('xterm-helper-textarea')")

    def test_04_unknown_session_fails(self) -> None:
        r = run_overlay("no-such-session", "show-overlay", "X")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no screen registered", r.stderr)

    def test_05_register_requires_herdr(self) -> None:
        env = dict(os.environ)
        env.pop("HERDR_ENV", None)
        r = subprocess.run(
            [CLI, "register", "--view", self.view],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("inside a herdr pane", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
