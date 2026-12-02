// Overlay layer: private OSC in, named boxes out.
//
// Each box is a non-modal <dialog> with its own state (normal/min/full), name,
// position and size. One box is "primary" and keeps the historical ids
// (#ov-dialog, #ov-body, ...) so older probes keep working.
(() => {
  "use strict";

  const ov = window.__OV || (window.__OV = { view: null, base: "/hdmxt" });
  const OSC_ID = 7777;
  const ENVELOPE = /^hdmxt1;([^;]*);(.+)$/;
  const STEP = 24;
  const MIN_W = 260;
  const MIN_H = 140;

  const boxes = new Map(); // name -> box
  let zTop = 1000;
  let primaryName = null;

  const termEl = () => document.getElementById("terminal-container");

  // ---------------------------------------------------------------- terminal

  function findTerm() {
    const t = window.term;
    if (t && typeof t.write === "function" && t.buffer && t.buffer.active) return t;
    return null;
  }

  function bufferText(term, maxRows) {
    if (!term || !term.buffer) return "";
    const buf = term.buffer.active;
    const rows = maxRows || term.rows || 24;
    const end = Math.min(buf.length, buf.baseY + rows);
    const lines = [];
    for (let i = buf.baseY; i < end; i++) {
      lines.push(buf.getLine(i)?.translateToString(true) ?? "");
    }
    return lines.join("\n").replace(/\s+$/, "");
  }

  // -------------------------------------------------------------------- box

  function defaultGeometry(b) {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const n = boxes.size;
    b.w = Math.round(Math.min(900, vw * 0.72));
    b.h = Math.round(Math.min(620, vh * 0.65));
    b.x = Math.round((vw - b.w) / 2 + (n % 3) * 24);
    b.y = Math.round(Math.min(vh * 0.1, 110) + (n % 3) * 24);
    b.placed = true;
  }

  function clampBox(b) {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    b.w = Math.max(MIN_W, Math.min(b.w, vw));
    b.h = Math.max(MIN_H, Math.min(b.h, vh));
    b.x = Math.max(0, Math.min(b.x, vw - 80));
    b.y = Math.max(0, Math.min(b.y, vh - 40));
  }

  function applyOne(b) {
    const d = b.el;
    d.classList.toggle("ov-full", b.mode === "full");
    d.classList.toggle("ov-min", b.mode === "min");
    if (b.mode === "full") {
      d.style.left = d.style.top = d.style.width = d.style.height = "";
      return;
    }
    if (b.mode === "min") {
      d.style.left = d.style.top = d.style.width = d.style.height = "";
      return;
    }
    if (!b.placed) defaultGeometry(b);
    clampBox(b);
    d.style.left = b.x + "px";
    d.style.top = b.y + "px";
    d.style.width = b.w + "px";
    d.style.height = b.h + "px";
  }

  function applyAll() {
    for (const b of boxes.values()) applyOne(b);
    const anyFull = [...boxes.values()].some((b) => b.el.open && b.mode === "full");
    const t = termEl();
    if (t) t.style.display = anyFull ? "none" : "";
    updateCue();
    reportState();
  }

  function setMode(b, mode) {
    b.mode = mode;
    applyAll();
    // fullscreen takes the keyboard (the terminal is hidden); every other
    // mode hands it back so the shell stays usable
    if (mode === "full") focusBox(b);
    else focusTerm();
  }

  function focusBox(b) {
    if (!b || !b.el.open) return;
    b.el.style.zIndex = ++zTop;
    b.el.focus();
    updateCue();
    reportState();
  }

  function focusTerm() {
    if (ov.term) ov.term.focus();
    updateCue();
    reportState();
  }

  function openBoxes() {
    return [...boxes.values()].filter((b) => b.el.open);
  }

  function focusedBox() {
    const a = document.activeElement;
    for (const b of boxes.values()) {
      if (b.el === a || b.el.contains(a)) return b;
    }
    return null;
  }

  function cycleFocus() {
    const open = openBoxes();
    if (!open.length) {
      focusTerm();
      return;
    }
    const cur = focusedBox();
    const i = cur ? open.indexOf(cur) : -1;
    if (i === -1) focusBox(open[0]);
    else if (i + 1 < open.length) focusBox(open[i + 1]);
    else focusTerm();
  }

  function updateCue() {
    const a = document.activeElement;
    for (const b of boxes.values()) {
      const on = b.el === a || b.el.contains(a);
      b.el.classList.toggle("ov-focused", on);
      const title = b.titleEl;
      if (title) title.textContent = (on ? "\u25b8 " : "") + b.name + (b.label ? " \u2014 " + b.label : "");
    }
  }

  // -------------------------------------------------------------- box chrome

  function makeBox(name) {
    const primary = primaryName === null;
    const d = document.createElement("dialog");
    d.className = "ov-box";
    d.dataset.name = name;
    d.tabIndex = -1;
    d.setAttribute("aria-label", "overlay " + name);
    if (primary) {
      d.id = "ov-dialog";
      primaryName = name;
    }
    d.innerHTML =
      '<header class="ov-head">' +
      '<span class="ov-title"></span>' +
      '<span class="ov-btns">' +
      '<button data-act="min" title="collapse to bottom (m)">&#8211;</button>' +
      '<button data-act="expand" title="expand (e)">&#9723;</button>' +
      '<button data-act="full" title="fullscreen (f)">&#9974;</button>' +
      '<button class="ov-close" data-act="close" title="close (q)">&#215;</button>' +
      "</span></header>" +
      '<div class="ov-body"></div>' +
      '<div class="ov-resize" title="resize"></div>';

    const b = {
      name,
      el: d,
      head: d.querySelector(".ov-head"),
      titleEl: d.querySelector(".ov-title"),
      body: d.querySelector(".ov-body"),
      mode: "normal",
      x: 0,
      y: 0,
      w: 0,
      h: 0,
      placed: false,
      req: "",
      kind: "text",
    };
    if (primary) {
      b.head.id = "ov-head";
      b.titleEl.id = "ov-title";
      b.body.id = "ov-body";
      d.querySelector(".ov-close").id = "ov-close";
      d.querySelector(".ov-resize").id = "ov-resize";
    }
    b.titleEl.textContent = name;

    d.querySelector(".ov-btns").addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (!btn) return;
      const act = btn.dataset.act;
      if (act === "min") setMode(b, b.mode === "min" ? "normal" : "min");
      else if (act === "expand") setMode(b, "normal");
      else if (act === "full") setMode(b, b.mode === "full" ? "normal" : "full");
      else if (act === "close") closeBox(b, "button");
    });

    b.head.addEventListener("pointerdown", (e) => startDrag(b, e));
    d.querySelector(".ov-resize").addEventListener("pointerdown", (e) => startResize(b, e));
    d.addEventListener("keydown", (e) => onBoxKey(b, e));
    d.addEventListener("pointerdown", (e) => {
      b.el.style.zIndex = ++zTop;
      if (!e.target.closest(".ov-body")) focusBox(b);
    });

    document.body.appendChild(d);
    boxes.set(name, b);
    return b;
  }

  function getBox(name, create) {
    let b = boxes.get(name);
    if (!b && create) b = makeBox(name);
    return b || null;
  }

  function targetBox(msg, create) {
    if (msg.name) return getBox(msg.name, create);
    return focusedBox() || [...boxes.values()].pop() || (create ? getBox("main", true) : null);
  }

  function startDrag(b, e) {
    if (e.target.closest("button") || b.mode !== "normal") return;
    e.preventDefault();
    const sx = e.clientX;
    const sy = e.clientY;
    const ox = b.x;
    const oy = b.y;
    b.el.setPointerCapture(e.pointerId);
    const move = (ev) => {
      b.x = ox + ev.clientX - sx;
      b.y = oy + ev.clientY - sy;
      applyOne(b);
    };
    const up = () => {
      b.el.removeEventListener("pointermove", move);
      b.el.removeEventListener("pointerup", up);
      b.el.removeEventListener("pointercancel", up);
      reportState();
    };
    b.el.addEventListener("pointermove", move);
    b.el.addEventListener("pointerup", up);
    b.el.addEventListener("pointercancel", up);
  }

  function startResize(b, e) {
    e.preventDefault();
    e.stopPropagation();
    if (b.mode !== "normal") return;
    const sx = e.clientX;
    const sy = e.clientY;
    const ow = b.w;
    const oh = b.h;
    b.el.setPointerCapture(e.pointerId);
    const move = (ev) => {
      b.w = ow + ev.clientX - sx;
      b.h = oh + ev.clientY - sy;
      applyOne(b);
    };
    const up = () => {
      b.el.removeEventListener("pointermove", move);
      b.el.removeEventListener("pointerup", up);
      b.el.removeEventListener("pointercancel", up);
      reportState();
    };
    b.el.addEventListener("pointermove", move);
    b.el.addEventListener("pointerup", up);
    b.el.addEventListener("pointercancel", up);
  }

  function onBoxKey(b, e) {
    const k = e.key;
    if (k === "Escape" || k === "q" || k === "Delete") {
      e.preventDefault();
      closeBox(b, "key");
      return;
    }
    if (k === "Tab") {
      e.preventDefault();
      focusTerm();
      return;
    }
    if (k === "m") {
      e.preventDefault();
      setMode(b, b.mode === "min" ? "normal" : "min");
      return;
    }
    if (k === "f") {
      e.preventDefault();
      setMode(b, b.mode === "full" ? "normal" : "full");
      return;
    }
    if (k === "e") {
      e.preventDefault();
      setMode(b, "normal");
      return;
    }
    const dirs = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    if (dirs[k] && e.altKey) {
      // Alt+arrows move; plain arrows stay available to the content (the
      // picker uses them to walk the list).
      e.preventDefault();
      const [dx, dy] = dirs[k];
      if (e.shiftKey) {
        if (b.mode !== "normal") b.mode = "normal";
        b.w += dx * STEP;
        b.h += dy * STEP;
      } else {
        if (b.mode !== "normal") b.mode = "normal";
        b.x += dx * STEP;
        b.y += dy * STEP;
      }
      applyOne(b);
      reportState();
    }
  }

  // Ctrl+Shift+O cycles terminal -> boxes -> terminal. Capture phase so xterm
  // does not also send it to the shell.
  document.addEventListener(
    "keydown",
    (e) => {
      if (!boxes.size) return;
      if (e.ctrlKey && e.shiftKey && (e.key === "O" || e.key === "o")) {
        e.preventDefault();
        e.stopPropagation();
        cycleFocus();
      }
    },
    true
  );

  document.addEventListener("focusin", updateCue);
  document.addEventListener("focusout", () => setTimeout(updateCue, 0));

  // ----------------------------------------------------------------- content

  function setBody(b, node) {
    b.body.replaceChildren(node);
  }

  function textNode(text, className) {
    const pre = document.createElement("pre");
    pre.className = className || "ov-text";
    pre.textContent = text;
    return pre;
  }

  function openAndPlace(b, msg) {
    b.req = msg.req || "";
    if (!b.el.open || b.mode === "min") b.mode = "normal";
    if (!b.el.open) b.el.show();
    applyAll();
  }

  let lastMsg = null;

  function showText(msg) {
    lastMsg = msg;
    const b = targetBox(msg, true);
    const opts = msg.opts || {};
    if (typeof opts.text === "string") setBody(b, textNode(opts.text));
    else if (typeof opts.html === "string") {
      const frame = document.createElement("iframe");
      frame.setAttribute("sandbox", "allow-scripts");
      frame.srcdoc = opts.html;
      setBody(b, frame);
    }
    b.kind = "text";
    b.label = opts.title || "";
    openAndPlace(b, msg);
    focusTerm();
  }

  function showContent(msg) {
    lastMsg = msg;
    const b = targetBox(msg, true);
    const opts = msg.opts || {};
    const kind = opts.kind || "html";
    const url = ov.base + "/content/" + encodeURIComponent(msg.src || "");
    if (kind === "image" || kind === "svg") {
      const img = document.createElement("img");
      img.className = "ov-img";
      img.alt = opts.title || kind;
      img.src = url;
      img.onerror = () => {
        fetch(url)
          .then((r) => setBody(b, textNode(`could not load ${kind}: HTTP ${r.status}`)))
          .catch(() => setBody(b, textNode(`could not load ${kind}`)));
      };
      setBody(b, img);
    } else {
      const frame = document.createElement("iframe");
      frame.setAttribute("sandbox", "allow-scripts");
      frame.src = url;
      setBody(b, frame);
    }
    b.kind = kind;
    b.label = opts.title || "";
    openAndPlace(b, msg);
    focusTerm();
  }

  function showPick(msg) {
    lastMsg = msg;
    const b = targetBox(msg, true);
    b.kind = "pick";
    openAndPlace(b, msg);
    const url = ov.base + "/content/" + encodeURIComponent(msg.src || "");
    fetch(url)
      .then((r) => r.json())
      .then((data) => {
        const wrap = document.createElement("div");
        wrap.className = "ov-pick";
        if (data.prompt) {
          const p = document.createElement("div");
          p.className = "ov-pick-prompt";
          p.textContent = data.prompt;
          wrap.appendChild(p);
        }
        const list = document.createElement("ol");
        list.addEventListener("keydown", (e) => {
          const items = [...list.children];
          const i = items.indexOf(document.activeElement);
          if (e.key === "ArrowDown") {
            e.preventDefault();
            (items[i + 1] || items[0]).focus();
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            (items[i - 1] || items[items.length - 1]).focus();
          }
        });
        (data.items || []).forEach((text, index) => {
          const li = document.createElement("li");
          li.tabIndex = 0;
          li.textContent = text;
          const choose = () => {
            emitEvent(b, "pick", { index, text });
            closeBox(b, "pick");
          };
          li.addEventListener("click", choose);
          li.addEventListener("keydown", (e) => {
            if (e.key === "Enter") choose();
          });
          list.appendChild(li);
        });
        wrap.appendChild(list);
        setBody(b, wrap);
        focusBox(b);
        const first = list.querySelector("li");
        if (first) first.focus();
      })
      .catch(() => setBody(b, textNode("could not load picker")));
  }

  function closeBox(b, reason) {
    if (!b) return;
    emitEvent(b, "close", { reason: reason || "close" });
    if (b.el.open) b.el.close(reason || "");
    b.el.remove();
    boxes.delete(b.name);
    if (primaryName === b.name) primaryName = null;
    applyAll();
    if (focusedBox() === null) focusTerm();
  }

  // ------------------------------------------------------------------- state

  let stateTimer = 0;
  function reportState() {
    clearTimeout(stateTimer);
    stateTimer = setTimeout(() => {
      if (!ov.token) return;
      const list = [...boxes.values()].filter((b) => b.el.open).map((b) => ({
        name: b.name,
        mode: b.mode,
        open: b.el.open,
        focused: b.el === document.activeElement || b.el.contains(document.activeElement),
        kind: b.kind,
      }));
      fetch(ov.base + "/state", {
        method: "POST",
        headers: { "content-type": "application/json", "x-overlay-token": ov.token },
        body: JSON.stringify({ view: ov.view, boxes: list }),
        keepalive: true,
      }).catch(() => {});
    }, 60);
  }

  function emitEvent(b, type, data) {
    if (!ov.token) return;
    fetch(ov.base + "/event", {
      method: "POST",
      headers: { "content-type": "application/json", "x-overlay-token": ov.token },
      body: JSON.stringify({ view: ov.view, box: b ? b.name : null, req: b ? b.req : "", type, data }),
      keepalive: true,
    }).catch(() => {});
  }

  // --------------------------------------------------------------- clipboard

  async function writeClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (_) {
        /* fall through: Firefox without user activation, permissions, ... */
      }
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch (_) {
      return false;
    }
  }

  let pendingClip = "";
  function showClipToast(text) {
    pendingClip = text;
    let el = document.getElementById("ov-clip-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "ov-clip-toast";
      el.title = "copy to clipboard";
      document.body.appendChild(el);
    }
    el.textContent = "clipboard blocked \u2014 click to copy";
    el.onclick = async () => {
      if (await writeClipboard(pendingClip)) el.remove();
    };
  }

  // OSC 52: ESC ] 52 ; <selection> ; <base64> BEL. Not implemented by ttyd's
  // xterm bundle, so we handle it. Any program in the terminal can set the
  // clipboard with this; that is the feature, and the reason it is capped.
  const CLIP_MAX = 256 * 1024;

  function onOsc52(data) {
    const sep = data.indexOf(";");
    if (sep < 0) return true;
    const selection = data.slice(0, sep);
    const payload = data.slice(sep + 1);
    if (!/^[cps0-7]*$/.test(selection)) return true;
    if (payload === "?" || payload === "") return true; // query: not supported
    if (!selection.includes("c") && selection !== "") return true; // clipboard only
    if (payload.length > CLIP_MAX) return true;
    let text;
    try {
      const bin = atob(payload);
      const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
      text = new TextDecoder().decode(bytes);
    } catch (_) {
      return true;
    }
    writeClipboard(text).then((ok) => {
      if (!ok) showClipToast(text);
    });
    return true;
  }

  // --------------------------------------------------------------------- osc

  function b64urlDecode(s) {
    s = s.replace(/-/g, "+").replace(/_/g, "/");
    while (s.length % 4) s += "=";
    const bin = atob(s);
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  }

  function handle(msg) {
    switch (msg.cmd) {
      case "show":
        showText(msg);
        break;
      case "content":
        showContent(msg);
        break;
      case "pick":
        showPick(msg);
        break;
      case "toggle": {
        const b = targetBox(msg, false);
        if (b && b.el.open) closeBox(b, "toggle");
        else if (lastMsg) handle({ ...lastMsg, req: msg.req || lastMsg.req });
        else showText({ ...msg, opts: { text: "overlay" } });
        break;
      }
      case "cycle":
        cycleFocus();
        break;
      case "toggle-min": {
        const b = targetBox(msg, true);
        openAndPlace(b, msg);
        setMode(b, b.mode === "min" ? "normal" : "min");
        break;
      }
      case "hide":
      case "close": {
        const b = targetBox(msg, false);
        if (b) closeBox(b, "command");
        break;
      }
      case "minimize": {
        const b = targetBox(msg, true);
        openAndPlace(b, msg);
        setMode(b, "min");
        break;
      }
      case "restore": {
        const b = targetBox(msg, true);
        setMode(b, "normal");
        break;
      }
      case "fullscreen": {
        const b = targetBox(msg, true);
        openAndPlace(b, msg);
        const on = msg.opts && typeof msg.opts.on === "boolean" ? msg.opts.on : b.mode !== "full";
        setMode(b, on ? "full" : "normal");
        break;
      }
      case "focus": {
        const b = targetBox(msg, true);
        if (b) focusBox(b);
        break;
      }
      case "terminal":
        focusTerm();
        break;
      case "move": {
        const b = targetBox(msg, true);
        if (!b) break;
        if (b.mode !== "normal") b.mode = "normal";
        b.x += (msg.opts && msg.opts.dx) || 0;
        b.y += (msg.opts && msg.opts.dy) || 0;
        applyOne(b);
        reportState();
        break;
      }
      case "windows":
        reportState();
        break;
      default:
        console.warn("[overlay] unknown command", msg.cmd);
    }
  }

  function onOsc(data) {
    ov.oscSeen = (ov.oscSeen || 0) + 1;
    ov.lastOscAt = Date.now();
    const m = ENVELOPE.exec(data);
    if (!m) return true;
    const token = m[1];
    if (!ov.token || token !== ov.token) {
      ov.oscBadToken = (ov.oscBadToken || 0) + 1;
      console.warn("[overlay] osc with bad token ignored");
      return true;
    }
    let msg;
    try {
      msg = JSON.parse(b64urlDecode(m[2]));
    } catch (e) {
      console.warn("[overlay] bad osc payload", e.message);
      return true;
    }
    if (msg.v !== 1) return true;
    if (msg.view && msg.view !== "self" && msg.view !== ov.view) return true;
    ov.lastOscCmd = msg.cmd;
    try {
      handle(msg);
    } catch (e) {
      console.warn("[overlay] command failed", e.message);
      emitEvent(null, "error", { message: e.message, cmd: msg.cmd });
    }
    return true; // consumed: never reaches ttyd's own handlers
  }

  // -------------------------------------------------------------------- init

  async function pollLoop() {
    // The page pulls commands from hdmxtd. This is how callers without a
    // controlling terminal (herdr plugin actions, cron) reach the overlay:
    // long-poll, handle, repeat. OSC over the PTY remains the fast path.
    while (true) {
      try {
        const r = await fetch(
          ov.base + "/next?view=" + encodeURIComponent(ov.view || ""),
          { cache: "no-store", headers: { "x-overlay-token": ov.token || "" } }
        );
        if (r.status === 200) {
          const msg = await r.json();
          try { handle(msg); } catch (e) { console.warn("[overlay] pushed command failed", e.message); }
        } else if (r.status !== 204) {
          await new Promise((res) => setTimeout(res, 1500));
        }
      } catch (_) {
        await new Promise((res) => setTimeout(res, 1500));
      }
    }
  }

  function pingFocus() {
    if (!ov.token) return;
    fetch(ov.base + "/focus", {
      method: "POST",
      headers: { "content-type": "application/json", "x-overlay-token": ov.token },
      body: JSON.stringify({ view: ov.view, screen: ov.screen }),
      keepalive: true,
    }).catch(() => {});
  }

  function init() {
    window.addEventListener("focus", pingFocus);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) pingFocus();
    });
    setTimeout(pingFocus, 0);
    // The primary box exists from load (closed), so probes and the close
    // button have a stable element before the first overlay command.
    getBox("main", true);
    let tries = 0;
    (function attach() {
      ov.term = findTerm();
      if (ov.term) {
        ov.bufferText = () => bufferText(ov.term);
        ov.bufferAll = () => {
          const b = ov.term.buffer.active;
          const out = [];
          for (let i = 0; i < b.length; i++) out.push(b.getLine(i)?.translateToString(true) ?? "");
          return out.join("\n");
        };
        ov.bufferSearch = (needle) => (ov.bufferAll().includes(needle) ? 1 : -1);
        ov.term.parser.registerOscHandler(OSC_ID, onOsc);
        ov.term.parser.registerOscHandler(52, onOsc52);
        if (ov.token && !ov.polling) {
          ov.polling = true;
          pollLoop();
        }
        window.__OV_TERM_READY = true;
        console.log("[overlay] terminal attached, osc " + OSC_ID + " registered");
        return;
      }
      if (tries++ < 100) setTimeout(attach, 50);
    })();

    ov.show = showText;
    ov.hide = (name) => closeBox(getBox(name || "", false) || focusedBox(), "api");
    ov.focus = (name) => focusBox(getBox(name || "", false) || focusedBox());
    ov.terminal = focusTerm;
    ov.cycle = cycleFocus;
    ov.minimize = (name) => {
      const b = getBox(name || "", false) || focusedBox();
      if (b) setMode(b, "min");
    };
    ov.restore = (name) => {
      const b = getBox(name || "", false) || focusedBox();
      if (b) setMode(b, "normal");
    };
    ov.fullscreen = (name, on) => {
      const b = getBox(name || "", false) || focusedBox();
      if (b) setMode(b, on === undefined ? (b.mode === "full" ? "normal" : "full") : on ? "full" : "normal");
    };
    ov.boxes = boxes;
    ov.ready = true;
    window.__OV_READY = true;
    document.documentElement.dataset.ov = "ready";
  }

  function boot() {
    try {
      init();
    } catch (e) {
      window.__ovErr.push("init: " + e.message);
      document.documentElement.dataset.ov = "error";
      console.error("[overlay] init failed", e);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 0));
  } else {
    setTimeout(boot, 0);
  }
})();
