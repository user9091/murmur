#!/usr/bin/env bash
# Install a prepared checkout. --prefix is for offline, staged distro installs.
set -euo pipefail
cd -- "$(dirname -- "$0")"
id=io.github.user9091.murmur
usage() {
    echo "Usage: ./install.sh [--prefix /absolute/path] [whistle|tinyasr|both]"
    echo "By default, install the selection from ./prepare.sh for this user."
}
prefix=
if [[ ${1:-} == --prefix ]]; then
    [[ ${2:-} == /* ]] || { usage >&2; exit 2; }
    prefix=$2
    shift 2
fi
if (( $# > 1 )); then usage >&2; exit 2; fi
choice=${1:-}
if (( $# == 0 )) && [[ -f .build/selection ]]; then
    choice=$(<.build/selection)
fi
case "$choice" in
    whistle|tinyasr|both) ;;
    -h|--help) usage; exit 0 ;;
    "") echo "Run ./prepare.sh first to choose a speech model." >&2; exit 1 ;;
    *) usage >&2; exit 2 ;;
esac
if [[ -n $prefix ]]; then
    base="${DESTDIR:-}$prefix"
    data="$base/share"
    app="$base/lib/murmur"
else
    data="${XDG_DATA_HOME:-$HOME/.local/share}"
    app="$data/murmur-dictation"
    for cmd in gdbus pw-record pw-dump wl-copy wl-paste ffmpeg; do
        command -v "$cmd" >/dev/null || { echo "Missing program $cmd" >&2; exit 1; }
    done
fi
if [[ -e $app && ! -f $app/.murmur-install ]] ||
        [[ -L $app || -L $app/models || -L $app/licenses || -L $app/screenshots || . -ef $app ]]; then
    echo "Refusing to overwrite $app. Install from a separate source checkout." >&2
    exit 1
fi

# Validate the selected files before touching any existing install.
mapfile -t weights < <(awk '{print $2}' models.sha256)
if [[ $choice != whistle ]]; then
    [[ -s libtinyasr.so ]] && sha256sum --check --quiet models.sha256 ||
        { echo "Run ./prepare.sh $choice to prepare TinyASR." >&2; exit 1; }
fi
if [[ $choice != tinyasr ]]; then
    [[ -s libwhistle.so ]] && sha256sum --check --quiet whistle.sha256 ||
        { echo "Run ./prepare.sh $choice to prepare Whistle." >&2; exit 1; }
fi

mkdir -p "$(dirname "$app")"
stage=$(mktemp -d "$(dirname "$app")/.murmur.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
touch "$stage/.murmur-install"
install -m755 murmur.py "$stage"
install -m644 engine.py whistle.py shortcut.py hold.py settings_ui.py history.py clipboard.py \
    insertion.py indicator.py captions.py caption_style.py Murmur.svg style.css languages.json "$stage"
mkdir "$stage/licenses"
install -m644 LICENSE "$stage/licenses"
if [[ $choice != whistle ]]; then
    install -m755 libtinyasr.so "$stage"
    mkdir "$stage/models"
    cp --reflink=auto "${weights[@]}" "$stage/models/"
    install -m644 licenses/{TinyASR,Silero-VAD} "$stage/licenses"
fi
if [[ $choice != tinyasr ]]; then
    install -m755 libwhistle.so "$stage"
    install -m644 whistle.cact "$stage"
    install -m644 licenses/{Cactus-Whistle,LLVM} "$stage/licenses"
fi
if [[ -z $prefix ]]; then
    install -m755 uninstall.sh "$stage"
    install -m644 README.md models.sha256 "$stage"
    mkdir "$stage/screenshots"
    install -m644 screenshots/*.png "$stage/screenshots"
    (
        cd "$stage"
        /usr/bin/python3 -B - "$choice" <<'PY'
import sys
import engine
import murmur
expected = {"whistle": ("Whistle",), "tinyasr": ("TinyASR",), "both": ("TinyASR", "Whistle")}
if engine.MODELS != expected[sys.argv[1]]:
    sys.exit("Incomplete speech model installation.")
if "Whistle" in engine.MODELS:
    engine.whistle.Whistle()
if "TinyASR" in engine.MODELS:
    engine.api()
PY
    )
fi

# Replace files on the same filesystem. Leave unrelated files and user data alone.
mkdir -p "$app/licenses"
for folder in models screenshots; do
    if [[ -d $stage/$folder ]]; then mkdir -p "$app/$folder"; fi
done
while IFS= read -r -d '' file; do
    mv -fT "$file" "$app/${file#"$stage/"}"
done < <(find "$stage" -type f -print0)
if [[ $choice == whistle ]]; then
    rm -f -- "$app/libtinyasr.so"
    for file in "${weights[@]}"; do rm -f -- "$app/$file"; done
    rmdir "$app/models" 2>/dev/null || true
    rm -f -- "$app/licenses/"{TinyASR,Silero-VAD}
elif [[ $choice == tinyasr ]]; then
    rm -f -- "$app/libwhistle.so" "$app/whistle.cact" "$app/licenses/"{Cactus-Whistle,LLVM}
fi

launcher="$data/applications/$id.desktop"
icons="$data/icons/hicolor/scalable/apps"
install -Dm644 Murmur.svg "$icons/$id.svg"
install -Dm644 "data/$id.metainfo.xml" "$data/metainfo/$id.metainfo.xml"
install -Dm644 "data/$id.desktop" "$launcher"
if [[ -n $prefix ]]; then
    mkdir -p "$base/bin" "$data/licenses/$id"
    ln -sfn ../lib/murmur/murmur.py "$base/bin/murmur"
    install -m644 "$app/licenses/"* "$data/licenses/$id/"
else
    /usr/bin/python3 - "$launcher" "$app/murmur.py" <<'PY'
from pathlib import Path
import sys
launcher = Path(sys.argv[1])
path = sys.argv[2].replace('%', '%%')
for ch in ('\\', '"', '`', '$'):
    path = path.replace(ch, '\\' + ch)
path = path.replace('\\', '\\\\')
launcher.write_text(launcher.read_text().replace('Exec=murmur', f'Exec=/usr/bin/python3 -B "{path}"'))
PY
    old=local.murmur.Dictation
    if grep -Fqx "Exec=/usr/bin/python3 -B \"$app/murmur.py\"" "$data/applications/$old.desktop" 2>/dev/null; then
        rm -f -- "$data/applications/$old.desktop" "$icons/$old.svg"
    fi
    if command -v update-desktop-database >/dev/null; then
        update-desktop-database "$data/applications" || true
    fi
fi
echo "Installed Murmur ($choice) in $app"
