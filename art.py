"""Colors and microphone icons for the button, tray and windows."""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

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
            color = {"idle": WHITE, "setup": GRAY, "loading": GRAY, "mic_error": RED, "failed": RED,
                     "copied": AMBER, "error": RED}[state]
            pad = size * 0.04
            mic_renderer(color, 2.2).render(p, QRectF(pad, pad, size - 2 * pad, size - 2 * pad))
        p.end()
        icon.addPixmap(pm)
    return icon
