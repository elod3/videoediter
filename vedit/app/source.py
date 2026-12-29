"""Viewerul Source din pagina Edit: un fișier din Media Pool, cu In și Out, gata de tras pe timeline."""
from __future__ import annotations

import threading
import time

import cv2
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme as T
from .icons import tool
from .media import Reader
from .timelineview import asset_mime, playhead, timecode
from .widgets import head, to_image


class Bar(QWidget):
    """Bara de sub un viewer: playhead roșu și, la Source, zona dintre In și Out."""
    seek = Signal(float)

    def __init__(self, red=True):
        super().__init__()
        self.setFixedHeight(18)
        self.f, self.span, self.red = 0.0, None, red

    def paintEvent(self, _):  # noqa: N802
        p, w = QPainter(self), self.width() - 28
        p.fillRect(14, 10, w, 2, QColor("#0c0c0e"))
        p.fillRect(14, 12, w, 1, QColor("#45454c"))
        if self.span:
            p.fillRect(QRectF(14 + self.span[0] * w, 9, max(1, (self.span[1] - self.span[0]) * w), 3), QColor("#b9b9be"))
        x = 14 + self.f * w
        if self.red:
            playhead(p, x, 1, 17)
        else:
            p.fillRect(QRectF(x - 1.5, 5, 3, 11), QColor("#f0f0f2"))

    def mousePressEvent(self, e):  # noqa: N802
        self.seek.emit(min(max((e.position().x() - 14) / max(self.width() - 28, 1), 0), 1))

    mouseMoveEvent = mousePressEvent  # noqa: N815


