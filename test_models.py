import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import models


class ModelTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        for name, value in (("BASE", self.base), ("GPU_MODEL", replace(models.GPU_MODEL, bin_size=1)),
                            ("CPU_MODEL", replace(models.CPU_MODEL, bin_size=1))):
            patcher = patch.object(models, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def add(self, model):
        model.path.mkdir()
        (model.path / "model.bin").write_bytes(b"x")

    def test_a_model_that_was_cut_short_is_not_ready(self):
        self.add(models.GPU_MODEL)
        self.assertTrue(models.GPU_MODEL.is_ready())
        (models.GPU_MODEL.path / "model.bin").write_bytes(b"")
        self.assertFalse(models.any_ready())

    def test_download_replaces_a_damaged_model(self):
        self.add(models.CPU_MODEL)

        def fake(repo, local_dir, **_):
            local_dir.mkdir()
            (local_dir / "model.bin").write_bytes(b"y")

        with patch("huggingface_hub.snapshot_download", fake):
            models.download(models.CPU_MODEL, lambda _: None)
        self.assertEqual((models.CPU_MODEL.path / "model.bin").read_bytes(), b"y")

    def test_chooses_model_for_the_hardware(self):
        for count, expected in ((1, models.GPU_MODEL), (0, models.CPU_MODEL)):
            with patch("ctranslate2.get_cuda_device_count", return_value=count):
                self.assertIs(models.choose("auto"), expected)

    def test_download_is_ready_only_when_complete(self):
        def fake(repo, local_dir, **_):
            local_dir.mkdir(exist_ok=True)
            (local_dir / "model.bin").write_bytes(b"x")
            (local_dir / "config.json").write_text("{}")
            if fail:
                raise OSError("Connection lost")

        with patch("huggingface_hub.snapshot_download", fake):
            fail = True
            with self.assertRaises(OSError):
                models.download(models.CPU_MODEL, lambda _: None)
            self.assertFalse(models.CPU_MODEL.is_ready())
            fail = False
            models.download(models.CPU_MODEL, lambda _: None)
        self.assertTrue(models.CPU_MODEL.is_ready())
        self.assertEqual([p.name for p in self.base.iterdir()], ["model-small"])

    def test_auto_falls_back_to_the_cpu_and_its_model(self):
        self.add(models.GPU_MODEL)
        self.add(models.CPU_MODEL)
        opened = []

        def fake(path, device, compute_type):
            opened.append((Path(path).name, device, compute_type))
            if device == "cuda":
                raise RuntimeError("Library not found")
            return unittest.mock.Mock(**{"transcribe.return_value": ([], None)})

        with patch("faster_whisper.WhisperModel", fake), \
                patch("ctranslate2.get_cuda_device_count", return_value=1), \
                self.assertLogs("whisper_brew", "WARNING"):
            models.open_model("auto", "pt")
        self.assertEqual(opened, [("model", "cuda", "float16"), ("model-small", "cpu", "int8")])


if __name__ == "__main__":
    unittest.main()
