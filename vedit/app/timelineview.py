"""Timeline-ul paginii Edit: subtitrări, titluri, V2, V1, sunet, cu tragere din Media Pool, din Source și din afara aplicației. Desenat de mână, ca să rămână rapid cu sute de clipuri."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from . import params as P
from . import theme as T
from .icons import pixmap
from .library import EFFECT, FUSION_TITLES, GENERATORS, TITLES, TRANS_NAME
from .media import RATE

LEFT, RULER = 190, 42
HEIGHT = {"ST1": 24, "V2": 58, "V1": 100, "A1": 66, "A2": 44, "A3": 40, "A4": 34}     # restul: 46
MIX = {"ST1": "TXT", "A4": "FX"}     # pista -> numele ei din Timeline.mix
EDGE = 22                           # locul gol de deasupra și de dedesubt: ce lași acolo își face pista lui
TITLE = "#b9ad93"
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
    effect = Signal(str, object, float)    # „fel|cheie”, (felul, id-ul) de sub mouse sau None, timpul
    menu = Signal(object, object)          # (felul, id-ul) sau None, poziția pe ecran
    opened = Signal(str, str)              # dublu-clic

    def __init__(self, thumbs, only: str | tuple = "", centered=False):
        super().__init__()
        self.gone = set()               # surse care nu mai sunt pe disc
        self.setMinimumHeight(RULER + 150)
        self.only, self.centered = only, centered        # „A” = doar pistele de sunet; centered = playheadul stă pe loc (pagina Cut)
        self.ghost = None                       # (pista, începutul, durata, numele) cât se trage ceva deasupra
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAcceptDrops(True)
        self.thumbs = thumbs
        self.tl, self.starts, self.assets, self.lib = None, [], {}, None
        self.t, self.px, self.x0, self.sel = 0.0, 40.0, 0.0, ("", "")
        self.mode, self.snap, self._drag, self._fit = "arrow", True, None, True
        self.more: set[tuple[str, str]] = set()   # restul selecției, pe lângă `sel`
        self.cache, self.span, self.effect_ghost = (lambda: []), [None, None], None
        self.y0, self.over, self._on, self.tags = 0.0, None, "", {}      # derularea pe verticală, elementul de sub mouse, pista lui, etichetele

    @property
    def blade(self):
        return self.mode == "blade"

    def picked(self) -> list[tuple[str, str]]:
        return ([self.sel] if self.sel[1] else []) + sorted(self.more - {self.sel})

    def pick(self, items):
        items = list(items)
        self.sel, self.more = items[0] if items else ("", ""), set(items[1:])
        self.selected.emit(*self.sel)
        self.update()

    def _mix(self, name):
        return self.tl.mix.get(MIX.get(name, name), {}) if self.tl else {}

    def names(self):
        """Pistele de sus în jos: atâtea câte sunt folosite; mereu cel puțin trei video și una de sunet."""
        tl = self.tl
        top = tl.top() if tl else 3
        sound = [("A4" if k == "FX" else k) for k, *_ in tl.sounds()] if tl else ["A1"]
        return [n for n in [*(["ST1"] if tl and tl.captions else []), *(f"V{k}" for k in range(top, 0, -1)), *sound] if n.startswith(self.only)]

    def load(self, tl, assets, lib):
        self.tl, self.starts, self.assets, self.lib = tl, tl.starts(), assets, lib
        self.tags = {("A4" if k == "FX" else k): (tag, name) for k, tag, name in tl.sounds()}
        real = {"clip": tl.clips, "broll": tl.broll, "title": tl.texts, "audio": tl.audio, "sfx": tl.sfx}      # ce a dispărut (undo, ștergere) nu mai e ales
        gone = lambda x: x[0] in real and all(c.id != x[1] for c in real[x[0]])  # noqa: E731
        self.more = {x for x in self.more if not gone(x)}
        if gone(self.sel):
            self.sel = min(self.more, default=("", ""))
            self.more -= {self.sel}
        if self._fit and tl.duration and self.width() > 300:
            self.fit(True)
        self._center()
        self.update()

    def fit(self, auto=False):
        self._fit = False
        self.px = max(2.0, min(120 if auto else 400, (self.width() - LEFT - 40) / max(self.tl.duration, 0.5)))
        self.x0 = 0
        self._center()
        self.update()

    def _center(self):
        if self.centered:
            self.x0 = self.t - (self.width() - LEFT) * .5 / self.px

    def resizeEvent(self, _):  # noqa: N802
        self._center()
        if self._fit and self.tl and self.tl.duration:
            self.fit(True)

    def zoom(self, k, at=None):
        x = self.width() / 2 if at is None else at
        t = self.time(x)
        self.px = min(max(self.px * k, 1.5), 1200)
        self.x0 = max(0, t - (x - LEFT) / self.px)
        self._center()
        self.update()

    def set_time(self, t, follow=False):
        self.t = t
        if follow and self.tl:
            x = self.x(t)
            if x > self.width() - 40 or x < LEFT:
                self.x0 = max(0, t - 40 / self.px)
        self._center()
        self.update()

    def x(self, t):
        return LEFT + (t - self.x0) * self.px

    def time(self, x):
        return max(0.0, self.x0 + (x - LEFT) / self.px)

    def _tracks(self):
        names = self.names()
        full = sum(HEIGHT.get(n, 46) for n in names)
        free = self.height() - RULER - 12 - EDGE * (1 if self.only else 2)
        k = min(max(free / full, .55), 1.25)
        self.y0 = min(max(self.y0, 0), max(0, full * k - free))       # mai multe piste decât încap: se derulează
        y = RULER + (4 if self.only else max(EDGE + 4, int((self.height() - RULER - full * k) * .45))) - int(self.y0)
        for name in names:
            h = int(HEIGHT.get(name, 46) * k)
            yield name, y, h
            y += h + (4 if name == "V1" else 0)       # linia dublă dintre video și sunet

    def _items(self):
        """(fel, element, dreptunghi, pistă)."""
        return (x for x in self._every() if x[2].height() > 0)

    def _every(self):
        row = {n: (y, h) for n, y, h in self._tracks()}
        none = (0, 0)
        bar = lambda a, d, tr: QRectF(self.x(a), row.get(tr, none)[0] + 1, max(2, d * self.px - 1), row.get(tr, none)[1] - 2)  # noqa: E731
        for c, s in zip(self.tl.clips, self.starts):
            for tr in ("V1", "A1"):
                yield "clip", c, bar(s, c.duration, tr), tr
        piles: dict[int, list] = {}
        for kind, rows in (("broll", self.tl.broll), ("title", self.tl.texts), ("graphic", self.tl.graphics), ("motion", self.tl.motion)):
            for x in rows:
                piles.setdefault(self.tl.level(x), []).append((kind, x))
        for n, pile in piles.items():
            for kind, x, k, of in self._lanes(pile):
                r = bar(x.start, x.end - x.start, f"V{n}")
                h = r.height() / of
                yield kind, x, QRectF(r.left(), r.top() + k * h, r.width(), h - (1 if of > 1 else 0)), f"V{n}"
        for x in self.tl.audio:
            yield "audio", x, bar(x.start, x.duration, f"A{x.track}"), f"A{x.track}"
        if self.tl.music:
            yield "music", self.tl.music, bar(0, self.tl.duration, "A2"), "A2"
        if self.tl.narration:
            m = self.assets.get(self.tl.narration.asset)
            yield "voice", self.tl.narration, bar(self.tl.narration.start, m.duration if m else 1, "A3"), "A3"
        for x in self.tl.sfx:
            m = self.assets.get(x.kind)
            yield "sfx", x, bar(x.at, x.dur or (m.duration if m else .8), "A4"), "A4"

    @staticmethod
    def _lanes(pile):
        """(fel, element, al câtelea rând, din câte): ce se suprapune pe aceeași pistă stă unul sub altul, textul și efectele sus."""
        out, group, end = [], [], -1.0

        def flush():
            ends: list[float] = []
            put = []
            for low in (False, True):                  # B-roll-ul intră sub restul
                first = len(ends)
                for kind, x in group:
                    if (kind == "broll" and not x.adjust) != low:
                        continue
                    k = next((k for k in range(first, len(ends)) if ends[k] <= x.start + 1e-6), len(ends))
                    ends[k:k + 1] = [x.end]
                    put.append((kind, x, k))
            out.extend((*p, len(ends)) for p in put)

        for kind, x in sorted(pile, key=lambda r: r[1].start):
            if group and x.start >= end - 1e-6:
                flush()
                group = []
                end = -1.0
            group.append((kind, x))
            end = max(end, x.end)
        flush()
        return out

    def _where(self, y):
        """Pista de sub mouse; „V+” deasupra tuturor și „A+” sub toate: acolo se face una nouă."""
        rows = [r for r in self._tracks() if r[0] != "ST1"]
        video, sound = [r for r in rows if r[0][0] == "V"], [r for r in rows if r[0][0] == "A"]
        if video and y < video[0][1]:
            return "V+"
        if sound and y >= sound[-1][1] + sound[-1][2]:
            return "A+"
        return next((n for n, y1, h in rows if y1 <= y < y1 + h), "V1" if video else "A1")

    def _level(self, row):
        """Numărul pistei video pentru un rând („V+” = una nouă)."""
        return self.tl.top() + 1 if row == "V+" else int(row[1:])

    def _free(self, row):
        """Pista audio liberă a unui rând; None = una nouă."""
        return int(row[1:]) if row[1:].isdigit() and row[0] == "A" and int(row[1:]) > 4 else None

    def _fades(self, kind, c, tr):
        """Câmpurile de fade ale elementului: imagine pe pistele video, sunet pe cele audio."""
        if tr[0] == "A":
            return ("fade_in", "fade_out") if kind in ("clip", "audio") else None
        return ("vin", "vout") if kind in ("clip", "broll") or kind == "title" and c.style is not None else None

    def _trans(self):
        """(clipul, dreptunghiul tranziției) peste tăieturile care au una."""
        y, h = next(((y, h) for n, y, h in self._tracks() if n == "V1"), (0, 0))
        for c, s in zip(self.tl.clips, self.starts):
            if c.transition and h:
                yield c, QRectF(self.x(s), y + 2, max(6, c.transition.duration * self.px), h - 4)

    @staticmethod
    def _id(kind, x):
        return x.id if hasattr(x, "id") else kind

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
        if self.centered and self.x(0) > LEFT:             # înainte de începutul montajului nu e nimic
            p.fillRect(QRectF(LEFT, 0, self.x(0) - LEFT, H), QColor("#1c1c20"))
        for y, h in rows.values():
            p.fillRect(LEFT, y + h - 1, W - LEFT, 1, QColor("#222227"))
        if "V1" in rows:
            y, h = rows["V1"]
            p.fillRect(0, y + h, W, 4, QColor("#3a3a40"))
            p.fillRect(0, y + h + 1, W, 2, QColor(T.LINE))
        if self.tl:
            for kind, c, r, tr in self._items():
                if r.right() > LEFT and r.left() < W:
                    self._draw_item(p, kind, c, r, tr)
            for c, r in self._trans():
                if r.right() > LEFT and r.left() < W:
                    on = ("trans", c.id) in self.picked()
                    p.fillRect(r, QColor(235, 235, 240, 60))
                    p.setPen(QPen(QColor(T.RED if on else "#f0f0f2"), 2 if on else 1.4))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(r, 3, 3)
                    p.setPen(QPen(QColor(240, 240, 242, 150), 1))
                    p.drawLine(r.bottomLeft(), r.topRight())
                    if r.width() > 60:
                        p.setPen(QColor("#ffffff"))
                        p.drawText(r.adjusted(5, 3, -3, 0), Qt.AlignmentFlag.AlignTop, p.fontMetrics().elidedText(TRANS_NAME.get(c.transition.type, ""), Qt.TextElideMode.ElideRight, int(r.width() - 8)))
            if "ST1" in rows:
                y, h = rows["ST1"]
                for c in self.tl.captions:
                    r = QRectF(self.x(c.start), y + 1, max(2, (c.end - c.start) * self.px - 1), h - 3)
                    if r.right() > LEFT and r.left() < W:
                        p.fillRect(r, QColor("#6f6aa8"))
                        if r.width() > 24:
                            p.setPen(QColor("#f0f0f2"))
                            p.drawText(r.adjusted(4, 0, -2, 0), Qt.AlignmentFlag.AlignVCenter, c.text)
            for name, (y, h) in rows.items():          # pistele stinse se întunecă
                mx = self._mix(name)
                if mx.get("off") or mx.get("mute") or (name[0] == "A" and self.tl.gain(MIX.get(name, name)) is None):
                    p.fillRect(LEFT, y, W, h, QColor(30, 30, 34, 170))
            if self.y0:                                # pistele derulate trec pe sub riglă
                p.fillRect(LEFT, 0, W, RULER, QColor(T.PANEL))
                self._draw_ruler(p, W, RULER)
            if not self.tl.clips and not self.ghost:
                p.setPen(QColor("#5a5a62"))
                y, h = rows["V1"]
                p.drawText(QRectF(LEFT, y, W - LEFT, h), Qt.AlignmentFlag.AlignCenter, "Trage aici un clip din Media Pool sau un fișier de pe calculator")
            self._draw_marks(p, W, H)
            self._draw_ghost(p, rows, H)
            if self._drag and self._drag["kind"] == "box":
                p.setPen(QPen(QColor("#ffffff"), 1))
                p.setBrush(QColor(255, 255, 255, 25))
                p.drawRect(self._drag["r"])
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
        count: dict[str, int] = {}
        for *_, tr in self._items() if self.tl else ():
            count[tr] = count.get(tr, 0) + 1
        p.setClipRect(0, RULER, LEFT, H - RULER)
        dpr = self.devicePixelRatioF()
        for name, (y, h) in rows.items():
            sound = name[0] == "A"
            p.fillRect(0, y, LEFT - 1, 1, QColor("#17171a"))
            p.fillRect(0, y + 1, 4, h - 1, QColor(T.SOUND if sound else T.CLIP))
            main = name in ("V1", "A1")
            for what, r in self._buttons(name, y, h):
                on = self._mix(name).get({"M": "mute", "S": "solo"}.get(what, what))
                if what == "tag":
                    p.setPen(QPen(QColor("#b2443a" if main else "#4d7f86"), 1))
                    p.setBrush(QColor("#3a2324" if main else "#243137"))
                    p.drawRoundedRect(r, 5, 5)
                    p.setPen(QColor(T.TEXT))
                    p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.tags.get(name, (name,))[0])
                elif what in "MS":
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(T.RED if on and what == "M" else T.AMBER if on else "#3a3a41"))
                    p.drawRoundedRect(r, 3, 3)
                    p.setPen(QColor("#111111" if on else "#a0a0a5"))
                    p.drawText(r, Qt.AlignmentFlag.AlignCenter, what)
                else:
                    ic, col = ("lock", "#ffffff" if on else "#5a5a61") if what == "lock" else ("tvideo", "#5a5a61" if on else "#e6e6ea")
                    p.drawPixmap(QPointF(r.left(), r.top()), pixmap(ic, col, 16, dpr, T.HEAD))
            n = count.get(name, 0)
            p.setPen(QColor(T.TEXT))
            if h >= 44:
                p.drawText(QRectF(14, y + 24, LEFT - 20, 15), Qt.AlignmentFlag.AlignVCenter, self.tags[name][1] if name in self.tags else f"Video {name[1:]}" if name[0] == "V" else "Subtitle 1" if name == "ST1" else f"Audio {name[1:]}")
            if h >= 58:
                p.setPen(QColor(T.DIM))
                p.drawText(QRectF(14, y + 39, LEFT - 20, 15), Qt.AlignmentFlag.AlignVCenter, f"{n} Clip" + "s" * (n != 1))
            if sound:
                db = float(self._mix(name).get("db", 0))
                p.setPen(QColor(T.DIM))
                p.drawText(QRectF(LEFT - 44, y + 4, 36, 17), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{db:+.1f}" if db else "2.0")

    def _buttons(self, name, y, h):
        """Butoanele din capul pistei: [(ce, dreptunghi)]."""
        y += 4 if h >= 26 else max(0, (h - 18) / 2)
        out = [("tag", QRectF(46, y, 32, 17)), ("lock", QRectF(88, y + 1, 16, 16))]
        return out + ([("S", QRectF(114, y, 17, 17)), ("M", QRectF(136, y, 17, 17))] if name[0] == "A" else [("off", QRectF(114, y + 1, 16, 16))])

    def _draw_marks(self, p, W, H):
        """Render Cache, in / out și markere."""
        for a, b, ok in self.cache():
            p.fillRect(QRectF(self.x(a), RULER - 3, max(2, (b - a) * self.px), 2.4), QColor("#2f7be0" if ok else T.RED))
        i, o = self.span
        if i is not None or o is not None:
            a, b = self.x(i or 0), self.x(o if o is not None else self.tl.duration)
            p.fillRect(QRectF(a, 0, b - a, RULER - 4), QColor(255, 255, 255, 22))
            p.setPen(QPen(QColor("#dcdce0"), 1.5))
            for x, d, on in ((a, 5, i is not None), (b, -5, o is not None)):
                if on:
                    p.drawPolyline([QPointF(x + d, 2), QPointF(x, 2), QPointF(x, RULER - 6), QPointF(x + d, RULER - 6)])
        for m in self.tl.markers:
            x = self.x(m.t)
            if LEFT - 8 < x < W + 8:
                p.setPen(QPen(QColor("#101012"), 1))
                p.setBrush(QColor(m.color))
                p.drawPolygon(QPolygonF([QPointF(x - 5, RULER - 17), QPointF(x + 5, RULER - 17), QPointF(x + 5, RULER - 9), QPointF(x, RULER - 4), QPointF(x - 5, RULER - 9)]))
                if ("marker", m.id) == self.sel:
                    p.setPen(QPen(QColor(m.color), 1))
                    p.drawLine(QPointF(x, RULER), QPointF(x, H))
                if m.name:
                    p.setPen(QColor(T.TEXT))
                    p.drawText(QPointF(x + 8, RULER - 8), m.name)

    def _draw_ghost(self, p, rows, H):
        """Unde va cădea ce tragi: conturul clipului pe pista lui și linia de inserare."""
        d = self._drag
        if d and d.get("line") is not None:
            p.setPen(QPen(QColor(T.AMBER), 2))
            p.drawLine(QPointF(d["line"], RULER), QPointF(d["line"], H))
        e = self.effect_ghost
        if e is not None:                              # efectul cade pe clip (contur) sau pe tăietură (dreptunghi)
            p.setPen(QPen(QColor(T.AMBER), 2))
            p.setBrush(QColor(232, 163, 61, 60))
            p.drawRect(e)
        g = self.ghost
        if not g:
            return
        tr, t, dur, name, line = g
        fresh = tr in ("V+", "A+")
        if fresh:                                      # o pistă care încă nu există
            edge = [r for n, r in rows.items() if n[0] == tr[0]]
            if not edge:
                return
            y, h = (max(edge[0][0] - 36, RULER + 1), 34) if tr == "V+" else (min(edge[-1][0] + edge[-1][1] + 2, H - 34), 34)
            p.fillRect(QRectF(LEFT, y, self.width() - LEFT, h), QColor(255, 255, 255, 18))
        elif tr in rows:
            y, h = rows[tr]
        else:
            return
        r = QRectF(self.x(t), y + 1, max(30, dur * self.px - 1), h - 3)
        col = QColor(T.SOUND if tr[0] == "A" else T.CLIP if tr == "V1" else T.CLIP2)
        col.setAlpha(150)
        p.fillRect(r, col)
        p.setPen(QPen(QColor("#ffffff"), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        p.drawText(r.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, name)
        if fresh:
            p.drawText(QRectF(r.right() + 10, y, 120, h), Qt.AlignmentFlag.AlignVCenter, "Pistă nouă")
        if line is not None:
            p.setPen(QPen(QColor(T.AMBER), 2))
            p.drawLine(QPointF(self.x(line), RULER), QPointF(self.x(line), H))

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
        on = (kind, self._id(kind, c)) in self.picked()
        m = self.assets.get(getattr(c, "asset", None) or getattr(c, "kind", None))
        name = m.path.replace("\\", "/").rsplit("/", 1)[-1] if m else getattr(c, "asset", "")
        foot = 16 if r.height() > 40 else r.height()
        off = getattr(c, "off", False)
        if kind in ("title", "graphic", "motion"):
            text = f"{c.name} - {c.text}" if kind == "title" else (getattr(c, "text", "") or getattr(c, "kind", "") or getattr(c, "block", ""))
            p.fillRect(r, QColor(TITLE))
            if r.height() > 34 and r.width() > 26:
                f = p.font()
                big = QFont("Open Sans")
                big.setPixelSize(int(r.height() * .5))
                big.setBold(True)
                p.setFont(big)
                p.setPen(QColor(60, 55, 45, 150))
                p.drawText(r.adjusted(0, 0, 0, -12), Qt.AlignmentFlag.AlignCenter, "T")
                p.setFont(f)
            if r.width() > 24:
                p.setPen(QColor("#201d17"))
                box = QRectF(max(r.left(), LEFT) + 5, r.bottom() - min(15, r.height()), r.right() - max(r.left(), LEFT) - 8, min(15, r.height()))
                p.drawText(box, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(text.replace("\n", " "), Qt.TextElideMode.ElideRight, int(max(0, box.width()))))
        elif tr[0] == "A":
            silent = off or (kind == "clip" and c.volume_db <= -90 and not c.vol_anim)
            p.fillRect(r, QColor("#3a3e40" if silent else T.SOUND))
            if kind == "sfx":
                name = c.kind.replace("_", " ").title() if not m else name
            else:
                self._wave(p, c.asset, r.adjusted(0, 0, 0, -foot if r.height() > 40 else 0), getattr(c, "src_in", 0), getattr(c, "speed", 1), "#a5dcc0")
            if r.width() > 14 and kind != "sfx" and r.height() > 26:
                self._volume(p, c, r)
        elif getattr(c, "adjust", False):
            p.fillRect(r, QColor("#4a4a50" if off else "#8d7fb0"))
            name = "Adjustment Clip"
        else:
            p.fillRect(r, QColor("#4a4a50" if off else T.CLIP if tr == "V1" else T.CLIP2))
            if getattr(c, "asset", None) in self.gone:
                p.fillRect(r, QColor("#7d1f1f"))
                p.setPen(QColor("#ffffff"))
                p.drawText(r.adjusted(4, 2, -4, -foot), Qt.AlignmentFlag.AlignCenter, "Media Offline" if r.width() > 95 else "")
            elif r.width() > 8 and r.height() > 40:
                p.setOpacity(.25 if off else 1)
                self._film(p, c, m, r.adjusted(1, 1, -1, -foot))
                p.setOpacity(1)
        if r.width() > 30 and kind not in ("title", "graphic", "motion"):
            x = max(r.left(), LEFT) + 5
            if tr[0] == "V" and (any(n.on for n in getattr(c, "ofx", [])) or kind == "broll" and c.nodes) or getattr(c, "fusion", None) and tr == "V1":
                p.setBrush(QColor("#f2f4f6"))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(QRectF(x, r.bottom() - foot + 3, 15, 10), 2, 2)
                p.setPen(QColor("#1c1c20"))
                f = p.font()
                small = QFont(f)
                small.setPixelSize(9)
                small.setItalic(True)
                small.setBold(True)
                p.setFont(small)
                p.drawText(QRectF(x, r.bottom() - foot + 2, 15, 11), Qt.AlignmentFlag.AlignCenter, "fx")
                p.setFont(f)
                x += 20
            box = QRectF(x, r.bottom() - foot, r.right() - x - 4, foot)
            p.setPen(QColor("#f2f4f6"))
            text = f"{name}  {timecode(c.duration, self.tl.fps, 0)[3:]}" if tr[0] == "V" else name
            p.drawText(box, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(max(0, box.width()))))
        if tr[0] == "V" and r.width() > 40:
            keyed = getattr(c, "keys", None) if kind == "title" else c.xf and any(c.xf.anim.values()) if kind in ("clip", "broll") else None
            if keyed:
                p.setPen(QPen(QColor("#101012"), .8))
                p.setBrush(QColor("#ffffff"))
                q = QPointF(r.right() - 9, r.bottom() - min(foot, 15) / 2)
                p.drawPolygon(QPolygonF([q + QPointF(0, -4), q + QPointF(4, 0), q + QPointF(0, 4), q + QPointF(-4, 0)]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(T.RED if on else "#16161a"), 2 if on else 1))
        p.drawRect(r)
        self._draw_fades(p, kind, c, r, tr, on)

    def _fade_x(self, c, r, names):
        """Locul celor două mânere din colțurile de sus."""
        d, out = self._drag, []
        for k, name in enumerate(names):
            v = d["fade"] if d and d.get("fade") is not None and d.get("c") is c and d["kind"].endswith(f"-{name}") else getattr(c, name)
            w = min(v * self.px, r.width())
            out.append((r.left() + w if k == 0 else r.right() - w, w))
        return out

    def _draw_fades(self, p, kind, c, r, tr, on):
        names = self._fades(kind, c, tr)
        if not names or r.width() < 30 or r.height() < 22:
            return
        low = r.bottom() - (16 if r.height() > 40 else 0)
        busy = on or self.over == (kind, self._id(kind, c), tr[0]) or self._drag and self._drag.get("c") is c
        for (x, w), side, s in zip(self._fade_x(c, r, names), (r.left(), r.right()), (1, -1)):
            if w > 1:
                p.setPen(QPen(QColor(255, 255, 255, 170), 1.2))
                p.setBrush(QColor(0, 0, 0, 110))
                p.drawPolygon(QPolygonF([QPointF(side, r.top() + 1), QPointF(x, r.top() + 1), QPointF(side, low)]))
            if busy or w > 1:
                p.setPen(QPen(QColor("#101012"), 1))
                p.setBrush(QColor("#ffffff"))
                p.drawRect(QRectF(min(max(x, r.left() + 1), r.right() - 8) if s > 0 else max(min(x, r.right() - 1) - 7, r.left() + 1), r.top() + 1, 7, 8))

    @staticmethod
    def _vol_y(r, db):
        """Înălțimea liniei de volum: 0 dB la o treime de sus, ca în Resolve."""
        top, h = r.top() + 3, r.height() - 20
        return top + h * (min(max(1 - db / 24, 0), 1) / 3 if db >= 0 else 1 / 3 + min(-db / 60, 1) * 2 / 3)

    def _db(self, r, y):
        f = min(max((y - r.top() - 3) / max(r.height() - 20, 1), 0), 1)
        return round((1 - f * 3) * 24 if f < 1 / 3 else -(f - 1 / 3) * 90, 1)

    def _volume(self, p, c, r):
        d = self._drag
        db = d["db"] if d and d.get("db") is not None and d.get("c") is c else c.volume_db
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.2))
        if getattr(c, "vol_anim", None):
            pts = [QPointF(self.x(P.tl_time(self.tl, "audio" if hasattr(c, "track") else "clip", c, k["t"])), self._vol_y(r, k["v"])) for k in c.vol_anim]
            pts = [QPointF(r.left(), pts[0].y()), *pts, QPointF(r.right(), pts[-1].y())]
            p.drawPolyline([QPointF(min(max(q.x(), r.left()), r.right()), q.y()) for q in pts])
        else:
            y = self._vol_y(r, db)
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))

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
    def _locked(self, tr):
        return bool(self._mix(tr).get("lock"))

    def _hit(self, q):
        """(fel, element, ce parte) de sub mouse."""
        for c, r in self._trans():
            if not self._locked("V1") and r.adjusted(-2, 0, 3, 0).contains(q) and q.y() < r.top() + r.height() * .62:
                return "trans", c, "out" if abs(q.x() - r.right()) < 5 else "in" if abs(q.x() - r.left()) < 5 else ""
        rows = [x for x in reversed(list(self._items())) if not self._locked(x[3]) and x[2].adjusted(-3, 0, 3, 0).contains(q)]
        rows.sort(key=lambda x: not x[2].left() <= q.x() < x[2].right() + 1)      # la o tăietură contează de care parte ești
        for kind, c, r, tr in rows:
            edge = "in" if abs(q.x() - r.left()) < 6 else "out" if abs(q.x() - r.right()) < 6 else ""
            self._on = tr
            names = self._fades(kind, c, tr)
            if names and r.width() > 30 and r.height() >= 22 and q.y() < r.top() + 11:
                for k, (x, _) in zip(names, self._fade_x(c, r, names)):
                    x = min(max(x, r.left() + 7.5), r.right() - 7.5)      # ultimii 2 px rămân ai marginii: acolo se scurtează clipul
                    if abs(q.x() - x) < 5.5:
                        return kind, c, k
            if tr[0] == "A" and kind != "sfx" and not edge and r.height() > 26 and not getattr(c, "vol_anim", None) and abs(q.y() - self._vol_y(r, c.volume_db)) < 4:
                return kind, c, "vol"
            return kind, c, edge if r.width() > 16 and kind in ("clip", "broll", "title", "audio") else ""
        return None

    def _snapped(self, t, skip=()):
        if not self.snap or not self.tl:
            return t
        marks = [self.t, *self.starts, self.tl.duration, *(m.t for m in self.tl.markers), *(v for x in self.tl.texts if x.id not in skip for v in (x.start, x.end)),
                 *(v for x in (*self.tl.broll, *self.tl.audio) if x.id not in skip for v in (x.start, x.end)), *(v for v in self.span if v is not None)]
        n = min(marks, key=lambda m: abs(m - t))
        return n if abs(n - t) * self.px < 8 else t

    def _start(self, kind, c):
        return self.starts[next(k for k, x in enumerate(self.tl.clips) if x.id == c.id)] if kind == "clip" else getattr(c, "start", getattr(c, "at", 0.0))

    def mousePressEvent(self, e):  # noqa: N802
        if not self.tl:
            return
        q = e.position()
        if e.button() == Qt.MouseButton.MiddleButton:
            self._drag = {"kind": "pan", "x": q.x(), "x0": self.x0}
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if q.x() < LEFT:
            for name, y, h in self._tracks():
                for what, r in self._buttons(name, y, h):
                    if what != "tag" and r.adjusted(-2, -2, 2, 2).contains(q):
                        self.edit.emit("track", {"name": MIX.get(name, name), {"M": "mute", "S": "solo"}.get(what, what): None})
            return
        if q.y() < RULER:
            m = next((m for m in self.tl.markers if abs(self.x(m.t) - q.x()) < 6 and q.y() > RULER - 19), None)
            if m:
                self.pick([("marker", m.id)])
                self._drag = {"kind": "marker", "c": m, "x": q.x(), "line": None}
                self.seek.emit(m.t)
                return
            if self.centered:                          # rigla se trage pe sub playhead
                self._drag = {"kind": "scrub", "x": q.x(), "t": self.t, "far": False}
                return
            self._drag = {"kind": "seek"}
            self.seek.emit(self.time(q.x()))
            return
        hit = self._hit(q)
        if self.blade:
            t = self._snapped(self.time(q.x()))
            if hit and hit[0] == "clip":
                self.edit.emit("split", {"t": t})
            elif hit and hit[0] in ("broll", "title", "audio"):
                self.edit.emit("cut_at", {"items": [(hit[0], hit[1].id)], "t": t})
            return
        more = e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        if not hit:
            if not more:
                self.pick([])
            self._drag = {"kind": "box", "at": q, "r": QRectF(q, q), "had": self.picked() if more else []}
        else:
            kind, c, edge = hit
            it = (kind, self._id(kind, c))
            if more:
                rows = self.picked()
                self.pick([x for x in rows if x != it] if it in rows else [it, *rows])
                return
            if it not in self.picked():
                self.more = set()
            else:
                self.more = (self.more | {self.sel}) - {it, ("", "")}
            self.sel = it
            self.selected.emit(*it)
            if edge == "vol":
                self._drag = {"kind": f"{kind}-vol", "c": c, "x": q.x(), "line": None, "db": None}
            elif edge.startswith(("fade", "vin", "vout")):
                self._drag = {"kind": f"{kind}-{edge}", "c": c, "x": q.x(), "line": None, "fade": None}
            else:
                self._drag = {"kind": f"{kind}-{edge or 'move'}", "c": c, "x": q.x(), "y": q.y(), "line": None, "tr": self._on, "all": [x for x in self.picked() if x[0] in ("broll", "title", "audio")]}
        self.update()

    def _cursor(self, q):
        hit = self._hit(q) if q.y() >= RULER and q.x() >= LEFT else None
        S = Qt.CursorShape
        if self.blade:
            return S.CrossCursor
        if hit and hit[2] == "vol":
            return S.SizeVerCursor
        if hit and hit[2].startswith(("fade", "vin", "vout")):
            return S.PointingHandCursor
        return S.SplitHCursor if hit and hit[2] else S.SizeHorCursor if hit and self.mode == "trim" and hit[0] == "clip" else S.ArrowCursor

    def mouseMoveEvent(self, e):  # noqa: N802
        q, d = e.position(), self._drag
        if not self.tl:
            return
        if not d:
            self.setCursor(self._cursor(q))
            hit = self._hit(q) if q.y() >= RULER and q.x() >= LEFT else None
            over = (hit[0], self._id(hit[0], hit[1]), self._on[0]) if hit else None
            if over != self.over:                      # mânerele de fade apar pe clipul de sub mouse
                self.over = over
                self.update()
            return
        kind = d["kind"]
        if kind == "seek":
            self.seek.emit(self._snapped(self.time(q.x())) if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else self.time(q.x()))
        elif kind == "scrub":
            d["far"] = d["far"] or abs(q.x() - d["x"]) > 3
            if d["far"]:
                self.seek.emit(max(0, d["t"] - (q.x() - d["x"]) / self.px))
        elif kind == "pan":
            self.x0 = max(0, d["x0"] - (q.x() - d["x"]) / self.px)
        elif kind == "box":
            d["r"] = QRectF(d["at"], q).normalized()
            hit = [(k, self._id(k, c)) for k, c, r, tr in self._items() if tr != "A1" and r.intersects(d["r"]) and not self._locked(tr)]
            self.pick(dict.fromkeys([*d["had"], *hit]))
        elif kind.endswith("-vol"):
            r = next(r for k, c, r, tr in self._items() if c is d["c"] and tr[0] == "A")
            d["db"], d["line"] = self._db(r, q.y()), d["x"]
        elif kind.partition("-")[2] in ("fade_in", "fade_out", "vin", "vout"):
            name = kind.partition("-")[2]
            snd = name.startswith("fade")
            r, tr = next((r, tr) for k, c, r, tr in self._items() if c is d["c"] and (tr[0] == "A") == snd)
            names = self._fades(kind.partition("-")[0], d["c"], tr)
            other = getattr(d["c"], names[1 - names.index(name)])
            w = q.x() - r.left() if name.endswith("in") else r.right() - q.x()
            whole = d["c"].duration if hasattr(d["c"], "duration") else d["c"].end - d["c"].start
            d["fade"], d["line"] = round(min(max(w / self.px, 0), max(whole - other, 0)), 3), d["x"]
            if d["fade"] * self.px < 4:
                d["fade"] = 0.0
        elif kind.endswith("-move"):
            if max(abs(q.x() - d["x"]), abs(q.y() - d["y"])) > 3 or d["line"] is not None:
                self._move(d, q)
        elif abs(q.x() - d["x"]) > 3 or d["line"] is not None:
            d["line"] = self.x(self._snapped(self.time(q.x()), (self._id("", d["c"]),)))
        self.update()

    def _move(self, d, q):
        """Un element tras: `d["go"]` = operația care se face la eliberare, iar `ghost` arată unde cade."""
        c, kind = d["c"], d["kind"][:-5]
        i, row, go = self._id(kind, c), self._where(q.y()), None
        s0 = self._start(kind, c)
        m = self.assets.get(getattr(c, "asset", None) or getattr(c, "kind", None))
        name = m.path.replace("\\", "/").rsplit("/", 1)[-1] if m else "Adjustment Clip" if getattr(c, "adjust", False) else (getattr(c, "text", "") or getattr(c, "kind", "") or getattr(c, "block", "")).split("\n")[0]
        dur = c.duration if hasattr(c, "duration") else c.end - c.start if hasattr(c, "end") else (m.duration if m else .8)
        near = row != d["tr"] and abs(q.x() - d["x"]) < 12      # tras drept în sus sau în jos: rămâne exact la timpul lui
        t = s0 if near else self._snapped(max(0, s0 + (q.x() - d["x"]) / self.px), (i,))
        d["line"], to = self.x(t), row
        if kind == "clip" and self.mode == "trim":
            d["line"], d["go"], self.ghost = q.x(), None, None    # slip: se schimbă doar momentul din sursă
            return
        if kind == "clip" and d["tr"] == "A1" and row[0] == "A" and row != "A1":
            to = row if self._free(row) else "A+"
            go = ("detach", {"cid": i, "at": t, "track": self._free(row)})
        elif kind == "clip" and row[0] == "V" and row != "V1":
            go = ("lift", {"cid": i, "at": t, "track": self._level(row)})
        elif kind == "clip":
            to, marks = "V1", [*self.starts, self.tl.duration]
            k = min(range(len(marks)), key=lambda k: abs(self.x(marks[k]) - q.x()))
            d["line"], j = self.x(marks[k]), next(j for j, x in enumerate(self.tl.clips) if x.id == i)
            go = ("move", {"cid": i, "to": k}) if k not in (j, j + 1) and abs(q.x() - d["x"]) > 3 else None
        elif kind in ("broll", "title"):
            if row[0] == "A" or row == "V1":
                to = "V1" if kind == "broll" and not c.adjust else "V2"
            n = self._level(to)
            if to == "V1":
                go = ("lower", {"bid": i, "at": t})
            elif len(d["all"]) > 1:
                go = ("move_many", {"items": d["all"], "dt": t - s0, "dv": n - self.tl.level(c)})
            else:
                go = ("arrange", {"kind": kind, "i": i, "start": t, "track": n})
        elif kind in ("graphic", "motion"):
            to, go = d["tr"], ("arrange", {"kind": kind, "i": i, "start": t})
        elif kind == "audio":
            to = "A+" if row[0] == "A" and row != d["tr"] and not self._free(row) and row != "A1" else row if self._free(row) else d["tr"]
            n = self._free(to) or max(x.track for x in self.tl.audio) + 1
            go = ("move_many", {"items": d["all"], "dt": t - s0, "dv": c.track - n}) if len(d["all"]) > 1 else ("arrange", {"kind": kind, "i": i, "start": t, "track": n})
        elif kind != "music" and (row == d["tr"] or row[0] != "A" or row == "A1" or not m):
            to = d["tr"]
            go = ("voice", {"start": round(t, 3)}) if kind == "voice" else ("sfx_change", {"i": i, "at": round(t, 3)})
        elif m:
            to = row if self._free(row) else "A+" if row not in (d["tr"], "A1") and row[0] == "A" else d["tr"]
            go = ("to_audio", {"kind": kind, "i": i, "start": t, "track": self._free(row)})
        d["go"] = go
        if to in ("V+", "A+") or to in self.names():
            self.ghost = (to, t, dur, name, None)

    def mouseReleaseEvent(self, e):  # noqa: N802
        d, self._drag, self.ghost = self._drag, None, None
        if d and d["kind"] == "scrub" and not d["far"]:
            self.seek.emit(self.time(d["x"]))
        if not d or d.get("line") is None:
            self.update()
            return
        c, kind = d["c"], d["kind"]
        what, _, edge = kind.partition("-")
        t = self.time(d["line"])
        if kind == "marker":
            self.edit.emit("marker", {"t": round(t, 4), "i": c.id})
        elif edge == "vol":
            if d["db"] is not None:
                self.edit.emit({"clip": "param", "audio": "param", "music": "music", "voice": "voice"}[what],
                               {"fn": "put", "kind": what, "i": c.id, "values": {"vol.db": d["db"]}, "t": self.t} if what in ("clip", "audio") else {"volume_db": d["db"]})
        elif edge.startswith(("fade", "vin", "vout")):
            if d["fade"] is not None:
                self.edit.emit("fields", {"kind": what, "i": c.id, edge: d["fade"]})
        elif kind == "clip-move" and self.mode == "trim":
            self.edit.emit("slip", {"cid": c.id, "dt": (d["x"] - d["line"]) / self.px})
        elif edge == "move":
            if d.get("go"):
                self.edit.emit(*d["go"])
        elif what == "trans" and edge in ("in", "out"):
            s = self._start("clip", c)
            half = abs(t - s - c.transition.duration / 2)
            self.edit.emit("transition", {"cid": c.id, "duration": max(2 * half, 2 / self.tl.fps)})
        elif edge in ("in", "out"):
            start = self._start(what, c)
            end = c.end if what == "title" else start + c.duration
            dt = t - (start if edge == "in" else end)
            if what == "clip":
                i = next(k for k, x in enumerate(self.tl.clips) if x.id == c.id)
                other = c if edge == "in" else self.tl.clips[i + 1] if i + 1 < len(self.tl.clips) else None
                if self.mode == "trim" and other and (edge == "out" or i):
                    self.edit.emit("roll", {"cid": other.id, "dt": dt})
                else:
                    self.edit.emit("trim", {"cid": c.id, "edge": edge, "dt": dt})
            elif what == "title":
                self.edit.emit("title_move", {"i": c.id, "edge": edge, "dt": dt})
            else:
                self.edit.emit("broll_change", {"bid": c.id, "edge": edge, "dt": dt})
        self.update()

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        q = e.position()
        if not self.tl or q.x() < LEFT:
            return
        if q.y() < RULER:
            m = next((m for m in self.tl.markers if abs(self.x(m.t) - q.x()) < 6), None)
            if m:
                self.opened.emit("marker", m.id)
            return
        hit = self._hit(q)
        if hit:
            self.opened.emit(hit[0], self._id(hit[0], hit[1]))

    def contextMenuEvent(self, e):  # noqa: N802
        q = QPointF(e.pos())
        if not self.tl or q.x() < LEFT:
            return
        m = next((m for m in self.tl.markers if abs(self.x(m.t) - q.x()) < 6), None) if q.y() < RULER else None
        hit = self._hit(q) if q.y() >= RULER else None
        it = ("marker", m.id) if m else (hit[0], self._id(hit[0], hit[1])) if hit else None
        if it and it not in self.picked():
            self.pick([it])
        self.menu.emit(it, e.globalPos())

    def wheelEvent(self, e):  # noqa: N802
        d = e.angleDelta().y() or e.angleDelta().x()
        if e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.zoom(1.0015 ** d, e.position().x())
        else:
            if self.centered:
                self.seek.emit(max(0, self.t - d / self.px))
                return
            if e.modifiers() & Qt.KeyboardModifier.ShiftModifier or e.position().x() < LEFT:
                self.y0 = max(0, self.y0 - d / 4)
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
        """Pista și timpul unde cade; peste V1 doar dacă are peste ce sta."""
        first = cargo[0]
        m = self.assets.get(first[0]) if isinstance(first, tuple) else None
        name = (m.path if m else str(first)).replace("\\", "/").rsplit("/", 1)[-1]
        sound = not m.has_video if m else name.lower().endswith((".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"))
        dur = 4.0 if not m else (first[2] if first[2] is not None else m.duration) - (first[1] or 0)
        t, row = self._snapped(self.time(pos.x())), self._where(pos.y())
        last = max(self.tl.duration - .1, 0)
        if sound:
            if row == "A2" or not self.tl.clips:       # pe pista de muzică: se repetă și coboară sub voce
                return "A2" if "A2" in self.names() else "A1", 0.0, dur, name, None
            return row if self._free(row) else "A+", min(t, last), dur, name, None
        if row[0] == "V" and row != "V1" and self.tl.clips:
            return row, min(t, last), dur, name, None
        at = min([*self.starts, self.tl.duration], key=lambda k: abs(k - self.time(pos.x())))
        return "V1", at, dur, name, at

    def _aim(self, what, pos):
        """Unde cade un efect: (ținta, timpul, conturul de desenat)."""
        kind, _, key = what.partition("|")
        t = self._snapped(self.time(pos.x()))
        if kind in ("trans", "afade"):
            cuts = list(zip(self.starts, self.tl.clips))[1:]
            if not cuts:
                return None, t, None
            s, c = min(cuts, key=lambda r: abs(r[0] - self.time(pos.x())))
            y, h = next(((y, h) for n, y, h in self._tracks() if n == ("V1" if kind == "trans" else "A1")), (0, 0))
            if not h:                                 # Fairlight arată doar sunetul
                return None, t, None
            return ("clip", c.id), s, QRectF(self.x(s) - self.px / 2, y + 2, max(self.px, 10), h - 4)
        if kind in ("fx", "afx", "fusion"):
            for k, c, r, tr in reversed(list(self._items())):
                if r.contains(pos) and k in (("clip", "broll") if kind == "fx" else ("clip",)) and not self._locked(tr):
                    return (k, c.id), t, r
            return None, t, None
        if not self.tl.clips and kind != "gen":
            return None, t, None
        t = min(t, max(self.tl.duration - .1, 0))
        name = key or kind
        if kind == "title":
            row = self._where(pos.y())
            row = row if row[0] == "V" and row != "V1" else None
            self.ghost = (row or "V3", t, min(5.0, self.tl.duration - t), {**TITLES, **FUSION_TITLES}[key][0].split("\n")[0], None)
            return ("track", self._level(row) if row else None), t, None
        elif kind == "adjust":
            row = self._where(pos.y())
            row = row if row[0] == "V" and row != "V1" else None
            self.ghost = (row or "V2", t, min(5.0, self.tl.duration - t), "Adjustment Clip", None)
            return ("track", self._level(row) if row else None), t, None
        elif kind == "sfx":
            self.ghost = ("A4" if "A4" in self.names() else "A+", t, .8, name, None)
        elif key in GENERATORS:
            row = self._where(pos.y())
            if row[0] == "V" and row != "V1" and self.tl.clips:
                self.ghost = (row, t, 5.0, name, None)
                return (row, ""), t, None
            t = min([*self.starts, self.tl.duration], key=lambda k: abs(k - self.time(pos.x())))
            self.ghost = ("V1", t, 5.0, name, t)
            return ("V1", ""), t, None
        return ("", ""), t, None

    def dragEnterEvent(self, e):  # noqa: N802
        if self.tl and e.mimeData().hasFormat(EFFECT):
            self.ghost = None
            aim, _, self.effect_ghost = self._aim(bytes(e.mimeData().data(EFFECT)).decode(), e.position())
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept() if aim is not None else e.ignore()
            self.update()
            return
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
        self.ghost = self.effect_ghost = None
        self.update()

    def dropEvent(self, e):  # noqa: N802
        if self.tl and e.mimeData().hasFormat(EFFECT):
            what = bytes(e.mimeData().data(EFFECT)).decode()
            aim, t, _ = self._aim(what, e.position())
            self.ghost = self.effect_ghost = None
            if aim is not None:
                e.setDropAction(Qt.DropAction.CopyAction)
                e.accept()
                self.effect.emit(what, aim, t)
            self.update()
            return
        cargo = self._cargo(e.mimeData()) if self.tl else None
        self.ghost = None
        if cargo:
            tr, t, *_ = self._place(cargo, e.position())
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self.dropped.emit(cargo, tr, t)
        self.update()
