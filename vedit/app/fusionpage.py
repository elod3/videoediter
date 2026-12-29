"""Pagina Fusion: două viewere, rigla în cadre, uneltele, graful cu fire libere și Inspectorul nodului ales."""
from __future__ import annotations

import copy

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QSplitter, QVBoxLayout, QWidget

from ..nodes import CATALOG
from . import nodesview as nv
from . import theme as T
from .icons import tool
from .inspector import Inspector, node_rows
from .keyframes import Keyframes
from .library import FX_NAMES
from .widgets import head, to_image

NW, NH = 118, 26
TOOLS = ((("solid", "f_bg", "Background"), ("media", "pool", "MediaIn: alt fișier din proiect"), ("text", "f_text", "Text+")),
         (("particles", "f_part", "pEmitter: particule"), ("shape3d", "f_3d", "Shape 3D: text extrudat și forme, cu lumină și cameră")),
         (("curves", "curves", "Color Curves"), ("wheels", "wheels", "Color Corrector"), ("hue", "color", "Hue / Saturation"), ("color", "f_sun", "Brightness / Contrast"), ("blur", "blur", "Blur")),
         (("merge", "f_merge", "Merge"), ("luma_mask", "f_matte", "Luma Keyer: mască după lumină"), ("chroma_key", "f_key", "Chroma Keyer: scoate fundalul verde"), ("transform", "f_xf", "Transform")),
         (("window", "f_ell", "Ellipse: mască pentru nodul ales"),))
MENU = (("Blur", ("blur", "boxblur", "dblur", "glow", "halation", "sharpen", "denoise", "pixelate")), ("Color", ("color", "wheels", "curves", "hue", "tint", "invert", "posterize")),
        ("Composite", ("merge", "solid", "media", "text")), ("Mask", ("window", "luma_mask", "chroma_key")), ("Transform", ("transform", "lens", "shake", "mirror")),
        ("Particles", ("particles",)), ("3D", ("shape3d",)),
        ("Effect", ("vignette", "grain", "chromatic", "edges", "emboss", "scanlines", "glitch", "blanking", "border")))
COLORS = {"in": "#7f9fc8", "out": "#7f9fc8", "media": "#7f9fc8", "text": "#b9ad93", "solid": "#a5a5aa", "particles": "#6fbf9a", "shape3d": "#c98f5a", "merge": "#8f8fd0", "window": "#6fb0c8", "luma_mask": "#6fb0c8"}


def empty() -> dict:
    a, b = nv.node("in", "in"), nv.node("out", "out")
    a["x"], b["x"] = -240.0, 240.0
    return {"nodes": [a, b], "edges": [nv.edge("in", "out")]}


def comp_of(clip) -> dict:
    if not clip.fusion:
        return empty()
    g = clip.fusion.model_dump()
    if all(n["x"] == 0 and n["y"] == 0 for n in g["nodes"]):      # graf făcut de agent: îl așezăm noi
        for i, (c, r) in nv.layout(g).items():
            n = nv.get(g, i)
            n["x"], n["y"] = c * 170.0 - 240, r * 70.0
    return g


def names(g) -> dict[str, str]:
    """MediaIn1, Blur1, Merge2..., ca în Fusion."""
    out, n = {}, {}
    for x in g["nodes"]:
        base = {"in": "MediaIn", "out": "MediaOut", "text": "Text", "window": "Ellipse", "media": "MediaIn"}.get(x["type"]) or FX_NAMES[x["type"]].replace(" ", "")
        n[base] = n.get(base, 0) + 1
        out[x["id"]] = f"{base}{n[base]}"
    return out


def _new(g, kind, x, y):
    k = 1
    while nv.get(g, f"n{k}"):
        k += 1
    n = nv.node(f"n{k}", kind)
    n["x"], n["y"], n["on"] = x, y, True
    g["nodes"].append(n)
    return n["id"]


