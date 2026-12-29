"""Panoul Projects: toate proiectele din folder, la un clic distanță, și lucruri făcute la mai multe deodată.

Un clic pe un proiect îl deschide. Bifele aleg lotul: pentru el se cere ceva agentului (câte un agent pe proiect, câțiva
în paralel), se copiază un aspect din proiectul deschis, se înlocuiește un text sau se randează (câte unul pe rând)."""
from __future__ import annotations

import copy
import os
import re
import shutil
import threading
import unicodedata
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton,
                               QSizePolicy, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from . import auto, edits, link
from . import theme as T
from .icons import tool
from .widgets import head

NAME, ROW = Qt.ItemDataRole.UserRole, 54
NEED = {"agent": 900, "auto": 1500, "render": 1800}         # MB liberi ceruți înainte de a porni încă unul, dacă mai merge ceva


def free_mb() -> float:
    """Memoria liberă, unde se poate citi simplu; altfel nu limitează nimic."""
    try:
        with open("/proc/meminfo") as f:
            return int(re.search(r"MemAvailable:\s+(\d+)", f.read()).group(1)) / 1024
    except (OSError, AttributeError):
        return float("inf")


def slug(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_-]+", "-", s).strip("-_")[:56] or "clip"


def project_for(path: str) -> str:
    """Un proiect nou cu fișierul întreg pe V1, în formatul lui (cel mult 1080 pe latura mică). Întoarce numele."""
    from ..probe import probe
    from ..project import Project, home

    m = probe(os.path.abspath(path))                      # întâi se verifică fișierul: unul stricat nu lasă un proiect gol
    if not m.has_video:
        raise ValueError(f"{Path(path).name} nu are imagine")
    base = name = slug(Path(path).stem)
    n = 2
    while (home() / name).exists():
        name, n = f"{base}-{n}", n + 1
    p = Project(name)
    p.add_asset(path)
    k = min(1.0, 1080 / max(min(m.width, m.height), 1))
    edits.settings(p, width=round(m.width * k / 2) * 2, height=round(m.height * k / 2) * 2, fps=float(m.fps or 30))
    edits.append(p, next(iter(p.s.assets)))
    return name


def deliver(name: str) -> str:
    """Randează proiectul și pune rezultatul, cu numele proiectului, în folderul comun Renders."""
    from ..project import Project, home

    f = Path(Project(name).render(preview=False, name=name)["path"])
    out = home() / "Renders" / f.name
    out.parent.mkdir(exist_ok=True)
    tmp = out.with_name(f".{f.name}")
    tmp.unlink(missing_ok=True)
    try:
        os.link(f, tmp)                                   # același fișier, fără să ocupe locul de două ori
    except OSError:
        shutil.copy2(f, tmp)
    tmp.replace(out)
    return str(out)


