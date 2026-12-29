"""Panoul Agent: scrii ce vrei și agentul lucrează pe proiectul deschis, cu aceleași unelte ca din terminal.

Rulează Claude Code de pe calculator (`claude`, pe contul omului), închis în proiect: doar uneltele vedit, fără
terminal și fără fișiere din afară (vedit/api/runners.py). Ce schimbă apare în montaj pe măsură ce lucrează."""
from __future__ import annotations

import json
import os
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .icons import tool
from .widgets import head

SYSTEM = """Ești agentul din aplicația de montaj vedit. Omul are proiectul `{project}` deschis în fața lui și îți scrie din
panoul Agent; ce schimbi tu apare imediat în timeline-ul lui. Lucrezi DOAR prin tool-urile MCP `vedit` și skill-uri.

Reguli:
- Pune `project="{project}"` la FIECARE apel de tool. Începe prin a citi montajul (`timeline_view`).
- Fă exact ce s-a cerut și nimic în plus: la o cerere mică (un titlu, o tăietură, o culoare) nu refaci montajul.
- „Aici”, „clipul ăsta”, „acum” înseamnă clipul selectat și locul playhead-ului din rândul [aplicația].
- Pentru un montaj întreg folosește skill-urile `edit-brief` și `video-editor-core` (pot avea prefixul `vedit:`).
- Nu randa la final: omul vede rezultatul în viewer. Randezi doar dacă o cere.
- `broll_generate` costă bani: doar dacă omul cere explicit generare AI.
- Răspunzi în limba în care ți se scrie, scurt: ce ai schimbat și unde. O întrebare primește un răspuns, nu modificări.
"""


def find_claude() -> str | None:
    """O aplicație pornită din meniu nu are PATH-ul din terminal, deci căutăm și în locurile obișnuite."""
    h = Path.home()
    names = [os.environ.get("VEDIT_CLAUDE_BIN", "claude")]
    for d in (h / ".local/bin", h / ".claude/local", h / ".npm-global/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"), h / "AppData/Roaming/npm"):
        names += [str(d / n) for n in (("claude.exe", "claude.cmd") if os.name == "nt" else ("claude",))]
    return next((x for x in map(shutil.which, names) if x), None)


def make_runner():
    """Claude Code dacă e instalat; altfel un API compatibil OpenAI, dacă e configurat prin VEDIT_LLM_*."""
    if exe := find_claude():
        from ..api.runners import ClaudeCodeRunner

        r = ClaudeCodeRunner(exe)
        r.system = SYSTEM
        return r
    if os.environ.get("VEDIT_LLM_BASE_URL"):
        from ..api.llm_runner import LLMRunner

        return LLMRunner()
    return None


