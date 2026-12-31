"""Exercise rolling caption previews without capturing actual desktop audio."""
import json
from unittest import TestCase
from unittest.mock import Mock

import engine
import whistle


class Captions(TestCase):
    def test_playback_only(self):
        job = engine.Recording("English", microphone="microphone", captions=True)
        self.assertEqual(job.command()[0], "parec")
        self.assertIn("--device=@DEFAULT_MONITOR@", job.command())
        self.assertNotIn("microphone", job.command())
        with self.assertRaises(ValueError):
            engine.Recording("English", path="example.wav", captions=True)

    def test_tinyasr_bounds_context_and_resets_after_a_pause(self):
        job = engine.Recording("English", model="TinyASR", captions=True)
        backend = Mock()
        def event(i):
            return json.dumps([{"type": "commit", "words": [{"text": str(i)}]}])
        backend.lib.session_push.side_effect = [event(i) for i in range(120)]
        def samples():
            for i in range(120):
                job.seconds += engine.CAPTION_PAUSE + 1 if i == 119 else .3
                yield bytes(4)
            job.cancel.set()
        previews = []
        self.assertEqual(job.tinyasr(backend, samples(), previews.append), "")
        self.assertLessEqual(len(previews[-2].split()), 65)
        self.assertEqual(previews[-1], "119")
        backend.lib.session_finish.assert_not_called()
        backend.lib.session_free.assert_called_once()

    def test_whistle_revises_pending_and_forgets_old_speech(self):
        job = engine.Recording("English", model="Whistle", captions=True)
        runtime = Mock()
        runtime.call.side_effect = [
            {"pending": "We go"},
            {"text": "We got", "pending": "home."},
            {}, {}, {}, {},
            {"pending": "A new sentence."},
            {},
        ]
        def samples():
            for i in range(7):
                job.seconds = i+1
                yield bytes(4 * engine.RATE)
            job.cancel.set()
        previews = []
        self.assertEqual(whistle.Whistle.transcribe(runtime, job, samples(), previews.append), "")
        self.assertEqual(previews, ["We go", "We got home.", "A new sentence."])
        runtime.call.assert_called_with(runtime.flush)
