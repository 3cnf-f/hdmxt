# Verification log

> The CLI was renamed from `overlay` to `hdmxt` on 2026-12-02. Older entries
> below keep the command names used at the time.

## 2026-12-02 - CP1 baseline (local, Playwright)

Command: `./scripts/start.sh && ./scripts/test.sh`
Result: 10/10 tests pass, 3.6 s.

| check | result |
|---|---|
| `/hdmxt/health` responds | pass |
| served page = ttyd bundle + our tags | pass |
| token file matches `/hdmxt/config`, mode 0600 | pass |
| view id registered in `/hdmxt/views` | pass |
| WebSocket open, URL carries `?ov=` | pass |
| typed command appears in `term.buffer` | pass |
| alt screen enter/exit, normal buffer intact | pass |
| xterm OSC 0 still handled (`onTitleChange`) | pass |
| private OSC 7777 reaches page handler | pass |
| overlay dialog exists and is closed; typing still works | pass |
| no console errors/pageerrors | pass |

Artifacts: `shots/cp1-baseline.png`, `shots/cp1-report.json`.

Notes:
* ttyd renders with WebGL; there are no `.xterm-rows` text nodes. Read the
  buffer via `window.term.buffer`, or the page-level `__OV.bufferAll()`.
* `document.title` is owned by ttyd (`<command> (<host>)`), so OSC 0 is
  verified through `term.onTitleChange`, not the page title.
* A probe against 11030 earlier resized the live PTY (ttyd fits to the newest
  client). Prototype work stays on 11031.
* Playwright client must be 1.49.x; the server answers 428 otherwise.

## 2026-12-02 - CP1 baseline (real path, user through Cloudflare)

No Cloudflare config was changed. The tunnel already pointed at 11031.

| check | result |
|---|---|
| `document.head.innerHTML` contains `/hdmxt/` | pass |
| both script tags present with relative attrs | pass |
| `window.__OV` exists, `view` set | pass |
| `/` served by overlayd (`ov:begin`, `servedLen` 728740) | pass |
| `cache-control: no-store`, `cf-cache-status: DYNAMIC` | pass |
| terminal usable (typed `echo hi`) | pass |

Two false negatives before this, both stale documents: a tab loaded while
`/hdmxt/*` was answered by ttyd (13:16:55) and a tab reloaded before the route
changed. A new tab with `?fresh=1` worked. Lesson: after any route change,
open a new tab; `nav.type` alone does not prove the document is current.

## 2026-12-02 - CP2 show / hide / fullscreen (local, Playwright)

Command: `./scripts/start.sh && ./scripts/test.sh`
Result: 17/17 tests pass, 12 s. `shots/cp2-show.png`, `shots/cp2-fullscreen.png`.

| check | result |
|---|---|
| `overlay show` opens the dialog with the given text | pass |
| terminal still accepts keys while the overlay is visible (non-modal) | pass |
| `overlay hide` closes it, focus returns to the textarea | pass |
| `fullscreen` hides `#terminal-container`, dialog fills viewport | pass |
| Escape closes fullscreen, terminal restored, focus back | pass |
| close button closes it, terminal usable after | pass |
| wrong token in an OSC does nothing | pass |
| `cat` of a file containing a forged OSC does nothing | pass |
| `overlay views` prints the live view id | pass |

Bugs found by the tests, both fixed:
* hiding `#terminal-container` in fullscreen also hid the focused textarea, so
  focus fell to `<body>` and no keys reached the shell. Fullscreen now focuses
  the dialog, which carries Escape and the close button.
* a non-modal dialog needs `z-index` above ttyd's `.xterm-link-layer` canvas;
  otherwise the close button is visible but not clickable.

Also fixed: `bin/overlay` was committed without the exec bit (a failed heredoc
had aborted the `chmod`), so every CLI call from the shell failed with
"Permission denied" while the page-level tests passed.

## Notes for the real path

* `/` and `/hdmxt/*` must both reach overlayd. A path rule that sends `/hdmxt/*`
  elsewhere produces "page has tags, `__OV` undefined".
* `servedLen` is 62 chars larger than our file, so Cloudflare injects
  something into HTML. Harmless, but it means Rocket Loader / HTML
  transformations must stay off.
* Not yet done: Access coverage check for `/hdmxt/*` and `/ws`.

## 2026-12-02 - CP2 real path (user, Firefox 153, through Cloudflare)

Symptom: `overlay show` did nothing, console showed "osc with bad token
ignored", shell printed nothing (the CLI is silent on success).

Cause: overlayd proxied `/token` as a keep-alive byte pipe. Chromium/Firefox
reused that connection for the next request, so `/hdmxt/config` (and any `/hdmxt/*`
fetch) went straight to ttyd and got a 404 HTML. `window.__OV.token` stayed
null, and every OSC was rejected. `curl` and the tests were unaffected because
they open a fresh connection per request.

Fixes:
* proxied non-WebSocket requests are rewritten to `Connection: close` (D13);
* the token is injected into the page as `<meta name="hdmxt-token">`, so the page
  no longer depends on a second request to start working (D12 follow-up).

