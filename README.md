# terminal overlay layer

A floating overlay over a ttyd/xterm.js terminal, driven by `hdmxt`, so
bash, nvim and herdr can show and control web content without leaving the
terminal. Personal use, behind Cloudflare Access.

Read `AGENTS.md` for the ground rules, `docs/protocol.md` for the wire format,
`docs/decisions.md` for why the pieces are shaped this way.

## Layout

```
web/index.html        generated: ttyd's page + three injected tags
web/vendor/           the unmodified ttyd page we extracted
web/hdmxt/               our code (hdmxt_boot.js, hdmxt.js, hdmxt.css)
server/hdmxtd.py    single front door: page, /ws proxy, /hdmxt/* control
scripts/build_page.sh fetch ttyd's page and inject our tags
scripts/start.sh      private ttyd :11032 + overlayd :11031
scripts/stop.sh       stop only what start.sh started
scripts/test.sh       run tests with the pinned Playwright client
tests/                HTTP + browser tests
docs/                 protocol, decisions, verification log
shots/                test artifacts (screenshots, reports)
```

## Install

```sh
./scripts/install.sh --ttyd --plugin     # code, ttyd if missing, herdr plugin
export HDMXT_STATE="$HOME/.local/state/hdmxt"
./scripts/start.sh
hdmxt register
```

The installer copies the tree to `$PREFIX/lib/hdmxt` (default `~/.local`),
links `hdmxt`/`osc52` into `$PREFIX/bin`, installs bash completion, and rebuilds
the page against the installed ttyd. Nothing is started unless `--start`.
Details and the Containerfile sketch: `docs/packaging.md`.

## Quickstart

```sh
./scripts/build_page.sh     # only after a ttyd upgrade
./scripts/start.sh
./scripts/test.sh
# open http://<host>:11031/   (or the Cloudflare hostname mapped to 11031)
./scripts/stop.sh
```

Logs and pids: `/root/.hdmxt/`. Token: `/root/.hdmxt/token` (0600).

Ports: 11031 is the published one; ttyd listens on 127.0.0.1:11032 only.
The page must be served at the root of a hostname: ttyd's WebSocket is `/ws` and
our assets are `/hdmxt/*`, so a path-prefixed tunnel route would break both.

## Status

* **CP1 done (local and through Cloudflare):** ttyd's own bundle, our code
  inlined, private OSC (7777) received, views registered.
* **CP2 done (local + Cloudflare):** `hdmxt show-overlay/hide-overlay/fullscreen-overlay` through the
  OSC channel, non-modal overlay, close button, focus rules, token checks.
* **Content done (local):** `hdmxt file <path>` uploads to
  overlayd and renders same-origin; HTML in a sandboxed iframe, images/SVG as
  `<img>`. 29 tests.
* **Window controls (local):** named boxes, collapse to a bottom bar, restore,
  fullscreen, move/resize by mouse or keys, focus cycling with a visual cue,
  close. 43 tests.
* **Events (local):** close events reach a waiter; `hdmxt pick` returns the
  chosen line; `hdmxt windows` lists live boxes.
* **herdr (local):** local plugin actions, session registration, and an HTTP
  push path for callers without a tty. 60 tests.
* **Next:** events back to the caller, then the picker bridge.

## Notes for the next session

* ttyd exposes `window.term`; use its buffer API, not DOM text (WebGL renderer).
* ttyd multiplexes one PTY to all its clients, so an OSC is seen by every view
  of that instance. `docs/protocol.md` describes how `view` targeting works.
* Test client must match the Playwright server: `playwright==1.49.1` in
  `/root/.venvs/overlay`. No node, no npm.
