"""First-run guide and settings window."""

import logging
import math
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

import models
from art import GRAY, RED, WHITE, mic_renderer
from i18n import LANGUAGES, current_language, set_language, t
from settings import starts_with_windows

log = logging.getLogger("whisper_brew")

LINK = ('<a style="color:#fca5a5" href="https://github.com/yuriferreiracodes">'
        'Yuri Ferreira · github.com/yuriferreiracodes</a>')
HOTKEYS = [f"f{n}" for n in range(1, 13)] + ["pause", "scroll lock"]

STYLE = """
QWidget { background: #16171a; color: #e5e7eb; font-family: "Segoe UI"; font-size: 10pt; }
QLabel#title { font-size: 20pt; font-weight: 600; color: white; }
QLabel#muted { color: #9ca3af; }
QComboBox, QPlainTextEdit { background: #23252a; border: 1px solid #3a3d44; border-radius: 6px; padding: 6px; }
QComboBox:focus, QPlainTextEdit:focus { border-color: #ef4444; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: #23252a; selection-background-color: #3a3d44; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #4b5563; border-radius: 4px; min-height: 20px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QPushButton { background: #2a2c31; border: 1px solid #3a3d44; border-radius: 6px; padding: 8px 20px; }
QPushButton:hover, QPushButton:focus { border-color: #9ca3af; }
QPushButton#primary { background: #dc2626; border-color: #dc2626; color: white; font-weight: 600; }
QPushButton#primary:hover, QPushButton#primary:focus { border-color: white; }
QPushButton:disabled, QPushButton#primary:disabled { background: #23252a; border-color: #23252a; color: #6b7280; }
QProgressBar { background: #23252a; border: none; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { background: #ef4444; border-radius: 4px; }
"""


def gigabytes(size):
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB"


def label(name=None):
    w = QLabel()
    w.setWordWrap(True)
    if name:
        w.setObjectName(name)
    return w


class Combo(QComboBox):
    """The style sheet hides the native arrow, so draw one."""

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(GRAY), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 16, self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
        p.end()


def select(combo, value):
    combo.setCurrentIndex(max(0, combo.findData(value)))


class SettingsForm(QWidget):
    """Fields shared by the first-run guide and the settings window."""

    def __init__(self, settings, microphones):
        super().__init__()
        self.mic = Combo()
        self.mic.addItem("", "")
        saved = settings["microphone"]
        for name in microphones + ([saved] if saved and saved not in microphones else []):
            self.mic.addItem(name, name)
        select(self.mic, saved)

        self.hotkey = Combo()
        for key in HOTKEYS + ([settings["hotkey"]] if settings["hotkey"] not in HOTKEYS else []):
            self.hotkey.addItem(key.title(), key)
        select(self.hotkey, settings["hotkey"])

        self.language = Combo()
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.addItem("", "auto")
        select(self.language, settings["language"])

        self.terms = QPlainTextEdit(settings["initial_prompt"])
        self.terms.setFixedHeight(72)
        self.terms.setTabChangesFocus(True)
        self.autostart = QCheckBox()
        self.autostart.setChecked(starts_with_windows())
        self.log_transcripts = QCheckBox()
        self.log_transcripts.setChecked(settings["log_transcripts"])

        self.labels = {k: QLabel() for k in ("microphone", "hotkey", "language", "terms")}
        rows = QFormLayout()
        rows.setVerticalSpacing(10)
        rows.addRow(self.labels["microphone"], self.mic)
        rows.addRow(self.labels["hotkey"], self.hotkey)
        rows.addRow(self.labels["language"], self.language)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addLayout(rows)
        for w in (self.labels["terms"], self.terms, self.autostart, self.log_transcripts):
            box.addWidget(w)
        self.retranslate()

    def retranslate(self):
        for key, w in self.labels.items():
            w.setText(t(key))
        self.mic.setItemText(0, t("default_mic"))
        self.language.setItemText(self.language.count() - 1, t("automatic"))
        self.autostart.setText(t("autostart"))
        self.log_transcripts.setText(t("log_transcripts"))

    def values(self):
        return {"microphone": self.mic.currentData(), "hotkey": self.hotkey.currentData(),
                "language": self.language.currentData(),
                "initial_prompt": self.terms.toPlainText().strip(),
                "log_transcripts": self.log_transcripts.isChecked()}


def try_apply(parent, app, changes, autostart):
    """Save settings and tell the user if that fails."""
    try:
        app.apply(changes, autostart)
        return True
    except OSError:
        log.exception("Could not save the settings")
        QMessageBox.warning(parent, "Whisper Brew", t("save_failed"))
        return False


