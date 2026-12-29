"""Pagina Fairlight: metere, transport, timeline-ul de sunet și mixerul. Tot aici, meterele folosite și în Cut."""
from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSplitter, QToolButton, QVBoxLayout, QWidget

from . import theme as T
from .channel import Curve, Dynamics, Equalizer, Knee
from .icons import tool
from .widgets import head

BUS = ("BUS", "Bus 1", "Bus 1")


def strips(tl) -> list[tuple[str, str, str]]:
    """Canalele mixerului: pistele de sunet care există acum, apoi Bus 1."""
    return [*(tl.sounds() if tl else [("A1", "A1", "Audio 1")]), BUS]


MARKS = (0, -5, -10, -15, -20, -30, -40, -50)


def _f(db):
    """dB -> înălțime 0..1, mai rar jos, ca pe meterele din Resolve."""
    return min(max(1 + db / 60, 0), 1) ** 1.5 if db > -60 else 0.0


class Meter(QWidget):
    def __init__(self, scale=True, w=0):
        super().__init__()
        self.scale, self.v, self.peak = scale, [-100.0, -100.0], [-100.0, -100.0]
        self.setFixedWidth(w or (44 if scale else 18))
        self.setMinimumHeight(60)

    def set(self, lr):
        for k in (0, 1):
            self.v[k] = max(lr[k], self.v[k] - 1.6)              # cade lin
            self.peak[k] = max(lr[k], self.peak[k] - .35)
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        h, x0 = self.height() - 12, self.width() - 16
        g = QLinearGradient(0, 6 + h, 0, 6)
        for a, c in ((0, "#2f9e4f"), (_f(-18), "#4fd06a"), (_f(-9), "#e6d23c"), (_f(-3), "#e8743a"), (1, "#ff3b30")):
            g.setColorAt(a, QColor(c))
        for k in (0, 1):
            r = QRectF(x0 + k * 7, 6, 6, h)
            p.fillRect(r, QColor("#0d0d0f"))
            y = h * _f(self.v[k])
            p.fillRect(QRectF(r.left(), 6 + h - y, 6, y), g)
            if self.peak[k] > -60:
                p.fillRect(QRectF(r.left(), 6 + h - h * _f(self.peak[k]), 6, 1.6), QColor("#ffffff" if self.peak[k] < 0 else T.RED))
        if self.scale:
            f = p.font()
            f.setPixelSize(9)
            p.setFont(f)
            p.setPen(QColor(T.DIM))
            last = -20
            for m in MARKS:
                y = 6 + h - h * _f(m)
                if y - last > 10:
                    p.drawText(QRectF(0, y - 6, x0 - 5, 12), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, str(m))
                    p.fillRect(QRectF(x0 - 4, y, 3, 1), QColor("#55555c"))
                    last = y


