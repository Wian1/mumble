#!/usr/bin/env bash
# Download the pinned PocketBase binary into this directory and verify its checksum.
# Usage: ./fetch.sh [os_arch]   e.g. linux_amd64 (default: detected), windows_amd64
set -euo pipefail

PB_VERSION="0.40.6" # keep in sync with docs/VERSIONS.md

cd "$(dirname "$0")"

if [[ $# -ge 1 ]]; then
  target="$1"
else
  case "$(uname -s)" in
    Linux*) os=linux ;;
    Darwin*) os=darwin ;;
    MINGW* | MSYS* | CYGWIN*) os=windows ;;
    *) echo "unsupported OS: $(uname -s)" >&2; exit 1 ;;
  esac
  case "$(uname -m)" in
    x86_64 | amd64) arch=amd64 ;;
    aarch64 | arm64) arch=arm64 ;;
    *) echo "unsupported arch: $(uname -m)" >&2; exit 1 ;;
  esac
  target="${os}_${arch}"
fi

zip="pocketbase_${PB_VERSION}_${target}.zip"
base="https://github.com/pocketbase/pocketbase/releases/download/v${PB_VERSION}"

curl -fsSLo "$zip" "$base/$zip"
curl -fsSLo checksums.txt "$base/checksums.txt"
grep " ${zip}\$" checksums.txt | sha256sum -c -
rm -f pocketbase pocketbase.exe
unzip -oq "$zip" 'pocketbase*'
rm -f "$zip" checksums.txt
echo "PocketBase ${PB_VERSION} (${target}) ready in $(pwd)"
