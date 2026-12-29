"""Fereastra principală: paginile Media, Edit, Color, Deliver peste un proiect vedit. `vedit-app [proiect]`."""
from __future__ import annotations

import copy
import errno
import json
import locale
import math
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QColor, QCursor, QDesktopServices, QDrag, QFont, QFontMetricsF, QIcon, QImage, QKeySequence, QPainter, QPixmap,
                           QSurfaceFormat)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider, QSplitter, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from ..nodes import CATALOG
from . import edits, params as P, theme
from ..grade import val as grade_val
from . import auto
from .agent import Agent
from .swarm import Swarm
from .colorpage import ColorPage, panel
from .icons import icon, pixmap, tool
from .media import Library
from .cutpage import CutPage
from .fairlight import Fairlight, Levels, Mixer
from .fusionpage import FusionPage
from .inspector import Inspector
from .keyframes import Keyframes
from .library import GENERATORS, TRANS, Effects, title_of
from .peek import Peek
from .player import Player
from .quiet import quiet_windows
from .source import Bar, Source
from .strip import MiniTimeline
from .timelineview import TimelineView, asset_mime, timecode
from .viewer import Viewer, surface_format
from .widgets import head

XF_PARAMS = tuple(CATALOG["xform"]["params"])
VIDEO = "Media (*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.mp3 *.wav *.m4a *.flac *.aac *.png *.jpg *.jpeg *.webp);;Toate (*)"


class Bus(QObject):
    """Rezultatele firelor de fundal, aduse pe firul interfeței."""
    done = Signal(object, object, object)        # (funcția de apelat, rezultat, eroare)

    def __init__(self):
        super().__init__()
        self.done.connect(lambda fn, r, e: fn(r, e))

    def run(self, work, then):
        def go():
            try:
                r, e = work(), None
            except Exception as x:  # noqa: BLE001 - eroarea ajunge la om, în fereastră
                r, e = None, x
            try:
                self.done.emit(then, r, e)
            except RuntimeError:
                pass    # fereastra s-a închis între timp

        threading.Thread(target=go, daemon=True).start()


class Transport(QWidget):
    """Viewerul montajului: antet, imagine, bară și butoane."""

    def __init__(self, win, color=False, mini=False):
        super().__init__(objectName="panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.view = Viewer()
        self.tc, self.big = QLabel("01:00:00:00"), QLabel("01:00:00:00")
        self.name = QLabel("Timeline 1", objectName="title" if color else "red")
        self.dur = QLabel("", objectName="dim")
        self.bar = Bar(red=not color)
        self.bar.seek.connect(lambda f: win.player.seek(f * win.player.dur) if win.player else None)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        h = head("", self.tc)
        h.layout().itemAt(0).widget().hide()
        h.layout().insertWidget(0, self.dur)
        h.layout().insertStretch(1)
        h.layout().insertWidget(2, self.name)
        if color:
            b = tool("bypass", "Bypass All Grades (Shift+D)", 18, fn=win._bypass)
            h.layout().addWidget(b)
        self.head = h
        lay.addWidget(h)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.bar)
        foot = QWidget()
        foot.setFixedHeight(38)
        row = QHBoxLayout(foot)
        row.setContentsMargins(14, 0, 14, 4)
        row.setSpacing(9)
        left = QWidget()
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.mute = tool("speaker", "sunetul redării", 18, check=True, on=True)
        self.mute.toggled.connect(win._sound_on)
        ll.addWidget(self.mute)
        self.left = ll
        ll.addStretch()
        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addStretch()
        self.big.setStyleSheet("font-size: 16px; color: #d6d6da;")
        rl.addWidget(self.big if color else QLabel(""))
        self.big.setVisible(color)
        row.addWidget(left, 1)
        self.play = tool("play", "Play (Space)", 19, check=True, off="#b9b9be")
        self.loop = tool("loop", "Loop (Ctrl+/)", 19, check=True)
        for b, fn in ((tool("prev", "clipul anterior (sus)", 19, off="#b9b9be"), lambda: win.jump(-1)), (tool("rev", "redare înapoi (J)", 17, off="#b9b9be"), lambda: win._shuttle(-1)),
                      (tool("stop", "Stop (K)", 17, off="#b9b9be"), lambda: win.player and win.player.pause()), (self.play, win.toggle_play),
                      (tool("next", "clipul următor (jos)", 19, off="#b9b9be"), lambda: win.jump(1)), (self.loop, lambda: win.set_loop(self.loop.isChecked()))):
            b.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(b)
        row.addWidget(right, 1)
        self.right = rl
        lay.addWidget(foot)
        for w in (h, foot, self.bar) if mini else ():
            w.hide()


