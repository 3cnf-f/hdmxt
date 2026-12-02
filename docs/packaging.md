# Packaging

## Install is a clone

The clone **is** the installation:

```sh
git clone https://github.com/3cnf-f/hdmxt.git ~/.hdmxt
~/.hdmxt/scripts/install.sh --deps --plugin
~/.hdmxt/bin/hdmxt_serve
```

- Scripts stay in `~/.hdmxt/scripts`.
- State (token, session, events, logs, pids) lives in `~/.hdmxt` beside the
  code and is gitignored.
- `install.sh` copies `hdmxt`, `hdmxt_serve`, `hdmxt_osc52` into
  `/opt/hdmxt/bin` (no symlinks), writes `~/.hdmxt/env`, adds a guarded block
  to `~/.bashrc`, links the herdr plugin, installs ttyd 1.7.7 and trzsz 1.2.0
  from pinned checksums, and rebuilds the page against the installed ttyd.
- Update with `git -C ~/.hdmxt pull` and re-run the script.

There is no package and no copy to `/opt`; a checkout elsewhere works too, but
then `HDMXT_HOME` must point at it.

## What is source, what is generated

Tracked: `bin/`, `server/`, `web/hdmxt/`, `scripts/`, `plugin/`, `tests/`,
`docs/`, `README.md`, `LICENSE`, `.gitignore`.

Not tracked: `web/vendor/` (ttyd's page), `web/index.html` (built page),
`shots/`, `__pycache__/`, venvs, and every runtime file (`token`, `session`,
`events.*`, `*.log`, `*.pid`, `env`). A fresh clone must run `install.sh` (or
`scripts/build_page.sh`) before serving.

Never commit the ttyd binary. `install.sh --deps` fetches 1.7.7 on demand. The
page build is version-sensitive; pairing it with a different ttyd is what
`scripts/build_page.sh` prevents.

## Why there is no ttyd patch

The overlay, OSC 52 and the session binding are page-side (`web/hdmxt/*`) plus
`server/hdmxtd.py`. Upgrading ttyd only means re-running `build_page.sh`.

## Ports and state

- `hdmxt_serve` starts ttyd on `127.0.0.1:11030` and `hdmxtd` on
  `0.0.0.0:11031`, or `--no-ttyd` to use an existing ttyd on 11030.
- The tunnel or host publication points at **11031**; ttyd stays private.
- State: `$HDMXT_STATE` (default the clone, `~/.hdmxt`), token mode 0600.

## Testing in other containers

- Browser tests (`tests/`) need a Playwright endpoint and a pinned client:
  `HDMXT_VENV=... HDMXT_TEST_HOST=... HDMXT_TEST_PORT=... ./scripts/test.sh`.
- For a container without a browser, start the stack and check
  `curl http://127.0.0.1:11031/hdmxt/health` plus the page marker; that covers
  the server and page build.

## Containerfile

```dockerfile
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 curl ca-certificates git wget iproute2 bash \
    && rm -rf /var/lib/apt/lists/*
COPY . /root/.hdmxt
RUN /root/.hdmxt/scripts/install.sh --deps --no-bashrc
EXPOSE 11031
CMD ["/opt/hdmxt/bin/hdmxt_serve"]
```

Publish 11031 on the host and point the tunnel at it. Do not bake the token or
session into the image; they belong to the runtime state dir.

## Versioning

`0.1.x` for behavior, `0.2` when the CLI or wire protocol changes. The wire is
versioned by `v: 1` and the `hdmxt1` OSC prefix.
