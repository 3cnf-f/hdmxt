#!/usr/bin/env python3
"""Window controls: collapse, restore, move, resize, focus cycling, drag, kill."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, register, run_overlay, wait_shell

SESSION = "t-window"
FIX = Path(__file__).resolve().parent / "fixtures"


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx = cls.browser.new_context(viewport={"width": 1100, "height": 700})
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
        self.page.evaluate("cmd => __OV.term.input(cmd + '\\r')", cmd)

    def wait(self, expr: str, timeout: float = 6.0) -> None:
        self.page.wait_for_function(expr, timeout=int(timeout * 1000))

    def rect(self) -> dict:
        return self.page.evaluate(
            """(() => {
              const d = document.querySelector('.ov-box[open]') || document.querySelector('.ov-box');
              const body = document.getElementById('ov-body');
              const term = document.getElementById('terminal-container');
              const r = d ? d.getBoundingClientRect() : { x: 0, y: 0, width: 0, height: 0 };
              return {
                x: r.x, y: r.y, w: r.width, h: r.height,
                cls: d ? d.className : "",
                body: body ? getComputedStyle(body).display : "none",
                term: term ? getComputedStyle(term).display : "none",
                focus: (document.activeElement && (document.activeElement.id || document.activeElement.className)) || "",
              };
            })()"""
        )

    def test_01_minimize_and_restore(self) -> None:
        self.ov("show-overlay", "WIN")
        self.wait("!!document.querySelector('.ov-box[open]')")
        before = self.rect()
        self.ov("minimize-overlay")
        self.wait("document.querySelector('.ov-box[open]')?.classList.contains('ov-min')")
        st = self.rect()
        self.assertEqual(st["body"], "none")
        self.assertNotEqual(st["term"], "none")
        self.assertLess(st["h"], before["h"])

        self.ov("restore-overlay")
        self.wait("!document.querySelector('.ov-box[open]')?.classList.contains('ov-min')")
        self.assertNotEqual(self.rect()["body"], "none")

    def test_02_move_by_command(self) -> None:
        self.ov("move-overlay", "left", "--px", "40")
        self.wait("true")
        self.page.wait_for_timeout(200)
        after_left = self.rect()["x"]
        self.ov("move-overlay", "down", "--px", "30")
        self.page.wait_for_timeout(200)
        after_down = self.rect()
        self.assertGreater(after_down["y"], 0)
        self.ov("move-overlay", "right", "--px", "40")
        self.page.wait_for_timeout(200)
        self.assertAlmostEqual(self.rect()["x"], after_left + 40, delta=2)

    def test_03_focus_cycle_and_keyboard_move(self) -> None:
        self.ov("focus-overlay")
        self.wait("document.activeElement.id === 'ov-dialog'")
        x0 = self.rect()["x"]
        self.page.keyboard.press("Alt+ArrowRight")
        self.page.wait_for_timeout(150)
        self.assertGreater(self.rect()["x"], x0)

        h0 = self.rect()["h"]
        self.page.keyboard.press("Alt+Shift+ArrowDown")
        self.page.wait_for_timeout(150)
        self.assertGreater(self.rect()["h"], h0)

        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.classList.contains('xterm-helper-textarea')")
        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.id === 'ov-dialog'")

    def test_04_keyboard_min_full_kill(self) -> None:
        self.page.keyboard.press("m")
        self.wait("document.querySelector('.ov-box[open]')?.classList.contains('ov-min')")
        # minimizing returns control to the terminal, so refocus the box first
        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.id === 'ov-dialog'")
        self.page.keyboard.press("m")
        self.wait("!document.querySelector('.ov-box[open]')?.classList.contains('ov-min')")

        self.page.keyboard.press("Control+Shift+O")
        self.wait("document.activeElement.id === 'ov-dialog'")
        self.page.keyboard.press("f")
        self.wait("document.querySelector('.ov-box[open]')?.classList.contains('ov-full')")
        self.assertEqual(self.rect()["term"], "none")

        self.page.keyboard.press("Escape")
        self.wait("!document.querySelector('.ov-box[open]')")
        self.assertNotEqual(self.rect()["term"], "none")
        self.assertIn("xterm-helper-textarea", self.rect()["focus"])

    def test_05_drag_by_mouse(self) -> None:
        self.ov("restore-overlay")
        self.ov("show-overlay", "DRAG")
        self.wait("!!document.querySelector('.ov-box[open]')")
        box = self.page.locator("#ov-head").bounding_box()
        before = self.rect()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        self.page.mouse.down()
        self.page.mouse.move(box["x"] + box["width"] / 2 + 70, box["y"] + box["height"] / 2 + 45, steps=5)
        self.page.mouse.up()
        self.page.wait_for_timeout(200)
        after = self.rect()
        self.assertAlmostEqual(after["x"] - before["x"], 70, delta=4)
        self.assertAlmostEqual(after["y"] - before["y"], 45, delta=4)

    def test_06_png_alias(self) -> None:
        self.ov("file", str(FIX / "grid.png"))
        self.wait("!!document.querySelector('#ov-body img.ov-img')")
        self.wait("document.querySelector('#ov-body img.ov-img').complete")
        self.assertEqual(
            self.page.evaluate("document.querySelector('#ov-body img.ov-img').naturalWidth"), 4
        )

    def test_07_resize_handle(self) -> None:
        self.ov("show-overlay", "RESIZE")
        self.wait("!!document.querySelector('.ov-box[open]')")
        before = self.rect()
        handle = self.page.locator("#ov-resize").bounding_box()
        self.page.mouse.move(handle["x"] + 6, handle["y"] + 6)
        self.page.mouse.down()
        self.page.mouse.move(handle["x"] + 66, handle["y"] + 46, steps=5)
        self.page.mouse.up()
        self.page.wait_for_timeout(200)
        after = self.rect()
        self.assertGreater(after["w"], before["w"] + 30)
        self.assertGreater(after["h"], before["h"] + 20)


if __name__ == "__main__":
    unittest.main(verbosity=2)
