#!/usr/bin/env python3
"""hdmxtd - the single front door for the terminal and the overlay channel.

One listener on the published port does three things:

  * serves the patched ttyd page at /,
  * reverse-proxies everything else (notably /ws) to a private ttyd,
  * answers /hdmxt/* locally: config, view registry, content, events, debug.

That keeps the page and the control channel on one origin, which is what makes
sandboxed iframes and relative fetches work from a real browser through
Cloudflare. The terminal path stays ttyd's own code; this process never parses
terminal bytes, it only copies them (and keeps the last few KB per view for
tests).

Stdlib only. Run it with hdmxt_serve or scripts/start.sh.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
STATE = Path(os.environ.get("HDMXT_STATE", Path.home() / ".hdmxt"))

STREAM_CAP = 256 * 1024
CONTENT_MAX = 8 * 1024 * 1024
CONTENT_TOTAL = 32 * 1024 * 1024
CONTENT_TTL = 3600
ASSETS = {
    "/hdmxt/hdmxt_boot.js": ("application/javascript", WEB / "hdmxt" / "hdmxt_boot.js"),
    "/hdmxt/hdmxt.js": ("application/javascript", WEB / "hdmxt" / "hdmxt.js"),
    "/hdmxt/hdmxt.css": ("text/css", WEB / "hdmxt" / "hdmxt.css"),
}


def log(msg: str) -> None:
    print(f"hdmxtd: {msg}", file=sys.stderr, flush=True)


def force_close(head: bytes) -> bytes:
    """Rewrite a proxied HTTP request to Connection: close.

    Without this the client can keep the proxied connection alive and send its
    next request down the same pipe, bypassing the router entirely: a page
    fetched from hdmxtd would then have its /hdmxt/* fetches answered by ttyd.
    WebSocket upgrades are excluded; those must stay open.
    """
    lines = head.rstrip(b"\r\n").split(b"\r\n")
    kept = [lines[0]]
    for line in lines[1:]:
        low = line.lower()
        if low.startswith(b"connection:") or low.startswith(b"proxy-connection:"):
            continue
        kept.append(line)
    kept.append(b"Connection: close")
    return b"\r\n".join(kept) + b"\r\n\r\n"


def load_token() -> str:
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "token"
    try:
        tok = path.read_text(encoding="ascii").strip()
        if len(tok) >= 32:
            return tok
    except FileNotFoundError:
        pass
    tok = secrets.token_urlsafe(32)
    path.write_text(tok + "\n", encoding="ascii")
    path.chmod(0o600)
    log(f"new token in {path}")
    return tok


class Server:
    def __init__(self, ttyd_host: str, ttyd_port: int) -> None:
        self.ttyd_host = ttyd_host
        self.ttyd_port = ttyd_port
        self.token = load_token()
        self.index = b""
        self._index_mtime = -1.0
        self.views: dict[str, dict] = {}
        self.streams: dict[str, bytearray] = {}
        self.content: dict[str, dict] = {}
        self.content_bytes = 0
        self.state: dict[str, dict] = {}
        self.waiters: dict[str, asyncio.StreamWriter] = {}
        self.pending: dict[str, asyncio.Queue] = {}
        self.active_session: str | None = None
        self.screen_session: dict[str, str] = {}
        self.screen_seen: dict[str, float] = {}
        try:
            stored = (STATE / "session").read_text(encoding="utf-8").strip()
            self.active_session = stored or None
        except FileNotFoundError:
            pass

    def prune(self) -> None:
        """Closed views and their stream buffers are the only unbounded growth
        in the process; drop them after ten minutes."""
        now = time.time()
        for vid, view in list(self.views.items()):
            if view.get("closed") and now - view["closed"] > 600:
                self.views.pop(vid, None)
                self.streams.pop(vid, None)
        for vid, st in list(self.state.items()):
            if now - st.get("at", 0) > 3600:
                self.state.pop(vid, None)
        live_screens = {
            st.get("screen") for st in self.views.values() if not st.get("closed") and st.get("screen")
        }
        for screen, _sess in list(self.screen_session.items()):
            if screen not in live_screens and now - self.screen_seen.get(screen, 0) > 600:
                self.screen_session.pop(screen, None)

    def outbox(self, vid: str) -> asyncio.Queue:
        q = self.pending.get(vid)
        if q is None:
            q = asyncio.Queue(maxsize=64)
            self.pending[vid] = q
        return q

    def push(self, vid: str, msg: dict) -> None:
        q = self.pending.get(vid)
        if q is None:
            return
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(msg)

    def append_event(self, event: dict) -> None:
        path = STATE / "events.jsonl"
        try:
            if path.stat().st_size > 5 * 1024 * 1024:
                path.replace(STATE / "events.jsonl.1")
        except FileNotFoundError:
            pass
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, separators=(",", ":")) + "\n")

    async def deliver(self, event: dict) -> None:
        req = event.get("req")
        waiter = self.waiters.pop(req, None) if req else None
        if not waiter:
            return
        try:
            waiter.write((json.dumps(event, separators=(",", ":")) + "\n").encode())
            await waiter.drain()
        except Exception:
            pass
        finally:
            try:
                waiter.close()
            except Exception:
                pass

    def put_content(self, body: bytes, ctype: str) -> str:
        if len(body) > CONTENT_MAX:
            raise ValueError(f"content too large ({len(body)} bytes, max {CONTENT_MAX})")
        while self.content and self.content_bytes + len(body) > CONTENT_TOTAL:
            oldest = min(self.content, key=lambda k: self.content[k]["at"])
            self.content_bytes -= len(self.content.pop(oldest)["body"])
        cid = secrets.token_urlsafe(12)
        self.content[cid] = {"body": body, "ctype": ctype, "at": time.time()}
        self.content_bytes += len(body)
        return cid

    def get_content(self, cid: str) -> dict | None:
        item = self.content.get(cid)
        if not item:
            return None
        if time.time() - item["at"] > CONTENT_TTL:
            self.content_bytes -= len(self.content.pop(cid)["body"])
            return None
        return item

    def page(self) -> bytes:
        """Serve the built page, re-reading it when the file changes, so a
        rebuild does not need a restart. The token is injected here: the page
        is same-origin and behind Access, and this removes any dependency on a
        second request that a proxy could swallow."""
        try:
            mtime = (WEB / "index.html").stat().st_mtime
        except FileNotFoundError:
            return b"hdmxtd: web/index.html missing"
        if mtime != self._index_mtime:
            raw = (WEB / "index.html").read_bytes()
            meta = f'<meta name="hdmxt-token" content="{self.token}">'.encode()
            self.index = raw.replace(b"</head>", meta + b"</head>", 1)
            self._index_mtime = mtime
        return self.index

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def response(status: int, ctype: str, body: bytes, extra: str = "") -> bytes:
        reason = {
            200: "OK",
            204: "No Content",
            413: "Payload Too Large",
            400: "Bad Request",
            403: "Forbidden",
            404: "Not Found",
            405: "Method Not Allowed",
        }.get(status, "Error")
        head = (
            f"HTTP/1.1 {status} {reason}\r\n"
            f"Content-Type: {ctype}\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"Cache-Control: no-store\r\n"
            f"{extra}"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        return head + body

    def json(self, obj: dict, status: int = 200) -> bytes:
        return self.response(status, "application/json", json.dumps(obj).encode())

    # ------------------------------------------------------------------ local

    async def handle_local(
        self,
        method: str,
        path: str,
        query: dict[str, list[str]],
        headers: dict[str, str],
        body: bytes,
    ) -> bytes:
        if path == "/" and method in ("GET", "HEAD"):
            return self.response(200, "text/html; charset=utf-8", self.page())
        if path == "/hdmxt/config" and method == "GET":
            return self.json({"token": self.token, "base": "/ov"})
        if path == "/hdmxt/health" and method == "GET":
            return self.json({"ok": True, "views": len(self.views), "ttyd": self.ttyd_port})
        if path == "/hdmxt/content" and method == "POST":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            ctype = headers.get("content-type") or "application/octet-stream"
            try:
                cid = self.put_content(body, ctype)
            except ValueError as exc:
                return self.json({"error": str(exc)}, 413)
            log(f"content {cid} {len(body)}B {ctype}")
            return self.json({"id": cid, "bytes": len(body), "type": ctype})
        if path.startswith("/hdmxt/content/") and method == "GET":
            item = self.get_content(path.rsplit("/", 1)[-1])
            if not item:
                return self.json({"error": "no such content"}, 404)
            extra = "X-Content-Type-Options: nosniff\r\n"
            if item["ctype"].startswith(("text/html", "image/svg")):
                extra += "Content-Security-Policy: sandbox allow-scripts\r\n"
            return self.response(200, item["ctype"], item["body"], extra)
        if path == "/hdmxt/event" and method == "POST":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            try:
                event = json.loads(body or b"{}")
            except json.JSONDecodeError:
                return self.json({"error": "bad json"}, 400)
            event["at"] = time.time()
            self.append_event(event)
            await self.deliver(event)
            return self.response(204, "text/plain", b"")
        if path == "/hdmxt/state" and method == "POST":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            try:
                st = json.loads(body or b"{}")
            except json.JSONDecodeError:
                return self.json({"error": "bad json"}, 400)
            st["at"] = time.time()
            self.state[str(st.get("view", ""))] = st
            return self.response(204, "text/plain", b"")
        if path == "/hdmxt/next" and method == "GET":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            view = (query.get("view") or [""])[0]
            if view not in self.views or self.views[view].get("closed"):
                return self.response(204, "text/plain", b"")
            q = self.outbox(view)
            try:
                msg = await asyncio.wait_for(q.get(), timeout=25)
            except asyncio.TimeoutError:
                return self.response(204, "text/plain", b"")
            return self.json(msg)
        if path == "/hdmxt/focus" and method == "POST":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                return self.json({"error": "bad json"}, 400)
            view = payload.get("view")
            if view in self.views:
                self.views[view]["focused_at"] = time.time()
                screen = payload.get("screen") or self.views[view].get("screen")
                if screen:
                    self.screen_seen[screen] = time.time()
            return self.response(204, "text/plain", b"")
        if path == "/hdmxt/register" and method == "POST":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                return self.json({"error": "bad json"}, 400)
            session = payload.get("session")
            if not isinstance(session, str) or not session:
                return self.json({"error": "no session"}, 400)
            want = payload.get("view")
            live = [(vid, st) for vid, st in self.views.items() if not st.get("closed")]
            if want:
                target = next(
                    (st for vid, st in live if vid == want or st.get("name") == want), None
                )
                if target is None:
                    return self.json({"error": "no such view"}, 404)
            elif live:
                # bind to the screen the user interacted with last
                target = max(
                    live, key=lambda kv: (kv[1].get("focused_at", 0), kv[1].get("since", 0))
                )[1]
            else:
                target = None
            screen = (target or {}).get("screen")
            if not screen:
                return self.json({"updated": 0, "session": session})
            # one session -> one screen: drop the same session elsewhere
            for other, sess in list(self.screen_session.items()):
                if sess == session and other != screen:
                    self.screen_session.pop(other, None)
            for vid, st in self.views.items():
                if st.get("session") == session and st.get("screen") != screen:
                    st.pop("session", None)
            self.screen_session[screen] = session
            self.screen_seen[screen] = time.time()
            updated = 0
            for vid, st in self.views.items():
                if st.get("closed") or st.get("screen") != screen:
                    continue
                st["session"] = session
                updated += 1
            if not want:
                self.active_session = session
                (STATE / "session").write_text(session + "\n", encoding="utf-8")
            return self.json({"updated": updated, "session": session, "screen": screen})
        if path == "/hdmxt/registered" and method == "GET":
            live = [st.get("session") for vid, st in self.views.items()
                    if not st.get("closed") and st.get("session")]
            sessions = sorted(set(live))
            return self.json(
                {
                    "sessions": sessions,
                    "session": self.active_session or (sessions[0] if len(sessions) == 1 else None),
                }
            )
        if path == "/hdmxt/push" and method == "POST":
            if headers.get("x-overlay-token") != self.token:
                return self.json({"error": "bad token"}, 403)
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                return self.json({"error": "bad json"}, 400)
            msg = payload.get("msg")
            if not isinstance(msg, dict):
                return self.json({"error": "no msg"}, 400)
            want = payload.get("view")
            sess = msg.get("session")
            if want:
                targets = [want] if want in self.views and not self.views[want].get("closed") else []
            elif sess:
                targets = [
                    vid
                    for vid, st in self.views.items()
                    if not st.get("closed") and st.get("session") == sess
                ]
            else:
                targets = []
            for vid in targets:
                self.push(vid, msg)
            if not targets:
                return self.json({"error": "no browser view attached"}, 409)
            return self.json({"delivered": len(targets)})
        if path == "/hdmxt/sessions" and method == "GET":
            self.prune()
            screens: dict[str, set] = {}
            for st in self.views.values():
                if st.get("closed"):
                    continue
                sess = st.get("session")
                if sess:
                    screens.setdefault(sess, set()).add(st.get("screen") or st["id"])
            return self.json(
                {
                    "sessions": [
                        {"name": k, "screens": len(v)} for k, v in sorted(screens.items())
                    ]
                }
            )
        if path == "/hdmxt/windows" and method == "GET":
            self.prune()
            want = (query.get("session") or [None])[0]
            live = []
            for vid, st in self.state.items():
                if vid in self.views and not self.views[vid].get("closed"):
                    sess = self.views[vid].get("session")
                    if want and sess != want:
                        continue
                    live.append({**st, "session": sess})
            return self.json({"views": live})
        if path == "/hdmxt/views" and method == "GET":
            self.prune()
            now = time.time()
            return self.json(
                {
                    "views": [
                        {**v, "age": round(now - v["since"], 1)} for v in self.views.values()
                    ]
                }
            )
        if path in ASSETS and method == "GET":
            ctype, file = ASSETS[path]
            try:
                return self.response(200, ctype, file.read_bytes())
            except FileNotFoundError:
                return self.json({"error": "missing asset", "path": path}, 404)
        if path == "/hdmxt/debug/stream" and method == "GET":
            view = (query.get("view") or [None])[0]
            if not view:
                view = next(reversed(self.views), None)
            buf = self.streams.get(view or "", b"")
            try:
                limit = min(int((query.get("max") or ["8000"])[0]), len(buf) or 1)
            except ValueError:
                limit = 8000
            return self.json(
                {"view": view, "bytes": len(buf), "data": bytes(buf[-limit:]).decode("utf-8", "replace")}
            )
        return self.json({"error": "no route", "path": path}, 404)

    # ------------------------------------------------------------------ proxy

    async def handle_waiter(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """One line in: {"req": "..."}. Then wait for that event and write it."""
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=10)
            req = json.loads(line or b"{}").get("req")
        except Exception:
            writer.close()
            return
        if not req:
            writer.close()
            return
        self.waiters[req] = writer
        try:
            await reader.read()  # until the client disconnects or we close it
        except Exception:
            pass
        finally:
            if self.waiters.get(req) is writer:
                self.waiters.pop(req, None)
            try:
                writer.close()
            except Exception:
                pass

    async def proxy(
        self, client_reader, client_writer, head: bytes, path: str, query, is_ws: bool
    ) -> None:
        view = (query.get("ov") or [None])[0]
        screen = (query.get("screen") or [None])[0]
        if path == "/ws" and view:
            self.views[view] = {
                "id": view,
                "screen": screen or view,
                "since": time.time(),
                "remote": client_writer.get_extra_info("peername", ("?", 0))[0],
            }
            if screen:
                self.screen_seen[screen] = time.time()
            bound = self.screen_session.get(screen or "")
            if bound:
                self.views[view]["session"] = bound
            elif self.active_session:
                self.views[view]["session"] = self.active_session
            self.streams.setdefault(view, bytearray())
            log(f"view {view} attached ({len(self.views)} total)")

        try:
            ttyd_reader, ttyd_writer = await asyncio.open_connection(self.ttyd_host, self.ttyd_port)
        except OSError as exc:
            log(f"ttyd connect failed: {exc}")
            client_writer.close()
            return

        ttyd_writer.write(head if is_ws else force_close(head))
        await ttyd_writer.drain()

        async def pump(reader, writer, capture: bytearray | None) -> None:
            try:
                while True:
                    data = await reader.read(65536)
                    if not data:
                        break
                    if capture is not None:
                        capture.extend(data)
                        if len(capture) > STREAM_CAP:
                            del capture[: len(capture) - STREAM_CAP]
                    writer.write(data)
                    await writer.drain()
            except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
                pass
            finally:
                try:
                    writer.close()
                except Exception:
                    pass

        await asyncio.gather(
            pump(client_reader, ttyd_writer, None),
            pump(ttyd_reader, client_writer, self.streams.get(view or "", None)),
        )
        if view and view in self.views:
            self.views[view]["closed"] = time.time()
            # A reload gets a new view id; box state for the old one is dead.
            self.state.pop(view, None)
            self.pending.pop(view, None)
            log(f"view {view} detached")

    # --------------------------------------------------------------- dispatch

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=15)
        except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
            writer.close()
            return

        try:
            request_line = head.split(b"\r\n", 1)[0].decode("latin-1")
            method, target, _ = request_line.split(" ", 2)
            parts = urlsplit(target)
            query = parse_qs(parts.query)
        except ValueError:
            writer.write(self.json({"error": "bad request"}, 400))
            await writer.drain()
            writer.close()
            return

        headers: dict[str, str] = {}
        for line in head.split(b"\r\n")[1:]:
            if b":" in line:
                k, v = line.split(b":", 1)
                headers[k.decode("latin-1").lower()] = v.strip().decode("latin-1")
        peer = writer.get_extra_info("peername", ("?", 0))[0]
        log(
            f"{time.strftime('%H:%M:%S')} {method} {parts.path}"
            f"{'?' + parts.query if parts.query else ''} "
            f"host={headers.get('host', '?')} ip={peer} "
            f"cf={headers.get('cf-connecting-ip', '-')}"
        )
        body = b""
        try:
            length = int(headers.get("content-length") or 0)
        except ValueError:
            length = 0
        if length > CONTENT_MAX + 1024:
            writer.write(self.json({"error": "payload too large"}, 413))
            await writer.drain()
            writer.close()
            return
        if length:
            try:
                body = await asyncio.wait_for(reader.readexactly(length), timeout=15)
            except (asyncio.IncompleteReadError, asyncio.TimeoutError):
                writer.close()
                return

        is_ws = "websocket" in headers.get("upgrade", "").lower()
        if parts.path.startswith("/hdmxt/") or parts.path == "/":
            writer.write(await self.handle_local(method, parts.path, query, headers, body))
            await writer.drain()
            writer.close()
            return

        await self.proxy(reader, writer, head, parts.path, query, is_ws)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=11031)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--ttyd-host", default="127.0.0.1")
    ap.add_argument("--ttyd-port", type=int, default=11032)
    args = ap.parse_args()

    if not (WEB / "index.html").exists():
        sys.exit("hdmxtd: web/index.html missing; run scripts/build_page.sh")

    srv = Server(args.ttyd_host, args.ttyd_port)
    server = await asyncio.start_server(srv.handle, args.host, args.port)
    sock = STATE / "events.sock"
    try:
        sock.unlink()
    except FileNotFoundError:
        pass
    unix = await asyncio.start_unix_server(srv.handle_waiter, path=str(sock))
    os.chmod(sock, 0o600)
    log(f"listening on {args.host}:{args.port}, ttyd at {args.ttyd_host}:{args.ttyd_port}, events at {sock}")
    async with server, unix:
        await asyncio.gather(server.serve_forever(), unix.serve_forever())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
