"""Banda de clipuri și mini-timeline-ul din pagina Color."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import theme as T
from .timelineview import playhead, timecode

CELL, PIC_W, PIC_H = 136, 130, 73


class ClipStrip(QWidget):
    goto = Signal(str)
    menu = Signal(str, object)          # clipul, punctul global

    def __init__(self, thumbs):
        super().__init__()
        self.thumbs, self.tl, self.assets, self.cid, self.x0 = thumbs, None, {}, None, 0
        self.sel: set[str] = set()
        self.rows: list = []
        self.names = None
        self.setFixedHeight(126)
        self.setMouseTracking(True)

    def load(self, tl, assets, names=None):
        """`names`: id -> numele unei poze (pagina Photo); acolo nu există timecode și pistă."""
        self.tl, self.assets, self.names = tl, assets, names
        self.rows = [*((c, "V1") for c in tl.clips), *((b, f"V{b.track}") for b in sorted(tl.broll, key=lambda b: b.start) if b.adjust)]      # Adjustment Clip-urile după clipuri
        self.sel &= {c.id for c, _ in self.rows}
        self.update()

    def mark(self, cid):
        if cid != self.cid and self.tl:
            self.cid = cid
            i = next((k for k, (c, _) in enumerate(self.rows) if c.id == cid), None)
            if i is not None:
                self.x0 = min(max(self.x0, (i + 1) * CELL + 8 - self.width()), i * CELL)
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(T.PANEL))
        for i, (c, tr) in enumerate(self.rows):
            x = 6 + i * CELL - self.x0
            if x < -CELL or x > self.width():
                continue
            on, m = c.id == self.cid, self.assets.get(c.asset)
            box = QRectF(x + .5, 5.5, 25, 17)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if c.nodes:                         # clipul are culoare: cartușul numărului devine curcubeu
                g = QConicalGradient(box.center(), 0)
                for k in range(7):
                    g.setColorAt(k / 6, QColor.fromHsvF(k / 6 % 1, .8, .95))
                p.setPen(QPen(g, 1.6))
            else:
                p.setPen(QPen(QColor("#66666d"), 1))
            p.drawRoundedRect(box, 3, 3)
            p.setPen(QColor(T.TEXT))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, f"{i + 1:02d}")
            if self.names is None:
                p.drawText(QRectF(x + 33, 5, 80, 18), Qt.AlignmentFlag.AlignVCenter, timecode(c.src_in, m.fps or 25 if m else 25, 0))
            p.setPen(QColor(T.DIM))
            if self.names is None:
                p.drawText(QRectF(x + PIC_W - 24, 5, 22, 18), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, tr)
            pic, r = self.thumbs(c.asset, c.src_in) if c.asset else None, QRectF(x, 27, PIC_W, PIC_H)
            clip = QPainterPath()
            clip.addRoundedRect(r, 4, 4)
            p.save()
            p.setClipPath(clip)
            p.fillRect(r, QColor("#000000" if c.asset else "#8d7fb0"))
            if pic:
                k = min(PIC_W / pic.width(), PIC_H / pic.height())
                w, h = pic.width() * k, pic.height() * k
                p.drawPixmap(QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h), pic, QRectF(pic.rect()))
            p.restore()
            if on or c.id in self.sel:
                p.setPen(QPen(QColor(T.RED if on else "#c9c9cd"), 2))
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 4, 4)
            p.setPen(QColor("#ffffff" if on else T.DIM))
            name = m.path.replace("\\", "/").rsplit("/", 1)[-1] if m else (self.names or {}).get(c.id) or c.asset or "Adjustment Clip"
            p.drawText(QRectF(x, 103, PIC_W, 18), Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, PIC_W))

    def _at(self, e):
        i = int((e.position().x() + self.x0 - 6) // CELL)
        return self.rows[i][0].id if 0 <= i < len(self.rows) else None

    def mousePressEvent(self, e):  # noqa: N802
        i = self._at(e)
        if not i:
            self.sel.clear()
        elif e.button() == Qt.MouseButton.RightButton:
            self.menu.emit(i, e.globalPosition().toPoint())
        elif e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.sel ^= {i}
        else:
            self.sel.clear()
            self.goto.emit(i)
        self.update()

    def wheelEvent(self, e):  # noqa: N802
        d = e.angleDelta().y() or e.angleDelta().x()
        top = max(0, len(self.rows) * CELL + 12 - self.width())
        self.x0 = min(max(self.x0 - d, 0), top)
        self.update()


class MiniTimeline(QWidget):
    """Tot montajul într-o singură bandă: clic sau tragere mută playhead-ul."""
    seek = Signal(float)
    LEFT = 32

    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)
        self.tl, self.starts, self.t, self.cid = None, [], 0.0, None

    def load(self, tl):
        self.tl, self.starts = tl, tl.starts()
        self.update()

    def _k(self):
        return (self.width() - self.LEFT - 8) / max(self.tl.duration, 1e-6)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor(T.PANEL))
        p.fillRect(0, 0, W, 1, QColor(T.LINE))
        p.fillRect(0, 1, self.LEFT - 1, H, QColor(T.HEAD))
        p.setPen(QColor(T.TEXT))
        p.drawText(QRectF(6, 38, 24, 18), Qt.AlignmentFlag.AlignVCenter, "V1")
        if not self.tl or not self.tl.duration:
            return
        k, n = self._k(), max(1, (W - self.LEFT) // 200)
        for i in range(n + 1):
            x = self.LEFT + i * (W - self.LEFT - 8) / n
            p.setPen(QColor("#77777d"))
            p.drawLine(QPointF(x, 2), QPointF(x, 22))
            p.drawText(QPointF(x + 6, 16), timecode((x - self.LEFT) / k, self.tl.fps))
        for c, s in zip(self.tl.clips, self.starts):
            r = QRectF(self.LEFT + s * k, 42, max(1.5, c.duration * k - 1), 10)
            p.fillRect(r, QColor(T.CLIP))
            if c.id == self.cid:
                p.setPen(QPen(QColor(T.RED), 1.4))
                p.drawRect(r.adjusted(0, -1, 0, 1))
        playhead(p, self.LEFT + self.t * k, 2, H - 6)

    def mousePressEvent(self, e):  # noqa: N802
        if self.tl and self.tl.duration:
            self.seek.emit(max(0, (e.position().x() - self.LEFT) / self._k()))

    mouseMoveEvent = mousePressEvent  # noqa: N815
