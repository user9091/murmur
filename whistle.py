"""Offline Whistle speech recognition through the Cactus 4.2.2 C API."""
import ctypes as C
import json
import os
from pathlib import Path

LANGUAGES = {"Auto-detect": None, "Dutch": "nl", "English": "en", "French": "fr",
             "German": "de", "Italian": "it", "Polish": "pl", "Spanish": "es"}
ROOT = Path(__file__).resolve().parent
RATE = 16000


class Whistle:
    """Own the model buffer for the lifetime of the native runtime."""
    def __init__(self):
        self.lib = lib = C.CDLL(str(ROOT / "libwhistle.so"))
        def bind(name, result, *args):
            func = getattr(lib, "cactus_" + name)
            func.argtypes, func.restype = args, result
            return func
        integer, string, data = C.c_int, C.c_char_p, C.c_void_p
        self.error = bind("last_error", string)
        load = bind("load", integer, data, C.c_ulonglong)
        models = bind("models", integer)
        threads = bind("set_threads", None, integer)
        self.batch = bind("transcribe", integer, data, integer, string, string, integer, data, integer)
        self.feed = bind("stream_transcribe_process", integer, data, integer, string, string, data, integer)
        self.flush = bind("stream_transcribe_stop", integer, data, integer)
        self.weights = (ROOT / "whistle.cact").read_bytes()
        if load(self.weights, len(self.weights)) != 0 or not (models() & 2):
            self.failed()
        threads(min(4, os.cpu_count() or 1))
        self.output = C.create_string_buffer(512 * 1024)

    def failed(self):
        reason = (self.error() or b"Unable to process speech").decode(errors="replace")
        raise RuntimeError("Whistle: " + reason)

    def call(self, function, *args):
        self.output[0] = 0
        if function(*args, self.output, len(self.output)) < 0:
            self.failed()
        try:
            return json.loads(self.output.value)
        except (ValueError, UnicodeError) as exc:
            raise RuntimeError("Whistle returned an invalid transcript.") from exc

    def transcribe(self, job, samples, preview):
        code = LANGUAGES[job.language]
        language = code.encode() if code else None
        keywords = job.vocab.context or None
        pending = bytearray()
        committed = []
        streaming = False
        # Use pauses in files as boundaries for independent passes. If there
        # isn't a pause within 30 seconds, keep the native stream open.
        quiet = 0
        seconds = 6 if job.path else 2
        span = RATE * 4 * (1 if job.captions else seconds)
        last_text, changed = "", 0

        def batch(chunk):
            response = self.call(self.batch, chunk, len(chunk)//4, language, keywords, 0)
            if response.get("text"):
                committed.append(response["text"].strip())

        def push(chunk):
            nonlocal streaming, last_text, changed
            streaming = True
            response = self.call(self.feed, chunk, len(chunk)//4, language, keywords)
            if job.captions:
                if job.seconds - changed >= job.caption_pause:
                    committed.clear()
                    last_text = ""
                # Silence can produce an empty response. Leave the last
                # visible phrase intact until the overlay fades it out.
                if not response.get("text") and not response.get("pending"):
                    return
                del committed[:-12]
            if response.get("text"):
                committed.append(response["text"].strip())
            partial = response.get("pending", "").strip()
            current = " ".join(committed + [partial]).strip()
            if current and current != last_text:
                preview(job.vocab.apply(current))
                last_text, changed = current, job.seconds

        try:
            for block in samples:
                pending.extend(block)
                if job.path and not streaming and len(pending) <= RATE * 4 * 30:
                    quiet = quiet + len(block) if job.level < .1 else 0
                    if quiet >= RATE * 4 * .6 and len(pending) >= RATE * 4 * 5:
                        # Leave a little silence before the next phrase.
                        cut = len(pending) - RATE // 5 * 4
                        batch(bytes(pending[:cut]))
                        del pending[:cut]
                        quiet = len(pending)
                        if committed:
                            preview(job.vocab.apply(" ".join(committed)))
                    continue
                while len(pending) >= span and not job.cancel.is_set():
                    push(bytes(pending[:span]))
                    del pending[:span]
                if job.cancel.is_set():
                    return ""
            if job.cancel.is_set():
                return ""
            if not streaming:
                if pending and quiet < len(pending):
                    batch(bytes(pending))
                return " ".join(committed).strip()
            if pending:
                push(bytes(pending))
        finally:
            # Stop resets the stream even when a recording is cancelled or a
            # decoder fails, preventing state leaking into the next dictation.
            if streaming:
                tail = self.call(self.flush)
                if tail.get("text"):
                    committed.append(tail["text"].strip())
        return " ".join(committed).strip()
