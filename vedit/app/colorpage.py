"""Pagina Color: gallery, viewer, noduri, banda de clipuri, mini-timeline, iar jos bara de palete, ca în Resolve."""
from __future__ import annotations

import copy
import time

import numpy as np
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QSplitter,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import grade
from . import nodesview as nv
from . import theme as T
from .icons import icon, tool
from .keyframes import Keyframes
from .palettes import Curves, Key, Mixer, Primaries, Qualifier, Sizing, Window, button
from .palettes2 import HDR, TRACKS, Blur, Motion, Slice, Tracker, Warper
from .strip import ClipStrip, MiniTimeline
from .widgets import Scope, head, histogram, to_image

__all__ = ["ColorPage", "button", "panel"]


def panel(*items, margins=(0, 0, 0, 0), name="panel"):
    w = QWidget(objectName=name)
    lay = QVBoxLayout(w)
    lay.setContentsMargins(*margins)
    lay.setSpacing(0)
    for i in items:
        lay.addWidget(i, 0 if i.objectName() == "head" else 1)
    return w


class PalButton(QToolButton):
    """Iconița unei palete; punctul roșu spune că nodul curent o folosește."""

    def __init__(self, ic, name, ready=True):
        super().__init__(objectName="pal", checkable=True, enabled=ready)
        self.setIcon(icon(ic, 24))
        self.setIconSize(QSize(24, 24))
        self.setFixedSize(60, 35)
        self.setToolTip(name if ready else f"{name}: încă nu există în vedit")
        self.dot = False

    def paintEvent(self, e):  # noqa: N802
        super().paintEvent(e)
        if self.dot:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T.RED))
            p.drawEllipse(41, 4, 4, 4)


class Dock(QWidget):
    """O zonă de palete: bara de iconițe sus, titlul paletei curente, paleta."""

    def __init__(self, spec):
        super().__init__(objectName="panel")
        self.bar = QWidget(objectName="palettes")
        self.bar.setFixedHeight(37)
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.head = QWidget(objectName="head")
        self.head.setFixedHeight(25)
        hl = QHBoxLayout(self.head)
        hl.setContentsMargins(10, 0, 8, 0)
        hl.setSpacing(8)
        self.title = QLabel("", objectName="title")
        hl.addWidget(self.title)
        hl.addStretch()
        self.stack, self.buttons, grp, self.pal = QStackedWidget(), {}, QButtonGroup(self), []
        for ic, name, w in spec:
            b = PalButton(ic, name, w is not None)
            row.addWidget(b)
            grp.addButton(b)
            self.buttons[name] = b
            if w is None:
                continue
            self.stack.addWidget(w)
            self.pal.append((b, w))
            for t in w.tools:
                hl.addWidget(t)
            b.toggled.connect(lambda on, w=w: on and self._show(w))
            if hasattr(w, "renamed"):
                w.renamed = lambda w=w: self.title.setText(w.title)
        row.addStretch()
        hl.addWidget(tool("resetall", "resetează paleta", 20, fn=lambda: self.stack.currentWidget().reset()))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for x in (self.bar, self.head, self.stack):
            lay.addWidget(x, int(x is self.stack))
        self.pal[0][0].setChecked(True)

    def _show(self, w):
        self.stack.setCurrentWidget(w)
        self.title.setText(w.title)
        for _, q in self.pal:
            for t in q.tools:
                t.setVisible(q is w)

    def dots(self, p):
        for b, w in self.pal:
            if b.dot != (d := bool(w.used(p))):
                b.dot = d
                b.update()