def add(g, kind: str, sel: str | None) -> str:
    """Pune o unealtă după nodul ales, legată cum ar lega-o Fusion: sursele intră printr-un Merge, elipsa ca mască."""
    s = nv.get(g, sel or "") or nv.get(g, next(e["src"] for e in g["edges"] if nv.get(g, e["dst"])["type"] == "out") if any(nv.get(g, e["dst"])["type"] == "out" for e in g["edges"]) else "in")
    if s["type"] == "out":
        s = nv.get(g, next((e["src"] for e in g["edges"] if e["dst"] == s["id"]), "in"))
    feeds = {(e["dst"], e["port"]): e["src"] for e in g["edges"]}
    sid, x, y = s["id"], s["x"], s["y"]

    def shove():
        for n in g["nodes"]:                      # face loc la dreapta
            if n["x"] > x + 10 and abs(n["y"] - y) < 50 and n["x"] < x + 340:
                n["x"] += 170

    def after(new):                               # ce mergea din nodul ales merge acum din cel nou
        for e in g["edges"]:
            if e["src"] == sid and e["dst"] != new:
                e["src"] = new

    if kind in ("window", "luma_mask"):
        if s["type"] == "merge":
            i = _new(g, kind, x, y - 90)
            g["edges"] = [e for e in g["edges"] if (e["dst"], e["port"]) != (sid, "mask")] + [nv.edge(i, sid, "mask")]
            src = feeds.get((sid, "bg"))
        else:                                     # efectul rămâne doar în elipsă: original sub, efect deasupra
            src = feeds.get((sid, "in"))
            i = _new(g, kind, x + 85, y - 90)
            if src:
                shove()
                m = _new(g, "merge", x + 170, y)
                after(m)
                g["edges"] += [nv.edge(src, m, "bg"), nv.edge(sid, m, "fg"), nv.edge(i, m, "mask")]
        if kind == "luma_mask" and src:
            g["edges"].append(nv.edge(src, i))
        return i
    shove()
    if kind in ("solid", "media"):
        i, m = _new(g, kind, x + 170, y + 90), _new(g, "merge", x + 170, y)
        after(m)
        g["edges"] += [nv.edge(sid, m, "bg"), nv.edge(i, m, "fg")]
        return i
    i = _new(g, kind, x + 170, y)
    after(i)
    g["edges"].append(nv.edge(sid, i, "bg" if kind == "merge" else "in"))
    return i


def remove(g, i):
    if nv.get(g, i)["type"] in ("in", "out"):
        return
    nv.remove(g, i)
    g["edges"] = [e for e in g["edges"] if e["port"] in CATALOG[nv.get(g, e["dst"])["type"]]["inputs"]]


