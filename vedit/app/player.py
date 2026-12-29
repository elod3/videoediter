"""Transportul: un fir care compune cadrele și ceasul, dat de placa de sunet când redăm."""
from __future__ import annotations

import os
import threading
import time

from PySide6.QtCore import QIODevice, QObject, QTimer, Signal

from .media import RATE, Composer, Library


class _Feed(QIODevice):
    """Sunetul cerut de placa audio, mixat la cerere."""

    def __init__(self, player):
        super().__init__(player)
        self.pl, self.pos = player, 0.0

    def readData(self, n):  # noqa: N802
        k = min(n // 4, RATE // 5)
        pl = self.pl
        if k <= 0:
            return b""
        x = pl.lib.mix(pl.tl, pl.starts, self.pos, k)
        self.pos += k / RATE
        return x.tobytes()

    def writeData(self, data):  # noqa: N802
        return 0

    def bytesAvailable(self):  # noqa: N802
        return RATE * 4 + super().bytesAvailable()

    def isSequential(self):  # noqa: N802
        return True


class Player(QObject):
    frame = Signal(object)       # media.Frame
    moved = Signal(float)
    state = Signal(bool)
    trouble = Signal(str)

    def __init__(self, project, lib: Library, parent=None):
        super().__init__(parent)
        self.p, self.lib = project, lib
        self.t, self.playing, self.speed = 0.0, False, 1.0
        self.loop, self.volume, self.from_ = False, 1.0, 0.0
        self.refresh_timeline()
        self.muted = bool(os.environ.get("VEDIT_APP_MUTE"))
        self.sink = self.feed = None
        self._base, self._wall = 0.0, 0.0
        self._want, self._stop = threading.Event(), False
        self._ask: float | None = None
        self.timer = QTimer(self, interval=15)
        self.timer.timeout.connect(self._tick)
        self.worker = threading.Thread(target=self._work, name="vedit-frames", daemon=True)
        self.worker.start()

    def refresh_timeline(self):
        """O copie a montajului: firul de cadre nu citește niciodată un timeline pe jumătate modificat."""
        self.tl = self.p.tl.model_copy(deep=True)
        self.starts = self.tl.starts()
        self.dur = self.tl.duration

    def _work(self):
        comp = Composer(self.lib)
        while True:
            self._want.wait()
            self._want.clear()
            if self._stop:
                comp.close()
                return
            t = self._ask
            if t is None:
                continue
            try:
                f = comp.frame(self.tl, self.starts, t, wait=not self.playing)
            except Exception as e:  # noqa: BLE001 - un cadru stricat nu oprește redarea
                self.trouble.emit(f"cadrul de la {t:.2f} s: {e}")
                continue
            if not self._stop:
                try:
                    self.frame.emit(f)
                except RuntimeError:      # fereastra s-a închis cât se compunea cadrul
                    return

    @property
    def shown(self) -> float:
        """Momentul cadrului de pe ecran: la capăt playhead-ul stă pe marginea ultimului clip, iar imaginea e ultimul cadru."""
        return min(self.t, max(self.dur - 1 / self.tl.fps, 0))

    def request(self):
        self._ask = self.shown
        self._want.set()

    def close(self):
        self.pause()
        self._stop = True
        self._want.set()
        self.worker.join(3)

    # ---------- transport ----------
    def seek(self, t: float):
        t = min(max(t, 0.0), self.dur)
        again = self.playing
        if again:
            self.pause()
        self.t = t
        self.moved.emit(t)
        self.request()
        if again:
            self.play(self.speed)

    def step(self, frames: int):
        self.pause()
        fps = self.tl.fps
        self.seek((round(self.t * fps) + frames) / fps)

    def toggle(self):
        self.pause() if self.playing else self.play()

    def play(self, speed: float = 1.0):
        if self.dur <= 0:
            return
        if self.playing:
            self.pause()
        if speed > 0 and self.t >= self.dur - 2 / self.tl.fps:
            self.t = 0.0
        self.speed, self.playing = speed, True
        self._base, self._wall = self.t, time.perf_counter()
        self.from_ = self.t
        if speed == 1 and not self.muted:
            self._sound()
        self.timer.start()
        self.state.emit(True)

    def _sound(self):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        dev = QMediaDevices.defaultAudioOutput()
        if dev.isNull() or not dev.isFormatSupported(fmt):
            return
        self.feed = _Feed(self)
        self.feed.pos = self.t
        self.feed.open(QIODevice.OpenModeFlag.ReadOnly)
        self.sink = QAudioSink(dev, fmt, self)
        self.sink.setBufferSize(RATE * 4 // 5)
        self.sink.setVolume(self.volume)
        self.sink.start(self.feed)

    def set_volume(self, v: float):
        self.volume = v
        if self.sink:
            self.sink.setVolume(v)

    def pause(self):
        if not self.playing:
            return
        self.playing = False
        self.timer.stop()
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
            self.feed.close()
            self.feed.deleteLater()
            self.sink = self.feed = None
        self.t = min(max(self.t, 0), self.dur)
        self.state.emit(False)

    def _tick(self):
        t = self._base + (time.perf_counter() - self._wall) * self.speed
        if self.sink:
            heard = self._base + self.sink.processedUSecs() / 1e6
            if heard > self._base:
                # ceasul de perete e neted, cel audio e adevărat: ne apropiem de el fără salturi
                self._wall += min(max(t - heard, -0.004), 0.004)
                if abs(t - heard) > 0.25:
                    self._wall += t - heard
        if t >= self.dur or t < 0:
            if self.loop and t >= self.dur:
                self.pause()
                self.t = 0.0
                self.play()
                return
            self.pause()
            self.seek(self.dur if t > 0 else 0)
            return
        fps = self.tl.fps
        if int(t * fps) != int(self.t * fps):
            self.t = t
            self.moved.emit(t)
            self.request()
        else:
            self.t = t
