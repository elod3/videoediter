"""Paletele din josul paginii Color. Fiecare trimite `edited({parametru: valoare}, gata)` către nodul curent."""
from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QGridLayout, QHBoxLayout, QLabel, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from .. import grade
from . import theme as T
from .icons import pixmap, tool
from .widgets import Bars, Curve, Number, Wheel


def button(text, tip="", check=False, on=False, fn=None):
    b = QToolButton(text=text, checkable=check, checked=on)
    b.setToolTip(tip)
    if fn:
        (b.toggled if check else b.clicked).connect(fn)
    return b


class Palette(QWidget):
    """O paletă: titlul, iconițele din antet și ce parametri resetează."""
    edited = Signal(dict, bool)
    title, keys = "", ()

    def __init__(self):
        super().__init__(objectName="panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.tools: list[QWidget] = []

    def owned(self):
        return [k for k in grade.PARAMS if k.startswith(tuple(self.keys))]

    def used(self, p) -> bool:
        return any(p.get(k, grade.PARAMS[k]["def"]) != grade.PARAMS[k]["def"] for k in self.owned())

    def reset(self):
        self.edited.emit({k: grade.PARAMS[k]["def"] for k in self.owned()}, True)


def strip(name, *cells, margins=(10, 3, 10, 3)):
    w = QWidget(objectName=name)
    w.setFixedHeight(35)
    row = QHBoxLayout(w)
    row.setContentsMargins(*margins)
    row.setSpacing(6)
    for c in cells:
        row.addStretch() if c is None else row.addWidget(c)
    return w


class Primaries(Palette):
    auto = Signal()
    pick = Signal(str)            # "wb", "lift" sau "gain"; "" oprește pipeta
    keys = ("lift_", "gamma_", "gain_", "offset_", "logs_", "logm_", "logh_", "log_", "md", "temp", "tint", "contrast", "pivot", "boost", "shad", "high", "sat", "hue", "lummix")
    TOP = [("temp", "Temp", 10, 1, "temp"), ("tint", "Tint", 0.25, 2, "tint"), ("contrast", "Contrast", 0.004, 3, "gray"), ("pivot", "Pivot", 0.002, 3, "dark"), ("md", "Mid/Detail", .25, 2, "gray")]
    LOG = [("log_lo", "Low Rng", .002, 3, "dark"), ("log_hi", "High Rng", .002, 3, "light")]
    LOW = [("boost", "Color Boost", 0.25, 2, "boost"), ("shad", "Shadows", 0.25, 2, "dark"), ("high", "Highlights", 0.25, 2, "light"),
           ("sat", "Saturation", 0.15, 2, "sat"), ("hue", "Hue", 0.1, 2, "hue"), ("lummix", "Lum Mix", 0.25, 2, "mix")]

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(600)
        self.title = "Primaries - Color Wheels"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.num: dict[str, Number] = {}
        self.wb = tool("picker", "White Balance: clic pe ceva care trebuie să fie gri", 21, check=True, off="#e0e0e2")
        self.wb.toggled.connect(lambda on: self._pick("wb" if on else ""))
        lay.addWidget(strip("row", tool("A", "Auto Color: echilibrează din cadrul curent", 23, fn=self.auto.emit), self.wb, None, *self._cells(self.TOP), *self._cells(self.LOG)))
        wheels = QHBoxLayout()
        wheels.setContentsMargins(4, 4, 4, 2)
        wheels.setSpacing(0)
        self.wheels = [Wheel(k) for k in ("lift", "gamma", "gain", "offset")]
        for w in self.wheels:
            w.edited.connect(self.edited)
            w.point.connect(self._pick)
            wheels.addWidget(w, 1)
        self.log = [Wheel(k) for k in ("logs", "logm", "logh")]
        for k, w in enumerate(self.log):
            w.edited.connect(self.edited)
            wheels.insertWidget(k, w, 1)
        lay.addLayout(wheels, 1)
        lay.addWidget(strip("rowlow", *self._cells(self.LOW), margins=(8, 3, 8, 3)))
        g = QButtonGroup(self)
        for i, (ic, name) in enumerate((("wheels", "Color Wheels"), ("bars", "Color Bars"), ("log", "Log Wheels"))):
            b = tool(ic, f"Primaries - {name}", 20, check=True, on=i == 0)
            b.clicked.connect(lambda _, i=i, n=name: self._mode(i, n))
            g.addButton(b)
            self.tools.append(b)
        self.renamed = lambda: None
        self._mode(0, "Color Wheels")

    def _mode(self, i, name):
        self.title = f"Primaries - {name}"
        for w in self.wheels:
            w.face.setCurrentIndex(i % 2)
        for w in self.wheels[:3]:
            w.setVisible(i < 2)
        for w in (*self.log, self.num["log_lo"], self.num["log_hi"]):
            w.setVisible(i == 2)
        for k in ("contrast", "pivot"):
            self.num[k].setVisible(i < 2)
        self.renamed()

    def _cells(self, spec):
        for k, label, step, digits, under in spec:
            s = grade.PARAMS[k]
            n = Number(label, s["min"], s["max"], s["def"], step, digits, s["label"], under=under)
            n.changed.connect(lambda v, d, k=k: self.edited.emit({k: round(v, 4)}, d))
            self.num[k] = n
            yield n
            if k != spec[-1][0]:
                yield None

    def _pick(self, what):
        self.pick.emit(what)

    def picked(self):
        for b in (self.wb, self.wheels[0].picker, self.wheels[2].picker):
            b.setChecked(False)

    def load(self, p):
        for k, n in self.num.items():
            n.set(float(grade.val(p, k)))
        for w in (*self.wheels, *self.log):
            w.load(p)


class Mixer(Palette):
    title, keys = "RGB Mixer", ("mx_",)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 12)
        lay.setSpacing(18)
        self.cols = []
        for a, name in zip("rgb", ("Red Output", "Green Output", "Blue Output")):
            col = QVBoxLayout()
            col.addWidget(QLabel(name, alignment=Qt.AlignmentFlag.AlignCenter))
            bars = Bars("rgb", 0.0, 2.0)
            bars.moved.connect(lambda c, d, done, a=a: self._move(a, c, d, done))
            bars.reset.connect(lambda c, a=a: self.edited.emit({f"mx_{a}{c}": int(a == c)}, True))
            col.addWidget(bars, 1)
            row, num = QHBoxLayout(), {}
            for c in "rgb":
                n = Number("", -2, 2, int(a == c), .004, 2, grade.PARAMS[f"mx_{a}{c}"]["label"], under=c, width=60)
                n.changed.connect(lambda v, d, a=a, c=c: self.edited.emit({f"mx_{a}{c}": round(v, 4)}, d))
                row.addWidget(n)
                num[c] = n
            col.addLayout(row)
            lay.addLayout(col, 1)
            self.cols.append((a, bars, num))
        self.p = {}

    def _move(self, a, c, d, done):
        k = f"mx_{a}{c}"
        self.edited.emit({k: round(min(max(float(grade.val(self.p, k)) + d, -2), 2), 4)}, done)

    def load(self, p):
        self.p = p
        for a, bars, num in self.cols:
            v = {c: float(grade.val(p, f"mx_{a}{c}")) for c in "rgb"}
            bars.load(v)
            for c in "rgb":
                num[c].set(v[c])


