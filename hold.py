"""Temporary release check for an already activated GNOME custom shortcut.

GNOME launches the command on press only. Ask for current button state while
holding the shortcut. Never read event streams, grab a device or record keys.
"""
import fcntl
import os
from pathlib import Path
from gi.repository import Gdk
import shortcut

# Linux input codes for left/right Ctrl, Shift, Alt and Super.
M = Gdk.ModifierType
MODIFIERS = {M.CONTROL_MASK: (29, 97), M.SHIFT_MASK: (42, 54),
             M.ALT_MASK: (56, 100), M.SUPER_MASK: (125, 126)}


def keyboards():
    # Select physical keyboard nodes tagged by udev, including Bluetooth keyboards.
    for path in Path("/dev/input").glob("event*"):
        try:
            dev = path.stat().st_rdev
            metadata = Path(f"/run/udev/data/c{os.major(dev)}:{os.minor(dev)}")
            if "E:ID_INPUT_KEYBOARD=1" in metadata.read_text().splitlines():
                yield path
        except OSError:
            continue


def codes_for(accel, recorded):
    key, mods = shortcut.combo(accel)
    # GDK's XKB keycodes use the evdev offset of eight.
    if recorded:
        keys = (recorded - 8,)
    else:
        ok, mappings = Gdk.Display.get_default().map_keyval(key)
        keys = tuple({k.keycode - 8 for k in mappings if 8 < k.keycode <= 775}) if ok else ()
    if not keys:
        raise RuntimeError("Record the shortcut again to use Hold mode.")
    return [keys] + [pair for mask, pair in MODIFIERS.items() if mods & mask]


class ReleaseCheck:
    def __init__(self, accel, recorded):
        self.groups = codes_for(accel, recorded)
        self.codes = set().union(*self.groups)
        self.length = max(self.codes) // 8 + 1
        # EVIOCGKEY(length) from linux/input.h on x86-64.
        self.request = 0x80004518 | (self.length << 16)
        self.fds = []
        for device in keyboards():
            try:
                self.fds.append(os.open(device, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC))
            except OSError:
                continue
        if not self.fds:
            raise RuntimeError("Hold mode needs keyboard access. Choose Tap to speak on this device.")

    def state(self):
        down = set()
        for fd in self.fds[:]:
            try:
                bits = bytearray(self.length)
                fcntl.ioctl(fd, self.request, bits)
                down.update(k for k in self.codes if bits[k // 8] & (1 << (k % 8)))
            except OSError:
                self.fds.remove(fd)
                os.close(fd)
        if not self.fds:
            raise RuntimeError("Keyboard unavailable. Recording stopped.")
        return all(down.intersection(group) for group in self.groups), bool(down)

    def close(self):
        for fd in self.fds:
            os.close(fd)
        self.fds.clear()
