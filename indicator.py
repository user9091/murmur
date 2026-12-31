"""Draggable XWayland popups and the global dictation indicator."""
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo

WIDTH, HEIGHT = 218, 46
PAD = 12
POSITION = Path(GLib.get_user_config_dir()) / "murmur-dictation" / "indicator-position.json"


def read_position(path=POSITION):
    try:
        saved = json.loads(path.read_text())
        if (isinstance(saved["monitor"], str) and isinstance(saved["origin"], list)
                and all(0 <= saved[key] <= 1 for key in ("x", "y"))):
            return saved
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def write_position(position, path=POSITION):
    """Keep geometry independent of the editor's language and clipboard settings."""
    try:
        if position is None:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
            json.dump(position, f)
        os.replace(f.name, path)
    except OSError as exc:
        print(f"Murmur could not save the indicator position: {exc}", file=sys.stderr)


def monitor_id(monitor):
    return monitor.get_model() or ""


def origin(monitor):
    r = monitor.get_geometry()
    return [r.x, r.y]


def available_space(monitor, width=WIDTH, height=HEIGHT):
    r = monitor.get_workarea()
    return r.x, r.y, max(0, r.width - width), max(0, r.height - height)


def restored_position(monitors, fallback, saved, width=WIDTH, height=HEIGHT):
    if saved:
        candidates = [m for m in monitors if monitor_id(m) == saved["monitor"]]
        monitor = next((m for m in candidates if origin(m) == saved["origin"]),
                       candidates[0] if candidates else fallback)
        x, y, dx, dy = available_space(monitor, width, height)
        return x + round(saved["x"] * dx), y + round(saved["y"] * dy)
    x, y, dx, dy = available_space(fallback, width, height)
    return x + dx // 2, y + max(0, dy - 78)


def saved_position(monitor, left, top, width=WIDTH, height=HEIGHT):
    x, y, dx, dy = available_space(monitor, width, height)
    return {"monitor": monitor_id(monitor), "origin": origin(monitor),
            "x": min(1, max(0, (left - x) / max(1, dx))),
            "y": min(1, max(0, (top - y) / max(1, dy)))}


def capsule(cr, x, y, w, h):
    r = h / 2
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, math.pi / 2)
    cr.arc(x + r, y + r, r, math.pi / 2, 3 * math.pi / 2)
    cr.close_path()


def text(cr, value, x, font, color, center=HEIGHT/2):
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(Pango.FontDescription.from_string(font))
    layout.set_text(value, -1)
    _, h = layout.get_pixel_size()
    cr.move_to(x, round(center - h / 2))
    cr.set_source_rgb(*color)
    PangoCairo.show_layout(cr, layout)


