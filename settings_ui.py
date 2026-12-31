"""A separate settings window sharing the main window's live preferences."""
import math
import threading

import cairo

from gi.repository import Adw, Gdk, GLib, GObject, Gtk

import caption_style
import engine
import history
import shortcut

BIND = GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL


def group(page, title, description=None):
    section = Adw.PreferencesGroup(title=title)
    if description:
        section.set_description(description)
    page.add(section)
    return section


def page(title, icon):
    return Adw.PreferencesPage(title=title, icon_name=icon + "-symbolic")


class Settings(Adw.PreferencesWindow):
    def __init__(self, main):
        super().__init__(title="Murmur Settings", transient_for=main, modal=True,
                         default_width=540 if engine.SANDBOXED else 730, default_height=670, search_enabled=False,
                         hide_on_close=True)
        self.main = main
        self.add_css_class("murmur-settings")
        self.general = page("General", "audio-input-microphone")
        self.shortcuts = page("Shortcuts", "input-keyboard")
        self.vocabulary = page("Vocabulary", "tools-check-spelling")
        for item in (self.general, self.shortcuts, self.vocabulary):
            self.add(item)
        if not engine.SANDBOXED:
            self.captions = page("Live Captions", "media-view-subtitles")
            self.add(self.captions)
            self.build_captions()
        self.devices = []
        self.build_general()
        self.build_shortcuts()
        self.build_vocabulary()
        self.connect("show", lambda *_: self.refresh_sources())

    def switch(self, group, key, title, subtitle):
        row = Adw.SwitchRow(title=title, subtitle=subtitle, active=self.main.prefs[key])
        row.connect("notify::active", lambda r, _: self.main.set_preference(key, r.get_active()))
        group.add(row)
        return row

    def build_captions(self):
        style = self.main.prefs["captions"]
        preview = group(self.captions, "Preview")
        self.preview_zoom = Gtk.Label()
        self.preview_zoom.add_css_class("dim-label")
        self.preview_zoom.add_css_class("caption")
        preview.set_header_suffix(self.preview_zoom)
        self.caption_preview = Gtk.DrawingArea(content_height=214, hexpand=True)
        self.caption_preview.connect("resize", self.resize_preview)
        self.caption_preview.set_draw_func(self.draw_preview)
        self.caption_preview.add_css_class("card")
        self.caption_preview.set_overflow(Gtk.Overflow.HIDDEN)
        preview.add(self.caption_preview)

        controls = group(self.captions, "Appearance")
        self.caption_reset = Gtk.Button(label="Reset", tooltip_text="Restore caption defaults")
        self.caption_reset.add_css_class("flat")
        self.caption_reset.connect("clicked", self.reset_captions)
        controls.set_header_suffix(self.caption_reset)

        def slider(key, title, unit):
            row = Adw.ActionRow(title=title)
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, *caption_style.LIMITS[key], 1)
            scale.set_draw_value(False)
            scale.set_round_digits(0)
            scale.set_value(style[key])
            scale.set_size_request(176, -1)
            scale.update_property([Gtk.AccessibleProperty.LABEL], [title])
            value = Gtk.Label(width_chars=6, xalign=1, label=f"{style[key]}{unit}")
            value.add_css_class("numeric")
            row.add_suffix(scale)
            row.add_suffix(value)
            controls.add(row)

            def changed(control):
                number = round(control.get_value())
                value.set_label(f"{number}{unit}")
                self.set_caption(key, number)

            scale.connect("value-changed", changed)
            return scale

        self.caption_size = slider("size", "Font size", " px")
        color = Adw.ActionRow(title="Text color")
        self.caption_hex = Gtk.Label(label=style["color"])
        self.caption_hex.add_css_class("dim-label")
        color.add_suffix(self.caption_hex)
        dialog = Gtk.ColorDialog(title="Caption text color", with_alpha=False)
        self.caption_color = Gtk.ColorDialogButton(dialog=dialog, valign=Gtk.Align.CENTER)
        self.caption_color.set_tooltip_text("Choose caption text color")
        self.set_color_button(style["color"])
        self.caption_color.connect("notify::rgba", self.color_changed)
        color.add_suffix(self.caption_color)
        color.set_activatable_widget(self.caption_color)
        controls.add(color)
        self.caption_opacity = slider("opacity", "Background opacity", "%")
        self.caption_lines = Adw.SpinRow.new_with_range(*caption_style.LIMITS["lines"], 1)
        self.caption_lines.set_title("Maximum lines")
        self.caption_lines.set_value(style["lines"])
        self.caption_lines.connect("notify::value", lambda row, _: self.set_caption("lines", round(row.get_value())))
        controls.add(self.caption_lines)
        self.caption_reset.set_sensitive(style != caption_style.DEFAULTS)
        note = Gtk.Label(label="Changes apply immediately, even while captions are running.",
                         xalign=0, wrap=True, margin_top=12)
        note.add_css_class("dim-label")
        note.add_css_class("caption")
        controls.add(note)

    def set_color_button(self, value):
        rgba = Gdk.RGBA()
        rgba.parse(value)
        self.caption_color.set_rgba(rgba)

    def color_changed(self, button, *_):
        rgba = button.get_rgba()
        value = "#" + "".join(f"{round(c * 255):02X}" for c in (rgba.red, rgba.green, rgba.blue))
        self.caption_hex.set_label(value)
        self.set_caption("color", value)

    def set_caption(self, key, value):
        current = self.main.prefs["captions"]
        if current[key] != value:
            style = {**current, key: value}
            self.main.set_preference("captions", style)
            self.caption_reset.set_sensitive(style != caption_style.DEFAULTS)
            self.resize_preview(self.caption_preview, self.caption_preview.get_width(),
                                self.caption_preview.get_height())
            self.caption_preview.queue_draw()

    def reset_captions(self, *_):
        defaults = caption_style.DEFAULTS
        self.caption_size.set_value(defaults["size"])
        self.set_color_button(defaults["color"])
        self.caption_opacity.set_value(defaults["opacity"])
        self.caption_lines.set_value(defaults["lines"])

    def resize_preview(self, area, w, h):
        style = self.main.prefs["captions"]
        # Show actual pixels when possible. Shrink the whole scene for large
        # settings so the controls never move under the pointer.
        self.preview_scale = min(1, max(1, h-24)/caption_style.height(style),
                                 max(1, w-32)/(style["size"]*11.5 + 32))
        percent = round(self.preview_scale*100)
        self.preview_zoom.set_label(f"Scaled to {percent}%" if percent < 100 else "")

    def draw_preview(self, area, cr, w, h):
        # A light sky and dark hills make changes in transparency easy to see.
        sky = cairo.LinearGradient(0, 0, 0, h)
        sky.add_color_stop_rgb(0, .33, .36, .70)
        sky.add_color_stop_rgb(.48, .95, .67, .65)
        sky.add_color_stop_rgb(1, .97, .78, .62)
        cr.set_source(sky)
        cr.paint()
        cr.set_source_rgb(1, .91, .73)
        cr.arc(w*.78, h*.39, 24, 0, math.tau)
        cr.fill()
        for color, ridge in [
            ((.47, .42, .65), (.38, .17, .5, .36, .74, .57, .88, .43, .58, .4)),
            ((.29, .28, .53), (.58, .16, .72, .26, .35, .49, .9, .67, .77, .47)),
            ((.15, .18, .37), (.83, .1, .63, .24, .82, .56, .86, .84, .57, .72)),
        ]:
            cr.move_to(0, h*ridge[0])
            cr.curve_to(w*ridge[1], h*ridge[2], w*ridge[3], h*ridge[4], w*ridge[5], h*ridge[6])
            cr.curve_to(w*ridge[7], h*ridge[8], w*.93, h*ridge[9], w, h*ridge[9])
            cr.line_to(w, h)
            cr.line_to(0, h)
            cr.close_path()
            cr.set_source_rgb(*color)
            cr.fill()

        style = self.main.prefs["captions"]
        sample = ("We took the long way.\nThe trail was steep.\nCan you see the ridge?\n"
                  "We made it in time.\nThe sun is setting.\nLook at those colors!")
        height = caption_style.height(style)
        scale = self.preview_scale
        cr.translate(w/2, h-12)
        cr.scale(scale, scale)
        width = round((w-32)/scale)
        caption_style.background(cr, -width/2, -height, width, height, style["opacity"])
        layout = caption_style.subtitle_layout(area.get_pango_context(), sample, width-32, style)
        caption_style.draw_text(cr, layout, -width/2+16, -height/2, style)

    def build_general(self):
        audio = group(self.general, "Speech input")
        self.refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh microphones")
        self.refresh.add_css_class("flat")
        self.refresh.connect("clicked", lambda *_: self.refresh_sources())
        audio.set_header_suffix(self.refresh)
        self.microphone = Adw.ComboRow(title="Microphone", use_subtitle=True, use_markup=False)
        self.microphone.connect("notify::selected", self.select_source)
        audio.add(self.microphone)
        self.model = Adw.ComboRow(title="Speech model", model=self.main.model.get_model())
        self.main.model.bind_property("selected", self.model, "selected", BIND)
        self.model.set_sensitive(len(engine.MODELS) > 1)
        if len(engine.MODELS) > 1:
            audio.add(self.model)
        else:
            installed = Adw.ActionRow(title="Speech model")
            installed.add_suffix(Gtk.Label(label=engine.MODELS[0]))
            audio.add(installed)
        self.language = Adw.ComboRow(title="Spoken language", enable_search=True)
        self.main.lang.bind_property("model", self.language, "model", GObject.BindingFlags.SYNC_CREATE)
        self.main.lang.bind_property("selected", self.language, "selected", BIND)
        audio.add(self.language)
        self.device_note = audio
        if engine.SANDBOXED:
            self.refresh.set_visible(False)
            self.microphone.set_visible(False)
            audio.set_description("Choose your default microphone in system sound settings.")

        output = group(self.general, "Clipboard and history")
        self.preserve = self.switch(output, "preserve", "Restore after automatic paste",
                                    "Put the previous clipboard item back after dictating in another app.")
        self.preserve.set_visible(not engine.SANDBOXED)
        auto = Adw.SwitchRow(title="Auto-copy in Murmur", subtitle="Copy each new passage from the editor.")
        self.main.auto.bind_property("active", auto, "active", BIND)
        output.add(auto)
        self.history = self.switch(output, "history", "Save transcription history",
                                   f"Keep the last {history.LIMIT} dictations and file transcripts as local text. "
                                   "Turning this off keeps existing entries.")
        display = group(self.general, "Feedback")
        self.stats = self.switch(display, "stats", "Show transcription statistics",
                                 "Show audio length, processing time and word count after each dictation.")

    def refresh_sources(self):
        if engine.SANDBOXED:
            return
        self.refresh.set_sensitive(False)
        def load():
            try:
                sources, error = engine.microphones(), ""
            except RuntimeError as exc:
                sources, error = {}, str(exc)
            GLib.idle_add(self.sources_ready, sources, error)
        threading.Thread(target=load, daemon=True).start()

    def sources_ready(self, sources, error):
        current = self.main.prefs["mic"]
        choices = {"": "System default", **sources}
        if current and current not in choices:
            choices[current] = "Unavailable · " + (self.main.prefs.get("mic_name") or current)
            error = error or "The selected input is disconnected. Choose another microphone to record."
        if not error and not sources:
            error = "No inputs found. Connect a microphone and refresh."
        self.device_note.set_description(error or None)
        self.devices = []
        self.microphone.set_model(Gtk.StringList.new(list(choices.values())))
        self.microphone.set_selected(list(choices).index(current))
        self.devices = list(choices)
        self.refresh.set_sensitive(True)

    def select_source(self, row, *_):
        index = row.get_selected()
        if index >= len(self.devices):
            return
        name = self.devices[index]
        if name != self.main.prefs["mic"]:
            self.main.prefs["mic_name"] = row.get_selected_item().get_string() if name else ""
            self.main.set_preference("mic", name)
            self.device_note.set_description(None)

    def build_shortcuts(self):
        main = self.main
        global_keys = group(self.shortcuts, "Dictate in other apps")
        on = Adw.ActionRow(title="Global shortcut", subtitle="Insert speech at the cursor, even with Murmur closed.")
        on.add_suffix(main.shortcut)
        on.set_activatable_widget(main.shortcut)
        global_keys.add(on)
        edit = Adw.ActionRow(title="Key combination")
        edit.add_suffix(main.edit_key)
        edit.set_activatable_widget(main.edit_key)
        global_keys.add(edit)
        global_keys.set_visible(not engine.SANDBOXED)
        mode = group(self.shortcuts, "Recording mode")
        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=4)
        container.append(main.selector)
        container.append(main.explanation)
        mode.add(container)
        local = group(self.shortcuts, "In Murmur")
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        local.add(rows)
        shortcuts = [("Dictate", "<Control>space"), ("Cancel recording", "Escape"),
                     ("Open audio", "<Control>o"), ("Copy transcript", "<Control><Shift>c"),
                     ("Save transcript", "<Control>s"), ("Transcription history", "<Control>h")]
        if not engine.SANDBOXED:
            shortcuts.insert(1, ("Live captions", "<Control>l"))
        for name, keys in shortcuts:
            row = Gtk.Box(spacing=12)
            row.append(Gtk.Label(label=name, xalign=0, hexpand=True))
            row.append(Gtk.ShortcutLabel(accelerator=keys, valign=Gtk.Align.CENTER))
            rows.append(row)

    def build_vocabulary(self):
        info = group(self.vocabulary, "Custom vocabulary")
        self.use_terms = self.switch(info, "use_terms", "Use vocabulary",
                                     "Guide recognition and keep your preferred spellings in dictation and files.")
        terms = group(self.vocabulary, "Names and phrases",
                      "Enter one term per line. Use an equals sign to replace a spoken phrase with a specific spelling.")
        self.vocab = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=14, right_margin=14,
                                  top_margin=12, bottom_margin=12, pixels_below_lines=3,
                                  accepts_tab=False)
        self.vocab.update_property([Gtk.AccessibleProperty.LABEL], ["Names and phrases"])
        self.vocab.add_css_class("vocab-entry")
        self.buffer = self.vocab.get_buffer()
        self.buffer.set_text(self.main.prefs["terms"])
        scroller = Gtk.ScrolledWindow(child=self.vocab, min_content_height=175,
                                     hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.example = Gtk.Label(label="TinyASR\nPipeWire\ngee tee kay = GTK", xalign=0, yalign=0,
                                 valign=Gtk.Align.START, margin_start=14, margin_top=12,
                                 can_target=False)
        self.example.add_css_class("dim-label")
        overlay = Gtk.Overlay(child=scroller)
        overlay.add_overlay(self.example)
        overlay.add_css_class("card")
        terms.add(overlay)
        self.count = Gtk.Label(xalign=0, hexpand=True, wrap=True)
        self.count.add_css_class("caption")
        self.count.add_css_class("dim-label")
        terms.add(self.count)
        self.buffer.connect("changed", self.edit_terms)
        self.edit_terms()
        group(self.vocabulary, "How it works",
              "The first 32 terms guide the selected model. All entries apply to matching text. "
              "Changes are saved on this computer and take effect with the next recording.")

    def edit_terms(self, *_):
        text = self.buffer.get_text(*self.buffer.get_bounds(), True)
        self.example.set_visible(not text)
        n = len(set(engine.Vocabulary.parse(text).values()))
        self.count.set_label(f"{n} term" if n == 1 else f"{n} terms")
        if text != self.main.prefs["terms"]:
            self.main.set_preference("terms", text)
