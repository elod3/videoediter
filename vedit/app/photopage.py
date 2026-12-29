"""Pagina Photo: poze, cu aceleași noduri și palete ca pagina Color, exportate la rezoluția lor."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget

from .. import photo
from ..timeline import Clip
from .colorpage import ColorPage
from .icons import tool
from .media import Frame
from .viewer import Viewer
from .widgets import head, to_image

SIDE = 1600                                          # latura mare a imaginii de lucru


class PhotoPage(QWidget):
    got = Signal(str, object)                        # (fișierul, imaginea de lucru sau eroarea)

    def __init__(self, win):
        super().__init__()
        self.win, self.pics, self.full, self.wait, self.cid = win, {}, {}, set(), None
        self.pool, self._want = ThreadPoolExecutor(2, "vedit-photo"), None
        self.got.connect(self._got, Qt.ConnectionType.QueuedConnection)
        self.setAcceptDrops(True)
        self.view = Viewer()
        self.empty = QLabel("Trage poze aici sau apasă Add Photos", self.view, objectName="faint", alignment=Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.aspect = QComboBox(objectName="flat", toolTip="Crop: formatul pozei; locul decupajului se mută din paleta Sizing")
        self.aspect.addItems(list(photo.ASPECTS))
        self.aspect.activated.connect(lambda _: self.cid and win.do("photo_change", i=self.cid, aspect=self.aspect.currentText()))
        self.b_was = tool("bypass", "Before / After: poza fără culoare", 17, check=True)
        self.b_was.toggled.connect(self._before)
        self.size = QLabel("", objectName="dim")
        slot = QWidget(objectName="panel")
        lay = QVBoxLayout(slot)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(head("Photo", self.size, self.aspect, self.b_was))
        lay.addWidget(self.view, 1)
        foot = QWidget(objectName="head")
        foot.setFixedHeight(40)
        row = QHBoxLayout(foot)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(8)
        b_add, b_out = QPushButton("Add Photos"), QPushButton("Export...")
        b_add.clicked.connect(lambda: self.add())
        b_out.clicked.connect(lambda: self.export())
        row.addWidget(b_add)
        row.addWidget(tool("trash", "scoate poza din proiect (fișierul rămâne pe disc)", 17, fn=self.remove))
        row.addStretch()
        row.addWidget(b_out)
        lay.addWidget(foot)
        c = self.color = ColorPage(slot, self.thumb)
        c.set_viewer(self.view)
        c.nodes.hint = "Nicio poză aleasă"
        c.commit.connect(lambda graphs: win.do("photo_nodes", graphs=graphs))
        c.goto.connect(self.show_photo)
        c.sized.connect(lambda i, d: win.do("photo_change", i=i, crop=d))
        c.exact_wanted.connect(self._exact)
        self.view.graded.connect(lambda rgb: self.isVisible() and c.feed(rgb), Qt.ConnectionType.QueuedConnection)
        c.mini.hide()
        for d, names in ((c.left, ("Motion Effects", "Color Match")), (c.mid, ("Tracker",))):       # n-au rost pe o poză
            for n in names:
                d.buttons[n].hide()
        out = QVBoxLayout(self)
        out.setContentsMargins(0, 0, 0, 0)
        out.addWidget(c)

    def resizeEvent(self, _):  # noqa: N802
        self.empty.resize(self.view.size())

    # ---------- date ----------
    def photos(self):
        return self.win.p.tl.photos if self.win.p else []

    def one(self, i=None):
        return next((x for x in self.photos() if x.id == (i or self.cid)), None)

    def _read(self, f):
        if f in self.pics or f in self.wait:
            return
        self.wait.add(f)

        def work():
            try:
                x = photo.load(f)
                r = (photo.fit(x if x.dtype == np.uint8 else (x // 257).astype(np.uint8), SIDE), x.shape[1::-1])
            except Exception as e:  # noqa: BLE001 - poza lipsă sau stricată: rămâne neagră, cu motivul în bara de jos
                r = str(e)
            try:
                self.got.emit(f, r)
            except RuntimeError:
                pass

        self.pool.submit(work)

    def _got(self, f, r):
        self.wait.discard(f)
        self.pics[f] = None if isinstance(r, str) else r[0]
        if isinstance(r, str):
            self.win.say(r)
        else:
            self.full[f] = r[1]
        while len(self.pics) > 40:                   # cele mai vechi se recitesc la nevoie
            old = next(k for k in self.pics if k != f)
            self.pics.pop(old)
        self.color.strip.update()
        if (x := self.one()) and x.file == f:
            self.load()

    def thumb(self, i, _t):
        x = self.one(i)
        if not x:
            return None
        pic = self.pics.get(x.file)
        if pic is None:
            x.file in self.pics or self._read(x.file)
            return None
        return QPixmap.fromImage(to_image(np.ascontiguousarray(photo.fit(photo.crop(pic, x), 220))))

    def load(self):
        """Proiectul s-a schimbat sau ai ales altă poză."""
        rows = self.photos()
        if not self.one():
            self.cid = rows[0].id if rows else None
        x, c = self.one(), self.color
        self.empty.setVisible(not rows)
        tl = SimpleNamespace(clips=[Clip(id=p.id, asset=p.id, src_in=0, src_out=1, nodes=p.nodes, crop=p.crop) for p in rows], broll=[])
        c.t = 0.0
        pic = self.pics.get(x.file) if x else None
        if x and x.file not in self.pics:
            self._read(x.file)
        base = np.ascontiguousarray(photo.crop(pic, x)) if pic is not None else np.zeros((2, 2, 3), np.uint8)
        c.base = base
        self.view.set_frame(Frame(0, self.cid, base) if self.cid else None)
        c.load(tl, self.cid)
        c.strip.load(tl, {}, {p.id: Path(p.file).name for p in rows})
        c.mark()
        if x:
            self.aspect.setCurrentText(x.aspect)
            w, h = self.full.get(x.file, (0, 0))
            fh, fw = photo.crop(np.broadcast_to(np.uint8(0), (h, w, 3)), x).shape[:2] if w else (0, 0)
            self.size.setText(f"{Path(x.file).name}   {fw} x {fh}" if w else Path(x.file).name)
            c.info.setText(f"{Path(x.file).name}\noriginal {w} x {h}\nla export {fw} x {fh}")
        else:
            self.size.setText("")
        self._exact()

    def show_photo(self, i):
        self.cid = i
        self.load()

    def _before(self, on):
        self.view.bypass = on
        self.view.badge = "Before" if on else ""
        self.view.update()

    def _exact(self):
        """Ce nu face placa video (noduri de efect) se developează la mărimea de lucru, în fundal."""
        x, off = self.one(), getattr(self.color, "off", [])
        if not x or not off or self.color.base is None or x.file not in self.pics:
            return
        base, nodes, assets, sig = self.color.base, x.nodes, dict(self.win.p.s.assets), (x.id, x.nodes)
        self._want = sig
        self.win.bus.run(lambda: photo.develop(base, nodes, assets), lambda r, err: err is None and self._want is sig and self.view.set_exact((r // 257).astype(np.uint8)))

    # ---------- comenzi ----------
    def add(self, files=None):
        if not self.win.p:
            return
        if files is None:
            files = QFileDialog.getOpenFileNames(self, "Add Photos", str(Path.home()), "Poze (" + " ".join(f"*{e} *{e.upper()}" for e in photo.EXT) + ")")[0]
        files = [str(Path(f).resolve()) for f in files if Path(f).suffix.lower() in photo.EXT]
        if files:
            ids = self.win.do("photo_add", files=files)
            if ids:
                self.show_photo(ids[0])

    def remove(self):
        if self.cid:
            self.win.do("photo_remove", ids=[self.cid])

    def dragEnterEvent(self, e):  # noqa: N802
        if any(Path(u.toLocalFile()).suffix.lower() in photo.EXT for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):  # noqa: N802
        self.add([u.toLocalFile() for u in e.mimeData().urls()])

    def export(self):
        rows = self.photos()
        if not rows:
            return
        some = [x for x in rows if x.id in {*self.color.strip.sel, self.cid}]
        d = QDialog(self)
        d.setWindowTitle("Export Photos")
        f = QFormLayout(d)
        f.setContentsMargins(18, 16, 18, 16)
        f.setVerticalSpacing(10)
        what, kind, side = QComboBox(), QComboBox(), QComboBox()
        what.addItem(Path(some[0].file).name if len(some) == 1 else f"Selected ({len(some)})", some)
        what.addItem(f"All ({len(rows)})", list(rows))
        kind.addItems(list(photo.FORMATS))
        for t, n in (("Full resolution", 0), ("3840 px", 3840), ("2160 px", 2160), ("1080 px", 1080)):
            side.addItem(t, n)
        q = QSpinBox(minimum=40, maximum=100, value=92)
        kind.currentTextChanged.connect(lambda t: q.setEnabled(t == "JPEG"))
        for name, w in (("Photos", what), ("Format", kind), ("Quality", q), ("Long side", side)):
            f.addRow(name, w)
        ok = QPushButton("Export", objectName="primary")
        ok.clicked.connect(d.accept)
        f.addRow("", ok)
        if d.exec():
            to = QFileDialog.getExistingDirectory(self, "Export To", str(Path.home() / "Pictures"))
            if to:
                self.export_to(what.currentData(), Path(to), kind.currentText(), q.value(), side.currentData())

    def export_to(self, rows, folder, fmt="JPEG", quality=92, side=0):
        rows, assets = [x.model_copy(deep=True) for x in rows], dict(self.win.p.s.assets)
        self.win.say(f"Export {len(rows)} poze în {folder}")

        def work():
            bad = []
            for x in rows:
                try:
                    photo.export(x, folder, fmt, quality, side, assets)
                except Exception as e:  # noqa: BLE001 - o poză stricată nu le oprește pe celelalte
                    bad.append(f"{Path(x.file).name}: {e}")
            return bad

        self.win.bus.run(work, lambda bad, err: self.win.say(err or (f"{len(rows) - len(bad)} din {len(rows)} exportate; {bad[0]}" if bad else f"Gata: {len(rows)} poze în {folder}")))

    def close_all(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

