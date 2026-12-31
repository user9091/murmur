"""Temporary Wayland clipboard ownership for automatic insertion only."""
import os
import select
import subprocess
import threading
import time

TEXT = "text/plain;charset=utf-8"
LIMIT = 32 * 1024 * 1024
ENV = dict(os.environ, LC_ALL="C")
PREFERRED = ("x-special/gnome-copied-files", "text/uri-list", "image/png", "image/jpeg",
             "image/webp", TEXT, "text/plain", "UTF8_STRING", "text/html", "text/rtf")


class ClipboardError(Exception):
    pass


def previous():
    """Capture the preferred portable representation in memory. None means empty."""
    types = subprocess.run(["wl-paste", "--list-types"], capture_output=True, timeout=2, env=ENV)
    if types.returncode and b"Nothing is copied" in types.stderr:
        return None
    if types.returncode:
        raise ClipboardError("Clipboard unavailable. Could not preserve its contents.")
    offers = types.stdout.decode(errors="replace").splitlines()
    if not offers:
        return None
    mime = next((t for t in PREFERRED if t in offers), None)
    if not mime:
        mime = next((t for t in offers if "/" in t and not t.startswith("application/x-qt")), None)
    if not mime:
        raise ClipboardError("Unsupported clipboard format. Clipboard left unchanged.")
    with subprocess.Popen(["wl-paste", "--no-newline", "--type", mime],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV) as p:
        data = bytearray()
        try:
            deadline = time.monotonic() + 3
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([p.stdout], [], [], remaining)[0]:
                    raise ClipboardError("Clipboard took too long to respond. Nothing was replaced.")
                chunk = os.read(p.stdout.fileno(), 65536)
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > LIMIT:
                    raise ClipboardError("Clipboard item exceeds 32 MiB. Nothing was replaced.")
            if p.wait(timeout=1):
                raise ClipboardError("Could not read the clipboard. Nothing was replaced.")
        finally:
            if p.poll() is None:
                p.kill()
    return mime, data


class Swap:
    def __init__(self, text):
        self.text = text.encode()
        self.owner = None
        self.backup = None

    def publish(self):
        self.backup = previous()
        # This process exits on selection loss. A subsequent copy always wins.
        self.owner = subprocess.Popen(["wl-copy", "--foreground", "--type", TEXT],
                                      stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, start_new_session=True)
        with self.owner.stdin:
            self.owner.stdin.write(self.text)
        time.sleep(.075)
        if not self.owns():
            raise ClipboardError("Could not take clipboard ownership. Insertion skipped.")

    def owns(self):
        return self.owner is not None and self.owner.poll() is None

    def restore(self):
        # Paste clients request selection contents asynchronously.
        time.sleep(.32)
        if not self.owns():
            return
        if self.backup is None:
            cmd, content = ["wl-copy", "--clear"], b""
        else:
            mime, content = self.backup
            cmd = ["wl-copy", "--type", TEXT if mime == "UTF8_STRING" else mime]
        subprocess.run(cmd, input=content, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=4, check=True)

    def release(self):
        self.backup = self.text = None
        if self.owns():
            # If auto-paste was skipped the new text remains available for manual paste.
            threading.Thread(target=self.owner.wait, daemon=True).start()
