# Controls

`hdmxt` (herdr misc terminal) controls the web overlay. One name identifies a
target: the **herdr session**. Inside a session there can be several named
**windows** (the visible boxes).

## Register a session

From a herdr pane:

```sh
hdmxt register            # prints the session name, e.g. xt_mx_phone
```

The name comes from `HERDR_SESSION`, then `HERDR_SESSION_NAME`, then the
`HERDR_SOCKET_PATH` match in `herdr session list --json`.

Every browser login gets a hidden, persistent **screen** key in `localStorage`.
`register` binds the session to the screen you last interacted with; only that
screen receives the overlay. Registering again from another screen moves the
binding, and the old screen is cleared. Bindings and screens with no live
connection are pruned after ten minutes. Two tabs on the same device share a
screen key and mirror each other.

Without a registered session every command refuses:

```
hdmxt: no herdr session; run `hdmxt register` inside herdr
```

## Commands

`--session` is global and before the command; without it the current/registered
session is used.

```sh
hdmxt --session xt_mx_phone show-overlay 'hello'
hdmxt show-overlay --window notes 'text'
hdmxt file ~/report.html          # html, svg, png, jpg, gif, webp, avif, txt
hdmxt file - --type svg < logo.svg
hdmxt hide-overlay / close-overlay / toggle-overlay
hdmxt minimize-overlay / restore-overlay / toggle-min-overlay
hdmxt fullscreen-overlay [on|off]
hdmxt focus-overlay / cycle-overlay / focus-terminal
hdmxt move-overlay left|right|up|down [--px N]
hdmxt windows                     # named windows in this session
hdmxt sessions                    # registered sessions
printf 'one\ntwo\n' | hdmxt pick
hdmxt wait --req R
```

`file` detects the type from the extension; there are no per-type commands.
Content is uploaded to overlayd and referenced by id, so nothing large travels
through the PTY.

## Keys (page)

| input | effect |
|---|---|
| `Ctrl+Shift+O` | cycle keyboard focus: terminal → each window → terminal |
| `Tab` (window focused) | back to the terminal |
| `q`, `Escape`, `Delete` | close the focused window |
| `m` | collapse to the bottom bar / restore |
| `e` | restore to a normal window |
| `f` | fullscreen (hides the terminal) / back |
| `Alt` + arrows | move 24 px |
| `Alt+Shift` + arrows | resize 24 px |

Focus is visible: accent border (inset in fullscreen), brighter header, `▸ name`.

## Mouse

| target | effect |
|---|---|
| header drag | move |
| bottom-right corner | resize |
| `–` `▢` `⛶` `×` | minimize, expand, fullscreen, close |

## herdr

The local plugin (`/work/plugin/herdr-overlay`) exposes actions for the same
operations. herdr actions have no tty and no `HERDR_*` env, so they use the
registered session and the HTTP push path. See `docs/herdr.md`.

## Completion

```sh
source scripts/hdmxt.bash   # install.sh puts it in bash-completion
```

Completes commands, `--session` names (live), and window names per session.

## Events

Closing a window posts a `close` event with `--req`. `pick` returns the chosen
line on stdout.

## Memory

* Uploaded files: 8 MB per item, 32 MB total (oldest evicted), one hour TTL,
  memory only.
* Closed screens are pruned after 10 minutes with their 256 KB stream buffer.
* Reported window state expires after one hour; `events.jsonl` rotates at 5 MB.
* Closing a window removes its element.

## Known limits

* One ttyd shows one herdr session. Two sessions side by side need two
  ttyd+overlayd front doors; per-front-door targeting is not wired yet.
* Screens sharing a session mirror each other: one command, one box per screen.
* Keys inside an iframe belong to the page. Click the header or `Ctrl+Shift+O`
  first.
* Fullscreen hides the terminal; exit with `Escape`, `q`, `×`, or another
  session's command.
