#!/usr/bin/env bash
# Stop whatever scripts/start.sh started. Only touches our own pid files, and
# only kills a pid whose command line still matches, so a recycled pid cannot
# take something else down.
set -uo pipefail

state=${HDMXT_STATE:-$HOME/.hdmxt}

stop_one() {
  local name=$1 file="$state/$1.pid" want=$2 pid
  [ -f "$file" ] || return 0
  pid=$(cat "$file" 2>/dev/null || true)
  [ -n "${pid:-}" ] || { rm -f "$file"; return 0; }
  if [ -r "/proc/$pid/cmdline" ] && tr '\0' ' ' <"/proc/$pid/cmdline" | grep -q -- "$want"; then
    kill "$pid" 2>/dev/null || true
    for _ in $(seq 20); do
      [ -d "/proc/$pid" ] || break
      sleep 0.1
    done
    [ -d "/proc/$pid" ] && kill -9 "$pid" 2>/dev/null || true
    echo "stopped $name ($pid)"
  else
    echo "skipped $name: pid $pid is not ours"
  fi
  rm -f "$file"
}

stop_one hdmxtd hdmxtd.py
stop_one ttyd ttyd

ss -ltn | grep -E ':(11031|11032) ' && echo "warning: ports still listening" >&2 || true
exit 0
