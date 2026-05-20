#!/bin/sh
# Build every per-language sandbox image. Run once before `docker compose up`.
set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SANDBOX_DIR="$ROOT/sandbox/images"

build() {
  lang="$1"
  echo "==> building gauntlet/sandbox-${lang}:latest"
  docker build \
    --pull \
    -t "gauntlet/sandbox-${lang}:latest" \
    "${SANDBOX_DIR}/${lang}"
}

build python
build node
build cpp

echo
echo "Done. Images:"
docker image ls | grep "^gauntlet/sandbox-" || true
