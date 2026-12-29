"""Pagina Cut: Media Pool mare, viewer cu meter și timeline-ul dublu (sus tot montajul, jos zoom cu playheadul pe loc)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QStackedWidget, QVBoxLayout, QWidget

from .fairlight import Meter
from .icons import tool


class CutPage(QWidget):
    def __init__(self, win, pool_box, effects, viewer, mini, tv):
        super().__init__()
        self.pool_box, self.effects, self.mini, self.tv = pool_box, effects, mini, tv
        self.stack = QStackedWidget()
        self.stack.addWidget(pool_box)
        self.stack.addWidget(effects)
        self.meter = Meter(w=50)
        right = QWidget(objectName="panel")
        r = QHBoxLayout(right)
        r.setContentsMargins(0, 0, 6, 0)
        r.setSpacing(0)
        r.addWidget(viewer, 1)
        r.addWidget(self.meter)
        top = QSplitter()
        top.setHandleWidth(1)
        top.addWidget(self.stack)
        top.addWidget(right)
        top.setSizes([900, 900])
        bar = QWidget(objectName="head")
        bar.setFixedHeight(44)
        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(16)
        row.addStretch()
        for ic, tip, what in (("insert", "Smart Insert: clipul ales intră la tăietura cea mai apropiată (F9)", "insert"), ("append", "Append at End (Shift+F12)", "append"),
                              ("replace", "Ripple Overwrite: ia locul clipului de sub playhead (F11)", "replace"), ("tov2", "Place on Top (F12)", "place"),
                              ("overwrite", "Source Overwrite: peste ce era, fără să împingă (F10)", "overwrite")):
            row.addWidget(tool(ic, tip, 21, fn=lambda _=False, what=what: win.put_in(what)))
        row.addSpacing(30)
        row.addWidget(tool("cut", "Cut: scoate tranziția de la tăietura cea mai apropiată", 20, fn=lambda: win.use("trans|")))
        row.addWidget(tool("transition", "Dissolve la tăietura cea mai apropiată (Ctrl+T)", 20, fn=lambda: win.use("trans|fade")))
        row.addSpacing(30)
        row.addWidget(tool("scissors", "Split Clip (Ctrl+\\)", 20, fn=lambda: win.split()))
        row.addWidget(tool("marker", "Add Marker (M)", 17, fn=lambda: win.add_marker()))
        row.addWidget(tool("trash", "Ripple Delete (Delete)", 17, fn=lambda: win._delete()))
        row.addStretch()
        low = QWidget(objectName="panel")
        lay = QVBoxLayout(low)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for w in (bar, mini):
            lay.addWidget(w)
        lay.addWidget(tv, 1)
        full = QSplitter(Qt.Orientation.Vertical)
        full.setHandleWidth(1)
        full.addWidget(top)
        full.addWidget(low)
        full.setSizes([440, 480])
        full.setChildrenCollapsible(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(full)

    def show_side(self, what: str):
        """„” = Media Pool, altfel categoria din Effects."""
        self.stack.setCurrentIndex(1 if what else 0)
        if what:
            self.effects.show_category(what)
