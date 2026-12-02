#!/usr/bin/env python3
"""CP2: show / hide / fullscreen through the real path, plus the two ways an
overlay must NOT be triggerable (wrong token, plain `cat` of a file).
"""

from __future__ import annotations

import base64
import json
import os
import time
import unittest

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, register, run_overlay, wait_shell

SESSION = "t-overlay"


def b64(obj: dict) -> str:
    raw = json.dumps(obj, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class OverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx = cls.browser.new_context(viewport={"width": 1000, "height": 600})
        cls.page = cls.ctx.new_page()
        cls.page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
        cls.page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        # the shell needs a moment to start and print its prompt; typing before
        # that drops the keys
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

    def wait(self, expr: str, timeout: float = 5.0) -> None:
        try:
            self.page.wait_for_function(expr, timeout=int(timeout * 1000))
        except Exception:
            st = self.page.evaluate(
                "({boxes: __OV.boxes.size, dlg: !!document.getElementById('ov-dialog'),"
                " open: !!document.querySelector('.ov-box[open]'),"
                " cls: (document.querySelector('.ov-box[open]')||{}).className, osc: __OV.oscSeen,"
                " bad: __OV.oscBadToken, last: __OV.lastOscCmd,"
                " buf: (__OV.bufferAll()||'').split('\\n').slice(-4)})"
            )
            procs = []
            for pid in os.listdir("/proc"):
                if not pid.isdigit():
                    continue
                try:
                    cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode()
                    status = open(f"/proc/{pid}/stat").read().split()[2]
                except OSError:
                    continue
                if "bin/overlay" in cmd:
                    procs.append((pid, status, cmd.strip()))
            raise AssertionError(f"wait {expr!r} failed; state={st} procs={procs}") from None

    def state(self) -> dict:
        return self.page.evaluate(
            """(() => { const d = document.getElementById('ov-dialog');
                 const t = document.getElementById('terminal-container');
                 return { open: !!(d && d.open), full: !!(d && d.classList.contains('ov-full')),
                          text: (document.getElementById('ov-body')||{}).textContent || '',
                          termDisplay: t ? getComputedStyle(t).display : null,
                          focus: document.activeElement && document.activeElement.className,
                          focusId: document.activeElement && document.activeElement.id }; })()"""
        )

    def test_01_show_is_visible_and_does_not_block_the_terminal(self) -> None:
        self.ov("show-overlay", "CP2-HELLO")
        self.wait("!!document.querySelector('.ov-box[open]')")
        self.assertIn("CP2-HELLO", self.state()["text"])

        # non-modal on purpose: keys still reach the shell
        self.sh("echo WHILE-OPEN")
        self.wait("__OV.bufferAll().includes('WHILE-OPEN')")

    def test_02_hide_restores_focus_and_input(self) -> None:
        self.ov("hide-overlay")
        self.wait("!document.querySelector('.ov-box[open]')")
        st = self.state()
        self.assertIn("xterm-helper-textarea", st["focus"])
        self.sh("echo HIDDEN-OK")
        self.wait("__OV.bufferAll().includes('HIDDEN-OK')")

    def test_03_fullscreen_hides_terminal_and_restores_it(self) -> None:
        self.ov("fullscreen-overlay", "on")
        self.wait("document.querySelector('.ov-box[open]')?.classList.contains('ov-full')")
        self.assertEqual(self.state()["termDisplay"], "none")
        # focus moves to the dialog so Escape/close work while the terminal is
        # hidden
        self.assertEqual(self.state()["focusId"], "ov-dialog")

        self.page.keyboard.press("Escape")
        self.wait("!document.querySelector('.ov-box[open]')")
        st = self.state()
        self.assertNotEqual(st["termDisplay"], "none")
        self.assertIn("xterm-helper-textarea", st["focus"])

    def test_03b_close_button_restores_terminal(self) -> None:
        self.ov("show-overlay", "CLOSE-BTN")
        self.wait("!!document.querySelector('.ov-box[open]')")
        self.page.click("#ov-close")
        self.wait("!document.querySelector('.ov-box[open]')")
        st = self.state()
        self.assertIn("xterm-helper-textarea", st["focus"])
        self.sh("echo AFTER-CLOSE")
        self.wait("__OV.bufferAll().includes('AFTER-CLOSE')")

    def test_04_bad_token_does_nothing(self) -> None:
        payload = b64({"v": 1, "cmd": "show", "opts": {"text": "BAD-TOKEN"}})
        self.sh(f"printf '\\033]7777;hdmxt1;wrong-token;{payload}\\007'")
        time.sleep(0.5)
        st = self.state()
        self.assertFalse(st["open"])
        self.assertNotIn("BAD-TOKEN", st["text"])

    def test_05_cat_cannot_trigger(self) -> None:
        payload = b64({"v": 1, "cmd": "show", "opts": {"text": "FROM-CAT"}})
        path = "/tmp/ov-forged.txt"
        with open(path, "wb") as fh:
            fh.write(f"\x1b]7777;hdmxt1;wrong-token;{payload}\x07".encode())
        self.sh(f"cat {path}")
        time.sleep(0.5)
        self.assertFalse(self.state()["open"])

    def test_06_sessions_lists_this_session(self) -> None:
        r = run_overlay(SESSION, "sessions")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SESSION, r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
