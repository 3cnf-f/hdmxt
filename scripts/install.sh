#!/usr/bin/env bash
# Install hdmxt from the clone at ~/.hdmxt.
#
#   git clone https://github.com/3cnf-f/hdmxt.git ~/.hdmxt
#   ~/.hdmxt/scripts/install.sh --deps --plugin
#
# The clone is the installation: scripts stay in ~/.hdmxt/scripts, state lives
# in ~/.hdmxt (token, session, events, logs; gitignored). Updates are `git pull`
# followed by re-running this script.
set -euo pipefail

here=$(cd "$(dirname "$0")/.." && pwd)          # the clone
home=${HDMXT_HOME:-$here}                       # config/state (same dir by default)
prefix=${HDMXT_PREFIX:-/opt/hdmxt}              # where binaries are copied
with_ttyd=0
with_trzsz=0
with_plugin=0
do_start=0
bashrc=${HDMXT_BASHRC:-$HOME/.bashrc}


while [ $# -gt 0 ]; do
  case $1 in
    --ttyd) with_ttyd=1 ;;
    --trzsz) with_trzsz=1 ;;
    --deps) with_ttyd=1; with_trzsz=1 ;;
    --plugin) with_plugin=1 ;;
    --start) do_start=1 ;;
    --home) home=$2; shift ;;
    --prefix) prefix=$2; shift ;;
    --bashrc) bashrc=$2; shift ;;
    --no-bashrc) bashrc="" ;;
    -h|--help)
      cat <<'HELP'
Install hdmxt from the current clone (expected at ~/.hdmxt).

  ~/.hdmxt/scripts/install.sh --deps --plugin

  --deps       ttyd 1.7.7 + trzsz 1.2.0 (x86_64, checksum pinned)
  --ttyd       only ttyd
  --trzsz      only trzsz
  --plugin     link the herdr plugin
  --start      run hdmxt_serve after installing
  --home DIR   config/state dir (default: the clone itself)
  --prefix DIR where to copy binaries (default /opt/hdmxt)
  --bashrc F   file for the env block (default ~/.bashrc)
  --no-bashrc  do not touch any shell file

Idempotent. Scripts stay in <clone>/scripts, state in <home>.
HELP
      exit 0 ;;
    *) echo "install: unknown option $1" >&2; exit 1 ;;
  esac
  shift
done

command -v python3 >/dev/null || { echo "install: python3 is required" >&2; exit 1; }
command -v ss >/dev/null || { echo "install: iproute2 (ss) is required" >&2; exit 1; }

chmod +x "$here/bin/hdmxt" "$here/bin/hdmxt_serve" "$here/bin/hdmxt_osc52" "$here/scripts/"*.sh

# copy binaries; no symlinks
bindir="$prefix/bin"
mkdir -p "$bindir"
install -m 0755 "$here/bin/hdmxt" "$here/bin/hdmxt_serve" "$here/bin/hdmxt_osc52" "$bindir/"

# optional binaries, checksum pinned, x86_64 only
ttyd_url="https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.x86_64"
ttyd_sha="8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55"
trzsz_url="https://github.com/trzsz/trzsz-go/releases/download/v1.2.0/trzsz_1.2.0_linux_x86_64.deb"
trzsz_sha="9ef81d764dd0bfd585988aafd5b987e0282c79bd377ea3d409a4905194fe5f72"

fetch() {
  local url=$1 dest=$2 sha=$3
  if command -v curl >/dev/null; then curl -fsSL -o "$dest" "$url"; else wget -q -O "$dest" "$url"; fi
  echo "$sha  $dest" | sha256sum -c - >/dev/null
}

if [ "$with_ttyd" = 1 ] || [ "$with_trzsz" = 1 ]; then
  [ "$(uname -m)" = "x86_64" ] || { echo "install: prebuilt deps are x86_64 only" >&2; exit 1; }
fi

if [ "$with_ttyd" = 1 ] && ! command -v ttyd >/dev/null; then
  echo "install: ttyd 1.7.7 -> $prefix/bin/ttyd"
  tmp=$(mktemp)
  fetch "$ttyd_url" "$tmp" "$ttyd_sha"
  chmod +x "$tmp"
  mv "$tmp" "$prefix/bin/ttyd"
fi

if [ "$with_trzsz" = 1 ] && ! command -v trz >/dev/null; then
  command -v dpkg >/dev/null || { echo "install: dpkg is required for trzsz" >&2; exit 1; }
  echo "install: trzsz 1.2.0 (dpkg)"
  tmp=$(mktemp --suffix=.deb)
  fetch "$trzsz_url" "$tmp" "$trzsz_sha"
  dpkg -i "$tmp" >/dev/null
  rm -f "$tmp"
fi

mkdir -p "$home"
cat > "$home/env" <<ENV
export HDMXT_HOME="$here"
export HDMXT_STATE="$home"
export HDMXT_PORT="\${HDMXT_PORT:-11031}"
export HDMXT_TTYD_PORT="\${HDMXT_TTYD_PORT:-11030}"
export HDMXT_URL="\${HDMXT_URL:-http://127.0.0.1:11031}"
case ":\$PATH:" in *":$prefix/bin:"*) ;; *) export PATH="$prefix/bin:\$PATH" ;; esac
ENV

if [ -n "$bashrc" ]; then
  touch "$bashrc"
  if ! grep -q '# >>> hdmxt >>>' "$bashrc"; then
    cat >> "$bashrc" <<BRC

# >>> hdmxt >>>
[ -f "$home/env" ] && . "$home/env"
# <<< hdmxt <<<
BRC
  fi
fi

if [ "$with_plugin" = 1 ] && command -v herdr >/dev/null; then
  herdr plugin link "$here/plugin/hdmxt" >/dev/null 2>&1 || true
fi

( cd "$here" && PATH="$bindir:$PATH" HDMXT_STATE="$home" ./scripts/build_page.sh )

if [ "$do_start" = 1 ]; then
  HDMXT_HOME="$here" HDMXT_STATE="$home" "$here/bin/hdmxt_serve" &
fi

cat <<EOF
installed from $here
  bins    $prefix/bin/{hdmxt,hdmxt_serve,hdmxt_osc52}
  state   $home (token, session, events, logs)
  env     $home/env (sourced from ${bashrc:-<no shell file>})
  ttyd    $(command -v ttyd || echo "not found (--ttyd)")
  trzsz   $(command -v trz || echo "not installed (--trzsz)")
  plugin  $([ "$with_plugin" = 1 ] && echo linked || echo "not linked (--plugin)")

start:    $prefix/bin/hdmxt_serve
register: hdmxt register

EOF
