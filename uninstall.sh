#!/bin/bash
set -euo pipefail
data="${XDG_DATA_HOME:-$HOME/.local/share}"
app="$data/murmur-dictation"
id=io.github.user9091.murmur
if [[ ! -f "$app/.murmur-install" ]]; then
  echo "No Murmur installation found."
  exit 0
fi
if [[ -L $app || -L $app/models || -L $app/licenses || -L $app/screenshots ]]; then
  echo "Refusing to uninstall through a symbolic link." >&2
  exit 1
fi
cd "$app"
/usr/bin/python3 -B - <<'PY'
import gi
gi.require_version("Gdk", "4.0")
gi.require_version('Gtk','4.0')
import shortcut
if shortcut.available():
    settings = shortcut.Gio.Settings.new_with_path(shortcut.CUSTOM, shortcut.PATH)
    if settings.get_string("command") == shortcut.COMMAND:
        shortcut.set_active(False)
PY
rm -f -- "$data/metainfo/$id.metainfo.xml" "$data/applications/$id.desktop" "$data/icons/hicolor/scalable/apps/$id.svg"
if [[ -f models.sha256 ]]; then
  while read -r digest file; do
    if [[ $file =~ ^models/[a-z0-9_.-]+\.gz$ ]]; then rm -f -- "$file"; fi
  done < models.sha256
  rm -f -- models.sha256
fi
rm -f -- licenses/{LICENSE,TinyASR,Silero-VAD,Cactus-Whistle,LLVM}
rm -f -- libtinyasr.so libwhistle.so whistle.cact whistle.py engine.py murmur.py shortcut.py hold.py settings_ui.py history.py clipboard.py insertion.py indicator.py captions.py caption_style.py Murmur.svg style.css languages.json README.md .murmur-install uninstall.sh
rm -f -- screenshots/{captions-active,captions-overlay,editor,general,history,indicator,live-captions,main,recovery,shortcuts,vocab,vocabulary,whistle}.png
rmdir screenshots 2>/dev/null || true
rmdir models licenses 2>/dev/null || true
cd "$data"
rmdir "$app" || true
echo "Removed Murmur. Preferences, saved history and exported files have been kept."
