"""Paletele HDR Wheels, ColorSlice, Color Warper, Blur, Motion Effects și Tracker din pagina Color."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import grade
from . import theme as T
from .icons import tool
from .palettes import Palette, strip
from .widgets import Bars, Disc, Number


def number(pal, k, label="", step=.004, digits=2, under="", width=46, pct=False):
    """O cifră legată direct de un parametru al nodului."""
    s, m = grade.PARAMS[k], 100 if pct else 1
    n = Number(label, s["min"] * m, s["max"] * m, s["def"] * m, step, digits, s["label"], under=under, width=width)
    n.changed.connect(lambda v, d: pal.edited.emit({k: round(v / m, 4)}, d))
    pal.num[k] = n
    n.scale = m
    return n


class Simple(Palette):
    def __init__(self):
        super().__init__()
        self.num: dict[str, Number] = {}
        self.p: dict = {}

    def load(self, p):
        self.p = p
        for k, n in self.num.items():
            n.set(float(grade.val(p, k)) * n.scale)

    def bump(self, k, d, done):
        s = grade.PARAMS[k]
        self.edited.emit({k: round(min(max(float(grade.val(self.p, k)) + d, s["min"]), s["max"]), 4)}, done)


class Zone(QWidget):
    """Roata unei zone de lumină: expunerea pe inel, balansul în roată, saturația și trecerea dedesubt."""

    def __init__(self, pal, z):
        super().__init__()
        self.pal, self.z = pal, z
        name, edge, side = grade.ZONES[z]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(4)
        top = QHBoxLayout()
        lim = QLabel(f"{edge:+.2f}" if side else "", objectName="dim", toolTip="unde se termină zona, în stopuri față de griul mediu")
        lim.setFixedWidth(38)
        top.addWidget(lim)
        top.addWidget(QLabel(name, alignment=Qt.AlignmentFlag.AlignCenter), 1)
        r = tool("reset", f"resetează {name}", 19, fn=self.reset)
        r.setFixedSize(20, 20)
        top.addWidget(r)
        lay.addLayout(top)
        self.disc = Disc()
        self.disc.setToolTip("trage: balansul de culoare · inelul: expunerea · Shift: fin · dublu-clic: resetează")
        self.disc.moved.connect(self._move)
        self.disc.turned.connect(lambda a, done: pal.bump(f"z{z}_e", a / 45, done))
        self.disc.reset.connect(self.reset)
        lay.addWidget(self.disc, 1)
        n = lambda k, *a, **kw: number(pal, f"z{z}_{k}", *a, **kw)  # noqa: E731
        for cells in ((n("e", "Exp", .01, under="gray", width=50), n("s", "Sat", .005, under="sat", width=50)),
                      (n("x", "X", .003), n("y", "Y", .003), *((n("f", "F", .003),) if side else ()))):
            row = QHBoxLayout()
            row.setSpacing(5)
            for q in cells:
                row.addWidget(q)
            lay.addLayout(row)

    def _move(self, dx, dy, done):
        out = {}
        for k, d in (("x", dx), ("y", dy)):
            key = f"z{self.z}_{k}"
            out[key] = round(min(max(float(grade.val(self.pal.p, key)) + d * .6, -1), 1), 4)
        self.pal.edited.emit(out, done)

    def reset(self):
        self.pal.edited.emit({k: grade.PARAMS[k]["def"] for k in grade.PARAMS if k.startswith(f"z{self.z}_")}, True)

    def load(self, p):
        v = lambda k: float(grade.val(p, f"z{self.z}_{k}"))  # noqa: E731
        self.disc.xy = (v("x") / .6, v("y") / .6)
        self.disc.angle = 180 + max(-175.0, min(175.0, v("e") * 45))
        self.disc.update()


class HDR(Simple):
    title, keys = "High Dynamic Range - Color Wheels", (*(f"z{z}_" for z in grade.ZONES), "hd_")

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.first = 1                                    # Dark, Shadow, Light; săgețile aduc și Black, Highlight, Specular
        self.order = [z for z in grade.ZONES if z != "gl"]
        self.zones = {z: Zone(self, z) for z in grade.ZONES}
        self.tools = [tool("left", "zonele mai întunecate", 16, fn=lambda: self._page(-1)), tool("right", "zonele mai luminoase", 16, fn=lambda: self._page(1))]
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(0)
        for w in self.zones.values():
            row.addWidget(w, 1)
        lay.addLayout(row, 1)
        n = lambda k, *a, **kw: number(self, f"hd_{k}", *a, **kw)  # noqa: E731
        lay.addWidget(strip("rowlow", n("temp", "Temp", 10, 0, under="temp"), None, n("tint", "Tint", .25, under="tint"), None, n("hue", "Hue", .3, 1, under="hue"), None,
                            n("cont", "Cont", .004, 3, under="gray"), None, n("piv", "Pivot", .01, 3, under="dark"), None, n("ofs", "B/Ofs", .0008, 3, under="dark"), margins=(8, 3, 8, 3)))
        self._page(0)

    def _page(self, d):
        self.first = min(max(self.first + d, 0), len(self.order) - 3)
        for z, w in self.zones.items():
            w.setVisible(z == "gl" or z in self.order[self.first:self.first + 3])

    def load(self, p):
        super().load(p)
        for w in self.zones.values():
            w.load(p)


class Column(QWidget):
    """Bara verticală de densitate sau de saturație din ColorSlice."""

    def __init__(self, pal, key, color, span):
        super().__init__()
        self.pal, self.key, self.color, self.span, self.y = pal, key, color, span, None
        self.setFixedWidth(16)
        self.setMinimumHeight(24)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setToolTip(grade.PARAMS[key]["label"] + ": trage în sus sau în jos · dublu-clic: resetează")

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(3, 1, 10, self.height() - 2)
        p.setPen(QPen(QColor("#0c0c0e"), 1))
        p.setBrush(QColor("#17171a"))
        p.drawRoundedRect(r, 3, 3)
        f = (float(grade.val(self.pal.p, self.key)) - grade.PARAMS[self.key]["def"]) / self.span
        y = r.center().y() - min(max(f, -1), 1) * r.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(r.left() + 2, y, 6, r.bottom() - y - 1), 2, 2)
        p.setBrush(QColor("#e4e4e6"))
        p.drawRoundedRect(QRectF(0, y - 1.5, 16, 3), 1.5, 1.5)

    def mousePressEvent(self, e):  # noqa: N802
        self.y = e.position().y()

    def _go(self, e, done):
        if self.y is not None:
            d, self.y = self.y - e.position().y(), e.position().y()
            fine = .15 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            self.pal.bump(self.key, d / max(self.height(), 1) * self.span * fine, done)

    def mouseMoveEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._go(e, True)
        self.y = None

    def mouseDoubleClickEvent(self, _):  # noqa: N802
        self.y = None
        self.pal.edited.emit({self.key: grade.PARAMS[self.key]["def"]}, True)


class Slice(Simple):
    title, keys = "ColorSlice", ("cs",)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        n = lambda k, *a, **kw: number(self, k, *a, **kw)  # noqa: E731
        lay.addWidget(strip("row", n("cs_den", "Den", .005, width=42), None, n("cs_dep", "Den.Depth", .004, width=42), None, n("cs_sat", "Sat", .005, width=42), None,
                            n("cs_bal", "Sat.Balance", .004, width=42), None, n("cs_sdep", "Sat.Depth", .004, width=42), None, n("cs_hue", "Hue", .003, width=42), margins=(8, 3, 8, 3)))
        row = QHBoxLayout()
        row.setContentsMargins(4, 2, 4, 4)
        row.setSpacing(0)
        self.bars = []
        for z, (name, deg) in grade.SLICES.items():
            w = QWidget()
            col = QVBoxLayout(w)
            col.setContentsMargins(3, 2, 3, 0)
            col.setSpacing(4)
            c = QColor.fromHsvF(deg / 360, .45 if z == "skin" else .75, .85).name()
            col.addWidget(QLabel(name, alignment=Qt.AlignmentFlag.AlignCenter, styleSheet=f"border-bottom: 2px solid {c}; padding-bottom: 2px;"))
            for k, text in (("c", "Center"), ("h", "Hue")):
                q = n(f"cs{z}_{k}", text, .003, width=38)
                q.name.setMaximumWidth(40)
                col.addWidget(q)
            pair, nums = QHBoxLayout(), QHBoxLayout()
            nums.setSpacing(2)
            for k, col2, span in (("d", c, 2), ("s", "#8c8c91", 3)):
                b = Column(self, f"cs{z}_{k}", col2, span)
                self.bars.append(b)
                pair.addWidget(b)
                nums.addWidget(n(f"cs{z}_{k}", "", .005, width=40))
            col.addLayout(pair, 1)
            col.addLayout(nums)
            row.addWidget(w, 1)
        lay.addLayout(row, 1)

    def load(self, p):
        super().load(p)
        for b in self.bars:
            b.update()


class WarpView(QWidget):
    """Planul de cromă: clic pune un ac, tras mută culorile din jurul lui, clic dreapta îl scoate."""
    edited = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(160, 120)
        self.pins, self.sel, self._hold, self._pic, self.cloud = [], None, False, None, None
        self.setToolTip("clic: ac nou · trage: mută culoarea · clic dreapta: scoate acul")

    def _box(self):
        s = min(self.width(), self.height()) - 8
        return QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s)

    def _xy(self, x, y):
        b = self._box()
        return QPointF(b.center().x() + x * b.width() / 2, b.center().y() - y * b.height() / 2)

    def _at(self, q):
        b = self._box()
        return tuple(round(min(max(v, -1), 1), 4) for v in ((q.x() - b.center().x()) / b.width() * 2, (b.center().y() - q.y()) / b.height() * 2))

    def _plane(self):
        """Culorile de pe plan, fiecare la o luminanță la care se poate afișa."""
        if self._pic is None:
            n = 180
            x, y = np.meshgrid(np.linspace(-1, 1, n), np.linspace(1, -1, n))
            r, b = 1.5748 * y / 2, 1.8556 * x / 2
            c = np.stack([r, -(grade.LUMA[0] * r + grade.LUMA[2] * b) / grade.LUMA[1], b], -1)
            lo, hi = (-c).max(-1), (1 - c).min(-1)             # luminanțele la care culoarea se poate afișa
            c = c + np.clip(.5, lo, np.maximum(hi, lo))[..., None]
            img = np.ascontiguousarray((np.where((lo <= hi)[..., None], np.clip(c, 0, 1) * .8, .11) * 255).astype(np.uint8))
            self._pic = QImage(img.data, n, n, n * 3, QImage.Format.Format_RGB888).copy()
        return self._pic

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(T.HEAD))
        b = self._box()
        p.drawImage(b, self._plane())
        if self.cloud is not None:
            p.setPen(QPen(QColor(255, 255, 255, 60), 1.4))
            p.drawPoints(QPolygonF([self._xy(*q) for q in self.cloud]))
        # plasa: cum se mișcă punctele planului
        g = np.linspace(-.8, .8, 9)
        X, Y = np.meshgrid(g, g)
        dx, dy = np.zeros_like(X), np.zeros_like(Y)
        for x, y, ax, ay, r in self.pins:
            k = np.exp(-((X - x) ** 2 + (Y - y) ** 2) / (2 * max(abs(r), .02) ** 2))
            dx, dy = dx + k * ax, dy + k * ay
        X, Y = X + dx, Y + dy
        p.setPen(QPen(QColor(255, 255, 255, 38), 1))
        for k in range(9):
            p.drawPolyline(QPolygonF([self._xy(a, c) for a, c in zip(X[k], Y[k])]))
            p.drawPolyline(QPolygonF([self._xy(a, c) for a, c in zip(X[:, k], Y[:, k])]))
        for k, (x, y, ax, ay, r) in enumerate(self.pins):
            a, c = self._xy(x, y), self._xy(x + ax, y + ay)
            if k == self.sel:
                p.setPen(QPen(QColor(255, 255, 255, 110), 1, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(a, r * b.width() / 2, r * b.width() / 2)
            p.setPen(QPen(QColor("#ffffff"), 1.2))
            p.drawLine(a, c)
            p.setBrush(QColor("#202024"))
            p.drawEllipse(a, 2.5, 2.5)
            p.setBrush(QColor(T.RED if k == self.sel else "#ffffff"))
            p.drawEllipse(c, 4.5, 4.5)

    def _text(self):
        f = lambda v: f"{v:.4f}".rstrip("0").rstrip(".").replace("-0.", "-0.") if abs(v) > 5e-5 else "0"  # noqa: E731
        return " ".join(":".join(f(min(max(v, -1), 1)) for v in q) for q in self.pins)

    def send(self, done):
        self.update()
        self.edited.emit(self._text(), done)

    def mousePressEvent(self, e):  # noqa: N802
        q = e.position()
        near = [(d, k) for k, (x, y, ax, ay, _) in enumerate(self.pins) if (d := (self._xy(x + ax, y + ay) - q).manhattanLength()) < 12]
        k = min(near)[1] if near else None
        if e.button() == Qt.MouseButton.RightButton:
            if k is not None:
                self.pins.pop(k)
                self.sel = None
                self.send(True)
            return
        if k is None:
            if len(self.pins) >= grade.MAX_PINS or not self._box().contains(q):
                return
            x, y = self._at(q)
            self.pins.append([x, y, 0.0, 0.0, .2])
            k = len(self.pins) - 1
        self.sel, self._hold = k, True
        self.send(False)

    def _go(self, e, done):
        if self._hold and self.sel is not None:
            x, y = self._at(e.position())
            q = self.pins[self.sel]
            q[2], q[3] = round(x - q[0], 4), round(y - q[1], 4)
            self.send(done)

    def mouseMoveEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._go(e, True)
        self._hold = False


class Warper(Palette):
    title, keys = "Color Warper - Chroma Warp", ("warp",)
    pick = Signal(bool)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.view = WarpView()
        self.view.edited.connect(self._sent)
        lay.addWidget(self.view, 1)
        side = QWidget(objectName="row")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setFixedWidth(200)
        col = QVBoxLayout(side)
        col.setContentsMargins(10, 8, 10, 8)
        col.setSpacing(8)
        col.addWidget(QLabel("Tools"))
        row = QHBoxLayout()
        self.eye = tool("picker", "Picker: clic pe imagine, acul se pune pe culoarea aceea", 19, check=True)
        self.eye.toggled.connect(self.pick)
        self.bin = tool("trash", "scoate acul ales", 17, fn=self._drop)
        row.addWidget(self.eye)
        row.addWidget(self.bin)
        row.addStretch()
        col.addLayout(row)
        col.addWidget(QLabel("Pin"))
        self.r = Number("Chroma Range", .02, 1, .2, .002, 3, "cât de departe se simte acul", width=52)
        self.r.changed.connect(self._range)
        col.addWidget(self.r)
        col.addStretch()
        lay.addWidget(side)

    def _sent(self, text, done):
        self._side()
        self.edited.emit({"warp": text}, done)

    def _side(self):
        v = self.view
        ok = v.sel is not None and v.sel < len(v.pins)
        self.r.setEnabled(ok)
        self.bin.setEnabled(ok)
        if ok:
            self.r.set(v.pins[v.sel][4])

    def _range(self, r, done):
        if self.view.sel is not None:
            self.view.pins[self.view.sel][4] = round(r, 4)
            self.view.send(done)

    def _drop(self):
        if self.view.sel is not None:
            self.view.pins.pop(self.view.sel)
            self.view.sel = None
            self.view.send(True)

    def add(self, rgb):
        """Un ac pe culoarea aleasă din imagine."""
        v = self.view
        if len(v.pins) < grade.MAX_PINS:
            v.pins.append([round(float(2 * (rgb @ grade._CB)), 4), round(float(2 * (rgb @ grade._CR)), 4), 0.0, 0.0, .15])
            v.sel = len(v.pins) - 1
            v.send(True)

    def feed(self, rgb):
        """Culorile cadrului, puncte pe plan."""
        if self.isVisible():
            k = max(1, int(math.sqrt(rgb.shape[0] * rgb.shape[1] / 900)))
            x = rgb[::k, ::k].reshape(-1, 3).astype(np.float32) / 255
            self.view.cloud = list(zip((2 * (x @ grade._CB)).tolist(), (2 * (x @ grade._CR)).tolist()))
            self.view.update()

    def load(self, p):
        if not self.view._hold:                           # în timpul tragerii acele sunt ale mouse-ului
            self.view.pins = grade.pins(p.get("warp", ""))
            if self.view.sel is not None and self.view.sel >= len(self.view.pins):
                self.view.sel = None
            self.view.update()
        self._side()


class Blur(Simple):
    title, keys = "Blur - Blur", ("bl_", "br_", "bs_")

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        g, self.mode = QButtonGroup(self), {}
        for k, ic in zip(grade.BLURS, ("m_blur", "m_sharpen", "m_mist")):
            b = tool(ic, k.capitalize(), 19, check=True, on=k == "blur")
            b.clicked.connect(lambda _=0, k=k: self.edited.emit({"bl_mode": k}, True))
            g.addButton(b)
            self.mode[k] = b
            self.tools.append(b)
        self.renamed = lambda: None
        row = QHBoxLayout()
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(24)
        self.link, self.bars = {}, []
        for pre, name, zero, span in (("bl", "Radius", .5, .5), ("br", "H/V Ratio", .5, .5), ("bs", "Scaling", .25, .75)):
            col = QVBoxLayout()
            top = QHBoxLayout()
            self.link[pre] = tool("link", "R, G și B împreună", 16, check=True, on=True)
            top.addWidget(self.link[pre])
            top.addWidget(QLabel(name, alignment=Qt.AlignmentFlag.AlignCenter), 1)
            top.addWidget(tool("reset", f"resetează {name}", 17, fn=lambda pre=pre: self.edited.emit({f"{pre}_{c}": grade.PARAMS[f"{pre}_{c}"]["def"] for c in "rgb"}, True)))
            col.addLayout(top)
            bars = Bars("rgb", zero, span)
            bars.moved.connect(lambda c, d, done, pre=pre: self._move(pre, c, d, done))
            bars.reset.connect(lambda c, pre=pre: self.edited.emit({f"{pre}_{x}": grade.PARAMS[f"{pre}_{x}"]["def"] for x in (("rgb") if self.link[pre].isChecked() else c)}, True))
            self.bars.append((pre, bars))
            col.addWidget(bars, 1)
            nums = QHBoxLayout()
            for c in "rgb":
                nums.addWidget(number(self, f"{pre}_{c}", "", .002, under=c, width=52))
            col.addLayout(nums)
            row.addLayout(col, 1)
        lay.addLayout(row, 1)
        self.mix = number(self, "bl_mix", "Mix", .3, 1, width=52)
        lay.addWidget(strip("rowlow", None, self.mix, None))

    def _move(self, pre, c, d, done):
        out = {}
        for x in "rgb" if self.link[pre].isChecked() else c:
            k = f"{pre}_{x}"
            out[k] = round(min(max(float(grade.val(self.p, k)) + d, 0), 1), 4)
        self.edited.emit(out, done)

    def load(self, p):
        super().load(p)
        now = grade.val(p, "bl_mode")
        for k, b in self.mode.items():
            b.setChecked(k == now)
        if self.title != (t := f"Blur - {now.capitalize()}"):
            self.title = t
            self.renamed()
        for pre, b in self.bars:
            b.load({c: float(grade.val(p, f"{pre}_{c}")) for c in "rgb"})
        for c in "rgb":
            self.num[f"bs_{c}"].setEnabled(now != "mist")
        self.mix.setEnabled(now == "mist")


class Motion(Simple):
    title, keys = "Motion Effects", ("n_",)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.frames = QComboBox(objectName="flat")
        for k in range(6):
            self.frames.addItem(str(k), k)
        self.frames.activated.connect(lambda _: self.edited.emit({"n_fr": self.frames.currentData()}, True))
        self.rad = QComboBox(objectName="flat")
        for k in ("small", "medium", "large"):
            self.rad.addItem(k.capitalize(), k)
        self.rad.activated.connect(lambda _: self.edited.emit({"n_rad": self.rad.currentData()}, True))
        n = lambda k: number(self, k, "", .2, 1, width=56)  # noqa: E731
        for title, rows in (("Temporal NR", (("Frames", self.frames), ("Luma", n("n_tl")), ("Chroma", n("n_tc")))),
                            ("Spatial NR", (("Radius", self.rad), ("Luma", n("n_sl")), ("Chroma", n("n_sc")))), ("Motion Blur", (("Motion Blur", n("n_mb")),))):
            w = QWidget()
            g = QGridLayout(w)
            g.setContentsMargins(16, 10, 16, 10)
            g.setVerticalSpacing(9)
            g.addWidget(QLabel(title), 0, 0, 1, 2)
            for i, (name, q) in enumerate(rows, 1):
                g.addWidget(QLabel(name, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), i, 0)
                g.addWidget(q, i, 1, alignment=Qt.AlignmentFlag.AlignLeft)
            g.setRowStretch(9, 1)
            g.setColumnStretch(1, 1)
            lay.addWidget(w, 1)

    def used(self, p):
        return grade.temporal(p)

    def load(self, p):
        super().load(p)
        self.frames.setCurrentIndex(int(grade.val(p, "n_fr")))
        self.rad.setCurrentIndex(max(self.rad.findData(grade.val(p, "n_rad")), 0))
        for k in ("n_tl", "n_tc"):
            self.num[k].setEnabled(bool(grade.val(p, "n_fr")))


TRACKS = {"pan": ("Pan", "w_x", "#2fb67c"), "tilt": ("Tilt", "w_y", "#4f8fe0"), "zoom": ("Zoom", "w_w", "#d24ab0"), "rotate": ("Rotate", "w_rot", "#d8c24a")}


class Graph(QWidget):
    """Drumul ferestrei în timp, câte o linie pe mișcare."""
    seek = Signal(float)

    def __init__(self):
        super().__init__()
        self.anim, self.span, self.t, self.show_, self._pic = {}, (0.0, 1.0), 0.0, set(TRACKS), None
        self.setMinimumHeight(60)

    def _lines(self):
        """Liniile se desenează o dată; la redare se mută doar playhead-ul."""
        sig = (id(self.anim), self.span, self.width(), self.height(), tuple(sorted(self.show_)), tuple(len(self.anim.get(k, ())) for _, k, _ in TRACKS.values()))
        if self._pic and self._pic[0] == sig:
            return self._pic[1]
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(QRectF(0, 0, W, H), QColor(T.HEAD))
        a, b = self.span
        X = lambda t: 8 + (t - a) / max(b - a, 1e-6) * (W - 16)  # noqa: E731
        p.setPen(QPen(QColor("#34343a"), 1))
        for k in range(9):
            x = 8 + k / 8 * (W - 16)
            p.drawLine(QPointF(x, 0), QPointF(x, H))
        p.drawLine(QPointF(0, H / 2), QPointF(W, H / 2))
        for w, (name, k, col) in TRACKS.items():
            rows = self.anim.get(k)
            if not rows or w not in self.show_:
                continue
            v0 = rows[0]["v"]
            f = (lambda v: math.log2(max(v, 1e-4) / max(v0, 1e-4)) / 2) if w == "zoom" else (lambda v: (v - v0) / 60) if w == "rotate" else (lambda v: v - v0)
            p.setPen(QPen(QColor(col), 1.5))
            p.drawPolyline(QPolygonF([QPointF(X(r["t"]), H / 2 - min(max(f(r["v"]), -.5), .5) * (H - 12) * (1 if w != "tilt" else -1)) for r in rows]))
        p.end()
        self._pic = (sig, pm)
        return pm

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.drawPixmap(0, 0, self._lines())
        a, b = self.span
        X = lambda t: 8 + (t - a) / max(b - a, 1e-6) * (W - 16)  # noqa: E731
        for i, (w, (name, k, col)) in enumerate(TRACKS.items()):
            if self.anim.get(k) and w in self.show_:
                v0, v = self.anim[k][0]["v"], grade.at({"_anim": {k: self.anim[k]}}, self.t)[k]
                p.setPen(QColor(col))
                p.drawText(QRectF(W - 230 + i * 55, H - 20, 52, 16), Qt.AlignmentFlag.AlignRight, f"{v - v0:.2f}".replace("-0.00", "0.00") if w != "zoom" else f"{v / max(v0, 1e-4):.2f}")
        x = X(self.t)
        p.setPen(QPen(QColor(T.RED), 1.5))
        p.drawLine(QPointF(x, 0), QPointF(x, H))

    def mousePressEvent(self, e):  # noqa: N802
        a, b = self.span
        self.seek.emit(a + min(max((e.position().x() - 8) / max(self.width() - 16, 1), 0), 1) * (b - a))

    mouseMoveEvent = mousePressEvent


class Tracker(Palette):
    title = "Tracker - Window"
    track = Signal(str)                       # "back", "fwd", "both" sau "stop"
    clear = Signal()
    seek = Signal(float)                      # timp din sursă

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        go = lambda k: lambda: self.track.emit(k)  # noqa: E731
        self.play = [tool("rev", "Track Reverse: urmărește înapoi, de la playhead", 18, fn=go("back")), tool("swap", "Track Forward and Reverse", 18, fn=go("both")),
                     tool("play", "Track Forward: urmărește înainte, de la playhead (Ctrl+T)", 18, fn=go("fwd"))]
        self.halt = tool("stop", "Stop Tracking", 16, fn=go("stop"))
        self.boxes = {}
        for k, (name, _, col) in TRACKS.items():
            b = self.boxes[k] = QCheckBox(name, checked=True)
            b.setStyleSheet(f"color: {col};")
            b.toggled.connect(self._shown)
        lay.addWidget(strip("row", *self.play, self.halt, None, *self.boxes.values(), None))
        self.graph = Graph()
        self.graph.seek.connect(self.seek)
        lay.addWidget(self.graph, 1)
        self.say = QLabel("", objectName="dim")
        wipe = tool("trash", "Clear Track Data: fereastra rămâne unde e acum", 17, fn=self.clear.emit)
        lay.addWidget(strip("rowlow", self.say, None, wipe))
        self.idle()

    def _shown(self, *_):
        self.graph.show_ = {k for k, b in self.boxes.items() if b.isChecked()}
        self.graph.update()

    def use(self):
        return [k for k, b in self.boxes.items() if b.isChecked()]

    def idle(self, text=""):
        self.halt.setEnabled(False)
        for b in self.play:
            b.setEnabled(True)
        self.say.setText(text)

    def busy(self):
        self.halt.setEnabled(True)
        for b in self.play:
            b.setEnabled(False)
        self.say.setText("Urmăresc...")

    def used(self, p):
        return any(p.get("_anim", {}).get(k) for _, k, _ in TRACKS.values())

    def reset(self):
        self.clear.emit()

    def load(self, p):
        self.graph.anim = p.get("_anim", {})
        if self.halt.isEnabled():
            return
        if grade.val(p, "w_shape") == "none":
            self.say.setText("Pune întâi o fereastră pe obiect, din paleta Window.")
        elif not self.used(p):
            self.say.setText("Fereastra e pusă. Urmărește înainte sau înapoi.")
        else:
            self.say.setText("")
        self.graph.update()
