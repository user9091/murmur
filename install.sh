#!/bin/bash
# Per-user install for Fedora Workstation. No root privileges required.
set -euo pipefail
cd -- "$(dirname -- "$0")"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
app="$data/murmur-dictation"
id=local.murmur.Dictation
launcher="$data/applications/$id.desktop"
icons="$data/icons/hicolor/scalable/apps"
if [[ -e "$app" && ! -f "$app/.murmur-install" ]]; then
  echo "The destination $app already exists and is not a Murmur installation." >&2
  exit 1
fi
if [[ ! -f libtinyasr.so || ! -d models || ! -f libwhistle.so || ! -f whistle.cact ]]; then
  echo "Run ./prepare.sh first to set up TinyASR and Whistle." >&2
  exit 1
fi
for cmd in gdbus pw-record pw-dump wl-copy wl-paste ffmpeg; do
  command -v "$cmd" >/dev/null || { echo "Missing program $cmd" >&2; exit 1; }
done
/usr/bin/python3 -B -c 'import murmur, whistle; murmur.Engine().close(); whistle.Whistle()'
mkdir -p "$data/applications" "$icons" "$app"
touch "$app/.murmur-install"
if [[ ! . -ef "$app" ]]; then
  cp -r --reflink=auto models licenses screenshots libtinyasr.so libwhistle.so whistle.cact whistle.py engine.py murmur.py shortcut.py hold.py settings_ui.py history.py clipboard.py insertion.py indicator.py Murmur.svg style.css languages.json README.md uninstall.sh "$app/"
fi
install -m 644 Murmur.svg "$icons/$id.svg"
cat >"$launcher" <<EOF
[Desktop Entry]
Type=Application
Name=Murmur
GenericName=Speech to Text
Comment=Dictate notes and transcribe audio offline
Exec=/usr/bin/python3 -B "$app/murmur.py"
Icon=$id
Terminal=false
Categories=AudioVideo;Audio;GTK;
Keywords=Voice;Speech;Transcription;Dictation;TinyASR;Microphone;
StartupNotify=true
StartupWMClass=$id
EOF
if command -v update-desktop-database >/dev/null; then
  update-desktop-database "$data/applications" || true
fi
echo "Installed Murmur in $app"