class Fader(QWidget):
    moved = Signal(float, bool)

    def __init__(self):
        super().__init__()
        self.db = 0.0
        self.setMinimumSize(26, 80)
        self.setToolTip("volumul pistei: trage, dublu-clic pentru 0 dB")

    def _y(self, db):
        return 14 + (1 - (min(max(db, -60), 10) + 60) / 70) ** 1 * (self.height() - 28)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.width() / 2
        p.fillRect(QRectF(c - 1, 14, 2, self.height() - 28), QColor("#0c0c0e"))
        p.fillRect(QRectF(c - 9, self._y(0), 5, 1), QColor("#c9c9cd"))
        y = self._y(self.db)
        g = QLinearGradient(0, y - 11, 0, y + 11)
        for a, col in ((0, "#d8d8dc"), (.46, "#9c9ca2"), (.5, "#2b2b30"), (.54, "#9c9ca2"), (1, "#c4c4c9")):
            g.setColorAt(a, QColor(col))
        p.setPen(QPen(QColor("#101012"), 1))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(c - 6.5, y - 11, 13, 22), 2, 2)

    def _go(self, e, done):
        self.db = round((1 - (e.position().y() - 14) / max(self.height() - 28, 1)) * 70 - 60, 1)
        self.db = min(max(self.db, -60), 10)
        self.db = 0.0 if abs(self.db) < .6 else self.db
        self.update()
        self.moved.emit(self.db, done)

    def mousePressEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseMoveEvent(self, e):  # noqa: N802
        self._go(e, False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self._go(e, True)

    def mouseDoubleClickEvent(self, _):  # noqa: N802
        self.db = 0.0
        self.update()
        self.moved.emit(0.0, True)


class Strip(QWidget):
    def __init__(self, mixer, key, tag, name):
        super().__init__(objectName="strip")
        self.setFixedWidth(68)
        self.key = key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.setSpacing(4)
        line = QWidget()
        line.setFixedHeight(3)
        line.setStyleSheet(f"background: {T.CLIP if key == 'BUS' else T.SOUND};")
        lay.addWidget(line)
        lay.addWidget(QLabel(tag, alignment=Qt.AlignmentFlag.AlignCenter))
        self.fx = None
        if key == "A1":
            self.fx = QToolButton(text="FX  +", objectName="track", toolTip="curăță sunetul clipului de sub playhead: Noise Reduction, Voice Isolation")
            self.fx.clicked.connect(mixer.effects)
            lay.addWidget(self.fx, 0, Qt.AlignmentFlag.AlignHCenter)
        else:
            lay.addSpacing(24)
        self.eq, self.dyn = Curve(), Knee()
        self.eq.clicked.connect(lambda: mixer.open("eq", key, name))
        self.dyn.clicked.connect(lambda: mixer.open("dyn", key, name))
        box = QVBoxLayout()
        box.setContentsMargins(5, 0, 5, 0)
        box.setSpacing(3)
        box.addWidget(self.eq)
        box.addWidget(self.dyn)
        lay.addLayout(box)
        lab = QLabel(name, alignment=Qt.AlignmentFlag.AlignCenter)
        lab.setStyleSheet(f"color: {T.AMBER if key != 'BUS' else T.TEXT}; font-size: 11px;")
        lay.addWidget(lab)
        row = QHBoxLayout()
        row.setSpacing(3)
        row.addStretch()
        self.b = {}
        for t, k in (("S", "solo"), ("M", "mute")) if key != "BUS" else (("M", "mute"),):
            b = QToolButton(text=t, objectName="track", checkable=True, toolTip={"solo": "Solo", "mute": "Mute"}[k])
            b.clicked.connect(lambda _=False, k=k: mixer.edit.emit("track", {"name": key, k: None}))
            row.addWidget(b)
            self.b[k] = b
        row.addStretch()
        lay.addLayout(row)
        self.num = QLabel("0.0", alignment=Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.num)
        row = QHBoxLayout()
        row.setSpacing(0)
        self.fader, self.meter = Fader(), Meter(w=36)
        row.addWidget(self.fader, 1)
        row.addWidget(self.meter)
        lay.addLayout(row, 1)
        self.fader.moved.connect(lambda db, done: (self.num.setText(f"{db:.1f}"), mixer.live(key, db, done)))

    def load(self, row, used=True):
        self.fader.db = float(row.get("db", 0))
        self.num.setText(f"{self.fader.db:.1f}")
        self.fader.update()
        for k, b in self.b.items():
            b.setChecked(bool(row.get(k)))
        for w in (self.eq, self.dyn):
            w.row = dict(row)
            w.update()
        self.setEnabled(used)


class Mixer(QWidget):
    edit = Signal(str, dict)
    fx = Signal()

    def __init__(self, win):
        super().__init__(objectName="panel")
        self.win, self.strips, self.windows = win, {}, {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(head("Mixer"))
        row = QHBoxLayout()
        row.setSpacing(1)
        row.addStretch()
        self.row, self.rows = row, None
        self._build(strips(None))
        lay.addLayout(row, 1)

    def _build(self, rows):
        """Canalele urmează pistele: una nouă apare când tragi un sunet pe locul gol de sub ele."""
        if rows == self.rows:
            return
        self.rows = rows
        for s in self.strips.values():
            self.row.removeWidget(s)
            s.hide()
            s.deleteLater()
        self.strips = {}
        for k, (key, tag, name) in enumerate(rows):
            self.strips[key] = Strip(self, key, tag, name)
            self.row.insertWidget(k, self.strips[key])
        for (what, key), w in list(self.windows.items()):      # fereastra EQ a unei piste dispărute
            if key not in self.strips:
                w.close()
                del self.windows[what, key]

    def effects(self):
        self.fx.emit()

    def open(self, what, key, name):
        """Fereastra Equalizer sau Dynamics a pistei; rămâne deschisă cât lucrezi."""
        w = self.windows.get((what, key))
        if w is None:
            w = self.windows[what, key] = (Equalizer if what == "eq" else Dynamics)(self, key, name)
        w.load(self.win.player.tl.mix.get(key, {}) if self.win.player else {})
        w.show()
        w.raise_()

    def live(self, key, db, done):
        self.channel(key, {"db": db}, done)

    def channel(self, key, d, done):
        if done:
            self.edit.emit("track", {"name": key, **d})
        elif self.win.player:                                   # se aude cât tragi, fără undo
            tl = self.win.player.tl
            tl.mix = {**tl.mix, key: {**tl.mix.get(key, {}), **d}}
            self.load(tl)

    def load(self, tl):
        self._build(strips(tl))
        for k, s in self.strips.items():
            s.load(tl.mix.get(k, {}), k != "A1" or bool(tl.clips))
        for (_, k), w in self.windows.items():
            w.load(tl.mix.get(k, {}))


class Fairlight(QWidget):
    def __init__(self, win, tv, view):
        super().__init__()
        self.win, self.tv = win, tv
        self.mixer = Mixer(win)
        top = QWidget(objectName="panel")
        top.setFixedHeight(190)
        row = QHBoxLayout(top)
        row.setContentsMargins(12, 0, 0, 0)
        row.setSpacing(14)
        self.meters = {}
        self.mrow, self.mrows = QHBoxLayout(), None
        self.mrow.setSpacing(14)
        row.addLayout(self.mrow)
        self.meter_row(None)
        row.addStretch()
        self.loud = {}
        box = QVBoxLayout()
        box.setContentsMargins(0, 6, 12, 8)
        box.setSpacing(3)
        box.addWidget(QLabel("Loudness  <span style='color:#8c8c91'>BS.1770</span>", objectName="title"))
        for k, u in (("Integrated", "LUFS"), ("Range", "LU"), ("Short Max", "LUFS"), ("True Peak", "dBTP")):
            r = QHBoxLayout()
            r.addWidget(QLabel(k, objectName="dim"))
            r.addStretch()
            self.loud[k] = (QLabel("--"), u)
            r.addWidget(self.loud[k][0])
            box.addLayout(r)
        box.addStretch()
        self.b_loud = QPushButton("Analyze", toolTip="măsoară tot mixul, înainte de normalizarea de la export")
        self.b_loud.clicked.connect(self.measure)
        box.addWidget(self.b_loud)
        holder = QWidget()
        holder.setFixedWidth(190)
        holder.setLayout(box)
        row.addWidget(holder)
        view.setFixedWidth(330)
        row.addWidget(view)
        self.top = top
        bar = QWidget(objectName="head")
        bar.setFixedHeight(40)
        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 0, 14, 0)
        row.setSpacing(14)
        self.big = QLabel("01:00:00:00")
        self.big.setStyleSheet("font-size: 19px; color: #d6d6da;")
        row.addWidget(self.big)
        row.addStretch()
        self.play = tool("play", "Play (Space)", 18, check=True, off="#b9b9be")
        for w, fn in ((tool("rw", "înapoi la început (Home)", 18, off="#b9b9be"), lambda: win.player and win.player.seek(0)),
                      (tool("ff", "la sfârșit (End)", 18, off="#b9b9be"), lambda: win.player and win.player.seek(1e9)), (self.play, win.toggle_play),
                      (tool("stop", "Stop (K)", 16, off="#b9b9be"), lambda: win.player and win.player.pause())):
            w.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(w)
        self.rec = tool("record", "Record: înregistrează vocea pe A3, de la playhead", 18, check=True, lit=T.RED, off="#b9b9be")
        self.rec.clicked.connect(lambda _=False: win.record())
        row.addWidget(self.rec)
        row.addSpacing(18)
        self.b_arrow = tool("arrow", "Selection Mode (A)", 19, check=True, on=True, lit=T.RED)
        self.b_blade = tool("scissors", "Blade: taie unde dai clic (B)", 19, check=True, lit=T.RED)
        for b, m in ((self.b_arrow, "arrow"), (self.b_blade, "blade")):
            b.clicked.connect(lambda _=False, m=m: win.set_mode(m))
            row.addWidget(b)
        row.addWidget(tool("marker", "Add Marker (M)", 17, fn=lambda: win.add_marker()))
        row.addWidget(tool("minus", "Zoom Out", 14, fn=lambda: tv.zoom(1 / 1.4)))
        row.addWidget(tool("zoomfit", "tot montajul (Shift+Z)", 19, fn=lambda: win.p and tv.fit()))
        row.addWidget(tool("plus", "Zoom In", 14, fn=lambda: tv.zoom(1.4)))
        row.addStretch()
        low = QSplitter()
        low.setHandleWidth(1)
        low.addWidget(tv)
        low.addWidget(self.mixer)
        low.setStretchFactor(0, 1)
        low.setChildrenCollapsible(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for w in (top, bar):
            lay.addWidget(w)
        lay.addWidget(low, 1)

    def meter_row(self, tl):
        """Câte un meter pe pistă, ca în mixer."""
        rows = strips(tl)
        if rows == self.mrows:
            return
        self.mrows, self.meters = rows, {}
        while self.mrow.count():
            w = self.mrow.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for key, tag, _ in rows:
            box = QWidget()
            col = QVBoxLayout(box)
            col.setSpacing(2)
            col.setContentsMargins(0, 6, 0, 6)
            m = self.meters[key] = Meter()
            lab = QLabel(tag, objectName="dim", alignment=Qt.AlignmentFlag.AlignRight)
            lab.setFixedWidth(44)
            col.addWidget(lab)
            col.addWidget(m, 1)
            self.mrow.addWidget(box)

    def measure(self):
        """Trece tot mixul prin ebur128 (același sunet care se aude la redare)."""
        w = self.win
        if not w.player or not w.player.dur:
            return
        self.b_loud.setEnabled(False)
        self.b_loud.setText("Măsor…")
        tl, starts, dur, lib = w.player.tl, w.player.starts, w.player.dur, w.lib
        w.bus.run(lambda: loudness(lib, tl, starts, dur), self._measured)

    def _measured(self, r, err):
        self.b_loud.setEnabled(True)
        self.b_loud.setText("Analyze")
        if err:
            self.win.say(err)
            return
        for k, v in r.items():
            lab, u = self.loud[k]
            lab.setText(f"{v:.1f} {u}" if math.isfinite(v) else "--")


def loudness(lib, tl, starts, dur) -> dict[str, float]:
    import re
    import subprocess

    from ..ff import ffmpeg_bin
    from .media import RATE

    r = subprocess.Popen([ffmpeg_bin(), "-hide_banner", "-nostats", "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-loglevel", "verbose", "-"],
                         stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    import threading

    out = []
    th = threading.Thread(target=lambda: out.append(r.stderr.read()), daemon=True)
    th.start()
    t = 0.0
    while t < dur:
        n = int(min(1.0, dur - t) * RATE)
        if n <= 0:
            break
        r.stdin.write(lib.mix(tl, starts, t, n, "loudness").tobytes())
        t += 1.0
    r.stdin.close()
    r.wait(60)
    th.join(10)
    s = out[0].decode(errors="replace")
    tail = s[s.rfind("Summary:"):]

    def get(pat, text=tail):
        m = re.findall(pat, text)
        return float(m[-1]) if m and "inf" not in m[-1] else -math.inf

    short = [float(x) for x in re.findall(r" S:\s*(-?[\d.]+)", s) if float(x) > -120]
    return {"Integrated": get(r"I:\s+(-?[\d.]+) LUFS"), "Range": get(r"LRA:\s+(-?[\d.]+) LU\b"), "Short Max": max(short, default=-math.inf), "True Peak": get(r"Peak:\s+(-?[\d.]+) dBFS")}


class Levels(QTimer):
    """Hrănește meterele vizibile cu vârfurile fiecărei piste, cât se redă."""

    def __init__(self, win):
        super().__init__(win, interval=40)
        self.win, self.users = win, []
        self.timeout.connect(self._go)
        self.start()

    def _go(self):
        pl = self.win.player
        seen = [(k, m) for k, m in self.users if m.isVisible()]
        if not seen:
            return
        quiet = (-100.0, -100.0)
        lv = self.win.lib.levels(pl.tl, pl.starts, pl.t) if pl and pl.playing else {}
        for k, m in seen:
            if lv or max(m.v) > -99 or max(m.peak) > -99:
                m.set(lv.get(k, quiet))