class Steps(QWidget):
    """Ce unelte a folosit agentul: un rând, care se deschide la click."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.b = QToolButton(objectName="section", checkable=True)
        self.b.setStyleSheet("font-size: 12px;")
        self.b.setToolTip("arată pașii")
        self.list = QLabel("", objectName="dim", wordWrap=True, visible=False, textFormat=Qt.TextFormat.PlainText)
        self.b.toggled.connect(self.list.setVisible)
        lay.addWidget(self.b)
        lay.addWidget(self.list)
        self.rows: list[str] = []

    def add(self, row):
        self.rows.append(row)
        self._show(row.split(" ")[0])

    def fail(self, text):
        if self.rows:
            self.rows[-1] += f"\n   {text}"
            self._show("eroare, încearcă altfel")

    def _show(self, last):
        self.b.setText(f"{len(self.rows)} {'pas' if len(self.rows) == 1 else 'pași'} · {last}")
        self.list.setText("\n".join(self.rows))


class Chat:
    """Conversația unui proiect. Rularea ține de ea, nu de proiectul deschis: poți trece la alt clip cât lucrează."""

    def __init__(self, name: str):
        self.name, self.session, self.log = name, None, []
        self.cancel: threading.Event | None = None
        self.before = None                    # montajul dinaintea ultimei cereri
        self.steps: list[str] = []            # uneltele folosite de la ultimul răspuns încoace
        try:
            d = json.loads(self.file.read_text("utf-8"))
            self.session, self.log = d["session"], d["log"][-60:]
        except (OSError, ValueError, KeyError):
            pass

    @property
    def file(self) -> Path:
        from ..project import home

        return home() / ".agent" / self.name / "app.json"

    def save(self):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({"session": self.session, "log": self.log[-60:]}, ensure_ascii=False), "utf-8")


class Agent(QWidget):
    event = Signal(str, str, object)          # (proiectul, felul, datele), din firul agentului
    finished = Signal(str, str)               # (proiectul, done / failed / stopped)
    restore = Signal(object)                  # montajul dinaintea cererii

    def __init__(self, win):
        super().__init__(objectName="panel")
        self.win, self.name = win, ""
        self.chats: dict[str, Chat] = {}
        self.chat = None
        self.steps: Steps | None = None
        self.runner = make_runner
        self.setMinimumWidth(280)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.b_new = tool("plus", "New Chat: agentul uită conversația", 16, fn=self.clear)
        lay.addWidget(head("Agent", self.b_new))
        self.area = QScrollArea(widgetResizable=True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(objectName="panel")
        self.col = QVBoxLayout(body)
        self.col.setContentsMargins(12, 12, 12, 12)
        self.col.setSpacing(10)
        self.col.addStretch()
        self.area.setWidget(body)
        self.area.verticalScrollBar().rangeChanged.connect(lambda _, hi: self.area.verticalScrollBar().setValue(hi))
        lay.addWidget(self.area, 1)
        foot = QWidget(objectName="rowlow")
        f = QVBoxLayout(foot)
        f.setContentsMargins(10, 10, 10, 10)
        f.setSpacing(6)
        self.box = QPlainTextEdit(placeholderText="Ce schimbăm?", tabChangesFocus=True)
        self.box.setFixedHeight(70)
        self.box.installEventFilter(self)
        self.where = QLabel("", objectName="dim")
        self.where.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.go = QToolButton(text="Send", objectName="chip")
        self.go.setToolTip("Enter trimite, Shift+Enter rând nou")
        self.go.clicked.connect(self._button)
        f.addWidget(self.box)
        row = QHBoxLayout()
        row.addWidget(self.where, 1)
        row.addWidget(self.go)
        f.addLayout(row)
        lay.addWidget(foot)
        self.event.connect(self._event, Qt.ConnectionType.QueuedConnection)
        self.tick = QTimer(self, interval=400)
        self.tick.timeout.connect(self._where)
        self._empty()

    # ---------- proiectul ----------
    log = property(lambda self: self.chat.log if self.chat else [])
    session = property(lambda self: self.chat and self.chat.session)
    before = property(lambda self: self.chat and self.chat.before)

    def of(self, name: str) -> Chat:
        """Conversația unui proiect; cât lucrează agentul la el, aceeași, altfel cea de pe disc."""
        c = self.chats.get(name)
        if c is None or not c.cancel:
            before = c.before if c else None
            c = self.chats[name] = Chat(name)
            c.before = before
        return c

    def working(self) -> list[str]:
        return [n for n, c in self.chats.items() if c.cancel]

    def open(self, name: str):
        self.name, self.chat = name, self.of(name)
        self._wipe()
        for m in self.log:
            self._bubble(m["who"], m["text"])
        if not self.log:
            self._empty()
        if self.busy():
            self._lock()
            for r in self.chat.steps:
                self._step(r)
        else:
            self._idle()
            self._offer()

    def _save(self, c):
        try:
            c.save()
        except OSError as e:
            self.win.say(f"conversația nu s-a salvat: {e}")

    def clear(self):
        if self.busy():
            return
        self._wipe()
        self._empty()
        if self.chat:
            self.chat.session, self.chat.log, self.chat.before = None, [], None
            self._save(self.chat)

    # ---------- mesajele ----------
    def _wipe(self):
        self.steps = None
        while self.col.count() > 1:
            w = self.col.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _put(self, w):
        self.col.insertWidget(self.col.count() - 1, w)
        return w

    def _empty(self):
        ok = bool(find_claude() or os.environ.get("VEDIT_LLM_BASE_URL"))
        self.hint = self._put(QLabel(
            "Scrie ce vrei să schimbi. Agentul știe ce clip ai selectat și unde e playhead-ul." if ok else
            "Agentul are nevoie de Claude Code pe calculatorul ăsta. Instalează-l de pe claude.com/claude-code, "
            "scrie „claude” într-un terminal ca să te conectezi, apoi redeschide vedit.", objectName="dim", wordWrap=True))

    def _bubble(self, who, text):
        q = QLabel(text, wordWrap=True, textFormat=Qt.TextFormat.PlainText if who != "agent" else Qt.TextFormat.MarkdownText)
        q.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        q.setObjectName({"you": "said", "error": "wrong"}.get(who, "answer"))
        return self._put(q)

    # ---------- rularea ----------
    def busy(self):
        return bool(self.chat and self.chat.cancel)

    def eventFilter(self, o, e):  # noqa: N802
        if o is self.box and e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) \
                and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            if not self.busy():
                self.send()
            return True
        return super().eventFilter(o, e)

    def showEvent(self, e):  # noqa: N802
        self.tick.start()
        self._where()
        super().showEvent(e)

    def hideEvent(self, e):  # noqa: N802
        self.tick.stop()
        super().hideEvent(e)

    def context(self) -> str:
        """Ce are omul în față: doar id-uri și timpi, niciodată nume de fișiere (pot conține orice text)."""
        w = self.win
        rows = [f"pagina {w.page}", f"playhead la {w.player.t:.2f} s"]
        items = [f"{k} {i}" for k, i in w.items() if k != "marker"]
        if items:
            rows.append("selectat: " + ", ".join(items[:12]))
        a, b = w.tv.span or (None, None)
        if a is not None or b is not None:
            rows.append(f"In {0 if a is None else a:.2f} s, Out {w.p.tl.duration if b is None else b:.2f} s")
        return ", ".join(rows)

    def _where(self):
        if self.win.player and not self.busy():
            self.where.setText(self.context())

    def _button(self):
        self.stop() if self.busy() else self.send()

    def send(self):
        text = self.box.toPlainText().strip()
        if not text or not self.name or self.busy():
            return
        if self.win.swarm.rendering(self.name):
            return self.win.say("Proiectul se randează acum; trimite după ce termină.")
        if self.ask(self.name, text, self.context(), self.win.p.tl):
            self.box.clear()

    def ask(self, name: str, text: str, where: str, tl) -> bool:
        """Pornește agentul pe un proiect, deschis sau nu. `tl` = montajul de acum, pentru „Undo Agent Changes”."""
        r, c = self.runner(), self.of(name)
        if not r or c.cancel:
            return False
        if self.chat and self.chat.name == name:
            self.chat = c
            if not c.log:
                self._wipe()
        self._say(c, "you", text)
        c.steps, c.before, c.cancel = [], tl.model_copy(deep=True), threading.Event()
        if c is self.chat:
            self._lock()
        session, cancel, full = c.session, c.cancel, f"[aplicația] {where}\n\n{text}"

        def work():
            try:
                out = r.run(name, full, lambda k, d: self.event.emit(name, k, d), cancel, session)
                self.event.emit(name, "done", out)
            except Exception as e:  # noqa: BLE001 - orice cădere se arată în conversație
                self.event.emit(name, "stopped" if cancel.is_set() else "failed", str(e))

        threading.Thread(target=work, name="vedit-agent", daemon=True).start()
        return True

    def stop(self, name: str | None = None):
        c = self.chats.get(name or self.name)
        if c and c.cancel:
            c.cancel.set()
            if c is self.chat:
                self.where.setText("se oprește")

    def stop_all(self):
        for n in self.working():
            self.stop(n)

    def _say(self, c, who, text):
        c.log.append({"who": who, "text": text})
        if c is self.chat:
            self.steps = None
            self._bubble(who, text)

    def _step(self, row):
        if not self.steps:
            self.steps = self._put(Steps())
        self.steps.add(row)

    def _event(self, name, kind, d):
        c = self.chats.get(name)
        if c is None or not c.cancel:
            return
        here = c is self.chat
        if kind == "text":
            c.steps = []
            self._say(c, "agent", d["text"])
        elif kind == "tool":
            c.steps.append(f"{d['name']}  {d.get('input', '')}".strip())
            if here:
                self._step(c.steps[-1])
        elif kind == "tool_result" and d.get("error"):
            if here and self.steps:
                self.steps.fail(d["text"])
        elif kind == "security":
            self._say(c, "error", "Un fișier din proiect conținea text care încerca să dea ordine agentului. " + d["text"])
        elif kind == "error":
            self._say(c, "error", d["message"])
        elif kind in ("done", "failed", "stopped"):
            if kind == "done":
                final, c.session = d
                if final and not any(m["text"] == final for m in c.log[-3:]):
                    self._say(c, "agent", final)
            else:
                self._say(c, "error", "Oprit. Ce apucase să schimbe a rămas în montaj." if kind == "stopped" else d)
            c.cancel, c.steps = None, []
            if here:
                self.win._outside()
                self._idle()
                self._offer()
            self._save(c)
            self.finished.emit(name, kind)

    def _lock(self):
        self.go.setText("Stop")
        self.where.setText("lucrează")
        self.b_new.setEnabled(False)

    def _idle(self):
        self.steps = None
        self.go.setText("Send")
        self.b_new.setEnabled(True)
        self._where()

    def _offer(self):
        """Dacă montajul s-a schimbat: un buton care îl pune la loc cum era înaintea cererii."""
        was = self.before
        if was is None or not self.win.p or was == self.win.p.tl:
            return
        b = QToolButton(text="Undo Agent Changes", objectName="chip")
        b.setToolTip("montajul revine cum era înaintea cererii; Ctrl+Z îl aduce înapoi")
        b.clicked.connect(lambda: (self.restore.emit(was), b.setEnabled(False)))
        self._put(b)
