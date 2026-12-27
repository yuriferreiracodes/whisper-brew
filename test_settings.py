import json
import tempfile
import unittest
from pathlib import Path

from settings import DEFAULTS, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings.json"

    def test_missing_file_uses_private_defaults(self):
        self.assertEqual(load_settings(self.path), DEFAULTS)
        self.assertIs(DEFAULTS["log_transcripts"], False)

    def test_saves_and_loads_changes(self):
        changed = {**DEFAULTS, "microphone": "Câmera", "setup_done": True}
        save_settings(self.path, changed)
        self.assertEqual(load_settings(self.path), changed)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["settings.json"])

    def test_merges_partial_file_saved_with_bom(self):
        self.path.write_text('{"language": "es", "initial_prompt": "ação"}', encoding="utf-8-sig")
        self.assertEqual(load_settings(self.path),
                         {**DEFAULTS, "language": "es", "initial_prompt": "ação"})

    def test_ignores_invalid_values_and_keeps_valid_ones(self):
        self.path.write_text(json.dumps({"language": "xx", "device": 1, "log_transcripts": "false",
                                         "hotkey": "f9", "unknown": 1}), encoding="utf-8")
        with self.assertLogs("whisper_brew", "WARNING") as logs:
            self.assertEqual(load_settings(self.path), {**DEFAULTS, "hotkey": "f9"})
        self.assertEqual(len(logs.output), 3)

    def test_uses_defaults_without_overwriting_a_broken_file(self):
        for content in ('{"hotkey": ', "[]"):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")
                with self.assertLogs("whisper_brew", "WARNING"):
                    self.assertEqual(load_settings(self.path), DEFAULTS)
                self.assertEqual(self.path.read_text(encoding="utf-8"), content)


if __name__ == "__main__":
    unittest.main()
