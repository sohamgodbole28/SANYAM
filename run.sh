#!/usr/bin/env bash
# Sanyam Experimental one-click launcher for Linux.
# Starts the API + UI, waits for both, then opens the default browser.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

say() { printf '\n\033[1;33m%s\033[0m\n' "$*"; }

# First-run convenience: if dependencies or the production build are missing,
# run the full one-click setup automatically.
if [ ! -x ".venv/bin/python" ] || [ ! -d "frontend/node_modules" ] || [ ! -f "frontend/.next/BUILD_ID" ]; then
  say "Dependencies/build missing — running setup first"
  ./setup.sh
fi

if [ ! -f ".env" ]; then
  cp .env.example .env
fi

# Export optional keys/settings from .env before wiring runtime ports.
set -a
# shellcheck disable=SC1091
. ./.env
set +a

BACKEND_PORT="${BACKEND_PORT:-8011}"
FRONTEND_PORT="${FRONTEND_PORT:-3011}"
export BACKEND_PORT FRONTEND_PORT
export NIFTY_SIM="${NIFTY_SIM:-0}"
export API_PROXY="${API_PROXY:-http://127.0.0.1:${BACKEND_PORT}}"
export NEXT_PUBLIC_API_BASE="${NEXT_PUBLIC_API_BASE:-${API_PROXY}}"
export PORT="${PORT:-${FRONTEND_PORT}}"
export UPSTOX_REDIRECT_URI="${UPSTOX_REDIRECT_URI:-http://localhost:${BACKEND_PORT}/api/broker/upstox/callback}"

# Resolve Node.js from PATH, a version manager, or the project-local runtime.
NODE_BIN="$(bash ./scripts/ensure_node.sh)" || {
  echo "Node.js 20+ could not be prepared. See the message above." >&2
  exit 1
}
export PATH="$NODE_BIN:$PATH"
command -v node >/dev/null 2>&1 || { echo "Node.js 20+ is required." >&2; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "npm is required (it ships with Node.js)." >&2; exit 1; }
echo "Node     : $(node -v)"

mkdir -p logs data
BACK_PID=""
FRONT_PID=""

cleanup() {
  trap - INT TERM EXIT
  echo
  echo "Shutting down Sanyam Experimental…"
  [ -n "${FRONT_PID:-}" ] && kill "$FRONT_PID" 2>/dev/null || true
  [ -n "${BACK_PID:-}" ] && kill "$BACK_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM HUP EXIT

# Stop stale local instances so the one-click run is deterministic.
if command -v fuser >/dev/null 2>&1; then
  fuser -k "${BACKEND_PORT}/tcp" 2>/dev/null || true
  fuser -k "${FRONTEND_PORT}/tcp" 2>/dev/null || true
  sleep 1
fi

say "Starting Sanyam Experimental"
echo "Backend  : http://127.0.0.1:${BACKEND_PORT}  (NIFTY_SIM=${NIFTY_SIM})"
echo "Frontend : http://127.0.0.1:${FRONTEND_PORT}"
echo "Logs     : $ROOT/logs/"

.venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port "$BACKEND_PORT" \
  > logs/backend.log 2>&1 &
BACK_PID=$!

(cd frontend && npm run start) > logs/frontend.log 2>&1 &
FRONT_PID=$!

wait_for() {
  local url="$1" name="$2"
  for _ in $(seq 1 90); do
    if command -v curl >/dev/null 2>&1; then
      curl -fsS "$url" >/dev/null 2>&1 && { echo "$name ready"; return 0; }
    elif command -v wget >/dev/null 2>&1; then
      wget -q -O /dev/null "$url" 2>/dev/null && { echo "$name ready"; return 0; }
    fi
    sleep 1
  done
  echo "$name did not become ready; see logs/." >&2
  return 1
}

wait_for "http://127.0.0.1:${BACKEND_PORT}/api/health" "Backend" || true
wait_for "http://127.0.0.1:${FRONTEND_PORT}" "Frontend" || true

URL="http://127.0.0.1:${FRONTEND_PORT}"
if [ "${SANYAM_NO_BROWSER:-0}" = "1" ]; then
  echo "Browser auto-open skipped (SANYAM_NO_BROWSER=1). Open: $URL"
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 &
elif command -v gio >/dev/null 2>&1; then
  gio open "$URL" >/dev/null 2>&1 &
elif command -v sensible-browser >/dev/null 2>&1; then
  sensible-browser "$URL" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 &
else
  echo "Open this URL in your browser: $URL"
fi

echo
echo "Sanyam Experimental is running. Close this terminal or press Ctrl+C to stop both servers."
wait
