#!/usr/bin/env bash
# Compile a local TinyASR source tree without fetching code or weights.
set -euo pipefail
if (( $# != 1 )); then
    echo "Usage: bash build-tinyasr.sh /path/to/tinyasr" >&2
    exit 2
fi
source_dir=$(realpath "$1")
cd -- "$(dirname -- "$0")"
mkdir -p .build
export CARGO_TARGET_DIR="$PWD/.build/target"
cargo rustc --manifest-path "$source_dir/Cargo.toml" --release --offline \
    --lib --features c-api --crate-type cdylib
install -m755 "$CARGO_TARGET_DIR/release/libtinyasr.so" ./libtinyasr.so
