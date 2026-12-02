#!/usr/bin/env bash
# Run the tests with the playwright client pinned to the remote server (v1.49).
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
venv=${OVERLAY_VENV:-/root/.venvs/overlay}
[ -x "$venv/bin/python" ] || {
  echo "test: no venv at $venv" >&2
  echo "  python3 -m venv $venv && $venv/bin/pip install 'playwright==1.49.1'" >&2
  exit 1
}
cd "$here"
exec "$venv/bin/python" -m unittest discover -s tests -v "$@"
