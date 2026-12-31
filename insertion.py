"""One-shot paste for local GNOME dictation. No keyboard input is monitored."""
import ctypes as C
import os
import time

from gi.repository import Gio, GLib

CTRL, SHIFT, V = 29, 42, 47   # Linux input-event-codes.h
EV_SYN, EV_KEY = 0, 1


def unlocked():
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        reply = bus.call_sync("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
                              "org.gnome.ScreenSaver", "GetActive", None,
                              GLib.VariantType.new("(b)"), Gio.DBusCallFlags.NO_AUTO_START,
                              500, None)
        return not reply.unpack()[0]
    except GLib.Error:
        return False


def focused_app():
    """Return an opaque window ID and terminal flag without reading any field."""
    root = "/org/a11y/atspi/accessible/root"
    iface = "org.a11y.atspi.Accessible"
    names = ("ptyxis", "terminal", "kgx", "console", "tilix", "konsole", "black box",
             "ghostty", "terminator", "wezterm", "kitty", "alacritty", "guake")
    flags = Gio.DBusCallFlags.NO_AUTO_START
    deadline = time.monotonic() + .18
    conn = None
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        addr, = bus.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus",
                              "GetAddress", None, None, flags, 75, None).unpack()
        conn = Gio.DBusConnection.new_for_address_sync(
            addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
            Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

        def call(dest, path, method, interface=iface, params=None):
            return conn.call_sync(dest, path, interface, method, params,
                                  None, flags, 30, None).unpack()[0]

        for app, path in call("org.a11y.atspi.Registry", root, "GetChildren"):
            if time.monotonic() > deadline:
                break
            try:
                for owner, window in call(app, path, "GetChildren"):
                    if time.monotonic() > deadline:
                        return None
                    # The AT-SPI ACTIVE bit identifies the foreground window.
                    if call(owner, window, "GetState")[0] & 2:
                        name = call(app, path, "Get", "org.freedesktop.DBus.Properties",
                                    GLib.Variant("(ss)", (iface, "Name")))
                        return (owner, window), any(x in name.lower() for x in names)
            except GLib.Error:
                continue
    except GLib.Error:
        pass
    finally:
        if conn:
            conn.close(None)
    return None


def check(status):
    if status < 0:
        raise OSError(-status, os.strerror(-status))


class PasteKeyboard:
    """Temporary libevdev output device for the two conventional paste chords."""
    def __init__(self):
        lib = self.lib = C.CDLL("libevdev.so.2")
        ptr, integer, uint = C.c_void_p, C.c_int, C.c_uint
        def bind(name, result, *args):
            f = getattr(lib, "libevdev_" + name)
            f.restype, f.argtypes = result, args
            setattr(lib, name, f)
        bind("new", ptr)
        bind("free", None, ptr)
        bind("set_name", None, ptr, C.c_char_p)
        bind("set_id_bustype", None, ptr, integer)
        bind("enable_event_code", integer, ptr, uint, uint, ptr)
        bind("uinput_create_from_device", integer, ptr, integer, C.POINTER(ptr))
        bind("uinput_write_event", integer, ptr, uint, uint, integer)
        bind("uinput_destroy", None, ptr)
        self.device = ptr()

    def __enter__(self):
        lib = self.lib
        spec = lib.new()
        if not spec:
            raise OSError("Cannot allocate virtual keyboard")
        try:
            lib.set_name(spec, b"Murmur paste")
            lib.set_id_bustype(spec, 6)  # BUS_VIRTUAL
            # udev identifies keyboards by the block of keys beginning at Escape.
            for code in range(1, 58):
                check(lib.enable_event_code(spec, EV_KEY, code, None))
            check(lib.uinput_create_from_device(spec, -2, C.byref(self.device)))
            self.created = time.monotonic()
        finally:
            lib.free(spec)
        return self

    def ready(self):
        # Let the compositor attach to the new keyboard and the hotkey go up.
        time.sleep(max(0, self.created + .38 - time.monotonic()))

    def paste(self, terminal):
        keys = (CTRL, SHIFT, V) if terminal else (CTRL, V)
        for state, codes in ((1, keys), (0, reversed(keys))):
            for code in codes:
                check(self.lib.uinput_write_event(self.device, EV_KEY, code, state))
                check(self.lib.uinput_write_event(self.device, EV_SYN, 0, 0))
                time.sleep(.009)
        time.sleep(.07)

    def __exit__(self, *_):
        self.lib.uinput_destroy(self.device)


def paste(target, cancelled, owns=None):
    """Request a single paste after a successful copy, never an Enter key."""
    try:
        with PasteKeyboard() as keyboard:
            keyboard.ready()
            current = focused_app()
            if target and current and target[0] != current[0]:
                return False
            if not unlocked() or cancelled.is_set() or (owns and not owns()):
                return False
            focus = current or target
            keyboard.paste(bool(focus and focus[1]))
        return True
    except (OSError, GLib.Error, AttributeError):
        return False
