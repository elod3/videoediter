"""Controalele din palete: cifra care se trage, roata de culoare, curbele, scope-urile."""
from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from .. import grade
from . import theme as T
from .icons import tool


def to_image(rgb: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(rgb)
    h, w, c = rgb.shape
    fmt = QImage.Format.Format_RGBA8888 if c == 4 else QImage.Format.Format_RGB888
    return QImage(rgb.data, w, h, w * c, fmt).copy()


def head(title: str, *right: QWidget, h: int = 25) -> QWidget:
    w = QWidget(objectName="head")
    w.setFixedHeight(h)
    lay = QHBoxLayout(w)
    lay.setContentsMargins(10, 0, 6, 0)
    lay.setSpacing(4)
    lay.addWidget(QLabel(title, objectName="title"))
    lay.addStretch()
    for r in right:
        lay.addWidget(r)
    return w


UNDER = {"y": ["#ffffff"], "r": ["#ff2616"], "g": ["#17c23e"], "b": ["#1f5be0"], "temp": ["#2f7be0", "#e8902a"],
         "tint": ["#1fd06a", "#e82fb0"], "gray": ["#101010", "#ffffff"], "dark": ["#050505", "#77777c"], "light": ["#77777c", "#ffffff"],
         "hue": ["#ff2020", "#e8e020", "#20d040", "#20c8e0", "#3040ff", "#e020c0"], "sat": ["#77777c", "#e0a040", "#30c050", "#e03090"],
         "boost": ["#080808", "#c03020", "#20a040", "#3050d0", "#e03090"], "mix": ["#ff2616", "#17c23e", "#1f5be0", "#ffffff"]}


class Under(QWidget):
    """Dunga colorată de sub o cifră: spune ce face controlul."""

    def __init__(self, kind):
        super().__init__()
        self.setFixedHeight(5)
        self.cols = UNDER[kind]

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 1, -3, -1)
        g = QLinearGradient(r.topLeft(), r.topRight())
        for i, c in enumerate(self.cols):
            q = QColor(c)
            g.setColorAt(i / max(len(self.cols) - 1, 1), q if self.isEnabled() else q.darker(260))
        p.setPen(QPen(QColor("#101012"), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, 1.5, 1.5)


class Number(QWidget):
    """Eticheta + cifra: se trage stânga-dreapta, dublu-clic pe cifră scrie valoarea, dublu-clic pe nume resetează."""
    changed = Signal(float, bool)      # valoarea, True când s-a terminat gestul

    def __init__(self, label: str, lo: float, hi: float, default: float, step: float, digits: int = 2, tip: str = "",
                 under: str = "", width: int = 46):
        super().__init__()
        self.lo, self.hi, self.default, self.step, self.digits = lo, hi, default, step, digits
        self.v, self._x = default, None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.name = QLabel(label, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.box = QLineEdit(self._text(), readOnly=True, alignment=Qt.AlignmentFlag.AlignCenter)
        self.box.setStyleSheet("padding: 0 1px;")
        self.box.setFixedHeight(20)
        self.box.setMinimumWidth(30)
        self.box.setMaximumWidth(width)
        self.box.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip(f"{tip or label}: trage stânga-dreapta · Shift: fin · dublu-clic: scrie" + (" · dublu-clic pe nume: resetează" if label else ""))
        if label:
            lay.addWidget(self.name)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(self.box)
        if under:
            col.addWidget(Under(under))
        lay.addLayout(col)
        for w in (self.name, self.box):
            w.installEventFilter(self)
        self.box.returnPressed.connect(self._typed)
        self.box.editingFinished.connect(self._typed)

    def _text(self):
        return f"{self.v:.{self.digits}f}"

    def set(self, v: float):
        self.v = v
        if self.box.isReadOnly() and self.box.text() != self._text():
            self.box.setText(self._text())
            self.box.setCursorPosition(0)

    def _typed(self):
        if self.box.isReadOnly():
            return
        self.box.setReadOnly(True)
        try:
            v = float(self.box.text().replace(",", "."))
        except ValueError:
            v = self.v
        v = min(max(v, self.lo), self.hi) if math.isfinite(v) else self.v
        self.set(v)
        self.changed.emit(v, True)

    def eventFilter(self, w, e):  # noqa: N802
        k = e.type()
        if k == e.Type.MouseButtonDblClick:
            if w is self.name:
                self.set(self.default)
                self.changed.emit(self.default, True)
            else:
                self._x = None
                self.box.setReadOnly(False)
                self.box.setFocus()
                self.box.selectAll()
            return True
        if not self.box.isReadOnly():
            return False
        if k == e.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            self._x, self._moved = e.globalPosition().x(), False
            return True
        if k == e.Type.MouseMove and self._x is not None:
            x = e.globalPosition().x()
            fine = 0.1 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            v = min(max(self.v + (x - self._x) * self.step * fine, self.lo), self.hi)
            self._x, self._moved = x, True
            self.set(v)
            self.changed.emit(v, False)
            return True
        if k == e.Type.MouseButtonRelease and self._x is not None:
            self._x = None
            if self._moved:
                self.changed.emit(self.v, True)
            return True
        return False


class Disc(QWidget):
    """Roata: punctul din mijloc împinge balansul spre nuanța de sub el."""
    moved = Signal(float, float, bool)
    turned = Signal(float, bool)          # inelul din jur: master, în grade
    reset = Signal()
    _cache: dict[tuple, QPixmap] = {}

    def __init__(self):
        super().__init__()
        self.setMinimumSize(84, 70)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.xy, self._last, self.angle, self._ring = (0.0, 0.0), None, 180.0, False

    def _geo(self):
        s = min(self.width() * .56, self.height(), 210) - 2
        return QPointF(self.width() / 2, self.height() / 2), s / 2 * 0.8      # în afara razei: inelul master

    @classmethod
    def _wheel(cls, r: float, dpr: float) -> QPixmap:
        n = max(8, int(r * 2 * dpr))
        if (n, dpr) not in cls._cache:
            y, x = np.mgrid[0:n, 0:n].astype(np.float32)
            u, v = (x + 0.5) * 2 / n - 1, 1 - (y + 0.5) * 2 / n
            d, a = np.hypot(u, v), np.arctan2(v, u)
            # roșul la ~103°, ca pe vectorscop: roata și scope-ul arată aceeași direcție
            hue = ((np.rad2deg(a) - 103) % 360).astype(np.float32)
            hsv = np.stack([hue, np.full_like(hue, 0.86), np.full_like(hue, 0.98)], -1)
            ring = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
            inner = 0.115 + 0.13 * np.clip(d, 0, 1)[..., None] * cv2.cvtColor(np.stack([hue, np.full_like(hue, .75), np.ones_like(hue)], -1), cv2.COLOR_HSV2RGB)
            edge = np.clip((d - 0.93) * n / 2 + 0.5, 0, 1)[..., None]
            rgb = inner * (1 - edge) + ring * edge
            alpha = np.clip((1 - d) * n / 2, 0, 1)[..., None]
            pm = QPixmap.fromImage(to_image((np.concatenate([rgb, alpha], -1) * 255).astype(np.uint8)))
            pm.setDevicePixelRatio(dpr)
            cls._cache[(n, dpr)] = pm
            if len(cls._cache) > 12:
                cls._cache.pop(next(iter(cls._cache)))
        return cls._cache[(n, dpr)]

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, r = self._geo()
        R = r * 1.25
        p.setPen(QPen(QColor("#17171a"), 1))
        p.setBrush(QColor("#0d0d0f"))
        p.drawEllipse(c, R, R)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.PANEL))
        p.drawEllipse(c, r * 1.07, r * 1.07)
        # inelul: capătul luminos arată nivelul master, coada se stinge în urma lui
        k, box = r * 1.16, QRectF(c.x() - r * 1.16, c.y() - r * 1.16, 2 * r * 1.16, 2 * r * 1.16)
        n, w = 36, max(2.2, r * .07)
        for i in range(n):
            a = self.angle - 180 * (n - i) / n
            q = QColor(215, 215, 218, int(235 * ((i + 1) / n) ** 1.3) if self.isEnabled() else 25)
            p.setPen(QPen(q, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap if i == n - 1 else Qt.PenCapStyle.FlatCap))
            p.drawArc(box, int((90 - a) * 16), int(-180 / n * 16 - 8))
        p.setOpacity(1 if self.isEnabled() else .35)
        p.drawPixmap(QPointF(c.x() - r, c.y() - r), self._wheel(r, self.devicePixelRatioF()))
        p.setPen(QPen(QColor(255, 255, 255, 105), 1))
        p.drawLine(QPointF(c.x() - r * .92, c.y()), QPointF(c.x() + r * .92, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - r * .92), QPointF(c.x(), c.y() + r * .92))
        x, y = self.xy
        d = math.hypot(x, y)
        # punctul merge mult mai puțin decât mouse-ul: roata e demultiplicată, ca trackball-ul unui pupitru
        m = min(d * .3, 1) / d if d > 1e-9 else 0
        p.setPen(QPen(QColor(0, 0, 0, 120), 1))
        p.setBrush(QColor("#dcdcde"))
        p.drawEllipse(QPointF(c.x() + x * m * r * .9, c.y() - y * m * r * .9), 3.6, 3.6)

    def mousePressEvent(self, e):  # noqa: N802
        self._last = e.position()
        c, r = self._geo()
        self._ring = math.hypot(*(e.position() - c).toTuple()) > r * 1.05

    def mouseMoveEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._go(e, True)
        self._last = None

    def _go(self, e, done):
        if self._last is None:
            return
        c, r = self._geo()
        fine = e.modifiers() & Qt.KeyboardModifier.ShiftModifier
        if self._ring:
            a, b = self._last - c, e.position() - c
            turn = math.degrees(math.atan2(b.y(), b.x()) - math.atan2(a.y(), a.x()))
            self._last = e.position()
            self.turned.emit(((turn + 180) % 360 - 180) * (.2 if fine else 1), done)
            return
        k = 0.1 if fine else 0.32        # ~0,1 pe canal la 24 px, cât am măsurat în Resolve
        d = e.position() - self._last
        self._last = e.position()
        self.moved.emit(d.x() / r * k, -d.y() / r * k, done)

    def mouseDoubleClickEvent(self, _):  # noqa: N802
        self._last = None
        self.reset.emit()