After both: `probes/cp2-all.js` returns `pass:true` in Chromium, and the page
reports `ovState:"ready"`, `ws:"open"`, `token.sameAsMeta:true`, `badToken:0`,
`viewRegistered:true`, `config:{status:200,hasTokenField:true}`.

## 2026-12-02 - CP2 confirmed on the real path (Firefox 153, Cloudflare)

Probe: `probes/cp2-all.js`, run from the browser console on `?fresh=9999`.

```
checks: show=true fullscreen=true escapeRestores=true viewRegistered=true
info:   ovState=ready ws=open token.sameAsMeta=true badToken=0
        oscSeenAfterShow=1 views=5 config={status:200, hasTokenField:true}
```

The first run reported `pass:false` only because `window.__ovErr` still held a
rejection from an earlier, mistyped console snippet (`Math.randum`). The probe
now snapshots the error count at start and only judges errors raised during its
own run; the rerun is `pass:true`.

## 2026-12-02 - Content: HTML, SVG, images (local)

Command: `./scripts/test.sh` -> 29/29 pass.
Artifacts: `shots/cp6-html.png`, `shots/cp6-svg.png`, `shots/cp6-image.png`.

| check | result |
|---|---|
| `overlay html page.html` renders in a sandboxed iframe | pass |
| iframe script cannot reach `parent` (`__pwned` stays unset) | pass |
| `overlay svg dot.svg` renders, `naturalWidth > 0` | pass |
| `overlay image dot.png` renders, `naturalWidth > 0` | pass |
| missing file prints `overlay: cannot read ...` | pass |
| unsupported extension prints `overlay: unsupported file type` | pass |
| POST without token -> 403 | pass |
| unknown content id -> 404 | pass |
| 8 MB + 10 byte body -> 413 | pass |
| content type preserved, `nosniff` + CSP sandbox on HTML | pass |

## 2026-12-02 - Window controls (local)

Command: `./scripts/test.sh` -> 36/36 pass.
Artifacts: `shots/win-normal.png`, `shots/win-min.png`, `shots/win-full.png`.

| check | result |
|---|---|
| `overlay minimize` collapses to the bottom bar, terminal visible | pass |
| `overlay restore` brings the window back | pass |
| `overlay move left/down/right --px N` moves by N | pass |
| `overlay focus` focuses the box; arrows move, Shift+arrows resize | pass |
| `Ctrl+Shift+O` toggles focus both ways | pass |
| `m` minimize/restore, `f` fullscreen, `Escape` close | pass |
| header drag moves by the mouse delta | pass |
| bottom-right handle resizes | pass |
| `overlay png` alias renders (4x4 fixture) | pass |

PNG note: `overlay file x.png` already worked; `overlay png` did not exist.
Aliases now exist for png/jpg/jpeg/gif/webp/avif, and an image that fails to
load prints `could not load image: HTTP <status>` in the box instead of staying
blank.

## 2026-12-02 - Named boxes, focus cue, events (local)

Command: `./scripts/test.sh` -> 43/43 pass.
Artifact: `shots/multi-focus.png` (two boxes, focused one accented).

| check | result |
|---|---|
| `--name alpha` / `--name beta` create two boxes | pass |
| focused box has `ov-focused`, accent border and `▸ name` | pass |
| `overlay windows` lists both names | pass |
| `Ctrl+Shift+O` cycles alpha -> beta -> terminal | pass |
| `close --name alpha` leaves beta open | pass |
| `overlay pick` returns the clicked line, shell continues | pass |
| close event with matching req reaches a Unix-socket waiter | pass |

Test-infra fixes found here: waiting on a selector that can be null must use
optional chaining, or `wait_for_function` fails on the first throw instead of
retrying. Tests now also feed commands through `term.input()` rather than the
focused element, and the CLI ignores SIGTTOU/SIGTTIN so a `/dev/tty` write can
never stop it under job control.

## 2026-12-02 - OSC 52 clipboard (real path, Firefox 153, Cloudflare)

`printf '\e]52;c;%s\a' "$(printf hello | base64)"` now sets the browser
clipboard: ttyd's xterm bundle does not implement OSC 52, so the page registers
`parser.registerOscHandler(52, ...)` and decodes the base64 payload itself.

Probe: `probes/osc52.js` (short + 2004-byte payload).

```
pass: true, secure: true, clipboard: true, canWrite: true
short: {ok:true, len:12}, read: "OSC52-h5deiv", toast: false
long:  {ok:true, len:2004}, readLongLen: 2004
```

Notes:
* `hasFocus:false` (DevTools had focus) and the write still succeeded; Firefox
  had transient activation. From a background job with no activation, writeText
  can fail — the page then shows a "click to copy" toast, which retries under a
  real gesture.
* aborted/oversized payloads are ignored (cap 256 KB).
* OSC 52 lets any program in the terminal overwrite the clipboard. That is the
  feature; the risk is documented in `docs/controls.md`.

## 2026-12-02 - Clipboard across CLI / nvim / herdr (user)

