#!/usr/bin/python3 -B
"""Murmur — local GNOME dictation."""
import os
import subprocess
import sys

APP_ID = "io.github.user9091.murmur"


def forward_shortcut():
    """Ask a running Murmur to handle the key without loading a second GTK app."""
    try:
        reply = subprocess.run(
            ["gdbus", "call", "--session", "--dest", APP_ID, "--object-path",
             "/" + APP_ID.replace(".", "/"), "--method", "org.gtk.Actions.Activate",
             "global-shortcut", "[]", "{}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return reply.returncode == 0
    except OSError:
        return False


def launch_popup(script, *args):
    if not os.environ.get("DISPLAY"):
        return None
    env = dict(os.environ, GDK_BACKEND="x11", NO_AT_BRIDGE="1")
    for name in ("DESKTOP_STARTUP_ID", "XDG_ACTIVATION_TOKEN"):
        env.pop(name, None)
    try:
        helper = os.path.join(os.path.dirname(os.path.realpath(__file__)), script)
        return subprocess.Popen(["/usr/bin/python3", "-B", helper, *args], stdin=subprocess.PIPE,
                                bufsize=0, env=env)
    except OSError:
        return None


# On a cold launch, give immediate startup feedback while GTK 4 loads.
# "Listening" is sent only after shortcut validation and the first audio block.
early_indicator = None
if __name__ == "__main__" and sys.argv[1:] == ["--toggle"] and not os.path.exists("/.flatpak-info"):
    if forward_shortcut():
        sys.exit(0)
    early_indicator = launch_popup("indicator.py")
    if early_indicator:
        try:
            early_indicator.stdin.write(b"starting 0 0\n")
        except OSError:
            early_indicator.stdin.close()
            early_indicator = None

import json
import math
import shutil
from pathlib import Path
import threading
import time

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from engine import SANDBOXED, Engine, Recording, ROOT, LANGUAGES, MODELS, MODEL_LANGUAGES
import shortcut
import hold
import insertion
import clipboard
import history
import caption_style
from settings_ui import Settings

CONFIG = Path(GLib.get_user_config_dir()) / "murmur-dictation" / "preferences.json"
CENTER = Gtk.Align.CENTER


def label(text, style="", **kw):
    widget = Gtk.Label(label=text, **kw)
    for c in style.split():
        widget.add_css_class(c)
    return widget


def box(*children, gap=8, vertical=False, **kw):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                spacing=gap, **kw)
    for child in children:
        b.append(child)
    return b


def icon(name, size=16):
    return Gtk.Image(icon_name=name + "-symbolic", pixel_size=size)


def button(name, tip, clicked):
    b = Gtk.Button(child=icon(name), tooltip_text=tip, valign=CENTER)
    b.add_css_class("flat")
    b.connect("clicked", lambda *_: clicked())
    return b


def read_prefs():
    prefs = {"model": MODELS[0], "whistle_language": "", "language": "English", "copy": True, "mic": "", "mic_name": "",
             "terms": "", "use_terms": True, "preserve": True, "stats": True, "history": False,
             "captions": caption_style.DEFAULTS.copy()}
    try:
        data = json.loads(CONFIG.read_text())
        if isinstance(data, dict):
            for key, default in prefs.items():
                if isinstance(data.get(key), type(default)):
                    prefs[key] = data[key]
    except (OSError, ValueError):
        pass
    prefs["captions"] = caption_style.validated(prefs["captions"])
    if prefs["language"] not in LANGUAGES:
        prefs["language"] = "English"
    if prefs["model"] not in MODELS:
        prefs["model"] = MODELS[0]
    if prefs["whistle_language"] not in MODEL_LANGUAGES["Whistle"]:
        previous = prefs["language"]
        prefs["whistle_language"] = (previous if previous in MODEL_LANGUAGES["Whistle"]
                                     else "Auto-detect")
    return prefs


def duration(seconds, precision=1):
    if seconds < 60:
        return f"{seconds:.{precision}f} s" if seconds >= .01 else "<0.01 s"
    minutes, seconds = divmod(round(seconds), 60)
    return f"{minutes}:{seconds:02}"


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Murmur", default_width=478, default_height=620)
        self.add_css_class("murmur")
        self.app = app
        self.set_icon_name(APP_ID)
        self.connect("close-request", self.closing)
        self.toast_area = Adw.ToastOverlay()
        self.set_content(self.toast_area)
        self.toast = None
        self.prefs = read_prefs()
        self.switching_model = False
        self.names = list(MODEL_LANGUAGES[self.prefs["model"]])
        self.hold_mode = shortcut.settings()[2]
        self.recording_keys = False
        self.local_down = False
        self.local_source = None
        self.tip_keys = Gtk.ShortcutLabel(halign=Gtk.Align.END, valign=CENTER)
        self.tip_text = label("", "tip-text", xalign=0, wrap=True, max_width_chars=52)
        tip_title = "Use text in other apps" if SANDBOXED else "Dictate in other apps"
        tip_heading = box(icon("input-keyboard"), label(tip_title, "heading",
                          xalign=0, hexpand=True), self.tip_keys)
        tip = box(tip_heading, self.tip_text, vertical=True, gap=6, margin_bottom=17)
        tip.add_css_class("dictation-tip")
        self.header = self.make_header()
        self.meter = Gtk.DrawingArea(content_height=124, hexpand=True)
        self.meter.set_draw_func(self.draw_meter)
        self.levels = [0.0] * 40
        self.record = Gtk.Button(halign=CENTER, valign=CENTER)
        self.record.add_css_class("recorder")
        self.record.connect("clicked", self.mic_clicked)
        gesture = Gtk.GestureClick(button=1)
        gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        gesture.connect("pressed", self.mic_pressed)
        gesture.connect("released", lambda *_: self.local_stop("mic"))
        gesture.connect("cancel", lambda *_: self.local_stop("mic"))
        self.record.add_controller(gesture)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key_press)
        keys.connect("key-released", self.key_release)
        self.add_controller(keys)
        self.connect("notify::is-active", self.focus_changed)
        hero = Gtk.Overlay(child=self.meter)
        hero.add_overlay(self.record)
        self.state = label("", "state")
        self.detail = label("", "detail")
        self.status = box(self.state, self.detail, vertical=True, gap=5, margin_bottom=14)
        sheet = self.make_sheet()
        self.lang = Gtk.DropDown.new_from_strings(self.names)
        self.lang.set_selected(self.names.index(self.prefs[self.language_key()]))
        self.lang.set_enable_search(True)
        self.lang.add_css_class("language")
        self.lang.set_tooltip_text("Spoken language")
        self.lang.connect("notify::selected", self.save)
        self.auto = Gtk.Switch(active=bool(self.prefs.get("copy", True)), valign=CENTER)
        self.auto.set_tooltip_text("Copy each new dictation to the clipboard when you stop")
        self.auto.connect("notify::active", self.save)
        auto_label = label("Auto-copy", "foot", mnemonic_widget=self.auto)
        self.captions_process = None
        self.captions_label = label("Live captions")
        self.captions_button = Gtk.Button(
            child=box(icon("media-view-subtitles"), self.captions_label, gap=6),
            valign=CENTER, visible=not SANDBOXED)
        self.captions_button.add_css_class("captions")
        self.captions_button.connect("clicked", self.toggle_captions)
        self.captions_button.set_tooltip_text("Show subtitles for system audio  (Ctrl+L)")
        footer = box(self.lang, Gtk.Box(hexpand=True), self.captions_button,
                     Gtk.Box(hexpand=True), auto_label, self.auto,
                     margin_end=5, margin_top=8, margin_bottom=7)
        body = box(hero, self.status, sheet, footer, tip, vertical=True, gap=6,
                   margin_start=20, margin_end=20)
        self.toast_area.set_child(box(self.header, body, vertical=True, gap=0))
        self.theme = Adw.StyleManager.get_default()
        self.theme.connect("notify::dark", self.appearance)
        self.appearance()
        self.mode("idle")
        self.set_focus(self.record)

    def appearance(self, *_):
        self.dark = self.theme.get_dark()
        (self.add_css_class if self.dark else self.remove_css_class)("dark")
        self.meter.queue_draw()

    def make_header(self):
        bar = Adw.HeaderBar()
        bar.set_title_widget(Gtk.Box())
        logo = Gtk.Image.new_from_file(str(ROOT / "Murmur.svg"))
        logo.set_pixel_size(28)
        bar.pack_start(box(logo, label("Murmur", "brand"), margin_start=5))
        self.model = Gtk.DropDown.new_from_strings(MODELS)
        self.model.set_selected(MODELS.index(self.prefs["model"]))
        self.model.set_tooltip_text("Speech model")
        self.model.update_property([Gtk.AccessibleProperty.LABEL], ["Speech model"])
        self.model.add_css_class("model-picker")
        self.model.connect("notify::selected", self.choose_model)
        if len(MODELS) > 1:
            bar.pack_start(self.model)
        else:
            badge = label(MODELS[0], "model-badge", valign=CENTER)
            badge.set_tooltip_text("Installed speech model")
            bar.pack_start(badge)
        self.open_button = button("document-open", "Transcribe an audio file  (Ctrl+O)", self.open_audio)
        self.settings_window = None
        self.history_window = None
        self.history_button = button("document-open-recent", "Transcription history  (Ctrl+H)", self.open_history)
        self.history_button.update_property([Gtk.AccessibleProperty.LABEL], ["Transcription history"])
        self.gear = button("emblem-system", "Settings", self.open_settings)
        self.gear.update_property([Gtk.AccessibleProperty.LABEL], ["Settings"])
        self.shortcut = Gtk.Switch(valign=CENTER, active=bool(shortcut.active()), sensitive=shortcut.available())
        self.shortcut.connect("state-set", self.set_shortcut)
        self.keyhint = Gtk.ShortcutLabel(halign=CENTER, hexpand=True)
        self.key_text()
        self.edit_key = Gtk.Button(child=box(self.keyhint, icon("document-edit"), gap=12),
                                   tooltip_text="Record a new shortcut", valign=CENTER)
        self.edit_key.add_css_class("key-edit")
        self.edit_key.connect("clicked", self.record_shortcut)
        self.tap = Gtk.ToggleButton(label="Tap to speak", hexpand=True)
        self.hold = Gtk.ToggleButton(label="Hold to speak", hexpand=True)
        self.hold.set_group(self.tap)
        (self.hold if self.hold_mode else self.tap).set_active(True)
        self.selector = box(self.tap, self.hold, gap=0, homogeneous=True)
        self.selector.add_css_class("linked")
        self.explanation = label("", "detail", xalign=0, wrap=True)
        self.describe_mode()
        self.hold.connect("toggled", self.choose_mode)
        bar.pack_end(self.gear)
        bar.pack_end(self.history_button)
        bar.pack_end(self.open_button)
        return bar

    def toggle_captions(self, *_):
        if self.captions_process:
            self.stop_captions()
            return
        if SANDBOXED:
            return
        if not shutil.which("parec"):
            self.message("Install pulseaudio-utils to caption system audio.")
            return
        model = self.prefs["model"]
        language = self.prefs[self.language_key()]
        process = launch_popup("captions.py", model, language)
        if not process:
            self.message("Live captions need XWayland for the floating window.")
            return
        self.captions_process = process
        self.send_caption_style()
        self.captions_button.add_css_class("active")
        self.captions_label.set_label("Stop captions")
        self.captions_button.set_tooltip_text(f"Stop live captions · {model} · {language}  (Ctrl+L)")

        def check_exit():
            status = process.poll()
            if status is None:
                return True
            process.stdin.close()
            if self.captions_process is process:
                self.captions_process = None
                self.captions_button.remove_css_class("active")
                self.captions_label.set_label("Live captions")
                self.captions_button.set_tooltip_text("Show subtitles for system audio  (Ctrl+L)")
                if status == 2:
                    self.message("Captions stopped. Check your sound output and speech model.")
                elif status:
                    self.message("Could not open live captions. Check XWayland and GTK 3.")
            return False
        GLib.timeout_add(180, check_exit)

    def send_caption_style(self):
        process = self.captions_process
        if process and not process.stdin.closed:
            # Only appearance data goes to the overlay, never the full preferences.
            try:
                process.stdin.write(json.dumps(self.prefs["captions"]).encode() + b"\n")
            except BrokenPipeError:
                pass  # The user closed the popup before check_exit ran.

    def stop_captions(self):
        if self.captions_process:
            self.captions_process.stdin.close()

    def open_history(self):
        if self.app.job or self.settings_active():
            return
        if self.history_window is None:
            self.history_window = history.HistoryWindow(self)
        self.history_window.present()

    def open_settings(self):
        if self.app.job:
            return
        if self.settings_window is None:
            self.settings_window = Settings(self)
        self.key_text()
        self.settings_window.present()

    def settings_active(self):
        return self.settings_window is not None and self.settings_window.is_active()

    def key_text(self):
        accel = shortcut.settings()[0]
        self.keyhint.set_accelerator(accel)
        self.tip_keys.set_accelerator(accel)
        self.update_tip()

    def update_tip(self):
        enabled = bool(shortcut.active())
        self.tip_keys.set_visible(enabled)
        if SANDBOXED:
            tip = "Click Copy, then press Ctrl+V in a document, message or other text field."
        elif not enabled:
            tip = "Enable Global shortcut in Settings to paste what you say into text fields in other apps."
        elif self.hold_mode:
            tip = "Click any text field. Hold the shortcut while you speak, then release it to paste your words."
        else:
            tip = "Click any text field. Press the shortcut to start, then press it again to paste your words."
        self.tip_text.set_label(tip)

    def set_shortcut(self, switch, enabled):
        try:
            shortcut.set_active(enabled)
            self.key_text()
        except (GLib.Error, RuntimeError, OSError) as exc:
            self.message(str(exc))
            return True
        return False

    def describe_mode(self):
        self.update_tip()
        if self.hold_mode:
            control = "Ctrl+Space or the microphone button" if SANDBOXED else "the shortcut"
            self.explanation.set_label(f"Hold {control} while speaking. Release to finish.")
        else:
            self.explanation.set_label("Press once to start and again to finish.")

    def choose_mode(self, button):
        value = button.get_active()
        if value == self.hold_mode:
            return
        try:
            accel, code, _ = shortcut.settings()
            if value and self.shortcut.get_active():
                hold.codes_for(accel, code)
                if not any(os.access(k, os.R_OK) for k in hold.keyboards()):
                    raise RuntimeError("Hold mode needs keyboard access for the global shortcut.")
            shortcut.remember(accel, code, value)
        except (OSError, RuntimeError) as exc:
            GLib.idle_add(lambda: (self.hold if self.hold_mode else self.tap).set_active(True))
            self.message(str(exc))
            return
        self.hold_mode = value
        self.describe_mode()
        self.mode("idle")

    def record_shortcut(self, *_):
        if self.app.job or self.recording_keys:
            return
        self.recording_keys = True
        dialog = Adw.Dialog(title="Record shortcut", content_width=368)
        self.key_dialog = dialog
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        save = Gtk.Button(label="Save", sensitive=False)
        save.add_css_class("suggested-action")
        header.pack_start(cancel)
        header.pack_end(save)
        cancel.connect("clicked", lambda *_: dialog.close())
        preview = Gtk.ShortcutLabel(accelerator=shortcut.settings()[0], halign=CENTER)
        preview.add_css_class("record-preview")
        help_text = label("Press a new key combination.", wrap=True, justify=Gtk.Justification.CENTER)
        reset = Gtk.Button(label="Use default shortcut", halign=CENTER)
        reset.add_css_class("flat")
        content = box(preview, help_text, reset, vertical=True, gap=16, margin_start=20,
                      margin_end=20, margin_top=14, margin_bottom=20)
        dialog.set_child(box(header, content, vertical=True, gap=0))
        candidate = None

        def feedback(message, error=False):
            (help_text.add_css_class if error else help_text.remove_css_class)("error")
            help_text.set_label(message)

        def select(accel, code):
            nonlocal candidate
            candidate = None
            save.set_sensitive(False)
            preview.set_accelerator(accel)
            try:
                shortcut.validate(accel)
            except RuntimeError as exc:
                feedback(str(exc), True)
                return
            candidate = (accel, code)
            save.set_sensitive(True)
            feedback("Press Enter to save or Esc to cancel.")

        def apply(*_):
            if candidate is None:
                return
            try:
                shortcut.change(*candidate, self.hold_mode)
            except (GLib.Error, RuntimeError, OSError) as exc:
                feedback(str(exc), True)
                return
            self.key_text()
            dialog.close()
            self.message("Shortcut saved")

        def capture(key, code, mods):
            nonlocal candidate
            if key == Gdk.KEY_Escape:
                dialog.close()
            elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not (mods & shortcut.MASK):
                apply()
            elif key not in (Gdk.KEY_Control_L, Gdk.KEY_Control_R, Gdk.KEY_Shift_L, Gdk.KEY_Shift_R,
                             Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_Super_L, Gdk.KEY_Super_R,
                             Gdk.KEY_Meta_L, Gdk.KEY_Meta_R, Gdk.KEY_ISO_Level3_Shift):
                try:
                    select(shortcut.from_event(key, mods), code)
                except RuntimeError as exc:
                    candidate = None
                    save.set_sensitive(False)
                    feedback(str(exc), True)

        def closed(*_):
            self.recording_keys = False
            self.key_dialog = self.capture_shortcut = None

        self.capture_shortcut = capture
        recorder = Gtk.EventControllerKey()
        recorder.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        recorder.connect("key-pressed", self.key_press)
        dialog.add_controller(recorder)
        reset.connect("clicked", lambda *_: select(shortcut.ACCEL, None))
        save.connect("clicked", apply)
        dialog.connect("closed", closed)
        dialog.present(self.settings_window or self)

    def key_press(self, controller, key, code, mods):
        if self.recording_keys:
            self.capture_shortcut(key, code, mods)
            return True
        if key != Gdk.KEY_space or (mods & shortcut.MASK) != Gdk.ModifierType.CONTROL_MASK:
            return False
        if not self.local_down:
            self.local_down = True
            if self.hold_mode and not self.app.job:
                self.local_source = "key"
            self.app.toggle()
        return True

    def key_release(self, controller, key, code, mods):
        if key in (Gdk.KEY_space, Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self.local_down = False
            self.local_stop("key")

    def focus_changed(self, *_):
        if not self.is_active():
            self.local_down = False
            if self.local_source:
                self.local_stop(self.local_source)

    def mic_clicked(self, *_):
        if not self.hold_mode or self.app.job:
            self.app.toggle()

    def mic_pressed(self, gesture, count, x, y):
        if self.hold_mode and not self.app.job:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.local_source = "mic"
            self.app.toggle()

    def local_stop(self, source):
        if self.local_source == source:
            self.local_source = None
            if self.app.job and not self.app.job.stop.is_set():
                self.app.toggle()

    def make_sheet(self):
        self.buffer = Gtk.TextBuffer(enable_undo=True)
        self.editor = Gtk.TextView(buffer=self.buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                   pixels_below_lines=4, top_margin=2, bottom_margin=10,
                                   left_margin=17, right_margin=17)
        self.editor.update_property([Gtk.AccessibleProperty.LABEL], ["Transcript"])
        scroll = Gtk.ScrolledWindow(child=self.editor, min_content_height=105, vexpand=True,
                                    hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.placeholder = label("Your words will appear here…", "placeholder",
                                 halign=Gtk.Align.START, valign=Gtk.Align.START,
                                 margin_start=17, margin_top=2, can_target=False)
        overlay = Gtk.Overlay(child=scroll, margin_top=13, margin_bottom=5)
        overlay.add_overlay(self.placeholder)
        self.export = button("document-save-as", "Save transcript  (Ctrl+S)", self.save_text)
        self.clear = button("user-trash", "Clear transcript", self.clear_text)
        self.copy = Gtk.Button(child=box(icon("edit-copy"), label("Copy"), gap=6), valign=CENTER,
                               tooltip_text="Copy full transcript  (Ctrl+Shift+C)")
        self.copy.add_css_class("copy")
        self.copy.connect("clicked", lambda *_: self.app.copy_text(self.text()))
        self.counter = label("", "detail small", xalign=0, hexpand=True)
        row = box(label("Transcript", "heading"), self.counter, self.export, self.clear, self.copy, gap=5,
                  margin_start=17, margin_end=11, margin_top=10, margin_bottom=10)
        divider = Gtk.Separator(margin_start=16, margin_end=16)
        divider.add_css_class("divider")
        self.stat_text = label("", xalign=0, wrap=True, hexpand=True)
        self.stats = box(icon("preferences-system-time", 15), self.stat_text, gap=7,
                         margin_start=17, margin_end=15, margin_bottom=13, margin_top=5,
                         visible=False)
        self.stats.add_css_class("metrics")
        self.last_stats = None
        panel = box(row, divider, overlay, self.stats, vertical=True, gap=0)
        panel.add_css_class("sheet")
        self.buffer.connect("changed", self.updated)
        return panel

    def set_preference(self, key, value):
        self.prefs[key] = value
        self.save()
        if key == "captions":
            self.send_caption_style()
        if key == "stats":
            self.show_stats(self.last_stats)

    def show_stats(self, stats):
        self.last_stats = stats
        if stats:
            audio, elapsed, words, file = stats
            count = "1 word" if words == 1 else f"{words:,} words"
            when = "to transcribe" if file else "to finish"
            self.stat_text.set_label(f"{duration(audio)} audio   ·   {duration(elapsed, 2)} {when}   ·   {count}")
            self.stats.set_tooltip_text("Last file, including decoding" if file else
                                        "Last recording. Finish time runs from stop to final text.")
        self.stats.set_visible(bool(stats and self.prefs["stats"]))

    def language_key(self):
        return "whistle_language" if self.prefs["model"] == "Whistle" else "language"

    def choose_model(self, control, *_):
        index = control.get_selected()
        if index >= len(MODELS) or MODELS[index] == self.prefs["model"]:
            return
        self.switching_model = True
        try:
            self.prefs["model"] = MODELS[index]
            self.names = list(MODEL_LANGUAGES[self.prefs["model"]])
            self.lang.set_model(Gtk.StringList.new(self.names))
            self.lang.set_selected(self.names.index(self.prefs[self.language_key()]))
        finally:
            self.switching_model = False
        self.save()

    def save(self, *_):
        if self.switching_model or self.lang.get_selected() >= len(self.names):
            return
        self.prefs[self.language_key()] = self.names[self.lang.get_selected()]
        self.prefs["copy"] = self.auto.get_active()
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            tmp = CONFIG.with_suffix(".tmp")
            with tmp.open("w") as out:
                os.fchmod(out.fileno(), 0o600)
                json.dump(self.prefs, out, ensure_ascii=False)
            tmp.replace(CONFIG)
        except OSError:
            self.message("Could not save preferences.")

    def message(self, text):
        if self.history_window and self.history_window.get_visible():
            self.history_window.toast.add_toast(Adw.Toast.new(text))
            return
        if self.settings_window and self.settings_window.get_visible():
            self.settings_window.add_toast(Adw.Toast.new(text))
            return
        if self.toast:
            self.toast.dismiss()
        self.toast = Adw.Toast.new(text)
        self.toast.set_timeout(3)
        self.toast_area.add_toast(self.toast)

    def open_audio(self):
        if self.app.job:
            return
        dialog = Gtk.FileDialog(title="Transcribe audio")
        def chosen(dialog, response):
            try:
                path = dialog.open_finish(response).get_path()
                if path:
                    self.app.start(path=path)
                else:
                    self.message("Select a local audio file.")
            except GLib.Error:
                pass
        dialog.open(self, None, chosen)

    def save_text(self, *_):
        if self.app.job or not self.buffer.get_char_count():
            return
        content = self.text()
        def chosen(dialog, response):
            try:
                file = dialog.save_finish(response)
                file.replace_contents(content.encode(), None, False, Gio.FileCreateFlags.PRIVATE, None)
                self.message("Transcript saved")
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.message("Could not save the transcript.")
        Gtk.FileDialog(title="Save transcript", initial_name="Transcript.txt").save(self, None, chosen)

    def updated(self, *_):
        n = self.buffer.get_char_count()
        self.placeholder.set_visible(n == 0)
        if n == 0 and not self.app.job:
            self.show_stats(None)
        self.copy.set_sensitive(n > 0)
        self.counter.set_label(("1 character" if n == 1 else f"{n:,} characters") if n else "")
        for b in (self.export, self.clear):
            b.set_sensitive(n > 0 and not self.app.job)

    def text(self):
        return self.buffer.get_text(*self.buffer.get_bounds(), True)

    def show_text(self, text):
        self.buffer.set_text(text)
        self.editor.scroll_to_mark(self.buffer.get_insert(), 0, True, 0, 1)

    def clear_text(self):
        self.buffer.delete(*self.buffer.get_bounds())
        self.message("Transcript cleared · Ctrl+Z to undo")
        self.editor.grab_focus()

    def mode(self, state):
        idle = state == "idle"
        waiting = state == "finishing"
        for b in (self.open_button, self.lang, self.gear, self.history_button):
            b.set_sensitive(idle)
        self.model.set_sensitive(idle and len(MODELS) > 1)
        self.editor.set_editable(idle)
        self.editor.set_cursor_visible(idle)
        self.updated()
        self.record.set_sensitive(not waiting)
        if idle:
            self.record.remove_css_class("on")
            self.record.set_child(icon("audio-input-microphone", 34))
            self.state.set_label("Hold to speak" if self.hold_mode else "Start dictation")
            self.local_source = None
            self.detail.set_label("Hold the mic or Ctrl + Space" if self.hold_mode else
                                  "Click the mic or press Ctrl + Space")
            self.record.set_tooltip_text("Hold to speak" if self.hold_mode else "Start dictation")
            self.levels = [0.0] * 40
        elif waiting:
            self.state.set_label("Finishing…")
            self.detail.set_label("Refining transcript")
            self.record.set_child(Gtk.Spinner(spinning=True, width_request=30, height_request=30))
        else:
            self.record.add_css_class("on")
            self.record.set_child(icon("media-playback-stop", 34))
            self.state.set_label("Transcribing file…" if state == "file" else "Starting microphone…")
            self.record.set_tooltip_text("Cancel import" if state == "file" else "Stop dictation")
            self.tick()
        self.meter.queue_draw()

    def tick(self):
        job = self.app.job
        if not job or job.stop.is_set() or job.cancel.is_set():
            return False
        t = int(job.seconds)
        hint = "Esc to cancel" if job.path else "Ctrl + Space to stop"
        if self.hold_mode and not job.path:
            hint = "Release to finish"
        self.detail.set_label(f"{t//60:02}:{t%60:02}   ·   {hint}")
        self.levels = [job.level] + self.levels[:-1]
        self.meter.queue_draw()
        return True

    def draw_meter(self, area, cr, width, height):
        cr.set_line_width(3.6)
        cr.set_line_cap(1)
        n = max(1, int((width/2 - 62) / 7.6))
        active = bool(self.app.job)
        color = (1, .42, .51) if active else ((.72, .61, 1) if self.dark else (.47, .32, .88))
        for side in (-1, 1):
            for i in range(n):
                f = i / n
                x = width/2 + side*(63 + 7.6*i)
                if active:
                    h = 2 + 40*self.levels[min(i, 39)]*(1-f**3)
                else:
                    h = 1 + (1-f)**.6 * (6 + 18*math.sin(i*.49 + side*.7)**2) * (.77+.23*math.cos(i*2.1))
                cr.set_source_rgba(*color, (.82 if active else .65)*(1-.87*f))
                cr.move_to(x, height/2-h)
                cr.line_to(x, height/2+h)
                cr.stroke()

    def closing(self, *_):
        self.stop_captions()
        if self.history_window:
            self.history_window.destroy()
            self.history_window = None
        if self.settings_window:
            self.settings_window.destroy()
            self.settings_window = None
        if self.app.job:
            self.app.cancel()
        self.set_visible(False)
        self.app.closing = True
        self.app.exit_when_hidden()
        return True


class StatusOverlay:
    """Isolate the GTK 3 popup from the GTK 4 app and keep its lifetime tied to stdin."""
    def __init__(self):
        global early_indicator
        self.process = early_indicator or launch_popup("indicator.py")
        early_indicator = None
        self.summarized = False
        if self.process:
            os.set_blocking(self.process.stdin.fileno(), False)

    def send(self, line):
        if self.process and self.process.poll() is None:
            try:
                return self.process.stdin.write(line.encode()) is not None
            except OSError:
                pass
        self.close()
        return False

    def update(self, job):
        self.summarized = False
        state = "transcribing" if job.stop.is_set() else ("listening" if job.ready.is_set() else "starting")
        return self.send(f"{state} {int(job.seconds)} {job.level:.3f}\n")

    def summary(self, job):
        self.summarized = self.send(f"done {job.word_count} {job.elapsed:.2f} {job.seconds:.1f}\n")

    def park(self):
        if not self.summarized:
            self.send("hide\n")

    def close(self):
        process, self.process = self.process, None
        if process:
            process.stdin.close()
            threading.Thread(target=process.wait, daemon=True).start()


class Murmur(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = self.engine = self.job = None
        self.quick = False
        self.external = False
        self.release_check = None
        self.overlay = self.standby = None
        self.idle_timer = 0
        self.closing = False

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_path(str(ROOT / "style.css"))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                   Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for action, accel, callback in (
                ("show", "<Control>m", self.activate),
                ("toggle", None, self.toggle),
                ("global-shortcut", None, self.handle_shortcut),
                ("cancel", "Escape", self.cancel),
                ("import", "<Control>o", lambda: self.window.open_audio()),
                ("captions", "<Control>l", lambda: self.window.toggle_captions()),
                ("history", "<Control>h", lambda: self.window.open_history()),
                ("save", "<Control>s", lambda: self.window.save_text()),
                ("copy", "<Control><Shift>c", lambda: self.copy_text(self.window.text())),
                ("close", "<Control>w", lambda: self.window.close())):
            act = Gio.SimpleAction.new(action, None)
            act.connect("activate", lambda *_, cb=callback: cb())
            self.add_action(act)
            if accel:
                self.set_accels_for_action("app." + action, [accel])

    def ensure_window(self):
        if not self.window:
            self.window = Window(self)

    def do_activate(self):
        self.ensure_window()
        self.window.present()
        self.closing = False
        GLib.idle_add(self.prime_overlay)

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        self.ensure_window()
        if args == ["--toggle"] and not SANDBOXED:
            self.handle_shortcut()
        else:
            self.activate()
        return 0

    def handle_shortcut(self):
        if SANDBOXED:
            return
        self.ensure_window()
        if (not self.window.recording_keys and not self.window.settings_active()
                and not (self.window.history_window and self.window.history_window.is_active())):
            self.global_trigger()

    def prime_overlay(self):
        if not self.standby and not self.overlay and shortcut.active():
            self.standby = StatusOverlay()
        return False

    def global_trigger(self):
        accel, code, hold_mode = shortcut.settings()
        if not hold_mode:
            self.toggle(quick=True)
            return
        # Ignore repeated activations while the keys remain down.
        if self.job:
            return
        try:
            self.release_check = hold.ReleaseCheck(accel, code)
            pressed, _ = self.release_check.state()
        except RuntimeError as exc:
            self.close_check()
            self.notify("Murmur", str(exc))
            self.exit_when_hidden()
            return
        if not pressed:
            # A tap can be over before GNOME has finished launching the app.
            self.close_check()
            self.notify("Murmur", "Keep the shortcut held while you speak.")
            self.exit_when_hidden()
            return
        self.start(quick=True)
        job = self.job

        def watch_release():
            if self.job is not job or job.stop.is_set() or job.cancel.is_set():
                return False
            try:
                down, _ = self.release_check.state()
            except RuntimeError:
                self.toggle(timeout=True)
                return False
            if not down:
                self.toggle()
                return False
            return True
        GLib.timeout_add(24, watch_release)

    def close_check(self):
        if self.release_check:
            self.release_check.close()
            self.release_check = None

    def notify(self, title, body, recording=False):
        notification = Gio.Notification.new(title)
        notification.set_body(body)
        notification.set_default_action("app.show")
        if recording:
            if self.overlay:
                notification.set_priority(Gio.NotificationPriority.LOW)
            notification.add_button("Stop and insert", "app.toggle")
            notification.add_button("Cancel", "app.cancel")
        self.send_notification("dictation", notification)

    def hide_overlay(self):
        if self.overlay:
            self.overlay.park()
            if self.overlay.process:
                self.standby = self.overlay
            self.overlay = None

    def show_listening(self):
        hint = ("Release the shortcut to insert text at the cursor." if self.release_check
                else "Press the shortcut again to insert text at the cursor.")
        self.notify("Murmur is listening", hint, True)

    def exit_when_hidden(self):
        if self.window.get_visible() or self.job:
            return
        if self.closing or not self.quick or not shortcut.active():
            self.quit()
            return
        # Keep only a shortcut-launched session warm between nearby phrases.
        # No live input device or recording thread remains during this period.
        if self.idle_timer:
            GLib.source_remove(self.idle_timer)
        def expire():
            self.idle_timer = 0
            if not self.job and not self.window.get_visible():
                self.quit()
            return False
        self.idle_timer = GLib.timeout_add_seconds(180, expire)

    def copy_text(self, content):
        if not content:
            return False
        if not SANDBOXED and "Wayland" in Gdk.Display.get_default().__class__.__name__:
            # A separate selection owner keeps the clipboard available after exit.
            try:
                subprocess.run(["wl-copy", "--type", "text/plain;charset=utf-8"], input=content.encode(),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=3)
                if self.window.get_visible() and not (self.job and self.external):
                    self.window.message("Copied to clipboard")
                return True
            except (OSError, subprocess.SubprocessError):
                if not self.window.is_active():
                    if self.job and self.external:
                        return False
                    self.window.present()
                    self.window.message("Clipboard unavailable. Use Copy to try again.")
                    return False
        elif not self.window.get_visible():
            self.window.present()
        self.window.get_clipboard().set(content)
        self.window.message("Copied to clipboard")
        return True

    def toggle(self, quick=False, *, timeout=False):
        if not self.job:
            self.start(quick=quick)
        elif self.job.path:
            self.cancel()
        elif not self.job.stop.is_set():
            self.job.finish()
            if self.quick:
                if self.overlay and self.overlay.update(self.job):
                    self.withdraw_notification("dictation")
                else:
                    self.hide_overlay()
                    self.notify("Murmur", "Transcribing…")
            self.window.mode("finishing")
            # Only an explicit stop should insert into another application.
            if self.external and not timeout and not self.window.is_active():
                self.insert = True
                self.target = insertion.focused_app()

    def cancel(self):
        if self.job:
            self.job.cancel.set()
            self.hide_overlay()
            self.window.mode("finishing")

    def start(self, path=None, quick=False):
        if self.job:
            return
        self.quick = quick
        # Decide once. Switching windows mid-dictation must never route a
        # private preview or the final result into Murmur's open document.
        self.external = quick and not self.window.is_active()
        self.insert = False
        self.target = None
        self.before = None if self.external else self.window.text()
        prefs = self.window.prefs
        job = self.job = Recording(prefs[self.window.language_key()], path, prefs["mic"],
                                   prefs["terms"] if prefs["use_terms"] else "", model=prefs["model"])
        if self.idle_timer:
            GLib.source_remove(self.idle_timer)
            self.idle_timer = 0
        if not self.external:
            self.window.stats.set_visible(False)
        start = time.monotonic()
        def tick():
            if self.job is not job or job.stop.is_set() or job.cancel.is_set():
                return False
            if self.overlay and not self.overlay.update(job):
                self.hide_overlay()
                if job.ready.is_set():
                    self.show_listening()
            if quick and time.monotonic() - start > 300:
                self.toggle(timeout=True)
                return False
            return self.window.tick()
        GLib.timeout_add(60, tick)

        def preview(text):
            if not self.external:
                GLib.idle_add(self.preview, job, text)

        def listening():
            if self.job is job and not job.stop.is_set() and not job.cancel.is_set():
                self.window.state.set_label("Listening…")
                if quick:
                    if self.overlay and not self.overlay.update(job):
                        self.hide_overlay()
                    self.show_listening()
            return False

        job.on_ready = lambda: GLib.idle_add(listening)

        def work():
            try:
                if not self.engine:
                    self.engine = Engine()
                result = job.run(self.engine, preview)
                GLib.idle_add(self.complete, job, result, None)
            except Exception as exc:
                GLib.idle_add(self.complete, job, "", str(exc))
        threading.Thread(target=work, daemon=True).start()
        if quick:
            self.overlay, self.standby = self.standby, None
            if not self.overlay or not self.overlay.process or self.overlay.process.poll() is not None:
                self.overlay = StatusOverlay()
            if not self.overlay.update(job):
                self.hide_overlay()
        self.window.mode("file" if path else "live")

    def preview(self, job, text):
        if self.job is job and not job.cancel.is_set():
            self.window.show_text(self.combine(text))

    def combine(self, text):
        if not self.before or not text:
            return self.before or text
        return self.before + ("" if self.before.endswith("\n") else "\n") + text

    def complete(self, job, result, error):
        if job is not self.job:
            return
        cancel = job.cancel.is_set()
        self.history_saved = False
        # Save only the new, finalized passage, before any attempt to copy or paste.
        if result and not cancel and not error and self.window.prefs["history"]:
            try:
                history.remember(result, bool(job.path))
            except history.STORAGE_ERRORS:
                warning = "Could not save this transcription to history."
                if self.external:
                    self.send_notification("history-error", Gio.Notification.new(warning))
                else:
                    self.window.message(warning)
            else:
                self.history_saved = True
                if self.window.history_window:
                    self.window.history_window.refresh()
        if not self.external:
            self.window.show_text(self.before if cancel or error else self.combine(result))
            stats = self.window.last_stats
            if result and not cancel and not error:
                stats = (job.seconds, job.elapsed, job.word_count, bool(job.path))
            self.window.show_stats(stats)
        if cancel:
            message = "Cancelled"
        elif error:
            message = error
        elif not result:
            message = "No speech detected. Check your microphone or language." if not job.path else "No speech detected in this file."
        elif self.quick or self.window.auto.get_active():
            paste = self.insert and not self.window.is_active()
            preserve = (paste and self.window.prefs["preserve"] and
                        "Wayland" in Gdk.Display.get_default().__class__.__name__)
            if not preserve and not self.copy_text(result):
                message = ("Clipboard unavailable. Dictation could not be inserted."
                           if self.external else "Open Murmur to copy your text.")
                message = self.recovery_hint(message)
            elif paste:
                swap = clipboard.Swap(result) if preserve else None
                threading.Thread(target=self.deliver, args=(job, swap), daemon=True).start()
                return
            else:
                if self.overlay and self.window.prefs["stats"]:
                    self.overlay.summary(job)
                message = "Copied to clipboard"
        else:
            message = "Transcription complete"
        self.close_check()
        self.hide_overlay()
        self.job = None
        self.window.mode("idle")
        if self.quick:
            self.notify("Murmur", message)
        if self.window.get_visible() and (not result or cancel or error):
            self.window.message(message)
        self.exit_when_hidden()

    def deliver(self, job, swap):
        sent = False
        warning = None
        try:
            # Never combine a paste with the still-held shortcut.
            ready = True
            check = self.release_check
            if check:
                deadline = time.monotonic() + 2
                try:
                    while not job.cancel.is_set() and check.state()[1]:
                        if time.monotonic() >= deadline:
                            ready = False
                            break
                        time.sleep(.025)
                except RuntimeError:
                    ready = False
            if not job.cancel.is_set():
                if swap:
                    swap.publish()
                if ready:
                    sent = insertion.paste(self.target, job.cancel, swap.owns if swap else None)
                if swap:
                    if sent or job.cancel.is_set():
                        swap.restore()
                    elif not swap.owns():
                        warning = "Clipboard changed. Automatic insertion skipped."
        except clipboard.ClipboardError as exc:
            warning = str(exc)
        except (OSError, subprocess.SubprocessError):
            warning = ("Could not restore the previous clipboard item." if sent else
                       "Clipboard unavailable. Automatic insertion skipped.")
        finally:
            if swap:
                swap.release()
            GLib.idle_add(self.delivered, job, sent, warning)

    def recovery_hint(self, message):
        if self.history_saved:
            return message + " Press Ctrl+H in Murmur to recover the text."
        return message

    def delivered(self, job, sent, warning):
        if self.job is not job:
            return
        self.close_check()
        if sent and self.overlay and self.window.prefs["stats"]:
            self.overlay.summary(job)
        self.hide_overlay()
        self.job = None
        self.window.mode("idle")
        if warning:
            self.notify("Murmur", warning if sent else self.recovery_hint(warning))
        elif sent or job.cancel.is_set():
            self.withdraw_notification("dictation")
        else:
            self.notify("Murmur", self.recovery_hint("Text copied. Automatic insertion skipped."))
        self.exit_when_hidden()

    def do_shutdown(self):
        if self.window:
            self.window.stop_captions()
        self.close_check()
        self.hide_overlay()
        if self.standby:
            self.standby.close()
        if self.job:
            self.job.cancel.set()
        elif self.engine:
            self.engine.close()
        Adw.Application.do_shutdown(self)


if __name__ == "__main__":
    if not MODELS:
        sys.exit("No complete speech model found. Run ./prepare.sh to choose Whistle, TinyASR or both.")
    GLib.set_prgname(APP_ID)
    GLib.set_application_name("Murmur")
    sys.exit(Murmur().run(sys.argv))
