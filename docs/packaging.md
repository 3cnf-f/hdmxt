# Packaging

## Recommendation: a repo now, not a package

The surface is stable enough: one CLI (`hdmxt`), one session target, one content
command, a page built from ttyd's own bundle. Packaging now keeps the OSC 52
handler, the session/screen binding and the herdr plugin from drifting between
containers. It is not too early; it is too early to publish to PyPI or build an
apt package.

What to do:

1. `git init`, commit the tree (generated files excluded, see `.gitignore`).
2. Tag `0.1.0`.
3. Install in another container with a checkout, not a package:

```sh
git clone <repo> /opt/hdmxt
/opt/hdmxt/scripts/install.sh --ttyd --plugin
export HDMXT_STATE="$HOME/.local/state/hdmxt"
/opt/hdmxt/scripts/start.sh
```

`install.sh` copies the tree to `$PREFIX/lib/hdmxt`, links `hdmxt`/`osc52` into
`$PREFIX/bin`, installs bash completion, optionally fetches ttyd 1.7.7 and links
the herdr plugin, then rebuilds the page against the installed ttyd.

## What is source, what is generated

Tracked: `bin/`, `server/`, `web/hdmxt/`, `scripts/`, `plugin/`, `tests/`,
`docs/`, `README.md`, `AGENTS.md`.

Not tracked (already in `.gitignore`): `web/vendor/` (ttyd's page),
`web/index.html` (built), `shots/`, `__pycache__`, and anything in the state dir
(`token`, `session`, `events.jsonl`).

Never commit the ttyd binary. `install.sh --ttyd` fetches 1.7.7 on demand. The
page build is version-sensitive: pairing a new ttyd with an old `web/index.html`
is what `scripts/build_page.sh` exists to prevent.

## Why there is no ttyd patch

OSC 52, the overlay and the session binding are **page-side** (`web/hdmxt/*`) plus
`overlayd`. Upgrading ttyd only means re-running `build_page.sh`. That is the
whole reason the project does not fork ttyd.

## State and ports

- State: `$HDMXT_STATE` (default `/root/.hdmxt` in this container; the
  installer uses `$HOME/.local/state/hdmxt`). Contains the token (0600), the
  registered session, and the event log.
- Ports: `11031` public, ttyd private on `127.0.0.1:11032`.
- The tunnel must map a hostname root to 11031; `/ws` and `/hdmxt/*` are not
  separate routes.

## Testing in other containers

Split the tests:

- `scripts/smoke.sh` (to add): start, `curl /hdmxt/health`, check the page has the
  inline block, upload content. No browser needed.
- `scripts/test.sh`: the full 60+ browser tests. Needs a Playwright endpoint
  (`PW_WS_ENDPOINT`) and the venv with the pinned client. Not every Debian
  container has that; run browser tests in the harness container only.

## Optional Containerfile

If you want a throwaway test image:

```dockerfile
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 curl ca-certificates git wget bash \
    && rm -rf /var/lib/apt/lists/*
COPY . /opt/hdmxt
RUN /opt/hdmxt/scripts/install.sh --ttyd
ENV HDMXT_STATE=/root/.local/state/hdmxt
EXPOSE 11031
CMD ["/opt/hdmxt/scripts/start.sh"]
```

Publish `11031` on the host and point the tunnel at it. Do not bake a token or
session into the image; they belong to the state dir at runtime.

## Versioning

Bump `0.1.x` for behavior, `0.2` when the CLI or wire protocol changes. The wire
protocol is versioned by `v: 1` and the `ov1` OSC prefix; the CLI no longer
speaks OSC for control, but the prefix stays for compatibility with the page.
