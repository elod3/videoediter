"""Panoul Keyframes: parametrii selecției, cu pista lor de romburi sau curba parametrului ales."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QMenu, QScrollArea, QVBoxLayout, QWidget

from ..nodes import interp
from . import params as P
from . import theme as T
from .icons import pixmap, tool
from .widgets import head

ROW, LEFT, RULER = 22, 232, 24
DOTS = ("#1f8fff", "#ff5a4a", "#e6e34a", "#b048d8", "#ff7a3c", "#c9562a", "#6a6ae0", "#ff4a9a", "#b98cf0", "#2fb0a0", "#ff9a2a", "#b08a2a", "#ffe04a", "#e6e6ea", "#5ad06a")


class Track(QWidget):
    edit = Signal(str, dict)
    seek = Signal(float)

    def __init__(self, color=False):
        super().__init__()
        self.color = color
        self.kind, self.i, self.tl, self.t = "", "", None, 0.0
        self.shut, self.sel, self.curve, self._drag, self._path = set(), None, False, None, None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.rows = []

    @property
    def x(self):
        return P.find(self.tl, self.kind, self.i) if self.tl else None

    def load(self, kind, i, tl, t):
        if (kind, i) != (self.kind, self.i):
            self.sel = None
        self.kind, self.i, self.tl, self.t = kind, i, tl, t
        self._fill()

    def _fill(self):
        x, self.rows = self.x, []
        n = 0
        for g, items in (P.color_groups(x) if self.color else P.groups(self.kind, x)) if x else []:
            self.rows.append((g, None, [p for p, _ in items], None))
            for path, name in items:
                if g not in self.shut:
                    self.rows.append((g, path, [path], (name, DOTS[n % len(DOTS)])))
                n += 1
        self.setMinimumHeight(RULER + ROW * (len(self.rows) + 1))
        self.update()

    def _span(self):
        s = P.start(self.tl, self.kind, self.x)
        return s, max((self.x.end - s) if self.kind == "title" else self.x.duration, .1)

    def _px(self, t):
        s, d = self._span()
        return LEFT + 10 + (t - s) / d * (self.width() - LEFT - 24)

    def _time(self, px):
        s, d = self._span()
        return s + min(max((px - LEFT - 10) / max(self.width() - LEFT - 24, 1), 0), 1) * d

    def _y(self, k):
        return RULER + ROW * k

    def _curve_box(self):
        return QRectF(LEFT, RULER + 8, self.width() - LEFT - 4, max(self.visibleRegion().boundingRect().bottom() - RULER - 16, 80))

    def _vscale(self, path):
        spec = P.spec(self.x, path)
        vs = [r["v"] for r in P.keys(self.x, path)] or [P.value(self.x, path, 0)]
        lo, hi = min(vs), max(vs)
        pad = max((hi - lo) * .25, min(spec["max"] - spec["min"], 1) * .1, 1e-3)
        return max(lo - pad, spec["min"]), min(hi + pad, spec["max"])

    def _dots(self, skip=()):
        """[(cale, cheia, punct, rândul)]."""
        out = []
        x = self.x
        for k, (_, path, paths, _n) in enumerate(self.rows):
            for p in paths if path or self.rows[k][0] in self.shut else ():
                if p in skip:
                    continue
                for r in P.keys(x, p):
                    out.append((p, r, QPointF(self._px(P.tl_time(self.tl, self.kind, x, r["t"])), self._y(k) + ROW / 2), k))
        if self.curve and self._path:
            b, (lo, hi) = self._curve_box(), self._vscale(self._path)
            out = [(self._path, r, QPointF(self._px(P.tl_time(self.tl, self.kind, x, r["t"])), b.bottom() - (r["v"] - lo) / max(hi - lo, 1e-9) * b.height()), 0)
                   for r in P.keys(x, self._path)]
        return out

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor(T.PANEL))
        p.fillRect(0, 0, LEFT, H, QColor(T.HEAD))
        x = self.x
        if not x or not self.rows:
            p.setPen(QColor(T.DIM))
            p.drawText(self.visibleRegion().boundingRect(), Qt.AlignmentFlag.AlignCenter, "Schimbă ceva în nod: parametrul apare aici, cu romb de keyframe." if self.color else "Alege un clip sau un titlu de pe timeline.")
            return
        kt, eps = P.key_time(self.tl, self.kind, x, self.t), .6 / self.tl.fps
        s, d = self._span()
        p.setPen(QColor("#dcdce0"))
        p.drawText(QRectF(10, 0, LEFT, RULER), Qt.AlignmentFlag.AlignVCenter, "Parameters")
        p.fillRect(0, RULER - 1, W, 1, QColor(T.LINE))
        for j in range(41):
            xx = LEFT + 10 + j / 40 * (W - LEFT - 24)
            p.setPen(QColor("#6a6a71" if j % 10 == 0 else "#45454c"))
            p.drawLine(QPointF(xx, 0), QPointF(xx, 13 if j % 10 == 0 else 6))
        for k, (g, path, paths, look) in enumerate(self.rows):
            y = self._y(k)
            if path == self._path and path:
                p.fillRect(QRectF(0, y, LEFT, ROW), QColor("#2f2f35"))
            if not self.curve:
                p.setPen(QPen(QColor("#36363c"), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(LEFT, y + ROW / 2), QPointF(W, y + ROW / 2))
            p.fillRect(QRectF(0, y + ROW - 1, LEFT, 1), QColor("#17171a"))
            if path:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(look[1]))
                p.drawEllipse(QPointF(42, y + ROW / 2), 3.6, 3.6)
                p.setPen(QColor(T.TEXT))
                p.drawText(QRectF(54, y, 104, ROW), Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(look[0], Qt.TextElideMode.ElideRight, 104))
            else:
                p.drawPixmap(QPointF(20, y + 5), pixmap("right" if g in self.shut else "chevron", "#a0a0a5", 12, self.devicePixelRatioF()))
                p.setPen(QColor("#dcdce0"))
                p.drawText(QRectF(38, y, 120, ROW), Qt.AlignmentFlag.AlignVCenter, g)
            ks = [r for q in paths for r in P.keys(x, q)]
            here = any(abs(r["t"] - kt) <= eps for r in ks)
            col = QColor("#c9c9cd" if ks else "#6a6a71")
            p.setPen(QPen(col, 1.3))
            for sx in (-1, 1):
                cx = 181 + sx * 13
                p.drawPolyline([QPointF(cx - 2 * sx, y + 7), QPointF(cx + 1.5 * sx, y + 11), QPointF(cx - 2 * sx, y + 15)])
            self._diamond(p, QPointF(181, y + 11), 3.4, T.RED if here else col)
            p.drawPixmap(QPointF(210, y + 4), pixmap("reset", "#a0a0a5", 14, self.devicePixelRatioF()))
        p.setClipRect(LEFT, 0, W - LEFT, H)
        if self.curve and self._path:
            self._draw_curve(p)
        many = set()
        if not self.curve:                                # sute de chei (Tracker): o bandă, nu sute de romburi pe cadru
            for k, (_, path, _, look) in enumerate(self.rows):
                ks = P.keys(x, path) if path else ()
                if len(ks) > 120:
                    many.add(path)
                    a, b = (self._px(P.tl_time(self.tl, self.kind, x, r["t"])) for r in (ks[0], ks[-1]))
                    p.fillRect(QRectF(a, self._y(k) + ROW / 2 - 3, max(b - a, 2), 6), QColor(look[1]))
        for path, r, q, _k in self._dots(many):
            self._diamond(p, q, 4.4, "#ffffff" if self.sel == (path, r["t"]) else next((lk[1] for _, pp, _, lk in self.rows if pp == path), "#c9c9cd"))
        px = self._px(self.t)
        if s <= self.t <= s + d + 1e-3:
            p.setPen(QPen(QColor(T.RED), 1.5))
            p.drawLine(QPointF(px, 4), QPointF(px, H))
            p.setBrush(QColor(T.RED))
            p.drawRect(QRectF(px - 5, 0, 10, 7))

    @staticmethod
    def _diamond(p, q, s, col):
        p.save()
        p.translate(q)
        p.rotate(45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(col))
        p.drawRect(QRectF(-s * .72, -s * .72, s * 1.44, s * 1.44))
        p.restore()

    def _draw_curve(self, p):
        b, (lo, hi) = self._curve_box(), self._vscale(self._path)
        rows = [(r["t"], r["v"], r.get("ease", "smooth")) for r in P.keys(self.x, self._path)]
        p.setPen(QColor(T.DIM))
        for f in (0, .5, 1):
            y = b.bottom() - f * b.height()
            p.setPen(QColor("#36363c"))
            p.drawLine(QPointF(b.left(), y), QPointF(b.right(), y))
            p.setPen(QColor(T.DIM))
            p.drawText(QPointF(b.left() + 4, y - 3), f"{lo + f * (hi - lo):.2f}")
        if not rows:
            p.drawText(b, Qt.AlignmentFlag.AlignCenter, "Pune un keyframe ca să vezi curba.")
            return
        pts = []
        for xx in range(int(b.left()) + 10, int(b.right()) - 8, 2):
            v = interp(rows, P.key_time(self.tl, self.kind, self.x, self._time(xx)))
            pts.append(QPointF(xx, b.bottom() - (v - lo) / max(hi - lo, 1e-9) * b.height()))
        p.setPen(QPen(QColor(next((lk[1] for _, pp, _, lk in self.rows if pp == self._path), "#ffffff")), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(pts)

    # ---------- mouse ----------
    def _near(self, q):
        return next(((path, r) for path, r, at, _ in self._dots() if (at - q).manhattanLength() < 8), None)

    def _send(self, fn, **kw):
        self.edit.emit("param", {"fn": fn, "kind": self.kind, "i": self.i, **kw})

    def mousePressEvent(self, e):  # noqa: N802
        q = e.position()
        if not self.x or not self.rows:
            return
        k = int((q.y() - RULER) // ROW)
        if q.x() < LEFT:
            if not 0 <= k < len(self.rows) or q.y() < RULER:
                return
            g, path, paths, _ = self.rows[k]
            if 160 < q.x() < 174 or 188 < q.x() < 202:
                t = P.neighbour(self.tl, self.kind, self.i, paths, self.t, -1 if q.x() < 181 else 1)
                if t is not None:
                    self.seek.emit(t)
            elif 174 <= q.x() <= 188:
                self._send("key", paths=paths, t=self.t)
            elif q.x() > 204:
                self._send("reset", paths=paths)
            elif path:
                self._path = path
                self.update()
            else:
                self.shut ^= {g}
                self._fill()
            return
        hit = self._near(q)
        if hit and e.button() == Qt.MouseButton.RightButton:
            self._menu(hit, e.globalPosition().toPoint())
        elif hit:
            self.sel = (hit[0], hit[1]["t"])
            self._path = hit[0]
            self._drag = ("key", *hit)
            self.update()
        elif e.button() == Qt.MouseButton.LeftButton:
            self.sel, self._drag = None, ("seek",)
            self.seek.emit(self._time(q.x()))

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._drag and self._drag[0] == "seek":
            self.seek.emit(self._time(e.position().x()))
        elif self._drag:
            self._drag = (*self._drag[:3], self._moved(e.position()))
            self.edit.emit("@live", {"fn": "move_key", "kind": self.kind, "i": self.i, "path": self._drag[1], "old": self._drag[2]["t"], **self._drag[3]})
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.x and self.rows and self._near(e.position()) else Qt.CursorShape.ArrowCursor)

    def _moved(self, q):
        t = round(self._time(q.x()) * self.tl.fps) / self.tl.fps
        out = {"new": P.key_time(self.tl, self.kind, self.x, t)}
        if self.curve:
            b, (lo, hi) = self._curve_box(), self._vscale(self._path)
            out["v"] = lo + min(max((b.bottom() - q.y()) / b.height(), 0), 1) * (hi - lo)
        return out

    def mouseReleaseEvent(self, _):  # noqa: N802
        d, self._drag = self._drag, None
        if d and len(d) == 4:
            self.sel = (d[1], round(d[3]["new"], 3))
            self._send("move_key", path=d[1], old=d[2]["t"], **d[3])

    def _menu(self, hit, pos):
        path, r = hit
        m = QMenu(self)
        for name, ease in (("Linear", "linear"), ("Ease In / Out", "smooth"), ("Hold", "hold")):
            a = m.addAction(name)
            a.setCheckable(True)
            a.setChecked(r.get("ease", "smooth") == ease)
            a.setData(ease)
        m.addSeparator()
        m.addAction("Delete Keyframe").setData("delete")
        a = m.exec(pos)
        if a and a.data() == "delete":
            self._send("drop_key", path=path, at=r["t"])
        elif a:
            self._send("move_key", path=path, old=r["t"], new=r["t"], ease=a.data())

    def delete_selected(self) -> bool:
        if not self.sel or not self.x:
            return False
        path, t = self.sel
        self.sel = None
        self._send("drop_key", path=path, at=t)
        return True


class Keyframes(QWidget):
    def __init__(self, color=False):
        super().__init__(objectName="panel")
        self.track = Track(color)
        a = QScrollArea(widgetResizable=True)
        a.setWidget(self.track)
        self.b = tool("spline", "Curba parametrului ales: punctele se trag în timp și în valoare", 16, check=True, fn=self._curve)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(head("Keyframes", self.b))
        lay.addWidget(a, 1)

    def _curve(self, on):
        t = self.track
        t.curve = on
        if on and not t._path and t.x:
            t._path = next((p for _, p, _, _ in t.rows if p and P.keys(t.x, p)), next((p for _, p, _, _ in t.rows if p), None))
        t.update()

