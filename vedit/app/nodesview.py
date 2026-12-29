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
    return out[::-1] if i else []              # fir tăiat: nimic nu ajunge de la intrare la ieșire


def near(a, b, q, far=6.0) -> bool:
    """Punctul `q` e pe segmentul a-b (fără capete, care sunt porturile)."""
    d = b - a
    n = d.x() ** 2 + d.y() ** 2
    if n < 1:
        return False
    k = ((q.x() - a.x()) * d.x() + (q.y() - a.y()) * d.y()) / n
    p = a + d * min(max(k, 0), 1)
    end = 7 / n ** .5
    return end < k < 1 - end and (p.x() - q.x()) ** 2 + (p.y() - q.y()) ** 2 < far ** 2


def is_empty(g) -> bool:
    return all(n["type"] in ("in", "out") or (n["type"] == "grade" and not n["params"]) for n in g["nodes"]) and len(g["nodes"]) <= 3 and (len(g["nodes"]) < 3 or bool(chain(g)))


def live_stages(g):
    """Treptele pentru placa video + ce nu se poate arăta live (se vede doar în cadrul exact)."""
    ids, off = chain(g), []
    run, stages, owner = [], [], []
    for i in ids:
        n = get(g, i)
        if n["type"] != "grade":
            off.append(CATALOG[n["type"]]["label"])
            continue
        if grade.val(n["params"], "q_blur") and grade.val(n["params"], "q_on"):
            off.append("blur pe cheie")
        if grade.temporal(n["params"]):
            off.append("Motion Effects")
        run.append((i, {**n["params"], "_anim": n["anim"]} if n["anim"] else n["params"]))
    for i, p in run:
        if not grade.val(p, "on") or (grade.neutral(p) and not grade.keyed(p)):
            continue
        if stages and not grade.alone(p) and not grade.alone(stages[-1][-1]):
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
    out = next(n["id"] for n in g["nodes"] if n["type"] == "out")
    if all(e["dst"] != out for e in g["edges"]):        # firul spre ieșire era tăiat
        g["edges"].append(edge(i, out))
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
    wired = Signal()              # firele s-au schimbat cu mouse-ul

    def __init__(self):
        super().__init__()
        self.setMinimumSize(200, 90)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.g, self.sel, self.zoom, self.hand = None, None, 1.0, False
        self.pics: dict[str, QImage] = {}          # imaginea care iese din fiecare nod
        self.pan, self._last = QPointF(0, 0), None
        self.hint = "Niciun clip sub playhead"
        self._over, self._pull = None, None        # firul de sub mouse; firul tras: (nodul, capătul)
        self.setMouseTracking(True)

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
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.hint)
            return
        R = self._rects()
        up = lambda r: r.top() + r.height() * .3  # noqa: E731
        low = lambda r: r.top() + r.height() * .73  # noqa: E731
        ends = {n["id"] for n in self.g["nodes"] if n["type"] in ("in", "out")}
        for e in self.g["edges"]:
            hot = e == self._over
            p.setPen(QPen(QColor("#ff6a5a" if hot else "#4aa8e8" if e["port"] == "mask" else "#8a8a8e"), 2.4 if hot else 1.5))
            p.drawLine(self._from(R, e["src"]), self._to(R, e["dst"], e["port"]))
        if self._pull:
            p.setPen(QPen(QColor("#ffffff"), 1.5))
            p.drawLine(self._from(R, self._pull[0]), self._pull[1])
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

    def _end(self, i):
        return get(self.g, i)["type"] in ("in", "out")

    def _from(self, R, i):
        """Portul de ieșire al unui nod."""
        r = R[i]
        return QPointF(r.right(), r.center().y()) if self._end(i) else QPointF(r.right() + 7, r.top() + r.height() * .3)

    def _to(self, R, i, port="in"):
        r = R[i]
        return QPointF(r.left(), r.center().y()) if self._end(i) else QPointF(r.left() - 7, r.top() + r.height() * (.73 if port == "mask" else .3))

    def _wire_at(self, q):
        R = self._rects()
        if any(r.contains(q) for r in R.values()):
            return None
        return next((e for e in self.g["edges"] if near(self._from(R, e["src"]), self._to(R, e["dst"], e["port"]), q)), None)

    def _drop(self, i, q):
        """Firul tras din ieșirea lui `i`, lăsat pe un nod sau pe intrarea lui."""
        R = self._rects()
        hit = next(((n["id"], port) for n in self.g["nodes"] if n["id"] != i for port in CATALOG[n["type"]]["inputs"]
                    if (self._to(R, n["id"], port) - q).manhattanLength() < 16), None)
        hit = hit or next(((n["id"], CATALOG[n["type"]]["inputs"][0]) for n in self.g["nodes"] if n["id"] != i and CATALOG[n["type"]]["inputs"] and R[n["id"]].contains(q)), None)
        if not hit:
            return
        rows = [e for e in self.g["edges"] if (e["dst"], e["port"]) != hit]
        feeds, todo, seen = {}, [i], set()
        for e in rows:
            feeds.setdefault(e["dst"], []).append(e["src"])
        while todo:                                    # un nod nu poate ajunge înapoi în el însuși
            j = todo.pop()
            if j == hit[0]:
                return
            if j not in seen:
                seen.add(j)
                todo += feeds.get(j, [])
        self.g["edges"] = [*rows, edge(i, *hit)]
        self.wired.emit()

    def mousePressEvent(self, e):  # noqa: N802
        i = self._hit(e.position()) if self.g else None
        if self.g and e.button() == Qt.MouseButton.LeftButton and not self.hand:
            R, q = self._rects(), e.position()
            port = next((n["id"] for n in self.g["nodes"] if n["type"] != "out" and (self._from(R, n["id"]) - q).manhattanLength() < 10), None)
            if port:
                self._pull = (port, q)
                return
            cut = self._wire_at(q)
            if cut:                                    # clic pe fir: se desface, ca în Resolve
                self.g["edges"].remove(cut)
                self._over = None
                self.update()
                self.wired.emit()
                return
        if i and not self.hand:
            self.selected.emit(i)
        elif e.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._last = e.position()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._pull:
            self._pull = (self._pull[0], e.position())
            self.update()
            return
        if self._last is None and self.g:
            over = self._wire_at(e.position())
            if over != self._over:
                self._over = over
                self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
                self.update()
        if self._last is not None:
            self.pan += e.position() - self._last
            self._last = e.position()
            self.update()

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._last = None
        if self._pull:
            (i, _), self._pull = self._pull, None
            self._drop(i, e.position())
            self.update()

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
