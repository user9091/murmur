#!/usr/bin/env bash
# Fetch and build only the requested engines. The installer reuses this choice.
set -euo pipefail
cd -- "$(dirname -- "$0")"
usage() {
    echo "Usage: ./prepare.sh [whistle|tinyasr|both]"
    echo "  1) Whistle   7 languages, 16.9 MB plus the Cactus runtime"
    echo "  2) TinyASR   94 language and script choices, 1.3 GB"
    echo "  3) Both      switch between engines in Murmur"
}
if (( $# > 1 )); then usage >&2; exit 2; fi
choice=${1:-}
if (( $# == 0 )); then
    usage
    read -rp "Choose 1, 2 or 3: " choice || {
        echo "Pass whistle, tinyasr or both when running without a terminal." >&2
        exit 2
    }
fi
case "${choice,,}" in
    1|whistle) choice=whistle ;;
    2|tinyasr) choice=tinyasr ;;
    3|both) choice=both ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

if [[ $choice != tinyasr ]]; then
    bash ./prepare-whistle.sh
fi
if [[ $choice != whistle ]]; then
    revision=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
    src=.build/tinyasr
    for cmd in git cargo rustc sha256sum; do
        command -v "$cmd" >/dev/null || { echo "Missing command: $cmd" >&2; exit 1; }
    done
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
    bash ./build-tinyasr.sh "$src"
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
fi

# Keep the previous selection intact if any download or build failed.
mkdir -p .build
printf '%s\n' "$choice" > .build/selection.tmp
mv -f .build/selection.tmp .build/selection
echo "Ready ($choice). Run ./murmur.py to try it or ./install.sh to install."
