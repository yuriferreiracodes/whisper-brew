"""Hold F8 or click the floating button to dictate into the active window.
Whisper large-v3-turbo runs locally on the GPU or CPU. Qt provides the desktop UI."""
import ctypes
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path

from i18n import set_language, t
from settings import DEFAULTS, load_settings, save_settings, start_with_windows

BASE = Path(__file__).resolve().parent

SETTINGS_FILE = BASE / "settings.json"
BUTTON = 44                   # Button diameter in logical pixels
MARGIN = 14                   # Distance from the corner

logging.basicConfig(filename=BASE / "whisper_brew.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
log = logging.getLogger("whisper_brew")
logging.getLogger("httpx").setLevel(logging.WARNING)  # Keep download URLs out of the log

settings = load_settings(SETTINGS_FILE)
set_language(settings["ui_language"])

# Allow only one instance.
_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\WhisperBrew")
if ctypes.windll.kernel32.GetLastError() == 183:
    ctypes.windll.user32.MessageBoxW(None, t("running"), "Whisper Brew", 0x40)
    sys.exit(0)

# CUDA DLLs installed with pip
_sp = BASE / ".venv" / "Lib" / "site-packages" / "nvidia"
for sub in ("cublas", "cudnn", "cuda_nvrtc"):
    d = _sp / sub / "bin"
    if d.is_dir():
        os.add_dll_directory(str(d))
        os.environ["PATH"] = str(d) + os.pathsep + os.environ["PATH"]

from recorder import Recorder, SAMPLE_RATE  # noqa: E402

import sounddevice as sd      # noqa: E402
import keyboard               # noqa: E402
import pyperclip              # noqa: E402
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal  # noqa: E402
from PySide6.QtGui import QAction, QBrush, QColor, QCursor, QPainter, QPen, QRadialGradient  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget  # noqa: E402

import models  # noqa: E402  After PySide6, which brings the C++ runtime
from art import AMBER, GRAY, RED, WHITE, mic_renderer, tray_icon  # noqa: E402
from wizard import SettingsDialog, Wizard  # noqa: E402

user32 = ctypes.windll.user32

STATES = ("setup", "loading", "idle", "recording", "transcribing", "mic_error", "error")


def input_devices():
    """Return (index, name) for the microphones of the default audio system."""
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] and d["hostapi"] == sd.default.hostapi]


def open_stream(**options):
    """Open the chosen microphone, or the Windows default if it is missing."""
    name = settings["microphone"]
    device = next((i for i, n in input_devices() if n == name), None) if name else None
    if name and device is None:
        log.warning("The chosen microphone is missing. Using the default")
    return sd.InputStream(device=device, **options)


class Bridge(QObject):
    state_changed = Signal(str)
    settings_changed = Signal()


