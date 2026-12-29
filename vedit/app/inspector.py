"""Inspectorul: taburile Video, Audio, Effects, Transition, Image, File și rândurile lor, cu romb de keyframe și reset pe fiecare."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea,
                               QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..nodes import CATALOG
from . import params as P
from . import theme as T
from .icons import icon, tool
from .library import TRANS, TRANS_NAME, VALUES, label
from .widgets import Number

BLENDS = {"normal": "Normal", "addition": "Add", "darken": "Darken", "difference": "Difference", "lighten": "Lighten", "multiply": "Multiply",
          "overlay": "Overlay", "screen": "Screen", "softlight": "Soft Light"}


class Switch(QWidget):
    """Comutatorul roșu din capul unei secțiuni."""
    toggled = Signal(bool)

    def __init__(self, on=True):
        super().__init__()
        self.on = on
        self.setFixedSize(24, 14)
        self.setToolTip("pornit / oprit")

    def set(self, on):
        self.on = bool(on)
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#141416"))
        p.drawRoundedRect(QRectF(0, 1, 23, 12), 6, 6)
        p.setBrush(QColor(T.RED if self.on and self.isEnabled() else "#5a5a61" if not self.isEnabled() else "#b9b9be"))
        p.drawEllipse(QPointF(17 if self.on else 6, 7), 3.6, 3.6)

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.set(not self.on)
            self.toggled.emit(self.on)


class Slide(QWidget):
    """Linia cu punct dintre etichetă și cifră."""
    moved = Signal(float, bool)

    def __init__(self, lo, hi, default):
        super().__init__()
        self.lo, self.hi, self.default, self.v = lo, hi, default, default
        self.setMinimumWidth(40)
        self.setFixedHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, v):
        if v != self.v:
            self.v = v
            self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y, w = self.height() / 2, self.width() - 10
        p.fillRect(QRectF(5, y - .5, w, 1.6), QColor("#0c0c0e"))
        f = min(max((self.v - self.lo) / (self.hi - self.lo), 0), 1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#a5a5aa" if self.isEnabled() else "#4c4c52"))
        p.drawEllipse(QPointF(5 + f * w, y), 4.3, 4.3)

    def _go(self, e, done):
        v = self.lo + min(max((e.position().x() - 5) / max(self.width() - 10, 1), 0), 1) * (self.hi - self.lo)
        self.set(v)
        self.moved.emit(v, done)

    def mousePressEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseMoveEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._go(e, True)

    def mouseDoubleClickEvent(self, _):  # noqa: N802
        self.set(self.default)
        self.moved.emit(self.default, True)


class Diamond(QWidget):
    """Rombul de keyframe: gri fără cheie, roșu când playheadul stă pe una; săgețile sar la vecine."""
    hit = Signal()
    jump = Signal(int)

    def __init__(self):
        super().__init__()
        self.state = 0                 # 0 fără chei, 1 are chei în altă parte, 2 cheie aici
        self.setFixedSize(34, 18)
        self.setMouseTracking(True)
        self.setToolTip("keyframe la playhead · săgețile sar la cel de dinainte și de după")

    def set(self, s):
        if s != self.state:
            self.state = s
            self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.state:
            p.setPen(QPen(QColor("#a0a0a5"), 1.3))
            for s in (-1, 1):
                x = 17 + s * 12
                p.drawLine(QPointF(x + 2 * -s, 6), QPointF(x + 1.2 * s, 9))
                p.drawLine(QPointF(x + 1.2 * s, 9), QPointF(x + 2 * -s, 12))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.RED if self.state == 2 else "#a0a0a5" if self.isEnabled() else "#4c4c52"))
        p.translate(17, 9)
        p.rotate(45)
        p.drawRect(QRectF(-3.1, -3.1, 6.2, 6.2))

    def mousePressEvent(self, e):  # noqa: N802
        x = e.position().x()
        if self.state and (x < 10 or x > 24):
            self.jump.emit(-1 if x < 10 else 1)
        else:
            self.hit.emit()


class Swatch(QToolButton):
    picked = Signal(str)

    def __init__(self, color="#ffffff"):
        super().__init__()
        self.setFixedSize(40, 20)
        self.setToolTip("alege culoarea")
        self.set(color)
        self.clicked.connect(self._ask)

    def set(self, c):
        self.color = c
        self.setStyleSheet(f"background: {c}; border: 1px solid #0f0f10; border-radius: 2px;")

    def _ask(self):
        q = QColorDialog.getColor(QColor(self.color), self, "Color")
        if q.isValid():
            self.set(q.name().upper())
            self.picked.emit(self.color)


class Choice(QWidget):
    """Butoane mici care se exclud: alinierea, ancora."""
    picked = Signal(str)

    def __init__(self, items):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.b = {}
        g = QButtonGroup(self)
        for key, ic, tip in items:
            b = tool(ic, tip, 17, check=True)
            b.clicked.connect(lambda _=False, k=key: self.picked.emit(k))
            g.addButton(b)
            row.addWidget(b)
            self.b[key] = b
        row.addStretch()

    def set(self, k):
        if k in self.b:
            self.b[k].setChecked(True)


class Row(QWidget):
    """Un rând: etichetă, control (unul sau X și Y), romb, reset."""
    LABEL = 104

    def __init__(self, insp, label, cells, animated=True, resettable=True):
        super().__init__()
        self.insp, self.cells, self.paths = insp, cells, [c["path"] for c in cells]
        self.setMinimumHeight(24)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        name = QLabel(label, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        name.setFixedWidth(self.LABEL)
        name.setToolTip("dublu-clic: valoarea inițială")
        name.mouseDoubleClickEvent = lambda _: insp.reset(self.paths)
        row.addWidget(name)
        row.addSpacing(4)
        for k, c in enumerate(cells):
            if k and c.get("chain"):
                insp.chain = tool("link", "Zoom X și Y împreună", 15, check=True, on=insp.linked, fn=insp._link)
                row.addStretch()
                row.addWidget(insp.chain)
            self._cell(row, c, len(cells) > 1)
        self.key = Diamond() if animated else None
        if self.key:
            self.key.hit.connect(lambda: insp.key(self.paths))
            self.key.jump.connect(lambda d: insp.jump(self.paths, d))
            row.addWidget(self.key)
        else:
            sp = QWidget()
            sp.setFixedWidth(34)
            row.addWidget(sp)
        r = tool("reset", "valoarea inițială", 15, fn=lambda: insp.reset(self.paths))
        r.setVisible(resettable)
        row.addWidget(r)

    def _cell(self, row, c, two):
        s, path, k = c["spec"], c["path"], c.get("scale", 1.0)
        send = lambda v, done=True: self.insp.send({path: v}, done)  # noqa: E731
        if "enum" in s and set(s["enum"]) == {"nu", "da"}:
            w = QCheckBox()
            w.clicked.connect(lambda on: send("da" if on else "nu"))
            c["set"] = lambda v: w.setChecked(v == "da")
            row.addWidget(w)
            row.addStretch()
        elif "enum" in s:
            w = QComboBox()
            for e in s["enum"]:
                w.addItem(VALUES.get(e, e.replace("_", " ").title()), e)
            w.activated.connect(lambda _: send(w.currentData()))
            c["set"] = lambda v: w.setCurrentIndex(max(w.findData(v), 0))
            row.addWidget(w, 1)
        elif s.get("color"):
            w = Swatch()
            w.picked.connect(send)
            c["set"] = w.set
            row.addWidget(w)
            row.addStretch()
        elif s.get("font"):
            w = QComboBox(editable=True)
            w.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            w.addItems([f for f in QFontDatabase.families() if not f.startswith(".")])
            w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            w.textActivated.connect(send)
            c["set"] = w.setEditText
            row.addWidget(w, 1)
        elif s.get("asset"):
            w = QComboBox()
            w.addItem("(niciunul)", "")
            for aid, m in self.insp.assets.items():
                if m.has_video:
                    w.addItem(Path(m.path).name, aid)
            w.activated.connect(lambda _: w.currentData() and send(w.currentData()))
            c["set"] = lambda v: w.setCurrentIndex(max(w.findData(v), 0))
            row.addWidget(w, 1)
        elif "min" in s:
            lo, hi, d = s["min"] * k, s["max"] * k, s["def"] * k
            a, b = c.get("range", (lo, hi))
            n = Number(c.get("mini", ""), min(lo, hi), max(lo, hi), d, c.get("step", (b - a) / 400), c.get("digits", 3 if abs(b - a) < 50 else 1), c.get("tip", s.get("label", "")), width=58)
            n.box.setMinimumWidth(54)
            n.changed.connect(lambda v, done: send(v / k, done))
            if two:
                n.name.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                c["set"] = lambda v: n.set(v * k)
                if row.count() > 3 and not c.get("chain"):
                    row.addStretch()
                row.addWidget(n)
            else:
                sl = Slide(a, b, d)
                sl.moved.connect(lambda v, done: (n.set(v), send(v / k, done)))
                c["set"] = lambda v: (n.set(v * k), sl.set(v * k))
                row.addWidget(sl, 1)
                row.addWidget(n)

    def refresh(self, x, kt, eps):
        for c in self.cells:
            if "set" in c:
                c["set"](P.value(x, c["path"], kt))
        if self.key:
            rows = [P.keys(x, p) for p in self.paths]
            self.key.set(2 if any(abs(r["t"] - kt) <= eps for q in rows for r in q) else 1 if any(rows) else 0)


class Section(QWidget):
    """Secțiune pliabilă: comutator, titlu, romb și reset pentru toate rândurile ei."""

    def __init__(self, insp, title, switch=None, red=False, extra=(), key=True, open_=True):
        super().__init__(objectName="sect")
        self.insp, self.rows = insp, []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 7, 12, 7)
        lay.setSpacing(1)
        top = QHBoxLayout()
        top.setSpacing(8)
        if switch is not None:
            self.switch = Switch(switch[0])
            self.switch.toggled.connect(switch[1])
            top.addWidget(self.switch)
        name = QLabel(title, objectName="red" if red else "title")
        name.setCursor(Qt.CursorShape.PointingHandCursor)
        name.setToolTip("clic: strânge / desfă")
        name.mousePressEvent = lambda _: self.body.setVisible(self.body.isHidden())
        top.addWidget(name, 1)
        for b in extra:
            top.addWidget(b)
        self.key = Diamond() if key else None
        if key:
            self.key.hit.connect(lambda: insp.key(self.paths()))
            self.key.jump.connect(lambda d: insp.jump(self.paths(), d))
            top.addWidget(self.key)
        top.addWidget(tool("resetall", f"resetează {title}", 16, fn=lambda: insp.reset(self.paths(True))))
        lay.addLayout(top)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 5, 0, 0)
        self.lay.setSpacing(1)
        lay.addWidget(self.body)
        self.body.setVisible(open_)

    def paths(self, every=False):
        return [p for r in self.rows for p in r.paths if every or r.key]

    def row(self, *a, **k):
        r = Row(self.insp, *a, **k)
        self.rows.append(r)
        self.lay.addWidget(r)
        return r

    def refresh(self, x, kt, eps):
        for r in self.rows:
            r.refresh(x, kt, eps)
        if self.key:
            self.key.set(max((r.key.state for r in self.rows if r.key), default=0))


def subtabs(names, fn, on=0):
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(10, 7, 10, 7)
    row.setSpacing(0)
    g = QButtonGroup(w)
    w.b = []
    for i, n in enumerate(names):
        b = QToolButton(text=n, objectName="sub", checkable=True, checked=i == on)
        b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        b.clicked.connect(lambda _=False, i=i: fn(i))
        g.addButton(b)
        row.addWidget(b)
        w.b.append(b)
    return w


def _cell(path, kind, k, **kw):
    return {"path": path, "spec": CATALOG[kind]["params"][k], **kw}


class Inspector(QWidget):
    """Arată selecția. `live` cere previzualizare (fără undo), `edit` cere o operație din edits.py."""
    live = Signal(object)              # fn(tl): se aplică pe copia din player
    edit = Signal(str, dict)
    seek = Signal(float)
    fusion = Signal()
    TABS = (("Video", "tvideo"), ("Audio", "fairlight"), ("Effects", "fusion"), ("Transition", "transition"), ("Image", "photo"), ("File", "file"))

    def __init__(self):
        super().__init__(objectName="panel")
        self.kind, self.i, self.tl, self.assets, self.t = "", "", None, {}, 0.0
        self.linked, self.tab, self.sub, self.sections, self.chain = True, "Video", {"Video": 0, "Effects": 1}, [], None
        self._sig = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.name = QLabel("Nothing to inspect", objectName="title")
        top = QWidget(objectName="head")
        top.setFixedHeight(25)
        r = QHBoxLayout(top)
        r.setContentsMargins(12, 0, 8, 0)
        r.addWidget(self.name)
        lay.addWidget(top)
        bar = QWidget(objectName="head")
        bar.setFixedHeight(52)
        r = QHBoxLayout(bar)
        r.setContentsMargins(6, 0, 6, 0)
        r.setSpacing(0)
        g = QButtonGroup(self)
        self.tabs = {}
        for n, ic in self.TABS:
            b = QToolButton(text=n, checkable=True, objectName="tab", checked=n == "Video", enabled=False)
            b.setIcon(icon(ic, 20))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            b.clicked.connect(lambda _=False, n=n: self.show_tab(n))
            g.addButton(b)
            r.addWidget(b)
            self.tabs[n] = b
        lay.addWidget(bar)
        self.stack = QStackedWidget()
        self.area = QScrollArea(widgetResizable=True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack.addWidget(self.area)
        lay.addWidget(self.stack, 1)
        self.later = QTimer(self, singleShot=True, interval=500)
        self.later.timeout.connect(self._type_done)
        self._typed = None

    # ---------- comenzi ----------
    @property
    def x(self):
        return P.find(self.tl, self.kind, self.i) if self.tl else None

    def send(self, values: dict, done: bool):
        if self.linked and self.kind in ("clip", "broll"):         # lanțul ține raportul dintre X și Y
            for a, b in (("xf.zoom_x", "xf.zoom_y"), ("xf.zoom_y", "xf.zoom_x")):
                if a in values and b not in values:
                    kt = P.key_time(self.tl, self.kind, self.x, self.t)
                    old = P.value(self.x, a, kt)
                    values = {**values, b: min(max(P.value(self.x, b, kt) * values[a] / old if old else values[a], .01), 20)}
                    break
        kw = dict(kind=self.kind, i=self.i, values=values, t=self.t)
        if done:
            self.edit.emit("param", {"fn": "put", **kw})
        else:
            self.live.emit(lambda tl: P.put(tl, **kw))

    def key(self, paths):
        if paths and self.x:
            self.edit.emit("param", {"fn": "key", "kind": self.kind, "i": self.i, "paths": paths, "t": self.t})

    def jump(self, paths, d):
        t = P.neighbour(self.tl, self.kind, self.i, paths, self.t, d) if self.x else None
        if t is not None:
            self.seek.emit(t)

    def reset(self, paths):
        if paths and self.x:
            self.edit.emit("param", {"fn": "reset", "kind": self.kind, "i": self.i, "paths": paths})

    def _link(self, on):
        self.linked = on

    def fields(self, **kw):
        self.edit.emit("fields", {"kind": self.kind, "i": self.i, **kw})

    def show_tab(self, n):
        self.tab, self._sig = n, None
        self.tabs[n].setChecked(True)
        self.load(self.kind, self.i, self.tl, self.assets, self.t)

    def _type(self, text):
        self._typed = (self.kind, self.i, text)
        i, t = self.i, self.t
        self.live.emit(lambda tl: P.put(tl, "title", i, {"txt.text": text}, t))
        self.later.start()

    def _type_done(self):
        if self._typed:
            (kind, i, text), self._typed = self._typed, None
            self.edit.emit("param", {"fn": "put", "kind": kind, "i": i, "values": {"txt.text": text}, "t": self.t})

    # ---------- afișare ----------
    def load(self, kind, i, tl, assets, t):
        self.tl, self.assets, self.t = tl, assets, t
        tr = None
        if kind == "trans":                                        # tranziția stă la intrarea clipului
            tr = P.find(tl, "clip", i) if tl else None
            if not (tr and tr.transition):
                kind = i = ""
        self.kind, self.i = ("clip", i) if tr else (kind, i)
        x = self.x
        can = {"Video": bool(x) and self.kind != "audio", "Audio": bool(x) and self.kind in ("clip", "audio"), "Effects": bool(x) and self.kind in ("clip", "broll"),
               "Transition": bool(x) and self.kind == "clip" and bool(x.transition), "Image": False, "File": bool(x) and self.kind != "title" and bool(x.asset)}
        for n, b in self.tabs.items():
            b.setEnabled(can[n])
        want = self.tab
        if tr and self._sig != ("trans", i, tl.width) and not (self._sig and self._sig[0] == "keep"):
            want = "Transition"
        if not can.get(want):
            want = "Audio" if self.kind == "audio" else "Video"
        if want != self.tab:
            self.tab = want
        self.tabs[self.tab].setChecked(True)
        m = assets.get(getattr(x, "asset", None)) if x else None
        self.name.setText("Nothing to inspect" if not x else f"{x.name}: {x.text.splitlines()[0][:24] if x.text else ''}" if kind == "title" else
                          TRANS_NAME.get(x.transition.type, "") if tr and self.tab == "Transition" else Path(m.path).name if m else "Adjustment Clip" if getattr(x, "adjust", False) else i)
        sig = (self.tab, self.kind, self.i, self.sub.get(self.tab), tuple(assets) if self.tab == "Effects" else 0) + (self._shape(x) if x else ())
        if sig != self._sig:
            self._sig = sig
            y = self.area.verticalScrollBar().value()
            self.sections = []
            self.area.setWidget(self._page(x))
            QTimer.singleShot(0, lambda: self.area.verticalScrollBar().setValue(y))
        self.refresh(t)

    def _shape(self, x):
        """Ce schimbă rândurile afișate (nu valorile lor)."""
        return (tuple((n.id, n.type, n.on) for n in getattr(x, "ofx", [])), getattr(x, "style", 0) is None, bool(getattr(x, "transition", None)),
                bool(getattr(x, "fusion", None)))

    def refresh(self, t=None):
        if t is not None:
            self.t = t
        x = self.x
        if not x or (self.kind == "title" and x.style is None):
            return
        kt = P.key_time(self.tl, self.kind, x, self.t)
        for s in self.sections:
            s.refresh(x, kt, .6 / self.tl.fps) if isinstance(s, Section) else s(x)

    def _page(self, x):
        w = QWidget(objectName="panel")
        self.page = QVBoxLayout(w)
        self.page.setContentsMargins(0, 0, 0, 0)
        self.page.setSpacing(0)
        if x is None:
            lab = QLabel("Alege un clip, un titlu sau o tranziție de pe timeline.", objectName="dim", wordWrap=True, alignment=Qt.AlignmentFlag.AlignCenter)
            lab.setContentsMargins(20, 30, 20, 0)
            self.page.addWidget(lab)
        elif self.tab == "Video" and self.kind == "title":
            self._title(x)
        else:
            {"Video": self._video, "Audio": self._audio, "Effects": self._effects, "Transition": self._transition, "File": self._file}[self.tab](x)
        self.page.addStretch()
        return w

    def _add(self, *a, **k) -> Section:
        s = Section(self, *a, **k)
        self.page.addWidget(s)
        self.sections.append(s)
        return s

    def _video(self, x):
        W, H = self.tl.width, self.tl.height
        off = x.xf.off if x.xf else []

        def sw(name):
            return (name not in off, lambda on: self.edit.emit("section", {"kind": self.kind, "i": self.i, "name": name, "on": on}))

        def c(k, **kw):
            return _cell(f"xf.{k}", "xform", k, **kw)

        s = self._add("Transform", sw("transform"))
        s.row("Zoom", [c("zoom_x", mini="X", step=.005, digits=3), c("zoom_y", mini="Y", step=.005, digits=3, chain=True)])
        s.row("Position", [c("pos_x", mini="X", scale=W, step=1, digits=1), c("pos_y", mini="Y", scale=-H, step=1, digits=1)])
        s.row("Rotation Angle", [c("rotate", scale=-1, range=(-180, 180), digits=2)])
        s.row("Anchor Point", [c("anchor_x", mini="X", scale=W, step=1, digits=1), c("anchor_y", mini="Y", scale=-H, step=1, digits=1)])
        s.row("Pitch", [c("pitch", digits=2)])
        s.row("Yaw", [c("yaw", digits=2)])
        r = Row(self, "Flip", [c("flip_h"), c("flip_v")], animated=False)
        r.layout().removeItem(r.layout().itemAt(next(j for j in range(3, r.layout().count()) if r.layout().itemAt(j).spacerItem())))      # butoanele stau lipite, în stânga
        for k, name in enumerate(("fliph", "flipv")):              # în locul bifelor: butoanele din Resolve
            old = r.layout().itemAt([j for j in range(r.layout().count()) if isinstance(r.layout().itemAt(j).widget(), QCheckBox)][0]).widget()
            b = tool(name, "oglindit pe orizontală" if k == 0 else "oglindit pe verticală", 18, check=True)
            path = r.paths[k]
            b.clicked.connect(lambda on, path=path: self.send({path: "da" if on else "nu"}, True))
            r.layout().replaceWidget(old, b)
            old.deleteLater()
            r.cells[k]["set"] = lambda v, b=b: b.setChecked(v == "da")
        s.rows.append(r)
        s.lay.addWidget(r)
        s = self._add("Cropping", sw("crop"))
        for k, name, px in (("crop_l", "Crop Left", W), ("crop_r", "Crop Right", W), ("crop_t", "Crop Top", H), ("crop_b", "Crop Bottom", H), ("crop_soft", "Softness", 100)):
            s.row(name, [c(k, scale=px, digits=1)])
        zooming = bool(x.xf and len(x.xf.anim.get("zoom_x", [])) >= 2)
        s = self._add("Dynamic Zoom", (zooming, lambda on: self.edit.emit("dynamic_zoom", {"kind": self.kind, "i": self.i, "on": on})), key=False)
        s.lay.addWidget(QLabel("Zoom lin de la 1.0 la 1.2 pe tot clipul. Capetele se schimbă din keyframe-urile de la Zoom.", objectName="dim", wordWrap=True))
        s.body.setVisible(zooming)
        s = self._add("Composite", sw("composite"))
        if self.kind == "broll" and not x.adjust:
            r, box = self._combo("Composite Mode", BLENDS, lambda v: self.fields(blend=v))
            s.lay.addWidget(r)
            self.sections.append(lambda x: box.setCurrentIndex(box.findData(x.blend)))
        s.row("Opacity", [c("opacity", scale=100, digits=2)])
        if self.kind == "clip":
            s = self._add("Speed Change", key=False)
            s.lay.addWidget(self._number("Speed %", "speed", 25, 400, 100, 100, 1, lambda v: self.edit.emit("patch", {"cid": self.i, "speed": v})))
            s.lay.addWidget(self._number("Freeze End (s)", "freeze", 0, 6, 0, 1, 2, lambda v: self.edit.emit("patch", {"cid": self.i, "freeze": v})))
            s = self._add("Stabilization", key=False, open_=False)
            on = x.asset in self.tl.stabilized
            b = QToolButton(text="Scoate stabilizarea" if on else "Stabilize", objectName="chip")
            b.clicked.connect(lambda: self.edit.emit("@stabilize", {"aid": x.asset, "off": on}))
            s.lay.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        if getattr(x, "adjust", False):
            return
        s = self._add("Lens Correction", open_=False)
        s.row("Distortion", [_cell("ofx.lens.k1", "lens", "k1", digits=3)], animated=False)
        s.key and s.key.hide()
        s = self._add("Retime and Scaling", key=False, open_=False)
        for k, name, lo, hi, d in (("zoom", "Reframe Zoom", .1, 8, 1), ("cx", "Reframe X", 0, 1, .5), ("cy", "Reframe Y", 0, 1, .5)):
            s.lay.addWidget(self._number(name, k, lo, hi, d, 1, 3, lambda v, k=k: self._crop(k, v), get=lambda x, k=k: getattr(x.crop, k)))

    def _crop(self, k, v):
        x = self.x
        self.fields(crop={**x.crop.model_dump(), k: v})

    def _number(self, label, field, lo, hi, d, k, digits, fn, get=None):
        """Rând fără keyframe, pentru un câmp simplu al clipului."""
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        lab = QLabel(label, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lab.setFixedWidth(Row.LABEL)
        sl, n = Slide(lo, hi, d), Number("", lo, hi, d, (hi - lo) / 400, digits, label, width=58)
        n.box.setMinimumWidth(54)
        sl.moved.connect(lambda v, done: (n.set(v), done and fn(v / k)))
        n.changed.connect(lambda v, done: (sl.set(v), done and fn(v / k)))
        row.addWidget(lab)
        row.addSpacing(4)
        row.addWidget(sl, 1)
        row.addWidget(n)
        row.addSpacing(39)
        row.addWidget(tool("reset", "valoarea inițială", 15, fn=lambda: fn(d / k)))
        get = get or (lambda x: getattr(x, field))
        self.sections.append(lambda x: (sl.set(get(x) * k), n.set(get(x) * k)))
        return w

    def _combo(self, label, items, fn):
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 2, 58, 2)
        lab = QLabel(label, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lab.setFixedWidth(Row.LABEL)
        box = QComboBox()
        for k, v in items.items():
            box.addItem(v, k)
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)      # un nume lung nu lățește panoul
        box.setMinimumContentsLength(8)
        box.activated.connect(lambda _: fn(box.currentData()))
        row.addWidget(lab)
        row.addWidget(box, 1)
        return w, box

    def _title(self, x):
        if x.style is None:
            lab = QLabel("Textul a fost pus de agent, cu un stil simplu. Transformă-l în titlu ca să-i schimbi fontul, culorile și keyframe-urile.", objectName="dim", wordWrap=True)
            lab.setContentsMargins(16, 16, 16, 8)
            b = QToolButton(text="Convert to Title", objectName="chip")
            b.clicked.connect(lambda: self.edit.emit("convert_title", {"i": self.i}))
            self.page.addWidget(lab)
            self.page.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            return
        W, H = self.tl.width, self.tl.height

        def go(i):
            self.sub["Video"], self._sig = i, None
            self.load(self.kind, self.i, self.tl, self.assets, self.t)

        self.page.addWidget(subtabs(("Title", "Settings"), go, self.sub["Video"]))

        def c(k, **kw):
            return _cell(f"txt.{k}", "text", k, **kw)

        px = H / 100
        if self.sub["Video"] == 1:
            s = self._add("Transform")
            s.row("Zoom", [c("zoom_x", mini="X", step=.005), c("zoom_y", mini="Y", step=.005)])
            s.row("Position", [c("x", mini="X", scale=W, step=1, digits=1), c("y", mini="Y", scale=H, step=1, digits=1)])
            s.row("Rotation Angle", [c("rotate", scale=-1, range=(-180, 180), digits=2)])
            s = self._add("Composite")
            s.row("Opacity", [c("opacity", scale=100, digits=2)])
            return
        s = self._add("Text", key=False)
        box = QPlainTextEdit(x.text)
        box.setFixedHeight(92)
        box.textChanged.connect(lambda: self._type(box.toPlainText()))

        def text(x):
            if not box.hasFocus() and box.toPlainText() != x.text:
                box.blockSignals(True)
                box.setPlainText(x.text)
                box.blockSignals(False)

        self.sections.append(text)
        self.box = box
        s.lay.addWidget(box)
        s.lay.addSpacing(4)
        s.row("Position", [c("x", mini="X", scale=W, step=1, digits=1), c("y", mini="Y", scale=H, step=1, digits=1)])
        s.row("Write On", [c("write", scale=100, digits=1)])
        s = self._add("Formatting", key=False)
        s.row("Font", [c("font")], animated=False)
        s.row("Bold", [c("bold")], animated=False)
        s.row("Italic", [c("italic")], animated=False)
        s.row("All Caps", [c("upper")], animated=False)
        s.row("Size", [c("size", scale=px, range=(0, H / 2), digits=0)])
        s.row("Tracking", [c("tracking", range=(-20, 60), digits=1)])
        for k, name, items in (("align", "Alignment", (("left", "al_left", "la stânga"), ("center", "al_center", "la mijloc"), ("right", "al_right", "la dreapta"))),
                               ("anchor", "Anchor", (("top", "an_top", "sus"), ("center", "an_center", "la mijloc"), ("bottom", "an_bottom", "jos")))):
            r = Row(self, name, [c(k)], animated=False)
            old = r.layout().itemAt(2).widget()
            w = Choice(items)
            w.picked.connect(lambda v, k=k: self.send({f"txt.{k}": v}, True))
            r.layout().replaceWidget(old, w)
            old.deleteLater()
            r.cells[0]["set"] = w.set
            s.rows.append(r)
            s.lay.addWidget(r)
        s.row("Color", [c("color")], animated=False)
        s.row("Stroke Color", [c("stroke")], animated=False)
        s.row("Stroke Size", [c("stroke_w", scale=px, digits=1, range=(0, 5 * px))])
        s.row("Softness", [c("blur", digits=2)])
        for name, on, rows in (("Drop Shadow", "sh_on", (("Color", ("sh_color",), 1), ("Offset", ("sh_x", "sh_y"), px), ("Blur", ("sh_blur",), px), ("Opacity", ("sh_op",), 100))),
                               ("Background", "bg_on", (("Color", ("bg_color",), 1), ("Outline Color", ("bg_line",), 1), ("Outline Width", ("bg_lw",), px), ("Width", ("bg_w",), 1), ("Height", ("bg_h",), 1),
                                                        ("Corner Radius", ("bg_r",), 1), ("Center", ("bg_x", "bg_y"), 1), ("Opacity", ("bg_op",), 100)))):
            s = self._add(name, (x.style.get(on) == "da", lambda v, on=on: self.send({f"txt.{on}": "da" if v else "nu"}, True)))
            self.sections.append(lambda x, s=s, on=on: s.switch.set(x.style.get(on) == "da"))
            for lab, ks, k in rows:
                s.row(lab, [c(q, mini="XY"[j] if len(ks) > 1 else "", scale=k, **({"range": (0, 1)} if q in ("bg_w", "bg_h") else {})) for j, q in enumerate(ks)],
                      animated="color" not in ks[0] and "line" not in ks[0])

    def _audio(self, x):
        s = self._add("Volume")
        s.row("Volume", [_cell("vol.db", "volume", "db", range=(-60, 24), digits=2)])
        s = self._add("Pan", key=False)
        s.lay.addWidget(self._number("Left / Right", "pan", -100, 100, 0, 100, 0, lambda v: self.fields(pan=v)))
        s = self._add("Fade", key=False)
        d = round(x.duration, 2)
        for k, name in (("fade_in", "Fade In (s)"), ("fade_out", "Fade Out (s)")):
            s.lay.addWidget(self._number(name, k, 0, max(d, .1), 0, 1, 2, lambda v, k=k: self.fields(**{k: v})))
        on = x.asset in self.tl.voice
        s = self._add("Voice Isolation", (on, lambda v: self.edit.emit("@voice_isolate", {"aid": x.asset, "off": not v})), key=False)
        s.lay.addWidget(QLabel("Desparte vocea de zgomot și muzică. Durează câteva minute la un clip lung.", objectName="dim", wordWrap=True))
        from ..audiofx import PRESETS

        s = self._add("Noise Reduction", key=False)
        now = self.tl.audio_fx.get(x.asset, {}).get("preset", "none") if isinstance(self.tl.audio_fx.get(x.asset, {}), dict) else "none"
        r, box = self._combo("Preset", {"none": "None", **{k: k.title() for k in PRESETS}}, lambda v: self.edit.emit("@audio_clean", {"aid": x.asset, "preset": v}))
        box.setCurrentIndex(max(box.findData(now), 0))
        s.lay.addWidget(r)

    def _effects(self, x):
        def go(i):
            self.sub["Effects"], self._sig = i, None
            self.load(self.kind, self.i, self.tl, self.assets, self.t)

        w = subtabs(("Fusion", "Open FX", "Audio"), go, self.sub["Effects"])
        w.b[0].setEnabled(self.kind == "clip")
        w.b[2].setEnabled(self.kind == "clip")
        self.page.addWidget(w)
        i = self.sub["Effects"] if self.kind == "clip" else 1
        if i == 2:
            self._audio(x)
            return
        if i == 0:
            n = len(x.fusion.nodes) - 2 if x.fusion else 0
            lab = QLabel(f"Compoziție cu {n} noduri." if n > 0 else "Clipul n-are compoziție Fusion.", objectName="dim", alignment=Qt.AlignmentFlag.AlignCenter)
            lab.setContentsMargins(16, 20, 16, 10)
            b = QToolButton(text="Open in Fusion", objectName="chip")
            b.clicked.connect(self.fusion)
            self.page.addWidget(lab)
            self.page.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            return
        if not x.ofx:
            lab = QLabel("Trage un efect din Effects > Filters pe clip.", objectName="dim", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
            lab.setContentsMargins(16, 24, 16, 0)
            self.page.addWidget(lab)
        for n in x.ofx:
            do = lambda what, n=n: self.edit.emit("effect_change", {"kind": self.kind, "i": self.i, "node": n.id, "what": what})  # noqa: E731
            s = self._add(P.label(n), (n.on, lambda _on, do=do: do("toggle")), red=True,
                          extra=(tool("up", "mai devreme în lanț", 13, fn=lambda _=False, do=do: do("up")), tool("chevron", "mai târziu în lanț", 13, fn=lambda _=False, do=do: do("down")),
                                 tool("trash", "șterge efectul", 15, fn=lambda _=False, do=do: do("delete"))))
            node_rows(s, "ofx", n)

    def _transition(self, x):
        s = self._add("Transition", key=False)
        r, box = self._combo("Transition Type", {k: f"{g}: {n}" if g == "Fusion Transitions" else n for g, rows in TRANS for n, k in rows},
                             lambda v: self.edit.emit("transition", {"cid": self.i, "type": v}))
        s.lay.addWidget(r)
        self.sections.append(lambda x: x.transition and box.setCurrentIndex(box.findData(x.transition.type)))
        get = lambda x: x.transition.duration if x.transition else 0  # noqa: E731
        s.lay.addWidget(self._number("Duration (s)", "", .08, 4, 1, 1, 2, lambda v: self.edit.emit("transition", {"cid": self.i, "duration": v}), get=get))
        s.lay.addWidget(self._number("Duration (frames)", "", 2, round(4 * self.tl.fps), round(self.tl.fps), self.tl.fps, 0,
                                     lambda v: self.edit.emit("transition", {"cid": self.i, "duration": v}), get=get))
        b = QToolButton(text="Remove Transition", objectName="chip")
        b.clicked.connect(lambda: self.edit.emit("transition", {"cid": self.i}))
        s.lay.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)

    def _file(self, x):
        m = self.assets.get(x.asset)
        s = self._add("Clip Details", key=False)
        rows = [("Name", Path(m.path).name), ("Folder", str(Path(m.path).parent)), ("Format", m.summary()), ("Duration", f"{m.duration:.2f} s"), ("Resolution", f"{m.width} x {m.height}"),
                ("Used", f"{x.src_in:.2f} s - {x.src_in + (x.duration if self.kind == 'broll' else x.src_out - x.src_in):.2f} s")] if m else []
        for a, b in rows:
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 1, 0, 1)
            la = QLabel(a, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
            la.setFixedWidth(80)
            lb = QLabel(b, wordWrap=True, textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
            lb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            h.addWidget(la)
            h.addWidget(lb, 1)
            s.lay.addWidget(w)


def node_rows(s: Section, prefix: str, n) -> None:
    """Rândurile unui nod din catalog (efect sau unealtă Fusion)."""
    for k, spec in CATALOG[n.type]["params"].items():
        if spec.get("curve") or n.type == "grade":
            continue
        if spec.get("text"):
            box = QPlainTextEdit(str(n.params.get(k, spec["def"])))
            box.setFixedHeight(70)
            t = QTimer(box, singleShot=True, interval=600)
            t.timeout.connect(lambda box=box, k=k: s.insp.send({f"{prefix}.{n.id}.{k}": box.toPlainText()}, True))
            box.textChanged.connect(t.start)
            s.lay.addWidget(box)
            continue
        s.row(label(spec["label"]), [{"path": f"{prefix}.{n.id}.{k}", "spec": spec}], animated=bool(spec.get("anim")))