class Curves(Palette):
    title, keys = "Curves - Custom", ("c_", "hh", "hs", "hl", "ls", "ss")

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 0, 8)
        lay.setSpacing(8)
        self.curve = Curve()
        self.curve.setToolTip("clic: punct nou · clic dreapta: șterge punctul · dublu-clic în gol: resetează")
        lay.addWidget(self.curve, 1)
        side = QWidget(objectName="panel")
        side.setFixedWidth(132)
        col = QVBoxLayout(side)
        col.setContentsMargins(4, 2, 12, 4)
        self.pick = QComboBox()
        self.pick.addItem("Custom", "custom")
        for k, v in grade.HUE_CURVES.items():
            self.pick.addItem(v, k)
        col.addWidget(self.pick)
        col.addSpacing(6)
        self.edit_label = QLabel("Edit")
        col.addWidget(self.edit_label)
        self.group, row, self.ch = QButtonGroup(self), QHBoxLayout(), {}
        row.setSpacing(3)
        for (k, v), c in zip(grade.CURVES.items(), ("#e0e0e2", "#e0483a", "#43b05a", "#4c74e8")):
            b = QToolButton(text=v, checkable=True, checked=k == "c_y")
            b.setStyleSheet(f"QToolButton{{border:1px solid #101012;background:{T.FIELD};padding:2px 6px;}}QToolButton:checked{{border-color:{c};color:{c};}}")
            self.group.addButton(b)
            b.clicked.connect(self._show)
            self.ch[k] = b
            row.addWidget(b)
        col.addLayout(row)
        col.addSpacing(6)
        col.addWidget(button("Reset curve", fn=lambda: self.curve.reset()))
        col.addStretch()
        lay.addWidget(side)
        self.p = {}
        self.pick.currentIndexChanged.connect(self._show)
        self.curve.edited.connect(lambda s, d: self.edited.emit({self.key(): grade.clean_curve(s)}, d))

    def key(self):
        k = self.pick.currentData()
        return next(c for c, b in self.ch.items() if b.isChecked()) if k == "custom" else k

    def load(self, p):
        self.p = p
        if self.curve.sel is None:      # în timpul tragerii punctele sunt ale mouse-ului
            self._show()

    def _show(self, *_):
        k = self.key()
        for b in (*self.ch.values(), self.edit_label):
            b.setVisible(k in grade.CURVES)
        cols = {"c_y": "#77777e", "c_r": "#7d342e", "c_g": "#345f3b", "c_b": "#34487d"}
        self.curve.load(self.p.get(k, ""), k, [(cols[c], self.p.get(c, "")) for c in cols if c != k] if k in cols else ())


