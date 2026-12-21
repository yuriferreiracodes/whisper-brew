"""Hold F8 or click the floating button to dictate into the active window.
Whisper large-v3-turbo runs locally on the GPU. Qt provides the desktop UI."""
import ctypes
import logging
import math
import os
import queue
import sys
import threading
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent

# ---------------- Settings ----------------
HOTKEY = "f8"                 # Hold to speak
LANGUAGE = "pt"               # None = detect automatically
MODEL_DIR = BASE / "model"    # faster-whisper large-v3-turbo
BUTTON = 44                   # Button diameter in logical pixels
MARGIN = 14                   # Distance from the corner
# Help Whisper recognize technical terms.
INITIAL_PROMPT = ("Claude, Claude Code, Python, Rust, LangGraph, LangChain, RAG, LLM, API, "
                  "deploy, commit, pull request, Laravel, Docker, Terraform, n8n, prompt.")
# ----------------------------------------------

logging.basicConfig(filename=BASE / "whisper_brew.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
log = logging.getLogger("whisper_brew")

# Allow only one instance.
_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\WhisperBrew")
if ctypes.windll.kernel32.GetLastError() == 183:
    ctypes.windll.user32.MessageBoxW(None, "Whisper Brew is already running. Check the system tray.", "Whisper Brew", 0x40)
    sys.exit(0)

# CUDA DLLs installed with pip
_sp = BASE / ".venv" / "Lib" / "site-packages" / "nvidia"
for sub in ("cublas", "cudnn", "cuda_nvrtc"):
    d = _sp / sub / "bin"
    if d.is_dir():
        os.add_dll_directory(str(d))
        os.environ["PATH"] = str(d) + os.pathsep + os.environ["PATH"]

import numpy as np            # noqa: E402
import sounddevice as sd      # noqa: E402
import keyboard               # noqa: E402
import pyperclip              # noqa: E402
from PySide6.QtCore import QByteArray, QObject, QPointF, QRectF, Qt, QTimer, Signal  # noqa: E402
from PySide6.QtGui import (QAction, QBrush, QColor, QCursor, QIcon, QPainter, QPen,  # noqa: E402
                           QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget  # noqa: E402

user32 = ctypes.windll.user32
SR = 16000

LABELS = {
    "loading": "Loading model…",
    "idle": f"Ready — hold {HOTKEY.upper()} or click the button",
    "recording": "Recording… (release the key or click to stop)",
    "transcribing": "Transcribing…",
    "error": "Error — see whisper_brew.log",
}

RED, AMBER, WHITE, GRAY = "#ef4444", "#f59e0b", "#ffffff", "#9ca3af"

MIC_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}"
 stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round">
 <rect x="8.75" y="2" width="6.5" height="12.5" rx="3.25" fill="{c}" stroke="none"/>
 <path d="M5 11a7 7 0 0 0 14 0"/>
 <path d="M12 18v3.5"/>
</svg>"""

_svg_cache = {}


def mic_renderer(color, width=2.0):
    key = (color, width)
    if key not in _svg_cache:
        _svg_cache[key] = QSvgRenderer(QByteArray(MIC_SVG.format(c=color, w=width).encode()))
    return _svg_cache[key]


# ---------- Render the tray icon at each size ----------
def tray_icon(state):
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        if state in ("recording", "transcribing"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(RED if state == "recording" else AMBER))
            p.drawEllipse(QRectF(0.5, 0.5, size - 1, size - 1))
            pad = size * 0.2
            mic_renderer(WHITE if state == "recording" else "#1f2937", 2.4).render(
                p, QRectF(pad, pad, size - 2 * pad, size - 2 * pad))
        else:
            color = {"idle": WHITE, "loading": GRAY, "error": RED}[state]
            pad = size * 0.04
            mic_renderer(color, 2.2).render(p, QRectF(pad, pad, size - 2 * pad, size - 2 * pad))
        p.end()
        icon.addPixmap(pm)
    return icon


class Bridge(QObject):
    state_changed = Signal(str)


class WhisperBrew:
    def __init__(self, bridge):
        self.bridge = bridge
        self.state = "loading"
        self.model = None
        self.frames = []
        self.stream = None
        self.target_hwnd = None
        self.lock = threading.Lock()
        self.jobs = queue.Queue()

    def set_state(self, s):
        self.state = s
        self.bridge.state_changed.emit(s)

    # ---------- Model ----------
    def load_model(self):
        try:
            from faster_whisper import WhisperModel
            t = time.time()
            self.model = WhisperModel(str(MODEL_DIR), device="cuda", compute_type="float16")
            self.model.transcribe(np.zeros(SR, dtype=np.float32), language=LANGUAGE)  # Warm up
            log.info("Model loaded in %.1fs", time.time() - t)
            self.set_state("idle")
        except Exception:
            log.exception("Failed to load the model")
            self.set_state("error")

    # ---------- Recording ----------
    def start(self):
        with self.lock:
            if self.state != "idle":
                return
            self.target_hwnd = user32.GetForegroundWindow()
            self.frames = []
            try:
                self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                                             callback=lambda d, *_: self.frames.append(d.copy()))
                self.stream.start()
            except Exception:
                log.exception("Failed to open the microphone")
                self.set_state("error")
                return
            self.set_state("recording")

    def stop(self):
        with self.lock:
            if self.state != "recording":
                return
            self.stream.stop()
            self.stream.close()
            self.stream = None
            audio = np.concatenate(self.frames)[:, 0] if self.frames else np.zeros(0, np.float32)
            if len(audio) < SR * 0.3:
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
                segs, _ = self.model.transcribe(audio, language=LANGUAGE, beam_size=5, vad_filter=True,
                                                condition_on_previous_text=False,
                                                initial_prompt=INITIAL_PROMPT)
                text = " ".join(s.text.strip() for s in segs).strip()
                log.info("%.1fs of audio -> %.2fs: %s", len(audio) / SR, time.time() - t, text)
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
        self.setToolTip(f"Whisper Brew — click or hold {HOTKEY.upper()}")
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
        fill = {"recording": QColor(RED), "error": QColor("#7f1d1d")}.get(
            st, QColor("#2a2c31") if self.hover else QColor("#1c1d21"))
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
        color = {"recording": WHITE, "transcribing": AMBER, "loading": GRAY, "error": WHITE}.get(st, WHITE)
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

    icons = {s: tray_icon(s) for s in LABELS}
    btn = FloatingButton(app)

    menu = QMenu()
    status = QAction(menu)
    status.setEnabled(False)
    menu.addAction(status)
    menu.addSeparator()
    act_rec = menu.addAction("Record / stop")
    act_rec.triggered.connect(lambda: threading.Thread(target=app.toggle, daemon=True).start())
    act_btn = menu.addAction("Show floating button")
    act_btn.setCheckable(True)
    act_btn.setChecked(True)
    act_btn.toggled.connect(lambda on: btn.setVisible(on))
    menu.addAction("Open log").triggered.connect(lambda: os.startfile(BASE / "whisper_brew.log"))
    menu.addSeparator()
    menu.addAction("Quit").triggered.connect(lambda: os._exit(0))
    btn.menu = menu

    tray = QSystemTrayIcon(icons["loading"])
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: threading.Thread(target=app.toggle, daemon=True).start()
                           if reason == QSystemTrayIcon.Trigger else None)

    def on_state(s):
        tray.setIcon(icons[s])
        tray.setToolTip(f"Whisper Brew — {LABELS[s]}")
        status.setText(f"Whisper Brew — {LABELS[s]}")
        btn.on_state(s)

    bridge.state_changed.connect(on_state)
    on_state("loading")
    tray.show()
    btn.show()

    threading.Thread(target=app.load_model, daemon=True).start()
    threading.Thread(target=app.worker, daemon=True).start()
    keyboard.on_press_key(HOTKEY, lambda e: app.start(), suppress=True)
    keyboard.on_release_key(HOTKEY, lambda e: app.stop(), suppress=True)

    sys.exit(qapp.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Fatal error")
        raise
