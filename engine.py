"""TinyASR and Whistle share a buffered microphone and file decoder."""
import ctypes as C
import gzip
import json
import math
import os
from pathlib import Path
import queue
import re
import select
import subprocess
import threading
import time

import whistle

ROOT = Path(__file__).resolve().parent
LANGUAGES = json.loads((ROOT / "languages.json").read_text())
SANDBOXED = Path("/.flatpak-info").exists()


def installed_models(root):
    # Prepared source trees can cache both engines even after a single-engine build.
    marker = root / ".build" / "selection"
    selected = marker.read_text().strip() if marker.exists() else "both"
    available = []
    if selected in ("tinyasr", "both") and (root / "libtinyasr.so").is_file():
        files = {"silero_vad.onnx.gz", "tinypar.tpar.gz", *(name for _, name in LANGUAGES.values())}
        if all((root / "models" / name).is_file() for name in files):
            available.append("TinyASR")
    if selected in ("whistle", "both") and (root / "libwhistle.so").is_file() and (root / "whistle.cact").is_file():
        available.append("Whistle")
    return tuple(available)


MODELS = installed_models(ROOT)
MODEL_LANGUAGES = {"TinyASR": LANGUAGES, "Whistle": whistle.LANGUAGES}
CAPTION_PAUSE = 4.0
RATE = 16000
BLOCK = 4 * 1024
MIC = ["pw-record", "--raw", "--rate=16000", "--channels=1", "--format=f32",
       "--latency=40ms", "--media-role=Communication", "-"]


def microphones():
    """Stable PipeWire source names, excluding output monitor streams."""
    try:
        raw = subprocess.check_output(["pw-dump"], stderr=subprocess.DEVNULL, timeout=2)
        nodes = json.loads(raw)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise RuntimeError("Could not list microphones. Check PipeWire and refresh.") from exc
    sources = {}
    for node in nodes:
        if node.get("type") != "PipeWire:Interface:Node":
            continue
        props = (node.get("info") or {}).get("props") or {}
        name = props.get("node.name")
        if name and props.get("media.class") in ("Audio/Source", "Audio/Source/Virtual"):
            sources[name] = props.get("node.description") or props.get("node.nick") or name
    return dict(sorted(sources.items(), key=lambda x: x[1].casefold()))


class Vocabulary:
    """One spelling per line or 'spoken form = preferred spelling'."""
    def __init__(self, lines=""):
        self.terms = self.parse(lines)
        hints = list(dict.fromkeys(self.terms.values()))
        self.context = "\n".join(hints[:32]).encode()
        choices = "|".join(re.escape(w) for w in sorted(self.terms, key=len, reverse=True))
        self.pattern = re.compile(r"(?<!\w)(?:" + choices + r")(?!\w)", re.I) if choices else None

    @staticmethod
    def parse(lines):
        terms = {}
        for line in lines.splitlines():
            spoken, sep, written = line.strip().partition("=")
            spoken = " ".join(spoken.split())
            written = written.strip() if sep else spoken
            if not spoken or not written:
                continue
            terms[spoken.casefold()] = written
            terms.setdefault(written.casefold(), written)
        return terms

    def apply(self, text):
        if not self.pattern:
            return text
        return self.pattern.sub(lambda m: self.terms.get(m[0].casefold(), m[0]), text)


def api():
    lib = C.CDLL(str(ROOT / "libtinyasr.so"))
    ptr, string, size, uint = C.c_void_p, C.c_char_p, C.c_size_t, C.c_uint32

    def bind(name, result, *args):
        func = getattr(lib, "tinyasr_" + name)
        func.argtypes, func.restype = args, result
        setattr(lib, name, func)

    bind("version", uint)
    if lib.version() != 10:
        raise RuntimeError("Please reinstall Murmur with TinyASR version 10.")
    bind("load", ptr, ptr, size, ptr, size, string, size)
    bind("set_para", C.c_int, ptr, ptr, size, string, size)
    bind("set_threads", None, ptr, uint)
    bind("free", None, ptr)
    bind("session_new", ptr, ptr, string, ptr, uint, C.c_int, string, size)
    bind("session_set_context", None, ptr, string, string, string, C.c_float)
    bind("session_push", string, ptr, ptr, size)
    bind("session_finish", string, ptr)
    bind("session_free", None, ptr)
    bind("file_new", ptr, ptr, string, uint, string, size)
    bind("file_set_context", None, ptr, string, string, string, C.c_float)
    bind("file_push", None, ptr, ptr, size)
    bind("file_finish", None, ptr)
    bind("file_next", string, ptr)
    bind("file_free", None, ptr)
    return lib


def read_model(filename):
    with gzip.open(ROOT / "models" / filename, "rb") as f:
        return f.read()