class Screen(QWidget):
    def __init__(self, src):
        super().__init__()
        self.src, self.img, self._press = src, None, None
        self.setMinimumSize(160, 120)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(T.HEAD))
        W, H = self.width(), self.height()
        w = min(W - 24, H * 16 / 9)
        p.fillRect(QRectF((W - w) / 2, (H - w * 9 / 16) / 2, w, w * 9 / 16), QColor("#000000"))
        if self.img:
            k = min(W / self.img.width(), H / self.img.height())
            a, b = self.img.width() * k, self.img.height() * k
            p.drawImage(QRectF((W - a) / 2, (H - b) / 2, a, b), self.img)
        elif not self.src.aid:
            p.setPen(QColor("#5a5a62"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Dublu-clic pe un clip din Media Pool")

    def mousePressEvent(self, e):  # noqa: N802
        self.src.setFocus()
        self._press = e.position()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._press is None or not self.src.aid or (e.position() - self._press).manhattanLength() < 10:
            return
        self._press = None
        d = QDrag(self)
        d.setMimeData(asset_mime(self.src.aid, self.src.a, self.src.b))
        if self.img:
            d.setPixmap(QPixmap.fromImage(self.img.scaledToWidth(110, Qt.TransformationMode.SmoothTransformation)))
        d.exec(Qt.DropAction.CopyAction)


class Source(QWidget):
    insert = Signal(str, str, float, float)          # ce fel (append / place), fișierul, in, out
    ready = Signal(object)

    def __init__(self):
        super().__init__(objectName="panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.aid, self.m, self.t, self.a, self.b, self.playing = None, None, 0.0, 0.0, 0.0, False
        self.screen, self.bar = Screen(self), Bar()
        self.name, self.tc, self.dur = QLabel("Source", objectName="title"), QLabel("00:00:00:00"), QLabel("00:00:00:00", objectName="dim")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        h = head("", self.tc)
        h.layout().itemAt(0).widget().hide()
        h.layout().insertWidget(0, self.dur)
        h.layout().insertStretch(1)
        h.layout().insertWidget(2, self.name)
        lay.addWidget(h)
        lay.addWidget(self.screen, 1)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.setContentsMargins(10, 3, 10, 6)
        row.setSpacing(8)
        row.addStretch()
        self.b_play = tool("play", "Play / Stop: fără sunet (Space, cu viewerul ales)", 18, fn=self.toggle)
        for b in (tool("prev", "începutul", 18, fn=lambda: self.go(0)), tool("rev", "un cadru înapoi", 18, fn=lambda: self.step(-1)), self.b_play,
                  tool("play", "un cadru înainte", 14, fn=lambda: self.step(1)), tool("next", "sfârșitul", 18, fn=lambda: self.go(1e9))):
            row.addWidget(b)
        row.addStretch()
        for b in (tool("mark_in", "Mark In (I)", 16, fn=lambda: self.mark("a")), tool("mark_out", "Mark Out (O)", 16, fn=lambda: self.mark("b"))):
            row.addWidget(b)
        lay.addLayout(row)
        self.bar.seek.connect(lambda f: self.m and self.go(f * self.m.duration))
        self.ready.connect(self._show)
        self.timer = QTimer(self, interval=30)
        self.timer.timeout.connect(self._tick)
        self._ask, self._want, self._stop = None, threading.Event(), False
        threading.Thread(target=self._work, name="vedit-source", daemon=True).start()

    def _work(self):
        path, r = None, None
        while True:
            self._want.wait()
            self._want.clear()
            if self._stop:
                return r and r.close()
            job = self._ask
            if not job:
                continue
            try:
                if job[0] != path:
                    if r:
                        r.close()
                    r, path = Reader(job[0]), job[0]
                x = r.at(job[1])
                if x is None:
                    continue
                turn = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(job[2])
                k = 720 / max(x.shape[:2])
                x = cv2.resize(x, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else x
                x = cv2.rotate(x, turn) if turn is not None and (x.shape[1] > x.shape[0]) != (job[3] > job[4]) else x
                self.ready.emit((job, to_image(x)))
            except RuntimeError:
                return
            except Exception:  # noqa: BLE001 - un fișier care nu se deschide lasă ecranul gol, restul merge
                path = r = None

    def close_all(self):
        self.timer.stop()
        self._stop = True
        self._want.set()

    def load(self, aid, m, still=False):
        self.aid, self.m, self.a, self.b = aid, m, 0.0, min(m.duration, 5.0) if still else m.duration
        self.stop()
        self.screen.img = None
        self.name.setText(m.path.replace("\\", "/").rsplit("/", 1)[-1])
        self.go(0)

    def clear(self):
        self.stop()
        self.aid = self.m = self.screen.img = None
        self.name.setText("Source")
        self.update()

    def _show(self, r):
        job, img = r
        if self.m and job[0] == self.m.path:
            self.screen.img = img
            self.screen.update()

    def go(self, t):
        if not self.m:
            return
        fps = self.m.fps or 25
        self.t = min(max(t, 0), max(self.m.duration - 1 / fps, 0))
        self.tc.setText(timecode(self.t, fps, 0))
        self.dur.setText(timecode(self.b - self.a, fps, 0))
        self.bar.f, self.bar.span = self.t / max(self.m.duration, 1e-6), (self.a / self.m.duration, self.b / self.m.duration)
        self.bar.update()
        if self.m.has_video:
            self._ask = (self.m.path, self.t, self.m.rotation % 360, self.m.width, self.m.height)
            self._want.set()

    def step(self, n):
        self.stop()
        if self.m:
            self.go(self.t + n / (self.m.fps or 25))

    def mark(self, k):
        if self.m:
            a, b = (self.t, self.b if self.b > self.t + .1 else self.m.duration) if k == "a" else (self.a if self.a < self.t - .1 else 0.0, self.t + 1 / (self.m.fps or 25))
            self.a, self.b = a, min(b, self.m.duration)
            self.go(self.t)

    def toggle(self):
        if self.playing:
            self.stop()
        elif self.m:
            self.playing, self._base, self._wall = True, self.t if self.t < self.m.duration - .1 else 0.0, time.perf_counter()
            self.timer.start()

    def stop(self):
        self.playing = False
        self.timer.stop()

    def _tick(self):
        t = self._base + time.perf_counter() - self._wall
        self.go(t)
        if t >= self.m.duration:
            self.stop()

    def send(self, what):
        if self.aid:
            self.insert.emit(what, self.aid, self.a, self.b)