class Fields(Palette):
    """O paletă din cifre."""

    def __init__(self, rows):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 8, 14, 8)
        self.bar = QHBoxLayout()
        self.lay.addLayout(self.bar)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.num = {}
        for r, (title, cells) in enumerate(rows):
            grid.addWidget(QLabel(title), r, 0)
            for c, (k, label, step) in enumerate(cells):
                s = grade.PARAMS[k]
                # cifre 0-100, ca în Resolve; în nod rămân 0-1
                n = Number(label, s["min"] * 100, s["max"] * 100, s["def"] * 100, step * 100, 1, s["label"], width=52)
                n.changed.connect(lambda v, d, k=k: self.edited.emit({k: round(v / 100, 4)}, d))
                self.num[k] = n
                grid.addWidget(n, r, c + 1)
        self.lay.addLayout(grid)
        self.lay.addStretch()

    def toggle(self, text, key, tip=""):
        b = button(text, tip, check=True)
        b.setObjectName("chip")
        b.clicked.connect(lambda on: self.edited.emit({key: int(on)}, True))
        self.bar.addWidget(b)
        return b

    def load(self, p):
        for k, n in self.num.items():
            n.set(float(grade.val(p, k)) * 100)


class Qualifier(Fields):
    pick = Signal(bool)
    title, keys = "Qualifier - HSL", ("q_",)

    def __init__(self):
        super().__init__([("Hue", [("q_hc", "Center", .002), ("q_hw", "Width", .002), ("q_hs", "Soft", .001)]),
                          ("Saturation", [("q_sl", "Low", .002), ("q_sh", "High", .002), ("q_ss", "Soft", .001)]),
                          ("Luminance", [("q_ll", "Low", .002), ("q_lh", "High", .002), ("q_ls", "Soft", .001)]),
                          ("Matte Finesse", [("q_blur", "Blur", .01)])])
        self.eye = tool("picker", "Picker: clic pe imagine, alege culoarea", 20, check=True)
        self.eye.toggled.connect(self.pick)
        self.bar.addWidget(self.eye)
        self.on = self.toggle("Qualifier", "q_on", "limitează corecția la culorile alese")
        self.inv = self.toggle("Invert", "inv", "întoarce zona aleasă")
        self.bar.addStretch()

    def load(self, p):
        super().load(p)
        self.on.setChecked(bool(grade.val(p, "q_on")))
        self.inv.setChecked(bool(grade.val(p, "inv")))


