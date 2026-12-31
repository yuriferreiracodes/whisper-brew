"""End-to-end checks on a real Windows desktop. Run: python e2e.py [scenario ...]

They use the real model, hotkey hook, clipboard and windows. Only the microphone is
replaced, with sentences spoken by a Windows voice. The checks move the focus, so each
one waits until nobody uses the PC, then puts the clipboard back.
Use --source to test another copy of the app and --models to reuse downloaded models."""

import argparse
import ctypes
import difflib
import faulthandler
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
PHRASES = {
    "pt": ("Microsoft Maria Desktop", ["Bom dia, a reunião foi marcada para quinta-feira às dez horas.",
                                       "Preciso comprar pão, leite e café antes de voltar para casa.",
                                       "O médico pediu novos exames para a próxima semana."]),
    "en": ("Microsoft Zira Desktop", ["Good morning, the meeting is on Thursday at ten o'clock.",
                                      "Please send me the report before the end of the day."]),
}
KEY = "f24"  # No physical keyboard sends it by accident
BLANK_IMAGE = (40).to_bytes(4, "little") + (8).to_bytes(4, "little") * 2 + \
    b"\x01\x00\x20\x00" + bytes(24) + b"\x10\x80\xf0\xff" * 64
user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = wintypes.HWND


# ---------- A separate app that receives the text ----------
def target_app(title):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QPlainTextEdit

    class Box(QPlainTextEdit):
        delay = 0.0

        def keyPressEvent(self, e):
            if e.key() == Qt.Key_V and e.modifiers() & Qt.ControlModifier:
                time.sleep(self.delay)  # A busy app reads the clipboard late
            super().keyPressEvent(e)

    app = QApplication([])
    box = Box()
    box.delay = float(os.environ.get("E2E_DELAY", "0"))
    box.setWindowTitle(title)
    box.resize(420, 120)
    box.textChanged.connect(lambda: print(json.dumps(box.toPlainText()), flush=True))
    box.show()
    print(int(box.winId()), flush=True)
    app.exec()


class Target:
    def __init__(self, title, delay=0.0):
        self.process = subprocess.Popen([sys.executable, __file__, "--target", title], stdout=subprocess.PIPE,
                                        text=True, env={**os.environ, "E2E_DELAY": str(delay)})
        self.hwnd = int(self.process.stdout.readline())
        self.text = ""
        threading.Thread(target=self.read, daemon=True).start()
        time.sleep(0.3)

    def read(self):
        for line in self.process.stdout:
            self.text = json.loads(line)

    def close(self):
        self.process.kill()
        self.process.wait()


# ---------- Desktop helpers ----------
def idle_seconds():
    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]
    info = Info(8, 0)
    user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) / 1000


def wait_until(check, timeout):
    from PySide6.QtCore import QCoreApplication
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()  # Deliver the focus changes to the app
        if check():
            return True
        time.sleep(0.02)
    return False


def focus(hwnd):
    """Windows only lets the app with the last input change the focus, so tap Alt first."""
    for _ in range(5):
        user32.keybd_event(0x12, 0, 0, 0)
        user32.SetForegroundWindow(wintypes.HWND(hwnd))
        user32.keybd_event(0x12, 0, 2, 0)
        if wait_until(lambda: user32.GetForegroundWindow() == hwnd, 0.4):
            time.sleep(0.1)
            return
    raise Skip("Windows refused to move the focus")


def key(down, vk=0x87, scan=0x76):
    """Send F24. The keyboard library ignores the events that it sends itself."""
    user32.keybd_event(vk, scan, 0 if down else 2, 0)


class Skip(Exception):
    pass


def speak(folder):
    """Create one 16 kHz mono WAV per sentence and return {(language, index): samples}."""
    import numpy as np
    lines = ["Add-Type -AssemblyName System.Speech",
             "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')"]
    for lang, (voice, sentences) in PHRASES.items():
        for i, sentence in enumerate(sentences):
            quoted = sentence.replace("'", "''")
            lines += ["$s = New-Object System.Speech.Synthesis.SpeechSynthesizer", f"$s.SelectVoice('{voice}')",
                      f"$s.SetOutputToWaveFile('{folder}\\{lang}{i}.wav', $f)", f"$s.Speak('{quoted}')", "$s.Dispose()"]
    script = Path(folder, "speak.ps1")
    script.write_text("\n".join(lines), encoding="utf-8-sig")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], check=True)
    audio = {}
    for lang, (_, sentences) in PHRASES.items():
        for i in range(len(sentences)):
            with wave.open(str(Path(folder, f"{lang}{i}.wav"))) as w:
                data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            audio[lang, i] = (data / 32768).astype(np.float32).reshape(-1, 1)
    return audio


