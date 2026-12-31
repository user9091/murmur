"""A separate settings window sharing the main window's live preferences."""
import threading

from gi.repository import Adw, GLib, GObject, Gtk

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
                         default_width=540, default_height=670, search_enabled=False,
                         hide_on_close=True)
        self.main = main
        self.add_css_class("murmur-settings")
        self.general = page("General", "audio-input-microphone")
        self.shortcuts = page("Shortcuts", "input-keyboard")
        self.vocabulary = page("Vocabulary", "tools-check-spelling")
        for item in (self.general, self.shortcuts, self.vocabulary):
            self.add(item)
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
        for name, keys in (("Dictate", "<Control>space"), ("Cancel recording", "Escape"),
                           ("Open audio", "<Control>o"), ("Copy transcript", "<Control><Shift>c"),
                           ("Save transcript", "<Control>s"), ("Transcription history", "<Control>h")):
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
