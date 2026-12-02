# overlay protocol (v0.1 draft)

Status: CP1 and CP2 implemented. Show/hide/fullscreen work through the OSC
channel; content and events are partly wired.

## Roles

```
shell / nvim / herdr ──OSC over PTY──▶ xterm.js in the page
        │                                   │
        └──HTTP (token)──▶ overlayd ◀──HTTP──┘
                             │
                             └──Unix socket──▶ hdmxt pick / wait
```

* **Shell → page** rides the PTY as a private OSC sequence, so it is ordered
  with terminal output and needs no extra connection from the page.
* **Page → shell** never types into the PTY. The page POSTs to overlayd, which
  fans out to a Unix socket the CLI is already waiting on.
* **Content** is fetched by the page from overlayd on the same origin. Only ids
  travel through the PTY; large payloads never do.

## View model

One browser page = one **view**. `web/hdmxt/hdmxt_boot.js` generates the id before ttyd's
bundle runs and appends `?ov=<id>` to the ttyd WebSocket URL; overlayd records
it in `/hdmxt/views`.

Consequences, because ttyd multiplexes one PTY to every attached client:

* an OSC written by the shell is seen by **every** view of that ttyd instance;
* `view: "self"` therefore means "all views of the ttyd that emitted this";
* `view: "<id>"` targets exactly one view (used by `overlay --view`);
* a shell that is not attached to a browser (SSH, local herdr client) has no
  view. Overlay commands there must fail with a clear message rather than
  silently doing nothing.

This is the hook for the herdr/nvim "targets" model: the target is a *view*,
not a herdr pane. Mapping herdr panes to views is an open question (see below).

## OSC sequence

```
ESC ] 7777 ; ov1 ; <token> ; <base64url(json)> BEL
```

* **7777** is private on purpose. ttyd's own frontend claims 1337 (iTerm2
  images/sixel), and xterm claims 0/1/2 (title), 4/10/11 (colors), 8
  (hyperlinks), 52 (clipboard), 133 (shell integration). `cat` of a random file
  cannot guess the token, so it cannot trigger anything.
* **base64url(json)** keeps the payload free of `;`, BEL and control bytes.
  The token is ASCII. Total payload stays under ~2 KB: commands and ids only.
* Unknown `ovN` prefixes and unknown commands are ignored; the page may emit an
  `error` event, never throw into the terminal.

JSON fields:

| field | meaning |
|---|---|
| `cmd` | `show`, `hide`, `fullscreen`, `content`, `pick`, `close` |
| `req` | request id, echoed in events (one per CLI invocation) |
| `session` | the only target: a registered herdr session name |
| `name` | target window name (default: focused, else last) |
| `src` | content id from `POST /hdmxt/content` |
| `opts` | command-specific: `{fullscreen: bool, title: str, mode: "html"|"svg"|"url"}` |

## HTTP routes (overlayd)

All are same-origin with the page.

| route | auth | purpose |
|---|---|---|
| `GET /` | - | patched ttyd page |
| `GET /hdmxt/config` | same-origin | `{token, base}` for the page |
| `GET /hdmxt/health` | - | liveness + view count |
| `GET /hdmxt/views` | - | view registry |
| `POST /hdmxt/content` | token | store html/svg/url, return `{id}` |
| `GET /hdmxt/content/<id>` | - | content for the iframe |
| `POST /hdmxt/event` | token | page → shell event |
| `POST /hdmxt/state` | token | page reports its boxes |
| `GET /hdmxt/windows` | - | boxes per view, for `hdmxt windows` |
| `POST /hdmxt/push` | token | queue a command for one or all live views |
| `POST /hdmxt/register` | token | register the session; labels live views and persists |
| `GET /hdmxt/registered` | - | active session (for callers without HERDR_ENV) |
| `GET /hdmxt/next` | token | long poll (25 s) for the next pushed command |
| `GET /hdmxt/debug/stream` | - | last KB of the proxied WS stream (tests only) |

