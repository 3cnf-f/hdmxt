#!/usr/bin/env python3
"""CP1 baseline: the terminal must behave exactly as before, plus a hidden
overlay stub and a private OSC channel that the page can receive.

Run with scripts/test.sh (which uses the pinned playwright venv).
"""

from __future__ import annotations

import json
import os
import sys
import time
import unittest
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from helpers import BROWSER, BASE, CLI, OSC52, wait_shell

LOCAL = "http://127.0.0.1:11031"
SHOTS = Path(__file__).resolve().parent.parent / "shots"
STATE = Path(os.environ.get("HDMXT_STATE", "/root/.hdmxt"))


def get(path: str) -> bytes:
    with urllib.request.urlopen(LOCAL + path, timeout=10) as r:
        return r.read()


class HTTPTests(unittest.TestCase):
    def test_health(self) -> None:
        self.assertTrue(json.loads(get("/hdmxt/health"))["ok"])

    def test_page_is_ttyd_plus_our_block(self) -> None:
        html = get("/").decode("utf-8", "replace")
        self.assertIn("<!-- ov:begin -->", html)
        self.assertIn("window.__OV", html)  # hdmxt_boot.js inlined
        self.assertIn("registerOscHandler", html)
        self.assertNotIn('src="/hdmxt/hdmxt_boot.js"', html)  # no asset-path dependency
        self.assertIn("new WebSocket(", html)  # ttyd's own bundle is intact

    def test_token_is_injected_into_the_page(self) -> None:
        import re
        html = get("/").decode("utf-8", "replace")
        m = re.search(r'<meta name="hdmxt-token" content="([^"]+)">', html)
        self.assertIsNotNone(m, "no ov-token meta in the page")
        self.assertEqual(m.group(1), (STATE / "token").read_text(encoding="ascii").strip())

    def test_token_file_matches_config(self) -> None:
        cfg = json.loads(get("/hdmxt/config"))
        disk = (STATE / "token").read_text(encoding="ascii").strip()
        self.assertEqual(cfg["token"], disk)
        self.assertGreaterEqual(len(disk), 32)
        self.assertEqual((STATE / "token").stat().st_mode & 0o777, 0o600)


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.connect(os.environ["PW_WS_ENDPOINT"])
        cls.ctx = cls.browser.new_context(viewport={"width": 1000, "height": 600})
        cls.page = cls.ctx.new_page()
        cls.console: list[tuple[str, str]] = []
        cls.page.on("console", lambda m: cls.console.append((m.type, m.text)))
        cls.page.on("pageerror", lambda e: cls.console.append(("pageerror", str(e))))
        cls.page.goto(BROWSER, wait_until="domcontentloaded", timeout=20000)
        cls.page.wait_for_function("window.__OV_TERM_READY === true", timeout=15000)
        cls.page.click(".xterm")
        wait_shell(cls.page)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    # -- helpers ---------------------------------------------------------

    def sh(self, cmd: str) -> None:
        self.page.keyboard.type(cmd)
        self.page.keyboard.press("Enter")

    def wait_buffer(self, needle: str, timeout: float = 5.0) -> str:
        deadline = time.time() + timeout
        text = ""
        while time.time() < deadline:
            text = self.page.evaluate("__OV.bufferAll()") or ""
            if needle in text:
                return text
            time.sleep(0.05)
        self.fail(f"buffer never contained {needle!r}; tail:\n{text[-500:]}")

    # -- tests -----------------------------------------------------------

    def test_00_token_is_synchronous(self) -> None:
        tok = self.page.evaluate("__OV.token")
        meta = self.page.evaluate('document.querySelector(\'meta[name="hdmxt-token"]\').content')
        self.assertTrue(tok)
        self.assertEqual(tok, meta)

    def test_01_view_and_ws(self) -> None:
        ov = self.page.evaluate("({view: __OV.view, ws: __OV.wsState, url: __OV.wsUrl})")
        self.assertRegex(ov["view"], r"^[0-9a-zA-Z-]{8,}$")
        self.assertEqual(ov["ws"], "open")
        self.assertIn("ov=" + ov["view"], ov["url"])
        views = json.loads(get("/hdmxt/views"))["views"]
        self.assertIn(ov["view"], [v["id"] for v in views])

    def test_02_terminal_baseline(self) -> None:
        self.sh("printf 'CP1-MARK-%s\\n' 7")
        self.wait_buffer("CP1-MARK-7")

        # xterm's own state, not a DOM scrape (ttyd uses the WebGL renderer)
        st = self.page.evaluate(
            "({rows: term.rows, cols: term.cols, type: term.buffer.active.type,"
            " osc: typeof term.parser.registerOscHandler, focus: document.activeElement.className})"
        )
        self.assertGreater(st["rows"], 10)
        self.assertGreater(st["cols"], 40)
        self.assertEqual(st["type"], "normal")
        self.assertEqual(st["osc"], "function")
        self.assertIn("xterm-helper-textarea", st["focus"])

    def test_03_alt_screen(self) -> None:
        self.sh("printf '\\033[?1049h'")
        self.page.wait_for_function(
            "window.term.buffer.active.type === 'alternate'", timeout=5000
        )
        self.sh("printf '\\033[?1049l'")
        self.page.wait_for_function(
            "window.term.buffer.active.type === 'normal'", timeout=5000
        )
        # the normal buffer survived the round trip
        self.assertIn("CP1-MARK-7", self.page.evaluate("__OV.bufferAll()"))

    def test_04_osc_passthrough_to_xterm(self) -> None:
        # xterm's own OSC 0 handler must still run. ttyd owns document.title
        # (it shows "<command> (<host>)"), so assert on the terminal's event,
        # not on the page title.
        self.page.evaluate(
            "() => { window.__titles = []; window.term.onTitleChange((t) => window.__titles.push(t)); }"
        )
        self.sh("printf '\\033]0;OV-TITLE-OK\\007'")
        self.page.wait_for_function(
            "(window.__titles || []).includes('OV-TITLE-OK')", timeout=5000
        )

    def test_05_private_osc_reaches_page(self) -> None:
        self.page.evaluate(
            """() => { window.__osc = [];
                window.term.parser.registerOscHandler(7777, (d) => { window.__osc.push(d); return true; }); }"""
        )
        self.sh("printf '\\033]7777;hdmxt1;test-payload\\007'")
        self.page.wait_for_function("(window.__osc||[]).length > 0", timeout=5000)
        self.assertIn("hdmxt1;test-payload", self.page.evaluate("window.__osc"))

    def test_06_overlay_hidden_and_terminal_usable(self) -> None:
        d = self.page.evaluate(
            "(() => { const d = document.getElementById('ov-dialog');"
            " return {exists: !!d, open: d && d.open, rect: d && d.getBoundingClientRect().width}; })()"
        )
        self.assertTrue(d["exists"])
        self.assertFalse(d["open"])
        self.sh("printf 'CP1-STILL-OK\\n'")
        self.wait_buffer("CP1-STILL-OK")

    def test_07_no_page_errors_and_artifacts(self) -> None:
        bad = [c for c in self.console if c[0] in ("error", "pageerror")]
        self.assertEqual(bad, [], f"console errors: {bad}")
        SHOTS.mkdir(exist_ok=True)
        self.page.screenshot(path=str(SHOTS / "cp1-baseline.png"))
        report = {
            "view": self.page.evaluate("__OV.view"),
            "ws": self.page.evaluate("__OV.wsState"),
            "rows": self.page.evaluate("term.rows"),
            "cols": self.page.evaluate("term.cols"),
            "renderer": "webgl" if self.page.evaluate("!!document.querySelector('.xterm-screen canvas')") else "dom",
            "buffer_tail": self.page.evaluate("__OV.bufferText()").splitlines()[-3:],
            "console": self.console,
        }
        (SHOTS / "cp1-report.json").write_text(json.dumps(report, indent=2))
        print("\nCP1 report:", json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        get("/hdmxt/health")
    except Exception:
        sys.exit("stack is not running: ./scripts/start.sh first")
    unittest.main(verbosity=2)
