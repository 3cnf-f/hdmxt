// Runs before ttyd's bundle. Two jobs only:
//   1. give this page a view id (one browser view = one view),
//   2. append it to the ttyd WebSocket URL so hdmxtd can tell views apart.
// Everything else lives in hdmxt.js, which runs after the app has mounted.
(() => {
  "use strict";

  const view =
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : "v" + Math.random().toString(36).slice(2) + Date.now().toString(36);

  // A screen is one tab/login: sessionStorage survives reloads but not tabs,
  // so two tabs can be bound to two different herdr sessions.
  let screen;
  try {
    screen = sessionStorage.getItem("hdmxt.screen");
    if (!screen) {
      screen = "scr-" + Math.random().toString(16).slice(2, 8);
      sessionStorage.setItem("hdmxt.screen", screen);
    }
  } catch (_) {
    screen = "scr-" + Math.random().toString(16).slice(2, 8);
  }
  const cfg = { view, screen, base: "/hdmxt", token: null, ready: false };
  const meta = document.querySelector('meta[name="hdmxt-token"]');
  if (meta && meta.content) cfg.token = meta.content;
  window.__OV = cfg;

  // If anything below fails, the probe can say why instead of just "no dialog".
  window.__ovErr = window.__ovErr || [];
  addEventListener("error", (e) => window.__ovErr.push("error: " + (e.message || e.type)));
  addEventListener("unhandledrejection", (e) => {
    const r = e.reason;
    window.__ovErr.push("rejection: " + ((r && r.message) || String(r)));
  });
  document.documentElement.dataset.ov = "boot";

  // ttyd builds its own ws URL from location. Wrapping the constructor is the
  // smallest possible patch: the bundle is untouched, and the query param is
  // ignored by ttyd (it only looks at ?arg= when started with --url-arg).
  const Native = window.WebSocket;
  function Patched(url, protocols) {
    try {
      const u = new URL(url, location.href);
      if (u.pathname === "/ws") {
        u.searchParams.set("ov", view);
        u.searchParams.set("screen", screen);
      }
      url = u.toString();
    } catch (_) {
      /* leave the URL alone; a failed overlay must not break the terminal */
    }
    const sock = protocols === undefined ? new Native(url) : new Native(url, protocols);
    if (url.indexOf("/ws") !== -1) {
      cfg.wsUrl = url;
      cfg.wsState = "connecting";
      cfg.wsClose = null;
      sock.addEventListener("open", () => (cfg.wsState = "open"));
      sock.addEventListener("close", (e) => {
        cfg.wsState = "closed";
        cfg.wsClose = { code: e.code, reason: e.reason, clean: e.wasClean };
      });
      sock.addEventListener("error", () => (cfg.wsState = "error"));
    }
    return sock;
  }
  Patched.prototype = Native.prototype;
  for (const k of ["CONNECTING", "OPEN", "CLOSING", "CLOSED"]) {
    Patched[k] = Native[k];
  }
  window.WebSocket = Patched;

  fetch(cfg.base + "/config", { cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null))
    .then((j) => {
      if (j && typeof j.token === "string") cfg.token = j.token;
    })
    .catch(() => {});
})();
