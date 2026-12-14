#!/usr/bin/env bash
# Sanyam one-click launcher for Linux.
# Starts the API + UI, waits for both, then opens the default browser.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

say() { printf '\n\033[1;33m%s\033[0m\n' "$*"; }

# First-run convenience: if dependencies are missing, set up automatically.
if [ ! -x ".venv/bin/python" ] || [ ! -d "frontend/node_modules" ]; then
  say "First run detected — installing dependencies"
  ./setup.sh
fi

# Resolve Node.js from PATH, a version manager, or the project-local runtime.
# If none exists, this downloads the official LTS build into .runtime/node.
NODE_BIN="$(bash ./scripts/ensure_node.sh)" || {
  echo "Node.js 20+ could not be prepared. See the message above." >&2
  exit 1
}
export PATH="$NODE_BIN:$PATH"
command -v node >/dev/null 2>&1 || { echo "Node.js 20+ is required." >&2; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "npm is required (it ships with Node.js)." >&2; exit 1; }
echo "Node     : $(node -v)"

if [ ! -f ".env" ]; then
  cp .env.example .env
fi

# Export optional keys/settings from .env.
if [ -f ".env" ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

BACKEND_PORT="${BACKEND_PORT:-8010}"
FRONTEND_PORT="${FRONTEND_PORT:-3010}"
export NIFTY_SIM="${NIFTY_SIM:-0}"
export API_PROXY="${API_PROXY:-http://127.0.0.1:${BACKEND_PORT}}"
export PORT="${PORT:-${FRONTEND_PORT}}"

mkdir -p logs data
BACK_PID=""
FRONT_PID=""

cleanup() {
  trap - INT TERM EXIT
  echo
  echo "Shutting down Sanyam…"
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

say "Starting Sanyam"
echo "Backend  : http://127.0.0.1:${BACKEND_PORT}  (NIFTY_SIM=${NIFTY_SIM})"
echo "Frontend : http://127.0.0.1:${FRONTEND_PORT}"
echo "Logs     : $ROOT/logs/"

.venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port "$BACKEND_PORT" \
  > logs/backend.log 2>&1 &
BACK_PID=$!

if [ -f "frontend/.next/BUILD_ID" ]; then
  (cd frontend && npm run start) > logs/frontend.log 2>&1 &
else
  (cd frontend && npm run dev) > logs/frontend.log 2>&1 &
fi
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
if command -v xdg-open >/dev/null 2>&1; then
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
echo "Sanyam is running. Close this terminal or press Ctrl+C to stop both servers."
wait