`/hdmxt/debug/stream` contains ttyd's framed WebSocket bytes, not clean text. Use
it for byte-level checks, not for reading the screen.

Content is held in memory: 8 MB per item, 32 MB total, one hour TTL, gone on
restart. `POST` needs the token; `GET /hdmxt/content/<id>` does not, because the
iframe fetches it same-origin. Ids are 16 random bytes, and the whole app is
behind Access, so that is the trust boundary.

## Commands (implemented)

| cmd | effect | notes |
|---|---|---|
| `show` | open the overlay | `opts.text` or `opts.html` (sandboxed iframe); non-modal, focus stays in the terminal |
| `hide` | close it | restores the terminal and focus |
| `fullscreen` | hide the terminal, dialog fills the viewport | `opts.on`; focus moves to the dialog, Escape / × / `hide` restores |
| `content` | show uploaded content | `src` = id from `POST /hdmxt/content`; `opts.kind` = `html` (sandboxed iframe) or `svg`/`image` (`<img>`) |
| `minimize` / `restore` | collapse to the bottom bar / back to a window | |
| `focus` / `terminal` | move keyboard focus | |
| `move` | nudge the window | `opts.dx`, `opts.dy` in pixels |
| `pick` | list from content JSON | `src`; clicking posts a `pick` event and closes |
| `toggle` | hide the focused box or re-show the last one | |
| `cycle` | terminal → each box → terminal | |
| `toggle-min` | collapse / restore | |

Closing by Escape, × or `hide` posts a `close` event with the request id.
The dialog is non-modal on purpose: an overlay must not swallow terminal keys.
While fullscreen the terminal is hidden, so exit is Escape, the × button, or a
command from another pane — not typing into the hidden shell.

## Events

```json
{"view":"<id>","box":"<name>","req":"<id>","type":"click|close|pick|error","data":{}}
```

overlayd appends each event to `/root/.hdmxt/events.jsonl` and writes one line
to `/root/.hdmxt/events.sock`. `hdmxt pick` opens the socket, sends its
`req`, waits for a matching event with a timeout, prints the choice on stdout
and exits. Closing the overlay with Escape sends `close` with `data.reason`.

## Security model

* Token: 32 random bytes, `/root/.hdmxt/token`, mode 0600. overlayd injects
  it as `<meta name="hdmxt-token">` when it serves `/`, so the page has it
  synchronously; `/hdmxt/config` still exists for diagnostics. Required on the OSC
  payload and on every POST.
* Accepted leak: the token travels through the PTY, so it is in the scrollback
  after an overlay command. That is fine against `cat` of untrusted files; it is
  not protection against something already reading the screen.
* Content is rendered in a sandboxed iframe (`sandbox="allow-scripts"`, no
  `allow-same-origin`) unless the caller explicitly opts into trusted content.
  No `eval`, no `innerHTML` of untrusted data in the main page.
* `Cf-Access-Jwt-Assertion` can be checked in overlayd (single front door) once
  the real path is measured; it is not enabled yet.

## Open questions

1. **herdr pane ↔ view**: a herdr pane is inside one PTY, so several panes share
   one view. Should `overlay --pane w2:p1` exist at all, or is view-level
   targeting enough? If panes matter, the overlay must be able to show content
   per pane, which means the page needs pane geometry from herdr.
2. **Multiple views on one PTY**: show in all (current `self`), the most recent,
   or the one that has focus? A `--view` flag covers explicit targeting; the
   default needs a decision.
3. **Non-browser sessions**: should `hdmxt show-overlay` from an SSH/local herdr
   session fail, queue, or no-op? Current plan: fail with "no browser view
   attached".
4. **Restrict to herdr?** The user suggested limiting to herdr sessions first.
   That would make targets testable (`herdr pane list` already gives ids), but
   adds a dependency for plain bash use.
5. **Access JWT**: which header name and audience to check, and whether the
   tunnel forwards it on `/ws` upgrades too.
