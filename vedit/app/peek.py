"""Titlul de sub cursor, în viewer: doar textul, pe negru; stânga-dreapta pe rând = momentul din animație."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QObject, Signal

from ..timeline import Timeline
from .edits import new_title
from .library import title_of
from .live import Text

LONG = 5.0          # cât ține un titlu pus pe timeline


class Peek(QObject):
    ready = Signal()

    def __init__(self, win):
        super().__init__(win)
        self.win, self.text, self.what, self.f, self.view = win, None, "", 0.0, None
        self.ready.connect(self._draw)

    def show(self, what: str, f: float):
        """`f`: 0 la marginea din stânga a rândului, 1 la cea din dreapta. Fără `what`, viewerul revine la montaj."""
        w = self.win
        if not what.startswith("title|") or w.page not in ("Edit", "Cut") or not w.player or w.player.playing:
            return self.hide()
        if self.text is None:
            self.text = Text(self.ready.emit)
        if what != self.what:
            tl = w.player.tl
            text, style, anim = title_of(what[6:], tl.width, tl.height)
            k = min(1.0, 720 / max(tl.width, tl.height))
            self.size = (round(tl.width * k) // 2 * 2, round(tl.height * k) // 2 * 2)
            one = Timeline(width=tl.width, height=tl.height, fps=tl.fps, brand=tl.brand, texts=[new_title(what[6:], text, style, anim, 0.0, LONG, 3)])
            self.text.load(one, self.size)
            self.what = what
        view = w.tr
        if self.view not in (None, view):
            self.hide(keep=True)
        self.view, self.f = view, min(max(f, 0.0), 1.0)
        self._draw()

    def _draw(self):
        if not self.view:
            return
        q, fps = self.text, self.text.fps
        t = round(self.f * (LONG * fps - 1)) / fps
        if q.has(t):
            W, H = self.size
            img, r = np.zeros((H, W, 3), np.uint8), q.at(t, False)
            if r:
                x, y, a = r
                h, w = a.shape[:2]
                img[y:y + h, x:x + w] = a[..., :3].astype(np.uint16) * a[..., 3:] // 255
            self.view.view.set_peek(img)
            self.view.bar.f = self.f
            self.view.bar.update()
        order = sorted(range(int(LONG)), key=lambda s: abs(s - int(t)))          # întâi secunda de sub cursor, apoi vecinele, una câte una
        s = next((s for s in order if not q.has((np.ceil(s * fps) + .01) / fps)), None)
        if s is not None:
            q.ahead(s, 1)

    def hide(self, keep=False):
        v, self.view = self.view, None
        if not keep:
            self.what = ""
        if v:
            v.view.set_peek(None)
            pl = self.win.player
            if pl:
                v.bar.f = min(pl.t / max(pl.dur, 1e-6), 1)
                v.bar.update()

    def close(self):
        self.hide()
        if self.text:
            self.text.close()
            self.text = None