class Bars(QWidget):
    """Primaries - Color Bars: câte o coloană pe canal, trasă în sus sau în jos."""
    moved = Signal(str, float, bool)
    reset = Signal(str)
    COL = {"y": "#c8c8cc", "r": "#d0392c", "g": "#2fa24a", "b": "#3b62d8"}

    def __init__(self, ch, zero, span):
        super().__init__()
        self.ch, self.zero, self.span, self.v, self._hold = ch, zero, span, {}, None
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def load(self, v):
        self.v = v
        self.update()

    def _slot(self, k):
        w = self.width() / len(self.ch)
        return QRectF(k * w + w / 2 - 6, 4, 12, self.height() - 8)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for k, c in enumerate(self.ch):
            r, q = self._slot(k), QColor(self.COL[c])
            g = QLinearGradient(r.bottomLeft(), r.topLeft())
            g.setColorAt(0, q.darker(700))
            g.setColorAt(1, q)
            p.setPen(QPen(QColor("#0c0c0e"), 1))
            p.setBrush(g)
            p.drawRoundedRect(r, 3, 3)
            f = min(max((self.v.get(c, self.zero) - self.zero) / self.span, -1), 1)
            p.setBrush(QColor("#e4e4e6"))
            p.drawRoundedRect(QRectF(r.left() - 5, r.center().y() - f * r.height() / 2 - 2.5, 22, 5), 2, 2)

    def mousePressEvent(self, e):  # noqa: N802
        k = min(max(int(e.position().x() / self.width() * len(self.ch)), 0), len(self.ch) - 1)
        self._hold = (self.ch[k], e.position().y())

    def _go(self, e, done):
        if self._hold:
            c, y = self._hold
            self._hold = (c, e.position().y())
            fine = .1 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else .5
            self.moved.emit(c, (y - e.position().y()) / max(self.height(), 1) * 2 * self.span * fine, done)

    def mouseMoveEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._go(e, True)
        self._hold = None

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        self.mousePressEvent(e)
        c, self._hold = self._hold[0], None
        self.reset.emit(c)


