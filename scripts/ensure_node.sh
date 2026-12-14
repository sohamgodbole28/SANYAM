#!/usr/bin/env bash
# Resolve a Node.js 20+ toolchain and print its bin directory.
#
# Order:
#   1. node already on PATH
#   2. a project-local .runtime/node
#   3. common version-manager / system locations
#   4. download the current official LTS build for this architecture
#
# The download path needs only curl and tar and writes inside the project, so a
# fresh Linux box does not need sudo or a pre-installed Node.js.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME="$ROOT/.runtime"
LOCAL="$RUNTIME/node"

node_ok() {
  local dir="$1"
  [ -n "$dir" ] || return 1
  [ -x "$dir/node" ] || return 1
  "$dir/node" -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)' >/dev/null 2>&1
}

offer() {
  local dir="$1"
  if node_ok "$dir"; then
    printf '%s\n' "$dir"
    exit 0
  fi
}

# 1. PATH
if command -v node >/dev/null 2>&1; then
  offer "$(dirname "$(command -v node)")"
fi

# 2. Project-local runtime
offer "$LOCAL/bin"

# 3. Version managers and system installs
shopt -s nullglob
for dir in \
  "$HOME/.nvm/versions/node"/*/bin \
  "$HOME/.fnm/node-versions"/*/installation/bin \
  "$HOME/.local/share/fnm/node-versions"/*/installation/bin \
  "$HOME/.volta/bin" \
  "$HOME/.asdf/installs/nodejs"/*/bin \
  /snap/bin /usr/local/bin /usr/bin /usr/local/node/bin /opt/node/bin; do
  offer "$dir"
done
shopt -u nullglob

# 4. Install a project-local official Node LTS build.
need() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Cannot install Node.js automatically: '$1' is missing." >&2
    exit 1
  }
}
need curl
need tar

case "$(uname -m)" in
  x86_64|amd64) ARCH=x64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  armv7l) ARCH=armv7l ;;
  *) echo "Unsupported CPU architecture: $(uname -m)" >&2; exit 1 ;;
esac

VERSION="${NODE_VERSION:-}"
if [ -z "$VERSION" ] && command -v python3 >/dev/null 2>&1; then
  VERSION="$(
    curl -fsSL --max-time 20 https://nodejs.org/dist/index.json 2>/dev/null \
      | python3 -c 'import json,sys
try:
    data=json.load(sys.stdin)
    lts=[x for x in data if x.get("lts")]
    print(lts[0]["version"].lstrip("v") if lts else "")
except Exception:
    print("")' 2>/dev/null || true
  )"
fi
[ -n "$VERSION" ] || VERSION="22.20.0"

echo "Node.js 20+ not found — installing Node.js ${VERSION} (linux-${ARCH}) into .runtime/node" >&2
mkdir -p "$RUNTIME"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

URL="https://nodejs.org/dist/v${VERSION}/node-v${VERSION}-linux-${ARCH}.tar.gz"
if ! curl -fL --retry 3 --connect-timeout 20 "$URL" -o "$TMP/node.tar.gz"; then
  echo "Could not download Node.js from $URL" >&2
  echo "Check your internet connection, or install Node.js 20+ and run this again." >&2
  exit 1
fi

tar -xzf "$TMP/node.tar.gz" -C "$TMP"
rm -rf "$LOCAL"
mv "$TMP/node-v${VERSION}-linux-${ARCH}" "$LOCAL"
export PATH="$LOCAL/bin:$PATH"
node -v >&2
npm -v >&2
printf '%s\n' "$LOCAL/bin"
