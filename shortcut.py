"""Murmur's one GNOME shortcut. Keep its last choice when switched off."""
import json
import shlex
from pathlib import Path
from gi.repository import Gdk, Gio, GLib, Gtk
from engine import ROOT, SANDBOXED

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM = SCHEMA + ".custom-keybinding"
KEY = "custom-keybindings"
PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/murmur-dictation/"
ACCEL = "<Super><Shift>d"
COMMAND = shlex.join(["/usr/bin/python3", "-B", str(ROOT / "murmur.py"), "--toggle"])
FILE = Path(GLib.get_user_config_dir()) / "murmur-dictation" / "shortcut.json"
MODS = Gdk.ModifierType
MASK = MODS.CONTROL_MASK | MODS.ALT_MASK | MODS.SUPER_MASK | MODS.SHIFT_MASK


def available():
    if SANDBOXED:
        return False
    source = Gio.SettingsSchemaSource.get_default()
    return bool(source.lookup(SCHEMA, True) and source.lookup(CUSTOM, True))


def active():
    if available() and PATH in Gio.Settings.new(SCHEMA).get_strv(KEY):
        return Gio.Settings.new_with_path(CUSTOM, PATH).get_string("binding")
    return ""


def settings():
    try:
        data = json.loads(FILE.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    saved = data.get("accelerator")
    bound = active()
    accel = bound or (saved if isinstance(saved, str) and Gtk.accelerator_parse(saved)[0] else ACCEL)
    code = data.get("keycode") if accel == saved else None
    return accel, code if isinstance(code, int) and 8 < code <= 775 else None, data.get("mode") == "hold"


def remember(accel, keycode, hold):
    data = {"accelerator": accel, "keycode": keycode, "mode": "hold" if hold else "tap"}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(FILE)


def display_name(accel):
    ok, key, mods = Gtk.accelerator_parse(accel)
    return Gtk.accelerator_get_label(key, mods) if ok else accel


def combo(accel):
    if not accel or accel == "disabled":
        return None
    ok, key, mods = Gtk.accelerator_parse(accel)
    return (Gdk.keyval_to_lower(key), mods & MASK) if ok else None


def from_event(key, state):
    key = Gdk.keyval_to_lower(key)
    mods = state & MASK
    if key == Gdk.KEY_ISO_Left_Tab:
        key = Gdk.KEY_Tab
    function = Gdk.KEY_F1 <= key <= Gdk.KEY_F35
    if not (mods & (MODS.CONTROL_MASK | MODS.ALT_MASK | MODS.SUPER_MASK) or function):
        raise RuntimeError("Include Ctrl, Alt or Super, or press a function key.")
    if not Gtk.accelerator_valid(key, mods):
        raise RuntimeError("Try another key combination.")
    return Gtk.accelerator_name(key, mods)


def registered():
    """Collect known desktop shortcuts without changing their assignments."""
    for path in Gio.Settings.new(SCHEMA).get_strv(KEY):
        if path != PATH:
            slot = Gio.Settings.new_with_path(CUSTOM, path)
            yield slot.get_string("binding"), slot.get_string("name") or "a custom shortcut"

    source = Gio.SettingsSchemaSource.get_default()
    for name in (SCHEMA, "org.gnome.desktop.wm.keybindings", "org.gnome.shell.keybindings",
                 "org.gnome.mutter.keybindings", "org.gnome.mutter.wayland.keybindings"):
        schema = source.lookup(name, True)
        if not schema:
            continue
        obj = Gio.Settings.new(name)
        for key in schema.list_keys():
            value = obj.get_value(key)
            if value.get_type_string() == "as" and key != KEY:
                for binding in value.unpack():
                    yield binding, "GNOME"
    portal = "org.gnome.settings-daemon.global-shortcuts"
    if source.lookup(portal, True) and source.lookup(portal + ".application", True):
        for app in Gio.Settings.new(portal).get_strv("applications"):
            path = "/org/gnome/settings-daemon/global-shortcuts/" + app + "/"
            obj = Gio.Settings.new_with_path(portal + ".application", path)
            for _, data in obj.get_value("shortcuts").unpack():
                for binding in data.get("shortcuts", []):
                    yield binding, app


def validate(accel):
    candidate = combo(accel)
    if not candidate:
        raise RuntimeError("Try another key combination.")
    for b in ("<Control>v", "<Control><Shift>v"):
        if combo(b) == candidate:
            raise RuntimeError("Murmur needs this shortcut to paste your text.")
    if available():
        for other, owner in registered():
            if combo(other) == candidate:
                raise RuntimeError(f"Already used by {owner}. Try another shortcut.")


def assign(accel):
    """Write only Murmur’s GNOME binding."""
    slot = Gio.Settings.new_with_path(CUSTOM, PATH)
    if not slot.set_string("binding", accel):
        raise RuntimeError("GNOME could not save that shortcut.")
    Gio.Settings.sync()


def change(accel, keycode, hold):
    validate(accel)
    old = active()
    if old:
        assign(accel)
    try:
        remember(accel, keycode, hold)
    except OSError:
        if old:
            assign(old)
        raise


def set_active(enable):
    main = Gio.Settings.new(SCHEMA)
    paths = list(main.get_strv(KEY))
    slot = Gio.Settings.new_with_path(CUSTOM, PATH)
    if enable:
        accel = settings()[0]
        validate(accel)
        if not (slot.set_string("name", "Murmur dictation") and slot.set_string("command", COMMAND)
                and slot.set_string("binding", accel)):
            raise RuntimeError("Could not save the shortcut in GNOME Settings.")
        if PATH not in paths:
            paths.append(PATH)
    elif PATH in paths:
        remember(*settings())
        paths.remove(PATH)
    if not main.set_strv(KEY, paths):
        raise RuntimeError("GNOME keyboard shortcuts are locked.")
    if not enable:
        for key in ("name", "command", "binding"):
            slot.reset(key)
    Gio.Settings.sync()