class Jog(QWidget):
    """Rotița master de sub roată: se trage orizontal."""
    moved = Signal(float, bool)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(14)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("master: trage stânga-dreapta · Shift: fin")
        self.off, self._x = 0.0, None

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#0c0c0e"), 1))
        p.setBrush(QColor("#161618"))
        p.drawRoundedRect(QRectF(.5, .5, w - 1, h - 1), 6, 6)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i in range(-26, 27):
            a = i * 0.062 + (self.off * 0.02) % 0.062
            if abs(a) < 1.5:
                x = w / 2 + math.sin(a) * w / 2
                p.setPen(QPen(QColor(200, 200, 204, int(120 * math.cos(a) ** 2) + 14), 2))
                if 5 < x < w - 5:
                    p.drawLine(QPointF(x, 4), QPointF(x, h - 5))

    def mousePressEvent(self, e):  # noqa: N802
        self._x = e.position().x()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._x is None:
            return
        d = e.position().x() - self._x
        self._x += d
        self.off += d
        self.moved.emit(d * (0.1 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1), False)
        self.update()

    def mouseReleaseEvent(self, _):  # noqa: N802
        self._x = None
        self.moved.emit(0, True)


# direcțiile canalelor pe roată (grade), cât mai aproape de poziția lor pe vectorscop
DIR = {c: (math.cos(math.radians(a)), math.sin(math.radians(a))) for c, a in (("r", 103), ("g", 223), ("b", 343))}