def paint(cr, busy, elapsed, levels, phase, summary=None, starting=False):
    cr.save()
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.translate(PAD, PAD)
    for radius in range(9, 0, -1):
        capsule(cr, -radius, 2-radius, WIDTH+2*radius, HEIGHT+2*radius)
        cr.set_source_rgba(.02, .01, .06, .008 * (10-radius))
        cr.fill()
    capsule(cr, .5, .5, WIDTH-1, HEIGHT-1)
    cr.set_source_rgba(.105, .10, .145, .98)
    cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, .19)
    cr.set_line_width(1)
    cr.stroke()

    cy = HEIGHT / 2
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if summary is not None:
        words, elapsed, seconds = summary
        cr.set_source_rgb(.47, .91, .74)
        cr.set_line_width(2.7)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.move_to(18, cy)
        cr.line_to(24, cy + 5)
        cr.line_to(34, cy - 6)
        cr.stroke()
        duration = f"{seconds:.1f} s" if seconds < 60 else f"{int(seconds)//60}:{int(seconds)%60:02}"
        count = "1 word" if words == 1 else f"{words} words"
        text(cr, f"{count} · {duration} audio", 46, "Adwaita Sans Bold 13px", (.98, .97, 1), 15)
        text(cr, f"Transcribed in {elapsed:.2f} s", 46, "Adwaita Sans 12px", (.81, .79, .89), 31)
        cr.restore()
        return
    if busy or starting:
        cr.set_line_width(2.8)
        cr.set_source_rgba(.72, .60, 1, .24)
        cr.arc(27, cy, 8, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(.74, .64, 1)
        cr.arc(27, cy, 8, phase, phase + 2.4)
        cr.stroke()
    else:
        cr.set_source_rgb(1, .44, .55)
        cr.set_line_width(2.8)
        for i, base in enumerate((2, 5, 8, 4, 2)):
            height = base * .65 + levels[i] * 7
            x = 17 + i * 5
            cr.move_to(x, cy - height)
            cr.line_to(x, cy + height)
            cr.stroke()

    text(cr, "Starting…" if starting else ("Transcribing" if busy else "Listening"), 49, "Adwaita Sans Bold 14px", (.98, .97, 1))
    cr.set_source_rgba(1, 1, 1, .17)
    cr.rectangle(149, 15, 1, 16)
    cr.fill()
    text(cr, f"{elapsed//60:02}:{elapsed%60:02}", 161, "Adwaita Mono 13px", (.81, .79, .89))
    cr.restore()


class FloatingWindow(Gtk.Window):
    """Shared non-focusing popup, drag handling and monitor-relative placement."""
    def __init__(self, title, width, height, position_path):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_title(title)
        self.width, self.height = width, height
        self.position_path = position_path
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.set_decorated(False)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_app_paintable(True)
        self.set_resizable(False)
        visual = self.get_screen().get_rgba_visual()
        if not visual:
            raise RuntimeError("A transparent display is required")
        self.set_visual(visual)
        self.set_size_request(width + PAD*2, height + PAD*2)
        self.saved = read_position(position_path)
        self.drag = None
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.connect("realize", self.prepare_input)
        self.connect("button-press-event", self.press)
        self.connect("motion-notify-event", self.motion)
        self.connect("button-release-event", self.release)
        self.connect("grab-broken-event", self.end_drag)
        self.get_screen().connect("monitors-changed", self.position_on_monitor)
        self.position_on_monitor()

    def position_on_monitor(self, *_):
        self.end_drag()
        display = self.get_display()
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        if not monitors:
            return
        pointer = display.get_default_seat().get_pointer()
        _, x, y = pointer.get_position()
        fallback = display.get_monitor_at_point(x, y) or display.get_primary_monitor() or monitors[0]
        left, top = restored_position(monitors, fallback, self.saved, self.width, self.height)
        self.move(left - PAD, top - PAD)

    def prepare_input(self, *_):
        # The visible pill is the handle. Leave its shadow and corners click-through.
        region = cairo.Region()
        r = self.height / 2
        for row in range(self.height):
            inset = round(r - math.sqrt(r*r - (row + .5 - r)**2))
            region.union(cairo.RectangleInt(PAD + inset, PAD + row, self.width - 2*inset, 1))
        self.input_shape_combine_region(region)
        self.cursor("grab")

    def cursor(self, name):
        if self.get_window():
            self.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))

    def press(self, _, event):
        if event.button != 1:
            return False
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            self.saved = None
            write_position(None, self.position_path)
            self.position_on_monitor()
        elif event.type == Gdk.EventType.BUTTON_PRESS:
            self.drag = (event.x_root, event.y_root, event.x, event.y)
            self.moved = False
            self.cursor("grabbing")
        return True

    def motion(self, _, event):
        if self.drag is None:
            return False
        start_x, start_y, offset_x, offset_y = self.drag
        if not self.moved and math.hypot(event.x_root-start_x, event.y_root-start_y) < 3:
            return True
        self.moved = True
        self.move(round(event.x_root - offset_x), round(event.y_root - offset_y))
        return True

    def release(self, _, event):
        if self.drag is None or event.button != 1:
            return False
        self.motion(None, event)
        if self.moved:
            _, _, offset_x, offset_y = self.drag
            monitor = self.get_display().get_monitor_at_point(int(event.x_root), int(event.y_root))
            if monitor:
                self.saved = saved_position(monitor, round(event.x_root-offset_x) + PAD,
                                            round(event.y_root-offset_y) + PAD, self.width, self.height)
                write_position(self.saved, self.position_path)
        self.position_on_monitor()
        return True

    def end_drag(self, *_):
        self.drag = None
        self.cursor("grab")
        return False


class Indicator(FloatingWindow):
    def __init__(self):
        super().__init__("Murmur status", WIDTH, HEIGHT, POSITION)
        self.connect("draw", self.draw_status)
        self.busy = self.starting = False
        self.spin_id = self.dismiss_id = 0
        self.eof = False
        self.summary = None
        self.elapsed = 0
        self.levels = [0.0] * 5
        self.partial = b""
        self.animations = self.get_settings().get_property("gtk-enable-animations")
        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT,
                          GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.on_status)

    def draw_status(self, _, cr):
        phase = time.monotonic() * 7 if self.animations else -1.6
        paint(cr, self.busy, self.elapsed, self.levels, phase, self.summary, self.starting)
        return True

    def spin(self):
        if not (self.busy or self.starting):
            self.spin_id = 0
            return False
        self.queue_draw()
        return True

    def dismiss(self):
        self.dismiss_id = 0
        self.hide()
        self.end_drag()
        self.summary = None
        self.levels = [0.0] * 5
        if self.eof:
            Gtk.main_quit()
        return False

    def on_status(self, _, condition):
        chunk = os.read(0, 4096) if condition & GLib.IO_IN else b""
        if not chunk:
            self.eof = True
            if not self.dismiss_id:
                Gtk.main_quit()
            return False
        *lines, self.partial = (self.partial + chunk).split(b"\n")
        for line in lines:
            if self.dismiss_id:
                GLib.source_remove(self.dismiss_id)
                self.dismiss_id = 0
            self.busy = self.starting = False
            if line == b"hide":
                self.dismiss()
                continue
            if not self.get_visible():
                self.position_on_monitor()
                self.show_all()
            if line.startswith(b"done "):
                _, words, took, seconds = line.split()
                self.summary = int(words), float(took), float(seconds)
                self.dismiss_id = GLib.timeout_add(1550, self.dismiss)
            else:
                state, seconds, level = line.split()
                self.summary = None
                self.elapsed = int(seconds)
                self.levels = [float(level)] + self.levels[:-1]
                self.busy = state == b"transcribing"
                self.starting = state == b"starting"
                if (self.busy or self.starting) and self.animations and not self.spin_id:
                    self.spin_id = GLib.timeout_add(33, self.spin)
            self.queue_draw()
        return True


if __name__ == "__main__":
    GLib.set_prgname("murmur-indicator")
    indicator = Indicator()
    Gtk.main()
