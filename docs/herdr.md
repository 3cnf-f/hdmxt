# herdr integration

The overlay is controlled from herdr by a local plugin whose actions are thin
wrappers around `/opt/hdmxt/bin/hdmxt`. Nothing about rendering lives in herdr.

```
herdr prefix+m  ->  local.hdmxt.toggle-min  ->  /opt/hdmxt/bin/hdmxt toggle-min-overlay
                                                   |
                          (no tty in herdr action) └─ POST /hdmxt/push
                                                         |
                                          page long-polls /hdmxt/next
```

## Why the push path exists

herdr plugin actions run as background commands with **no controlling
terminal**: `> /dev/tty` fails. The CLI therefore falls back to
`POST /hdmxt/push`, overlayd queues the command for the live view, and the page
picks it up from its long poll (`GET /hdmxt/next`). From a normal shell the CLI
still uses the OSC fast path.

Consequence: actions do not know a view id, so they broadcast to every live
browser view. With one tab that is exactly what you want; with several tabs,
all of them react.

## Sessions, not screens

There is one name: the herdr session. Register it from a pane:

```sh
hdmxt register                       # prints e.g. xt_mx_phone
```

Registration labels all screens (one ttyd = one shell) and is remembered across
page reloads. Then every command targets that session:

```sh
hdmxt file ~/shot.png
hdmxt --session xt_mx_phone show-overlay 'text'
```

The plugin actions work after a session is registered: they have no `HERDR_*`
environment, so the CLI falls back to the active registered session. Switching
herdr sessions inside the same ttyd requires `hdmxt register` again.

## No window keybindings

Window control deliberately stays out of `config.toml`: the plugin actions are
the programmatic surface, and `Ctrl+Shift+O` inside the page is the human one.
Bind `prefix+...` keys only if you want them; they are not required and they
duplicate what the page already does.

## Actions

| action | effect |
|---|---|
| `local.hdmxt.toggle` | hide the focused window, or bring back the last one |
| `local.hdmxt.cycle` | terminal → each box → terminal |
| `local.hdmxt.toggle-min` | collapse to the bottom bar / restore |
| `local.hdmxt.fullscreen` | toggle fullscreen |
| `local.hdmxt.focus` / `.terminal` | move keyboard focus |
| `local.hdmxt.hide` | close the focused box |

## Limits

* No tty in actions means no OSC path and no per-view targeting; broadcast only.
* Actions cannot take arguments, so "show this file" belongs in nvim/herdr
  link handlers, not in these bindings.
* If no browser page is attached the CLI exits with `no browser view attached`;
  the action log records it.