class Wheel(QWidget):
    """O roată completă: Lift, Gamma, Gain sau Offset, cu cifrele Y R G B dedesubt."""
    edited = Signal(dict, bool)
    point = Signal(str)               # pipeta de negru sau de alb, pornită din roată
    SPEC = {"lift": (0.0, 0.002, 0.25), "gamma": (0.0, 0.002, 0.25), "gain": (1.0, 0.004, 0.5), "offset": (25.0, 0.15, 25.0),
            "logs": (0.0, 0.003, 0.4), "logm": (0.0, 0.003, 0.4), "logh": (0.0, 0.003, 0.4)}
    NAMES = {"logs": "Shadow", "logm": "Midtone", "logh": "Highlight"}

    def __init__(self, kind: str):
        super().__init__()
        self.kind = kind
        self.zero, self.step, self.span = self.SPEC[kind]
        self.deg = 180.0 if kind == "gain" else 90 / self.span       # grade de inel pentru o unitate de control
        self.ch = "rgb" if kind[:3] in ("off", "log") else "yrgb"
        name = self.NAMES.get(kind, kind.capitalize())
        self.p: dict = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 6, 9, 6)
        lay.setSpacing(4)
        top = QHBoxLayout()
        left = QLabel()
        left.setFixedSize(18, 18)
        if kind in ("lift", "gain"):
            left = tool("black" if kind == "lift" else "white", "Black Point: clic pe un negru din imagine" if kind == "lift" else
                        "White Point: clic pe un alb din imagine", 19, check=True, off="#e0e0e2")
            left.toggled.connect(lambda on: self.point.emit(kind if on else ""))
            left.setFixedSize(20, 20)
        self.picker = left
        top.addWidget(left)
        top.addStretch()
        top.addWidget(QLabel(name))
        top.addStretch()
        r = tool("reset", f"resetează {name}", 19, fn=self._reset)
        r.setFixedSize(20, 20)
        top.addWidget(r)
        lay.addLayout(top)
        self.disc, self.jog = Disc(), Jog()
        self.disc.setToolTip("trage: balansul de culoare · inelul: master · Shift: fin · dublu-clic: resetează")
        self.bars = Bars(self.ch, self.zero, self.span * 2)
        self.bars.moved.connect(lambda c, d, done: self._send({c: d}, done))
        self.bars.reset.connect(lambda c: self.edited.emit({f"{kind}_{c}": self.zero}, True))
        self.face = QStackedWidget()
        self.face.addWidget(self.disc)
        self.face.addWidget(self.bars)
        lay.addWidget(self.face, 1)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.num = {}
        for c in self.ch:
            s = grade.PARAMS[f"{kind}_{c}"]
            n = Number("", s["min"], s["max"], s["def"], self.step, 2, s["label"], under=c, width=60)
            n.changed.connect(lambda v, d, c=c: self.edited.emit({f"{kind}_{c}": round(v, 4)}, d))
            self.num[c] = n
            row.addWidget(n)
        lay.addLayout(row)
        lay.addWidget(self.jog)
        self.disc.turned.connect(lambda a, done: self._master(a / self.deg / self.step, done))
        self.disc.moved.connect(self._balance)
        self.disc.reset.connect(self._reset)
        self.jog.moved.connect(self._master)

    def load(self, p: dict):
        self.p = p
        v = {c: float(grade.val(p, f"{self.kind}_{c}")) for c in self.ch}
        if v == self.bars.v:
            return
        for c, n in self.num.items():
            n.set(v[c])
        x = sum(v[c] * DIR[c][0] for c in "rgb") * 2 / 3 / self.span
        y = sum(v[c] * DIR[c][1] for c in "rgb") * 2 / 3 / self.span
        self.disc.xy = (x, y)
        m = v["y"] if "y" in v else sum(v.values()) / 3
        self.disc.angle = (360 if self.kind == "gain" else 180) + max(-175.0, min(175.0, (m - self.zero) * self.deg))
        self.bars.load(v)
        self.disc.update()

    def _send(self, d: dict, done):
        out = {}
        for c, k in d.items():
            key = f"{self.kind}_{c}"
            s = grade.PARAMS[key]
            out[key] = round(min(max(float(grade.val(self.p, key)) + k, s["min"]), s["max"]), 4)
        self.edited.emit(out, done)

    def _balance(self, dx, dy, done):
        self._send({c: (dx * DIR[c][0] + dy * DIR[c][1]) * self.span for c in "rgb"}, done)

    def _master(self, d, done):
        self._send({c: d * self.step for c in self.ch}, done)

    def _reset(self):
        self.edited.emit({f"{self.kind}_{c}": self.zero for c in self.ch}, True)


