#!/usr/bin/env bash
# Build a single-file photocull binary with Nuitka.
# Usage: scripts/build.sh [--onefile|--standalone]
set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:---onefile}"
OUT="dist"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv is required (https://docs.astral.sh/uv/)" >&2
  exit 1
fi

uv sync --extra build

# Nuitka needs a C compiler; use clang when present for --lto.
CC_FLAGS=()
if command -v clang >/dev/null 2>&1; then
  CC_FLAGS=(--clang --lto=yes)
fi

COMMON=(
  --standalone
  --assume-yes-for-downloads
  --output-dir="$OUT"
  --output-filename=photocull
  --include-package=photocull
  --include-package=pillow_heif
  --include-package=cv2
  --nofollow-import-to=unittest,pydoc,doctest,test,setuptools,pip,pkg_resources
  --python-flag=no_site,no_asserts,no_docstrings
  --python-flag=-OO
  --company-name=Tao
  --product-name=photocull
  --file-version=0.1.0
  --product-version=0.1.0
  "${CC_FLAGS[@]}"
)

if [[ "$MODE" == "--onefile" ]]; then
  # Cache the extracted payload so repeated runs skip the unpack step.
  uv run nuitka \
    "${COMMON[@]}" \
    --onefile \
    '--onefile-tempdir-spec={CACHE_DIR}/photocull/{VERSION}' \
    --remove-output \
    src/photocull/__main__.py
else
  uv run nuitka "${COMMON[@]}" --remove-output src/photocull/__main__.py
fi

ls -lh dist/photocull* 2>/dev/null || true
