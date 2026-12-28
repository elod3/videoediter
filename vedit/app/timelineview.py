"""Timeline-ul paginii Edit: titluri, V2, V1, A1, A2, cu tragere din Media Pool, din Source și din afara aplicației. Desenat de mână, ca să rămână rapid cu sute de clipuri."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from . import theme as T
from .media import RATE

LEFT, RULER = 190, 40
TRACKS = [("TXT", 26), ("V2", 58), ("V1", 100), ("A1", 66), ("A2", 44)]
NAMES = {"TXT": ("ST1", "Titles"), "V2": ("V2", "Video 2"), "V1": ("V1", "Video 1"), "A1": ("A1", "Audio 1"), "A2": ("A2", "Music")}
ASSET = "application/x-vedit-asset"          # „id|in|out”, in și out pot lipsi


def playhead(p, x, top, bottom):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(T.RED), 1.8))
    p.drawLine(QPointF(x, top + 8), QPointF(x, bottom))
    p.setBrush(QColor(T.RED))
    p.setPen(QPen(QColor("#7a241c"), .8))
    p.drawPolygon(QPolygonF([QPointF(x - 7, top), QPointF(x + 7, top), QPointF(x + 7, top + 6), QPointF(x + 1.5, top + 13), QPointF(x - 1.5, top + 13), QPointF(x - 7, top + 6)]))
    p.restore()


def asset_mime(aid, a=None, b=None):
    m = QMimeData()
    m.setData(ASSET, "|".join((aid, *("" if v is None else f"{v:.4f}" for v in (a, b)))).encode())
    return m


def timecode(t: float, fps: float, hours: int = 1) -> str:
    f = max(1, round(fps))
    n = int(t * fps + 1e-6)
    s = n // f
    return f"{hours + s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{n % f:02d}"


class TimelineView(QWidget):
    seek = Signal(float)
    selected = Signal(str, str)            # felul, id-ul
    edit = Signal(str, dict)               # cererea de montaj, executată de fereastră
    dropped = Signal(object, str, float)   # [(id, in, out)] sau [căi de fișiere], pista, timpul

    def __init__(self, thumbs):
        super().__init__()
        self.setMinimumHeight(RULER + 190)
        self.ghost = None                       # (pista, începutul, durata, numele) cât se trage ceva deasupra
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAcceptDrops(True)
        self.thumbs = thumbs
        self.tl, self.starts, self.assets, self.lib = None, [], {}, None
        self.t, self.px, self.x0, self.sel = 0.0, 40.0, 0.0, ("", "")
        self.blade, self.snap, self._drag, self._fit = False, True, None, True

    def load(self, tl, assets, lib):
        self.tl, self.starts, self.assets, self.lib = tl, tl.starts(), assets, lib
        if self._fit and tl.duration and self.width() > 300:
            self.fit(True)
        self.update()

    def fit(self, auto=False):
        self._fit = False
        self.px = max(2.0, min(120 if auto else 400, (self.width() - LEFT - 40) / max(self.tl.duration, 0.5)))
        self.x0 = 0
        self.update()

    def resizeEvent(self, _):  # noqa: N802
        if self._fit and self.tl and self.tl.duration:
            self.fit(True)

    def zoom(self, k, at=None):
        x = self.width() / 2 if at is None else at
        t = self.time(x)
        self.px = min(max(self.px * k, 1.5), 1200)
        self.x0 = max(0, t - (x - LEFT) / self.px)
        self.update()

    def set_time(self, t, follow=False):
        self.t = t
        if follow and self.tl:
            x = self.x(t)
            if x > self.width() - 40 or x < LEFT:
                self.x0 = max(0, t - 40 / self.px)
        self.update()

    def x(self, t):
        return LEFT + (t - self.x0) * self.px

    def time(self, x):
        return max(0.0, self.x0 + (x - LEFT) / self.px)

    def _tracks(self):
        full = sum(h for _, h in TRACKS)
        k = min(max((self.height() - RULER - 12) / full, .6), 1.25)
        y = RULER + max(4, int((self.height() - RULER - full * k) * .45))
        for name, h in TRACKS:
            h = int(h * k)
            yield name, y, h
            y += h + (4 if name == "V1" else 0)       # linia dublă dintre video și sunet

    def _items(self):
        """(fel, id, dreptunghi, pistă)."""
        row = {n: (y, h) for n, y, h in self._tracks()}
        for c, s in zip(self.tl.clips, self.starts):
            for tr in ("V1", "A1"):
                y, h = row[tr]
                yield "clip", c, QRectF(self.x(s), y + 1, max(2, c.duration * self.px - 1), h - 2), tr
        y, h = row["V2"]
        for b in self.tl.broll:
            yield "broll", b, QRectF(self.x(b.start), y + 1, max(2, b.duration * self.px - 1), h - 2), "V2"

    # ---------- desen ----------
    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor(T.PANEL))
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        rows = {n: (y, h) for n, y, h in self._tracks()}
        if self.tl:
            p.setClipRect(LEFT, 0, W - LEFT, H)
            self._draw_ruler(p, W, H)
        for y, h in rows.values():
            p.fillRect(LEFT, y + h - 1, W - LEFT, 1, QColor("#222227"))
        y, h = rows["V1"]
        p.fillRect(0, y + h, W, 4, QColor("#3a3a40"))
        p.fillRect(0, y + h + 1, W, 2, QColor(T.LINE))
        if self.tl:
            for kind, c, r, tr in self._items():
                if r.right() > LEFT and r.left() < W:
                    self._draw_item(p, kind, c, r, tr)
            y, h = rows["TXT"]
            for a, b, text, col in self._texts():
                r = QRectF(self.x(a), y + 1, max(2, (b - a) * self.px - 1), h - 3)
                if r.right() > LEFT and r.left() < W:
                    p.fillRect(r, QColor(col))
                    if r.width() > 24:
                        p.setPen(QColor("#f0f0f2"))
                        p.drawText(r.adjusted(4, 0, -2, 0), Qt.AlignmentFlag.AlignVCenter, text)
            if self.tl.music:
                y, h = rows["A2"]
                r = QRectF(self.x(0), y + 1, self.tl.duration * self.px, h - 3)
                p.fillRect(r, QColor(T.SOUND))
                self._wave(p, self.tl.music.asset, r, self.tl.music.src_in, 1.0, "#a5dcc0")
            if not self.tl.clips and not self.ghost:
                p.setPen(QColor("#5a5a62"))
                y, h = rows["V1"]
                p.drawText(QRectF(LEFT, y, W - LEFT, h), Qt.AlignmentFlag.AlignCenter, "Trage aici un clip din Media Pool sau un fișier de pe calculator")
            self._draw_ghost(p, rows, H)
            playhead(p, self.x(self.t), 1, H)
            p.setClipping(False)
        p.fillRect(0, 0, LEFT - 1, H, QColor(T.HEAD))
        p.fillRect(LEFT - 1, 0, 1, H, QColor(T.LINE))
        p.fillRect(0, RULER - 1, LEFT, 1, QColor(T.LINE))
        f.setPixelSize(19)
        p.setFont(f)
        p.setPen(QColor("#d6d6da"))
        p.drawText(QRectF(0, 0, LEFT, RULER), Qt.AlignmentFlag.AlignCenter, timecode(self.t, self.tl.fps if self.tl else 25))
        f.setPixelSize(11)
        p.setFont(f)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        count = {} if not self.tl else {"V1": len(self.tl.clips), "V2": len(self.tl.broll), "A1": len(self.tl.clips), "A2": int(bool(self.tl.music)), "TXT": sum(1 for _ in self._texts())}
        for name, (y, h) in rows.items():
            sound = name[0] == "A"
            p.fillRect(0, y, LEFT - 1, 1, QColor("#17171a"))
            p.fillRect(0, y + 1, 4, h - 1, QColor(T.SOUND if sound else T.CLIP))
            tag = QRectF(14, y + 5, 32, 17)
            p.setPen(QPen(QColor("#4d7f86"), 1))
            p.setBrush(QColor("#243137"))
            p.drawRoundedRect(tag, 5, 5)
            p.setPen(QColor(T.TEXT))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, NAMES[name][0])
            two = h >= 48
            p.drawText(QRectF(14, y + 25, LEFT - 20, 16) if two else QRectF(54, y + 5, 70, 17), Qt.AlignmentFlag.AlignVCenter, NAMES[name][1])
            p.setPen(QColor(T.DIM))
            n = count.get(name, 0)
            text = f"{n} Clip" + "s" * (n != 1)
            if h >= 60:
                p.drawText(QRectF(14, y + 40, LEFT - 20, 16), Qt.AlignmentFlag.AlignVCenter, text)
            else:
                p.drawText(QRectF(LEFT - 66, y + 5, 58, 17), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, text)

    def _draw_ghost(self, p, rows, H):
        """Unde va cădea ce tragi: conturul clipului pe pista lui și linia de inserare."""
        d = self._drag
        if d and d.get("line") is not None:
            p.setPen(QPen(QColor(T.AMBER), 2))
            p.drawLine(QPointF(d["line"], RULER), QPointF(d["line"], H))
        g = self.ghost
        if not g:
            return
        tr, t, dur, name, line = g
        y, h = rows[tr]
        r = QRectF(self.x(t), y + 1, max(30, dur * self.px - 1), h - 3)
        col = QColor(T.SOUND if tr[0] == "A" else T.CLIP2 if tr == "V2" else T.CLIP)
        col.setAlpha(150)
        p.fillRect(r, col)
        p.setPen(QPen(QColor("#ffffff"), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        p.drawText(r.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, name)
        if line is not None:
            p.setPen(QPen(QColor(T.AMBER), 2))
            p.drawLine(QPointF(self.x(line), RULER), QPointF(self.x(line), H))

    def _texts(self):
        tl = self.tl
        for c in tl.captions:
            yield c.start, c.end, c.text, "#6f6aa8"
        for m in tl.motion:
            yield m.start, m.end, m.block, T.TITLE
        for g in tl.graphics:
            yield g.start, g.end, g.text or g.kind, T.TITLE
        for x in tl.texts:
            yield x.start, x.end, x.text, T.TITLE

    def _draw_ruler(self, p, W, H):
        fps = self.tl.fps
        step = next((s for s in (1 / fps, 5 / fps, 0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600) if s * self.px >= 120), 1200)
        k = math.floor(self.x0 / step)
        p.fillRect(LEFT, RULER - 1, W, 1, QColor("#1f1f24"))
        while (x := self.x(k * step)) < W:
            p.setPen(QColor("#33333a"))
            p.drawLine(QPointF(x, RULER), QPointF(x, H))
            for j in range(20):
                xx = x + j * step * self.px / 20
                p.setPen(QColor("#6a6a71" if j == 0 else "#45454c"))
                p.drawLine(QPointF(xx, 0), QPointF(xx, 14 if j == 0 else 10 if j == 10 else 6))
            p.setPen(QColor("#77777e"))
            p.drawText(QPointF(x + 5, 25), timecode(k * step, fps))
            k += 1

    def _film(self, p, c, m, r):
        """Miniaturi din lungul clipului; cel mult 20 de momente pe fișier, ca să nu țină proxy-urile pe loc."""
        first = self.thumbs(c.asset, c.src_in)
        if not first:
            return
        w = r.height() * first.width() / first.height()
        step = max(1.0, (m.duration if m else 0) / 20)
        p.save()
        p.setClipRect(r.intersected(QRectF(LEFT, 0, self.width(), self.height())))
        n = max(0, int((LEFT - r.left()) // w))
        while (x := r.left() + n * w) < min(r.right(), self.width()):
            t = c.src_in + n * w / self.px * getattr(c, "speed", 1)
            pic = (self.thumbs(c.asset, round(t / step) * step) if n and w > 14 else None) or first
            p.drawPixmap(QRectF(x, r.top(), w, r.height()), pic, QRectF(pic.rect()))
            n += 1
        p.restore()

    def _draw_item(self, p, kind, c, r, tr):
        on = (kind, c.id) == self.sel
        m = self.assets.get(c.asset)
        name = m.path.replace("\\", "/").rsplit("/", 1)[-1] if m else c.asset
        foot = 16 if r.height() > 40 else r.height()
        if tr == "A1":
            p.fillRect(r, QColor(T.SOUND if c.volume_db > -90 else "#3a3e40"))
            self._wave(p, c.asset, r.adjusted(0, 0, 0, -foot if r.height() > 40 else 0), c.src_in, c.speed, "#a5dcc0")
        else:
            p.fillRect(r, QColor(T.CLIP if tr == "V1" else T.CLIP2))
            if r.width() > 8 and r.height() > 40:
                self._film(p, c, m, r.adjusted(1, 1, -1, -foot))
        if r.width() > 30:
            box = QRectF(max(r.left(), LEFT) + 5, r.bottom() - foot, r.right() - max(r.left(), LEFT) - 8, foot)
            p.setPen(QColor("#f2f4f6"))
            text = f"{name}  {timecode(c.duration, self.tl.fps, 0)[3:]}" if tr != "A1" else name
            p.drawText(box, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(max(0, box.width()))))
        if getattr(c, "transition", None) and tr == "V1":
            p.fillRect(QRectF(r.left(), r.top(), c.transition.duration * self.px, r.height() - foot), QColor(230, 230, 235, 70))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(T.RED if on else "#16161a"), 2 if on else 1))
        p.drawRect(r)

    def _wave(self, p, aid, r, src_in, speed, col):
        x = self.lib.pcm(aid) if self.lib else None
        if x is None:
            return
        a, b = max(int(r.left()), LEFT), min(int(r.right()), self.width())
        if b <= a:
            return
        edges = ((src_in + (np.arange(a, b + 1) - r.left()) / self.px * speed) * RATE).astype(np.int64)
        edges = np.clip(edges, 0, len(x) - 1)
        # cel mult 64 de eșantioane pe coloană: forma contează, nu fiecare vârf
        off = np.linspace(0, 1, 64, endpoint=False)
        idx = (edges[:-1, None] + (np.diff(edges)[:, None] * off)).astype(np.int64)
        peak = np.abs(np.asarray(x[idx, 0], np.float32)).max(1) / 32768
        p.setPen(QColor(col))
        mid, h = r.center().y(), r.height() / 2 - 2
        for i, v in enumerate(np.sqrt(peak)):
            p.drawLine(QPointF(a + i, mid - v * h), QPointF(a + i, mid + v * h))

    # ---------- mouse ----------
    def _hit(self, q):
        for kind, c, r, tr in reversed(list(self._items())):
            if r.adjusted(-3, 0, 3, 0).contains(q):
                edge = "in" if abs(q.x() - r.left()) < 6 else "out" if abs(q.x() - r.right()) < 6 else ""
                return kind, c, edge if r.width() > 16 else ""
        return None

    def _snapped(self, t):
        if not self.snap or not self.tl:
            return t
        marks = [self.t, *self.starts, self.tl.duration]
        n = min(marks, key=lambda m: abs(m - t))
        return n if abs(n - t) * self.px < 8 else t

    def mousePressEvent(self, e):  # noqa: N802
        if not self.tl:
            return
        q = e.position()
        if e.button() == Qt.MouseButton.MiddleButton:
            self._drag = {"kind": "pan", "x": q.x(), "x0": self.x0}
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if q.y() < RULER:
            self._drag = {"kind": "seek"}
            self.seek.emit(self.time(q.x()))
            return
        hit = self._hit(q)
        if self.blade:
            if hit and hit[0] == "clip":
                self.edit.emit("split", {"t": self._snapped(self.time(q.x()))})
            return
        if not hit:
            self.sel = ("", "")
            self.selected.emit("", "")
            self._drag = {"kind": "seek"}
            self.seek.emit(self.time(q.x()))
        else:
            kind, c, edge = hit
            self.sel = (kind, c.id)
            self.selected.emit(kind, c.id)
            self._drag = {"kind": f"{kind}-{edge or 'move'}", "c": c, "x": q.x(), "line": None}
        self.update()

    def mouseMoveEvent(self, e):  # noqa: N802
        q, d = e.position(), self._drag
        if not self.tl:
            return
        if not d:
            hit = self._hit(q) if q.y() >= RULER else None
            self.setCursor(Qt.CursorShape.SplitHCursor if hit and hit[2] and not self.blade else
                           Qt.CursorShape.CrossCursor if self.blade else Qt.CursorShape.ArrowCursor)
            return
        if d["kind"] == "seek":
            self.seek.emit(self.time(q.x()))
        elif d["kind"] == "pan":
            self.x0 = max(0, d["x0"] - (q.x() - d["x"]) / self.px)
        elif abs(q.x() - d["x"]) > 3 or d["line"] is not None:
            y2, h2 = next((y, h) for n, y, h in self._tracks() if n == "V2")
            up = q.y() < y2 + h2                      # deasupra liniei dintre V2 și V1
            if d["kind"] in ("clip-move", "broll-move"):
                c, v1 = d["c"], d["kind"] == "clip-move"
                m = self.assets.get(c.asset)
                t0 = (self.starts[next(k for k, x in enumerate(self.tl.clips) if x.id == c.id)] if v1 else c.start) + (q.x() - d["x"]) / self.px
                d["other"], d["t"] = up == v1, self._snapped(max(0, t0))
                self.ghost = ("V2" if up else "V1", d["t"], c.duration, m.path.replace("\\", "/").rsplit("/", 1)[-1] if m else c.asset, None)
            if d["kind"] == "clip-move":
                marks = [*self.starts, self.tl.duration]
                d["to"] = min(range(len(marks)), key=lambda k: abs(self.x(marks[k]) - q.x()))
                d["line"] = self.x(marks[d["to"]])
            elif d["kind"] == "broll-move":
                d["line"] = self.x(self._snapped(max(0, d["c"].start + (q.x() - d["x"]) / self.px)))
            else:
                d["line"] = self.x(self._snapped(self.time(q.x())))
        self.update()

    def mouseReleaseEvent(self, e):  # noqa: N802
        d, self._drag, self.ghost = self._drag, None, None
        if not d or d.get("line") is None:
            self.update()
            return
        c, kind = d["c"], d["kind"]
        if d.get("other"):
            self.edit.emit("lift" if kind == "clip-move" else "lower", {"cid" if kind == "clip-move" else "bid": c.id, "at": d["t"]})
        elif kind == "clip-move":
            i = next(k for k, x in enumerate(self.tl.clips) if x.id == c.id)
            if d["to"] not in (i, i + 1):
                self.edit.emit("move", {"cid": c.id, "to": d["to"]})
        elif kind == "broll-move":
            self.edit.emit("broll_change", {"bid": c.id, "start": self.time(d["line"])})
        else:
            what, edge = kind.split("-")
            start = c.start if what == "broll" else self.starts[next(k for k, x in enumerate(self.tl.clips) if x.id == c.id)]
            dt = self.time(d["line"]) - (start if edge == "in" else start + c.duration)
            if what == "clip":
                self.edit.emit("trim", {"cid": c.id, "edge": edge, "dt": dt})
            else:
                self.edit.emit("broll_change", {"bid": c.id, "edge": edge, "dt": dt})
        self.update()

    def wheelEvent(self, e):  # noqa: N802
        d = e.angleDelta().y() or e.angleDelta().x()
        if e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.zoom(1.0015 ** d, e.position().x())
        else:
            self.x0 = max(0, self.x0 - d / self.px)
            self.update()

    # ---------- tragere din Media Pool, din Source sau din afara aplicației ----------
    def _cargo(self, mime):
        """Ce se trage: [(id, in, out)] din aplicație sau [căi] din managerul de fișiere."""
        if mime.hasFormat(ASSET):
            aid, a, b = (bytes(mime.data(ASSET)).decode().split("|") + ["", ""])[:3]
            return [(aid, float(a) if a else None, float(b) if b else None)] if aid in self.assets else []
        return [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]

    def _place(self, cargo, pos):
        """Pista și timpul unde cade; V2 doar dacă are peste ce sta."""
        first = cargo[0]
        m = self.assets.get(first[0]) if isinstance(first, tuple) else None
        name = (m.path if m else str(first)).replace("\\", "/").rsplit("/", 1)[-1]
        sound = not m.has_video if m else name.lower().endswith((".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"))
        dur = 4.0 if not m else (first[2] if first[2] is not None else m.duration) - (first[1] or 0)
        y2, h2 = next((y, h) for n, y, h in self._tracks() if n == "V2")
        t = self._snapped(self.time(pos.x()))
        if sound:
            return "A2", 0.0, dur, name, None
        if pos.y() < y2 + h2 and self.tl.clips:
            return "V2", min(t, max(self.tl.duration - .1, 0)), dur, name, None
        at = min([*self.starts, self.tl.duration], key=lambda k: abs(k - self.time(pos.x())))
        return "V1", at, dur, name, at

    def dragEnterEvent(self, e):  # noqa: N802
        cargo = self._cargo(e.mimeData()) if self.tl else None
        if cargo:
            self.ghost = self._place(cargo, e.position())
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self.update()
        else:
            e.ignore()

    dragMoveEvent = dragEnterEvent  # noqa: N815

    def dragLeaveEvent(self, _):  # noqa: N802
        self.ghost = None
        self.update()

    def dropEvent(self, e):  # noqa: N802
        cargo = self._cargo(e.mimeData()) if self.tl else None
        self.ghost = None
        if cargo:
            tr, t, *_ = self._place(cargo, e.position())
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self.dropped.emit(cargo, tr, t)
        self.update()
