"""Offline tests. Run python3 -m unittest discover -s tests from the source tree."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import engine

ROOT = Path(__file__).resolve().parents[1]


class Models(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_detection_requires_complete_files_and_honors_selection(self):
        self.assertEqual(engine.installed_models(self.root), ())
        (self.root / "libwhistle.so").touch()
        self.assertEqual(engine.installed_models(self.root), ())
        (self.root / "whistle.cact").touch()
        (self.root / "libtinyasr.so").touch()
        (self.root / "models").mkdir()
        for line in (ROOT / "models.sha256").read_text().splitlines():
            (self.root / line.split()[1]).touch()
        self.assertEqual(engine.installed_models(self.root), ("TinyASR", "Whistle"))
        marker = self.root / ".build" / "selection"
        marker.parent.mkdir()
        marker.write_text("whistle\n")
        self.assertEqual(engine.installed_models(self.root), ("Whistle",))
        marker.write_text("tinyasr\n")
        self.assertEqual(engine.installed_models(self.root), ("TinyASR",))
        (self.root / "models/silero_vad.onnx.gz").unlink()
        self.assertEqual(engine.installed_models(self.root), ())

    def test_whistle_default_does_not_open_tinyasr(self):
        with patch.object(engine, "MODELS", ("Whistle",)), patch.object(engine, "api") as tiny:
            session = engine.Engine()
            self.assertEqual(engine.Recording("English").model, "Whistle")
            session.close()
            tiny.assert_not_called()

    def test_menu_never_prepares_unselected_engine(self):
        shutil.copy(ROOT / "prepare.sh", self.root)
        (self.root / "prepare-whistle.sh").write_text("touch whistle-ran\n")
        # Fail if preparation ever calls Git.
        git = self.root / "git"
        git.write_text("#!/bin/sh\ntouch git-ran\nexit 1\n")
        git.chmod(0o755)
        env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}")
        def prepare(*args, answer=""):
            return subprocess.run(["bash", "prepare.sh", *args], text=True, input=answer,
                                  cwd=self.root, env=env, capture_output=True)
        self.assertNotEqual(prepare().returncode, 0)
        self.assertNotEqual(prepare("unknown").returncode, 0)
        self.assertFalse((self.root / "whistle-ran").exists())
        self.assertEqual(prepare(answer="1\n").returncode, 0)
        self.assertTrue((self.root / "whistle-ran").exists())
        self.assertFalse((self.root / "git-ran").exists())
        (self.root / "whistle-ran").unlink()
        (self.root / "prepare-whistle.sh").write_text("exit 1\n")
        self.assertNotEqual(prepare("both").returncode, 0)
        self.assertEqual((self.root / ".build/selection").read_text().strip(), "whistle")

    def test_offline_install_and_upgrade(self):
        # Small stand-ins exercise staging, checksums and pruning without loading native code.
        for pattern in ("*.py", "*.sh", "languages.json", "*.svg", "*.css", "LICENSE"):
            for file in ROOT.glob(pattern):
                shutil.copy(file, self.root)
        for folder in ("data", "licenses"):
            shutil.copytree(ROOT / folder, self.root / folder)
        (self.root / "models").mkdir()
        for name in ("libtinyasr.so", "libwhistle.so", "models/en.tzf.gz", "whistle.cact"):
            (self.root / name).write_bytes(b"sample")
        sha = hashlib.sha256(b"sample").hexdigest()
        (self.root / "models.sha256").write_text(f"{sha}  models/en.tzf.gz\n")
        (self.root / "whistle.sha256").write_text(f"{sha}  whistle.cact\n")
        stage = self.root / "test space"
        app = stage / "usr/lib/murmur"

        def install(choice):
            return subprocess.run(["bash", "install.sh", "--prefix", "/usr", choice],
                                  env=dict(os.environ, DESTDIR=str(stage)), cwd=self.root,
                                  capture_output=True, text=True)

        self.assertEqual(install("both").returncode, 0)
        self.assertTrue((app / "libtinyasr.so").exists())
        self.assertTrue((app / "libwhistle.so").exists())
        (app / "personal.txt").touch()
        self.assertEqual(install("whistle").returncode, 0)
        self.assertFalse((app / "models").exists())
        self.assertFalse((app / "libtinyasr.so").exists())
        self.assertTrue((app / "whistle.cact").exists())
        self.assertEqual(install("tinyasr").returncode, 0)
        self.assertFalse((app / "whistle.cact").exists())
        self.assertFalse((app / "libwhistle.so").exists())
        (self.root / "whistle.cact").write_bytes(b"corrupt")
        self.assertNotEqual(install("whistle").returncode, 0)
        self.assertTrue((app / "models/en.tzf.gz").exists())
        self.assertTrue((app / "personal.txt").exists())
        self.assertTrue((stage / "usr/bin/murmur").samefile(app / "murmur.py"))
        for helper in ("indicator.py", "captions.py", "caption_style.py"):
            self.assertTrue((app / helper).is_file(), helper)