class WhisperBrew:
    def __init__(self, bridge):
        self.bridge = bridge
        self.settings = settings
        self.state = "loading"
        self.model = None
        self.hook = None
        self.recorder = Recorder(open_stream)
        self.target_hwnd = None
        self.lock = threading.Lock()
        self.jobs = queue.Queue()

    def set_state(self, s):
        self.state = s
        self.bridge.state_changed.emit(s)

    def label(self):
        return t(self.state, key=settings["hotkey"].upper())

    def language(self):
        return None if settings["language"] == "auto" else settings["language"]

    # ---------- Settings ----------
    def apply(self, changes, autostart):
        """Save changes and use them now. Leave autostart alone when it is None."""
        save_settings(SETTINGS_FILE, {**settings, **changes})
        settings.update(changes)
        if autostart is not None:
            start_with_windows(autostart, BASE / "start.vbs")
        set_language(settings["ui_language"])
        self.bind_hotkey()
        self.bridge.settings_changed.emit()

    def bind_hotkey(self):
        if self.hook:
            keyboard.unhook(self.hook)
            self.hook = None
        try:
            keyboard.key_to_scan_codes(settings["hotkey"])
        except ValueError:
            log.warning("Unknown hotkey in settings.json. Using the default")
            settings["hotkey"] = DEFAULTS["hotkey"]
        # One hook for both events: keyboard cannot remove two hooks on one key.
        self.hook = keyboard.hook_key(settings["hotkey"], self.on_hotkey, suppress=True)

    def on_hotkey(self, event):
        if event.event_type == keyboard.KEY_DOWN:
            self.start()
        else:
            self.stop()

    def quit(self):
        os._exit(0)

    # ---------- Model ----------
    def load_model(self):
        """Load the model and return True when it is ready."""
        self.set_state("loading")
        try:
            self.model = models.open_model(settings["device"], self.language())
        except Exception:
            log.exception("Failed to load the model")
            self.set_state("error")
            return False
        self.set_state("idle")
        return True

    # ---------- Recording ----------
    def start(self):
        with self.lock:
            if self.state not in ("idle", "mic_error"):
                return
            self.target_hwnd = user32.GetForegroundWindow()
            try:
                self.recorder.start()
            except Exception:
                log.exception("Failed to open the microphone")
                self.set_state("mic_error")
                return
            self.set_state("recording")

    def stop(self):
        with self.lock:
            if self.state != "recording":
                return
            try:
                audio = self.recorder.stop()
            except Exception:
                log.exception("Failed to finish recording")
                self.set_state("mic_error")
                return
            if audio is None:
                self.set_state("idle")
                return
            self.set_state("transcribing")
            self.jobs.put((audio, self.target_hwnd))

    def toggle(self):
        if self.state == "recording":
            self.stop()
        else:
            self.start()

    def worker(self):
        while True:
            audio, hwnd = self.jobs.get()
            try:
                t = time.time()
                segs, _ = self.model.transcribe(audio, language=self.language(), beam_size=5, vad_filter=True,
                                                condition_on_previous_text=False,
                                                initial_prompt=settings["initial_prompt"])
                text = " ".join(s.text.strip() for s in segs).strip()
                log.info("%.1fs of audio -> %.2fs", len(audio) / SAMPLE_RATE, time.time() - t)
                if settings["log_transcripts"]:
                    log.info("Text: %s", text)
                if text:
                    paste(text, hwnd)
            except Exception:
                log.exception("Transcription failed")
            self.set_state("idle")


def paste(text, hwnd):
    try:
        old = pyperclip.paste()
    except Exception:
        old = None
    pyperclip.copy(text)
    if hwnd and user32.GetForegroundWindow() != hwnd:
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.08)
    keyboard.send("ctrl+v")
    time.sleep(0.25)
    if old is not None:
        pyperclip.copy(old)


# ---------- Floating button ----------
class FloatingButton(QWidget):
    PAD = 14  # Space for the shadow and halo

    def __init__(self, app: WhisperBrew):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.app = app
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        side = BUTTON + 2 * self.PAD
        self.setFixedSize(side, side)
        self.setCursor(Qt.PointingHandCursor)
        self.hover = False
        self.press_pos = None
        self.dragged = False
        self.t0 = time.time()
        self.anim = QTimer(self, interval=16, timeout=self.update)
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - side - MARGIN + self.PAD, geo.bottom() - side - MARGIN + self.PAD)

    def showEvent(self, e):
        super().showEvent(e)
        hwnd = int(self.winId())  # Keep clicks from taking focus
        GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE)

    def on_state(self, s):
        if s in ("recording", "transcribing"):
            self.t0 = time.time()
            self.anim.start()
        else:
            self.anim.stop()
        self.update()

    # ---- Drawing ----
    def paintEvent(self, _):
        st = self.app.state
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = BUTTON / 2
        t = time.time() - self.t0

        # Soft shadow
        g = QRadialGradient(c + QPointF(0, 2), r + self.PAD * 0.8)
        g.setColorAt(r / (r + self.PAD * 0.8) * 0.85, QColor(0, 0, 0, 90))
        g.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(c + QPointF(0, 2), r + self.PAD * 0.8, r + self.PAD * 0.8)

        # Pulsing halo while recording
        if st == "recording":
            for k in range(2):
                ph = ((t * 0.9) + k * 0.5) % 1.0
                rr = r + 1 + ph * (self.PAD - 2)
                col = QColor(RED)
                col.setAlphaF(0.55 * (1 - ph))
                p.setPen(QPen(col, 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, rr, rr)

        # Button body
        fill = QColor("#2a2c31" if self.hover else "#1c1d21")
        if st == "recording":
            fill = QColor(RED)
        elif st in ("error", "mic_error"):
            fill = QColor("#7f1d1d")
        p.setPen(QPen(QColor(255, 255, 255, 34), 1) if st != "recording" else Qt.NoPen)
        p.setBrush(fill)
        p.drawEllipse(c, r, r)

        # Transcription spinner
        if st == "transcribing":
            pen = QPen(QColor(AMBER), 2.5)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            rr = r - 3
            p.drawArc(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr), int(-t * 360 * 16) % (360 * 16), 100 * 16)

        # Microphone
        color = {"transcribing": AMBER, "loading": GRAY, "setup": GRAY}.get(st, WHITE)
        g = BUTTON * 0.52
        mic_renderer(color, 2.0).render(p, QRectF(c.x() - g / 2, c.y() - g / 2, g, g))
        p.end()

    # ---- Click to toggle recording or drag to move ----
    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press_pos = e.globalPosition().toPoint()
            self.win_pos = self.pos()
            self.dragged = False

    def mouseMoveEvent(self, e):
        if self.press_pos is None:
            return
        d = e.globalPosition().toPoint() - self.press_pos
        if self.dragged or d.manhattanLength() > 5:
            self.dragged = True
            self.move(self.win_pos + d)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.press_pos is not None and not self.dragged:
            threading.Thread(target=self.app.toggle, daemon=True).start()
        self.press_pos = None

    def contextMenuEvent(self, e):
        self.menu.popup(QCursor.pos())


