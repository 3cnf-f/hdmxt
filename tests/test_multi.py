#!/usr/bin/env python3
"""Multiple named boxes, focus cue, and events back to the shell."""

from __future__ import annotations

import json
import os
import subprocess
import socket
import time
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, overlay_env, register, run_overlay, wait_shell

SESSION = "t-multi"
STATE = Path(os.environ.get("HDMXT_STATE", str(Path.home() / ".hdmxt")))


class MultiWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx = cls.browser.new_context(viewport={"width": 1100, "height": 700})
        cls.page = cls.ctx.new_page()
        cls.page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
        cls.page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        cls.page.click(".xterm")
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
        self.page.evaluate("cmd => __OV.term.input(cmd + '\\r')", cmd)

    def wait(self, expr: str, timeout: float = 6.0) -> None:
        self.page.wait_for_function(expr, timeout=int(timeout * 1000))

    def test_01_named_boxes(self) -> None:
        self.ov("show-overlay", "--window", "alpha", "ALPHA")
        self.ov("show-overlay", "--window", "beta", "BETA")
        self.wait("document.querySelectorAll('.ov-box[open]').length === 2")
        self.wait("document.querySelector('.ov-box[data-name=alpha]')?.textContent.includes('ALPHA')")
        self.wait("document.querySelector('.ov-box[data-name=beta]')?.textContent.includes('BETA')")

    def test_02_focus_cue(self) -> None:
        self.ov("focus-overlay", "--window", "alpha")
        self.wait("document.querySelector('.ov-box[data-name=alpha]')?.classList.contains('ov-focused')")
        self.assertFalse(
            self.page.evaluate(
                "document.querySelector('.ov-box[data-name=beta]').classList.contains('ov-focused')"
            )
        )
        self.assertIn(
            "▸ alpha",
            self.page.evaluate("document.querySelector('.ov-box[data-name=alpha] .ov-title').textContent"),
        )

    def test_03_windows_command_lists_names(self) -> None:
        time.sleep(0.3)  # debounced state report
        r = run_overlay(SESSION, "windows")
        self.assertIn("alpha", r.stdout)
        self.assertIn("beta", r.stdout)

    def test_04_cycle_focus(self) -> None:
        self.ov("focus-terminal")
        self.wait("document.activeElement.classList.contains('xterm-helper-textarea')")

        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.closest('.ov-box')?.dataset.name === 'alpha'")
        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.closest('.ov-box')?.dataset.name === 'beta'")
        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.classList.contains('xterm-helper-textarea')")

    def test_05_close_one_keeps_the_other(self) -> None:
        self.ov("close-overlay", "--window", "alpha")
        self.wait("!document.querySelector('.ov-box[data-name=alpha]')")
        self.assertTrue(self.page.evaluate("!!document.querySelector('.ov-box[data-name=beta]')"))
        self.ov("close-overlay", "--window", "beta")
        self.wait("!document.querySelector('.ov-box[data-name=beta]')")

    def test_06_pick_returns_the_choice(self) -> None:
        proc = subprocess.Popen(
            [CLI, "pick", "--window", "picker", "--timeout", "20"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=overlay_env(SESSION),
        )
        proc.stdin.write("PICK-ONE\nPICK-TWO\n")
        proc.stdin.close()
        try:
            self.wait("document.querySelectorAll('.ov-box[data-name=picker] .ov-pick li').length === 2")
            self.page.keyboard.press("ArrowDown")
            self.page.keyboard.press("Enter")
            self.wait("!document.querySelector('.ov-box[data-name=picker]')")
            proc.wait(timeout=10)
            out = proc.stdout.read()
            err = proc.stderr.read()
            self.assertEqual(out.strip(), "PICK-TWO", err)
            self.sh("echo AFTER-PICK")
            self.wait("__OV.bufferAll().includes('AFTER-PICK')")
        finally:
            if proc.poll() is None:
                proc.kill()

    def test_07_close_event_reaches_a_waiter(self) -> None:
        req = "evt-" + str(int(time.time() * 1000))
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(8)
        sock.connect(str(STATE / "events.sock"))
        sock.sendall((json.dumps({"req": req}) + "\n").encode())
        try:
            self.ov("show-overlay", "--window", "evt", "--req", req, "EVT")
            self.wait("!!document.querySelector('.ov-box[data-name=evt]')")
            self.ov("close-overlay", "--window", "evt")
            self.wait("!document.querySelector('.ov-box[data-name=evt]')")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = sock.recv(65536)
                if not chunk:
                    break
                buf += chunk
            ev = json.loads(buf)
            self.assertEqual(ev["type"], "close")
            self.assertEqual(ev["req"], req)
            self.assertEqual(ev["box"], "evt")
        finally:
            sock.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
