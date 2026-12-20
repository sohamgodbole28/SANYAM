#!/usr/bin/env bash
# Start the FastAPI backend and the Next.js terminal together.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# This workspace may not have Node on PATH; use the local toolchain if present.
if ! command -v node >/dev/null 2>&1; then
  for candidate in /tmp/opencode/node/node22/bin "$HOME/.nvm/versions/node"/*/bin /usr/local/node/bin; do
    if [ -x "$candidate/node" ]; then export PATH="$candidate:$PATH"; break; fi
  done
fi
if ! command -v node >/dev/null 2>&1; then
  echo "Node.js 20+ is required. Install it or add it to PATH." >&2
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Creating Python virtualenv…"
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip >/dev/null
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -d "frontend/node_modules" ]; then
  echo "Installing frontend dependencies…"
  (cd frontend && npm install --no-audit --no-fund)
fi

BACKEND_PORT="${BACKEND_PORT:-8011}"
FRONTEND_PORT="${FRONTEND_PORT:-3011}"
SIM="${NIFTY_SIM:-1}"

cleanup() {
  echo
  echo "Shutting down…"
  kill "${BACK_PID:-}" "${FRONT_PID:-}" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM

echo "Backend  → http://127.0.0.1:${BACKEND_PORT}  (sim=${SIM})"
API_PROXY="http://127.0.0.1:${BACKEND_PORT}"
export API_PROXY
NIFTY_SIM="$SIM" .venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port "$BACKEND_PORT" &
BACK_PID=$!

echo "Frontend → http://localhost:${FRONTEND_PORT}"
(cd frontend && NEXT_PUBLIC_API_BASE="http://127.0.0.1:${BACKEND_PORT}" API_PROXY="http://127.0.0.1:${BACKEND_PORT}" PORT="$FRONTEND_PORT" npm run dev) &
FRONT_PID=$!

wait
