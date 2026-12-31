"""Local, opt-in history of finished transcripts. No clipboard contents or audio."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
import time

from gi.repository import Adw, Gdk, GLib, Gtk, Pango

LIMIT = 50
DATABASE = Path(GLib.get_user_state_dir()) / "murmur-dictation" / "history.sqlite3"
STORAGE_ERRORS = (OSError, sqlite3.Error)


@contextmanager
def database():
    DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not DATABASE.exists():
        DATABASE.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(DATABASE, timeout=.4)) as db, db:
        db.execute("PRAGMA secure_delete = ON")
        db.execute("""CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created INTEGER NOT NULL,
            imported INTEGER NOT NULL, transcript TEXT NOT NULL)""")
        yield db


def remember(text, imported):
    if not text.strip():
        return
    with database() as db:
        db.execute("INSERT INTO entries(created, imported, transcript) VALUES (?, ?, ?)",
                   (int(time.time()), imported, text))
        db.execute("DELETE FROM entries WHERE id NOT IN "
                   "(SELECT id FROM entries ORDER BY id DESC LIMIT ?)", (LIMIT,))


def recent():
    if not DATABASE.exists():
        return []
    with database() as db:
        return db.execute("SELECT id, created, imported, transcript FROM entries ORDER BY id DESC").fetchall()


def remove(entry_id):
    with database() as db:
        if entry_id is None:
            db.execute("DELETE FROM entries")
        else:
            db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))


def timestamp(seconds):
    date = datetime.fromtimestamp(seconds)
    today = datetime.now().date()
    if date.date() == today:
        day = "Today"
    elif date.date() == today - timedelta(days=1):
        day = "Yesterday"
    else:
        day = date.strftime("%b %d, %Y")
    return f"{day} at {date:%H:%M}"


class HistoryWindow(Adw.Window):
    def __init__(self, main):
        super().__init__(title="Transcription history", transient_for=main, modal=True,
                         default_width=510, default_height=600, destroy_with_parent=True)
        self.main = main
        self.add_css_class("murmur-history")
        if main.dark:
            self.add_css_class("dark")
        self.toast = Adw.ToastOverlay()
        self.set_content(self.toast)
        layout = Adw.ToolbarView()
        self.toast.set_child(layout)
        self.titlebar = Adw.WindowTitle(title="Transcription history")
        header = Adw.HeaderBar(title_widget=self.titlebar)
        self.clear = Gtk.Button(label="Clear all", tooltip_text="Delete all saved transcriptions")
        self.clear.connect("clicked", lambda *_: self.confirm(None))
        header.pack_start(self.clear)
        layout.add_top_bar(header)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        layout.set_content(body)
        self.search = Gtk.SearchEntry(placeholder_text="Search transcriptions", margin_top=10,
                                      margin_bottom=10, margin_start=18, margin_end=18)
        self.search.connect("search-changed", lambda *_: self.filter_entries())
        body.append(self.search)
        self.cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                             margin_start=18, margin_end=18, margin_top=5, margin_bottom=18)
        self.scroll = Gtk.ScrolledWindow(child=self.cards, vexpand=True,
                                        hscrollbar_policy=Gtk.PolicyType.NEVER)
        body.append(self.scroll)
        self.empty = Adw.StatusPage(vexpand=True)
        body.append(self.empty)
        self.settings = Gtk.Button(label="Open settings", halign=Gtk.Align.CENTER)
        self.settings.add_css_class("suggested-action")
        self.settings.add_css_class("pill")
        self.settings.connect("clicked", self.configure)
        self.empty.set_child(self.settings)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.connect("close-request", self.closed)
        self.refresh()

    def on_key(self, _, key, code, mods):
        if self.get_visible_dialog():
            return False
        if key == Gdk.KEY_Escape and self.search.get_text():
            self.search.set_text("")
        elif key == Gdk.KEY_Escape or (key == Gdk.KEY_w and mods & Gdk.ModifierType.CONTROL_MASK):
            self.close()
        else:
            return False
        return True

    def closed(self, *_):
        self.main.history_window = None
        return False

    def configure(self, *_):
        self.close()
        self.main.open_settings()
        prefs = self.main.settings_window
        prefs.set_visible_page(prefs.general)
        prefs.history.grab_focus()

    def refresh(self):
        while child := self.cards.get_first_child():
            self.cards.remove(child)
        self.entries = []
        try:
            items = recent()
        except STORAGE_ERRORS:
            self.clear.set_visible(False)
            self.search.set_visible(False)
            self.status("dialog-error", "History unavailable", "Could not read the saved transcriptions.")
            return
        enabled = self.main.prefs["history"]
        for entry_id, created, imported, text in items:
            card = self.make_card(entry_id, created, imported, text)
            self.cards.append(card)
            self.entries.append((card, text.casefold()))
        self.titlebar.set_subtitle(f"Last {LIMIT} transcriptions · Saved locally" if enabled else "Saving is off")
        self.clear.set_visible(bool(items))
        self.search.set_visible(bool(items))
        self.filter_entries()

    def status(self, icon, title, detail, settings=False):
        self.scroll.set_visible(False)
        self.empty.set_visible(True)
        self.empty.set_icon_name(icon + "-symbolic")
        self.empty.set_title(title)
        self.empty.set_description(detail)
        self.settings.set_visible(settings)

    def filter_entries(self):
        query = self.search.get_text().strip().casefold()
        if not self.entries:
            if self.main.prefs["history"]:
                self.status("document-open-recent", "No transcriptions yet",
                            "Your next dictation or audio file transcription will appear here.")
            else:
                self.status("document-open-recent", "History is off",
                            "Turn on transcription history in General to recover text after dictating.", True)
            return
        matches = 0
        for card, text in self.entries:
            card.set_visible(query in text)
            matches += card.get_visible()
        if not matches:
            self.status("system-search", "No matches", "Try a different word or phrase.")
        else:
            self.empty.set_visible(False)
            self.scroll.set_visible(True)
            self.scroll.get_vadjustment().set_value(0)

    def make_card(self, entry_id, created, imported, text):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.add_css_class("card")
        card.add_css_class("history-card")
        row = Gtk.Box(spacing=7)
        card.append(row)
        source = "Audio file" if imported else "Dictation"
        icon = Gtk.Image(icon_name="audio-x-generic-symbolic" if imported else "audio-input-microphone-symbolic")
        icon.add_css_class("history-source")
        row.append(icon)
        when = Gtk.Label(label=f"{source}  ·  {timestamp(created)}", xalign=0, hexpand=True, wrap=True)
        when.add_css_class("caption")
        when.add_css_class("dim-label")
        row.append(when)
        delete = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Delete transcription")
        delete.add_css_class("flat")
        delete.connect("clicked", lambda *_: self.confirm(entry_id))
        row.append(delete)
        copy = Gtk.Button(label="Copy", tooltip_text="Copy full transcription")
        copy.add_css_class("copy")
        copy.connect("clicked", lambda *_: self.main.app.copy_text(text))
        row.append(copy)
        short = text[:240].rstrip() + "…" if len(text) > 240 else text
        content = Gtk.Label(label=short, xalign=0, selectable=True, wrap=True,
                            wrap_mode=Pango.WrapMode.WORD_CHAR)
        card.append(content)
        if short != text:
            expand = Gtk.ToggleButton(label="Show full text", halign=Gtk.Align.START)
            expand.add_css_class("flat")
            def toggle(button):
                full = button.get_active()
                content.set_label(text if full else short)
                button.set_label("Show less" if full else "Show full text")
            expand.connect("toggled", toggle)
            card.append(expand)
        return card

    def confirm(self, entry_id):
        all_items = entry_id is None
        dialog = Adw.AlertDialog(
            heading="Clear all history?" if all_items else "Delete transcription?",
            body=("This removes every saved transcription, including any hidden by your search."
                  if all_items else "This removes the saved text from history. You can’t undo this."))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Clear all" if all_items else "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        def respond(_, response):
            if response == "delete":
                try:
                    remove(entry_id)
                except STORAGE_ERRORS:
                    self.toast.add_toast(Adw.Toast.new("Could not delete saved text."))
                    return
                self.refresh()
        dialog.connect("response", respond)
        dialog.present(self)