| environment | result |
|---|---|
| plain shell + `/work/bin/hdmxt_osc52` | pass, marker reached the browser clipboard |
| nvim, first copy | pass |
| nvim, next clipboard use | nvim waited for an OSC 52 read reply |
| herdr (allow_nested enabled for the test, then reverted) | pass |
| nvim inside a herdr pane | pass |
| herdr inside the ttyd shell | needed `[experimental] allow_nested = true` (ttyd inherits HERDR_ENV) |
| `navigator.clipboard.readText()` from the console | NotAllowedError (Firefox needs a gesture) |

Fixes in the test instructions:
* herdr: `[experimental] allow_nested = true` in config.toml, or unset the
  HERDR_* variables for the launch. Pane OSC 52 **is** forwarded to ttyd in
  0.9.5, so the overlay's clipboard works inside herdr and nvim-on-herdr.
* nvim: use a copy-only `g:clipboard` (no-op paste) so it never sends
  `OSC 52;c;?`; the overlay does not answer queries.
* reading from the console is not a valid check in Firefox; paste into the
  address bar instead.

## 2026-12-02 - herdr plugin and push path (local)

`herdr plugin link /work/plugin/herdr-overlay` -> 7 actions.

| check | result |
|---|---|
| herdr action has no `/dev/tty` (rc=2) | confirmed |
| `POST /hdmxt/push` + page long poll delivers `show` | pass |
| `local.hdmxt.cycle` focuses the box | pass |
| `local.hdmxt.toggle` closes it | pass |
| `toggle` re-shows the last box | pass |
| push with an unknown view -> `no browser view attached` | pass |
| `HERDR_ENV=1 overlay svg ...` from a pane shell pushes and renders | pass |

Note: actions run detached, so they broadcast to every live view; tests always
pass an explicit `--view` to avoid touching another tab.

Found by the user: `overlay svg ...` from inside a herdr pane did nothing.
Cause: the pane's `/dev/tty` write succeeds, but herdr's VT consumes the private
OSC; it never reaches ttyd. The CLI now checks `HERDR_ENV=1` and uses
`POST /hdmxt/push` instead (`OVERLAY_TTY=1` forces OSC).

## 2026-12-02 - Named views and alias targeting (local)

| check | result |
|---|---|
| `/?view=phone` records the name on the view | pass |
| `overlay show --view phone ...` reaches that view via push | pass |
| `overlay views` lists the name | pass |
| a wrong alias fails with `no browser view attached` | pass |
| `toggle` hides then re-shows the last box | pass |
| `cycle` focuses the box, second call returns to terminal | pass |

Semantics: `hide` always closes; `toggle` closes if open, otherwise re-shows the
last content. `cycle` only moves focus. Tests 58/58.

## 2026-12-02 - Automatic names and session labels (local)

* Every page gets a stable `dev-xxxx` name from `localStorage`; `?view=phone`
  overrides it and persists. Verified across a reload.
* `overlay identify <session> [--view id|name]` labels all matching live views;
  `overlay show --session <label>` targets them. `overlay views` prints
  id/name/session.
* A name can match several devices; identify and push apply to all matches.
* Fullscreen keeps the focus cue (inset 2px accent) even with the border
  removed.
* 60/60 tests.

## 2026-12-02 - One name: herdr session only

* `?view=` / auto `dev-xxxx` / `identify` removed. Views are addressed solely by
  the registered herdr session.
* `overlay register` (inside herdr) prints the session, labels live views, and
  sets it as active; views reconnect (reload) inherit it.
* Commands resolve the session from `$HERDR_SESSION_NAME`, then `--session`,
  then the active registered session (this is what makes herdr actions work,
  since they have no `HERDR_*` env).
* `--view` no longer exists on commands; the hidden `register --view` is used by
  tests only.
* 60/60 tests.

## 2026-12-02 - hdmxt rename and completion (local)

* Binary is `/work/bin/hdmxt`; `overlay` is gone. Commands: `show-overlay`,
  `file`, `hide-overlay`, `close-overlay`, `toggle-overlay`, `minimize-overlay`,
  `restore-overlay`, `toggle-min-overlay`, `fullscreen-overlay`, `focus-overlay`,
  `cycle-overlay`, `focus-terminal`, `move-overlay`, `register`, `sessions`,
  `windows`, `pick`, `wait`.
* `--session` is global; default is HERDR_SESSION / HERDR_SESSION_NAME / socket
  match / active registered session.
* One content command, `file`, with extension detection (and `--type` for
  stdin).
* Completion: `scripts/hdmxt.bash` queries `hdmxt complete sessions|windows`
  live.
* Two screens with different registered sessions: a command to one does not
  appear in the other (regression test).
* 60/60 tests.

## 2026-12-02 - Session bound to one screen

Symptom: `hdmxt --session right show-overlay` appeared on two screens.
Cause: `register` labelled every live screen; both browsers were clients of the
same ttyd and both carried the label.

Fix: every page gets a persistent hidden screen key (`localStorage`), focus is
reported to overlayd (`POST /hdmxt/focus`), and `register` binds the session to the
last-focused screen only, clearing the same session from other screens. A
session therefore maps to one screen; re-registering from another screen moves
it. Tests: bind A, show (A only), bind B, show (B only); 63/63.
