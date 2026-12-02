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

```sh
sudo ./scripts/install.sh --ttyd --plugin
```

That installs code to `/opt/hdmxt`, creates `~/.hdmxt/env` (token, session,
logs, events), adds a guarded block to `~/.bashrc`, links the herdr plugin, and
builds the page from the installed ttyd.

Start it (ttyd on 127.0.0.1:11030, hdmxtd on 0.0.0.0:11031):

```sh
/opt/hdmxt/bin/hdmxt_serve
# or, detached:
podman exec -d <container> /opt/hdmxt/bin/hdmxt_serve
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
