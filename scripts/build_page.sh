#!/usr/bin/env bash
# Build web/index.html from the ttyd binary's own bundled frontend.
#
# ttyd 1.7 serves its whole UI (preact + xterm.js) as one self-contained HTML
# file. We take that file verbatim and add one inline block in <head>. No node,
# no bundler, no fork: upgrading ttyd means re-running this script.
#
# Our code is inlined rather than linked from /hdmxt/* so the page still boots if a
# tunnel rule misroutes those paths. The source files stay separate on disk.
#
# Usage: scripts/build_page.sh [ttyd-binary]
set -euo pipefail

here=$(cd "$(dirname "$0")/.." && pwd)
ttyd_bin=${1:-ttyd}
tmp_port=11039
src="$here/web/vendor/ttyd-index.html"
out="$here/web/index.html"

command -v "$ttyd_bin" >/dev/null || { echo "build_page: $ttyd_bin not found" >&2; exit 1; }
if ss -ltn | grep -q ":$tmp_port "; then
  echo "build_page: port $tmp_port busy" >&2
  exit 1
fi

mkdir -p "$(dirname "$src")"
"$ttyd_bin" -p "$tmp_port" -i 127.0.0.1 -W -o /bin/sh >/dev/null 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT

for _ in $(seq 50); do
  curl -sf "http://127.0.0.1:$tmp_port/" -o "$src" && break
  sleep 0.1
done
[ -s "$src" ] || { echo "build_page: could not fetch ttyd index" >&2; exit 1; }

python3 "$here/scripts/inline_page.py" "$src" "$out" "$here/web/hdmxt"
