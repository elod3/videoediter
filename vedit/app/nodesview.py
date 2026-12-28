"""Editorul de noduri al paginii Color și operațiile pe graful clipului (Clip.nodes)."""
from __future__ import annotations

import copy

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QInputDialog, QMenu, QWidget

from .. import grade
from ..nodes import CATALOG
from . import theme as T
from .icons import pixmap

NW, NH, GAP = 98, 74, 134


# ---------------- graful (dict-uri, ca în project.json) ----------------
def graph_of(clip) -> dict:
    """Graful clipului; fără graf, unul cu un singur corector gol, ca la un clip nou în Resolve."""
    if clip.nodes and clip.nodes.nodes:
        return clip.nodes.model_dump()
    return {"nodes": [node("in", "in"), node("out", "out"), node("g1", "grade")],
            "edges": [edge("in", "g1"), edge("g1", "out")]}


def node(i, kind, params=None):
    return {"id": i, "type": kind, "params": params or {}, "anim": {}, "x": 0.0, "y": 0.0}


def edge(a, b, port="in"):
    return {"src": a, "dst": b, "port": port}


def get(g, i):
    return next((n for n in g["nodes"] if n["id"] == i), None)


def chain(g) -> list[str]:
    """Nodurile de la intrare la ieșire, pe firul principal (la merge: fundalul)."""
    feeds = {(e["dst"], e["port"]): e["src"] for e in g["edges"]}
    kinds = {n["id"]: n["type"] for n in g["nodes"]}
    out, i = [], next(k for k, t in kinds.items() if t == "out")
    while i and kinds[i] != "in":
        if kinds[i] != "out":
            out.append(i)
        i = feeds.get((i, "in")) or feeds.get((i, "bg"))
    return out[::-1]


def is_empty(g) -> bool:
    return all(n["type"] in ("in", "out") or (n["type"] == "grade" and not n["params"]) for n in g["nodes"]) and len(g["nodes"]) <= 3


def live_stages(g):
    """Treptele pentru placa video + ce nu se poate arăta live (se vede doar în cadrul exact)."""
    ids, off = chain(g), []
    run, stages, owner = [], [], []
    for i in ids:
        n = get(g, i)
        if n["type"] != "grade" or n["anim"]:
            off.append(CATALOG[n["type"]]["label"])
            continue
        if grade.val(n["params"], "q_blur") and grade.val(n["params"], "q_on"):
            off.append("blur pe cheie")
        run.append((i, n["params"]))
    for i, p in run:
        if grade.neutral(p) and not (grade.keyed(p) and grade.val(p, "on")):
            continue
        if stages and not grade.keyed(p) and not grade.keyed(stages[-1][-1]):
            stages[-1].append(p)
            owner[-1].append(i)
        else:
            stages.append([p])
            owner.append([i])
    if len(ids) != len(g["nodes"]) - 2:
        off.append("ramuri paralele")
    return stages, owner, off


def insert_after(g, after: str | None, kind="grade", params=None) -> str:
    k = 1
    while get(g, f"g{k}"):
        k += 1
    i = f"g{k}"
    ids = chain(g)
    src = after if after in ids else ids[-1] if ids else next(n["id"] for n in g["nodes"] if n["type"] == "in")
    for e in g["edges"]:
        if e["src"] == src:
            e["src"] = i
    g["nodes"].append(node(i, kind, copy.deepcopy(params)))
    g["edges"].append(edge(src, i))
    return i


def remove(g, i: str) -> None:
    src = next((e["src"] for e in g["edges"] if e["dst"] == i and e["port"] in ("in", "bg")), None)
    g["edges"] = [{**e, "src": src} if e["src"] == i else e for e in g["edges"] if e["dst"] != i]
    g["edges"] = [e for e in g["edges"] if e["src"]]
    g["nodes"] = [n for n in g["nodes"] if n["id"] != i]


def layout(g) -> dict[str, tuple[int, int]]:
    """Coloana = distanța de la intrare; rândul desparte ramurile."""
    feeds: dict[str, list[str]] = {}
    for e in g["edges"]:
        feeds.setdefault(e["dst"], []).append(e["src"])
    col: dict[str, int] = {}

    def depth(i):
        if i not in col:
            col[i] = 0
            col[i] = 1 + max((depth(j) for j in feeds.get(i, [])), default=-1)
        return col[i]

    main = set(chain(g))
    rows: dict[int, int] = {}
    pos = {}
    for n in sorted(g["nodes"], key=lambda n: (n["id"] not in main and n["type"] not in ("in", "out"))):
        c = depth(n["id"])
        pos[n["id"]] = (c, rows.get(c, 0))
        rows[c] = rows.get(c, 0) + 1
    return pos


