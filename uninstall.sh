#!/bin/bash
set -euo pipefail
data="${XDG_DATA_HOME:-$HOME/.local/share}"
app="$data/murmur-dictation"
id=local.murmur.Dictation
if [[ ! -f "$app/.murmur-install" ]]; then
  echo "No Murmur installation found."
  exit 0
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
rm -f -- "$data/applications/$id.desktop" "$data/icons/hicolor/scalable/apps/$id.svg"
rm -f -- models/*.tzf.gz models/tinypar.tpar.gz models/silero_vad.onnx.gz licenses/{TinyASR,Silero-VAD,Cactus-Whistle,LLVM}
rm -f -- libtinyasr.so libwhistle.so whistle.cact whistle.py engine.py murmur.py shortcut.py hold.py settings_ui.py history.py clipboard.py insertion.py indicator.py Murmur.svg style.css languages.json README.md .murmur-install uninstall.sh
rm -f -- screenshots/{general,history,indicator,main,shortcuts,vocab,whistle}.png
rmdir screenshots 2>/dev/null || true
rmdir models licenses || true
cd "$data"
rmdir "$app" || true
echo "Removed Murmur. Preferences, saved history and exported files have been kept."
