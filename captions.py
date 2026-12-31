"""Live system captions. Runs outside the editor in its own GTK 3 process."""
import json
import os
import sys
import threading

import cairo
import caption_style
from indicator import FloatingWindow, Gdk, GLib, Gtk, PAD, POSITION, text
from engine import CAPTION_PAUSE, Engine, MODELS, MODEL_LANGUAGES, Recording

CAPTION_POSITION = POSITION.with_name("captions-position.json")


class Captions(FloatingWindow):
    def __init__(self, job):
        self.job = job
        self.style = caption_style.DEFAULTS.copy()
        self.pending = b""
        self.layout = None
        self.value = ""
        self.status = "Starting live captions…"
        self.expiry = 0
        self.failed = False
        display = Gdk.Display.get_default()
        width = min([760] + [display.get_monitor(i).get_workarea().width - 24
                             for i in range(display.get_n_monitors())])
        super().__init__("Murmur live captions", width, caption_style.height(self.style), CAPTION_POSITION)
        self.connect("draw", self.paint)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("destroy", self.stop)
        # Closing the editor or losing the parent process also stops capture.
        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT,
                          GLib.IO_HUP | GLib.IO_ERR | GLib.IO_IN, self.read_style)

    def read_style(self, source, condition):
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            return self.stop()
        chunk = os.read(source.fileno(), 4096)
        if not chunk:
            return self.stop()
        *updates, self.pending = (self.pending + chunk).split(b"\n")
        if updates:
            # Coalesce rapid slider changes into one resize and repaint.
            self.style = caption_style.validated(json.loads(updates[-1]))
            self.refresh_layout(resize=True)
        return True

    def refresh_layout(self, resize=False):
        self.layout = caption_style.subtitle_layout(
            self.get_pango_context(), self.value, self.width-92, self.style)
        height = caption_style.height(self.style, self.layout)
        # While speaking, grow for tall scripts without jumping on every word.
        if height > self.height or (resize and height != self.height):
            self.height = height
            self.set_size_request(self.width + 2*PAD, height + 2*PAD)
            self.resize(self.width + 2*PAD, height + 2*PAD)
            self.position_on_monitor()
        self.prepare_input()
        self.queue_draw()

    def bounds(self):
        if self.value:
            return PAD, PAD, self.width, self.height
        width = min(308, self.width)
        return PAD + (self.width - width)//2, PAD + (self.height - 44)//2, width, 44

    def prepare_input(self, *_):
        # Invisible space around the compact listening state belongs to the player.
        x, y, w, h = self.bounds()
        self.input_shape_combine_region(cairo.Region(cairo.RectangleInt(x, y, w, h)))
        self.cursor("grabbing" if self.drag else "grab")

    def over_close(self, event):
        x, y, w, h = self.bounds()
        return abs(event.x - (x + w - 22)) <= 18 and abs(event.y - (y + h/2)) <= 18

    def press(self, widget, event):
        if event.button == 1 and self.over_close(event):
            self.stop()
            return True
        return super().press(widget, event)

    def motion(self, widget, event):
        if not self.drag:
            self.cursor("pointer" if self.over_close(event) else "grab")
        return super().motion(widget, event)

    def paint(self, _, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        x, y, w, h = self.bounds()
        cy = y + h/2
        # The small listening indicator stays readable even at zero opacity.
        opacity = self.style["opacity"] if self.value else 90
        caption_style.background(cr, x, y, w, h, opacity)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgb(.73, .65, 1)
        cr.set_line_width(2.6)
        for i, level in enumerate((3, 7, 4)):
            cr.move_to(x+18+i*5, cy-level)
            cr.line_to(x+18+i*5, cy+level)
            cr.stroke()
        if self.value:
            caption_style.draw_text(cr, self.layout, x+46, cy, self.style)
        else:
            text(cr, self.status, x+45, "Adwaita Sans Semi-Bold 15px", (.97, .96, 1), cy)
        cr.set_source_rgba(1, 1, 1, .74)
        cr.set_line_width(2)
        for direction in (-1, 1):
            cr.move_to(x+w-27, cy-5*direction)
            cr.line_to(x+w-17, cy+5*direction)
        cr.stroke()
        return True

    def ready(self):
        self.status = "Listening to system audio…"
        self.queue_draw()

    def update(self, value):
        if self.expiry:
            GLib.source_remove(self.expiry)
        self.value = " ".join(value.split())
        self.expiry = GLib.timeout_add(int(CAPTION_PAUSE * 1000), self.clear)
        self.refresh_layout()

    def clear(self):
        self.expiry = 0
        self.value = ""
        self.layout = None
        self.prepare_input()
        self.queue_draw()

    def stop(self, *_):
        self.job.cancel.set()
        self.hide()
        Gtk.main_quit()
        return False

    def listen(self):
        engine = Engine(paragraphs=False)
        self.job.on_ready = lambda: GLib.idle_add(self.ready)
        try:
            self.job.run(engine, lambda value: GLib.idle_add(self.update, value))
        except Exception as exc:
            if not self.job.cancel.is_set():
                print(f"Live captions stopped: {exc}", file=sys.stderr)
                self.failed = True
        finally:
            engine.close()
            if not self.job.cancel.is_set():
                GLib.idle_add(self.stop)


if __name__ == "__main__":
    GLib.set_prgname("murmur-captions")
    model, language = sys.argv[1:]
    if model not in MODELS or language not in MODEL_LANGUAGES[model]:
        sys.exit("Choose an installed model and language.")
    window = Captions(Recording(language, model=model, captions=True))
    window.show_all()
    worker = threading.Thread(target=window.listen)
    worker.start()
    Gtk.main()
    window.job.cancel.set()
    worker.join()
    sys.exit(2 if window.failed else 0)
