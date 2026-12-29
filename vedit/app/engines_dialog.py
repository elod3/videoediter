"""Help > Motion Engines: programele din spatele animațiilor făcute de agent. Se instalează și singure, la prima folosire."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QPushButton

from .. import blender_setup as bs
from ..motion import effectcraft, engines as en

ROWS = [("blender", "Blender", "Scene și obiecte 3D, VFX", "400 MB"), ("godot", "Godot", "3D rapid, particule, modele .glb", "140 MB"),
        ("hyperframes", "Hyperframes", "Animații HTML libere, cu Node.js", "260 MB"), ("effectcraft", "EffectCraft", "Titluri tip After Effects", "65 MB"),
        ("chrome", "Chromium", "Animațiile HTML și subtitrările animate", "130 MB")]


def have(name: str) -> bool:
    if name == "blender":
        return bs.available()
    if name == "effectcraft":
        return effectcraft.available()
    return bool(en.kit(name)) if name in en.KIT else en.available(name)


def install(name: str, log) -> None:
    if name == "blender":
        bs.install(log=log)
        return
    en.install(name, log)
    if name == "hyperframes":
        for x in ("chrome", "ffprobe"):
            en.install(x, log)
    if name == "godot":
        log("descarc materialele")
        en.ensure_scans()


class EnginesDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main, self.jobs, self.text, self.row = main, main.engine_jobs, {}, {}
        self.setWindowTitle("Motion Engines")
        g = QGridLayout(self)
        g.setContentsMargins(18, 16, 18, 14)
        g.setHorizontalSpacing(22)
        g.setVerticalSpacing(9)
        for i, (k, name, what, size) in enumerate(ROWS):
            state, b = QLabel("", objectName="dim"), QPushButton("Install")
            state.setMinimumWidth(190)
            b.clicked.connect(lambda _=0, k=k: self.start(k))
            for c, w in enumerate((QLabel(name), QLabel(what, objectName="dim"), state, b)):
                g.addWidget(w, i, c)
            self.row[k] = (state, b, size)
        note = QLabel("Le folosește agentul. Dacă lipsește unul, se instalează singur când are nevoie de el.", objectName="dim")
        g.addWidget(note, len(ROWS), 0, 1, 3)
        self.all = QPushButton("Install All", objectName="main")
        self.all.clicked.connect(lambda: [self.start(k) for k in self.row])
        g.addWidget(self.all, len(ROWS), 3, Qt.AlignmentFlag.AlignRight)
        self.ok = {}
        self.timer = QTimer(self, interval=300)
        self.timer.timeout.connect(self.show_state)
        self.look()
        self.timer.start()

    def look(self):
        """Verificarea pornește programele (Blender --version), deci nu pe firul interfeței."""
        self.main.bus.run(lambda: {k: have(k) for k in self.row}, self._looked)

    def _looked(self, r, err):
        self.ok = r or {}
        try:
            self.show_state()
        except RuntimeError:             # fereastra s-a închis între timp
            pass

    def show_state(self):
        for k, (state, b, size) in self.row.items():
            job = self.jobs.get(k)
            state.setText(job["say"] if job else "instalat" if self.ok.get(k) else size if self.ok else "verific…")
            state.setToolTip(state.text())
            b.setVisible(bool(self.ok) and not self.ok.get(k))
            b.setEnabled(not job or job["bad"])
        self.all.setEnabled(any(b.isEnabled() and not self.ok.get(k) for k, (_, b, _) in self.row.items()))

    def start(self, k: str):
        if self.ok.get(k) or (k in self.jobs and not self.jobs[k]["bad"]):
            return
        job = self.jobs[k] = {"say": "în așteptare", "bad": False}
        main = self.main

        def work():
            with main.engine_lock:         # pe rând: descărcările mari nu se calcă una pe alta
                install(k, lambda s: job.update(say=str(s)[:60]))

        def then(_, err):
            if err:
                job.update(say=str(err)[:300], bad=True)
                main.say(f"{k}: {err}")
            else:
                self.jobs.pop(k, None)
                main.say(f"{k} e instalat.")
            try:
                self.look()
            except RuntimeError:
                pass

        main.bus.run(work, then)