def words(text):
    return re.findall(r"\w+", text.lower())


def error_rate(expected, got):
    a, b = words(expected), words(got)
    same = sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return (max(len(a), len(b)) - same) / len(a)


# ---------- Test bench ----------
class Bench:
    def __init__(self, models_dir):
        import models
        import whisper_brew
        self.wb, self.models = whisper_brew, models
        self.audio = speak(tempfile.mkdtemp(prefix="wb-speech-"))
        self.say = self.audio["pt", 0]
        self.sentence = PHRASES["pt"][1][0]
        self.open_delay = 0.0
        self.open_error = None
        models.BASE = Path(models_dir)
        whisper_brew.settings.update(hotkey=KEY, language="pt", microphone="", device="auto")
        whisper_brew.open_stream = self.open_stream
        self.notices = queue.Queue()
        self.bridge = whisper_brew.Bridge()
        self.app = whisper_brew.WhisperBrew(self.bridge)
        if hasattr(self.bridge, "notice"):
            from PySide6.QtCore import Qt
            self.bridge.notice.connect(self.notices.put, Qt.DirectConnection)

    def open_stream(self, callback, **_):
        time.sleep(self.open_delay)
        if self.open_error:
            raise self.open_error
        bench = self

        class Stream:
            def start(self):
                callback(bench.say, len(bench.say), None, None)

            def stop(self):
                pass

            close = stop
        return Stream()

    def start(self):
        if not self.app.load_model():
            sys.exit("The model did not load. Use --models to choose its folder")
        if hasattr(self.wb, "watch_foreground"):
            self.watcher = self.wb.watch_foreground(self.app.on_foreground)
        self.app.bind_hotkey()
        threading.Thread(target=self.app.worker, daemon=True).start()

    def busy(self):
        return self.app.state in ("recording", "transcribing")

    def hold_key(self, seconds=0.35):
        key(True)
        time.sleep(seconds)
        key(False)

    def dictate(self, before_paste=None):
        """Hold the key and wait for the text. before_paste runs right before the paste."""
        original = self.wb.paste
        if before_paste:
            def paste(*args):
                before_paste()
                return original(*args)
            self.wb.paste = paste
        try:
            self.hold_key()
            if not wait_until(self.busy, 2):
                raise AssertionError("the key did not start a recording")
            if not wait_until(lambda: not self.busy(), 15):
                raise AssertionError(f"stuck in {self.app.state}")
        finally:
            self.wb.paste = original
        time.sleep(1)  # The app restores the clipboard

    def check_text(self, got, where):
        rate = error_rate(self.sentence, got)
        assert rate <= 0.2, f"{where} got {got!r}"


# ---------- Scenarios ----------
def types_into_the_window(b):
    t = Target("e2e A")
    try:
        b.clip.set_text("OLD CLIPBOARD")
        focus(t.hwnd)
        b.dictate()
        b.check_text(t.text, "the window")
        assert b.clip.get_text() == "OLD CLIPBOARD", "the old clipboard did not come back"
    finally:
        t.close()


def returns_to_the_first_window(b):
    a, other = Target("e2e A"), Target("e2e B")
    try:
        focus(a.hwnd)
        b.dictate(before_paste=lambda: focus(other.hwnd))
        assert not other.text, f"the wrong window got {other.text!r}"
        if not a.text:  # Windows may refuse the focus change. The text must survive.
            b.check_text(b.clip.get_text(), "the clipboard")
            assert not b.notices.empty(), "no message told the user"
            return "Windows kept the focus. Text left on the clipboard"
        b.check_text(a.text, "the first window")
    finally:
        a.close()
        other.close()


def closed_window_keeps_the_text(b):
    a, other = Target("e2e A"), Target("e2e B")

    def close_first():
        a.close()
        focus(other.hwnd)
    try:
        focus(a.hwnd)
        b.dictate(before_paste=close_first)
        assert not other.text, f"the wrong window got {other.text!r}"
        b.check_text(b.clip.get_text(), "the clipboard")
        assert not b.notices.empty(), "no message told the user"
    finally:
        a.close()
        other.close()


