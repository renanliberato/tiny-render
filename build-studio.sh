#!/usr/bin/env bash
# No install: use the pinned unpacked Blood toolchain and pre-existing Clang.
set -euo pipefail
if [[ $# != 2 ]]; then echo "usage: $0 /absolute/path/blood /absolute/path/render-blood" >&2; exit 2; fi
compiler="$(realpath "$1")"
binary="$(realpath -m "$2")"
case "$("$compiler" --version)" in
  'blood 0.0.23 ('*) ;;
  *) echo 'Blood 0.0.23 required' >&2; exit 2 ;;
esac
mkdir -p -- "$(dirname "$binary")"
cd -- "$(dirname "$0")"
"$compiler" check
"$compiler" lint
"$compiler" test
"$compiler" build -o "$binary"
sha256sum "$binary"