class NodeView(QWidget):
    selected = Signal(str)
    action = Signal(str, str)     # (ce, nodul)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(200, 90)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.g, self.sel, self.zoom, self.hand = None, None, 1.0, False
        self.pics: dict[str, QImage] = {}          # imaginea care iese din fiecare nod
        self.pan, self._last = QPointF(0, 0), None

    def load(self, g, sel):
        self.g, self.sel = g, sel
        self.update()

    def _rects(self) -> dict[str, QRectF]:
        """Ca în Resolve: lanțul pornește din stânga sus, intrarea și ieșirea stau pe margini, la mijloc."""
        if not self.g:
            return {}
        pos = layout(self.g)
        inner = [c for i, (c, _) in pos.items() if get(self.g, i)["type"] not in ("in", "out")]
        n = max(inner, default=1)
        k = max(.45, min(1.0, (self.width() - 60) / (n * GAP + 6))) * self.zoom
        top, mid = max(24.0, self.height() * .17), self.height() * .56
        out = {}
        for i, (c, r) in pos.items():
            kind = get(self.g, i)["type"]
            if kind in ("in", "out"):
                out[i] = QRectF((17 if kind == "in" else self.width() - 17) - 7, mid - 12, 14, 24)
            else:
                out[i] = QRectF(50 + (c - 1) * GAP * k + self.pan.x(), top + r * (NH + 44) * k + self.pan.y(), NW * k, NH * k)
        return out

    @staticmethod
    def _marks(q):
        """Uneltele folosite în nod, ca iconițe sub miniatură."""
        used = {k for k, v in q.items() if v != grade.PARAMS.get(k, {}).get("def")}
        wheel = any(k.split("_")[0] in ("lift", "gamma", "gain", "offset") for k in used)
        tone = used & {"temp", "tint", "contrast", "pivot", "boost", "shad", "high", "sat", "hue", "lummix"}
        return [n for n, ok in (("bars", tone), ("wheels", wheel), ("mixer", any(k.startswith("mx_") for k in used)),
                                ("curves", used & {*grade.CURVES, *grade.HUE_CURVES}), ("picker", grade.val(q, "q_on")),
                                ("window", grade.val(q, "w_shape") != "none"), ("key", grade.val(q, "key") < 1)) if ok]

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(T.PANEL))
        p.setPen(QPen(QColor("#232328"), 1))
        for x in range(56, self.width(), 84):
            p.drawLine(x, 0, x, self.height())
        for y in range(25, self.height(), 55):
            p.drawLine(0, y, self.width(), y)
        if not self.g:
            p.setPen(QColor(T.DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Niciun clip sub playhead")
            return
        R = self._rects()
        up = lambda r: r.top() + r.height() * .3  # noqa: E731
        low = lambda r: r.top() + r.height() * .73  # noqa: E731
        ends = {n["id"] for n in self.g["nodes"] if n["type"] in ("in", "out")}
        for e in self.g["edges"]:
            a, b, mask = R[e["src"]], R[e["dst"]], e["port"] == "mask"
            s = QPointF(a.right() + (0 if e["src"] in ends else 10), a.center().y() if e["src"] in ends else up(a))
            d = QPointF(b.left() - (0 if e["dst"] in ends else 10), b.center().y() if e["dst"] in ends else low(b) if mask else up(b))
            p.setPen(QPen(QColor("#4aa8e8" if mask else "#8a8a8e"), 1.5))
            p.drawLine(s, d)
        num = {i: k + 1 for k, i in enumerate(chain(self.g))}
        for n in self.g["nodes"]:
            i, r = n["id"], R[n["id"]]
            if i in ends:
                p.setPen(QPen(QColor("#101012"), 1.2))
                p.setBrush(QColor("#38383e"))
                p.drawRoundedRect(r, 3, 3)
                p.setBrush(QColor(T.GREEN))
                p.drawEllipse(r.center(), 4, 4)
                continue
            k = r.width() / NW
            on = n["type"] != "grade" or grade.val(n["params"], "on")
            p.setPen(Qt.PenStyle.NoPen)
            for d in (5, 3, 1):
                p.setBrush(QColor(0, 0, 0, 28))
                p.drawRoundedRect(r.adjusted(-d, -d + 2, d, d + 2), 5, 5)
            p.setPen(QPen(QColor(T.RED if i == self.sel else "#121214"), 1.6))
            p.setBrush(QColor(T.ROW))
            p.drawRoundedRect(r, 4, 4)
            pic = QRectF(r.left() + 3, r.top() + 3, r.width() - 6, 46 * k)
            p.fillRect(pic, QColor("#000000"))
            t = self.pics.get(i)
            if t and n["type"] == "grade":
                z = min(pic.width() / t.width(), pic.height() / t.height())
                w, h = t.width() * z, t.height() * z
                if grade.val(n["params"], "w_shape") != "none" or grade.val(n["params"], "q_on"):
                    p.fillRect(pic, QColor("#808080"))
                p.setOpacity(1 if on else 0.25)
                p.drawImage(QRectF(pic.center().x() - w / 2, pic.center().y() - h / 2, w, h), t)
                p.setOpacity(1)
            elif n["type"] != "grade":
                p.setPen(QColor(T.TEXT))
                p.drawText(pic, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, CATALOG[n["type"]]["label"])
            p.fillRect(QRectF(pic.left(), pic.bottom() + 3, pic.width(), 2), QColor("#7f9fc8" if on else "#4a4a50"))
            for y, col in ((up(r), T.GREEN), (low(r), "#29a8f0")):
                p.setPen(QPen(QColor("#121214"), 1))
                p.setBrush(QColor(col))
                p.drawPolygon(QPolygonF([QPointF(r.left() - 11, y - 4), QPointF(r.left() - 3, y), QPointF(r.left() - 11, y + 4)]))
                p.drawRect(QRectF(r.right() + 3, y - 3.5, 7, 7))
            foot = QRectF(r.left() + 9, pic.bottom() + 6, r.width() - 12, r.bottom() - pic.bottom() - 7)
            p.setPen(QColor(T.TEXT if on else T.DIM))
            p.drawText(foot, Qt.AlignmentFlag.AlignVCenter, f"{num[i]:02d}" if i in num else i)
            if n["type"] == "grade":
                x = foot.left() + 21
                for m in self._marks(n["params"]):
                    if x < r.right() - 12:
                        p.drawPixmap(QPointF(x, foot.center().y() - 6.5), pixmap(m, "#e8e8ea" if on else "#66666c", 13, self.devicePixelRatioF(), T.ROW))
                    x += 15

    def _hit(self, q):
        return next((i for i, r in self._rects().items() if r.contains(q) and get(self.g, i)["type"] not in ("in", "out")), None)

    def mousePressEvent(self, e):  # noqa: N802
        i = self._hit(e.position()) if self.g else None
        if i and not self.hand:
            self.selected.emit(i)
        elif e.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._last = e.position()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._last is not None:
            self.pan += e.position() - self._last
            self._last = e.position()
            self.update()

    def mouseReleaseEvent(self, _):  # noqa: N802
        self._last = None

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        if self.g and not self._hit(e.position()):
            self.pan, self.zoom = QPointF(0, 0), 1.0
            self.update()

    def wheelEvent(self, e):  # noqa: N802
        self.zoom = min(max(self.zoom * 1.0015 ** e.angleDelta().y(), 0.4), 2.5)
        self.update()

    def contextMenuEvent(self, e):  # noqa: N802
        if not self.g:
            return
        i = self._hit(QPointF(e.pos()))
        m = QMenu(self)
        for text, what in (("Add Serial Node", "add"), *((("Enable / Disable", "toggle"), ("Copy Grade", "copy"), ("Paste Grade", "paste"),
                                                          ("Reset Node", "reset"), ("Delete Node", "delete")) if i else ())):
            m.addAction(text).setData(what)
        fx = m.addMenu("Add Effect Node")
        for k, s in CATALOG.items():
            if s["inputs"] == ["in"] and k not in ("out", "grade") and s["cat"] in ("detaliu", "stil"):
                fx.addAction(s["label"]).setData(f"fx:{k}")
        a = m.exec(e.globalPos())
        if a and a.data():
            self.action.emit(a.data(), i or self.sel or "")


def ask_number(parent, title, label, v, lo, hi):
    x, ok = QInputDialog.getDouble(parent, title, label, v, lo, hi, 3)
    return x if ok else None