def tray_click_types_into_the_last_window(b):
    t = Target("e2e A")
    try:
        focus(t.hwnd)
        focus(user32.FindWindowW("Shell_TrayWnd", None))  # A tray click focuses the taskbar
        b.app.start()
        b.app.stop()
        assert wait_until(lambda: not b.busy(), 15)
        time.sleep(0.2)
        b.check_text(t.text, "the window")
    finally:
        t.close()


def busy_app_gets_the_right_text(b):
    t = Target("e2e slow", delay=0.4)
    try:
        b.clip.set_text("OLD CLIPBOARD")
        focus(t.hwnd)
        b.dictate()
        assert wait_until(lambda: t.text, 2), "nothing was typed"
        b.check_text(t.text, "the busy app")
    finally:
        t.close()


def keeps_a_copied_image(b):
    t = Target("e2e A")
    try:
        b.clip.replace([(8, BLANK_IMAGE)])  # CF_DIB
        focus(t.hwnd)
        b.dictate()
        b.check_text(t.text, "the window")
        kept = dict(b.clip.snapshot()).get(8)
        assert kept and kept[:len(BLANK_IMAGE)] == BLANK_IMAGE, "the copied image is gone"
    finally:
        t.close()


def browser(b):
    chrome = next((p for p in (Path(os.environ[v], "Google/Chrome/Application/chrome.exe")
                               for v in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData")) if p.is_file()), None)
    if not chrome:
        raise Skip("Chrome is not installed")
    profile = tempfile.mkdtemp(prefix="wb-chrome-")
    page = Path(profile, "page.html")
    page.write_text("<meta charset=utf-8><title>e2e-ready</title><textarea autofocus "
                    "oninput=\"document.title='e2e:'+value\"></textarea>", encoding="utf-8")
    process = subprocess.Popen([str(chrome), f"--user-data-dir={profile}", "--no-first-run",
                                "--no-default-browser-check", f"--app={page.as_uri()}", "--window-size=480,300"])
    try:
        assert wait_until(lambda: find_window("e2e-ready"), 10), "Chrome did not open"
        time.sleep(0.7)
        hwnd = find_window("e2e-ready")
        focus(hwnd)
        b.dictate()
        b.check_text(title_of(hwnd).removeprefix("e2e:"), "Chrome")
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)


def terminal(b):
    import keyboard
    out = Path(tempfile.mkdtemp(prefix="wb-term-"), "typed.txt")
    code = (f"import ctypes; ctypes.windll.kernel32.SetConsoleTitleW('e2e-console'); "
            f"open(r'{out}', 'w', encoding='utf-8').write(input('> '))")
    process = subprocess.Popen(["conhost.exe", sys.executable, "-c", code])
    try:
        assert wait_until(lambda: find_window("e2e-console"), 10), "the console did not open"
        time.sleep(0.5)
        hwnd = find_window("e2e-console")
        focus(hwnd)
        b.dictate()
        assert b.app.state == "idle", f"state is {b.app.state}"
        front = user32.GetForegroundWindow()
        if front != hwnd:
            raise Skip(f"{title_of(front)[:40]!r} took the focus")
        keyboard.send("enter")
        assert wait_until(lambda: out.is_file() and out.stat().st_size, 3), "nothing was typed"
        b.check_text(out.read_text(encoding="utf-8"), "the console")
    finally:
        process.kill()


def slow_microphone_keeps_the_keyboard_free(b):
    """Windows drops keyboard hooks that take too long, and all typing waits for them."""
    b.open_delay = 0.5
    paste, b.wb.paste = b.wb.paste, lambda *_: []
    try:
        key(True)
        started = time.perf_counter()
        key(True, 0x86, 0x6D)  # F23 must wait for the hook to finish with KEY
        arrived = wait_until(lambda: user32.GetAsyncKeyState(0x86) & 0x8000, 3)
        took = time.perf_counter() - started
        key(False, 0x86, 0x6D)
        assert arrived, "the other key never arrived"
        assert wait_until(b.busy, 2), "the key did not start a recording"
        time.sleep(0.8)
        key(False)
        wait_until(lambda: not b.busy(), 15)
    finally:
        b.open_delay, b.wb.paste = 0.0, paste
    assert took < 0.1, f"other keys waited {took * 1000:.0f} ms"
    return f"{took * 1000:.0f} ms"


def failed_transcription_is_reported(b):
    from unittest.mock import patch
    states = []
    from PySide6.QtCore import Qt
    b.bridge.state_changed.connect(states.append, Qt.DirectConnection)
    with patch.object(b.app, "model", **{"transcribe.side_effect": RuntimeError("CUDA out of memory")}):
        b.hold_key()
        wait_until(b.busy, 2)
        wait_until(lambda: not b.busy(), 5)
    b.bridge.state_changed.disconnect()
    assert b.app.state != "idle", f"the user only saw {states}"
    typed = []
    paste, b.wb.paste = b.wb.paste, lambda text, _: typed.append(text) or []
    try:
        b.app.retry()
        wait_until(lambda: typed, 15)
        wait_until(lambda: not b.busy(), 5)
    finally:
        b.wb.paste = paste
    b.check_text(" ".join(typed), "the retry")


def microphone_failure_recovers(b):
    b.open_error = OSError("Device unavailable")
    try:
        b.hold_key()
        assert wait_until(lambda: b.app.state == "mic_error", 2), f"state is {b.app.state}"
    finally:
        b.open_error = None
    paste, b.wb.paste = b.wb.paste, lambda *_: []
    try:
        b.hold_key()
        assert wait_until(b.busy, 2), "the next recording did not start"
        assert wait_until(lambda: b.app.state == "idle", 15)
    finally:
        b.wb.paste = paste


def accuracy(b):
    """Measure the time and the word error rate. Digits for spoken numbers count as errors."""
    rates, times = [], []
    for (lang, i), audio in b.audio.items():
        started = time.perf_counter()
        segments, _ = b.app.model.transcribe(audio[:, 0], language=lang, beam_size=5, vad_filter=True,
                                             condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments)
        times.append(time.perf_counter() - started)
        rates.append(error_rate(PHRASES[lang][1][i], text))
    report = f"{100 * sum(rates) / len(rates):.0f}% word errors, {sum(times) / len(times):.2f}s per sentence"
    assert max(rates) <= 0.2, report
    return report


def find_window(title):
    return user32.FindWindowW(None, title)


def title_of(hwnd):
    text = ctypes.create_unicode_buffer(500)
    user32.GetWindowTextW(wintypes.HWND(hwnd), text, 500)
    return text.value


DESKTOP = [types_into_the_window, returns_to_the_first_window, closed_window_keeps_the_text,
           tray_click_types_into_the_last_window, busy_app_gets_the_right_text, keeps_a_copied_image,
           browser, terminal]
BACKGROUND = [slow_microphone_keeps_the_keyboard_free, failed_transcription_is_reported,
              microphone_failure_recovers, accuracy]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    names = {s.__name__: s for s in BACKGROUND + DESKTOP}
    parser.add_argument("scenarios", nargs="*", help=", ".join(names))
    parser.add_argument("--source", default=str(HERE))
    parser.add_argument("--models", default=str(HERE))
    parser.add_argument("--idle", type=float, default=4, help="seconds without input before each desktop check")
    parser.add_argument("--wait", type=float, default=60, help="longest wait for an idle PC")
    parser.add_argument("--limit", type=float, default=40, help="stop a stuck check after this many seconds")
    parser.add_argument("--target", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.target:
        return target_app(args.target)

    faulthandler.dump_traceback_later(args.limit, exit=True)
    for folder in Path(sys.prefix, "Lib/site-packages/nvidia").glob("*/bin"):
        os.add_dll_directory(str(folder))
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"
    sys.path[:0] = [args.source, str(HERE)]
    from PySide6.QtWidgets import QApplication
    _qt = QApplication([])
    import clipboard
    bench = Bench(args.models)
    bench.clip = clipboard
    bench.start()
    print(f"Model ready on {bench.app.model.model.device}", flush=True)
    failed = 0
    for name in args.scenarios or names:
        scenario = names[name]
        while not bench.notices.empty():
            bench.notices.get()
        saved = None
        try:
            if scenario in DESKTOP:
                if not wait_until(lambda: idle_seconds() >= args.idle, args.wait):
                    raise Skip("somebody is using the PC")
                saved = clipboard.snapshot()
            faulthandler.dump_traceback_later(args.limit, exit=True)
            result, detail = "PASS", scenario(bench) or ""
        except Skip as e:
            result, detail = "SKIP", e
        except Exception as e:
            result, detail = "FAIL", f"{type(e).__name__}: {e}"
            failed += 1
        finally:
            faulthandler.cancel_dump_traceback_later()
            if saved is not None:
                clipboard.replace(saved)
        print(f"{result}  {name}  {detail}", flush=True)
    sys.stdout.flush()
    os._exit(1 if failed else 0)


if __name__ == "__main__":
    main()