class Pool(QListWidget):
    """Media Pool: fișierele proiectului; se trag pe timeline, iar din afară se lasă aici ca să intre în proiect."""
    files = Signal(list)

    def __init__(self):
        super().__init__(viewMode=QListWidget.ViewMode.IconMode, iconSize=QSize(96, 54), spacing=4,
                         resizeMode=QListWidget.ResizeMode.Adjust, uniformItemSizes=True)
        self.setMovement(QListWidget.Movement.Static)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setWordWrap(True)
        self.want = ""

    def paintEvent(self, e):  # noqa: N802
        super().paintEvent(e)
        if not self.count():
            p = QPainter(self.viewport())
            p.setPen(QColor("#5a5a62"))
            p.drawText(self.viewport().rect().adjusted(20, 0, -20, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, "Trage aici fișiere sau apasă Ctrl+I")

    def startDrag(self, _):  # noqa: N802
        it = self.currentItem()
        if it:
            d = QDrag(self)
            d.setMimeData(asset_mime(it.data(Qt.ItemDataRole.UserRole)))
            d.setPixmap(it.icon().pixmap(96, 54))
            d.exec(Qt.DropAction.CopyAction)

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
        else:
            e.ignore()

    dragMoveEvent = dragEnterEvent  # noqa: N815

    def dropEvent(self, e):  # noqa: N802
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()
        self.files.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def search(self, text):
        self.want = text.lower().strip()
        for k in range(self.count()):
            it = self.item(k)
            it.setHidden(self.want not in it.toolTip().lower())

    @staticmethod
    def _tile(pic, m):
        pm = QPixmap(192, 108)
        gone = not os.path.isfile(m.path)
        pm.fill("#7d1f1f" if gone else "#000000" if m.has_video else theme.SOUND)
        p = QPainter(pm)
        if gone:
            f = p.font()
            f.setPixelSize(22)
            p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "Media Offline")
            p.end()
            return pm
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if pic:
            q = pic.scaled(pm.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((192 - q.width()) // 2, (108 - q.height()) // 2, q)
        elif not m.has_video:
            p.drawPixmap(72, 30, pixmap("fairlight", "#e6f4ec", 48))
        p.end()
        return pm

    def fill(self, assets, thumbs):
        """Aceleași fișiere: se schimbă doar miniaturile, ca o tragere începută să nu-și piardă clipul."""
        ids = [self.item(k).data(Qt.ItemDataRole.UserRole) for k in range(self.count())]
        if ids != list(assets):
            keep = self.currentItem().data(Qt.ItemDataRole.UserRole) if self.currentItem() else None
            self.clear()
            for aid, m in assets.items():
                name = m.path.replace("\\", "/").rsplit("/", 1)[-1]
                it = QListWidgetItem(name if len(name) < 17 else name[:14] + "…")
                it.setData(Qt.ItemDataRole.UserRole, aid)
                it.setToolTip(f"{name}\n{aid} · {m.summary()}")
                it.setSizeHint(QSize(108, 82))
                self.addItem(it)
                if aid == keep:
                    self.setCurrentItem(it)
        for k, (aid, m) in enumerate(assets.items()):
            pm, ic = self._tile(thumbs(aid, (m.duration or 0) * 0.1) if m.has_video else None, m), QIcon()
            for mode in (QIcon.Mode.Normal, QIcon.Mode.Selected):       # fără voalul de selecție peste imagine
                ic.addPixmap(pm, mode)
            self.item(k).setIcon(ic)
        self.search(self.want)


class Start(QDialog):
    """Project Manager: proiectele din folderul ales."""

    def __init__(self, parent, folder: Path):
        super().__init__(parent)
        self.setWindowTitle("Project Manager")
        self.resize(560, 420)
        self.folder, self.name = folder, None
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.where = QLabel(str(folder), objectName="dim")
        row.addWidget(self.where, 1)
        b = QPushButton("Alt folder…")
        b.clicked.connect(self._folder)
        row.addWidget(b)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self._open())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        new, go = QPushButton("New Project"), QPushButton("Open")
        go.setObjectName("main")
        new.clicked.connect(self._new)
        go.clicked.connect(self._open)
        self.new, self.go = new, go
        self.none = QLabel("Niciun proiect aici încă. Apasă New Project și dă-i un nume.", self.list, objectName="dim", alignment=Qt.AlignmentFlag.AlignCenter)
        v = QVBoxLayout(self.list)
        v.addWidget(self.none)
        row.addWidget(new)
        row.addStretch()
        row.addWidget(go)
        lay.addLayout(row)
        self._fill()

    def _fill(self):
        self.where.setText(str(self.folder))
        self.list.clear()
        rows = sorted(self.folder.glob("*/project.json"), key=lambda f: -f.stat().st_mtime) if self.folder.exists() else []
        self.list.addItems([f.parent.name for f in rows])
        self.list.setCurrentRow(0)
        self.none.setVisible(not rows)
        self.go.setEnabled(bool(rows))
        (self.go if rows else self.new).setDefault(True)

    def _folder(self):
        d = QFileDialog.getExistingDirectory(self, "Folderul cu proiecte", str(self.folder))
        if d:
            self.folder = Path(d)
            self._fill()

    def _new(self):
        n, ok = QInputDialog.getText(self, "New Project", "Nume (litere, cifre, _ și -):")
        if ok and n:
            n = re.sub(r"[^A-Za-z0-9_-]+", "_", n.strip())[:64].strip("_")
            if n:
                self.name = n
                self.accept()

    def _open(self):
        if self.list.currentItem():
            self.name = self.list.currentItem().text()
            self.accept()


class Main(QMainWindow):
    PAGES = [("Media", True), ("Photo", True), ("Cut", True), ("Edit", True), ("Fusion", True), ("Color", True), ("Fairlight", True), ("Deliver", True)]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("vedit")
        room = QApplication.primaryScreen().availableGeometry()       # pe un laptop mic, bara de jos nu trebuie să iasă din ecran
        self.resize(min(1600, room.width()), min(940, room.height() - 30))
        self.setMinimumSize(min(1180, room.width()), min(700, room.height() - 60))
        self.setAcceptDrops(True)
        self.bus, self.p, self.lib, self.player = Bus(), None, None, None
        self.engine_jobs, self.engine_lock = {}, threading.Lock()      # motoarele de animație care se instalează acum
        self.pics: dict[tuple, QPixmap | None] = {}
        self._rec = None           # înregistrarea de voce pornită: (microfonul, de unde, numele lui)
        self.photo = None
        self._lsig = None          # ce straturi de culoare sunt sub playhead
        self.cur = None            # clipul de sub playhead
        self.sel = ("", "")
        self.rendering, self.render_name = False, ""
        self._exact_n = 0
        self.clip, self.attrs = [], None          # clipboard: elementele copiate; sursa pentru Paste Attributes
        self.ev, self.cv, self.dv = Transport(self), Transport(self, color=True), Transport(self)
        self.kv, self.fv = Transport(self), Transport(self, mini=True)
        self.views = (self.ev, self.cv, self.dv, self.kv, self.fv)
        self._build()
        self._actions()
        self.exact_timer = QTimer(self, singleShot=True, interval=450)
        self.exact_timer.timeout.connect(self._exact)
        self.watch = QTimer(self, interval=1000)
        self.watch.timeout.connect(self._outside)
        self.cache_timer = QTimer(self, singleShot=True, interval=700)      # Render Cache pornește când te oprești o clipă
        self.cache_timer.timeout.connect(lambda: self.lib and not self.rendering and self.lib.cache.start(self.player.shown))
        self.go("Edit")

    # ---------- construcția ----------
    def _build(self):
        self.pages = QStackedWidget()
        self.pool, self.pool2, self.pool3 = Pool(), Pool(), Pool()
        for q in (self.pool, self.pool2, self.pool3):
            q.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            q.customContextMenuRequested.connect(lambda pos, q=q: self._pool_menu(q, pos))
            q.itemDoubleClicked.connect(self._to_source)
            q.files.connect(self.add_files)
        self.src = Source()
        self.src.insert.connect(self._from_source)
        self.inspector = Inspector()
        self.keys = Keyframes()
        self.peek = Peek(self)
        self.effects, self.sounds, self.effects2 = Effects(("Toolbox", "Resolve FX", "Audio FX")), Effects(("Sound Library",)), Effects()
        for w in (self.effects, self.sounds, self.effects2):
            w.use.connect(self.use)
            w.hover.connect(lambda what, f: self.peek.show(what, f))
        for w in (self.inspector, self.keys.track):
            w.edit.connect(self.act)
            w.seek.connect(lambda t: self.player and self.player.seek(t))
        self.inspector.live.connect(self.live)
        self.inspector.fusion.connect(lambda: self.go("Fusion"))
        self.ev.view.box_edited.connect(self._boxed)
        self.tv, self.tv_cut, self.tv_fair = TimelineView(self.thumb), TimelineView(self.thumb, centered=True), TimelineView(self.thumb, only="A")
        self.tvs = (self.tv, self.tv_cut, self.tv_fair)
        for q in self.tvs:
            q.seek.connect(lambda t: self.player and self.player.seek(t))
            q.selected.connect(self._select)
            q.edit.connect(self.act)
            q.dropped.connect(self._dropped)
            q.effect.connect(lambda what, aim, t: self.use(what, aim, t))
            q.menu.connect(self._tl_menu)
            q.opened.connect(self._opened)
            q.cache = lambda: self.lib.cache.state() if self.lib else []

        big = dict(size=21, check=True)
        self.b_sel = tool("arrow", "Selection Mode (A)", on=True, lit=theme.RED, **big)
        self.b_trim = tool("trim", "Trim Edit Mode: marginea mută tăietura (roll), mijlocul schimbă bucata din sursă (slip) (T)", lit=theme.RED, **big)
        self.b_blade = tool("blade", "Blade Edit Mode: taie unde dai clic (B)", lit=theme.RED, **big)
        g = QButtonGroup(self)
        for b, m in ((self.b_sel, "arrow"), (self.b_trim, "trim"), (self.b_blade, "blade")):
            g.addButton(b)
            b.toggled.connect(lambda on, m=m: on and self.set_mode(m))
        self.b_snap = tool("magnet", "Snapping: lipire de tăieturi și de playhead (N)", on=True, **big)
        self.b_snap.toggled.connect(lambda on: [setattr(q, "snap", on) for q in self.tvs])
        self.zoom = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=50)
        self.zoom.setFixedWidth(90)
        self.zoom.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom.valueChanged.connect(lambda v: self.p and self.tv.zoom(1.5 * 800 ** (v / 100) / self.tv.px))
        tools = QWidget(objectName="head")
        tools.setFixedHeight(48)
        row = QHBoxLayout(tools)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(12)

        def line():
            f = QFrame(objectName="vline")
            f.setFixedSize(1, 28)
            return f

        self.vol = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=100, toolTip="volumul redării (nu schimbă montajul)")
        self.vol.setFixedWidth(80)
        self.vol.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_dim = QToolButton(text="DIM", checkable=True, objectName="track", toolTip="coboară redarea cu 15 dB")
        self.vol.valueChanged.connect(lambda _: self._volume())
        self.b_dim.toggled.connect(lambda _: self._volume())
        link = tool("link", "Linked Selection: imaginea și sunetul unui clip rămân mereu legate în vedit", on=True, **big)
        link.setEnabled(False)
        for w in (None, self.b_sel, self.b_trim, self.b_blade, line(),
                  tool("insert", "Insert: bucata din Source intră la playhead, pe V1 (F9)", 21, fn=lambda: self.put_in("insert")),
                  tool("overwrite", "Overwrite: peste ce era, fără să împingă (F10)", 21, fn=lambda: self.put_in("overwrite")),
                  tool("replace", "Replace: ia locul clipului de sub playhead (F11)", 21, fn=lambda: self.put_in("replace")),
                  tool("tov2", "Place on Top: pe V2 (F12)", 21, fn=lambda: self.put_in("place")), line(),
                  self.b_snap, link, line(), tool("marker", "Add Marker (M)", 18, fn=self.add_marker), line(),
                  tool("zoomfit", "Full Extent Zoom: tot montajul (Shift+Z)", 21, fn=lambda: self.p and self.tv.fit()),
                  tool("minus", "Zoom Out (Ctrl+−)", 14, fn=lambda: self.tv.zoom(1 / 1.4)), self.zoom, tool("plus", "Zoom In (Ctrl+=)", 14, fn=lambda: self.tv.zoom(1.4)), None,
                  tool("speaker", "volumul redării", 17, fn=lambda: self.ev.mute.toggle()), self.vol, self.b_dim):
            row.addWidget(w) if w else row.addStretch()
        search = QLineEdit(placeholderText="Search", clearButtonEnabled=True)
        search.setFixedSize(120, 20)
        search.textChanged.connect(self.pool.search)
        self.pool_box = panel(head("Master", search, tool("import", "Import Media (Ctrl+I)", 16, fn=self.import_media)), self.pool)
        self.ev.head.layout().addWidget(tool("dual", "Source: arată și viewerul sursei (Q)", 17, fn=lambda: self.src.setVisible(self.src.isHidden())))
        self.b_box = tool("box", "Transform: mânere pe imagine pentru clipul sau titlul ales", 18, check=True, on=True)
        self.b_box.toggled.connect(lambda _: self._box())
        self.ev.left.insertWidget(0, self.b_box)
        for name, tip, fn in (("mark_in", "Mark In pe timeline (I)", lambda: self.mark(0)), ("mark_out", "Mark Out pe timeline (O)", lambda: self.mark(1))):
            self.ev.right.addWidget(tool(name, tip, 16, fn=fn))
        self.index = QListWidget()
        self.index.itemClicked.connect(lambda it: self.player.seek(it.data(Qt.ItemDataRole.UserRole)))
        self.low = QStackedWidget()
        self.index_box = panel(head("Edit Index"), self.index)
        for w in (self.effects, self.index_box, self.sounds, self.keys):
            self.low.addWidget(w)
        self.left = QSplitter(Qt.Orientation.Vertical)
        self.left.setHandleWidth(1)
        self.left.addWidget(self.pool_box)
        self.left.addWidget(self.low)
        self.left.setSizes([480, 480])
        self.left.setChildrenCollapsible(False)
        top = QSplitter()
        top.setHandleWidth(1)
        for w, s in ((self.src, 5), (self.ev, 5), (self.inspector, 0)):
            top.addWidget(w)
            top.setStretchFactor(top.count() - 1, s)
        top.setSizes([520, 700, 400])
        top.setChildrenCollapsible(False)
        self.inspector.setMinimumWidth(330)
        self.src.hide()
        self.mixer = Mixer(self)
        self.mixer.edit.connect(self.act)
        self.mixer.fx.connect(self._audio_fx)
        tl = QSplitter()
        tl.setHandleWidth(1)
        tl.addWidget(self.tv)
        tl.addWidget(self.mixer)
        tl.setStretchFactor(0, 1)
        self.mixer.hide()
        right = QSplitter(Qt.Orientation.Vertical)
        right.setHandleWidth(1)
        right.addWidget(top)
        right.addWidget(panel(tools, tl))
        right.setSizes([500, 450])
        right.setChildrenCollapsible(False)
        edit = QSplitter()
        edit.setHandleWidth(1)
        edit.addWidget(self.left)
        edit.addWidget(right)
        edit.setStretchFactor(1, 1)
        edit.setSizes([440, 1200])

        self.color = ColorPage(self.cv, self.thumb)
        self.color.set_viewer(self.cv.view)
        self.color.commit.connect(self._grade)
        self.color.goto.connect(self._goto_clip)
        self.color.seek.connect(lambda t: self.player and self.player.seek(t))
        self._tracking = None
        self.color.tracking.connect(self.track)
        self.color.seek_src.connect(lambda k: self._seek_src(k))
        self.color.keys.track.edit.connect(self.act)
        self.color.keys.track.seek.connect(lambda t: self.player and self.player.seek(t))
        self.color.sized.connect(lambda cid, d: self.do("patch", cid=cid, crop=d))
        self.color.exact_wanted.connect(self._exact_soon)
        self.cv.view.graded.connect(self._graded, Qt.ConnectionType.QueuedConnection)
        for q in (self.ev, self.dv, self.kv, self.fv):
            q.view.want_scopes = False
        media = panel(head("Master", tool("import", "Import Media (Ctrl+I)", 16, fn=self.import_media)), self.pool2)
        self.fusion = FusionPage(self)
        for w in (self.fusion.inspector, self.fusion.keys.track):
            w.edit.connect(self.act)
            w.seek.connect(lambda t: self.player and self.player.seek(t))
        self.fusion.inspector.live.connect(self.live)
        self.cut_mini = MiniTimeline()
        self.cut_mini.seek.connect(lambda t: self.player and self.player.seek(t))
        self.cutpage = CutPage(self, panel(head("Master", tool("import", "Import Media (Ctrl+I)", 16, fn=self.import_media)), self.pool3), self.effects2, self.kv, self.cut_mini, self.tv_cut)
        self.fair = Fairlight(self, self.tv_fair, self.fv)
        self.fair.mixer.edit.connect(self.act)
        self.fair.mixer.fx.connect(self._audio_fx)
        self.agent = Agent(self)
        self.agent.restore.connect(lambda was: self.do("restore", was=was))
        self.swarm = Swarm(self)
        self.agent.finished.connect(self.swarm.agent_done)
        self.levels = Levels(self)
        self._meters()
        self.widgets = {"Media": media, "Cut": self.cutpage, "Edit": edit, "Fusion": self.fusion, "Color": self.color, "Fairlight": self.fair, "Deliver": self._deliver()}
        for w in self.widgets.values():
            self.pages.addWidget(w)

        bar = QWidget(objectName="pages")
        bar.setFixedHeight(49)
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        left, right = QWidget(), QWidget()
        ll, rl = QHBoxLayout(left), QHBoxLayout(right)
        ll.setContentsMargins(20, 0, 8, 0)
        rl.setContentsMargins(8, 0, 20, 0)
        ll.addWidget(QLabel("vedit", objectName="brand"))
        ll.addSpacing(14)
        self.status = QLabel("", objectName="dim")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        ll.addWidget(self.status, 1)
        rl.addStretch()
        rl.addWidget(tool("home", "Project Manager (Shift+0)", 18, fn=self.choose))
        rl.addSpacing(12)
        rl.addWidget(tool("gear", "Project Settings (Shift+9)", 18, fn=self.settings))
        row.addWidget(left, 1)
        self.tabs = {}
        grp = QButtonGroup(self)
        for name, ready in self.PAGES:
            b = QToolButton(text=name, checkable=True, objectName="page", enabled=ready)
            b.setIcon(icon(name.lower(), 21))
            b.setIconSize(QSize(21, 21))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setToolTip(name if ready else f"{name}: încă nu există în vedit")
            b.setFixedSize(92, 48)
            b.clicked.connect(lambda _, n=name: self.go(n))
            grp.addButton(b)
            row.addWidget(b)
            self.tabs[name] = b
        row.addWidget(right, 1)
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._toolbar(media))
        lay.addWidget(self._news())
        self.wide = QSplitter()                  # paginile și, în dreapta lor, agentul: rămâne deschis de la o pagină la alta
        self.wide.setHandleWidth(1)
        self.wide.setChildrenCollapsible(False)
        for q in (self.swarm, self.pages, self.agent):
            self.wide.addWidget(q)
            self.wide.setStretchFactor(self.wide.count() - 1, int(q is self.pages))
        self.wide.setSizes([300, 1500, 340])
        lay.addWidget(self.wide, 1)
        lay.addWidget(bar)
        self.setCentralWidget(box)

    def _toolbar(self, media):
        """Bara de sus: arată și ascunde panourile paginii curente."""
        w = QWidget(objectName="bar")
        w.setFixedHeight(35)
        row = QHBoxLayout(w)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(0)
        self.toggles = []
        c = self.color

        def top(ic, text, fn=None, on=None):
            b = QToolButton(text=text, objectName="top", checkable=on is not None, checked=bool(on))
            b.setIcon(icon(ic, 20))
            b.setIconSize(QSize(20, 20))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if fn:
                (b.toggled if on is not None else b.clicked).connect(fn)
            row.addWidget(b)
            return b

        def add(page, ic, text, target, on=True):
            b = top(ic, text, target.setVisible, on)
            b.setToolTip(f"arată / ascunde {text}")
            target.setVisible(on)
            self.toggles.append((page, b))

        def low(ic, text, target):
            """Effects, Index, Sound Library și Keyframes împart locul de sub Media Pool."""
            b = top(ic, text, None, target is self.effects)
            b.setToolTip(f"arată / ascunde {text}")
            b.clicked.connect(lambda on: self._low(target if on else None))
            self.lows[target] = b
            self.toggles.append(("Edit", b))

        self.lows = {}
        self.b_swarm = top("projects", "Projects", self.swarm.setVisible, False)      # pe orice pagină
        self.b_swarm.setToolTip("toate proiectele din folder: treci de la unul la altul și lucrezi la mai multe deodată (Ctrl+Shift+P)")
        self.swarm.setVisible(False)
        add("Edit", "pool", "Media Pool", self.pool_box)
        low("effects", "Effects", self.effects)
        low("index", "Index", self.index_box)
        low("sound", "Sound Library", self.sounds)
        low("keyframes", "Keyframes", self.keys)
        for ic, text, what in (("pool", "Media Pool", ""), ("transition", "Transitions", "Video Transitions"), ("titles", "Titles", "Titles"), ("effects", "Effects", "Filters")):
            b = top(ic, text, lambda _=False, what=what: self.cutpage.show_side(what))
            self.toggles.append(("Cut", b))
        add("Fusion", "nodes", "Nodes", self.fusion.nodes_box)
        add("Color", "gallery", "Gallery", c.gallery_box)
        add("Color", "clips", "Clips", c.strip)
        row.addStretch()
        self.title = QLabel("", objectName="title")
        self.title.setStyleSheet("font-size: 14px;")
        row.addWidget(self.title)
        self.linked = QLabel("", objectName="wrong")
        self.linked.setContentsMargins(10, 0, 0, 0)
        row.addWidget(self.linked)
        row.addStretch()
        self.quick = top("export", "Quick Export", lambda: self.go("Deliver"))
        self.quick.setToolTip("pagina Deliver (Shift+8)")
        add("Edit", "mixer2", "Mixer", self.mixer, False)
        add("Edit", "inspector", "Inspector", self.inspector)
        add("Fusion", "keyframes", "Keyframes", self.fusion.keys, False)
        add("Fusion", "inspector", "Inspector", self.fusion.inspector)
        add("Fairlight", "mixer2", "Mixer", self.fair.mixer)
        add("Fairlight", "bars", "Meters", self.fair.top)
        add("Color", "timeline", "Timeline", c.mini)
        add("Color", "nodes", "Nodes", c.nodes_box)
        self.b_agent = top("agent", "Agent", self._agent, False)          # pe orice pagină
        self.b_agent.setToolTip("vorbește cu agentul despre montajul deschis (Ctrl+Shift+Space)")
        self.agent.setVisible(False)
        return w

    def _agent(self, on):
        self.agent.setVisible(on)
        if on:
            self.agent.box.setFocus()

    def _deliver(self):
        box = QWidget(objectName="panel")
        form = QFormLayout(box)
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(12)
        self.r_name = QLineEdit("final")
        self.r_kind = QComboBox()
        self.r_kind.addItem("Final (timeline resolution)", False)
        self.r_kind.addItem("Preview (mic, rapid)", True)
        self.r_go = QPushButton("Render", objectName="main")
        self.r_go.clicked.connect(self.render_now)
        self.r_info = QLabel("", objectName="dim", wordWrap=True)
        self.r_bar = QProgressBar(maximum=0, visible=False)
        self.r_open = QPushButton("Deschide folderul", visible=False)
        self.r_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.p.dir / "renders"))))
        for a, b in (("File Name", self.r_name), ("Quality", self.r_kind)):
            form.addRow(a, b)
        for x in (self.r_go, self.r_bar, self.r_info, self.r_open):
            form.addRow(x)
        self.r_list = QListWidget()
        self.r_list.itemDoubleClicked.connect(lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.p.dir / "renders" / it.text()))))
        self.r_list.setToolTip("dublu-clic: deschide fișierul")
        self.r_mini = MiniTimeline()
        self.r_mini.seek.connect(lambda t: self.player and self.player.seek(t))
        top, w = QSplitter(), QWidget()
        top.setHandleWidth(1)
        for x, k in ((panel(head("Render Settings"), box), 0), (self.dv, 1), (panel(head("Rendered"), self.r_list), 0)):
            top.addWidget(x)
            top.setStretchFactor(top.count() - 1, k)
        top.setSizes([380, 1100, 320])
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(top, 1)
        lay.addWidget(self.r_mini)
        return w

    def _actions(self):
        mb = self.menuBar()
        mb.setNativeMenuBar(sys.platform == "darwin")   # pe Linux, meniul global al desktopului poate lipsi
        self.actions_: list[tuple[QAction, tuple]] = []
        menu = None
        E, F, C = ("Edit", "Cut", "Fairlight"), ("Fusion",), ("Color",)
        n = lambda what, **kw: lambda: self.do(what, **kw)  # noqa: E731
        node = lambda what: lambda: self.color.node_action(what, self.color.node or "")  # noqa: E731

        def add(text, key=None, fn=None, pages=()):
            """Pe paginile unde nu are rost, acțiunea e stinsă: așa aceeași scurtătură poate însemna altceva pe altă pagină."""
            a = QAction(text, self)
            if key:
                a.setShortcuts([QKeySequence(k) for k in (key if isinstance(key, list) else [key])])
            a.triggered.connect(lambda *_: fn())
            menu.addAction(a)
            self.actions_.append((a, pages))
            return a

        menu = mb.addMenu("File")
        add("Project Manager...", ["Shift+0", "Shift+1"], self.choose)
        add("Project Settings...", "Shift+9", self.settings)
        menu.addSeparator()
        add("Import Media...", "Ctrl+I", self.import_media)
        add("Relink Media...", None, self.relink)
        add("Quick Export / Deliver", "Ctrl+E", lambda: self.go("Deliver"))
        add("Save Project", "Ctrl+S", lambda: self.say("Proiectul se salvează singur la fiecare modificare."))
        menu.addSeparator()
        add("Quit", "Ctrl+Q", self.close)

        menu = mb.addMenu("Edit")
        add("Undo", "Ctrl+Z", lambda: self._history("undo"))
        add("Redo", ["Ctrl+Shift+Z", "Ctrl+Y"], lambda: self._history("redo"))
        menu.addSeparator()
        add("Cut", "Ctrl+X", self.cut, E)
        add("Copy", "Ctrl+C", self.copy, E)
        add("Paste", "Ctrl+V", self.paste, E)
        add("Paste Attributes...", "Alt+V", self.paste_attrs, E)
        add("Remove Attributes", None, lambda: self.do("remove_attributes", items=self.items()), E)
        add("Duplicate", None, lambda: (self.copy(), self.paste()), E)
        menu.addSeparator()
        add("Delete Selected", ["Backspace", "Delete"], self._delete, (*E, *C, *F))
        add("Ripple Delete", ["Shift+Backspace", "Shift+Delete"], self._delete, E)
        add("Select All", "Ctrl+A", lambda: self.page_tv().pick(dict.fromkeys((k, q._id(k, c)) for q in (self.page_tv(),) for k, c, _, _ in q._items())), E)
        add("Deselect All", "Ctrl+Shift+A", lambda: self.page_tv().pick([]), E)
        menu.addSeparator()
        for text, key, what in (("Insert", "F9", "insert"), ("Overwrite", "F10", "overwrite"), ("Replace", "F11", "replace"), ("Place on Top", "F12", "place"), ("Append to End of Timeline", "Shift+F12", "append")):
            add(text, key, lambda what=what: self.put_in(what), ("Edit", "Cut"))
        add("Swap Clips Towards Left", "Ctrl+Shift+,", lambda: self.under("swap", d=-1), E)
        add("Swap Clips Towards Right", "Ctrl+Shift+.", lambda: self.under("swap", d=1), E)

        menu = mb.addMenu("Trim")
        add("Selection Mode", "A", lambda: self.set_mode("arrow"), E)
        add("Trim Edit Mode", ["T", "W"], lambda: self.set_mode("trim"), E)
        add("Blade Edit Mode", "B", lambda: self.set_mode("blade"), E)
        menu.addSeparator()
        add("Razor", "Ctrl+B", self.split, E)
        add("Extend Edit", "E", self.extend, E)
        add("Trim Start", "Shift+[", lambda: self.do("trim_to", edge="in", t=self.player.shown), E)
        add("Trim End", "Shift+]", lambda: self.do("trim_to", edge="out", t=self.player.shown), E)
        add("Nudge One Frame Left", ",", lambda: self.nudge(-1), E)
        add("Nudge One Frame Right", ".", lambda: self.nudge(1), E)
        add("Fade In to Playhead", "Alt+Shift+D", lambda: self.do("fade_to", edge="in", t=self.player.shown), E)
        add("Fade Out to Playhead", "Alt+Shift+G", lambda: self.do("fade_to", edge="out", t=self.player.shown), E)

        menu = mb.addMenu("Timeline")
        add("Add Transition", "Ctrl+T", lambda: self.use("trans|fade"), E)
        add("Add Audio Only Transition", "Shift+T", lambda: self.use("afade|.5"), E)
        add("Split Clip", "Ctrl+\\", self.split, E)
        add("Join Clips", "Alt+\\", lambda: self.under("join"), E)
        menu.addSeparator()
        add("Snapping", "N", self.b_snap.toggle, E)
        add("Edit Index", None, lambda: self._low(self.index_box), ("Edit",))
        sub = menu
        menu = sub.addMenu("Tracks")
        for name, text in (("V1", "Video 1"), ("V2", "Video 2"), ("V3", "Video 3"), ("TXT", "Subtitles")):
            add(f"Enable / Disable {text}", None, n("track", name=name, off=None))
        for name, text in (("A1", "Audio 1"), ("A2", "Music"), ("A3", "Voice Over"), ("FX", "Sound FX")):
            add(f"Mute {text}", None, n("track", name=name, mute=None))
        menu = sub
        add("Delete Render Cache", None, self.clear_cache)

        menu = mb.addMenu("Clip")
        add("Enable Clip", "D", lambda: self.do("enable", items=self.items()), E)
        add("Change Clip Duration...", "Ctrl+D", self.ask_duration, E)
        add("Change Clip Speed...", "R", self.ask_speed, E)
        add("Freeze Frame at End", "Shift+R", lambda: self.under("patch", freeze=1.0), E)
        add("Open in Fusion Page", None, lambda: self.go("Fusion"), E)
        add("Find in Media Pool", "Alt+F", self.find_media, E)
        add("Match Frame", "F", self.match_frame, E)
        add("Add Keyframe", "Ctrl+[", lambda: self.key_all(True), E)
        add("Delete Keyframe", "Alt+]", lambda: self.key_all(False), E)

        menu = mb.addMenu("Mark")
        add("Mark In", "I", lambda: self.mark(0), E)
        add("Mark Out", "O", lambda: self.mark(1), E)
        add("Mark Clip", "X", lambda: self.mark("clip"), E)
        add("Mark Selection", "Shift+A", lambda: self.mark("sel"), E)
        add("Clear In and Out", "Alt+X", lambda: self.mark(None), E)
        add("Clear In", "Alt+I", lambda: self.mark(0, clear=True), E)
        add("Clear Out", "Alt+O", lambda: self.mark(1, clear=True), E)
        add("Delete In to Out", None, self.delete_range, E)
        menu.addSeparator()
        add("Add Marker", "M", self.add_marker)
        add("Modify Marker...", "Shift+M", self.edit_marker)
        add("Delete Marker", "Alt+M", self.drop_marker)
        add("Next Marker", "Shift+Down", lambda: self.to_marker(1))
        add("Previous Marker", "Shift+Up", lambda: self.to_marker(-1))

        menu = mb.addMenu("View")
        add("Zoom In", "Ctrl+=", lambda: self.page_tv().zoom(1.4))
        add("Zoom Out", "Ctrl+-", lambda: self.page_tv().zoom(1 / 1.4))
        add("Zoom to Fit", "Shift+Z", lambda: self.p and self.page_tv().fit())
        add("Source / Timeline Viewer", "Q", lambda: self.src.setVisible(self.src.isHidden()), ("Edit",))
        add("Viewer Transform Controls", None, self.b_box.toggle, ("Edit",))
        add("Full Screen Window", "Ctrl+F", lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())

        menu = mb.addMenu("Playback")
        add("Play / Stop", "Space", self.toggle_play)
        add("Play Reverse", "J", lambda: self._shuttle(-1))
        add("Stop", "K", lambda: self.player and self.player.pause())
        add("Play Forward", "L", lambda: self._shuttle(1))
        add("Play Again", "Alt+L", self.play_again)
        self.loop = add("Loop", "Ctrl+/", lambda: self.set_loop(self.loop.isChecked()))
        self.loop.setCheckable(True)
        menu.addSeparator()
        for text, key, f in (("Previous Frame", "Left", -1), ("Next Frame", "Right", 1)):
            add(text, key, lambda f=f: self.player and self.player.step(f))
        for text, key, f in (("Back One Second", "Shift+Left", -1), ("Forward One Second", "Shift+Right", 1)):
            add(text, key, lambda f=f: self.player and self.player.step(round(f * self.player.tl.fps)))
        add("Previous Edit", "Up", lambda: self.jump(-1))
        add("Next Edit", "Down", lambda: self.jump(1))
        add("Previous Keyframe", "[", lambda: self.to_key(-1), E)
        add("Next Keyframe", "]", lambda: self.to_key(1), E)
        add("Go to Start", "Home", lambda: self.player and self.player.seek(0))
        add("Go to End", "End", lambda: self.player and self.player.seek(1e9))

        menu = mb.addMenu("Fusion")
        add("Select Tool...", "Shift+Space", self.fusion.select_tool, F)
        for text, k in (("Add Text+", "text"), ("Add Background", "solid"), ("Add Merge", "merge"), ("Add Ellipse Mask", "window"), ("Add Blur", "blur"), ("Add Transform", "transform")):
            add(text, None, lambda k=k: self.fusion.graph.act("add", k), F)
        add("Pass Through", "Ctrl+P", lambda: self.fusion.graph.act("toggle"), F)
        add("Delete Fusion Composition", None, lambda: self.cur and self.do("set_fusion", cid=self.cur, graph=None))

        menu = mb.addMenu("Color")
        add("Add Serial Node", "Alt+S", node("add"), C)
        add("Enable / Disable Node", "Ctrl+D", node("toggle"), C)
        add("Bypass All Grades", "Shift+D", self._bypass, C)
        add("Highlight", "Shift+H", lambda: self._highlight(1), C)
        add("Highlight Black / White", "Ctrl+Shift+H", lambda: self._highlight(2), C)
        add("Track Forward", "Ctrl+T", lambda: self.track("fwd"), C)
        add("Track Reverse", "Ctrl+Shift+T", lambda: self.track("back"), C)
        add("Stop Tracking", None, lambda: self.track("stop"), C)
        add("Grab Still", "Ctrl+Alt+G", self.color.grab, C)
        add("Wipe", "Ctrl+W", self.color.toggle_wipe, C)
        add("Reset Node", "Shift+Home", node("reset"), C)

        menu = mb.addMenu("Fairlight")
        add("Noise Reduction / Voice Isolation...", None, self._audio_fx)
        add("Record Voice Over", None, lambda: (self.go("Fairlight"), self.record()))
        add("Analyze Loudness", None, lambda: (self.go("Fairlight"), self.fair.measure()))

        menu = mb.addMenu("Auto")
        for k, (name, _, _, key) in auto.STEPS.items():
            add(name + ("..." if k == "music" else ""), key, lambda k=k: self.auto_one(k))
        menu.addSeparator()
        add("Voiceover...", "Ctrl+Alt+9", self.auto_voice)
        add("Auto Edit...", "Ctrl+Alt+0", self.auto_dialog)

        menu = mb.addMenu("Workspace")
        for k, name in enumerate(("Media", "Cut", "Edit", "Fusion", "Color", "Fairlight", "Deliver"), 2):
            add(name, f"Shift+{k}", lambda name=name: self.go(name))
        add("Photo", None, lambda: self.go("Photo"))
        menu.addSeparator()
        add("Agent", "Ctrl+Shift+Space", lambda: self.b_agent.toggle())
        add("Projects", "Ctrl+Shift+P", lambda: self.b_swarm.toggle())
        add("Next Project", "Ctrl+Tab", lambda: self.swarm.step(1))
        add("Previous Project", "Ctrl+Shift+Tab", lambda: self.swarm.step(-1))
        menu = mb.addMenu("Help")
        add("Keyboard Shortcuts", "Ctrl+Alt+K", self.shortcuts)
        add("Connect Claude Code", None, self.connect_claude)
        add("Motion Engines...", None, self.engines)
        add("Check for Updates", None, lambda: self.check_update(True))

    def engines(self):
        from .engines_dialog import EnginesDialog

        EnginesDialog(self).show()

    # ---------- versiunea nouă ----------
    def _news(self) -> QWidget:
        """Bara care apare sub cea de sus când există o versiune mai nouă."""
        self.news, self.news_text = QWidget(objectName="row"), QLabel("")
        row = QHBoxLayout(self.news)
        row.setContentsMargins(14, 6, 10, 6)
        row.addWidget(self.news_text, 1)
        self.news_go = QPushButton("Update", objectName="main")
        self.news_go.clicked.connect(self.update_app)
        notes, later = QPushButton("Release Notes"), QPushButton("Later")
        notes.clicked.connect(lambda: self.release and QDesktopServices.openUrl(QUrl(self.release["page"])))
        later.clicked.connect(self.news.hide)
        self.news_later = later
        for b in (notes, later, self.news_go):
            row.addWidget(b)
        self.news.hide()
        self.release, self.updating = None, False
        return self.news

    def check_update(self, asked=False):
        from . import update

        def then(r, err):
            if self.updating:
                return
            if r and (asked or not self.release or r["version"] != self.release["version"]):      # „Later” ține până la următoarea pornire
                self.release = r
                self.news_text.setText(f"A apărut vedit {r['version']}. Ai versiunea {update.__version__}.")
                self.news.show()
            elif asked:
                self.say("Nu pot vedea versiunile noi: verifică internetul." if err else "Ai cea mai nouă versiune.")

        self.bus.run(update.check, then)

    def update_app(self):
        from . import update

        if not update.packaged():
            QDesktopServices.openUrl(QUrl(self.release["page"]))
            return
        if self.rendering or self.swarm.busy() or self.agent.working() or self._rec:
            return self.say("Întâi lasă agenții și randările să termine, apoi actualizează.")
        rel, base, now = self.release, update.root(), {"say": "Pornesc descărcarea…"}
        self.updating = True
        self.news_go.setEnabled(False)
        self.news_later.setEnabled(False)
        tick = QTimer(self, interval=250)
        tick.timeout.connect(lambda: self.news_text.setText(now["say"]))
        tick.start()

        def then(app, err):
            tick.stop()
            self.updating = False
            self.news_go.setEnabled(True)
            self.news_later.setEnabled(True)
            if err:
                self.news_text.setText(str(err)[:200])
                return
            self.news_text.setText(f"vedit {rel['version']} e pregătit.")
            if QMessageBox.question(self, "vedit", f"vedit {rel['version']} e pregătit. Aplicația se închide și se redeschide singură. Acum?") != QMessageBox.StandardButton.Yes:
                return
            if self.close():
                update.hand_over(app, base)
                QApplication.quit()

        self.bus.run(lambda: update.prepare(rel, base, lambda s: now.update(say=s)), then)

    def connect_claude(self):
        from .agent import find_claude
        from .connect import connect

        home = Path(os.environ.get("VEDIT_HOME") or Path.home() / "vedit")
        self.say("Leg Claude Code de aplicație…")
        self.bus.run(lambda: connect(find_claude(), home), lambda r, err: self.say(str(err or r)))

    # ---------- proiectul ----------
    def choose(self):
        from .connect import default_home

        st = QSettings("vedit", "app")
        folder = Path(os.environ.get("VEDIT_HOME") or st.value("home") or default_home())
        d = Start(self, folder)
        if d.exec() and d.name:
            if d.folder.resolve() != folder.resolve():
                if self.agent.working() or self.swarm.busy() or self.rendering:       # lucrează pe proiecte din folderul de acum
                    return self.say("Întâi lasă agenții și randările să termine, apoi schimbă folderul.")
                self.agent.chats.clear()
                self.swarm.forget()
            st.setValue("home", str(d.folder))
            os.environ["VEDIT_HOME"] = str(d.folder)
            self.open(d.name)
        elif not self.p:                                  # închis fără alegere: un proiect gol, ca să se poată lucra imediat
            os.environ.setdefault("VEDIT_HOME", str(folder))
            self.untitled()

    def untitled(self):
        """Primul „Untitled_Project” gol sau încă nefăcut."""
        import json

        for k in range(1, 1000):
            name = "Untitled_Project" + (f"_{k}" if k > 1 else "")
            f = Path(os.environ["VEDIT_HOME"]) / name / "project.json"
            try:
                if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("assets"):
                    continue
            except (OSError, ValueError):
                continue
            return self.open(name)

    def new_project(self):
        n, ok = QInputDialog.getText(self, "New Project", "Nume (litere, cifre, _ și -):")
        if ok and n and (n := re.sub(r"[^A-Za-z0-9_-]+", "_", n.strip())[:64].strip("_")):
            self.open(n)
            self.swarm.refresh()

    def open(self, name: str):
        from ..project import Project

        try:
            p = Project(name)
        except Exception as e:  # noqa: BLE001 - un proiect stricat se raportează, nu închide aplicația
            QMessageBox.warning(self, "vedit", f"Proiectul „{name}” nu s-a deschis:\n{e}")
            return
        self._close_project()
        self.peek.hide()
        self.p = p
        self.stamp = self._mtime()
        self.lib = Library(p, lambda: self.bus.done.emit(lambda *_: self._media_ready(), None, None))
        self.player = Player(p, self.lib, self)
        self.player.frame.connect(self._frame)
        self.player.moved.connect(self._moved)
        self.player.state.connect(self._playing)
        self.player.trouble.connect(self.say)
        self.pics.clear()
        self.cur, self.tv._fit = None, True
        self.src.clear()
        self.player.loop = self.loop.isChecked()
        self.player.muted = self.player.muted or not self.ev.mute.isChecked()
        self.setWindowTitle(f"{name} - vedit")
        self.agent.open(name)
        self.title.setText(name)
        self.changed()
        self.player.seek(0)
        self.watch.start()
        if gone := p.offline():
            self.say(f"{len(gone)} {'fișier lipsește' if len(gone) == 1 else 'fișiere lipsesc'} de pe disc. File > Relink Media le caută în alt folder.")

    def relink(self):
        """Fișierele mutate: omul arată folderul, aplicația le găsește după nume."""
        if not self.p:
            return
        if not self.p.offline():
            return self.say("Toate fișierele sunt la locul lor.")
        d = QFileDialog.getExistingDirectory(self, "Relink Media: folderul în care sunt acum fișierele", str(Path.home()))
        if not d:
            return
        self.sync()
        name = self.p.dir.name

        def work():
            from ..project import Project

            return Project(name).relink(d)

        def then(r, err):
            if err:
                return self.say(str(err))
            good, rest = r
            if good and self.p and self.p.dir.name == name:
                self.open(name)
            self.say(f"Am găsit {len(good)} din {len(good) + len(rest)}." + (" Restul nu sunt în folderul ales." if rest else ""))

        self.say("Caut fișierele…")
        self.bus.run(work, then)

    def _close_project(self):
        self.watch.stop()
        if self.player:
            self.player.close()
            self.player.deleteLater()
            self.lib.close()
            self.player = self.lib = None

    def closeEvent(self, e):  # noqa: N802
        if (self.rendering or self.swarm.busy()) and QMessageBox.question(self, "vedit", "Mai sunt lucruri în lucru. Închizi oricum?") != QMessageBox.StandardButton.Yes:
            e.ignore()
            return
        self.swarm.quit = True
        self.swarm.stop()
        self.agent.stop_all()
        self._close_project()
        self.peek.close()
        if self.photo:
            self.photo.close_all()
        self.src.close_all()
        e.accept()

    def _mtime(self):
        try:
            return self.p.file.stat().st_mtime_ns
        except OSError:
            return 0

    def _outside(self):
        """Agentul (sau altcineva) a schimbat proiectul pe disc: îl luăm de acolo."""
        if self.p and self._mtime() != self.stamp:
            self.sync()
            self.changed()
            self.say("Proiectul s-a schimbat din afară; am încărcat versiunea nouă.")

    def sync(self):
        if self._mtime() == self.stamp:
            return
        from ..project import Project

        try:
            self.p.s = Project(self.p.dir.name).s
            self.stamp = self._mtime()
        except Exception as e:  # noqa: BLE001
            self.say(f"nu pot reciti proiectul: {e}")

    def do(self, what: str, **kw):
        """O operație din edits.py; întâi se ia ce s-a schimbat pe disc, ca să nu călcăm peste agent."""
        if not self.p:
            return None
        try:
            self.sync()
            was = self.p.tl.model_copy(deep=True) if self.swarm.linked() else None
            r = getattr(edits, what)(self.p, **kw)
        except OSError as e:
            self.say(f"Nu pot salva proiectul: {'discul e plin' if e.errno == errno.ENOSPC else 'nu am voie să scriu în ' + str(self.p.dir) if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS) else e}")
            return None
        except Exception as e:  # noqa: BLE001 - montajul a rămas neatins (rollback în edit())
            self.say(str(e))
            return None
        self.stamp = self._mtime()
        self.changed()
        if was is not None:
            self.swarm.mirror(what, kw, was, self.p.tl.model_copy(deep=True))
        return r

    def changed(self):
        """Montajul s-a schimbat: totul se redesenează din el."""
        p, tl = self.p, self.p.tl
        self.tv.gone = set(p.offline())
        self.player.refresh_timeline()
        self.player.t = min(self.player.t, self.player.dur)
        self.lib.prepare(self.player.tl)
        for q in self.tvs:
            q.load(self.player.tl, p.s.assets, self.lib)
        sig = [(a, m.path) for a, m in p.s.assets.items()]
        if sig != getattr(self, "_pool_sig", None):
            self._pool_sig = sig
            for q in (self.pool, self.pool2, self.pool3):
                q.fill(p.s.assets, self.thumb)
        self.color.tl = self.player.tl
        for q in self.views:
            q.dur.setText(timecode(self.player.dur, tl.fps, 0))
        self._under(self.player.shown, force=True)
        self.color.fill_strip(p.s.assets)
        for q in (self.r_mini, self.cut_mini):
            q.load(self.player.tl)
        for m in (self.mixer, self.fair.mixer):
            m.load(self.player.tl)
        self.fair.meter_row(self.player.tl)
        self._meters()
        self._index()
        self._select(*self.page_tv().sel)
        if self.page == "Fusion":
            self.fusion.load(self.cur)
        if self.photo and self.page == "Photo":
            self.photo.load()
        self.cache_timer.start()
        self.player.request()
        self._renders()
        self._busy()
        self.exact_timer.start()

    def _meters(self):
        self.levels.users = [("BUS", self.cutpage.meter), *self.fair.meters.items(), *((k, s.meter) for m in (self.mixer, self.fair.mixer) for k, s in m.strips.items())]

    def _media_ready(self):
        if self.p and self.player:
            for q in self.tvs:
                q.update()
            if not self.player.playing:
                self.player.request()
                self.exact_timer.start()
            self._busy()

    def _busy(self):
        n = len(self.lib.pending) if self.lib else 0
        if self.lib and self.lib.failed:
            name, why = next(iter(self.lib.failed.items()))
            if name in self.p.s.assets:
                name = Path(self.p.s.assets[name].path).name
            self.status.setText(f"{name}: {why}"[:90])
        else:
            k = self.lib.cache.missing() if self.lib and self.lib.cache.busy else 0
            bad = next(iter(self.lib.cache.failed.values()), "") if self.lib else ""
            self.status.setText(f"Pregătesc media pentru redare: {n} rămase" if n else f"Render Cache: {k} rămase" if k else f"Un efect nu s-a randat: {bad}" if bad else "")

    def say(self, text: str):
        self.status.setText(str(text)[:110])
        self.status.setToolTip(str(text))
        QTimer.singleShot(8000, self._busy)

    # ---------- miniaturi ----------
    def thumb(self, aid: str, t: float) -> QPixmap | None:
        key = (aid, round(t, 1))
        if key not in self.pics:
            self.pics[key] = None
            m = self.p.s.assets.get(aid)
            if m and m.has_video:
                f = self.lib.dir / f"thumb_{aid}_{int(key[1] * 10)}.jpg"

                def work():
                    from ..ff import run
                    from ..render import ASSETS, tonemap

                    if not f.exists():
                        ASSETS.set(self.p.s.assets)
                        run(["-y", "-ss", f"{min(key[1], max(m.duration - .1, 0)):.2f}", "-i", m.path, "-frames:v", "1", "-vf",
                             f"scale=-2:160:flags=bilinear,{tonemap(m)}format=yuvj420p", str(f)], timeout=60)
                    return QImage(str(f))

                self.lib.pool.submit(lambda: self._thumb_work(work, key))
        return self.pics[key]

    def _thumb_work(self, work, key):
        try:
            img = work()
        except Exception:  # noqa: BLE001 - fără miniatură, clipul rămâne cu numele
            return
        if self.lib and not self.lib.closed:
            self.bus.done.emit(lambda *_: self._thumb_done(key, img), None, None)

    def _thumb_done(self, key, img):
        if not img.isNull() and self.p:
            self.pics[key] = QPixmap.fromImage(img)
            self.tv.update()
            if not hasattr(self, "_refill"):
                self._refill = QTimer(self, singleShot=True, interval=250)
                self._refill.timeout.connect(self._fill_pics)
            self._refill.start()

    def _fill_pics(self):
        if self.p:
            for q in (self.pool, self.pool2, self.pool3):
                q.fill(self.p.s.assets, self.thumb)
            self.color.fill_strip(self.p.s.assets)

    # ---------- redare ----------
    @property
    def tr(self) -> Transport:
        return {"Color": self.cv, "Deliver": self.dv, "Cut": self.kv, "Fairlight": self.fv}.get(self.page, self.ev)

    def set_loop(self, on):
        for b in (*(v.loop for v in self.views), self.loop):
            b.setChecked(on)
        if self.player:
            self.player.loop = on

    def _sound_on(self, on):
        for t in self.views:
            t.mute.setChecked(on)
        if self.player:
            self.player.muted = not on or bool(os.environ.get("VEDIT_APP_MUTE"))
            if self.player.playing:
                self.player.seek(self.player.t)

    def toggle_play(self):
        if self.page == "Edit" and self.src.hasFocus():
            self.src.toggle()
        elif self.player:
            self.player.toggle()

    def _shuttle(self, d):
        if self.player:
            v = self.player.speed if self.player.playing else 0
            self.player.play(min(v * 2, 8) if v * d > 0 and d > 0 else max(v * 2, -8) if v * d > 0 else d)

    def jump(self, d):
        if not self.player or not self.player.starts:
            return
        marks, t = [*self.player.starts, self.player.dur], self.player.t
        later, before = [m for m in marks if m > t + .02], [m for m in marks if m < t - .02]
        self.player.seek(later[0] if d > 0 and later else before[-1] if d < 0 and before else t)

    def _playing(self, on):
        for t in (*self.views, self.fusion, self.fair):
            t.play.setChecked(on)
        self._box()
        if on:
            self._exact_n += 1
            self.exact_timer.stop()
        else:
            self.exact_timer.start()

    def _moved(self, t):
        fps, dur = self.p.tl.fps, max(self.player.dur, 1e-6)
        tc = timecode(t, fps)
        for q in self.views:
            q.tc.setText(tc)
            q.big.setText(tc)
            q.bar.f = min(t / dur, 1)
            q.bar.update()
        for q in self.tvs:
            q.set_time(t, self.player.playing)
        self.fair.big.setText(tc)
        self.inspector.refresh(min(t, self.player.shown))
        self.keys.track.t = t
        self.keys.track.update()
        if self.page == "Color":
            self.color.keys.track.t = t
            self.color.keys.track.update()
        self._box()
        for q in (self.color.mini, self.r_mini, self.cut_mini):
            q.t = t
            q.update()
        self._under(t)
        if self.page == "Fusion":
            self.fusion.tick()
        if not self.player.playing:
            self._exact_n += 1
            self.exact_timer.start()

    def _under(self, t, force=False):
        t = min(t, self.player.shown) if t >= self.player.dur - 1e-6 else t
        starts, clips = self.player.starts, self.player.tl.clips
        i = max((k for k, s in enumerate(starts) if s <= t + 1e-6), default=None)
        cid = clips[i].id if i is not None else None
        rows, target = self._layers(t)
        sig = [r[0] for r in rows] + [target]
        if cid != self.cur or force or sig != self._lsig:
            self.cur, self._lsig, self.color.layers = cid, sig, rows
            kind = "clip" if target == cid else "broll"
            x = P.find(self.player.tl, kind, target) if target else None
            if self._tracking and target != self.color.cid:
                self._tracking.set()
            if x:
                self.color.t = rows[sig.index(target)][2]
                self.color.tracker.graph.span = (x.src_in, x.src_out if kind == "clip" else x.src_in + x.duration)
            self.color.load(self.player.tl, target)
            self.color.mark()
            self._edit_grade()
            self.color.keys.track.load(kind, target or "", self.player.tl, t)
            if self.page == "Fusion" and not force:
                self.fusion.load(cid)

    def _color_time(self, t):
        rows, target = self._layers(t)
        now = next((r[2] for r in rows if r[0] == target), None)
        if now is not None and [r[0] for r in rows] + [target] == self._lsig and self.color.tick(now, self.player.playing, rows):
            self._edit_grade()

    def _seek_src(self, k):
        i = self.color.cid
        kind = "broll" if P.find(self.player.tl, "broll", i) else "clip"
        if i:
            self.player.seek(P.tl_time(self.player.tl, kind, P.find(self.player.tl, kind, i), k))

    def _layers(self, t):
        """([(id, graful de culoare, timpul lui)] de la V1 în sus, id-ul celui din pagina Color)."""
        from . import nodesview as nv

        tl, starts = self.player.tl, self.player.starts
        i = max((k for k, s in enumerate(starts) if s <= t + 1e-6), default=None)
        if i is None:
            return [], None
        c = tl.clips[i]
        rows, target = [(c.id, nv.graph_of(c), c.src_at(max(t - starts[i], 0)))], c.id
        for b in (b for b in tl.stack() if b.adjust and b.start <= t < b.end):
            rows.append((b.id, nv.graph_of(b), b.src_in + t - b.start))
            if self.sel == ("broll", b.id):
                target = b.id
        return rows, target

    def track(self, mode):
        """Tracker: urmărește obiectul din fereastra nodului, cadru cu cadru, într-un fir separat."""
        from . import track as T
        from .media import Composer

        if mode == "stop":
            self._tracking and self._tracking.set()
            return
        col, tl = self.color, self.player.tl
        p, i = col.now(), next((k for k, c in enumerate(tl.clips) if c.id == self.cur), None)
        adj = P.find(tl, "broll", col.cid)
        if i is None or self._tracking or grade_val(p, "w_shape") == "none":
            return col.tracker.say.setText("Pune întâi o fereastră pe obiect, din paleta Window.")
        self.player.pause()
        use, node, cid, stop = col.tracker.use(), col.node, col.cid, threading.Event()
        c, s, fps, t0, old = tl.clips[i], self.player.starts[i], tl.fps, self.player.shown, copy.deepcopy(p.get("_anim", {}))
        self._tracking = stop
        col.tracker.busy()
        a, b = (adj.start, min(adj.end, tl.duration)) if adj else (s, s + c.body)
        here, first, last, starts = round(t0 * fps), math.ceil(a * fps - 1e-6), math.ceil(b * fps - 1e-6) - 1, list(self.player.starts)

        def work():
            comp, out, lost = Composer(self.lib), [], ""
            try:
                W, H = comp.size(tl)
                for go, frames in (("back", range(here, first - 1, -1)), ("fwd", range(here, last + 1))):
                    if mode not in (go, "both"):
                        continue

                    def pics(frames=frames):
                        for k in frames:
                            if stop.is_set():
                                return
                            if adj:
                                yield adj.src_in + k / fps - adj.start, comp.frame(tl, starts, k / fps).base
                            else:
                                yield c.src_at(k / fps - s), comp._clip(tl, i, s, k / fps, W, H)[0]

                    got = list(T.follow(pics(), p, use))
                    if len(got) < len(frames) and not stop.is_set():
                        lost = f"Am pierdut obiectul la {timecode(frames[len(got)] / fps, fps)}; de acolo pune fereastra de mână și urmărește din nou."
                    out += got
            finally:
                comp.close()
            return (T.rows(out, use, old) if len(out) > 1 else {}), lost

        def then(r, err):
            self._tracking = None
            if not self.player:
                return
            anim, lost = r or ({}, f"Urmărirea nu a mers: {err}")
            if anim and col.cid == cid:
                col.tracked(node, anim)
            col.tracker.idle(lost)
            if lost:
                self.say(lost)

        self.bus.run(work, then)

    def _edit_grade(self):
        """Viewerul din Edit arată aceeași culoare ca pagina Color."""
        for q in (self.ev, self.dv, self.kv, self.fv):
            q.view.set_stages(self.cv.view.stages)

    def _frame(self, f):
        if not self.player:
            return      # un cadru pornit înainte de închiderea proiectului
        if f.clip != self.cur and f.clip is not None and self.player and self.player.playing:
            return      # cadrul de dinaintea tăieturii n-are ce căuta sub culoarea clipului nou
        if self.page == "Fusion":
            self.fusion.show_frame(f)
            return
        self._color_time(f.t)
        v = self.tr.view
        v.badge = "" if f.base.any() or not self.lib.pending else "Pregătesc media…"
        self.color.base = f.base
        v.set_frame(f)

    def _graded(self, rgb):
        if self.page == "Color":
            self.color.feed(rgb)

    # ---------- cadrul exact ----------
    def _exact_soon(self):
        self._edit_grade()
        if not (self.player and self.player.playing):
            self._exact_n += 1
            self.exact_timer.start()

    def _needs_exact(self) -> str:
        """Ce are cadrul curent și nici viewerul, nici Render Cache nu arată."""
        tl, t = self.player.tl, self.player.shown
        c = next((c for c in tl.clips if c.id == self.cur), None)
        if not c:
            return ""
        out = list(getattr(self.color, "off", []))
        for b in tl.broll:
            if b.adjust and not b.off and b.start <= t < b.end and tl.shown(f"V{b.track}") and any(n.on for n in b.ofx):
                out += [] if self.page != "Color" and self.lib.cache.find("adjust", b.id, t) else ["Adjustment Clip"]
        if self.page != "Color":
            at = lambda rows: any(x.start <= t < x.end for x in rows)  # noqa: E731
            out += ["motion"] * at(tl.motion) + ["grafică în spatele subiectului"] * at([g for g in tl.graphics if g.behind])
            out += ["overlay"] * any(o.start <= t < o.start + o.duration for o in tl.overlays)
            out += ["subtitrări animate"] * (tl.caption_engine == "motion" and at(tl.captions)) + ["ramă"] * at([b for b in tl.broll if b.frame])
        return ", ".join(dict.fromkeys(out))

    def _exact(self):
        """La pauză, cadrul trece prin randarea adevărată dacă are ceva ce placa video nu știe."""
        if not self.player or self.player.playing or self.page not in ("Edit", "Color", "Deliver", "Cut") or self.cv.view.show_key:
            return
        why = self._needs_exact()
        if not why or self.rendering or getattr(self, "_exact_busy", False):
            return
        whole = len(self._lsig or ()) > 2                       # peste clip mai e un Adjustment Clip
        n, page, t, cid, name = self._exact_n, self.page, self.player.shown, self.cur, self.p.dir.name
        dt = t - self.player.starts[next(i for i, c in enumerate(self.player.tl.clips) if c.id == cid)]
        self._exact_busy = True
        self.tr.view.badge = f"Randez cadrul exact ({why})"
        self.tr.view.update()

        def work():
            import cv2

            from ..project import Project

            q = Project(name)        # altă copie a proiectului: firul ăsta nu atinge starea din fereastră
            if page == "Color" and not whole:
                img = cv2.imdecode(np.frombuffer(q.clip_frame(cid, dt, max_side=1280), np.uint8), cv2.IMREAD_COLOR)
            else:
                path = Path(q.frame_at(t, "app_frame"))
                img = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        def then(img, err):
            self._exact_busy = False
            if not self.player:
                return
            v = {"Edit": self.ev, "Deliver": self.dv, "Cut": self.kv}.get(page, self.cv).view
            if n != self._exact_n or page != self.page or self.player.playing:
                v.badge = ""
                v.update()
                self.exact_timer.start()
                return
            v.badge = f"Cadru exact ({why})" if err is None else "Cadrul exact n-a ieșit; vezi bara de jos"
            if err is None:
                v.set_exact(img)
            else:
                self.say(err)
                v.update()

        self.bus.run(work, then)

    # ---------- comenzi ----------
    def go(self, name):
        if name == "Photo" and name not in self.widgets:      # se construiește abia când o deschizi prima dată
            from .photopage import PhotoPage

            self.photo = self.widgets["Photo"] = PhotoPage(self)
            self.pages.addWidget(self.photo)
        self.page = name
        self.tabs[name].setChecked(True)
        self.pages.setCurrentWidget(self.widgets[name])
        for page, b in self.toggles:
            b.setVisible(page == name)
        for a, pages in self.actions_:
            a.setEnabled(not pages or name in pages)
        if self.player:
            q = self.page_tv()
            if q is not self.tv and not getattr(q, "_seen", False):
                q._seen = True
                QTimer.singleShot(0, lambda: q.tl and q.fit(True))
            if name == "Fusion":
                self.fusion.load(self.cur)
            if name == "Photo":
                self.photo.load()
            self.lib.no_adjust = name == "Color"
            self._under(self.player.shown)
            self._exact_n += 1
            self.color._window_overlay()
            self.player.request()
            self.exact_timer.start()

    def _select(self, kind, i):
        self.sel = (kind, i)
        for q in self.tvs:                       # aceeași selecție pe Edit, Cut și Fairlight
            if q.sel != (kind, i):
                q.sel, q.more = (kind, i), set()
                q.update()
        tl = self.player.tl if self.player else None
        if tl and i and kind in ("clip", "broll", "title", "audio") and not P.find(tl, kind, i):
            kind = i = ""
        known = kind in ("clip", "broll", "title", "trans", "audio")
        self.inspector.load(kind if known else "", i if known else "", tl, self.p.s.assets if self.p else {}, self.player.shown if self.player else 0)
        self.keys.track.load("clip" if kind == "trans" else kind if known else "", i, tl, self.player.shown if self.player else 0)
        self._box()
        if tl:
            self._under(self.player.shown)           # un Adjustment Clip ales aici e cel colorat în pagina Color

    def _delete(self):
        if self.page == "Color":
            self.color.node_action("delete", self.color.node or "")
        elif self.page == "Fusion":
            if not self.fusion.keys.track.delete_selected():
                self.fusion.graph.act("delete")
        elif self.keys.isVisible() and self.keys.track.delete_selected():
            return
        else:
            items = self.items()
            marks = [i for k, i in items if k == "marker"]
            rest = [x for x in items if x[0] != "marker"]
            self.page_tv().pick([])
            if marks:
                self.do("marker_delete", ids=marks)
            if rest:
                self.do("delete_many", items=rest)

    # ---------- comenzile de montaj ----------
    def page_tv(self):
        return {"Cut": self.tv_cut, "Fairlight": self.tv_fair}.get(self.page, self.tv)

    def items(self):
        return self.page_tv().picked()

    def act(self, what, kw):
        """Cererile venite din panouri: „@…” sunt lucruri care nu trec prin edits.py."""
        if what == "@live":
            fn = kw.pop("fn")
            self.live(lambda tl: getattr(P, fn)(tl, **kw))
        elif what == "@fusion":
            self.fusion.graph.act(kw["what"])
        elif what.startswith("@"):
            self.long(what[1:], **kw)
        else:
            self._edited(what, kw)

    MADE = {"lift": "broll", "lower": "clip", "detach": "audio", "to_audio": "audio"}

    def _edited(self, what, kw):
        """O editare de pe timeline; elementul care și-a schimbat felul rămâne ales."""
        looped = what == "to_audio" and kw["kind"] == "music"
        r = self.do(what, **kw)
        if r and what in self.MADE:
            self.page_tv().pick([(self.MADE[what], r)])
        elif r and what == "cut_at":
            self.page_tv().pick(r)
        if r and looped:
            self.say("Muzica e acum un clip obișnuit: nu se mai repetă și nu mai coboară sub voce. Clic dreapta > Use as Music o pune la loc.")

    def live(self, fn):
        """Previzualizare cât tragi: se schimbă doar copia din player, proiectul rămâne neatins."""
        if not self.player:
            return
        tl = self.p.tl.model_copy(deep=True)
        try:
            fn(tl)
        except (ValueError, KeyError, StopIteration, AttributeError) as e:
            self.say(str(e))
            return
        self.player.tl = tl
        self.inspector.tl = self.keys.track.tl = self.fusion.inspector.tl = self.fusion.keys.track.tl = tl
        self.inspector.refresh()
        self.keys.track.update()
        self.fusion.inspector.refresh()
        self._box()
        if self.page == "Fusion":
            self.fusion.wait.start()
        self.player.request()

    def long(self, what, **kw):
        """Operații care durează (stabilizare, curățat sunetul): pe altă copie a proiectului, în fundal."""
        if what == "voice_isolate" and not kw.get("off"):
            from ..edit_ops import demucs_bin

            if demucs_bin() is None:
                self.changed()
                return self.say("Voice Isolation cere Demucs, un program separat. Noise Reduction merge fără nimic în plus.")
        name = self.p.dir.name
        self.status.setText({"stabilize": "Stabilizez clipul…", "voice_isolate": "Separ vocea…", "audio_clean": "Curăț sunetul…"}.get(what, "Lucrez…"))

        def work():
            from ..project import Project

            return getattr(Project(name), what)(**kw)

        def then(r, err):
            if self.p and self.p.dir.name == name:
                self._outside()
                self.say(err or (r if isinstance(r, str) else "Gata."))

        self.bus.run(work, then)

    # ---------- automatizările fără agent ----------
    AUTO = {"steps": ["clean", "silences", "subtitles"], "voice": "medium", "pause": .6, "pad": .15, "format": "9:16", "static": 4.0, "style": "bold_center",
            "emphasis": True, "model": "small", "lang": "", "file": "", "db": -18.0}

    def _auto_opts(self) -> dict:
        try:
            d = json.loads(QSettings("vedit", "app").value("auto") or "{}")
        except ValueError:
            d = {}
        return {**self.AUTO, **{k: v for k, v in d.items() if k in self.AUTO}}

    def auto_one(self, step: str):
        """Un singur pas, cu setările din Auto Edit, pe proiectul deschis."""
        if not self.p:
            return
        o = self._auto_opts()
        if step == "music":
            o["file"], _ = QFileDialog.getOpenFileName(self, "Add Music", str(Path(o["file"]).parent if o["file"] else Path.home()), "Audio (*.mp3 *.wav *.m4a *.flac *.aac *.ogg)")
            if not o["file"]:
                return
        self.swarm.auto([step], o, [self.p.dir.name])

    def auto_voice(self):
        from PySide6.QtWidgets import QPlainTextEdit

        if not self.p:
            return
        d = QDialog(self)
        d.setWindowTitle("Voiceover")
        d.resize(460, 280)
        lay = QVBoxLayout(d)
        box, lang, caps = QPlainTextEdit(placeholderText="Textul de citit"), QComboBox(), QCheckBox("Create Subtitles", checked=True)
        for k, v in auto.LANGS.items():
            if k:
                lang.addItem(v, k)
        row = QHBoxLayout()
        go = QPushButton("Generate", objectName="main")
        go.clicked.connect(d.accept)
        for w in (lang, caps, None, go):
            row.addWidget(w) if w else row.addStretch()
        lay.addWidget(box, 1)
        lay.addLayout(row)
        if d.exec() and box.toPlainText().strip():
            self.swarm.auto(["voiceover"], {"script": box.toPlainText(), "lang": lang.currentData(), "captions": caps.isChecked()}, [self.p.dir.name])

    def auto_dialog(self, _=False, batch=False):
        """Auto Edit: ce pași să facă, cu setările lor; pe proiectul deschis sau pe cele bifate în Projects."""
        from .autodialog import AutoDialog

        names = None if batch else [self.p.dir.name] if self.p else []
        if names == []:
            return
        d = AutoDialog(self, self._auto_opts(), len(self.swarm.picked) if batch else 1)
        if d.exec():
            o = d.values()
            QSettings("vedit", "app").setValue("auto", json.dumps(o))
            self.swarm.auto(o["steps"], o, names)

    def _low(self, target):
        for w, b in self.lows.items():
            b.setChecked(w is target)
        self.low.setVisible(target is not None)
        if target:
            self.low.setCurrentWidget(target)

    def set_mode(self, m):
        for q in self.tvs:
            q.mode = m
        {"arrow": self.b_sel, "trim": self.b_trim, "blade": self.b_blade}[m].setChecked(True)
        (self.fair.b_blade if m == "blade" else self.fair.b_arrow).setChecked(True)

    def _volume(self):
        if self.player:
            self.player.set_volume(self.vol.value() / 100 * (.18 if self.b_dim.isChecked() else 1))

    def under(self, what, **kw):
        """Operația pe clipul V1 ales sau, fără selecție, pe cel de sub playhead."""
        cid = next((i for k, i in self.items() if k == "clip"), self.cur)
        if cid:
            self.do(what, cid=cid, **kw)

    def split(self):
        """Taie la playhead ce e ales; fără selecție, clipul de pe V1."""
        if self.player:
            rest = [x for x in self.items() if x[0] in ("broll", "title", "audio")]
            if rest:
                self._edited("cut_at", {"items": rest, "t": self.player.shown})
            if not rest or any(k == "clip" for k, _ in self.items()):
                self.do("split", t=self.player.shown)

    def put_in(self, what):
        """Butoanele Insert, Overwrite, Replace, Place on Top, Append: din Source sau, dacă e gol, din Media Pool."""
        if not self.p:
            return
        q = self.pool3 if self.page == "Cut" else self.pool
        it = q.currentItem()
        if self.src.aid and self.src.isVisible():
            self._from_source(what, self.src.aid, self.src.a, self.src.b)
        elif it:
            self._from_source(what, it.data(Qt.ItemDataRole.UserRole), None, None)
        else:
            self.say("Alege întâi un clip din Media Pool.")

    def use(self, what, aim=None, t=None):
        """Un efect din Effects Library, lăsat pe timeline (aim, t) sau pus cu dublu-clic la playhead."""
        if not self.p or not self.player:
            return
        kind, _, key = what.partition("|")
        t = self.player.shown if t is None else t
        aim = aim if aim and aim[1] else None
        if kind in ("trans", "afade"):
            cuts = list(zip(self.player.starts, self.p.tl.clips))[1:]
            picked = next((i for k, i in self.items() if k == "clip" and i != self.p.tl.clips[0].id), None) if not aim else None
            cid = aim[1] if aim else min(cuts, key=lambda r: abs(r[0] - t))[1].id if cuts else picked
            if not cid:
                self.say("Tranziția stă între două clipuri: taie clipul sau mai pune unul.")
            elif kind == "afade":
                self.do("crossfade", cid=cid, dur=float(key))
            else:
                self._transition(cid, key)
        elif kind == "title":
            text, style, anim = title_of(key, self.p.tl.width, self.p.tl.height)
            i = self.do("title_add", at=t, name=key, text=text, style=style, anim=anim, track=aim[1] if aim and aim[0] == "track" else None)
            if i:
                self.page_tv().pick([("title", i)])
                self.inspector.show_tab("Video")
        elif kind in ("fx", "afx", "fusion"):
            it = aim or next(((k, i) for k, i in self.items() if k == "clip" or (k == "broll" and kind == "fx")), None) or (("clip", self.cur) if self.cur else None)
            if not it:
                self.say("Alege un clip pe care să pun efectul.")
            elif kind == "fusion":
                self._goto_clip(it[1])
                self.go("Fusion")
            elif kind == "fx":
                self.do("effect_add", kind=it[0], i=it[1], fx=key)
                self.page_tv().pick([it])
                self.inspector.sub["Effects"] = 1
                self.inspector.show_tab("Effects")
            else:
                aid = self.p.tl.clip(it[1]).asset
                self.long("voice_isolate", aid=aid) if key == "isolate" else self.long("audio_clean", aid=aid, preset=key.split(":")[1])
        elif kind == "sfx":
            i = self.do("sfx_put", kind=key, at=t)
            if i:
                self.page_tv().pick([("sfx", i)])
        elif kind == "adjust":
            i = self.do("adjustment", at=t, track=aim[1] if aim and aim[0] == "track" else None)
            if i:
                self.page_tv().pick([("broll", i)])
                self.say("Adjustment Clip: efectele, culoarea și Transform puse pe el se aplică pe tot ce e dedesubt.")
        elif kind == "gen":
            self._generator(key, aim[0] if aim else "V1", t)

    def _transition(self, cid, key):
        c = self.p.tl.clip(cid)
        trim = False
        if key and not c.transition and edits.handles(self.p, cid, 1.0) > .02:
            m = QMessageBox(self)
            m.setWindowTitle("Add Transitions")
            m.setText("Clipurile n-au destul material dincolo de tăietură pentru tranziție.\nTrim Clips le scurtează ca să se suprapună.")
            m.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            yes = m.addButton("Trim Clips", QMessageBox.ButtonRole.AcceptRole)
            m.exec()
            if m.clickedButton() is not yes:
                return
            trim = True
        self.do("transition", cid=cid, type=key or None, trim=trim)
        if key and self.p.tl.clip(cid).transition:
            self.page_tv().pick([("trans", cid)])

    def _generator(self, name, track, t):
        """Generatorul devine un fișier din proiect, ca orice alt clip."""
        tl = self.p.tl
        f = self.p.dir / "generators" / f"{re.sub('[^A-Za-z0-9]+', '_', name)}_{tl.width}x{tl.height}.mp4"
        proj = self.p
        self.status.setText(f"Fac {name}…")

        def work():
            from ..ff import run

            if f.exists():
                return
            f.parent.mkdir(exist_ok=True)
            head_, _, tail = GENERATORS[name].partition(",")
            src = f"{head_}{':' if '=' in head_ else '='}s={tl.width}x{tl.height}:r={tl.fps:g}" + (f",{tail}" if tail else "")
            tmp, pic = f.with_suffix(".part.mp4"), f.with_suffix(".png")
            enc = ["-t", "20", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(tmp)]
            if name == "Noise":
                run(["-y", "-f", "lavfi", "-i", src, *enc], timeout=300)
            else:
                run(["-y", "-f", "lavfi", "-i", src, "-frames:v", "1", str(pic)], timeout=60)
                run(["-y", "-loop", "1", "-framerate", f"{tl.fps:g}", "-i", str(pic), *enc], timeout=300)
                pic.unlink()
            tmp.replace(f)

        def then(_, err):
            if err or self.p is not proj:
                self.say(err or "")
                return
            aid = (self.add_files([str(f)]) or [None])[0]
            if aid:
                self._dropped([(aid, 0.0, 5.0)], track, t)

        self.bus.run(work, then)

    def record(self):
        """Butonul roșu din Fairlight: pornește microfonul și montajul; a doua apăsare oprește și pune vocea pe A3."""
        from .channel import Recorder, join_take, save_take

        b = self.fair.rec
        if not self.player or not self.player.dur:
            b.setChecked(False)
            return
        if self._rec is None:
            r = Recorder(self)
            try:
                name = r.start()
            except ValueError as e:
                b.setChecked(False)
                self.say(str(e))
                return
            self._rec = (r, self.player.shown, name)
            b.setChecked(True)
            self.player.play()
            self.say(f"Înregistrez de la {name}. Apasă din nou butonul roșu ca să oprești; folosește căști, altfel intră și montajul în microfon.")
            return
        (r, at, _), self._rec = self._rec, None
        b.setChecked(False)
        x = r.stop()
        self.player.pause()
        if len(x) < 4800:
            self.say("N-a ajuns sunet de la microfon.")
            return
        old, nar = None, self.p.tl.narration
        if nar and nar.asset in self.p.s.assets:
            from ..ff import ffmpeg_bin

            raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", self.p.s.assets[nar.asset].path, "-ac", "1", "-ar", "48000", "-f", "s16le", "-"], capture_output=True, timeout=120).stdout
            old = np.frombuffer(raw[:len(raw) // 2 * 2], np.int16)
        y, start = join_take(old, nar.start if nar else 0.0, x, at)
        d, n = self.p.dir / "voice", 1
        while (d / f"Voice Over {n:02d}.wav").exists():
            n += 1
        save_take(d / f"Voice Over {n:02d}.wav", y)
        self.do("narrate", path=str(d / f"Voice Over {n:02d}.wav"), start=start)

    def _audio_fx(self):
        c = next((c for c in self.p.tl.clips if c.id == self.cur), None) if self.p else None
        if not c:
            return
        m = QMenu(self)
        m.addAction("Voice Isolation: oprește" if c.asset in self.p.tl.voice else "Voice Isolation", lambda: self.long("voice_isolate", aid=c.asset, off=c.asset in self.p.tl.voice))
        for k in ("light", "medium", "strong", "voice", "studio", "none"):
            m.addAction({"voice": "Vocal Channel", "studio": "Dialogue Processor", "none": "Fără curățare"}.get(k, f"Noise Reduction ({k})"), lambda k=k: self.long("audio_clean", aid=c.asset, preset=k))
        m.exec(QCursor.pos())

    # ---------- clipboard ----------
    def copy(self):
        items = [x for x in self.items() if x[0] in ("clip", "broll", "title", "audio")]
        if self.p and items:
            self.clip = edits.copy_items(self.p, items)
            self.attrs = next((d for k, d in self.clip if k in ("clip", "broll")), self.attrs)
            self.say(f"{len(items)} copiate" if len(items) > 1 else "Copiat")

    def cut(self):
        self.copy()
        if self.clip:
            self._delete()

    def paste(self):
        if self.p and self.clip:
            r = self.do("paste", items=self.clip, at=self.player.shown)
            if r:
                self.page_tv().pick(r)

    def paste_attrs(self):
        items = [x for x in self.items() if x[0] in ("clip", "broll")]
        if not self.attrs or not items:
            self.say("Copiază un clip (Ctrl+C), apoi alege clipurile care îi iau atributele.")
            return
        d = QDialog(self)
        d.setWindowTitle("Paste Attributes")
        lay = QVBoxLayout(d)
        boxes = []
        for name, ks in edits.ATTRS:
            b = QCheckBox(name)
            b.setChecked(any(self.attrs.get(k) for k in ks if k not in ("crop", "speed")))
            boxes.append(b)
            lay.addWidget(b)
        go = QPushButton("Apply", objectName="main")
        go.clicked.connect(d.accept)
        lay.addWidget(go)
        if d.exec():
            self.do("paste_attributes", src=self.attrs, items=items, names=[b.text() for b in boxes if b.isChecked()])

    # ---------- markere, in / out ----------
    def mark(self, k, clear=False):
        """I / O pe timeline (sau în Source, când el are focusul)."""
        if not self.player:
            return
        if k in (0, 1) and not clear and self.src.isVisible() and self.src.hasFocus():
            self.src.mark("ab"[k])
            return
        span = list(self.tv.span)
        if k is None:
            span = [None, None]
        elif k in ("clip", "sel"):
            rows = [(c.id, s, s + c.duration) for s, c in zip(self.player.starts, self.p.tl.clips)]
            hit = [r[1:] for r in rows if (r[0] == self.cur if k == "clip" else ("clip", r[0]) in self.items())]
            if hit:
                span = [min(a for a, _ in hit), max(b for _, b in hit)]
        else:
            span[k] = None if clear else self.player.shown + (1 / self.p.tl.fps if k else 0)
            if None not in span and span[0] >= span[1]:
                span[1 - k] = None
        for q in self.tvs:
            q.span = span
            q.update()

    def delete_range(self):
        a, b = self.tv.span
        if a is not None and b is not None:
            self.do("delete_range", a=a, b=b)
            self.mark(None)

    def add_marker(self):
        if self.p:
            self.do("marker", t=self.player.shown)

    def _near_marker(self):
        k, i = self.sel
        rows = self.p.tl.markers if self.p else []
        return next((m for m in rows if (k, i) == ("marker", m.id)), min((m for m in rows if abs(m.t - self.player.shown) < .5), key=lambda m: abs(m.t - self.player.shown), default=None))

    def drop_marker(self):
        m = self._near_marker()
        if m:
            self.do("marker_delete", ids=[m.id])

    def edit_marker(self):
        m = self._near_marker()
        if not m:
            return
        d = QDialog(self)
        d.setWindowTitle("Marker")
        form = QFormLayout(d)
        name, col = QLineEdit(m.name), QComboBox()
        for c in ("#1f8fff", "#3fb8c4", "#4fae58", "#d9c13f", "#e64b3d", "#e082b0", "#b048d8", "#e6e6ea"):
            pm = QPixmap(48, 12)
            pm.fill(QColor(c))
            col.addItem(QIcon(pm), "", c)
        col.setIconSize(QSize(48, 12))
        col.setCurrentIndex(max(col.findData(m.color.lower()), 0))
        form.addRow("Name", name)
        form.addRow("Color", col)
        go, drop = QPushButton("Done", objectName="main"), QPushButton("Remove Marker")
        go.clicked.connect(d.accept)
        drop.clicked.connect(lambda: d.done(2))
        form.addRow(drop, go)
        r = d.exec()
        if r == 2:
            self.do("marker_delete", ids=[m.id])
        elif r:
            self.do("marker", t=m.t, i=m.id, name=name.text(), color=col.currentData())

    def to_marker(self, d):
        if self.player:
            hit = [m.t for m in self.p.tl.markers if (m.t - self.player.shown) * d > .02]
            if hit:
                self.player.seek(min(hit) if d > 0 else max(hit))

    def _paths(self):
        kind, i = self.sel
        x = P.find(self.p.tl, kind, i) if self.p else None
        return (kind, i, [q for _, rows in P.groups(kind, x) for q, _ in rows]) if x else (kind, i, [])

    def to_key(self, d):
        kind, i, paths = self._paths()
        t = P.neighbour(self.player.tl, kind, i, paths, self.player.shown, d) if paths else None
        if t is not None:
            self.player.seek(t)

    def key_all(self, on):
        """Keyframe la playhead pe Transform (sau pe tot ce e deja animat)."""
        kind, i, paths = self._paths()
        if paths:
            x = P.find(self.p.tl, kind, i)
            use = [q for q in paths if P.keys(x, q)] or [q for q in paths if q.split(".")[-1] in ("zoom_x", "zoom_y", "pos_x", "pos_y", "x", "y")]
            self.do("param", fn="key", kind=kind, i=i, paths=use, t=self.player.shown, on=on)

    def nudge(self, n):
        """, și . mută ce e ales cu un cadru."""
        kind, i = self.sel
        x = P.find(self.p.tl, kind, i) if self.p else None
        dt = n / self.p.tl.fps if self.p else 0
        if x is not None and kind == "title":
            self.do("title_move", i=i, start=x.start + dt)
        elif x is not None and kind in ("broll", "audio"):
            self.do("broll_change", bid=i, start=x.start + dt)
        elif x is not None and kind == "clip":
            self.do("slip" if self.tv.mode == "trim" else "roll", cid=i, dt=dt)

    def extend(self):
        """E: tăietura cea mai apropiată vine la playhead."""
        cuts = list(zip(self.player.starts, self.p.tl.clips))[1:] if self.player else []
        if cuts:
            s, c = min(cuts, key=lambda r: abs(r[0] - self.player.shown))
            self.do("roll", cid=c.id, dt=self.player.shown - s)

    def play_again(self):
        if self.player:
            a = getattr(self.player, "from_", 0.0)
            self.player.pause()
            self.player.seek(a)
            self.player.play()

    def ask_duration(self):
        kind, i = self.sel if self.sel[0] in ("clip", "broll", "title", "audio") else ("clip", self.cur)
        x = P.find(self.p.tl, kind, i) if self.p and i else None
        if x:
            v, ok = QInputDialog.getDouble(self, "Clip Duration", "Secunde:", x.end - x.start if kind == "title" else x.duration, .04, 36000, 2)
            if ok:
                self.do("duration", kind=kind, i=i, dur=v)

    def ask_speed(self):
        c = next((c for c in self.p.tl.clips if c.id == (self.sel[1] if self.sel[0] == "clip" else self.cur)), None) if self.p else None
        if c:
            v, ok = QInputDialog.getDouble(self, "Change Clip Speed", "Viteza (%):", c.speed * 100, 25, 400, 1)
            if ok:
                self.do("patch", cid=c.id, speed=v / 100)

    def match_frame(self):
        """F: deschide în Source cadrul de sub playhead."""
        c = next((c for c in self.p.tl.clips if c.id == self.cur), None) if self.p else None
        if c:
            self.src.show()
            self.src.load(c.asset, self.p.s.assets[c.asset])
            self.src.go(c.src_at(self.player.shown - self.player.starts[self.p.tl.clips.index(c)]))

    def find_media(self):
        kind, i = self.sel if self.sel[0] in ("clip", "broll") else ("clip", self.cur)
        x = P.find(self.p.tl, kind, i) if self.p and i else None
        for k in range(self.pool.count()) if x else ():
            if self.pool.item(k).data(Qt.ItemDataRole.UserRole) == x.asset:
                self.pool.setCurrentRow(k)

    def clear_cache(self):
        if self.lib:
            n = self.lib.cache.clear()
            self.say(f"Am golit Render Cache ({n} fișiere).")
            self.changed()

    def settings(self):
        """Project Settings: rezoluția și cadrele montajului."""
        if not self.p:
            return
        tl = self.p.tl
        d = QDialog(self)
        d.setWindowTitle("Project Settings")
        form = QFormLayout(d)
        size, fps = QComboBox(), QComboBox()
        sizes = [(1920, 1080), (3840, 2160), (1080, 1920), (1080, 1080), (1080, 1350)]
        for w, h in sizes + ([] if (tl.width, tl.height) in sizes else [(tl.width, tl.height)]):
            size.addItem(f"{w} x {h}", (w, h))
        size.setCurrentIndex(next(k for k in range(size.count()) if tuple(size.itemData(k)) == (tl.width, tl.height)))
        for f in sorted({24.0, 25.0, 30.0, 50.0, 60.0, float(tl.fps)}):
            fps.addItem(f"{f:g}", f)
        fps.setCurrentIndex(fps.findData(float(tl.fps)))
        form.addRow("Timeline resolution", size)
        form.addRow("Timeline frame rate", fps)
        go = QPushButton("Save", objectName="main")
        go.clicked.connect(d.accept)
        form.addRow("", go)
        if d.exec():
            w, h = size.currentData()
            self.do("settings", width=w, height=h, fps=fps.currentData())

    def shortcuts(self):
        d = QDialog(self)
        d.setWindowTitle("Keyboard Shortcuts")
        d.resize(460, 620)
        q = QListWidget()
        for a, pages in self.actions_:
            if a.shortcuts():
                q.addItem(f"{a.text()}:  {', '.join(k.toString() for k in a.shortcuts())}" + (f"   ({', '.join(pages)})" if pages else ""))
        QVBoxLayout(d).addWidget(q)
        d.exec()

    # ---------- mânerele din viewer ----------
    def _box(self):
        v, box = self.ev.view, None
        kind, i = self.sel
        pl = self.player
        x = P.find(pl.tl, kind, i) if pl and i and self.page == "Edit" and self.b_box.isChecked() and not pl.playing else None
        if x is not None and kind in ("clip", "broll", "title"):
            s = P.start(pl.tl, kind, x)
            end = x.end if kind == "title" else s + x.duration
            size, kt = (pl.tl.width, pl.tl.height), P.key_time(pl.tl, kind, x, pl.shown)
            if not s - 1e-6 <= pl.shown < end + 1e-6 or (kind == "broll" and x.mode != "full") or (kind == "title" and x.style is None):
                pass
            elif kind == "title":
                vals = {k: P.value(x, f"txt.{k}", kt) for k in ("x", "y", "zoom_x", "zoom_y", "rotate", "align", "anchor", "size", "font", "bold", "upper", "tracking")}
                f = QFont(vals["font"])
                f.setPixelSize(max(4, round(vals["size"] / 100 * size[1])))
                f.setBold(vals["bold"] == "da")
                m = QFontMetricsF(f)
                k = f.pixelSize() / max(m.ascent() + m.descent(), 1)          # libass măsoară litera cu tot cu ascendente
                lines = (x.text.upper() if vals["upper"] == "da" else x.text).split("\n")
                ext = max(m.horizontalAdvance(q) + vals["tracking"] * len(q) for q in lines) * k, f.pixelSize() * len(lines)
                box = {"kind": "txt", "v": vals, "size": size, "ext": ext}
            else:
                box = {"kind": "xf", "v": {k: P.value(x, f"xf.{k}", kt) for k in XF_PARAMS}, "size": size, "ext": size}
        if box != v.box:
            v.box = box
            if not box:
                v.setCursor(Qt.CursorShape.ArrowCursor)
            v.update()

    def _boxed(self, values, done):
        kind, i = self.sel
        kw = dict(kind=kind, i=i, values=values, t=self.player.shown)
        self.do("param", fn="put", **kw) if done else self.live(lambda tl: P.put(tl, **kw))

    # ---------- meniul timeline-ului ----------
    def _opened(self, kind, i):
        if kind == "marker":
            self.sel = (kind, i)
            self.edit_marker()
        elif kind in ("clip", "broll", "title", "trans", "audio"):
            for page, b in self.toggles:
                if page == "Edit" and b.text() == "Inspector":
                    b.setChecked(True)
            self.inspector.show_tab("Transition" if kind == "trans" else "Audio" if kind == "audio" else "Video")
            if kind == "title" and self.p.tl.texts and getattr(self.inspector, "box", None):
                self.inspector.box.setFocus()
                self.inspector.box.selectAll()

    def _tl_menu(self, it, pos):
        m, kind = QMenu(self), it[0] if it else ""
        add = m.addAction
        if kind == "marker":
            add("Modify Marker...", self.edit_marker)
            add("Delete Marker", self._delete)
        elif kind == "trans":
            for g, rows in TRANS:
                s = m.addMenu(g)
                for name, k in rows:
                    s.addAction(name, lambda k=k: self.do("transition", cid=it[1], type=k))
            m.addSeparator()
            add("Remove Transition", self._delete)
        elif it:
            add("Cut", self.cut)
            add("Copy", self.copy)
            if kind in ("clip", "broll"):
                add("Paste Attributes...", self.paste_attrs)
                add("Remove Attributes", lambda: self.do("remove_attributes", items=self.items()))
            m.addSeparator()
            if kind in ("clip", "broll", "audio"):
                x = P.find(self.p.tl, *it)
                a = add("Enable Clip", lambda: self.do("enable", items=self.items()))
                a.setCheckable(True)
                a.setChecked(not x.off)
                add("Find in Media Pool", self.find_media)
            if kind == "clip":
                add("Open in Fusion Page", lambda: (self._goto_clip(it[1]), self.go("Fusion")))
                add("Change Clip Speed...", self.ask_speed)
                add("Split at Playhead", self.split)
                add("Detach Audio", lambda: self._edited("detach", dict(cid=it[1], at=self.player.starts[edits.index(self.p.tl, it[1])])))
                add("Move to Video 2", lambda: self.do("lift", cid=it[1], at=self.player.starts[edits.index(self.p.tl, it[1])]))
            if kind == "broll" and P.find(self.p.tl, *it).adjust:
                add("Open in Color Page", lambda: (self.page_tv().pick([it]), self.player.seek(min(max(self.player.shown, P.find(self.p.tl, *it).start), P.find(self.p.tl, *it).end - .05)), self.go("Color")))
            elif kind == "broll":
                add("Move to Video 1", lambda: self.do("lower", bid=it[1], at=P.find(self.p.tl, *it).start))
            if kind == "audio":
                add("Use as Music (loop, ducking)", lambda: self.do("as_music", i=it[1]))
            if kind in ("clip", "broll", "title", "audio"):
                add("Change Clip Duration...", self.ask_duration)
            if kind == "title" and P.find(self.p.tl, *it).style is None:
                add("Convert to Title", lambda: self.do("convert_title", i=it[1]))
            m.addSeparator()
            add("Delete", self._delete)
        else:
            add("Paste", self.paste)
            add("Add Marker", self.add_marker)
            add("Add Title", lambda: self.use("title|Text+"))
            add("Zoom to Fit", lambda: self.page_tv().fit())
        m.exec(pos)

    def _index(self):
        tl, fps = self.p.tl, self.p.tl.fps
        rows = [(s, "V1", Path(self.p.s.assets[c.asset].path).name if c.asset in self.p.s.assets else c.asset) for c, s in zip(tl.clips, self.player.starts)]
        rows += [(b.start, f"V{b.track}", Path(self.p.s.assets[b.asset].path).name) for b in tl.broll if b.asset in self.p.s.assets] + [(x.start, "Audio", Path(self.p.s.assets[x.asset].path).name) for x in tl.audio if x.asset in self.p.s.assets] + [(b.start, f"V{b.track}", "Adjustment Clip") for b in tl.broll if b.adjust]
        rows += [(x.start, f"V{tl.level(x)}", x.text.split("\n")[0]) for x in tl.texts] + [(m.t, "Marker", m.name or "Marker") for m in tl.markers]
        self.index.clear()
        for k, (t, tr, name) in enumerate(sorted(rows), 1):
            it = QListWidgetItem(f"{k:>3}   {tr:<7} {timecode(t, fps)}   {name}")
            it.setData(Qt.ItemDataRole.UserRole, t + 1e-3)
            self.index.addItem(it)

    def _history(self, what):
        if self.p:
            self.sync()
            was = self.p.tl.model_copy(deep=True)
            r = getattr(self.p, what)()
            self.stamp = self._mtime()
            self.changed()
            self.swarm.mirror_history(what, was, self.p.tl.model_copy(deep=True))
            if r.startswith("nimic"):
                self.say(r)

    def _grade(self, graphs):
        self.do("set_nodes", graphs=graphs)

    def _goto_clip(self, cid):
        i = next((i for i, c in enumerate(self.player.tl.clips) if c.id == cid), None)
        b = P.find(self.player.tl, "broll", cid)
        if b:
            self._select("broll", cid)
            if not b.start <= self.player.shown < b.end:
                self.player.seek(b.start + .04)
        elif i is not None and self.sel[0] == "broll" and self.cur == cid:      # înapoi de la Adjustment Clip la clipul de sub el
            self._select("clip", cid)
        elif i is not None:
            self.player.seek(self.player.starts[i] + min(0.04, self.player.tl.clips[i].duration / 2))

    def _bypass(self):
        v = self.cv.view
        v.bypass = not v.bypass
        v.badge = "Bypass" if v.bypass else ""
        v.update()

    def _highlight(self, mode):
        v = self.cv.view
        v.show_key = 0 if v.show_key == mode else mode
        v.exact = None
        v._dirty = True
        v.update()

    def import_media(self):
        if self.p:
            files, _ = QFileDialog.getOpenFileNames(self, "Import Media", str(Path.home()), VIDEO)
            self.add_files(files)

    def add_files(self, files) -> list[str]:
        """Fișierele intră în proiect; întoarce id-urile lor."""
        if not self.p:
            self.say("Întâi deschide sau creează un proiect.")
            return []
        out = []
        for f in files:
            try:
                self.sync()
                old = set(self.p.s.assets)
                same = next((a for a, m in self.p.s.assets.items() if os.path.realpath(m.path) == os.path.realpath(f)), None)
                if not same:
                    self.p.add_asset(f)
                    self.stamp = self._mtime()
                out += [same] if same else [a for a in self.p.s.assets if a not in old]
            except Exception as e:  # noqa: BLE001
                self.say(f"{Path(f).name}: {e}")
        if files:
            self.changed()
        return out

    def _dropped(self, cargo, track, t):
        """Ceva lăsat pe timeline: clip din Media Pool, bucată din Source sau fișiere din afara aplicației."""
        if isinstance(cargo[0], str):
            cargo = [(a, None, None) for a in self.add_files(cargo)]
        for aid, a, b in cargo:
            m = self.p.s.assets[aid]
            if not m.has_video:
                if track in ("A1", "A2"):
                    self._music(aid)
                    continue
                n = int(track[1:]) if track[1:].isdigit() else None
                i = self.do("audio_add", aid=aid, at=t, src_in=a, src_out=b, track=n)
                if i:
                    self.page_tv().pick([("audio", i)])
                    x = P.find(self.p.tl, "audio", i)
                    t, track = x.end, f"A{x.track}"
            elif track != "V1":
                n = self.p.tl.top() + 1 if track == "V+" else int(track[1:])
                i = self.do("place", aid=aid, at=t, src_in=a, src_out=b, track=n)
                if i and P.find(self.p.tl, "broll", i):
                    self.page_tv().pick([("broll", i)])
                track = f"V{n}"
                t += (m.duration if b is None else b) - (a or 0)
            else:
                cid = self.do("append", aid=aid, at=t, src_in=a, src_out=b)
                if cid:
                    self.tv.pick([("clip", cid)])
                    t += self.p.tl.clip(cid).duration

    def _music(self, aid):
        self.sync()
        self.p.set_music(aid)
        self.stamp = self._mtime()
        self.changed()

    def _to_source(self, it):
        aid = it.data(Qt.ItemDataRole.UserRole)
        if self.page == "Edit":
            self.src.setVisible(True)
            self.src.load(aid, self.p.s.assets[aid], self.p.s.meta.get(aid, {}).get("source") == "image")

    def _from_source(self, what, aid, a, b):
        t = self.player.shown
        if what == "place":
            self.do("place", aid=aid, at=t, src_in=a, src_out=b)
        elif what == "overwrite":
            self.do("overwrite", aid=aid, at=t, src_in=a, src_out=b)
        elif what == "replace":
            if self.cur:
                self.do("replace", cid=self.cur, aid=aid, src_in=a)
        else:
            self.do("append", aid=aid, at=t if what == "insert" else None, src_in=a, src_out=b)

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()

    dragMoveEvent = dragEnterEvent  # noqa: N815

    def dropEvent(self, e):  # noqa: N802
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()
        self.add_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def _pool_menu(self, q, pos):
        it = q.itemAt(pos)
        if not it:
            return
        aid = it.data(Qt.ItemDataRole.UserRole)
        m = QMenu(self)
        a = m.addAction("Append to End of Timeline")
        if not os.path.isfile(self.p.s.assets[aid].path):
            m.addAction("Relink Media...", self.relink)
        b = m.addAction("Folosește ca muzică") if self.p.s.assets[aid].has_audio else None
        r = m.exec(q.mapToGlobal(pos))
        if r is a:
            self.do("append", aid=aid)
        elif b and r is b:
            self._music(aid)

    # ---------- livrare ----------
    def _renders(self):
        d = self.p.dir / "renders"
        self.r_list.clear()
        self.r_list.addItems([f.name for f in sorted(d.glob("*.mp4"), key=lambda f: -f.stat().st_mtime) if not f.name.startswith(".")])
        self.r_info.setText(f"{self.p.tl.width}×{self.p.tl.height}, {self.p.tl.fps:g} fps, {timecode(self.p.tl.duration, self.p.tl.fps, 0)}")

    def render_now(self):
        name = self.r_name.text().strip()
        if not self.p or self.rendering:
            return
        if self.swarm.active("render"):
            return self.r_info.setText("Un lot se randează acum din Projects; adaugă și proiectul ăsta acolo.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
            self.r_info.setText("Numele: doar litere, cifre, _ și -.")
            return
        if (self.p.dir / "renders" / f"{name}.mp4").exists() and QMessageBox.question(
                self, "vedit", f"{name}.mp4 există deja. Îl înlocuiesc?") != QMessageBox.StandardButton.Yes:
            return
        self.player.pause()
        self.rendering = True
        self.r_go.setEnabled(False)
        self.r_bar.show()
        self.r_info.setText("Randez…")
        proj, small = self.p.dir.name, self.r_kind.currentData()
        self.render_name = proj

        def work():
            from ..project import Project

            return Project(proj).render(preview=small, name=name)

        def then(r, err):
            self.rendering = False
            self.r_go.setEnabled(True)
            self.r_bar.hide()
            self.r_open.setVisible(err is None)
            if self.p:
                self._renders()
            self.r_info.setText(f"Gata: {r['path']}" if err is None else f"Randarea a eșuat: {err}")

        self.bus.run(work, then)


def make_app(argv=None) -> QApplication:
    QSurfaceFormat.setDefaultFormat(surface_format())     # înainte de QApplication: altfel macOS dă OpenGL 2.1
    app = QApplication.instance() or QApplication(argv or sys.argv)
    locale.setlocale(locale.LC_NUMERIC, "C")       # Qt ia cifrele sistemului (în română cu virgulă), iar filtrele ffmpeg vor punct
    app.setApplicationName("vedit")
    app.setStyle("Fusion")
    theme.load_fonts()
    app.setStyleSheet(theme.QSS)
    return app


def main():
    quiet_windows()
    app = make_app()

    def crash(kind, e, tb):
        text = "".join(traceback.format_exception(kind, e, tb))      # o eroare într-un slot nu închide aplicația
        if sys.stderr:                                                # pe Windows, aplicația împachetată n-are consolă
            sys.stderr.write(text)
        f = Path(os.environ.get("VEDIT_HOME") or Path.home() / "vedit") / "vedit-erori.txt"
        try:
            old = f.read_text(encoding="utf-8")[-200_000:] if f.exists() else ""
            f.write_text(f"{old}{time.strftime('%Y-%m-%d %H:%M:%S')} vedit pe {sys.platform}\n{text}\n", encoding="utf-8")
            w.say(f"Ceva n-a mers: {str(e)[:60] or kind.__name__}. Detaliile sunt în {f}")
        except (OSError, RuntimeError, NameError):
            pass

    sys.excepthook = crash
    w = Main()
    w.showMaximized()
    from . import update

    if update.packaged():
        threading.Timer(30, update.clean, [update.root()]).start()        # după ce s-a închis și cel care a făcut schimbul
        QTimer.singleShot(4000, w.check_update)
        again = QTimer(w, interval=6 * 3600 * 1000)
        again.timeout.connect(w.check_update)
        again.start()
    if err := os.environ.pop("VEDIT_UPDATE_ERROR", ""):
        w.say(err)
    if len(sys.argv) > 1:
        w.open(sys.argv[1])
    else:
        QTimer.singleShot(0, w.choose)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
