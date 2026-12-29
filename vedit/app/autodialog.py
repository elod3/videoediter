"""Fereastra Auto Edit: pașii care merg singuri, fiecare cu setarea lui."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..captions import STYLES
from ..timeline import FORMATS
from . import auto


def _combo(rows: dict, now):
    q = QComboBox()
    for k, v in rows.items():
        q.addItem(v, k)
    q.setCurrentIndex(max(q.findData(now), 0))
    return q


def _spin(lo, hi, step, now, unit):
    q = QDoubleSpinBox(minimum=lo, maximum=hi, singleStep=step, decimals=2 if step < .1 else 1, suffix=unit)
    q.setValue(float(now))
    return q


class AutoDialog(QDialog):
    def __init__(self, parent, o: dict, count: int):
        super().__init__(parent)
        self.setWindowTitle("Auto Edit")
        self.setMinimumWidth(600)
        self.o = o
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(14)
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(10)
        g.setColumnStretch(1, 1)
        self.voice = _combo({"light": "Noise Reduction, Light", "medium": "Noise Reduction, Medium", "strong": "Noise Reduction, Strong", "studio": "Dialogue Processor",
                             "isolate": "Voice Isolation (lent)"}, o["voice"])
        self.pause = _spin(.3, 3, .1, o["pause"], " s")
        self.pause.setToolTip("pauzele mai lungi de atât se taie; respirațiile rămân")
        self.format = _combo({k: k for k in FORMATS}, o["format"])
        self.static = _spin(1.5, 15, .5, o["static"], " s")
        self.static.setToolTip("cel mai lung cadru lăsat nemișcat")
        self.style = _combo({k: k.replace("_", " ").title() for k in STYLES}, o["style"])
        self.song = QPushButton()
        self.song.clicked.connect(self._song)
        side = {"clean": self.voice, "silences": self.pause, "reframe": self.format, "pacing": self.static, "subtitles": self.style, "music": self.song}
        self.boxes = {}
        for k, (key, (name, tip, *_)) in enumerate(auto.STEPS.items()):
            b = self.boxes[key] = QCheckBox(name, checked=key in o["steps"])
            g.addWidget(b, k, 0)
            g.addWidget(QLabel(tip, objectName="dim"), k, 1)
            if w := side.get(key):
                w.setFixedWidth(180)
                w.setEnabled(b.isChecked())
                b.toggled.connect(w.setEnabled)
                g.addWidget(w, k, 2)
            b.toggled.connect(self._ready)
        lay.addLayout(g)
        line = QFrame(objectName="vline")
        line.setFixedHeight(1)
        lay.addWidget(line)
        row = QHBoxLayout()
        self.lang = _combo(auto.LANGS, o["lang"])
        self.model = _combo(auto.MODELS, o["model"])
        self.model.setToolTip("Whisper: Accurate greșește mai puține cuvinte, dar durează de câteva ori mai mult")
        self.key = QCheckBox("Highlight Key Words", checked=bool(o["emphasis"]))
        for w in (QLabel("Speech"), self.lang, self.model, self.key):
            row.addWidget(w)
        row.addStretch()
        lay.addLayout(row)
        row = QHBoxLayout()
        self.go = QPushButton("Run" if count == 1 else f"Run on {count} Projects", objectName="main")
        self.go.clicked.connect(self.accept)
        no = QPushButton("Cancel")
        no.clicked.connect(self.reject)
        row.addStretch()
        row.addWidget(no)
        row.addWidget(self.go)
        lay.addLayout(row)
        self._ready()

    def _song(self):
        f, _ = QFileDialog.getOpenFileName(self, "Add Music", str(Path(self.o["file"]).parent if self.o["file"] else Path.home()), "Audio (*.mp3 *.wav *.m4a *.flac *.aac *.ogg)")
        if f:
            self.o["file"] = f
            self._ready()

    def _ready(self, *_):
        name = Path(self.o["file"]).name if self.o["file"] else "Choose File..."
        self.song.setText(self.song.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, 150))
        some = [k for k, b in self.boxes.items() if b.isChecked()]
        self.go.setEnabled(bool(some) and ("music" not in some or Path(self.o["file"]).is_file()))

    def values(self) -> dict:
        return {**self.o, "steps": [k for k, b in self.boxes.items() if b.isChecked()], "voice": self.voice.currentData(), "pause": round(self.pause.value(), 2),
                "format": self.format.currentData(), "static": self.static.value(), "style": self.style.currentData(), "lang": self.lang.currentData(),
                "model": self.model.currentData(), "emphasis": self.key.isChecked()}
