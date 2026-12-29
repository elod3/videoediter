"""Ferestrele Equalizer și Dynamics ale unei piste din mixer, cu miniaturile lor, și înregistrarea de voce."""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import trackfx
from . import theme as T
from .icons import tool
from .widgets import Number

FREQS = np.geomspace(20, 20000, 160)
SPAN = 20                                            # dB, în sus și în jos, pe graficul EQ
HANDLES = (("lo", "eq_lof", "eq_log", "#d2544a"), ("1", "eq_1f", "eq_1g", "#d8a23c"), ("2", "eq_2f", "eq_2g", "#4fae62"), ("hi", "eq_hif", "eq_hig", "#4f8fe0"))


def _fx(f, w):
    return math.log(max(f, 20) / 20) / math.log(1000) * w


class Curve(QWidget):
    """Curba EQ-ului; mare, cu mânere de tras, sau mică, în mixer."""
    moved = Signal(dict, bool)
    clicked = Signal()

    def __init__(self, big=False):
        super().__init__()
        self.row, self.big, self.hold = {}, big, None
        self.setMinimumHeight(190) if big else self.setFixedHeight(30)
        self.setToolTip("trage un punct: stânga-dreapta frecvența, sus-jos câștigul · rotița: Q · dublu-clic: înapoi la 0" if big else "Equalizer: clic pentru fereastră")
        if not big:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _y(self, db):
        return self.height() / 2 - db / SPAN * (self.height() / 2 - (8 if self.big else 2))

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#121214"))
        on = bool(self.row.get("eq"))
        if self.big:
            f = p.font()
            f.setPixelSize(10)
            p.setFont(f)
            for v, name in ((50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1k"), (2000, "2k"), (5000, "5k"), (10000, "10k")):
                p.setPen(QColor("#2a2a2f"))
                p.drawLine(QPointF(_fx(v, W), 0), QPointF(_fx(v, W), H))
                p.setPen(QColor(T.DIM))
                p.drawText(QPointF(_fx(v, W) + 3, H - 4), name)
            for db in (-12, -6, 6, 12):
                p.setPen(QColor("#2a2a2f"))
                p.drawLine(QPointF(0, self._y(db)), QPointF(W, self._y(db)))
                p.setPen(QColor(T.DIM))
                p.drawText(QPointF(4, self._y(db) - 2), f"{db:+d}")
        p.setPen(QColor("#3a3a40"))
        p.drawLine(QPointF(0, H / 2), QPointF(W, H / 2))
        r = trackfx.response(self.row, FREQS) if on or self.big else np.zeros(len(FREQS))
        p.setPen(QPen(QColor("#e6e6e9" if on else "#66666c"), 1.8 if self.big else 1.2))
        p.drawPolyline(QPolygonF([QPointF(_fx(f, W), self._y(max(min(v, SPAN), -SPAN))) for f, v in zip(FREQS, r)]))
        if self.big:
            for n, f, g, col in HANDLES:
                c = QPointF(_fx(trackfx.val(self.row, f), W), self._y(trackfx.val(self.row, g)))
                p.setPen(QPen(QColor("#ffffff" if n == self.hold else "#101012"), 1.4))
                p.setBrush(QColor(col))
                p.drawEllipse(c, 6, 6)

    def _near(self, q):
        rows = [((QPointF(_fx(trackfx.val(self.row, f), self.width()), self._y(trackfx.val(self.row, g))) - q).manhattanLength(), n) for n, f, g, _ in HANDLES]
        return min(rows)[1] if min(rows)[0] < 18 else None

    def _drag(self, e, done):
        n, f, g, _ = next(h for h in HANDLES if h[0] == self.hold)
        q = e.position()
        hz = 20 * 1000 ** (min(max(q.x(), 0), self.width()) / max(self.width(), 1))
        db = (self.height() / 2 - q.y()) / (self.height() / 2 - 8) * SPAN
        self.moved.emit({"eq": True, f: round(min(max(hz, trackfx.PARAMS[f][0]), trackfx.PARAMS[f][1]), 1), g: round(min(max(db, -18), 18), 1)}, done)

    def mousePressEvent(self, e):  # noqa: N802
        if not self.big:
            self.clicked.emit()
            return
        self.hold = self._near(e.position())
        self.update()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self.big and self.hold:
            self._drag(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self.big and self.hold:
            self._drag(e, True)
            self.hold = None

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        n = self._near(e.position()) if self.big else None
        if n:
            self.hold = None
            self.moved.emit({next(h[2] for h in HANDLES if h[0] == n): 0.0}, True)

    def wheelEvent(self, e):  # noqa: N802
        n = self._near(e.position()) if self.big else None
        if n in ("1", "2"):
            k = f"eq_{n}q"
            self.moved.emit({k: round(min(max(trackfx.val(self.row, k) * 1.12 ** (e.angleDelta().y() / 120), .3), 10), 2)}, True)
        e.accept()


class Knee(QWidget):
    """Graficul Dynamics: nivelul de intrare pe orizontală, cel de ieșire pe verticală."""
    clicked = Signal()

    def __init__(self, big=False):
        super().__init__()
        self.row, self.big = {}, big
        self.setFixedSize(190, 190) if big else self.setFixedHeight(30)
        if not big:
            self.setToolTip("Dynamics: clic pentru fereastră")
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#121214"))
        X, Y = (lambda d: (d + 60) / 60 * W), (lambda d: H - (max(d, -60) + 60) / 60 * H)
        if self.big:
            p.setPen(QColor("#2a2a2f"))
            for d in range(-50, 0, 10):
                p.drawLine(QPointF(X(d), 0), QPointF(X(d), H))
                p.drawLine(QPointF(0, Y(d)), QPointF(W, Y(d)))
        p.setPen(QPen(QColor("#3a3a40"), 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(0, H), QPointF(W, 0))
        on = any(self.row.get(k) for k in ("gate", "comp", "lim"))
        p.setPen(QPen(QColor("#e6e6e9" if on else "#66666c"), 1.8 if self.big else 1.2))
        p.drawPolyline(QPolygonF([QPointF(X(d), Y(trackfx.comp_out(self.row, d))) for d in np.linspace(-60, 0, 121)]))

    def mousePressEvent(self, _):  # noqa: N802
        self.clicked.emit()


class _Window(QDialog):
    """Ce au în comun: numele pistei, întrerupătoarele, cifrele legate de rândul pistei din mixer."""

    def __init__(self, mixer, key, title, keys, switches):
        super().__init__(mixer.window())
        self.mixer, self.key, self.keys, self.num, self.sw = mixer, key, keys, {}, {}
        self.setWindowTitle(title)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 10, 14, 14)
        self.lay.setSpacing(10)
        top = QHBoxLayout()
        for k, name in switches:
            b = self.sw[k] = QCheckBox(name)
            b.toggled.connect(lambda on, k=k: self.send({k: on}, True))
            top.addWidget(b)
            top.addSpacing(8)
        top.addStretch()
        top.addWidget(tool("reset", "valorile de la început", 17, fn=lambda: self.send({k: trackfx.PARAMS[k][2] for k in keys}, True)))
        self.lay.addLayout(top)

    def number(self, k, label, step, digits):
        lo, hi, d, tip = trackfx.PARAMS[k]
        n = self.num[k] = Number(label, lo, hi, d, step, digits, tip, width=58)
        n.changed.connect(lambda v, done: self.send({k: round(v, 3)}, done))
        return n

    def send(self, d, done):
        self.mixer.channel(self.key, d, done)

    def load(self, row):
        for k, b in self.sw.items():
            b.blockSignals(True)
            b.setChecked(bool(row.get(k)))
            b.blockSignals(False)
        for k, n in self.num.items():
            n.set(trackfx.val(row, k))
        self.pic.row = dict(row)
        self.pic.update()


class Equalizer(_Window):
    def __init__(self, mixer, key, name):
        super().__init__(mixer, key, f"Equalizer - {name}", [k for k in trackfx.PARAMS if k.startswith("eq_")], (("eq", "Equalizer"),))
        self.setMinimumWidth(620)
        self.pic = Curve(big=True)
        self.pic.moved.connect(self.send)
        self.lay.addWidget(self.pic, 1)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(6)
        for c, (title, rows) in enumerate((("High Pass", (("eq_hp", "Freq", 1),)), ("Low", (("eq_lof", "Freq", 1), ("eq_log", "Gain", .1))),
                                           ("Low Mid", (("eq_1f", "Freq", 5), ("eq_1g", "Gain", .1), ("eq_1q", "Q", .02))), ("High Mid", (("eq_2f", "Freq", 15), ("eq_2g", "Gain", .1), ("eq_2q", "Q", .02))),
                                           ("High", (("eq_hif", "Freq", 25), ("eq_hig", "Gain", .1))), ("Low Pass", (("eq_lp", "Freq", 40),)))):
            g.addWidget(QLabel(title, alignment=Qt.AlignmentFlag.AlignCenter), 0, c)
            for r, (k, label, step) in enumerate(rows, 1):
                g.addWidget(self.number(k, label, step, 0 if label == "Freq" else 2 if label == "Q" else 1), r, c)
        self.lay.addLayout(g)


class Dynamics(_Window):
    def __init__(self, mixer, key, name):
        super().__init__(mixer, key, f"Dynamics - {name}", [k for k in trackfx.PARAMS if k[:2] in ("g_", "c_", "l_")], (("gate", "Expander/Gate"), ("comp", "Compressor"), ("lim", "Limiter")))
        self.pic = Knee(big=True)
        row = QHBoxLayout()
        row.setSpacing(18)
        row.addWidget(self.pic)
        for title, rows in (("Expander/Gate", (("g_th", .2, 1), ("g_rng", .2, 1))),
                            ("Compressor", (("c_th", .2, 1), ("c_ratio", .05, 1), ("c_att", .3, 1), ("c_rel", 3, 0), ("c_gain", .1, 1))), ("Limiter", (("l_th", .1, 1),))):
            col = QVBoxLayout()
            col.setSpacing(6)
            col.addWidget(QLabel(title))
            for k, step, digits in rows:
                col.addWidget(self.number(k, trackfx.PARAMS[k][3], step, digits))
            col.addStretch()
            row.addLayout(col)
        self.lay.addLayout(row)


class Recorder(QObject):
    """Microfonul, cât înregistrezi. Se deschide doar la apăsarea butonului roșu și se închide la oprire."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.src = self.io = None
        self.data = bytearray()

    def start(self) -> str:
        """Pornește; întoarce numele microfonului. Fără microfon: ValueError."""
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

        dev = QMediaDevices.defaultAudioInput()
        if dev.isNull():
            raise ValueError("nu găsesc niciun microfon")
        f = QAudioFormat()
        f.setSampleRate(48000)
        f.setChannelCount(1)
        f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not dev.isFormatSupported(f):
            f = dev.preferredFormat()
            f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.data, self.rate, self.ch = bytearray(), f.sampleRate(), f.channelCount()
        self.src = QAudioSource(dev, f, self)
        self.io = self.src.start()
        if self.io is None:
            self.src = None
            raise ValueError("microfonul nu pornește; vezi permisiunile sistemului")
        self.io.readyRead.connect(self._more)
        return dev.description()

    def _more(self):
        if self.io:
            self.data += self.io.readAll().data()

    def stop(self) -> np.ndarray:
        """Oprește și întoarce sunetul: int16 mono, 48 kHz."""
        if self.src:
            self._more()
            self.src.stop()
            self.src.deleteLater()
            self.src = self.io = None
        x = np.frombuffer(bytes(self.data[:len(self.data) // (2 * self.ch) * 2 * self.ch]), np.int16).reshape(-1, self.ch).astype(np.float32).mean(1)
        if self.rate != 48000 and len(x):
            x = np.interp(np.arange(int(len(x) * 48000 / self.rate)) * self.rate / 48000, np.arange(len(x)), x)
        return x.round().astype(np.int16)


def join_take(old: np.ndarray | None, old_at: float, take: np.ndarray, at: float) -> tuple[np.ndarray, float]:
    """Noua înregistrare intră peste cea veche doar cât ține (punch-in); întoarce (sunetul întreg, începutul lui)."""
    if old is None or not len(old):
        return take, at
    a = min(old_at, at)
    i, j = round((old_at - a) * 48000), round((at - a) * 48000)
    out = np.zeros(max(i + len(old), j + len(take)), np.int16)
    out[i:i + len(old)] = old
    out[j:j + len(take)] = take
    return out, a


def save_take(path: Path, x: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(x.tobytes())
