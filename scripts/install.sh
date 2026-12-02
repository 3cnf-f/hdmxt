#!/usr/bin/env bash
# Install hdmxt: code in /opt/hdmxt, config/state in ~/.hdmxt, ttyd 1.7.7.
#
#   sudo ./scripts/install.sh --ttyd --plugin
#   ./scripts/install.sh --prefix /opt/hdmxt --home ~/.hdmxt
#
# Idempotent. Starts nothing unless --start.
set -euo pipefail

here=$(cd "$(dirname "$0")/.." && pwd)
prefix=${HDMXT_PREFIX:-/opt/hdmxt}
home=${HDMXT_HOME:-$HOME/.hdmxt}
with_ttyd=0
with_plugin=0
do_start=0

while [ $# -gt 0 ]; do
  case $1 in
    --ttyd) with_ttyd=1 ;;
    --plugin) with_plugin=1 ;;
    --start) do_start=1 ;;
    --prefix) prefix=$2; shift ;;
    --home) home=$2; shift ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "install: unknown option $1" >&2; exit 1 ;;
  esac
  shift
done

command -v python3 >/dev/null || { echo "install: python3 is required" >&2; exit 1; }
command -v ss >/dev/null || { echo "install: iproute2 (ss) is required" >&2; exit 1; }

mkdir -p "$prefix" "$home"

tmp="$prefix.new.$$"
rm -rf "$tmp"; mkdir -p "$tmp"
for entry in bin server web scripts plugin docs README.md LICENSE; do
  [ -e "$here/$entry" ] && cp -a "$here/$entry" "$tmp/"
done
rm -rf "$prefix"
mv "$tmp" "$prefix"
chmod +x "$prefix/bin/hdmxt" "$prefix/bin/hdmxt_serve" "$prefix/bin/hdmxt_osc52" \
  "$prefix/scripts/"*.sh

# ttyd 1.7.7, verified
TTYD_SHA=8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55
if [ "$with_ttyd" = 1 ] && ! command -v ttyd >/dev/null; then
  echo "install: fetching ttyd 1.7.7"
  wget -q "https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.x86_64" -O "$prefix/bin/ttyd"
  echo "$TTYD_SHA  $prefix/bin/ttyd" | sha256sum -c - >/dev/null
  chmod +x "$prefix/bin/ttyd"
fi

# env file + guarded .bashrc block
mkdir -p "$home"
cat > "$home/env" <<ENV
export HDMXT_HOME="$home"
export HDMXT_STATE="$home"
export HDMXT_PORT="\${HDMXT_PORT:-11031}"
export HDMXT_TTYD_PORT="\${HDMXT_TTYD_PORT:-11030}"
export HDMXT_URL="\${HDMXT_URL:-http://127.0.0.1:11031}"
case ":\$PATH:" in *":$prefix/bin:"*) ;; *) export PATH="$prefix/bin:\$PATH" ;; esac
ENV
bashrc="$HOME/.bashrc"
touch "$bashrc"
if ! grep -q '# >>> hdmxt >>>' "$bashrc"; then
  cat >> "$bashrc" <<BRC

# >>> hdmxt >>>
[ -f "$home/env" ] && . "$home/env"
# <<< hdmxt <<<
BRC
fi

if [ "$with_plugin" = 1 ] && command -v herdr >/dev/null; then
  herdr plugin link "$prefix/plugin/herdr-overlay" >/dev/null 2>&1 || true
fi

( cd "$prefix" && PATH="$prefix/bin:$PATH" HDMXT_STATE="$home" ./scripts/build_page.sh )

if [ "$do_start" = 1 ]; then
  HDMXT_HOME="$home" HDMXT_STATE="$home" "$prefix/bin/hdmxt_serve" &
fi

cat <<EOF
installed:
  code    $prefix
  state   $home (token, session, events, logs)
  env     $home/env (sourced from ~/.bashrc)
  ttyd    $(command -v ttyd || echo "not found; re-run with --ttyd")
  plugin  $([ "$with_plugin" = 1 ] && echo linked || echo "not linked (--plugin)")

start:
  $prefix/bin/hdmxt_serve
  # or: podman exec -d <ctr> $prefix/bin/hdmxt_serve

register:
  hdmxt register

EOF