class SettingsDialog(QDialog):
    def __init__(self, app, microphones):
        super().__init__()
        self.app = app
        self.setStyleSheet(STYLE)
        self.setWindowTitle(f"Whisper Brew — {t('settings_title')}")
        self.setMinimumWidth(480)
        self.ui_language = Combo()
        self.ui_language.addItem(t("automatic"), "auto")
        for code, name in LANGUAGES.items():
            self.ui_language.addItem(name, code)
        select(self.ui_language, app.settings["ui_language"])
        self.form = SettingsForm(app.settings, microphones)

        top = QFormLayout()
        top.addRow(t("ui_language"), self.ui_language)
        cancel, save = QPushButton(t("cancel")), QPushButton(t("save"))
        save.setObjectName("primary")
        save.setDefault(True)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.save)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 20)
        box.setSpacing(14)
        box.addLayout(top)
        box.addWidget(self.form)
        box.addLayout(buttons)

    def save(self):
        changes = {**self.form.values(), "ui_language": self.ui_language.currentData()}
        if try_apply(self, self.app, changes, self.form.autostart.isChecked()):
            self.accept()


class Demo(QWidget):
    """A microphone that listens while a sentence types itself."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(190)
        self.t0 = time.time()
        self.timer = QTimer(self, interval=33, timeout=self.update)

    def showEvent(self, e):
        self.t0 = time.time()
        self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        text = t("demo")
        now = (time.time() - self.t0) % (len(text) * 0.055 + 3.0)
        typed = text[:int(max(0, now - 0.6) / 0.055)]
        speaking = len(typed) < len(text)
        c, r = QPointF(self.width() / 2, 66), 34
        p.setBrush(Qt.NoBrush)
        for k in range(2 if speaking else 0):
            phase = (now * 0.9 + k * 0.5) % 1.0
            halo = QColor(RED)
            halo.setAlphaF(0.55 * (1 - phase))
            p.setPen(QPen(halo, 2))
            p.drawEllipse(c, r + phase * 28, r + phase * 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(RED if speaking else "#2a2c31"))
        p.drawEllipse(c, r, r)
        mic_renderer(WHITE).render(p, QRectF(c.x() - 18, c.y() - 18, 36, 36))

        field = QRectF(24, 144, self.width() - 48, 40)
        p.setPen(QPen(QColor("#3a3d44"), 1))
        p.setBrush(QColor("#23252a"))
        p.drawRoundedRect(field, 6, 6)
        p.setPen(QColor(WHITE))
        p.setFont(QFont("Segoe UI", 10))
        caret = "|" if math.floor(now * 2) % 2 == 0 else ""
        p.drawText(field.adjusted(12, 0, -12, 0), Qt.AlignVCenter | Qt.AlignLeft, typed + caret)
        p.end()


class Wizard(QWidget):
    WELCOME, OPTIONS, MODEL, TRY = range(4)

    finished = Signal()
    model_step = Signal(str, object)  # Sent from the model thread

    def __init__(self, app, bridge, microphones, repair=False):
        super().__init__()
        self.app = app
        self.repair = repair  # Opened because the model did not load
        self.broken = repair
        self.step = "checking"  # State of the model page
        self.model = None
        self.done_bytes = 0
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Whisper Brew")
        self.setFixedSize(560, 540)

        self.titles = [label("title") for _ in range(4)]
        self.pages = QStackedWidget()

        # Welcome
        self.picker = Combo()
        for code, name in LANGUAGES.items():
            self.picker.addItem(name, code)
        select(self.picker, current_language())
        self.welcome = label()
        self.made_by = label("muted")
        self.made_by.setOpenExternalLinks(True)
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(self.picker)
        self.add_page(self.WELCOME, Demo(), self.welcome, None, self.made_by, top=top)

        # Options. Start with the language of the interface.
        self.form = SettingsForm({**app.settings, "language": current_language()}, microphones)
        self.add_page(self.OPTIONS, self.form, None)

        # Model
        self.model_text = label()
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.add_page(self.MODEL, self.model_text, self.bar, None)

        # Try it
        self.try_text = label()
        self.box = QPlainTextEdit()
        self.status = label("muted")
        self.add_page(self.TRY, self.try_text, self.box, self.status)

        self.dots = QLabel()
        self.back, self.next = QPushButton(), QPushButton()
        self.next.setObjectName("primary")
        bottom = QHBoxLayout()
        bottom.addWidget(self.dots)
        bottom.addStretch()
        bottom.addWidget(self.back)
        bottom.addWidget(self.next)
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 24, 32, 24)
        box.addWidget(self.pages)
        box.addLayout(bottom)

        self.picker.currentIndexChanged.connect(self.change_language)
        self.back.clicked.connect(lambda: self.go(self.pages.currentIndex() - 1))
        self.next.clicked.connect(self.advance)
        self.model_step.connect(self.on_model_step)
        bridge.state_changed.connect(self.on_app_state)
        self.refresh()
        if repair:
            self.go(self.MODEL)

    def add_page(self, index, *widgets, top=None):
        """Add a page. None adds flexible space."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        if top:
            box.addLayout(top)
        box.addWidget(self.titles[index])
        for w in widgets:
            box.addWidget(w) if w else box.addStretch()
        self.pages.addWidget(page)

    # ---------- Text and buttons ----------
    def refresh(self):
        page = self.pages.currentIndex()
        for w, key in zip(self.titles, ("welcome_title", "options_title", "model_title", "try_title")):
            w.setText(t(key))
        self.welcome.setText(t("welcome_body"))
        self.made_by.setText(t("made_by", link=LINK))
        self.form.retranslate()
        key = self.app.settings["hotkey"].upper()
        self.try_text.setText(t("try_body", key=key))
        self.box.setPlaceholderText(t("try_hint"))
        self.status.setText(self.app.label())
        self.dots.setText("  ".join("●" if i == page else "○" for i in range(4)))

        size = gigabytes(self.model.size) if self.model else ""
        self.model_text.setText({
            "checking": lambda: t("checking"),
            "need": lambda: t("need_gpu" if self.model is models.GPU_MODEL else "need_cpu", size=size),
            "downloading": lambda: t("downloading", done=gigabytes(self.done_bytes), size=size),
            "loading": lambda: t("loading"),
            "ready": lambda: t("model_ready"),
            "failed": lambda: t("model_failed"),
            "broken": lambda: t("model_broken", size=size),
        }[self.step]())
        self.bar.setVisible(self.step in ("checking", "downloading", "loading"))
        if self.step == "downloading":
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * self.done_bytes / self.model.size))
        else:
            self.bar.setRange(0, 0)  # Busy

        on_model = page == self.MODEL
        action = {"need": "download", "broken": "download", "failed": "retry"}.get(self.step, "next") if on_model else "next"
        self.next.setText(t("finish" if page == self.TRY else action))
        self.next.setEnabled(not on_model or self.step in ("need", "broken", "failed", "ready"))
        self.back.setText(t("back"))
        self.back.setVisible(page > 0)

    def on_app_state(self, _):
        self.refresh()

    def change_language(self):
        code = self.picker.currentData()
        set_language(code)
        select(self.form.language, code)
        self.refresh()

    # ---------- Navigation ----------
    def go(self, page):
        self.pages.setCurrentIndex(page)
        self.refresh()
        if page == self.MODEL and self.step == "checking":
            self.prepare(download=False)
        elif page == self.TRY:
            self.box.setFocus()

    def advance(self):
        page = self.pages.currentIndex()
        if page == self.OPTIONS:
            changes = {**self.form.values(), "ui_language": self.picker.currentData()}
            if not try_apply(self, self.app, changes, self.form.autostart.isChecked()):
                return
        if page == self.MODEL and self.step != "ready":
            self.prepare(download=True)
        elif page == self.TRY:
            self.close()
        else:
            self.go(page + 1)

    def closeEvent(self, e):
        """Once the model works, closing the window completes the setup."""
        if self.step == "ready":
            try_apply(self, self.app, {"setup_done": True}, None)
            self.finished.emit()
        elif self.repair:
            self.finished.emit()
        else:
            self.app.quit()

    # ---------- Model ----------
    def prepare(self, download):
        self.on_model_step("checking", self.model)
        threading.Thread(target=self.prepare_model, args=(download,), daemon=True).start()

    def prepare_model(self, download):
        try:
            model = models.choose(self.app.settings["device"])
            if self.broken or not model.is_ready():
                if not download:
                    self.model_step.emit("broken" if self.broken else "need", model)
                    return
                self.done_bytes = 0
                self.model_step.emit("downloading", model)
                models.download(model, lambda size: self.on_progress(size, model))
            self.model_step.emit("loading", model)
            self.broken = not self.app.load_model()
            self.model_step.emit("broken" if self.broken else "ready", model)
        except Exception:
            log.exception("Could not prepare the model")
            self.model_step.emit("failed", None)

    def on_progress(self, size, model):
        self.done_bytes = size
        self.model_step.emit("downloading", model)

    def on_model_step(self, step, model):
        # A late progress update must not undo a later step.
        if step == "downloading" and self.step not in ("checking", "downloading"):
            return
        self.step, self.model = step, model
        self.refresh()