class Row(QStyledItemDelegate):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, *_):  # noqa: N802
        return QSize(120, ROW)

    def paint(self, p, o, i):
        s, r, name = self.panel, QRectF(o.rect), i.data(NAME)
        here = s.win.p is not None and s.win.p.dir.name == name
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if here or o.state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(r, QColor("#3a3a42" if here else "#303036"))
        box = QRectF(r.left() + 10, r.center().y() - 6, 12, 12)
        on = name in s.picked
        p.setPen(QPen(QColor(T.RED if on else "#6a6a71"), 1))
        p.setBrush(QColor(T.RED if on else T.FIELD))
        p.drawRoundedRect(box, 2, 2)
        if on:
            p.setPen(QPen(QColor("#ffffff"), 1.6))
            p.drawPolyline([box.topLeft() + d for d in map(_pt, ((3, 6.2), (5.2, 8.6), (9.4, 3.6)))])
        pic = QRectF(r.left() + 32, r.top() + 5, 60, ROW - 10)
        p.fillRect(pic, QColor("#000000"))
        if pm := s.pics.get(name):
            k = min(pic.width() / pm.width(), pic.height() / pm.height())
            w, h = pm.width() * k, pm.height() * k
            p.drawPixmap(QRectF(pic.center().x() - w / 2, pic.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
        text, col = s.state(name)
        x, w = pic.right() + 10, r.right() - pic.right() - 18
        fm = p.fontMetrics()
        p.setPen(QColor("#ffffff" if here else T.TEXT))
        p.drawText(QRectF(x, r.top() + 9, w, 17), Qt.AlignmentFlag.AlignVCenter, fm.elidedText(name, Qt.TextElideMode.ElideMiddle, int(w)))
        p.setPen(QColor(col))
        p.drawText(QRectF(x, r.top() + 27, w, 17), Qt.AlignmentFlag.AlignVCenter, fm.elidedText(text, Qt.TextElideMode.ElideRight, int(w)))
        p.restore()


def _pt(q):
    from PySide6.QtCore import QPointF

    return QPointF(*q)


class Swarm(QWidget):
    poster = Signal(str, object)
    step_now = Signal(str, str)

    def __init__(self, win):
        super().__init__(objectName="panel")
        self.win = win
        self.picked: set[str] = set()
        self.jobs: dict[str, dict] = {}                   # proiect -> ultima treabă: {"kind", "state", "text", "ask"}
        self.pics: dict[str, QPixmap] = {}
        self.undo: dict[str, object] = {}                 # montajele dinaintea ultimei operații pe lot
        self.last, self._stamps, self._shots = None, {}, {}
        self._posting = False
        self.quit = False
        self.done, self.undone = [], []                   # ce s-a făcut prin Link: {"me", "before", "after", "rest": {proiect: (înainte, după)}}
        self._line, self._busy_link = [], False
        self.setMinimumWidth(270)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.b_add = tool("plus", "New Project, sau câte un proiect pentru fiecare fișier ales", 16, fn=self._add_menu)
        self.b_link = QToolButton(text="Link", objectName="chip", checkable=True)
        self.b_link.setToolTip("Ce schimbi în timeline-ul deschis se schimbă și în proiectele bifate, pe același loc: primul clip la toate, ultimul la toate")
        self.b_link.toggled.connect(self._draw)
        lay.addWidget(head("Projects", self.b_link, self.b_add, h=30))
        top = QWidget(objectName="panel")
        row = QHBoxLayout(top)
        row.setContentsMargins(10, 8, 10, 6)
        self.find = QLineEdit(placeholderText="Search", clearButtonEnabled=True)
        self.find.textChanged.connect(self._filter)
        self.b_all = QToolButton(text="Select All", objectName="chip")
        self.b_all.clicked.connect(self._all)
        row.addWidget(self.find, 1)
        row.addWidget(self.b_all)
        lay.addWidget(top)
        self.list = QListWidget(mouseTracking=True, uniformItemSizes=True)
        self.list.setItemDelegate(Row(self))
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(self.list, 1)
        foot = QWidget(objectName="rowlow")
        f = QVBoxLayout(foot)
        f.setContentsMargins(10, 10, 10, 10)
        f.setSpacing(6)
        self.box = QPlainTextEdit(tabChangesFocus=True)
        self.box.setFixedHeight(64)
        f.addWidget(self.box)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.b_ask = QToolButton(text="Ask Agent", objectName="chip", toolTip="Aceeași cerere pentru fiecare proiect bifat, fiecare cu agentul lui (Enter)")
        self.b_ask.clicked.connect(self.ask)
        self.many = QComboBox(toolTip="Câți agenți lucrează în același timp; dacă memoria e puțină, restul așteaptă")
        for n in (1, 2, 3, 4, 6, 8):
            self.many.addItem(f"{n} at once", n)
        self.many.setCurrentIndex(2)
        row.addWidget(self.b_ask)
        row.addWidget(self.many)
        row.addStretch()
        f.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.b_apply = QToolButton(text="Apply", objectName="chip", toolTip="Copiază din proiectul deschis în cele bifate")
        self.b_apply.clicked.connect(self._apply_menu)
        self.b_render = QToolButton(text="Render", objectName="chip", toolTip="Randează pe rând cele bifate, în folderul Renders; ce e deja la zi se sare")
        self.b_render.clicked.connect(self.render)
        self.b_stop = QToolButton(text="Stop", objectName="chip", toolTip="Golește coada și oprește agenții; randarea începută se termină")
        self.b_stop.clicked.connect(self.stop)
        self.b_auto = QToolButton(text="Auto", objectName="chip", toolTip="Tăiat pauze, subtitrări, sunet, încadrare: fără agent, la toate cele bifate")
        self.b_auto.clicked.connect(lambda: self.win.auto_dialog(batch=True))
        for b in (self.b_auto, self.b_apply, self.b_render):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(self.b_stop)
        f.addLayout(row)
        self.info = QLabel("", objectName="dim")
        self.info.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        f.addWidget(self.info)
        lay.addWidget(foot)
        self.box.installEventFilter(self)
        self.list.viewport().installEventFilter(self)
        self.poster.connect(self._poster, Qt.ConnectionType.QueuedConnection)
        self.step_now.connect(self._step_now, Qt.ConnectionType.QueuedConnection)
        self.pump = QTimer(self, interval=600)
        self.pump.timeout.connect(self._pump)
        self.scan = QTimer(self, interval=2000)
        self.scan.timeout.connect(self.refresh)

    # ---------- lista ----------
    def names(self) -> list[str]:
        return [self.list.item(k).data(NAME) for k in range(self.list.count())]

    def shown(self) -> list[str]:
        return [n for k, n in enumerate(self.names()) if not self.list.item(k).isHidden()]

    def refresh(self):
        from ..project import home

        d = home()
        try:
            stamps = {f.parent.name: f.stat().st_mtime_ns for f in d.glob("*/project.json")} if d.exists() else {}
        except OSError:
            return
        names = sorted(stamps, key=lambda n: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", n)])   # 2 înaintea lui 10
        if names != self.names():
            y = self.list.verticalScrollBar().value()
            self.list.clear()
            for n in names:
                it = QListWidgetItem()
                it.setData(NAME, n)
                it.setToolTip(n)
                self.list.addItem(it)
            self.picked &= set(names)
            self._filter()
            self.list.verticalScrollBar().setValue(y)
        self._stamps = stamps
        self._draw()
        self._next_poster()

    def _filter(self, *_):
        q = self.find.text().strip().lower()
        for k, n in enumerate(self.names()):
            self.list.item(k).setHidden(q not in n.lower())
        self._draw()

    def _draw(self):
        n = len(self.picked)
        live = [j for j in self.jobs.values() if j["state"] in ("queued", "running")]
        for b in (self.b_ask, self.b_auto, self.b_apply, self.b_render):
            b.setEnabled(n > 0)
        shown = self.shown()
        self.b_all.setText("Select None" if shown and set(shown) <= self.picked else "Select All")
        self.box.setPlaceholderText(f"Ce schimbăm la {'proiectul bifat' if n == 1 else f'cele {n} bifate'}?" if n else "Bifează proiectele, apoi scrie ce schimbăm la toate.")
        self.box.viewport().update()
        self.b_stop.setVisible(bool(live))
        k = len(self.linked())
        self.win.linked.setText(f"+ {'un proiect legat' if k == 1 else f'{k} proiecte legate'}" if k else "")
        run, bad = sum(j["state"] == "running" for j in live), sum(j["state"] == "failed" for j in self.jobs.values())
        if live:
            self.info.setText(f"{run} în lucru, {len(live) - run} în coadă" + (f", {bad} cu erori" if bad else ""))
        else:
            self.info.setText(self.last or f"{len(shown)} proiecte" + (f", {n} bifate" if n else ""))
        self.list.viewport().update()

    def state(self, name: str) -> tuple[str, str]:
        """Rândul al doilea al unui proiect: (textul, culoarea)."""
        j = self.jobs.get(name)
        if name in self.win.agent.working():
            c = self.win.agent.chats[name]
            return "Agent: " + (c.steps[-1].split(" ")[0] if c.steps else "lucrează"), T.AMBER
        if j and j["state"] == "queued":
            return {"agent": "în coadă la agent", "auto": "în coadă la Auto", "render": "în coadă la randare"}[j["kind"]], T.DIM
        if j and j["state"] == "running":
            return (j["text"] or "Auto") if j["kind"] == "auto" else "se randează", T.AMBER
        if j and j["state"] == "failed":
            return j["text"].split("\n")[0], T.RED
        if j and j["state"] == "done" and j["kind"] != "render" and j["text"]:
            return j["text"].split("\n")[0], T.TEXT                 # ce a răspuns agentul, până te uiți la el
        r = self.rendered(name)
        return {None: ("nerandat", T.DIM), True: ("randat", "#7fae5a"), False: ("schimbat după randare", T.DIM)}[r]

    def rendered(self, name: str) -> bool | None:
        """None = niciodată; False = montajul s-a schimbat după ultima randare."""
        from ..project import home

        try:
            t = (home() / name / "renders" / f"{name}.mp4").stat().st_mtime_ns
        except OSError:
            return None
        return t >= self._stamps.get(name, 0)

    # ---------- miniaturile ----------
    def _next_poster(self):
        """Câte una pe rând, doar cât panoul se vede și nu merge altceva greu."""
        if self._posting or self.quit or not self.isVisible() or self.win.rendering or self.active("render") or (self.win.player and self.win.player.playing):
            return
        n = next((n for n in self.shown() if self._shots.get(n) != self._stamps.get(n) and n not in self.win.agent.working()), None)
        if n is None:
            return
        self._posting, self._shots[n] = True, self._stamps[n]

        def work():
            data = None
            try:
                from ..project import Project

                p = Project(n)
                if p.tl.clips:
                    c = p.tl.clips[0]
                    data = p.clip_frame(c.id, min(1.0, c.body / 2), max_side=160)
            except Exception:  # noqa: BLE001 - un proiect stricat sau cu filmarea lipsă rămâne fără miniatură
                pass
            try:
                self.poster.emit(n, data)
            except RuntimeError:
                pass                                       # fereastra s-a închis între timp

        threading.Thread(target=work, daemon=True).start()

    def _poster(self, name, data):
        self._posting = False
        pm = QPixmap()
        if data and pm.loadFromData(data):
            self.pics[name] = pm
        self.list.viewport().update()
        QTimer.singleShot(60, self._next_poster)

    # ---------- mouse și tastatură ----------
    def eventFilter(self, o, e):  # noqa: N802
        if o is self.box and e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.ask()
            return True
        if o is self.list.viewport() and e.type() == QEvent.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            it = self.list.itemAt(e.position().toPoint())
            if it:
                n, m = it.data(NAME), e.modifiers()
                if e.position().x() < 30 or m & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                    self._pick(n, bool(m & Qt.KeyboardModifier.ShiftModifier))
                else:
                    self.open(n)
            return True
        return super().eventFilter(o, e)

    def _pick(self, n, span):
        rows, a = self.shown(), getattr(self, "_from", None)
        if span and a in rows:
            i, j = sorted((rows.index(a), rows.index(n)))
            self.picked |= set(rows[i:j + 1])
        else:
            self.picked ^= {n}
            self._from = n
        self.last = None
        self._draw()

    def _all(self):
        s = set(self.shown())
        self.picked = self.picked - s if s <= self.picked else self.picked | s
        self.last = None
        self._draw()

    def open(self, name):
        if self.win.p and self.win.p.dir.name == name:
            return
        self.win.open(name)
        self._draw()

    def step(self, d: int):
        """Proiectul următor sau cel dinainte, în ordinea din listă."""
        if not self.names():
            self.refresh()
        rows = self.shown() or self.names()
        if not rows:
            return
        now = self.win.p.dir.name if self.win.p else None
        self.open(rows[(rows.index(now) + d) % len(rows)] if now in rows else rows[0])
        k = self.names().index(self.win.p.dir.name) if self.win.p and self.win.p.dir.name in self.names() else 0
        self.list.scrollToItem(self.list.item(k))

    def showEvent(self, e):  # noqa: N802
        self.refresh()
        self.scan.start()
        super().showEvent(e)

    def hideEvent(self, e):  # noqa: N802
        self.scan.stop()
        super().hideEvent(e)

    def forget(self):
        """Alt folder: nimic din cel vechi nu mai e valabil."""
        self.done, self.undone = [], []
        self.picked, self.jobs, self.pics, self.undo, self.last, self._shots = set(), {}, {}, {}, None, {}

    # ---------- proiecte noi ----------
    def _add_menu(self):
        m = QMenu(self)
        m.addAction("New Project...", self.win.new_project)
        m.addAction("One Project per File...", self._pick_files)
        m.exec(self.b_add.mapToGlobal(self.b_add.rect().bottomLeft()))

    def _pick_files(self):
        from PySide6.QtWidgets import QFileDialog

        from .main import VIDEO

        files, _ = QFileDialog.getOpenFileNames(self, "One Project per File", str(Path.home()), VIDEO)
        self.per_file(files)

    def per_file(self, files):
        if not files:
            return
        self.info.setText(f"fac {len(files)} proiecte")

        def work():
            made, bad = [], []
            for f in files:
                try:
                    made.append(project_for(f))
                except Exception as e:  # noqa: BLE001
                    bad.append(f"{Path(f).name}: {e}")
            return made, bad

        def then(r, err):
            made, bad = r or ([], [str(err)])
            self.picked = set(made)                        # lotul nou e gata bifat
            self.refresh()
            self.last = f"{len(made)} proiecte noi" + (f", {len(bad)} fișiere nu au mers" if bad else "")
            for b in bad[:3]:
                self.win.say(b)
            self._draw()

        self.win.bus.run(work, then)

    # ---------- coada ----------
    def active(self, kind: str) -> list[str]:
        return [n for n, j in self.jobs.items() if j["kind"] == kind and j["state"] == "running"]

    def rendering(self, name: str) -> bool:
        return name in self.active("render")

    def busy(self) -> bool:
        return self._busy_link or any(j["state"] in ("queued", "running") for j in self.jobs.values())

    def _free(self, of: list[str] | None = None) -> tuple[list[str], int]:
        """Proiectele bifate (sau cele din `of`) la care nu lucrează deja ceva, și câte sunt ocupate."""
        out = set(self.win.agent.working()) | {n for n, j in self.jobs.items() if j["state"] in ("queued", "running")}
        if self.win.rendering:
            out.add(self.win.render_name)
        rows = [n for n in self.names() if n in self.picked] if of is None else of
        return [n for n in rows if n not in out], sum(n in out for n in rows)

    def _queue(self, kind, names, **kw):
        for n in names:
            self.jobs[n] = {"kind": kind, "state": "queued", "text": "", **kw}
        self.last = None
        self.pump.start()
        self._pump()

    def ask(self):
        text = self.box.toPlainText().strip()
        names, skip = self._free()
        if not text or not self.picked:
            return
        if not self.win.agent.runner():
            return self.win.say("Agentul are nevoie de Claude Code pe calculatorul ăsta.")
        if names:
            self.box.clear()
            self.undo = {}
            self._queue("agent", names, ask=text, lot=len(names))
        if skip:
            self.win.say(f"{skip} proiecte sunt deja în lucru și au fost sărite.")

    def render(self):
        names, skip = self._free()
        go = [n for n in names if self.rendered(n) is not True]
        self._queue("render", go)
        if not go or skip:
            self.last = f"{skip} proiecte sunt în lucru" if skip else "Tot ce ai bifat e deja randat și la zi."
            self._draw()

    def stop(self):
        for n, j in self.jobs.items():
            if j["state"] == "queued":
                j.update(state="stopped")
            elif j["state"] == "running" and j["kind"] == "agent":
                self.win.agent.stop(n)
        self._draw()

    def _room(self, kind: str) -> bool:
        """Încape încă unul? Primul pornește oricum; următorii, doar dacă e memorie."""
        most = self.many.currentData() if kind == "agent" else 1
        if len(self.active(kind)) >= most or (kind == "render" and self.win.rendering):
            return False
        return not any(j["state"] == "running" for j in self.jobs.values()) or free_mb() > NEED[kind]

    def _pump(self):
        started = False
        for kind in ("agent", "auto", "render"):
            for n, j in list(self.jobs.items()):
                # un proces pornit își ia memoria abia după câteva clipe: cel mult unul la o bătaie, ca măsurătoarea să fie adevărată
                if started or j["kind"] != kind or j["state"] != "queued" or not self._room(kind) or n in self.win.agent.working():
                    continue
                started = True
                self._start(n, j)
        if not self.busy():
            self.pump.stop()
        self._draw()

    def _start(self, n, j):
        from ..project import Project

        try:
            tl = Project(n).tl
        except Exception as e:  # noqa: BLE001
            j.update(state="failed", text=f"nu se deschide: {e}")
            return
        j["state"] = "running"
        if j["kind"] == "agent":
            self.undo[n] = tl.model_copy(deep=True)
            where = f"cererea e pentru un lot de {j['lot']} proiecte; tu lucrezi doar la {n}, ceilalți agenți fac restul. Nimeni nu poate răspunde la întrebări."
            if not self.win.agent.ask(n, j["ask"], where, tl):
                j.update(state="failed", text="agentul nu a pornit")
            return
        if j["kind"] == "auto":
            self.undo[n] = tl.model_copy(deep=True)

            def ready(bad, err):
                bad = [str(err)] if err else bad
                j.update(state="failed" if bad else "done", text="; ".join(bad) or "Auto: gata")
                self.win._outside()
                if bad and self.win.p and self.win.p.dir.name == n:
                    self.win.say("; ".join(bad))
                self._end()

            def work():
                return auto.run(Project(n), j["steps"], j["opts"], lambda s: self.step_now.emit(n, s))

            self.win.bus.run(work, ready)
            return

        def then(r, err):
            j.update(state="failed" if err else "done", text=f"randarea: {err}" if err else r)
            if self.win.p and self.win.p.dir.name == n:
                self.win._renders()
            self._end()

        self.win.bus.run(lambda: deliver(n), then)

    def _step_now(self, name, what):
        if name in self.jobs:
            self.jobs[name]["text"] = what
            if self.win.p and self.win.p.dir.name == name:
                self.win.status.setText(f"{what}...")
        self._draw()

    def auto(self, steps: list[str], opts: dict, names: list[str] | None = None):
        """Automatizările din auto.py, pe proiectele date sau pe cele bifate; una câte una, că Whisper cere memorie."""
        go, skip = self._free(names)
        if go:
            self.undo = {}
            self._queue("auto", go, steps=steps, opts=opts)
        if skip:
            self.win.say("Proiectul e deja în lucru." if names else f"{skip} proiecte sunt deja în lucru și au fost sărite.")

    def agent_done(self, name, how):
        j = self.jobs.get(name)
        if j and j["kind"] == "agent" and j["state"] == "running":
            log = self.win.agent.chats[name].log
            j.update(state={"done": "done", "failed": "failed"}.get(how, "stopped"), text=log[-1]["text"] if log else "gata")
        self._end()

    def _end(self):
        self.refresh()
        if not self.busy():
            bad = sum(j["state"] == "failed" for j in self.jobs.values())
            self.last = "Lotul e gata" + (f", {bad} cu erori" if bad else "")
        self._pump()

    # ---------- Link: aceeași editare în celelalte ----------
    def linked(self) -> list[str]:
        me = self.win.p.dir.name if self.win.p else None
        return [n for n in self.names() if n in self.picked and n != me] if self.b_link.isChecked() else []

    def mirror(self, what: str, kw: dict, before, after):
        """O editare tocmai făcută în proiectul deschis: o facem și în cele legate."""
        names, skip = self._free(self.linked())
        if not names or before == after:
            return
        if not link.can(what, kw):
            return self.win.say("Asta ține de fișierele proiectului deschis; în cele legate nu s-a schimbat.")
        rec = {"me": self.win.p.dir.name, "before": before, "after": after, "rest": {}}
        self.done, self.undone = [*self.done, rec][-30:], []
        kw = copy.deepcopy(kw)

        def one(p):
            args = link.translate(before, p.tl, what, kw)
            was = p.tl.model_copy(deep=True)
            getattr(edits, what)(p, **args)
            if p.tl != was:
                rec["rest"][p.dir.name] = (was, p.tl.model_copy(deep=True))

        self._send(names, one, lambda k, miss: f"Link: schimbat și în {k} proiecte" + (f"; {miss} nu au ce schimba pe locul ăsta" if miss else "") + (f"; {skip} în lucru" if skip else ""))

    def mirror_history(self, what: str, before, after):
        """Ctrl+Z pe o editare făcută prin Link o ia înapoi și din celelalte, dacă între timp nu s-au schimbat."""
        a, b = (self.done, self.undone) if what == "undo" else (self.undone, self.done)
        x, y = ("after", "before") if what == "undo" else ("before", "after")
        me = self.win.p.dir.name
        if not a or a[-1]["me"] != me or a[-1][x] != before or a[-1][y] != after:
            return
        rec = a.pop()
        b.append(rec)

        def one(p):
            if p.tl != rec["rest"].get(p.dir.name, (None, None))[what == "undo"]:
                raise link.Missing("s-a schimbat între timp")
            getattr(p, what)()

        # numele se citesc abia când îi vine rândul: editarea de dinainte poate fi încă în lucru
        self._send(lambda: list(rec["rest"]), one, lambda k, miss: f"Link: {'anulat' if what == 'undo' else 'refăcut'} și în {k} proiecte" + (f"; {miss} s-au schimbat între timp" if miss else ""))

    def _send(self, names, fn, text):
        self._line.append((names, fn, text))
        self._next_link()

    def _next_link(self):
        """Pe rând, în ordinea editărilor, în fundal: 30 de proiecte nu țin fereastra pe loc."""
        if self._busy_link or not self._line:
            return
        self._busy_link = True
        names, fn, text = self._line.pop(0)

        def work():
            from ..project import Project

            k = miss = 0
            for n in names() if callable(names) else names:
                try:
                    fn(Project(n))
                    k += 1
                except Exception:  # noqa: BLE001 - un proiect fără clipul acela nu le oprește pe celelalte
                    miss += 1
            return k, miss

        def then(r, err):
            self._busy_link = False
            if r and sum(r):
                self.last = text(*r)
                self.win.say(self.last)
            self.refresh()
            self._next_link()

        self.win.bus.run(work, then)

    # ---------- la toate deodată ----------
    def _apply_menu(self):
        m = QMenu(self)
        if self.win.p:
            m.addSection(f"From {self.win.p.dir.name}")
            for name, tip in edits.LOOKS.items():
                m.addAction(name, lambda name=name: self.apply(name)).setToolTip(tip)
            m.addSeparator()
        m.addAction("Replace Text...", self._replace)
        a = m.addAction("Undo Last Batch", self.revert)
        a.setEnabled(bool(self.undo) and not self.busy())
        m.setToolTipsVisible(True)
        m.exec(self.b_apply.mapToGlobal(self.b_apply.rect().topLeft()) - _pt((0, m.sizeHint().height())).toPoint())

    def _each(self, names, fn) -> tuple[int, int]:
        """O operație scurtă pe fiecare proiect; ce s-a schimbat se poate da înapoi dintr-o dată."""
        from ..project import Project

        self.undo, done, bad = {}, 0, 0
        for n in names:
            try:
                p = Project(n)
                was = p.tl.model_copy(deep=True)
                r = fn(p)
                if p.tl != was:
                    self.undo[n] = was
                    done += 1 if r is None else r
            except Exception as e:  # noqa: BLE001
                bad += 1
                self.win.say(f"{n}: {e}")
        self.win._outside()
        self.refresh()
        return done, bad

    def apply(self, what: str):
        names, skip = self._free()
        w = self.win
        src, cid, me = w.p.tl.model_copy(deep=True), w.cur, w.p.dir.name
        n, _ = self._each([x for x in names if x != me], lambda p: edits.look_from(p, src, cid, [what]))
        self.last = f"{what}: schimbat în {n} proiecte" + (f", {skip} sărite (în lucru)" if skip else "")
        self._draw()

    def _replace(self):
        d = QDialog(self)
        d.setWindowTitle("Replace Text")
        f = QFormLayout(d)
        a, b = QLineEdit(), QLineEdit()
        a.setMinimumWidth(280)
        f.addRow("Find", a)
        f.addRow("Replace With", b)
        go = QPushButton("Replace All", objectName="main")
        go.clicked.connect(d.accept)
        f.addRow("", go)
        if d.exec() and a.text():
            self.replace(a.text(), b.text())

    def replace(self, find, to):
        names, skip = self._free()
        n, _ = self._each(names, lambda p: edits.replace_text(p, find, to))
        self.last = f"{n} înlocuiri în {len(self.undo)} proiecte" + (f", {skip} sărite (în lucru)" if skip else "")
        self._draw()

    def revert(self):
        """Montajele revin cum erau înaintea ultimei operații pe lot; în fiecare, Ctrl+Z o aduce înapoi."""
        was = self.undo
        n, _ = self._each(list(was), lambda p: edits.restore(p, was[p.dir.name]))
        self.last = f"{n} proiecte au revenit cum erau"
        self.jobs = {k: j for k, j in self.jobs.items() if k not in was}
        self._draw()