class ColorPage(QWidget):
    commit = Signal(dict)                  # {clip: graf}
    goto = Signal(str)
    exact_wanted = Signal()
    seek = Signal(float)
    tracking = Signal(str)                 # Tracker: "fwd", "back", "both", "stop"
    seek_src = Signal(float)               # timp din sursa clipului
    sized = Signal(str, dict)              # încadrarea clipului (paleta Sizing)

    def __init__(self, viewer_slot: QWidget, thumbs):
        super().__init__()
        self.thumbs = thumbs
        self.viewer = None
        self.cid, self.g, self.node, self.base, self.last = None, None, None, None, None
        self.clipboard, self.stills = None, []
        self.tl = None
        self._hist_t, self._shown_at = 0, 0.0
        self.layers: list = []                             # [(id, graful, timpul lui)]: clipul de pe V1 și Adjustment Clip-urile de peste el
        self._others: list = []
        self.times: list = []
        self.t, self.playing, self.chains, self.moving, self._baked = 0.0, False, [], False, []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.want = ""
        self.gallery = QListWidget(viewMode=QListWidget.ViewMode.IconMode, iconSize=QSize(112, 84), spacing=5,
                                   resizeMode=QListWidget.ResizeMode.Adjust, movement=QListWidget.Movement.Static)
        self.gallery.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.gallery.customContextMenuRequested.connect(self._gallery_menu)
        self.gallery.itemDoubleClicked.connect(lambda it: self._apply_still(self.gallery.row(it)))
        self.gallery.setToolTip("dublu-clic: aplică gradingul · clic dreapta: compară, șterge")
        self.empty = QLabel("No stills created", self.gallery, objectName="faint", alignment=Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        size = QComboBox(objectName="flat")
        for t, w in (("Small", 72), ("Medium", 112), ("Large", 176)):
            size.addItem(t, w)
        size.setCurrentIndex(1)
        size.currentIndexChanged.connect(lambda _: self.gallery.setIconSize(QSize(size.currentData(), size.currentData() * 3 // 4)))
        self.gallery_box = panel(head("Stills", size, tool("import", "Grab Still: salvează cadrul și gradingul (Ctrl+Alt+G)", 16, fn=self.grab)), self.gallery)
        self.nodes = nv.NodeView()
        self.nodes.selected.connect(self.select_node)
        self.nodes.action.connect(self.node_action)
        self.nodes.wired.connect(lambda: (self.reload(), self.save()))
        arrow = tool("arrow", "Selection: alege noduri", 15, check=True, on=True)
        hand = tool("hand", "Pan: mută graful (sau trage de fundal)", 16, check=True)
        hand.toggled.connect(lambda on: setattr(self.nodes, "hand", on))
        grp = QButtonGroup(self)
        grp.addButton(arrow)
        grp.addButton(hand)
        self.nodes_box = panel(head("Clip", arrow, hand, tool("addnode", "Add Serial Node (Alt+S)", 17, fn=lambda: self.node_action("add", self.node or "")),
                                    tool("trash", "Delete Node (Delete)", 16, fn=lambda: self.node_action("delete", self.node or ""))), self.nodes)
        self.top = QSplitter()
        self.top.setHandleWidth(1)
        for w, s in ((self.gallery_box, 6), (viewer_slot, 7), (self.nodes_box, 6)):
            self.top.addWidget(w)
            self.top.setStretchFactor(self.top.count() - 1, s)
        self.top.setSizes([614, 690, 614])
        self.strip = ClipStrip(thumbs)
        self.strip.goto.connect(self.goto)
        self.strip.menu.connect(self._strip_menu)
        self.mini = MiniTimeline()
        self.mini.seek.connect(self.seek)

        self.prim, self.mixer, self.curves, self.qual, self.win = Primaries(), Mixer(), Curves(), Qualifier(), Window()
        self.key, self.sizing = Key(), Sizing()
        self.hdr, self.slice, self.warper, self.blur, self.motion, self.tracker = HDR(), Slice(), Warper(), Blur(), Motion(), Tracker()
        self.all = (self.prim, self.mixer, self.curves, self.qual, self.win, self.key, self.sizing, self.hdr, self.slice, self.warper, self.blur, self.motion, self.tracker)
        for w in self.all:
            w.edited.connect(self.change)
        self.prim.auto.connect(self._auto)
        self.prim.pick.connect(self._picking)
        self.qual.pick.connect(lambda on: self._picking("key" if on else ""))
        self.warper.pick.connect(lambda on: self._picking("warp" if on else ""))
        self.tracker.track.connect(self.tracking)
        self.tracker.clear.connect(self._untrack)
        self.tracker.seek.connect(self.seek_src)
        self.sizing.sized.connect(lambda d: self.cid and self.sized.emit(self.cid, d))
        self.left = Dock([("raw", "Camera Raw", None), ("match", "Color Match", None), ("wheels", "Primaries", self.prim), ("hdr", "HDR Wheels", self.hdr),
                          ("mixer", "RGB Mixer", self.mixer), ("motion", "Motion Effects", self.motion)])
        self.mid = Dock([("curves", "Curves", self.curves), ("slice", "ColorSlice", self.slice), ("warper", "Color Warper", self.warper), ("picker", "Qualifier", self.qual),
                         ("window", "Window", self.win), ("tracker", "Tracker", self.tracker), ("blur", "Blur", self.blur), ("key", "Key", self.key),
                         ("sizing", "Sizing", self.sizing), ("3d", "3D", None)])
        self.tabs, self.stack = self.mid.buttons, self.mid.stack
        self.stack.currentChanged.connect(self._window_overlay)
        self.scope = Scope()
        kinds = QComboBox(objectName="flat")
        kinds.addItems(Scope.KINDS)
        kinds.currentTextChanged.connect(self._scope_kind)
        self.info = QLabel("", objectName="dim", alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, wordWrap=True, margin=12)
        right, bar = QWidget(objectName="panel"), QWidget(objectName="palettes")
        bar.setFixedHeight(37)
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addStretch()
        self.rstack, rgrp = QStackedWidget(), QButtonGroup(self)
        self.rstack.addWidget(panel(head("Scopes", kinds), self.scope))
        self.rstack.addWidget(panel(head("Info"), self.info))
        self.keys = Keyframes(color=True)
        self.rstack.addWidget(self.keys)
        for ic, name, k in (("keyframes", "Keyframes", 2), ("scopes", "Scopes", 0), ("info", "Info", 1)):
            b = PalButton(ic, name, k is not None)
            rgrp.addButton(b)
            row.addWidget(b)
            if k is not None:
                b.toggled.connect(lambda on, k=k: on and self.rstack.setCurrentIndex(k))
                b.setChecked(k == 0)
        col = QVBoxLayout(right)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(bar)
        col.addWidget(self.rstack, 1)
        low = QSplitter()
        low.setHandleWidth(1)
        for w, s in ((self.left, 12), (self.mid, 12), (right, 8)):
            low.addWidget(w)
            low.setStretchFactor(low.count() - 1, s)
        self.mid.setMinimumWidth(480)
        right.setMinimumWidth(260)
        low.setSizes([720, 720, 480])
        self.low = low
        split = QSplitter(Qt.Orientation.Vertical)
        split.setHandleWidth(1)
        upper = QWidget()
        ul = QVBoxLayout(upper)
        ul.setContentsMargins(0, 0, 0, 0)
        ul.setSpacing(1)
        ul.addWidget(self.top, 1)
        ul.addWidget(self.strip)
        ul.addWidget(self.mini)
        split.addWidget(upper)
        split.addWidget(low)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        self.split = split
        split.setChildrenCollapsible(False)
        lay.addWidget(split)
        self.pics_soon = QTimer(self, singleShot=True, interval=90)
        self.pics_soon.timeout.connect(self._node_pics)
        self.fine = QTimer(self, singleShot=True, interval=160)
        self.fine.timeout.connect(lambda: self.push(65))
        self.soon = QTimer(self, singleShot=True, interval=16)
        self.soon.timeout.connect(lambda: self.push(33))

    # ---------- clipul curent ----------
    def load(self, tl, cid):
        """Montajul s-a schimbat (sau playhead-ul a trecut pe alt clip)."""
        self.tl = tl
        c = next((c for c in [*tl.clips, *tl.broll] if c.id == cid), None)
        g = nv.graph_of(c) if c else None
        if cid != self.cid or g != self.g or [(i, h) for i, h, _ in self.layers if i != cid] != self._others:
            keep = self.node if cid == self.cid else None
            self.cid, self.g = cid, g
            self._others = [(i, h) for i, h, _ in self.layers if i != cid]
            ids = nv.chain(g) if g else []
            self.node = keep if keep in ids else next((i for i in ids[::-1] if nv.get(g, i)["type"] == "grade"), None)
            self.reload()

    def params(self) -> dict:
        n = nv.get(self.g, self.node) if self.g and self.node else None
        return n["params"] if n and n["type"] == "grade" else {}

    def anim(self) -> dict:
        n = nv.get(self.g, self.node) if self.g and self.node else None
        return n["anim"] if n and n["type"] == "grade" else {}

    def now(self) -> dict:
        """Parametrii nodului la playhead; keyframe-urile lor, în `_anim`."""
        p, a = self.params(), self.anim()
        return {**grade.at({**p, "_anim": a}, self.t), "_anim": a} if a else p

    def reload(self):
        p = self.now()
        ok = bool(self.g and self.node and nv.get(self.g, self.node)["type"] == "grade")
        for w in self.all:
            w.setEnabled(ok or w is self.sizing)
        self._load_palettes(p)
        self.nodes.load(self.g, self.node)
        self._window_overlay()
        self.push(65)

    def _load_palettes(self, p):
        for w in self.all:
            w.load(p)
        for d in (self.left, self.mid):
            d.dots(p)
        self.pics_soon.isActive() or self.pics_soon.start()

    def select_node(self, i):
        self.node = i
        self.reload()

    def change(self, d: dict, done: bool):
        if not self.g or not self.node:
            return
        p = self.params()
        if "w_shape" in d and d["w_shape"] != "none":
            self.tabs["Window"].setChecked(True)
        a = self.anim()
        for k, v in d.items():
            if a.get(k):                                  # are keyframe-uri: valoarea se scrie la playhead
                r = next((r for r in a[k] if abs(r["t"] - self.t) < .02), None)
                if r:
                    r["v"] = v
                else:
                    a[k] = sorted([*a[k], {"t": round(self.t, 3), "v": v, "ease": "smooth"}], key=lambda r: r["t"])
            elif v == grade.PARAMS[k]["def"]:
                p.pop(k, None)
            else:
                p[k] = v
        self._load_palettes(self.now())
        self._window_overlay()
        self.nodes.update()
        (self.fine if done else self.soon).start()
        if done:
            self.save()

    def save(self):
        self.commit.emit({self.cid: None if nv.is_empty(self.g) else copy.deepcopy(self.g)})

    def push(self, n: int):
        """Coace LUT-urile și le dă plăcii video: 33³ cât tragi, 65³ (ca la export) când te oprești."""
        if self.viewer is None:
            return
        if not self.g:
            self.chains, self.moving = [], False
            self.viewer.set_stages([])
            return
        stages, off, self.times = [], [], []
        for i, g, _ in self.layers or [(self.cid, self.g, 0)]:
            rows, owner, no = nv.live_stages(self.g if i == self.cid else g)
            if i == self.cid:
                self.viewer.key_stage = next((k + len(stages) for k, o in enumerate(owner) if self.node in o), -1)
            stages, off = stages + rows, off + no
            self.times += [i] * len(rows)
        self.chains, self.moving = stages, any(grade.animated(p) for s in stages for p in s)
        self._bake(n)
        self.off = off
        if n > 33:
            self.exact_wanted.emit()

    def _bake(self, n: int):
        """LUT-urile treptelor la momentul de acum; se coace din nou doar ce s-a schimbat."""
        old, out = self._baked, []
        at = {i: t for i, _, t in self.layers} | {self.cid: self.t}
        for k, s in enumerate(self.chains):
            now = [grade.at(p, at[self.times[k]]) for p in s]
            sig = [{q: v for q, v in p.items() if not q.startswith(("w_", "bl_", "br_", "bs_", "n_"))} for p in now]
            had = old[k] if k < len(old) else None
            lut = had[2] if had and had[0] == sig and had[1] >= n else grade.bake(now, n)
            out.append((sig, lut.shape[0], lut, now[-1]))
        self._baked = out
        self.viewer.set_stages([(lut, p) for _, _, lut, p in out])

    def tick(self, t: float, playing: bool, layers: list | None = None):
        """Playhead-ul s-a mutat (`t` = timpul din sursă): culoarea cu keyframe-uri se schimbă odată cu el."""
        if abs(t - self.t) < 1e-4:
            return False
        self.t, self.playing, self.layers = t, playing, layers or self.layers
        if self.isVisible():
            self.tracker.graph.t = t
            self.tracker.graph.update()
        if not self.moving:
            return False
        self._bake(33)
        if not playing:
            self.fine.start()
        if self.isVisible():
            if not playing or time.monotonic() - self._shown_at > .2:      # cifrele, de câteva ori pe secundă, nu la fiecare cadru
                self._load_palettes(self.now())
                self._shown_at = time.monotonic()
            self._window_overlay()
        return True

    def tracked(self, node: str, anim: dict):
        """Rezultatul urmăririi, ca keyframe-uri pe fereastra nodului."""
        n = nv.get(self.g, node) if self.g else None
        if n:
            n["anim"].update(anim)
            self.reload()
            self.save()

    def _untrack(self):
        a, p, now = self.anim(), self.params(), self.now()
        for k in ("w_h", *(k for _, k, _ in TRACKS.values())):
            if a.pop(k, None):
                p[k] = now[k]
        self.reload()
        self.save()

    # ---------- noduri ----------
    def node_action(self, what, i):
        if not self.g:
            return
        n = nv.get(self.g, i) if i else None
        if what == "add":
            self.node = nv.insert_after(self.g, i or None)
        elif what.startswith("fx:"):
            nv.insert_after(self.g, i or None, what[3:])
        elif what == "delete" and n:
            if len(nv.chain(self.g)) == 1:
                n["type"], n["params"] = "grade", {}
            else:
                nv.remove(self.g, i)
                self.node = (nv.chain(self.g) or [None])[-1]
        elif what == "toggle" and n and n["type"] == "grade":
            if grade.val(n["params"], "on"):
                n["params"]["on"] = 0
            else:
                n["params"].pop("on", None)
        elif what == "reset" and n:
            n["params"], n["anim"] = {}, {}
        elif what == "copy" and n and n["type"] == "grade":
            self.clipboard = copy.deepcopy(n["params"])
            return
        elif what == "paste" and n and n["type"] == "grade" and self.clipboard is not None:
            n["params"] = copy.deepcopy(self.clipboard)
        else:
            return
        self.reload()
        self.save()

    def _auto(self):
        if self.base is not None and self.g:
            self.change(grade.auto_balance(self.base[::4, ::4]), True)

    # ---------- viewer ----------
    def set_viewer(self, v):
        self.viewer = v
        v.window_edited.connect(lambda d, done: self.change(d, done))
        v.picked.connect(self._picked)

    def _window_overlay(self, *_):
        if self.viewer:
            self.viewer.window_params = dict(self.now()) if self.stack.currentWidget() in (self.win, self.tracker) and self.isVisible() else None
            self.viewer.update()

    def _picking(self, what):
        """Ce pipetă e pornită: "key", "wb", "lift" (negru), "gain" (alb) sau niciuna."""
        self.want = what
        on = bool(what)
        if self.viewer:
            self.viewer.picking = on
            self.viewer.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor)

    def _picked(self, x, y):
        """Pipeta: culoarea din jurul punctului, așa cum INTRĂ în nodul curent."""
        if self.base is None or not self.g:
            return
        H, W = self.base.shape[:2]
        cx, cy = int(x * (W - 1)), int(y * (H - 1))
        patch = self.base[max(0, cy - 4):cy + 5, max(0, cx - 4):cx + 5].reshape(-1, 3).astype(np.float32) / 255
        for i in nv.chain(self.g):
            q = nv.get(self.g, i)
            if i == self.node:
                break
            if q["type"] == "grade" and not grade.keyed(q["params"]) and not grade.neutral(q["params"]):
                patch = np.clip(grade.apply(patch, q["params"]), 0, 1)
        if self.want in ("wb", "lift", "gain"):
            c = patch.mean(0)
            d = grade.white_balance(c) if self.want == "wb" else grade.point(c, self.want == "gain")
            self.prim.picked()
            self.change(d, True)
            return
        if self.want == "warp":
            self.warper.eye.setChecked(False)
            self.warper.add(patch.mean(0))
            return
        h, s, _ = grade._hsv(patch)
        yy = patch @ grade.LUMA
        a = np.angle(np.exp(2j * np.pi * h).mean()) / (2 * np.pi) % 1
        r = lambda v: round(float(min(max(v, 0), 1)), 3)  # noqa: E731
        self.qual.eye.setChecked(False)
        self.change({"q_on": 1, "q_hc": r(a), "q_hw": 0.1, "q_hs": 0.05, "q_sl": r(s.mean() - .2), "q_sh": r(s.mean() + .25),
                     "q_ss": 0.08, "q_ll": r(yy.mean() - .25), "q_lh": r(yy.mean() + .25), "q_ls": 0.1}, True)

    def _scope_kind(self, k):
        self.scope.kind, self.scope.pic = k, None
        self.scope.update()

    def feed(self, rgb):
        """Imaginea finală din viewer → scopes, histograma de sub curbe, miniatura nodurilor."""
        self.last = rgb
        self.scope.feed(rgb)
        self.warper.feed(rgb)
        self._hist_t = (self._hist_t + 1) % 4
        if self._hist_t == 0 or self.curves.curve.hist is None:
            self.curves.curve.hist = histogram(rgb)
            self.curves.curve.update()
        if self.cid and self.nodes.pics.get("base") is not self.base:
            self.pics_soon.isActive() or self.pics_soon.start()

    def _node_pics(self):
        """Miniatura fiecărui nod: imaginea de după el; la un nod cu cheie se vede doar zona aleasă, pe gri."""
        if self.base is None or not self.g:
            return
        k = max(1, max(self.base.shape[:2]) // 120)
        x, pics = self.base[k // 2::k, k // 2::k].astype(np.float32) / 255, {"base": self.base}
        for i in nv.chain(self.g):
            n = nv.get(self.g, i)
            p = {**grade.at({**n["params"], "_anim": n["anim"]}, self.t)} if n["anim"] else n["params"]
            out = x
            if n["type"] == "grade" and grade.val(p, "on"):
                y = x if grade.neutral(p) else np.clip(grade.apply(x, p), 0, 1)
                if grade.keyed(p):
                    m = grade.window(x.shape[1], x.shape[0], p) * grade.qualify(x, p)
                    m = ((1 - m if grade.val(p, "inv") else m) * float(grade.val(p, "key")))[..., None]
                    x = x + (y - x) * m
                    out = x * m + .5 * (1 - m)
                else:
                    x = out = y
            pics[i] = to_image((np.clip(out, 0, 1) * 255).astype(np.uint8))
        self.nodes.pics = pics
        self.nodes.update()

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        if e.oldSize().height() != self.height():         # pe ecrane mici paletele cedează loc viewerului
            low = min(max(int(self.height() * .36), 262), 420)
            self.split.setSizes([self.height() - low, low])
        QTimer.singleShot(0, lambda: self.empty.setGeometry(self.gallery.rect()))

    # ---------- gallery ----------
    def grab(self):
        if self.last is None or not self.g:
            return
        self.stills.append((self.last.copy(), copy.deepcopy(self.g)))
        it = QListWidgetItem(QIcon(QPixmap.fromImage(to_image(self.last))), f"1.{len(self.stills)}.1")
        it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gallery.addItem(it)
        self.empty.hide()

    def _apply_still(self, k):
        if not self.cid:
            return
        self.g = copy.deepcopy(self.stills[k][1])
        self.node = next((i for i in nv.chain(self.g)[::-1]), None)
        self.reload()
        self.save()

    def _gallery_menu(self, pos):
        it = self.gallery.itemAt(pos)
        if not it:
            return
        k, m = self.gallery.row(it), QMenu(self)
        acts = {m.addAction(t): t for t in ("Apply Grade", "Wipe", "Delete Still")}
        what = acts.get(m.exec(self.gallery.mapToGlobal(pos)))
        if what == "Apply Grade":
            self._apply_still(k)
        elif what == "Wipe":
            self.toggle_wipe(k)
        elif what:
            self.stills.pop(k)
            self.gallery.takeItem(k)
            self.empty.setVisible(not self.stills)

    def toggle_wipe(self, k=None):
        if self.viewer:
            k = len(self.stills) - 1 if k is None else k
            self.viewer.wipe = self.stills[k][0] if self.viewer.wipe is None and self.stills else None
            self.viewer.update()

    # ---------- banda de clipuri ----------
    def fill_strip(self, assets):
        if self.tl:
            self.strip.load(self.tl, assets)
            self.mini.load(self.tl)
        self.mark()

    def mark(self):
        self.strip.mark(self.cid)
        self.mini.cid = self.cid
        self.mini.update()
        c = next((c for c in self.tl.clips if c.id == self.cid), None) if self.tl else None
        self.sizing.show_clip(c)
        m = self.strip.assets.get(c.asset) if c else None
        if self.tl and not c and self.cid:
            self.info.setText(f"Adjustment Clip\nnoduri: {len(nv.chain(self.g)) if self.g else 0}")
            return
        self.info.setText("" if not m else "\n".join((m.path.replace("\\", "/").rsplit("/", 1)[-1], f"{m.width} x {m.height}", f"{m.fps:g} fps",
                          f"{m.duration:.2f} s", "HDR, adus în SDR" if m.hdr else "SDR", f"noduri: {len(nv.chain(self.g)) if self.g else 0}")))

    def _strip_menu(self, other, pos):
        if not self.g:
            return
        ids = self.strip.sel
        m = QMenu(self)
        a = m.addAction("Apply Grade (de la clipul de aici la cel curent)")
        b = m.addAction("Copiază gradingul curent pe clipurile selectate")
        c = m.addAction("Copiază gradingul curent pe toate clipurile")
        d = m.addAction("Reset All Grades and Nodes")
        r = m.exec(pos)
        mine = None if nv.is_empty(self.g) else self.g
        if r is a:
            src = next(x for x in self.tl.clips if x.id == other)
            self.commit.emit({self.cid: src.nodes.model_dump() if src.nodes else None})
        elif r is b:
            self.commit.emit({i: mine for i in {*ids, other} - {self.cid}})
        elif r is c:
            self.commit.emit({x.id: mine for x in self.tl.clips if x.id != self.cid})
        elif r is d:
            self.commit.emit({other: None})