class Key(Fields):
    title, keys = "Key", ("key", "inv")

    def __init__(self):
        super().__init__([("Key Output", [("key", "Gain", .004)])])
        self.inv = self.toggle("Invert", "inv")
        self.bar.addStretch()

    def load(self, p):
        super().load(p)
        self.inv.setChecked(bool(grade.val(p, "inv")))


class Sizing(Palette):
    """Input Sizing: încadrarea clipului (nu ține de nod)."""
    title = "Sizing - Input Sizing"
    sized = Signal(dict)

    def __init__(self):
        super().__init__()
        lay = QGridLayout(self)
        lay.setContentsMargins(16, 14, 16, 12)
        self.num = {}
        for i, (k, label, lo, hi, d, step, digits) in enumerate((("cx", "Pan", 0, 1, .5, .002, 3), ("cy", "Tilt", 0, 1, .5, .002, 3), ("zoom", "Zoom", .1, 8, 1, .004, 3))):
            n = Number(label, lo, hi, d, step, digits, width=60)
            n.changed.connect(lambda v, done, k=k: done and self.sized.emit({k: round(v, 4)}))
            self.num[k] = n
            lay.addWidget(n, 0, i)
        lay.setRowStretch(1, 1)

    def used(self, _):
        return any(abs(n.v - n.default) > 1e-6 for n in self.num.values())

    def reset(self):
        self.sized.emit({k: n.default for k, n in self.num.items()})

    def show_clip(self, c):
        for k, n in self.num.items():
            n.set(getattr(c.crop, k) if c else n.default)

    def load(self, _):
        pass


class ShapeRow(QWidget):
    clicked = Signal()

    def __init__(self, ic):
        super().__init__()
        self.ic, self.on, self.ok = ic, False, True
        self.setMinimumHeight(34)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(T.HEAD if self.on else T.PANEL))
        p.fillRect(0, self.height() - 1, self.width(), 1, QColor("#17171a"))
        h = min(self.height() - 8, 38)
        r = QRectF(22, (self.height() - h) / 2, 46, h)
        p.setPen(QPen(QColor(T.RED if self.on else "#1a1a1e"), 1.4))
        p.setBrush(QColor("#232328"))
        p.drawRoundedRect(r, 2, 2)
        pm = pixmap(self.ic, "#ffffff" if self.ok else "#55555c", 20, self.devicePixelRatioF())
        p.drawPixmap(int(r.center().x() - 10), int(r.center().y() - 10), pm)

    def mousePressEvent(self, _):  # noqa: N802
        if self.ok:
            self.clicked.emit()


