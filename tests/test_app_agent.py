"""Panoul Agent din aplicație, cu un agent fals: conversația, oprirea, undo, reîncărcarea; și comanda celui real."""
import threading

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from test_app import proj, wait_for, win  # noqa: E402, F401
from vedit.app import agent as A  # noqa: E402
from vedit.project import Project  # noqa: E402


class Fake:
    def __init__(self, fail=False, hang=False):
        self.asked, self.fail, self.hang = [], fail, hang

    def run(self, project, prompt, emit, cancel, session=None, allow_generation=False):
        self.asked.append((project, prompt, session, threading.current_thread().name))
        emit("tool", {"name": "clip_trim", "input": '{"clip": "c0"}'})
        if self.hang:
            assert cancel.wait(20)
            raise RuntimeError("anulat")
        if self.fail:
            raise RuntimeError("limita contului")
        p = Project(project)                         # alt proces în realitate: scrie proiectul pe disc
        with p.edit() as tl:
            tl.clips[0].src_out -= .3
        emit("tool_result", {"text": "ok", "error": False})
        emit("text", {"text": "Am scurtat c0."})
        return "Am scurtat c0.", "s-1"


def ask(w, text):
    w.agent.box.setPlainText(text)
    QTest.keyClick(w.agent.box, Qt.Key.Key_Return)


def test_agent_edits_undo_and_memory(win):
    w, f = win, Fake()
    w.agent.runner = lambda: f
    w.b_agent.setChecked(True)
    assert w.agent.isVisibleTo(w)
    w.tv.pick([("clip", "c0")])
    w.player.seek(.5)
    d = w.p.tl.duration
    ask(w, "scurtează clipul ăsta")
    assert w.agent.busy() and w.agent.go.text() == "Stop"
    wait_for(lambda: not w.agent.busy())
    assert f.asked[0][0] == w.p.dir.name and f.asked[0][3] == "vedit-agent"
    assert "clip c0" in f.asked[0][1] and "playhead la 0.50" in f.asked[0][1] and f.asked[0][1].endswith("scurtează clipul ăsta")
    assert w.p.tl.duration == pytest.approx(d - .3, abs=.02)
    assert [m["who"] for m in w.agent.log] == ["you", "agent"]                      # răspunsul nu apare de două ori
    w.agent.restore.emit(w.agent.before)
    assert w.p.tl.duration == pytest.approx(d)
    w._history("undo")
    assert w.p.tl.duration == pytest.approx(d - .3, abs=.02)
    ask(w, "încă o dată")
    wait_for(lambda: not w.agent.busy())
    assert f.asked[1][2] == "s-1"                                                   # continuă aceeași conversație
    w.agent.open(w.p.dir.name)
    assert len(w.agent.log) == 4 and w.agent.session == "s-1"
    w.agent.clear()
    assert not w.agent.log and w.agent.session is None


def test_agent_stop_and_failure(win):
    w = win
    w.agent.runner = lambda h=Fake(hang=True): h
    ask(w, "ceva lung")
    w.agent.go.click()
    wait_for(lambda: not w.agent.busy())
    assert w.agent.log[-1]["who"] == "error" and "Oprit" in w.agent.log[-1]["text"]
    w.agent.runner = lambda: Fake(fail=True)
    ask(w, "altceva")
    wait_for(lambda: not w.agent.busy())
    assert w.agent.log[-1]["text"] == "limita contului"


def test_agent_is_locked_to_the_project(win, monkeypatch, tmp_path):
    exe = tmp_path / "claude"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    monkeypatch.setenv("VEDIT_CLAUDE_BIN", str(exe))
    cmd, _ = A.make_runner().command(win.p.dir.name, "salut", None)
    s = " ".join(cmd)
    assert "aplicația de montaj" in s and "--strict-mcp-config" in s
    assert "Bash" in cmd[cmd.index("--disallowedTools"):] and "Bash" not in cmd[cmd.index("--allowedTools"):cmd.index("--disallowedTools")]