def main():
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    bridge = Bridge()
    app = WhisperBrew(bridge)

    icons = {s: tray_icon(s) for s in STATES}
    qapp.setWindowIcon(tray_icon("recording"))
    btn = FloatingButton(app)
    windows = {}  # Keep open windows alive

    def open_settings():
        if "wizard" in windows:
            windows["wizard"].activateWindow()
            return
        if "settings" not in windows:
            dialog = windows["settings"] = SettingsDialog(app, [n for _, n in input_devices()])
            dialog.finished.connect(lambda _: windows.pop("settings").deleteLater())
            dialog.show()
        windows["settings"].raise_()
        windows["settings"].activateWindow()

    menu = QMenu()
    status = QAction(menu)
    status.setEnabled(False)
    menu.addAction(status)
    menu.addSeparator()
    act_rec = menu.addAction("")
    act_rec.triggered.connect(lambda: threading.Thread(target=app.toggle, daemon=True).start())
    act_btn = menu.addAction("")
    act_btn.setCheckable(True)
    act_btn.setChecked(True)
    act_btn.toggled.connect(lambda on: btn.setVisible(on))
    act_settings = menu.addAction("")
    act_settings.triggered.connect(open_settings)
    act_log = menu.addAction("")
    act_log.triggered.connect(lambda: os.startfile(BASE / "whisper_brew.log"))
    menu.addSeparator()
    act_quit = menu.addAction("")
    act_quit.triggered.connect(app.quit)
    btn.menu = menu

    tray = QSystemTrayIcon(icons["loading"])
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: threading.Thread(target=app.toggle, daemon=True).start()
                           if reason == QSystemTrayIcon.Trigger else None)

    def on_state(_=None):
        tray.setIcon(icons[app.state])
        tray.setToolTip(f"Whisper Brew — {app.label()}")
        status.setText(f"Whisper Brew — {app.label()}")
        btn.on_state(app.state)

    def retranslate():
        for action, key in ((act_rec, "record"), (act_btn, "show_button"), (act_settings, "settings"),
                            (act_log, "open_log"), (act_quit, "quit")):
            action.setText(t(key))
        btn.setToolTip(t("tooltip", key=settings["hotkey"].upper()))
        on_state()

    bridge.state_changed.connect(on_state)
    bridge.settings_changed.connect(retranslate)
    app.bind_hotkey()
    threading.Thread(target=app.worker, daemon=True).start()

    if settings["setup_done"] and models.any_ready():
        btn.show()
        threading.Thread(target=app.load_model, daemon=True).start()
    else:
        app.state = "setup"
        wizard = windows["wizard"] = Wizard(app, bridge, [n for _, n in input_devices()])

        def finish_setup():
            windows.pop("wizard").deleteLater()
            btn.setVisible(act_btn.isChecked())

        wizard.finished.connect(finish_setup)
        wizard.show()
    retranslate()
    tray.show()

    sys.exit(qapp.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Fatal error")
        raise
