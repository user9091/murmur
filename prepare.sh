#!/usr/bin/env bash
# Prepare the two offline speech engines and their models.
set -euo pipefail
cd -- "$(dirname -- "$0")"
revision=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
src=.build/tinyasr
for cmd in git cargo rustc sha256sum; do
    command -v "$cmd" >/dev/null || { echo "Missing command: $cmd" >&2; exit 1; }
done
bash ./prepare-whistle.sh
if [[ ! -d "$src/.git" ]]; then
    git init -q "$src"
    git -C "$src" remote add origin https://github.com/dkaraush/tinyasr.git
    git -C "$src" config remote.origin.promisor true
    git -C "$src" config remote.origin.partialclonefilter blob:none
fi
if ! git -C "$src" cat-file -e "$revision^{commit}" 2>/dev/null; then
    git -C "$src" fetch --depth=1 --filter=blob:none origin "$revision"
fi
git -C "$src" checkout "$revision" -- Cargo.toml src
(
    cd "$src"
    cargo rustc --release --offline --lib --features c-api --crate-type cdylib
)
install -m 755 "$src/target/release/libtinyasr.so" ./libtinyasr.so
if ! sha256sum --check --status models.sha256 2>/dev/null; then
    echo "Downloading the compressed language models (about 1.3 GB)…"
    mapfile -t weights < <(awk '{print $2}' models.sha256)
    git -C "$src" checkout "$revision" -- "${weights[@]}"
    (cd "$src" && sha256sum --check --quiet ../../models.sha256)
    mkdir -p models
    for file in "${weights[@]}"; do
        cp --reflink=auto "$src/$file" "$file"
    done
fi
sha256sum --check --quiet models.sha256
echo "TinyASR and Whistle are ready. Start Murmur with ./murmur.py or install it with ./install.sh"
