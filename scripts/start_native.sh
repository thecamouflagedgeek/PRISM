#!/usr/bin/env sh
# Start PRISM installed with scripts/install_native.sh. Press Ctrl+C to stop.
#   sh scripts/start_native.sh [--web-port 8080] [--api-port 8000] [--local-only]
set -eu
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || { echo "Run scripts/install_native.sh first." >&2; exit 1; }
PORT=8080; API_PORT=8000; HOST=0.0.0.0
while [ $# -gt 0 ]; do
  case "$1" in
    --web-port) PORT=$2; shift 2 ;;
    --api-port) API_PORT=$2; shift 2 ;;
    --local-only) HOST=127.0.0.1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
exec .venv/bin/python scripts/run_native.py --web-port "$PORT" --api-port "$API_PORT" --web-host "$HOST"
