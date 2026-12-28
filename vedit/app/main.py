"""Fereastra principală: paginile Media, Edit, Color, Deliver peste un proiect vedit. `vedit-app [proiect]`."""
from __future__ import annotations

import os
import re
import sys
import threading
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QDrag, QIcon, QImage, QKeySequence, QPainter, QPixmap,
                           QSurfaceFormat)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QSplitter, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from . import edits, theme
from .colorpage import ColorPage, panel
from .icons import icon, pixmap, tool
from .media import Library
from .player import Player
from .source import Bar, Source
from .strip import MiniTimeline
from .timelineview import TimelineView, asset_mime, timecode
from .viewer import Viewer, surface_format
from .widgets import Number, head, to_image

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

    def __init__(self, win, color=False):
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
        lay.addWidget(foot)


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
        pm.fill("#000000" if m.has_video else theme.SOUND)
        p = QPainter(pm)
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


class Inspector(QScrollArea):
    edited = Signal(str, dict)

    def __init__(self):
        super().__init__(widgetResizable=True)
        self.cid = None
        w = QWidget(objectName="panel")
        self.form = QVBoxLayout(w)
        self.form.setContentsMargins(12, 10, 12, 10)
        self.form.setSpacing(8)
        self.name = QLabel("", objectName="title", wordWrap=True)
        self.form.addWidget(self.name)
        self.num = {}
        for title, rows in (("Transform", (("zoom", "Zoom", .1, 8, 1, .004), ("cx", "Position X", 0, 1, .5, .002), ("cy", "Position Y", 0, 1, .5, .002))),
                            ("Speed Change", (("speed", "Speed", .25, 4, 1, .005),)),
                            ("Audio", (("volume_db", "Volume (dB)", -100, 24, 0, .1),))):
            self.form.addSpacing(6)
            self.form.addWidget(QLabel(title, objectName="title"))
            for k, label, lo, hi, d, step in rows:
                n = Number(label, lo, hi, d, step, 2, width=64)
                n.layout().insertStretch(1)
                n.changed.connect(lambda v, done, k=k: done and self._send(k, v))
                self.num[k] = n
                self.form.addWidget(n)
        self.form.addStretch()
        self.setWidget(w)
        self.load(None, {})

    def load(self, c, assets):
        self.cid = c.id if c else None
        for n in self.num.values():
            n.setEnabled(bool(c))
        if not c:
            self.name.setText("Alege un clip de pe Video 1.")
            return
        m = assets.get(c.asset)
        self.name.setText(f"{c.id} · {Path(m.path).name if m else c.asset}")
        for k, v in (("zoom", c.crop.zoom), ("cx", c.crop.cx), ("cy", c.crop.cy), ("speed", c.speed), ("volume_db", c.volume_db)):
            self.num[k].set(v)

    def _send(self, k, v):
        if self.cid:
            self.edited.emit(self.cid, {"crop": {k: v}} if k in ("zoom", "cx", "cy") else {k: v})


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
    PAGES = [("Media", True), ("Photo", False), ("Cut", False), ("Edit", True), ("Fusion", False), ("Color", True), ("Fairlight", False), ("Deliver", True)]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("vedit")
        self.resize(1600, 940)
        self.setMinimumSize(1180, 700)
        self.setAcceptDrops(True)
        self.bus, self.p, self.lib, self.player = Bus(), None, None, None
        self.pics: dict[tuple, QPixmap | None] = {}
        self.cur = None            # clipul de sub playhead
        self.sel = ("", "")
        self.rendering = False
        self._exact_n = 0
        self.ev, self.cv, self.dv = Transport(self), Transport(self, color=True), Transport(self)
        self.views = (self.ev, self.cv, self.dv)
        self._build()
        self._actions()
        self.exact_timer = QTimer(self, singleShot=True, interval=450)
        self.exact_timer.timeout.connect(self._exact)
        self.watch = QTimer(self, interval=1000)
        self.watch.timeout.connect(self._outside)
        self.go("Edit")

    # ---------- construcția ----------
    def _build(self):
        self.pages = QStackedWidget()
        self.pool, self.pool2 = Pool(), Pool()
        for q in (self.pool, self.pool2):
            q.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            q.customContextMenuRequested.connect(lambda pos, q=q: self._pool_menu(q, pos))
            q.itemDoubleClicked.connect(self._to_source)
            q.files.connect(self.add_files)
        self.src = Source()
        self.src.insert.connect(self._from_source)
        self.inspector = Inspector()
        self.inspector.edited.connect(lambda cid, d: self.do("patch", cid=cid, **d))
        self.tv = TimelineView(self.thumb)
        self.tv.seek.connect(lambda t: self.player and self.player.seek(t))
        self.tv.selected.connect(self._select)
        self.tv.edit.connect(lambda what, kw: self.do(what, **kw))
        self.tv.dropped.connect(self._dropped)

        big = dict(size=21, check=True)
        self.b_sel = tool("arrow", "Selection Mode (A)", on=True, lit=theme.RED, **big)
        self.b_blade = tool("blade", "Blade Edit Mode: taie unde dai clic (B)", lit=theme.RED, **big)
        g = QButtonGroup(self)
        g.addButton(self.b_sel)
        g.addButton(self.b_blade)
        self.b_blade.toggled.connect(lambda on: setattr(self.tv, "blade", on))
        self.b_snap = tool("magnet", "Snapping: lipire de tăieturi și de playhead (N)", on=True, **big)
        self.b_snap.toggled.connect(lambda on: setattr(self.tv, "snap", on))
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

        for w in (None, self.b_sel, self.b_blade, line(),
                  tool("insert", "Insert: bucata din Source intră la playhead, pe V1 (F9)", 21, fn=lambda: self.src.send("insert")),
                  tool("tov2", "Place on Top: bucata din Source intră pe V2 (F12)", 21, fn=lambda: self.src.send("place")),
                  tool("overwrite", "Append at End: bucata din Source intră la sfârșit (Shift+F12)", 21, fn=lambda: self.src.send("append")), line(),
                  self.b_snap, line(), tool("zoomfit", "Full Extent Zoom: tot montajul (Shift+Z)", 21, fn=lambda: self.p and self.tv.fit()),
                  tool("minus", "Zoom Out (Ctrl+−)", 14, fn=lambda: self.tv.zoom(1 / 1.4)), self.zoom, tool("plus", "Zoom In (Ctrl+=)", 14, fn=lambda: self.tv.zoom(1.4)), None):
            row.addWidget(w) if w else row.addStretch()
        search = QLineEdit(placeholderText="Search", clearButtonEnabled=True)
        search.setFixedSize(120, 20)
        search.textChanged.connect(self.pool.search)
        self.pool_box = panel(head("Master", search, tool("import", "Import Media (Ctrl+I)", 16, fn=self.import_media)), self.pool)
        self.insp_box = panel(head("Inspector"), self.inspector)
        top = QSplitter()
        top.setHandleWidth(1)
        for w, s in ((self.src, 5), (self.ev, 5), (self.insp_box, 0)):
            top.addWidget(w)
            top.setStretchFactor(top.count() - 1, s)
        top.setSizes([560, 560, 260])
        right = QSplitter(Qt.Orientation.Vertical)
        right.setHandleWidth(1)
        right.addWidget(top)
        right.addWidget(panel(tools, self.tv))
        right.setSizes([470, 470])
        right.setChildrenCollapsible(False)
        edit = QSplitter()
        edit.setHandleWidth(1)
        edit.addWidget(self.pool_box)
        edit.addWidget(right)
        edit.setStretchFactor(1, 1)
        edit.setSizes([350, 1200])

        self.color = ColorPage(self.cv, self.thumb)
        self.color.set_viewer(self.cv.view)
        self.color.commit.connect(self._grade)
        self.color.goto.connect(self._goto_clip)
        self.color.seek.connect(lambda t: self.player and self.player.seek(t))
        self.color.sized.connect(lambda cid, d: self.do("patch", cid=cid, crop=d))
        self.color.exact_wanted.connect(self._exact_soon)
        self.cv.view.graded.connect(self._graded, Qt.ConnectionType.QueuedConnection)
        self.ev.view.want_scopes = self.dv.view.want_scopes = False
        media = panel(head("Master", tool("import", "Import Media (Ctrl+I)", 16, fn=self.import_media)), self.pool2)
        self.widgets = {"Media": media, "Edit": edit, "Color": self.color, "Deliver": self._deliver()}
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
        rl.addWidget(tool("home", "Project Manager (Shift+1)", 18, fn=self.choose))
        row.addWidget(left, 1)
        self.tabs = {}
        grp = QButtonGroup(self)
        for name, ready in self.PAGES:
            b = QToolButton(text=name, checkable=True, objectName="page", enabled=ready)
            b.setIcon(icon(name.lower(), 21))
            b.setIconSize(QSize(21, 21))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setToolTip(name if ready else f"{name}: încă nu există în vedit")
            b.setFixedSize(98, 48)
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
        lay.addWidget(self.pages, 1)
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

        add("Edit", "pool", "Media Pool", self.pool_box)
        add("Color", "gallery", "Gallery", c.gallery_box)
        add("Color", "clips", "Clips", c.strip)
        row.addStretch()
        self.title = QLabel("", objectName="title")
        self.title.setStyleSheet("font-size: 14px;")
        row.addWidget(self.title)
        row.addStretch()
        self.quick = top("export", "Quick Export", lambda: self.go("Deliver"))
        self.quick.setToolTip("pagina Deliver (Shift+8)")
        add("Edit", "media", "Source", self.src)
        add("Edit", "inspector", "Inspector", self.insp_box, False)
        add("Color", "timeline", "Timeline", c.mini)
        add("Color", "nodes", "Nodes", c.nodes_box)
        return w

    def _deliver(self):
        box = QWidget(objectName="panel")
        form = QFormLayout(box)
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(12)
        self.r_name = QLineEdit("final")
        self.r_kind = QComboBox()
        self.r_kind.addItem("Final (rezoluția timeline-ului)", False)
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
        menus = {n: mb.addMenu(n) for n in ("File", "Edit", "Playback", "Color", "Workspace")}

        def add(menu, text, key, fn, pages=None):
            a = QAction(text, self)
            if key:
                a.setShortcuts([QKeySequence(k) for k in (key if isinstance(key, list) else [key])])
            a.triggered.connect(lambda *_: fn() if (not pages or self.page in pages) else None)
            menus[menu].addAction(a)
            return a

        add("File", "Project Manager…", "Shift+1", self.choose)
        add("File", "Import Media…", "Ctrl+I", self.import_media)
        add("File", "Quit", "Ctrl+Q", self.close)
        add("Edit", "Undo", "Ctrl+Z", lambda: self._history("undo"))
        add("Edit", "Redo", ["Ctrl+Shift+Z", "Ctrl+Y"], lambda: self._history("redo"))
        add("Edit", "Selection Mode", "A", lambda: self.b_sel.setChecked(True), ("Edit",))
        add("Edit", "Blade Edit Mode", "B", lambda: self.b_blade.setChecked(True), ("Edit",))
        add("Edit", "Razor", ["Ctrl+B", "Ctrl+\\"], lambda: self.do("split", t=self.player.t), ("Edit",))
        add("Edit", "Ripple Delete", ["Backspace", "Delete"], self._delete, ("Edit", "Color"))
        add("Edit", "Snapping", "N", self.b_snap.toggle, ("Edit",))
        add("Edit", "Zoom In", "Ctrl+=", lambda: self.tv.zoom(1.4))
        add("Edit", "Zoom Out", "Ctrl+-", lambda: self.tv.zoom(1 / 1.4))
        add("Edit", "Zoom to Fit", "Shift+Z", lambda: self.p and self.tv.fit())
        add("Playback", "Play / Stop", "Space", self.toggle_play)
        add("Playback", "Play Reverse", "J", lambda: self._shuttle(-1))
        add("Playback", "Stop", "K", lambda: self.player and self.player.pause())
        add("Playback", "Play Forward", "L", lambda: self._shuttle(1))
        add("Playback", "Previous Frame", "Left", lambda: self.player and self.player.step(-1))
        add("Playback", "Next Frame", "Right", lambda: self.player and self.player.step(1))
        add("Playback", "Previous Clip", "Up", lambda: self.jump(-1))
        add("Playback", "Next Clip", "Down", lambda: self.jump(1))
        add("Playback", "Go to Start", "Home", lambda: self.player and self.player.seek(0))
        add("Playback", "Go to End", "End", lambda: self.player and self.player.seek(1e9))
        add("Edit", "Insert", "F9", lambda: self.src.send("insert"), ("Edit",))
        add("Edit", "Place on Top", "F12", lambda: self.src.send("place"), ("Edit",))
        add("Edit", "Append at End", "Shift+F12", lambda: self.src.send("append"), ("Edit",))
        add("Edit", "Mark In", "I", lambda: self.src.mark("a"), ("Edit",))
        add("Edit", "Mark Out", "O", lambda: self.src.mark("b"), ("Edit",))
        lp = add("Playback", "Loop", "Ctrl+/", lambda: self.set_loop(self.loop.isChecked()))
        lp.setCheckable(True)
        self.loop = lp
        c = ("Color",)
        add("Color", "Add Serial Node", "Alt+S", lambda: self.color.node_action("add", self.color.node or ""), c)
        add("Color", "Enable / Disable Node", "Ctrl+D", lambda: self.color.node_action("toggle", self.color.node or ""), c)
        add("Color", "Bypass All Grades", "Shift+D", self._bypass, c)
        add("Color", "Highlight", "Shift+H", lambda: self._highlight(1), c)
        add("Color", "Highlight Black / White", "Ctrl+Shift+H", lambda: self._highlight(2), c)
        add("Color", "Grab Still", "Ctrl+Alt+G", self.color.grab, c)
        add("Color", "Wipe", "Ctrl+W", self.color.toggle_wipe, c)
        add("Color", "Reset Node", "Shift+Home", lambda: self.color.node_action("reset", self.color.node or ""), c)
        for k, name in (("Shift+2", "Media"), ("Shift+4", "Edit"), ("Shift+6", "Color"), ("Shift+8", "Deliver")):
            add("Workspace", name, k, lambda n=name: self.go(n))

    # ---------- proiectul ----------
    def choose(self):
        st = QSettings("vedit", "app")
        folder = Path(os.environ.get("VEDIT_HOME") or st.value("home") or Path.home() / "vedit")
        d = Start(self, folder)
        if d.exec() and d.name:
            st.setValue("home", str(d.folder))
            os.environ["VEDIT_HOME"] = str(d.folder)
            self.open(d.name)

    def open(self, name: str):
        from ..project import Project

        try:
            p = Project(name)
        except Exception as e:  # noqa: BLE001 - un proiect stricat se raportează, nu închide aplicația
            QMessageBox.warning(self, "vedit", f"Proiectul „{name}” nu s-a deschis:\n{e}")
            return
        self._close_project()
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
        self.title.setText(name)
        self.changed()
        self.player.seek(0)
        self.watch.start()

    def _close_project(self):
        self.watch.stop()
        if self.player:
            self.player.close()
            self.player.deleteLater()
            self.lib.close()
            self.player = self.lib = None

    def closeEvent(self, e):  # noqa: N802
        if self.rendering and QMessageBox.question(self, "vedit", "Un render e în lucru. Închizi oricum?") != QMessageBox.StandardButton.Yes:
            e.ignore()
            return
        self._close_project()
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
            r = getattr(edits, what)(self.p, **kw)
        except Exception as e:  # noqa: BLE001 - montajul a rămas neatins (rollback în edit())
            self.say(str(e))
            return None
        self.stamp = self._mtime()
        self.changed()
        return r

    def changed(self):
        """Montajul s-a schimbat: totul se redesenează din el."""
        p, tl = self.p, self.p.tl
        self.player.refresh_timeline()
        self.player.t = min(self.player.t, max(0, self.player.dur - 1 / tl.fps))
        self.lib.prepare(self.player.tl)
        self.tv.load(self.player.tl, p.s.assets, self.lib)
        sig = [(a, m.path) for a, m in p.s.assets.items()]
        if sig != getattr(self, "_pool_sig", None):
            self._pool_sig = sig
            for q in (self.pool, self.pool2):
                q.fill(p.s.assets, self.thumb)
        self.color.tl = self.player.tl
        for q in self.views:
            q.dur.setText(timecode(self.player.dur, tl.fps, 0))
        self._under(self.player.t, force=True)
        self.color.fill_strip(p.s.assets)
        self.r_mini.load(self.player.tl)
        self._select(*self.sel)
        self.player.request()
        self._renders()
        self._busy()
        self.exact_timer.start()

    def _media_ready(self):
        if self.p:
            self.tv.update()
            self.player.request()
            self.exact_timer.start()
            self._busy()

    def _busy(self):
        n = len(self.lib.pending) if self.lib else 0
        if self.lib and self.lib.failed:
            name, why = next(iter(self.lib.failed.items()))
            self.status.setText(f"{name}: {why}"[:90])
        else:
            self.status.setText(f"Pregătesc media pentru redare: {n} rămase" if n else "")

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
            for q in (self.pool, self.pool2):
                q.fill(self.p.s.assets, self.thumb)
            self.color.fill_strip(self.p.s.assets)

    # ---------- redare ----------
    @property
    def tr(self) -> Transport:
        return {"Color": self.cv, "Deliver": self.dv}.get(self.page, self.ev)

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
        for t in self.views:
            t.play.setChecked(on)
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
        self.tv.set_time(t, self.player.playing)
        for q in (self.color.mini, self.r_mini):
            q.t = t
            q.update()
        self._under(t)
        if not self.player.playing:
            self._exact_n += 1
            self.exact_timer.start()

    def _under(self, t, force=False):
        starts, clips = self.player.starts, self.player.tl.clips
        i = max((k for k, s in enumerate(starts) if s <= t + 1e-6), default=None)
        cid = clips[i].id if i is not None else None
        if cid != self.cur or force:
            self.cur = cid
            self.color.load(self.player.tl, cid)
            self.color.mark()
            self._edit_grade()

    def _edit_grade(self):
        """Viewerul din Edit arată aceeași culoare ca pagina Color."""
        for q in (self.ev, self.dv):
            q.view.set_stages(self.cv.view.stages)

    def _frame(self, f):
        if not self.player:
            return      # un cadru pornit înainte de închiderea proiectului
        if f.clip != self.cur and f.clip is not None and self.player and self.player.playing:
            return      # cadrul de dinaintea tăieturii n-are ce căuta sub culoarea clipului nou
        v = self.tr.view
        cap = next((c.text for c in self.player.tl.captions if c.start <= f.t < c.end), "") if self.page in ("Edit", "Deliver") else ""
        v.caption = cap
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
        """Ce are cadrul curent și nu se poate arăta live."""
        tl, t = self.player.tl, self.player.t
        c = next((c for c in tl.clips if c.id == self.cur), None)
        if not c:
            return ""
        out = list(getattr(self.color, "off", []))
        out += [n for n, on in (("efecte", c.fx or c.fx_chain), ("fundal", c.bg), ("split", c.split), ("animație", c.animate or c.keys or c.anim),
                                ("blur", c.privacy), ("retuș", c.retouch or c.denoise or c.sharpen)) if on]
        if self.page != "Color":
            out += ["subtitrări"] * any(x.start <= t < x.end for x in tl.captions)
            out += ["grafică"] * any(x.start <= t < x.end for x in (*tl.motion, *tl.graphics, *tl.texts))
            out += ["overlay"] * any(o.start <= t < o.start + o.duration for o in tl.overlays)
        return ", ".join(dict.fromkeys(out))

    def _exact(self):
        """La pauză, cadrul trece prin randarea adevărată dacă are ceva ce placa video nu știe."""
        if not self.player or self.player.playing or self.page not in ("Edit", "Color", "Deliver") or self.cv.view.show_key:
            return
        why = self._needs_exact()
        if not why or self.rendering or getattr(self, "_exact_busy", False):
            return
        n, page, t, cid, name = self._exact_n, self.page, self.player.t, self.cur, self.p.dir.name
        dt = t - self.player.starts[next(i for i, c in enumerate(self.player.tl.clips) if c.id == cid)]
        self._exact_busy = True
        self.tr.view.badge = f"Randez cadrul exact ({why})"
        self.tr.view.update()

        def work():
            import cv2

            from ..project import Project

            q = Project(name)        # altă copie a proiectului: firul ăsta nu atinge starea din fereastră
            if page == "Color":
                img = cv2.imdecode(np.frombuffer(q.clip_frame(cid, dt, max_side=1280), np.uint8), cv2.IMREAD_COLOR)
            else:
                path = Path(q.frame_at(t, "app_frame"))
                img = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        def then(img, err):
            self._exact_busy = False
            if not self.player:
                return
            v = {"Edit": self.ev, "Deliver": self.dv}.get(page, self.cv).view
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
        self.page = name
        self.tabs[name].setChecked(True)
        self.pages.setCurrentWidget(self.widgets[name])
        for page, b in self.toggles:
            b.setVisible(page == name)
        if self.player:
            self._exact_n += 1
            self.color._window_overlay()
            self.player.request()
            self.exact_timer.start()

    def _select(self, kind, i):
        self.sel = (kind, i)
        c = next((c for c in self.p.tl.clips if c.id == i), None) if self.p and kind == "clip" else None
        self.inspector.load(c, self.p.s.assets if self.p else {})

    def _delete(self):
        if self.page == "Color":
            self.color.node_action("delete", self.color.node or "")
        elif self.sel[1]:
            kind, i = self.sel
            self.sel = self.tv.sel = ("", "")
            self.do("delete", kind=kind, i=i)

    def _history(self, what):
        if self.p:
            self.sync()
            r = getattr(self.p, what)()
            self.stamp = self._mtime()
            self.changed()
            if r.startswith("nimic"):
                self.say(r)

    def _grade(self, graphs):
        self.do("set_nodes", graphs=graphs)

    def _goto_clip(self, cid):
        i = next((i for i, c in enumerate(self.player.tl.clips) if c.id == cid), None)
        if i is not None:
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
                self._music(aid)
            elif track == "V2":
                self.do("place", aid=aid, at=t, src_in=a, src_out=b)
                t += (m.duration if b is None else b) - (a or 0)
            else:
                cid = self.do("append", aid=aid, at=t, src_in=a, src_out=b)
                if cid:
                    self.tv.sel = ("clip", cid)
                    self._select("clip", cid)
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
        if what == "place":
            self.do("place", aid=aid, at=self.player.t, src_in=a, src_out=b)
        else:
            self.do("append", aid=aid, at=self.player.t if what == "insert" else None, src_in=a, src_out=b)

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
    app.setApplicationName("vedit")
    app.setStyle("Fusion")
    theme.load_fonts()
    app.setStyleSheet(theme.QSS)
    return app


def _quiet_windows():
    """Pe Windows, fiecare ffmpeg pornit dintr-o aplicație cu fereastră ar deschide o consolă neagră."""
    if sys.platform != "win32":
        return
    import subprocess

    base = subprocess.Popen.__init__

    def init(self, *a, **k):
        k["creationflags"] = k.get("creationflags", 0) | 0x08000000      # CREATE_NO_WINDOW
        base(self, *a, **k)

    subprocess.Popen.__init__ = init


def main():
    _quiet_windows()
    app = make_app()

    def crash(kind, e, tb):
        traceback.print_exception(kind, e, tb)     # o eroare într-un slot nu închide aplicația

    sys.excepthook = crash
    w = Main()
    w.show()
    if len(sys.argv) > 1:
        w.open(sys.argv[1])
    else:
        QTimer.singleShot(0, w.choose)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
