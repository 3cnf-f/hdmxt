# Clipboard test (OSC 52)

Verifies that copy reaches the **browser** clipboard through ttyd from four
places: the plain shell, herdr, nvim, and nvim inside herdr.

## Reader probe

Paste into the browser console on the overlay page. It only reads and prints;
it does not overwrite the clipboard.

```js
// PROBE clip
(async () => {
  let text = null, err = null;
  try { text = await navigator.clipboard.readText(); } catch (e) { err = String(e); }
  const out = { probe: "clip", text, len: text ? text.length : 0, err,
                secure: window.isSecureContext, ready: !!window.__OV_TERM_READY };
  console.log("PROBE clip: " + JSON.stringify(out));
  return out;
})()
```

Firefox refuses `navigator.clipboard.readText()` without a user gesture
(`NotAllowedError`), and the console does not provide one. That only affects
reading. The fallback proof is a paste: focus the browser address bar
(`Ctrl+L`), paste (`Ctrl+V`), read the marker, then `Escape`. Do not press
Enter. Do not treat a read error as a failed copy.

## 1. Plain shell (baseline)

```sh
printf 'CLI-MARK-1' | /work/bin/hdmxt_osc52
```

Probe: `text: "CLI-MARK-1"`. If this fails, stop — the page is stale or
clipboard access is blocked; nothing below can work.

## 2. herdr pane

The ttyd shell inherits `HERDR_ENV=1` etc. from the harness, so herdr refuses to
start inside it ("nested herdr is disabled by default"). Enable nesting for the
test in `~/.config/herdr/config.toml`:

```toml
[experimental]
allow_nested = true
```

then `herdr server reload-config` (or restart herdr). Alternatively launch it
with the inherited variables removed:

```sh
env -u HERDR_ENV -u HERDR_SOCKET_PATH -u HERDR_PANE_ID -u HERDR_TAB_ID \
    -u HERDR_WORKSPACE_ID -u HERDR_CLIENT_SOCKET_PATH -u HERDR_BIN_PATH herdr
```

Open herdr in the ttyd shell, use any pane, and run the same helper:

```sh
printf 'HERDR-MARK-1' | /work/bin/hdmxt_osc52
```

Probe: `text: "HERDR-MARK-1"`.

Result on herdr 0.9.5: this **works** — pane OSC 52 reaches the browser. herdr's
VT captures the write, and its client emits it onward to ttyd. If it ever
stops working, check the nested launch first (`allow_nested`), then whether
herdr changed its clipboard forwarding.

## 3. nvim (plain ttyd shell)

`g:clipboard = 'osc52'` works for copying, but its paste side **queries** the
terminal (`OSC 52;c;?`). This overlay only implements writes, so the next
clipboard use waits 1 s and prints "Waiting for OSC 52 response…". Use a
copy-only provider instead:

```vim
:lua local osc = require('vim.ui.clipboard.osc52')
:lua vim.g.clipboard = {
      name = 'osc52-copy',
      copy = { ['+'] = osc.copy('+'), ['*'] = osc.copy('*') },
      paste = { ['+'] = function() return { lines = {}, regtype = 'v' } end,
                ['*'] = function() return { lines = {}, regtype = 'v' } end },
    }
:let @+ = 'NVIM-MARK-1'
```

Probe: `text: "NVIM-MARK-1"`. `"+yy` behaves the same. `"+p` now returns empty
immediately instead of hanging.

## 4. nvim inside a herdr pane

Same copy-only provider as step 3, in an nvim running inside herdr:

```vim
:lua local osc = require('vim.ui.clipboard.osc52')
:lua vim.g.clipboard = {
      name = 'osc52-copy',
      copy = { ['+'] = osc.copy('+'), ['*'] = osc.copy('*') },
      paste = { ['+'] = function() return { lines = {}, regtype = 'v' } end,
                ['*'] = function() return { lines = {}, regtype = 'v' } end },
    }
:let @+ = 'NVIM-HERDR-MARK-1'
```

Probe: `text: "NVIM-HERDR-MARK-1"`.

Result on herdr 0.9.5: **works**, same path as step 2.

## 5. herdr's own copy (optional, different path)

Select a line in a herdr pane and use herdr's copy action (`copy_mode`, or
`copy_on_select` if enabled in `config.toml`). This goes through herdr's
client, not through pane OSC 52, so it may work even when step 2 fails.

Probe and compare with the line you selected.

## Reading the results

| symptom | cause |
|---|---|
| marker present | OSC 52 reached the page and the browser accepted the write |
| old value, no toast | sequence did not reach the page: herdr swallowed it, or the page is stale |
| "clipboard blocked" toast | page reached, browser refused (no user activation); click the toast |
| `readText` error only | write may still have worked; verify by pasting into the address bar |
| nvim hangs 1–10 s on `"+p` | expected: the overlay does not answer OSC 52 queries |

Log each run in `docs/verification.md` with the environment (plain, herdr,
nvim, nvim-on-herdr) and the marker.
