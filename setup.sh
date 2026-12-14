#!/usr/bin/env bash
# Sanyam one-click setup for Linux.
# Installs Python + frontend dependencies, creates local config, and builds the UI.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

say() { printf '\n\033[1;33m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

say "Sanyam setup"
echo "Project: $ROOT"

# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
if command -v python3 >/dev/null 2>&1; then
  PYTHON=python3
elif command -v python >/dev/null 2>&1; then
  PYTHON=python
else
  fail "Python 3.10+ is required. Install python3 and python3-venv, then run this again."
fi

"$PYTHON" - <<'PY' || fail "Python 3.10 or newer is required."
import sys
raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY

if [ ! -x ".venv/bin/python" ]; then
  say "Creating Python virtual environment"
  "$PYTHON" -m venv .venv || fail "Could not create .venv. On Debian/Ubuntu install: sudo apt install python3-venv"
fi

say "Installing Python dependencies"
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# ---------------------------------------------------------------------------
# Node / Next.js
# ---------------------------------------------------------------------------
say "Checking Node.js"
NODE_BIN="$(bash ./scripts/ensure_node.sh)" \
  || fail "Node.js 20+ could not be prepared. Install it from https://nodejs.org/ and run setup again."
export PATH="$NODE_BIN:$PATH"

command -v node >/dev/null 2>&1 || fail "Node.js 20+ is required."
command -v npm >/dev/null 2>&1 || fail "npm is required (it ships with Node.js)."
node -e 'const v=process.versions.node.split(".").map(Number); process.exit(v[0]>=20?0:1)' \
  || fail "Node.js 20 or newer is required. Current: $(node -v)"
echo "Node $(node -v) · npm $(npm -v)"

say "Installing frontend dependencies"
(cd frontend && npm install --no-audit --no-fund)

say "Building the frontend"
(cd frontend && npm run build)

# ---------------------------------------------------------------------------
# Local configuration
# ---------------------------------------------------------------------------
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example (safe defaults)."
fi

mkdir -p data logs

# A Linux file manager does not reliably execute .sh on double-click. Generate
# a real desktop launcher with the absolute project path.
DESKTOP="$ROOT/Sanyam.desktop"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Sanyam
Comment=Nifty options paper terminal
Path=$ROOT
Exec=/usr/bin/env bash -lc "cd \\"$ROOT\\" && ./run.sh"
Icon=$ROOT/frontend/src/app/icon.svg
Terminal=true
Categories=Office;Finance;
EOF
chmod +x "$DESKTOP" run.sh setup.sh 2>/dev/null || true
# Mark as trusted on desktops that support it (GNOME/Nautilus).
gio set "$DESKTOP" metadata::trusted true 2>/dev/null || true

say "Setup complete"
echo
echo "Start Sanyam:"
echo "  • Double-click:  $DESKTOP"
echo "  • Or terminal:   ./run.sh"
echo
echo "Live Upstox data is used by default (NIFTY_SIM=0)."
echo "Regenerate the Upstox token after 3:30 AM IST on each trading day."
echo "Optional settings and API keys: edit .env or use Settings in the UI."