class Engine:
    def __init__(self, paragraphs=True):
        # TinyPar retains the whole transcript for final formatting. Live
        # captions have no final document and may run for hours.
        self.paragraphs = paragraphs
        self.whistle = None
        self.lib = None
        self.model = self.filename = None
        self.error = C.create_string_buffer(1024)

    def check(self, result):
        if not result:
            raise RuntimeError(self.error.value.decode(errors="replace") or "Could not load speech model.")
        return result

    def close(self):
        if self.model:
            self.lib.free(self.model)
            self.model = self.filename = None

    def start(self, language, live=True, context=b""):
        if self.lib is None:
            self.lib = api()
        code, filename = LANGUAGES[language]
        if filename != self.filename:
            self.close()
            speech = read_model(filename)
            vad = read_model("silero_vad.onnx.gz")
            self.model = self.check(self.lib.load(speech, len(speech), vad, len(vad), self.error, len(self.error)))
            if self.paragraphs:
                para = read_model("tinypar.tpar.gz")
                self.check(self.lib.set_para(self.model, para, len(para), self.error, len(self.error)))
            self.lib.set_threads(self.model, min(os.cpu_count() or 1, 4))
            self.filename = filename
        if live:
            session = self.check(self.lib.session_new(self.model, code.encode(), None, 4, 0, self.error, len(self.error)))
        else:
            session = self.check(self.lib.file_new(self.model, code.encode(), 4, self.error, len(self.error)))
        if context:
            bias = self.lib.session_set_context if live else self.lib.file_set_context
            bias(session, context, None, None, 0.0)
        return session


def words_text(words):
    return "".join(("" if not i or w.get("join") else " ") + w["text"] for i, w in enumerate(words))


class Transcript:
    def __init__(self):
        self.done = []
        self.draft = []

    def update(self, events):
        for event in json.loads(events):
            kind = event["type"]
            if kind in ("commit", "replace"):
                if kind == "replace":
                    self.done.clear()
                self.done.extend(event["words"])
                self.draft.clear()
            elif kind == "partial":
                self.draft = event["open"] + event["tail"]
        return words_text(self.done + self.draft)