class Curve(QWidget):
    """Editorul de curbe: clic adaugă un punct, tragi, clic dreapta îl scoate, dublu-clic în gol resetează."""
    edited = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(180, 120)
        self.hue = False
        self.key, self.pts = "", [(0.0, 0.0), (1.0, 1.0)]
        self.color, self.hist, self.sel, self._sig = "#d8d8dc", None, None, None
        self.others: list[tuple[str, list]] = []

    def base(self):
        return [(0.0, 0.5), (1.0, 0.5)] if self.hue else [(0.0, 0.0), (1.0, 1.0)]

    def load(self, text: str, key: str, others=()):
        if (sig := (text, key, tuple(others))) == self._sig:
            return
        self._sig = sig
        self.key, self.hue = key, key in grade.HUE_CURVES
        self.pts = grade.points(text) or self.base()
        self.color = {"c_r": "#e0584c", "c_g": "#5cb566", "c_b": "#5b82e6"}.get(key, "#e2e2e6")
        self.others = [(c, grade.points(s)) for c, s in others if s]
        self.update()

    def _box(self):
        return QRectF(8, 8, self.width() - 16, self.height() - 16)

    def _xy(self, q):
        b = self._box()
        return QPointF(b.left() + q[0] * b.width(), b.bottom() - q[1] * b.height())

    def _path(self, pts):
        x = np.linspace(0, 1, 160, dtype=np.float32)
        y = grade.spline(pts, x, self.hue and self.key[0] == "h")
        path = QPainterPath(self._xy((0, float(y[0]))))
        for a, c in zip(x[1:], y[1:]):
            path.lineTo(self._xy((float(a), float(min(max(c, 0), 1)))))
        return path

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        b = self._box()
        p.fillRect(self.rect(), QColor(T.HEAD))
        if self.hist is not None and not self.hue:
            for c, col in zip(self.hist, (QColor(190, 60, 52, 90), QColor(70, 150, 80, 90), QColor(70, 100, 200, 90))):
                path = QPainterPath(self._xy((0, 0)))
                for i, v in enumerate(c):
                    path.lineTo(self._xy((i / (len(c) - 1), float(v) * 0.9)))
                path.lineTo(self._xy((1, 0)))
                p.fillPath(path, col)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        for k in range(5):
            p.drawLine(self._xy((k / 4, 0)), self._xy((k / 4, 1)))
            p.drawLine(self._xy((0, k / 4)), self._xy((1, k / 4)))
        if self.hue and self.key[0] == "h":
            for i in range(int(b.width())):
                p.setPen(QColor.fromHsvF(i / b.width(), 0.75, 0.85))
                p.drawLine(QPointF(b.left() + i, b.bottom() - 3), QPointF(b.left() + i, b.bottom()))
        for c, pts in self.others:
            p.setPen(QPen(QColor(c), 1))
            p.drawPath(self._path(pts))
        p.setPen(QPen(QColor(self.color), 1.6))
        p.drawPath(self._path(self.pts))
        p.setPen(QPen(QColor("#111"), 1))
        for i, q in enumerate(self.pts):
            p.setBrush(QColor(T.RED if i == self.sel else self.color))
            p.drawEllipse(self._xy(q), 4, 4)

    def _near(self, e):
        d = [(math.hypot(*(self._xy(q) - e.position()).toTuple()), i) for i, q in enumerate(self.pts)]
        return min(d)[1] if d and min(d)[0] < 11 else None

    def _at(self, e):
        b, q = self._box(), e.position()
        return (min(max((q.x() - b.left()) / b.width(), 0), 1), min(max((b.bottom() - q.y()) / b.height(), 0), 1))

    def mousePressEvent(self, e):  # noqa: N802
        i = self._near(e)
        if e.button() == Qt.MouseButton.RightButton:
            if i is not None and len(self.pts) > 2 and (self.hue or 0 < i < len(self.pts) - 1):
                self.pts.pop(i)
                self._emit(True)
            return
        if i is None:
            if len(self.pts) >= 30:
                return
            x, y = self._at(e)
            if self.hue or not self.text():
                pass
            self.pts = sorted([*self.pts, (x, y)])
            i = self.pts.index((x, y))
            self._emit(False)
        self.sel = i
        self.update()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self.sel is None or not e.buttons() & Qt.MouseButton.LeftButton:
            return
        x, y = self._at(e)
        i = self.sel
        lo = self.pts[i - 1][0] + 0.005 if i else 0
        hi = self.pts[i + 1][0] - 0.005 if i < len(self.pts) - 1 else 1
        self.pts[i] = (min(max(x, lo), hi) if hi > lo else self.pts[i][0], y)
        self._emit(False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self.sel is not None:
            self.sel = None
            self._emit(True)

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        if self._near(e) is None:
            self.reset()

    def reset(self):
        self.pts, self.sel = self.base(), None
        self._emit(True)

    def text(self) -> str:
        return "" if self.pts == self.base() else " ".join(f"{x:.4f}:{y:.4f}" for x, y in self.pts)

    def _emit(self, done):
        self._sig = None
        self.update()
        self.edited.emit(self.text(), done)


# ---------------- scopes ----------------
def _trace(count, gain):
    return 1 - np.exp(-count * gain)


def parade(rgb: np.ndarray, W: int, H: int, luma: bool = False) -> np.ndarray:
    """Parada RGB sau waveform-ul de luma: pe orizontală poziția din imagine, pe verticală nivelul."""
    n = 1 if luma else 3
    w = max(16, W // n)
    rows = 400
    x = cv2.resize(rgb, (w, rows), interpolation=cv2.INTER_LINEAR)
    out = np.zeros((H, w * n, 3), np.float32)
    ch = [(x @ np.array([.2126, .7152, .0722], np.float32)).astype(np.uint8)] if luma else [x[..., i] for i in range(3)]
    col = np.broadcast_to(np.arange(w), (rows, w))
    for i, c in enumerate(ch):
        row = ((255 - c.astype(np.int32)) * (H - 1)) // 255
        cnt = np.bincount((row * w + col).ravel(), minlength=H * w).reshape(H, w)
        tint = np.array([.85, .9, .85] if luma else [[1, .28, .24], [.3, 1, .38], [.36, .5, 1]][i], np.float32)
        soft = cv2.GaussianBlur(cnt.astype(np.float32), (0, 0), 0.7)     # urma de fosfor, nu puncte izolate
        out[:, i * w:(i + 1) * w] = _trace(soft, 0.55)[..., None] * tint
    return (out * 255).astype(np.uint8)


def vectorscope(rgb: np.ndarray, S: int) -> np.ndarray:
    x = cv2.resize(rgb, (160, 160), interpolation=cv2.INTER_NEAREST).reshape(-1, 3).astype(np.float32) / 255
    y = x @ grade.LUMA
    cb, cr = (x[:, 2] - y) / 1.8556, (x[:, 0] - y) / 1.5748
    u = np.clip(((cb + .5) * (S - 1)), 0, S - 1).astype(int)
    v = np.clip(((.5 - cr) * (S - 1)), 0, S - 1).astype(int)
    cnt = np.bincount(v * S + u, minlength=S * S).reshape(S, S)
    return (_trace(cnt, .5)[..., None] * np.array([.8, .95, .85]) * 255).astype(np.uint8)


def histogram(rgb: np.ndarray, bins: int = 128) -> np.ndarray:
    h = np.stack([np.bincount(rgb[::2, ::2, i].ravel() >> 1, minlength=bins) for i in range(3)]).astype(np.float32)
    top = np.percentile(h, 99) or 1
    return np.clip(h / max(top, 1), 0, 1) ** 0.6


class Scope(QWidget):
    KINDS = ["Parade", "Waveform", "Vectorscope", "Histogram"]

    def __init__(self):
        super().__init__()
        self.kind, self.img, self.pic = "Parade", None, None
        self.setMinimumSize(160, 120)

    def feed(self, rgb):
        self.img, self.pic = rgb, None
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        left = 48 if self.kind in ("Parade", "Waveform") else 8
        b = QRectF(left, 10, self.width() - left - 10, self.height() - 22)
        if self.img is None or b.width() < 20 or b.height() < 20:
            return
        w, h = int(b.width()), int(b.height())
        f = p.font()
        f.setPixelSize(9)
        p.setFont(f)
        if self.kind == "Vectorscope":
            s = min(w, h)
            box = QRectF(b.center().x() - s / 2, b.center().y() - s / 2, s, s)
            self.pic = self.pic or to_image(vectorscope(self.img, s))
            p.drawImage(box, self.pic)
            p.setPen(QPen(QColor(230, 200, 120, 90), 1))
            p.drawEllipse(box)
            c = box.center()
            p.drawLine(QPointF(c.x(), box.top()), QPointF(c.x(), box.bottom()))
            p.drawLine(QPointF(box.left(), c.y()), QPointF(box.right(), c.y()))
            a = math.radians(123)     # linia pielii
            p.setPen(QPen(QColor(240, 170, 120, 170), 1))
            p.drawLine(c, QPointF(c.x() + math.cos(a) * s / 2, c.y() - math.sin(a) * s / 2))
            p.setPen(QColor(210, 190, 140))
            for name, q in (("R", (.75, 0, 0)), ("Mg", (.75, 0, .75)), ("B", (0, 0, .75)), ("Cy", (0, .75, .75)), ("G", (0, .75, 0)), ("Yl", (.75, .75, 0))):
                y = float(np.dot(q, grade.LUMA))
                u, v = (q[2] - y) / 1.8556 + .5, .5 - (q[0] - y) / 1.5748
                o = QPointF(box.left() + u * s, box.top() + v * s)
                p.drawRect(QRectF(o.x() - 4, o.y() - 4, 8, 8))
                p.drawText(o + QPointF(6, 3), name)
        elif self.kind == "Histogram":
            for c, col in zip(histogram(self.img), ("#d0493e", "#4fa35a", "#4a6fd6")):
                path = QPainterPath(b.bottomLeft())
                for i, v in enumerate(c):
                    path.lineTo(b.left() + i / 127 * b.width(), b.bottom() - float(v) * b.height())
                path.lineTo(b.bottomRight())
                q = QColor(col)
                q.setAlpha(95)
                p.fillPath(path, q)
                p.setPen(QPen(QColor(col), 1))
                p.drawPath(path)
        else:
            self.pic = self.pic or to_image(parade(self.img, w, h, self.kind == "Waveform"))
            p.drawImage(b, self.pic)
            f.setPixelSize(12)
            p.setFont(f)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            for k in range(33):
                y = b.top() + b.height() * k / 32
                p.setPen(QPen(QColor(150, 118, 30), 1))
                if k % 4:
                    p.drawLine(QPointF(b.left(), y), QPointF(b.left() + 9, y))
                    continue
                p.drawLine(QPointF(b.left(), y), QPointF(b.right(), y))
                p.setPen(QColor(214, 170, 50))
                p.drawText(QRectF(0, y - 8, left - 9, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(max(0, 1024 - 32 * k - (k == 0))))

    def resizeEvent(self, _):  # noqa: N802
        self.pic = None
