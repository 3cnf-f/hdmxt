"""Shared browser-test helpers."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = str(ROOT / "bin" / "hdmxt")
OSC52 = str(ROOT / "bin" / "hdmxt_osc52")
PORT = os.environ.get("HDMXT_TEST_PORT", "11031")
HOST = os.environ.get("HDMXT_TEST_HOST", "127.0.0.1")
BROWSER = f"http://{HOST}:{PORT}/"
BASE = f"http://127.0.0.1:{PORT}"


def overlay_env(session: str) -> dict:
    env = dict(os.environ, HERDR_ENV="1", HERDR_SESSION_NAME=session)
    env.pop("OVERLAY_FORCE_HTTP", None)
    return env


def run_overlay(session: str, *args: str, timeout: float = 15.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        [CLI, *args], capture_output=True, text=True, env=overlay_env(session), timeout=timeout
    )


def register(session: str, view: str) -> None:
    v = view
    if v is None:
        v = view  # keep the call sites explicit
    r = run_overlay(session, "register", "--view", v)
    if r.returncode != 0:
        raise AssertionError(f"register failed: {r.stderr}")


def wait_shell(page, timeout: float = 20.0) -> None:
    """Type a marker until the shell actually runs it.

    The prompt is not a reliable readiness signal (bashrc output arrives first,
    and ttyd drops keys sent before the shell exists), so probe by execution.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        # term.input writes to the PTY directly: no focus or Enter-key races.
        page.evaluate("__OV.term.input('echo __OV_READY__\\r')")
        try:
            page.wait_for_function(
                "(__OV.bufferAll() || '').includes('__OV_READY__')", timeout=1000
            )
            return
        except Exception:
            continue
    raise AssertionError("shell did not become ready")
