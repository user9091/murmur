#!/usr/bin/env bash
# Fetch the unmodified Whistle weights and the Cactus 4.2.2 Linux archive.
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
    echo "The Whistle runtime used here requires Linux x86-64." >&2
    exit 1
fi
for cmd in curl gcc sha256sum; do
    command -v "$cmd" >/dev/null || { echo "Missing program: $cmd" >&2; exit 1; }
done

libdir=${LIBCXX_DIR:-/usr/lib64}
if [[ ! -r "$libdir/libc++.a" || ! -r "$libdir/libc++abi.a" ]]; then
    echo "Install libcxx-static and libcxxabi-static, or set LIBCXX_DIR to their directory." >&2
    exit 1
fi

build=.build/whistle
mkdir -p "$build"
tmp=$(mktemp -d "$build/build.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
fetch() {
    local url=$1 file=$2 sha=$3
    if [[ -f "$file" ]] && printf '%s  %s\n' "$sha" "$file" | sha256sum --check --status; then
        return
    fi
    echo "Downloading ${file##*/}…"
    curl -q --fail --show-error --location --proto '=https' --retry 3 \
        --output "$tmp/download" "$url"
    printf '%s  %s\n' "$sha" "$tmp/download" | sha256sum --check --quiet
    mv -f -- "$tmp/download" "$file"
}

base=https://huggingface.co/Cactus-Compute
runtime=d5ad8824d2f5305114f9b2eceb1e7c682b4edfc1
model=88cb00eeb8928ddbcd410b491584f938ba030b07
fetch "$base/cactus/resolve/$runtime/releases/4.2.2/linux-x86_64/libcactus.a" \
    "$build/libcactus.a" 293170536a490f556aceb51834244d88572366236c7bc8554af1523f6a1b9b63
fetch "$base/whistle/resolve/$model/whistle.cact" \
    whistle.cact b6e02f048568ac5d01a2042556c658061e699acbc0aa2a1439f52f3d461dffeb

# Keep the private C++ runtime symbols out of the GTK process's global namespace.
echo '{global: cactus_*; local: *;};' > "$tmp/exports.map"
gcc -shared -Wl,-z,defs -Wl,--version-script="$tmp/exports.map" \
    -Wl,--whole-archive "$build/libcactus.a" -Wl,--no-whole-archive \
    -Wl,--start-group "$libdir/libc++.a" "$libdir/libc++abi.a" -Wl,--end-group \
    -lm -pthread -lgcc_s -ldl -o "$tmp/libwhistle.so"
mv -f -- "$tmp/libwhistle.so" libwhistle.so
echo "Whistle is ready."