class Recording:
    """PipeWire produces mono 16 kHz float PCM. Audio is never written to disk."""
    caption_pause = CAPTION_PAUSE

    def __init__(self, language, path=None, microphone="", vocabulary="", model=None, *, captions=False):
        if captions and path:
            raise ValueError("Live captions only use system playback.")
        self.captions = captions
        self.model = model or (MODELS[0] if MODELS else None)
        self.language = language
        self.path = path
        self.microphone = microphone
        self.vocab = Vocabulary(vocabulary)
        self.stopped_at = None
        self.elapsed = self.word_count = 0
        self.ready = threading.Event()
        self.on_ready = None
        self.stop = threading.Event()
        self.cancel = threading.Event()
        self.level = self.seconds = 0.0

    def finish(self):
        self.stopped_at = time.monotonic()
        self.stop.set()

    def command(self):
        if self.captions:
            # The playback monitor is explicit. Never retry with the default input.
            return ["parec", "--device=@DEFAULT_MONITOR@", "--raw", "--format=float32le",
                    "--channels=1", "--rate=16000", "--latency-msec=60",
                    "--client-name=Murmur", "--stream-name=Live captions"]
        if not self.path:
            if SANDBOXED:
                return ["parec", "--raw", "--format=float32le", "--channels=1", "--rate=16000",
                        "--latency-msec=40", "--client-name=Murmur"]
            if self.microphone:
                if self.microphone not in microphones():
                    raise RuntimeError("Selected microphone disconnected. Choose another in Settings.")
                return [*MIC[:-1], "--target=" + self.microphone, MIC[-1]]
            return MIC
        return ["ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file,pipe",
                "-i", os.path.abspath(self.path), "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]

    def blocks(self):
        stream = subprocess.Popen(self.command(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        try:
            received = time.monotonic()
            stopping = False
            while not self.cancel.is_set():
                if self.stop.is_set() and not stopping:
                    self.stopped_at = self.stopped_at or time.monotonic()
                    # Drain the pipe after stopping to keep the last syllable.
                    stream.terminate()
                    stopping = True
                    received = time.monotonic()
                if not select.select([stream.stdout], [], [], 0.08)[0]:
                    if time.monotonic() - received > (1 if stopping else 5):
                        if stopping:
                            break
                        if self.captions:
                            # Some sound servers suspend an idle monitor.
                            continue
                        raise RuntimeError("No audio received. Check the input in Sound settings.")
                    continue
                block = stream.stdout.read(BLOCK)
                if not block:
                    if not stopping and (stream.wait(timeout=2) or not self.path):
                        if self.captions:
                            raise RuntimeError("System audio unavailable. Check your sound output.")
                        raise RuntimeError("Could not decode this audio file." if self.path else
                                           "Microphone unavailable. Check the input in Sound settings.")
                    break
                received = time.monotonic()
                yield block
        finally:
            stream.stdout.close()
            if stream.poll() is None:
                stream.kill()
            stream.wait()

    def capture(self, audio):
        # Drain PipeWire independently of model decompression. Its small stdout
        # pipe otherwise fills while the model loads and can drop the first words.
        try:
            for block in self.blocks():
                if self.captions and audio.full():
                    # Prefer the most recent audio to accumulating playback lag.
                    try:
                        audio.get_nowait()
                    except queue.Empty:
                        pass
                audio.put_nowait(block)
                if not self.ready.is_set():
                    self.ready.set()
                    if self.on_ready:
                        self.on_ready()
        except queue.Full:
            self.capture_error = RuntimeError("Transcription could not keep up with the microphone.")
        except Exception as exc:
            self.capture_error = exc
        finally:
            self.capture_done.set()
            try:
                audio.put_nowait(None)
            except queue.Full:
                pass

    def live_blocks(self, audio):
        while not self.cancel.is_set():
            if self.capture_done.is_set() and audio.empty():
                break
            block = audio.get()
            if block is None:
                break
            yield block
        if self.capture_error:
            raise self.capture_error

    def samples(self, blocks):
        pending = b""
        for block in blocks:
            data = pending + block
            count = len(data) // 4
            pending = data[count * 4:]
            if not count:
                continue
            self.seconds += count / RATE
            pcm = memoryview(data)[:count * 4].cast("f")
            rms = math.sqrt(sum(x*x for x in pcm) / count)
            self.level = min(1.0, math.sqrt(rms * 5))
            yield data[:count * 4]

    def run(self, engine, preview):
        if self.model not in MODELS:
            raise RuntimeError("Speech model unavailable. Run setup again.")
        started = time.monotonic()
        worker = None
        if self.path:
            blocks = self.blocks()
        else:
            audio = queue.Queue(maxsize=64 if self.captions else 1024)
            self.capture_error = None
            self.capture_done = threading.Event()
            worker = threading.Thread(target=self.capture, args=(audio,), daemon=True)
            worker.start()
            blocks = self.live_blocks(audio)
        try:
            samples = self.samples(blocks)
            if self.model == "Whistle":
                if not engine.whistle:
                    engine.whistle = whistle.Whistle()
                text = engine.whistle.transcribe(self, samples, preview)
            else:
                text = self.tinyasr(engine, samples, preview)
            result = "" if self.cancel.is_set() else self.vocab.apply(text)
            self.elapsed = time.monotonic() - (self.stopped_at or started)
            self.word_count = len(re.findall(r"\w+(?:['’.-]\w+)*", result))
            return result
        finally:
            blocks.close()
            if worker:
                if not self.capture_done.is_set():
                    self.stop.set()
                worker.join()

    def tinyasr(self, engine, samples, preview):
        session = None
        try:
            session = engine.start(self.language, not self.path, self.vocab.context)
            # Retain at most 30 seconds (1.92 MB) for a final full-context pass.
            short = None if self.path or self.captions else bytearray()
            text = Transcript()
            last = ""
            changed = 0
            for data in samples:
                count = len(data) // 4
                if self.path:
                    engine.lib.file_push(session, data, count)
                    pieces = list(drain(engine.lib, session))
                    if not pieces:
                        continue
                    text.done.extend(pieces)
                    current = words_text(text.done)
                else:
                    if self.seconds > 30:
                        short = None
                    if short is not None:
                        short.extend(data)
                    if self.captions:
                        if self.seconds - changed >= CAPTION_PAUSE and not text.draft:
                            text.done.clear()
                            last = ""
                        # Keep recent context for line wrapping, even during continuous speech.
                        del text.done[:-64]
                    current = text.update(engine.lib.session_push(session, data, count))
                if current != last:
                    preview(self.vocab.apply(current))
                    last = current
                    changed = self.seconds
            if self.cancel.is_set():
                return ""
            if self.path:
                engine.lib.file_finish(session)
                text.done.extend(drain(engine.lib, session))
            else:
                text.update(engine.lib.session_finish(session))
                if short:
                    final = engine.start(self.language, live=False, context=self.vocab.context)
                    try:
                        engine.lib.file_push(final, bytes(short), len(short) // 4)
                        revised = list(drain(engine.lib, final))
                        engine.lib.file_finish(final)
                        revised.extend(drain(engine.lib, final))
                        if revised:
                            text.done = revised
                    finally:
                        engine.lib.file_free(final)
            return words_text(text.done).strip()
        finally:
            if session:
                release = engine.lib.file_free if self.path else engine.lib.session_free
                release(session)


def drain(lib, session):
    while chunk := lib.file_next(session):
        yield from json.loads(chunk)
