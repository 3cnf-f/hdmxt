# hdmxt

A floating web overlay over a [ttyd](https://github.com/tsl0922/ttyd) terminal,
controlled by herdr sessions. Show HTML, SVG, images or plain text next to the
terminal; target another device by naming its herdr session; copy from the
terminal with OSC 52.

```
herdr pane  ->  hdmxt ...  ->  hdmxtd (front door)  ->  browser overlay
```

## Requirements

- Debian (or similar) with `python3`, `wget`, `curl`, `ss` (iproute2)
- ttyd 1.7.7 (installed by `--ttyd`, checksum pinned)
- herdr for session registration and plugin actions (optional for direct use of
  `hdmxt --session ...`)

## Install

The clone **is** the installation. Clone into `~/.hdmxt` and run its installer:

```sh
git clone https://github.com/3cnf-f/hdmxt.git ~/.hdmxt
~/.hdmxt/scripts/install.sh --deps --plugin
```

That installs ttyd 1.7.7 and trzsz 1.2.0 (checksum pinned) if missing, copies
`hdmxt`, `hdmxt_serve` and `hdmxt_osc52` into `/opt/hdmxt/bin` (no symlinks),
writes `~/.hdmxt/env`, adds a guarded block to `~/.bashrc`, links the herdr
plugin, and builds the page from the installed ttyd.

Scripts stay in `~/.hdmxt/scripts`; token, session, events and logs live in
`~/.hdmxt` beside them and are gitignored. Update with:

```sh
git -C ~/.hdmxt pull && ~/.hdmxt/scripts/install.sh
```

Start it (ttyd on 127.0.0.1:11030, hdmxtd on 0.0.0.0:11031):

```sh
/opt/hdmxt/bin/hdmxt_serve
# or detached from the host:
podman exec -d <container> /root/.hdmxt/bin/hdmxt_serve
```

Your tunnel or published port must point at **11031**. ttyd stays private.

## Use

From a herdr pane:

```sh
hdmxt register                       # prints the session, binds the screen
hdmxt file ~/report.html             # html/svg/png/jpg/gif/webp/avif/txt
hdmxt show-overlay 'hello'
hdmxt minimize-overlay / restore-overlay / fullscreen-overlay
hdmxt focus-overlay / cycle-overlay / focus-terminal
hdmxt windows / hdmxt sessions
printf 'one\ntwo\n' | hdmxt pick
```

`--session <name>` targets another registered session. See `hdmxt --help`,
`docs/controls.md`, `docs/herdr.md` and `docs/protocol.md`.

Copy from the terminal with OSC 52:

```sh
printf 'hello' | hdmxt_osc52
```

## Layout

```
bin/hdmxt              CLI
bin/hdmxt_serve        start ttyd + front door
bin/hdmxt_osc52        OSC 52 copy helper
server/hdmxtd.py       page, /ws reverse proxy, /hdmxt/* control
web/hdmxt/             overlay JS/CSS, inlined into the page at build time
scripts/               build, start, stop, test, install
plugin/hdmxt/          herdr plugin (actions call hdmxt)
tests/                 HTTP + Playwright tests
docs/                  protocol, controls, herdr, packaging, decisions
```

## Tests

The browser tests need a Playwright endpoint and a venv pinned to its version:

```sh
HDMXT_TEST_PORT=11033 HDMXT_STATE=~/.hdmxt-dev HDMXT_URL=http://127.0.0.1:11033 \
  ./scripts/test.sh
```

See `docs/packaging.md` for ports, state, and running in other containers.

## License

MIT. See `LICENSE`.