class Graph(QWidget):
    changed = Signal()
    selected = Signal(str)
    view = Signal(str, int)              # nodul, viewerul (1 stânga, 2 dreapta)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(140)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.g, self.sel, self.shown, self.zoom, self.pan = None, "in", {1: "", 2: "out"}, 1.0, QPointF(0, 0)
        self._drag, self._over = None, None        # `_over`: firul de sub mouse

    def load(self, g):
        self.g = g
        if not nv.get(g, self.sel):
            self.sel = "in"
        self.shown = {k: v if nv.get(g, v) else ("" if k == 1 else "out") for k, v in self.shown.items()}
        self.update()

    def _map(self, x, y):
        return QPointF(self.width() / 2 + (x + self.pan.x()) * self.zoom, self.height() * .5 + (y + self.pan.y()) * self.zoom)

    def _world(self, q):
        return (q.x() - self.width() / 2) / self.zoom - self.pan.x(), (q.y() - self.height() * .5) / self.zoom - self.pan.y()

    def fit(self):
        if self.g:
            xs, ys = [n["x"] for n in self.g["nodes"]], [n["y"] for n in self.g["nodes"]]
            self.pan = QPointF(-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2)
            self.zoom = min(1.2, max(.35, min((self.width() - 80) / (max(xs) - min(xs) + NW + 40), (self.height() - 40) / (max(ys) - min(ys) + NH + 50))))
            self.update()

    def _rect(self, n):
        c = self._map(n["x"], n["y"])
        return QRectF(c.x() - NW / 2 * self.zoom, c.y() - NH / 2 * self.zoom, NW * self.zoom, NH * self.zoom)

    def _ports(self, n):
        """[(port, punct, culoare)]: fundalul și intrarea simplă în stânga, foreground jos, masca sus."""
        r, out = self._rect(n), []
        for port in CATALOG[n["type"]]["inputs"]:
            at = {"mask": QPointF(r.center().x(), r.top() - 6), "fg": QPointF(r.center().x(), r.bottom() + 6)}.get(port, QPointF(r.left() - 6, r.center().y()))
            out.append((port, at, {"mask": "#4aa8e8", "fg": "#5ad06a"}.get(port, "#f5c400")))
        return out

    def _out(self, n):
        r = self._rect(n)
        return QPointF(r.right() + 6, r.center().y())

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(T.PANEL))
        p.setPen(QPen(QColor("#202024"), 1))
        o = self._map(0, 0)
        for x in range(int(o.x() % 82), self.width(), 82):
            p.drawLine(x, 0, x, self.height())
        for y in range(int(o.y() % 54), self.height(), 54):
            p.drawLine(0, y, self.width(), y)
        if not self.g:
            p.setPen(QColor(T.DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Pune playheadul pe un clip ca să-i deschizi compoziția.")
            return
        by = {n["id"]: n for n in self.g["nodes"]}
        for e in self.g["edges"]:
            a, (_, b, col) = self._out(by[e["src"]]), next(q for q in self._ports(by[e["dst"]]) if q[0] == e["port"])
            self._wire(p, a, b, "#ff6a5a" if e == self._over else col)
        d = self._drag
        if d and d["kind"] == "wire":
            self._wire(p, d["a"], d["q"], "#ffffff")
        nm = names(self.g)
        f = p.font()
        f.setPixelSize(max(8, int(11 * self.zoom)))
        p.setFont(f)
        for n in self.g["nodes"]:
            r, on = self._rect(n), n.get("on", True)
            sel = n["id"] == self.sel
            for _, q, col in self._ports(n):
                p.setPen(QPen(QColor("#101012"), 1))
                p.setBrush(QColor(col))
                p.drawPolygon(QPolygonF([q + QPointF(-4, -4), q + QPointF(4, 0), q + QPointF(-4, 4)]))
            if n["type"] != "out":
                q = self._out(n)
                p.setBrush(QColor("#f0f0f2" if sel else "#9c9ca2"))
                p.drawRect(QRectF(q.x() - 3.5, q.y() - 3.5, 7, 7))
            p.setPen(QPen(QColor(T.RED if sel else "#101012"), 1.4))
            p.setBrush(QColor("#3a3a41" if on else "#2b2b30"))
            p.drawRoundedRect(r, 3, 3)
            p.fillRect(QRectF(r.left() + 2, r.bottom() - 2.4, r.width() - 4, 1.8), QColor(COLORS.get(n["type"], "#c98a4a") if on else "#4a4a50"))
            p.setPen(QColor("#ff5a4a" if sel else T.TEXT if on else "#6a6a71"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, p.fontMetrics().elidedText(nm[n["id"]], Qt.TextElideMode.ElideRight, int(r.width() - 8)))
            if n["id"] in self.shown.values():            # cele două puncte: în ce viewer se vede
                box = QRectF(r.left() + 6, r.bottom() + 1, 20, 9)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#0c0c0e"))
                p.drawRoundedRect(box, 2, 2)
                for k in (1, 2):
                    p.setBrush(QColor("#ffffff" if self.shown[k] == n["id"] else "#55555c"))
                    p.drawEllipse(QPointF(box.left() + 5.5 + (k - 1) * 9, box.center().y()), 2, 2)

    @staticmethod
    def _wire(p, a, b, col):
        path = QPainterPath(a)
        path.lineTo(b)
        for w, c in ((3.4, "#101012"), (1.8, col)):
            p.setPen(QPen(QColor(c), w))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

    def _wire_at(self, q):
        """Firul de sub mouse, dacă nu e un nod acolo."""
        if not self.g or self._at(q):
            return None
        by = {n["id"]: n for n in self.g["nodes"]}
        for e in self.g["edges"]:
            b = next(at for port, at, _ in self._ports(by[e["dst"]]) if port == e["port"])
            if nv.near(self._out(by[e["src"]]), b, q):
                return e
        return None

    def _at(self, q):
        return next((n for n in reversed(self.g["nodes"]) if self._rect(n).contains(q)), None)

    def mousePressEvent(self, e):  # noqa: N802
        if not self.g:
            return
        q = e.position()
        if e.button() == Qt.MouseButton.MiddleButton:
            self._drag = {"kind": "pan", "q": q}
            return
        for n in self.g["nodes"]:
            if n["type"] != "out" and (self._out(n) - q).manhattanLength() < 10:
                self._drag = {"kind": "wire", "src": n["id"], "a": self._out(n), "q": q, "cut": None}
                return
            for port, at, _ in self._ports(n):
                if (at - q).manhattanLength() < 9:
                    old = next((x for x in self.g["edges"] if x["dst"] == n["id"] and x["port"] == port), None)
                    if old:                                  # tragi firul din intrare: îl scoți sau îl muți
                        self._drag = {"kind": "wire", "src": old["src"], "a": self._out(nv.get(self.g, old["src"])), "q": q, "cut": old}
                    return
        cut = self._wire_at(q) if e.button() == Qt.MouseButton.LeftButton else None
        if cut:                                                # clic pe fir: se desface, ca în Resolve
            self.g["edges"].remove(cut)
            self._over = None
            self.changed.emit()
            self.update()
            return
        n = self._at(q)
        if n:
            self.sel = n["id"]
            self.selected.emit(n["id"])
            if e.button() == Qt.MouseButton.LeftButton:
                x, y = self._world(q)
                self._drag = {"kind": "move", "n": n, "dx": n["x"] - x, "dy": n["y"] - y, "moved": False}
        elif e.button() == Qt.MouseButton.LeftButton:
            self._drag = {"kind": "pan", "q": q}
        self.update()

    def mouseMoveEvent(self, e):  # noqa: N802
        d, q = self._drag, e.position()
        if not d:
            over = self._wire_at(q)
            if over != self._over:
                self._over = over
                self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
                self.update()
            return
        if d["kind"] == "pan":
            self.pan += (q - d["q"]) / self.zoom
            d["q"] = q
        elif d["kind"] == "move":
            x, y = self._world(q)
            d["n"]["x"], d["n"]["y"], d["moved"] = round(x + d["dx"], 1), round(y + d["dy"], 1), True
        else:
            d["q"] = q
        self.update()

    def mouseReleaseEvent(self, e):  # noqa: N802
        d, self._drag = self._drag, None
        if d and d["kind"] == "move" and d["moved"]:
            self.changed.emit()
        elif d and d["kind"] == "wire":
            q, to = e.position(), None
            for n in self.g["nodes"]:
                ports = self._ports(n)
                hit = next((port for port, at, _ in ports if (at - q).manhattanLength() < 16), None)
                if not hit and ports and self._rect(n).contains(q):            # lăsat pe nod: prima intrare liberă
                    busy = {x["port"] for x in self.g["edges"] if x["dst"] == n["id"]}
                    hit = next((port for port, *_ in ports if port not in busy), ports[0][0])
                if hit and n["id"] != d["src"]:
                    to = (n["id"], hit)
            before = copy.deepcopy(self.g["edges"])
            if d["cut"]:
                self.g["edges"].remove(d["cut"])
            if to:
                self.g["edges"] = [x for x in self.g["edges"] if (x["dst"], x["port"]) != to] + [nv.edge(d["src"], *to)]
            if self.g["edges"] != before:
                self.changed.emit()
        self.update()

    def wheelEvent(self, e):  # noqa: N802
        self.zoom = min(max(self.zoom * 1.0012 ** e.angleDelta().y(), .3), 2.2)
        self.update()

    def act(self, what, arg=None):
        n = nv.get(self.g, self.sel) if self.g else None
        if what == "add" and self.g:
            self.sel = add(self.g, arg, self.sel)
            self.selected.emit(self.sel)
        elif what == "delete" and n and n["type"] not in ("in", "out"):
            back = next((x["src"] for x in self.g["edges"] if x["dst"] == n["id"]), "in")
            remove(self.g, n["id"])
            self.sel = back
            self.selected.emit(back)
        elif what == "toggle" and n and n["type"] not in ("in", "out"):
            n["on"] = not n.get("on", True)
        else:
            return
        self.changed.emit()
        self.update()

    def keyPressEvent(self, e):  # noqa: N802
        if e.text() in ("1", "2") and self.g:
            self.view.emit(self.sel, int(e.text()))
        else:
            super().keyPressEvent(e)

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        n = self._at(e.position()) if self.g else None
        if n:
            self.view.emit(n["id"], 1)
        else:
            self.fit()

    def contextMenuEvent(self, e):  # noqa: N802
        if not self.g:
            return
        n, m = self._at(QPointF(e.pos())), QMenu(self)
        if n:
            self.sel = n["id"]
            self.selected.emit(n["id"])
            m.addAction("View on Left (1)", lambda: self.view.emit(n["id"], 1))
            m.addAction("View on Right (2)", lambda: self.view.emit(n["id"], 2))
            if n["type"] not in ("in", "out"):
                m.addSeparator()
                m.addAction("Enable / Pass Through (Ctrl+P)", lambda: self.act("toggle"))
                m.addAction("Delete", lambda: self.act("delete"))
            m.addSeparator()
        tools_menu(m, self)
        m.exec(e.globalPos())


def tools_menu(m, graph):
    for cat, ks in MENU:
        s = m.addMenu(cat)
        for k in ks:
            s.addAction(FX_NAMES[k] if k != "window" else "Ellipse", lambda k=k: graph.act("add", k))


class Pic(QWidget):
    """Un viewer din Fusion: imaginea unui nod."""

    def __init__(self):
        super().__init__()
        self.img, self.note = None, ""
        self.setMinimumSize(160, 90)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#1a1a1c"))
        if self.img is not None:
            w, h = self.img.width(), self.img.height()
            k = min(self.width() / w, self.height() / h)
            p.drawImage(QRectF((self.width() - w * k) / 2, (self.height() - h * k) / 2, w * k, h * k), self.img)
        if self.note:
            p.setPen(QColor("#c9c9ce"))
            p.drawText(self.rect().adjusted(8, 6, -8, -6), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, self.note)


class Ruler(QWidget):
    """Rigla în cadre a clipului."""
    seek = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(32)
        self.n, self.f = 1, 0

    def _x(self, f):
        return 6 + f / max(self.n, 1) * (self.width() - 14)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T.HEAD))
        step = next((s for s in (1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 5000) if s / max(self.n, 1) * self.width() > 42), 10000)
        for f in range(0, self.n + 1, step):
            x = self._x(f)
            p.setPen(QColor("#6a6a71"))
            p.drawLine(QPointF(x, 6), QPointF(x, 26))
            p.setPen(QColor(T.DIM))
            p.drawText(QPointF(x + 4, 20), str(f))
        p.setPen(QPen(QColor("#e8a33d"), 1.4))
        for f in (0, self.n):
            p.drawLine(QPointF(self._x(f), 3), QPointF(self._x(f), 29))
        p.setPen(QPen(QColor(T.RED), 2))
        p.drawLine(QPointF(self._x(self.f), 0), QPointF(self._x(self.f), 32))

    def mousePressEvent(self, e):  # noqa: N802
        self.seek.emit(round(min(max((e.position().x() - 6) / max(self.width() - 14, 1), 0), 1) * self.n))

    mouseMoveEvent = mousePressEvent  # noqa: N815


class ToolInspector(Inspector):
    """Inspectorul din Fusion: parametrii nodului ales."""

    def __init__(self):
        super().__init__()
        self.node = "in"
        self.layout().itemAt(1).widget().hide()

    def load(self, kind, i, tl, assets, t):
        self.kind, self.i, self.tl, self.assets, self.t, self.linked = kind, i, tl, assets, t, False
        x = self.x
        n = next((n for n in x.fusion.nodes if n.id == self.node), None) if x and x.fusion else None
        sig = (i, self.node, n.type if n else "", n.on if n else 0, tuple(assets))
        self.name.setText("Inspector")
        if sig != self._sig:
            self._sig, self.sections = sig, []
            self.area.setWidget(self._tool(x, n))
        if n:
            self.refresh(t)

    def _tool(self, x, n):
        w = QWidget(objectName="panel")
        self.page = QVBoxLayout(w)
        self.page.setContentsMargins(0, 0, 0, 0)
        self.page.setSpacing(0)
        if n is None or n.type in ("in", "out"):
            text = "Niciun clip sub playhead." if not x else "Ieșirea compoziției: ce ajunge aici se vede în montaj." if self.node == "out" else \
                "MediaIn1 e clipul de pe timeline. Alege o unealtă din bară ca s-o pui după el."
            lab = QLabel(text, objectName="dim", wordWrap=True)
            lab.setContentsMargins(16, 16, 16, 0)
            self.page.addWidget(lab)
        else:
            s = self._add(names(x.fusion.model_dump())[n.id], (n.on, lambda _: self.edit.emit("@fusion", {"what": "toggle"})), red=True,
                          extra=(tool("trash", "șterge nodul (Delete)", 15, fn=lambda: self.edit.emit("@fusion", {"what": "delete"})),))
            node_rows(s, "fus", n)
            if not s.rows and not any(v.get("text") for v in CATALOG[n.type]["params"].values()):
                s.lay.addWidget(QLabel("Unealta asta n-are reglaje.", objectName="dim"))
        self.page.addStretch()
        return w


class FusionPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.cid, self._busy, self._again, self._bad = win, None, set(), set(), None
        self.graph, self.ruler, self.pics = Graph(), Ruler(), {1: Pic(), 2: Pic()}
        self.inspector, self.keys = ToolInspector(), Keyframes()
        self.graph.changed.connect(self.save)
        self.graph.selected.connect(self._pick)
        self.graph.view.connect(self._view)
        self.ruler.seek.connect(lambda f: self.cid and win.player.seek(self._start() + (f + .01) / win.player.tl.fps))
        self.labels = {}
        views = QSplitter()
        views.setHandleWidth(1)
        self.boxes = {}
        for k in (1, 2):
            self.labels[k] = QLabel("", objectName="dim")
            box = QWidget(objectName="panel")
            lay = QVBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(head("", self.labels[k]) if k == 1 else head("", self.labels[k], tool("single", "un viewer / două viewere", 17, fn=lambda: self.boxes[1].setVisible(self.boxes[1].isHidden()))))
            lay.addWidget(self.pics[k], 1)
            views.addWidget(box)
            self.boxes[k] = box
        self.now = QLabel("0.0")
        self.end = QLabel("0.0", objectName="dim")
        foot = QWidget(objectName="head")
        foot.setFixedHeight(34)
        row = QHBoxLayout(foot)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(12)
        row.addWidget(self.end)
        row.addStretch()
        self.play = tool("play", "Play (Space)", 18, check=True, off="#b9b9be")
        for w, fn in ((tool("prev", "începutul clipului", 18, off="#b9b9be"), lambda: self.ruler.seek.emit(0)), (tool("rev", "redare înapoi (J)", 16, off="#b9b9be"), lambda: win._shuttle(-1)),
                      (tool("stop", "Stop (K)", 16, off="#b9b9be"), lambda: win.player and win.player.pause()), (self.play, win.toggle_play),
                      (tool("next", "sfârșitul clipului", 18, off="#b9b9be"), lambda: self.ruler.seek.emit(max(self.ruler.n - 1, 0)))):
            w.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(w)
        row.addStretch()
        row.addWidget(self.now)
        bar = QWidget(objectName="head")
        bar.setFixedHeight(48)
        row = QHBoxLayout(bar)
        row.setSpacing(14)
        row.addStretch()
        for g, rows in enumerate(TOOLS):
            if g:
                f = QWidget(objectName="vsep")
                f.setFixedSize(1, 26)
                row.addWidget(f)
            for k, ic, tip in rows:
                row.addWidget(tool(ic, tip, 21, fn=lambda _=False, k=k: self.graph.act("add", k)))
        f = QWidget(objectName="vsep")
        f.setFixedSize(1, 26)
        row.addWidget(f)
        more = tool("plus", "Select Tool: toate uneltele (Shift+Space)", 17, fn=self.select_tool)
        self.more = more
        row.addWidget(more)
        row.addStretch()
        nodes = QWidget(objectName="panel")
        lay = QVBoxLayout(nodes)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(head("Nodes", tool("zoomfit", "toate nodurile (dublu-clic pe gol)", 17, fn=self.graph.fit),
                           tool("trash", "șterge toată compoziția clipului", 15, fn=lambda: self.cid and win.do("set_fusion", cid=self.cid, graph=None))))
        lay.addWidget(self.graph, 1)
        self.nodes_box = nodes
        low = QSplitter()
        low.setHandleWidth(1)
        low.addWidget(nodes)
        low.addWidget(self.keys)
        low.setSizes([800, 700])
        self.keys.setVisible(False)
        top = QWidget()
        lay = QVBoxLayout(top)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(views, 1)
        for w in (self.ruler, foot, bar):
            lay.addWidget(w)
        left = QSplitter(Qt.Orientation.Vertical)
        left.setHandleWidth(1)
        left.addWidget(top)
        left.addWidget(low)
        left.setSizes([620, 300])
        left.setChildrenCollapsible(False)
        full = QSplitter()
        full.setHandleWidth(1)
        full.addWidget(left)
        full.addWidget(self.inspector)
        full.setStretchFactor(0, 1)
        full.setSizes([1500, 420])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(full)
        self.wait = QTimer(self, singleShot=True, interval=60)
        self.wait.timeout.connect(self._ask)

    def select_tool(self):
        m = QMenu(self)
        tools_menu(m, self.graph)
        m.exec(self.more.mapToGlobal(self.more.rect().topLeft()))

    def _start(self):
        pl = self.win.player
        return pl.starts[next(i for i, c in enumerate(pl.tl.clips) if c.id == self.cid)]

    def _clip(self):
        pl = self.win.player
        return next((c for c in pl.tl.clips if c.id == self.cid), None) if pl else None

    def load(self, cid):
        """Clipul de sub playhead, ca în Resolve."""
        fresh = cid != self.cid
        self.cid = cid
        c = self._clip()
        if not c:
            self.graph.g = None
            self.graph.update()
            self.inspector.load("", "", None, {}, 0)
            return
        self.graph.load(comp_of(c))
        if fresh:
            self.graph.sel, self.inspector.node = "in", "in"
            QTimer.singleShot(0, self.graph.fit)
        self.ruler.n = max(1, round(c.duration * self.win.player.tl.fps))
        self.end.setText(f"{self.ruler.n:.1f}")
        self.tick()
        self._panels()

    def _panels(self):
        pl = self.win.player
        self.inspector.node = self.graph.sel
        self.inspector.load("clip", self.cid, pl.tl, self.win.p.s.assets, pl.shown)
        self.keys.track.load("clip", self.cid, pl.tl, pl.shown)

    def tick(self):
        """Playheadul s-a mutat."""
        pl = self.win.player
        if not self._clip():
            return
        self.ruler.f = min(max(int((pl.shown - self._start()) * pl.tl.fps + .01), 0), self.ruler.n)
        self.now.setText(f"{self.ruler.f:.1f}")
        self.ruler.update()
        self.inspector.refresh(pl.shown)
        self.keys.track.t = pl.shown
        self.keys.track.update()
        if not pl.playing:
            self.wait.start()

    def _pick(self, i):
        self.graph.sel = i
        if self._clip():
            self._panels()

    def _view(self, i, k):
        self.graph.shown[k] = "" if k == 1 and self.graph.shown[1] == i else i
        self.graph.update()
        self._ask()

    def save(self):
        r = self.win.do("set_fusion", cid=self.cid, graph=self.graph.g)
        if r is None and self.win.player:            # graf refuzat (ciclu): revine cel salvat
            self.load(self.cid)

    def show_frame(self, f):
        if self.win.player.playing:
            self.pics[2].img = to_image(f.base)
            self.pics[2].update()

    def _ask(self):
        pl, c = self.win.player, self._clip()
        if not c or pl.playing or self.win.page != "Fusion":
            return
        g = c.fusion.model_dump() if c.fusion else empty()
        nm = names(g)
        for k in (1, 2):
            i = self.graph.shown[k]
            self.labels[k].setText(nm.get(i, ""))
            if not i:
                self.pics[k].img, self.pics[k].note = None, "Apasă 1 pe un nod ca să-l vezi aici."
                self.pics[k].update()
            elif k in self._busy:
                self._again.add(k)
            else:
                self._busy.add(k)
                self._render(k, i, g, c.id, pl.shown - self._start(), self.win.p.dir.name)

    def _render(self, k, i, g, cid, dt, name):
        from .media import PROXY_SIDE

        c, tl = self._clip(), self.win.player.tl
        src = None if c.split or c.angle else self.win.lib.source(tl, c.asset, c.src_at(min(max(dt, 0), c.body - .02)))
        proxy = (*src, PROXY_SIDE) if src else None

        def work():
            from PySide6.QtGui import QImage

            from ..project import Project

            return QImage.fromData(Project(name).clip_frame(cid, dt, graph=g, view=None if i == "out" else i, max_side=1000, proxy=proxy, fusion=True))

        def then(img, err):
            self._busy.discard(k)
            q = self.pics[k]
            if err is None:
                q.img, q.note = img, ""
            else:
                q.note = str(err).strip().splitlines()[-1][:200]
            q.update()
            if k in self._again:
                self._again.discard(k)
                self._ask()

        self.win.bus.run(work, then)