class Window(Palette):
    """Power Window: lista de forme, Transform și Softness. Un nod are o fereastră; încă una înseamnă încă un nod."""
    title, keys = "Window", ("w_", "inv")
    SHAPES = [("linear", "Linear", "linear"), ("circle", "Circle", "circle"), ("", "Polygon", "polygon"), ("", "Curve", "pen"), ("gradient", "Gradient", "gradient")]

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        left = QWidget()
        col = QVBoxLayout(left)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.kind, cells, self.rows = {}, [], {}
        for k, name, ic in self.SHAPES:
            b = tool(ic, name if k else f"{name}: încă nu există în vedit", 18)
            b.setText(name)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setStyleSheet(f"color: {T.DIM};" if k else "color: #55555c;")
            b.setEnabled(bool(k))
            cells.append(b)
            r = ShapeRow("s_" + ic)
            r.ok = bool(k)
            r.setToolTip(name if k else f"{name}: încă nu există în vedit")
            row = QHBoxLayout(r)
            row.setContentsMargins(0, 0, 20, 0)
            row.addStretch()
            col.addWidget(r, 1)
            if k:
                self.kind[k], self.rows[k] = b, r
                b.clicked.connect(lambda _=0, k=k: self.edited.emit({"w_shape": k}, True))
                r.clicked.connect(lambda k=k: self.edited.emit({"w_shape": "none" if self.rows[k].on else k}, True))
                r.inv = tool("invert", "Invert: corecția lucrează în afara formei", 18, check=True)
                r.inv.clicked.connect(lambda on: self.edited.emit({"inv": int(on)}, True))
                row.addWidget(r.inv)
        off = button("Delete", "scoate fereastra din nod", fn=lambda: self.edited.emit({"w_shape": "none"}, True))
        off.setObjectName("chip")
        top = strip("row", *cells, None, off, margins=(6, 3, 8, 3))
        col.insertWidget(0, top)
        lay.addWidget(left, 1)
        side = QWidget(objectName="row")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setFixedWidth(238)
        grid = QGridLayout(side)
        grid.setContentsMargins(8, 6, 10, 8)
        grid.setVerticalSpacing(7)
        grid.addWidget(QLabel("Transform"), 0, 0, 1, 2)
        self.num, self.p = {}, {}
        spec = (("size", "Size", 1, 100, 50, .1), ("aspect", "Aspect", 0, 100, 50, .1), ("pan", "Pan", -50, 150, 50, .1), ("tilt", "Tilt", -50, 150, 50, .1),
                ("rot", "Rotate", -180, 180, 0, .3), ("op", "Opacity", 0, 100, 100, .3), ("soft", "Soft 1", 0, 100, 12.5, .1))
        for i, (k, label, lo, hi, d, step) in enumerate(spec):
            n = Number(label, lo, hi, d, step, 2, width=52)
            n.changed.connect(lambda v, done, k=k: self._send(k, v, done))
            self.num[k] = n
            grid.addWidget(n, 1 + i // 2 + (k == "soft"), i % 2)
        grid.addWidget(QLabel("Softness"), 4, 0, 1, 2)
        grid.setRowStretch(6, 1)
        lay.addWidget(side)

    def _get(self):
        v = lambda k: float(grade.val(self.p, k))  # noqa: E731
        w, h = v("w_w"), v("w_h")
        return {"size": min(100, 50 * math.sqrt(math.sqrt(w * h) / .3)), "aspect": min(max(50 + 12.5 * math.log2(w / h), 0), 100), "pan": v("w_x") * 100,
                "tilt": 100 - v("w_y") * 100, "rot": -v("w_rot") + 0.0, "op": v("key") * 100, "soft": v("w_soft") * 50}

    def _send(self, k, v, done):
        q = self._get() | {k: v}
        if k in ("size", "aspect"):
            s, a = .3 * (q["size"] / 50) ** 2, 2 ** ((q["aspect"] - 50) / 25)
            d = {"w_w": s * a, "w_h": s / a}
        else:
            d = {"pan": lambda: {"w_x": v / 100}, "tilt": lambda: {"w_y": 1 - v / 100}, "rot": lambda: {"w_rot": -v}, "op": lambda: {"key": v / 100},
                 "soft": lambda: {"w_soft": v / 50}}[k]()
        self.edited.emit({a: round(min(max(b, grade.PARAMS[a]["min"]), grade.PARAMS[a]["max"]), 4) for a, b in d.items()}, done)

    def load(self, p):
        self.p = p
        for k, v in self._get().items():
            self.num[k].set(v)
        shape = grade.val(p, "w_shape")
        for k, r in self.rows.items():
            r.on = k == shape
            r.inv.setEnabled(r.on)
            r.inv.setChecked(r.on and bool(grade.val(p, "inv")))
            r.update()
