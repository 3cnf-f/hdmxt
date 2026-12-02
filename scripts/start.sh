#!/usr/bin/env bash
# Start a dev stack: ttyd on HDMXT_TTYD_PORT (default 11030), hdmxtd on HDMXT_PORT (11031).
# Stop with scripts/stop.sh. Logs and pids live in /root/.hdmxt.
set -euo pipefail

here=$(cd "$(dirname "$0")/.." && pwd)
state=${HDMXT_STATE:-/root/.hdmxt}
ttyd_port=${HDMXT_TTYD_PORT:-11030}
pub_port=${HDMXT_PORT:-11031}

mkdir -p "$state"
[ -f "$here/web/index.html" ] || "$here/scripts/build_page.sh"

if ss -ltn | grep -q ":$pub_port "; then
  echo "start: $pub_port already in use; run scripts/stop.sh first" >&2
  exit 1
fi

# Same shell and client options as the user's own ttyd, so the prototype is a
# fair comparison. ttyd is private: only hdmxtd talks to it.
nohup ttyd -p "$ttyd_port" -i 127.0.0.1 -W \
  -t enableTrzsz=true -t enableSixel=true -t enableZmodem=true \
  /bin/bash >"$state/ttyd.log" 2>&1 &
echo $! >"$state/ttyd.pid"

nohup python3 "$here/server/hdmxtd.py" \
  --port "$pub_port" --ttyd-port "$ttyd_port" \
  >"$state/hdmxtd.log" 2>&1 &
echo $! >"$state/hdmxtd.pid"

for _ in $(seq 50); do
  curl -sf "http://127.0.0.1:$pub_port/hdmxt/health" >/dev/null && break
  sleep 0.1
done

curl -sf "http://127.0.0.1:$pub_port/hdmxt/health" >/dev/null || {
  echo "start: hdmxtd did not come up; see $state/hdmxtd.log" >&2
  "$here/scripts/stop.sh" || true
  exit 1
}

echo "up: http://127.0.0.1:$pub_port/ (ttyd on 127.0.0.1:$ttyd_port)"
echo "pids: ttyd $(cat "$state/ttyd.pid") hdmxtd $(cat "$state/hdmxtd.pid")"
