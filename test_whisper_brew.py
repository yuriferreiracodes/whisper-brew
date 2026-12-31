import os
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import whisper_brew as wb  # noqa: E402

qt = QApplication.instance() or QApplication([])
WINDOW, OTHER, TASKBAR = 100, 200, 300


def until(check, timeout=3):
    end = time.monotonic() + timeout
    while not check():
        if time.monotonic() > end:
            raise AssertionError("Timed out")
        time.sleep(0.005)


class FakeWindows:
    """The parts of user32 that the app uses."""

    def __init__(self):
        self.foreground, self.open, self.allow_focus = WINDOW, {WINDOW, OTHER, TASKBAR}, True

    def GetForegroundWindow(self):
        return self.foreground

    def SetForegroundWindow(self, hwnd):
        if self.allow_focus:
            self.foreground = hwnd

    def IsWindow(self, hwnd):
        return hwnd in self.open

    def IsIconic(self, hwnd):
        return False

    def GetWindowThreadProcessId(self, hwnd, pid):
        return 1

    def GetClassNameW(self, hwnd, name, size):
        name.value = "Shell_TrayWnd" if hwnd == TASKBAR else "Notepad"


class FlowTests(unittest.TestCase):
    """Record, transcribe and paste with a fake microphone, model, keyboard and desktop."""

    def setUp(self):
        self.windows = FakeWindows()
        self.clipboard = [("image", b"png")]
        self.typed = []  # (window, text)
        self.stream_error = None
        fake_clipboard = SimpleNamespace(
            snapshot=lambda: list(self.clipboard), replace=self.set_clipboard,
            set_text=lambda text: self.set_clipboard([("text", text)]),
            get_text=lambda: dict(self.clipboard).get("text", ""))
        for target, name, value in ((wb, "user32", self.windows), (wb, "clipboard", fake_clipboard),
                                    (wb, "PASTE_TIME", 0.02), (wb, "open_stream", self.open_stream),
                                    (wb.keyboard, "send", self.send), (wb.log, "disabled", True)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.states, self.notices = [], []
        bridge = wb.Bridge()
        bridge.state_changed.connect(self.states.append, Qt.DirectConnection)
        bridge.notice.connect(self.notices.append, Qt.DirectConnection)
        self.app = wb.WhisperBrew(bridge)
        self.app.model = Mock()
        self.app.model.transcribe.side_effect = lambda *_, **__: ([SimpleNamespace(text=" hello ")], None)
        self.app.state = "idle"
        threading.Thread(target=self.app.worker, daemon=True).start()

    def set_clipboard(self, items):
        self.clipboard = items

    def send(self, keys):
        self.assertEqual(keys, "ctrl+v")
        self.typed.append((self.windows.foreground, dict(self.clipboard)["text"]))

    def open_stream(self, callback, **_):
        if self.stream_error:
            raise self.stream_error
        sound = np.ones((wb.SAMPLE_RATE, 1), dtype=np.float32)
        return Mock(**{"start.side_effect": lambda: callback(sound, len(sound), None, None)})

    def dictate(self, while_recording=lambda: None):
        self.app.start()
        self.assertEqual(self.app.state, "recording")
        while_recording()
        self.app.stop()
        until(lambda: self.app.state in wb.READY)

    def test_types_and_restores_the_clipboard(self):
        self.dictate()
        self.assertEqual(self.typed, [(WINDOW, "hello")])
        until(lambda: self.clipboard == [("image", b"png")])
        self.assertEqual(self.states, ["recording", "transcribing", "idle"])
        self.assertEqual(self.notices, [])

    def test_keeps_something_copied_right_after_the_paste(self):
        self.dictate()
        self.clipboard = [("text", "copied by the user")]
        time.sleep(0.1)
        self.assertEqual(self.clipboard, [("text", "copied by the user")])

    def test_returns_to_the_window_where_the_recording_started(self):
        self.dictate(lambda: self.windows.SetForegroundWindow(OTHER))
        self.assertEqual(self.typed, [(WINDOW, "hello")])

    def test_leaves_the_text_on_the_clipboard_without_the_window(self):
        def refuse():
            self.windows.foreground, self.windows.allow_focus = OTHER, False

        def close():
            self.windows.open.remove(WINDOW)

        for problem in (refuse, close):
            with self.subTest(problem=problem.__name__):
                self.notices.clear()
                self.windows.foreground = WINDOW
                self.dictate(problem)
                self.assertEqual(self.typed, [])
                self.assertEqual(self.clipboard, [("text", "hello")])
                self.assertEqual(self.app.state, "copied")
                until(lambda: self.notices == ["copied"])

    def test_a_tray_click_uses_the_window_before_the_taskbar(self):
        self.app.on_foreground(WINDOW)
        self.windows.foreground = TASKBAR
        self.app.on_foreground(TASKBAR)
        self.dictate()
        self.assertEqual(self.typed, [(WINDOW, "hello")])

    def test_a_failed_transcription_can_be_retried(self):
        works = self.app.model.transcribe.side_effect
        self.app.model.transcribe.side_effect = RuntimeError("CUDA out of memory")
        self.dictate()
        self.assertEqual(self.app.state, "failed")
        until(lambda: self.notices == ["failed"])
        self.app.model.transcribe.side_effect = works
        self.app.retry()
        until(lambda: self.typed == [(WINDOW, "hello")])
        until(lambda: self.app.state == "idle")
        self.assertIsNone(self.app.failed_job)

    def test_a_locked_clipboard_does_not_lose_the_recording(self):
        with patch.object(wb.clipboard, "snapshot", side_effect=OSError("Locked")):
            self.dictate()
        self.assertEqual(self.app.state, "failed")
        self.assertIsNotNone(self.app.failed_job)

    def test_a_microphone_error_allows_another_try(self):
        self.stream_error = OSError("Unavailable")
        self.app.start()
        self.assertEqual(self.app.state, "mic_error")
        self.stream_error = None
        self.dictate()
        self.assertEqual(self.typed, [(WINDOW, "hello")])

    def test_a_slow_microphone_does_not_block_the_keyboard_hook(self):
        opening, release = threading.Event(), threading.Event()
        stream = self.open_stream

        def slow(**options):
            opening.set()
            release.wait(3)
            return stream(**options)

        self.app.recorder = wb.Recorder(slow)
        started = time.perf_counter()
        self.app.on_hotkey(SimpleNamespace(event_type=wb.keyboard.KEY_DOWN))
        self.assertLess(time.perf_counter() - started, 0.1)
        self.assertTrue(opening.wait(3))
        self.app.on_hotkey(SimpleNamespace(event_type=wb.keyboard.KEY_UP))
        release.set()
        until(lambda: self.typed == [(WINDOW, "hello")])


if __name__ == "__main__":
    unittest.main()
