"""Panoul Projects: trecerea între proiecte, agenți în paralel, operații pe lot, randare la rând, un proiect per fișier."""
import shutil
import threading

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from test_app import proj, qwait, wait_for, win  # noqa: E402, F401
from vedit.app import swarm as S  # noqa: E402
from vedit.project import Project, home  # noqa: E402

NAMES = ["app", "clip-1", "clip-2", "clip-3", "clip-10"]


@pytest.fixture
def many(win, monkeypatch):  # noqa: F811
    monkeypatch.setattr(S, "free_mb", lambda: 1e6)
    for n in NAMES[1:]:
        shutil.copytree(home() / "app", home() / n)
    win.b_swarm.setChecked(True)
    wait_for(lambda: win.swarm.names() == NAMES)
    yield win
    win.swarm.stop()
    win.agent.stop_all()
    wait_for(lambda: not win.agent.working())


def click(w, name, x=80, mod=Qt.KeyboardModifier.NoModifier):
    q = w.swarm.list
    r = q.visualItemRect(q.item(w.swarm.names().index(name)))
    QTest.mouseClick(q.viewport(), Qt.MouseButton.LeftButton, mod, QPoint(x, r.center().y()))


class Gate:
    """Agent fals care așteaptă să fie lăsat, ca să se vadă câți lucrează deodată."""

    def __init__(self):
        self.go, self.now, self.most, self.asked, self.lock = threading.Event(), 0, 0, {}, threading.Lock()

    def run(self, project, prompt, emit, cancel, session=None, allow_generation=False):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
            self.asked[project] = prompt
        emit("tool", {"name": "clip_trim", "input": "{}"})
        try:
            while not self.go.wait(.02):
                if cancel.is_set():
                    raise RuntimeError("anulat")
            if project == "clip-2":
                raise RuntimeError("limita contului")
            p = Project(project)
            with p.edit() as tl:
                tl.clips[0].src_out -= .3
        finally:
            with self.lock:
                self.now -= 1
        return f"Am scurtat {project}.", "s-" + project


def durs():
    return {n: round(Project(n).tl.duration, 2) for n in NAMES}


def test_click_opens_and_box_picks(many):
    w = many
    click(w, "clip-3")
    assert w.p.dir.name == "clip-3" and not w.swarm.picked
    click(w, "clip-1", x=14)
    click(w, "clip-10", x=14, mod=Qt.KeyboardModifier.ShiftModifier)
    assert w.swarm.picked == {"clip-1", "clip-2", "clip-3", "clip-10"} and w.p.dir.name == "clip-3"
    w.swarm.step(1)
    assert w.p.dir.name == "clip-10"
    w.swarm.step(1)
    assert w.p.dir.name == "app"
    w.swarm.find.setText("clip-1")
    assert w.swarm.shown() == ["clip-1", "clip-10"]
    wait_for(lambda: {"clip-1", "clip-10"} <= set(w.swarm.pics), 15000)


def test_agents_run_in_parallel_while_you_switch(many):
    w, f = many, Gate()
    w.agent.runner = lambda: f
    was = durs()
    w.swarm.b_all.click()
    w.swarm.many.setCurrentIndex(1)
    w.swarm.box.setPlainText("scurtează primul clip")
    w.swarm.b_ask.click()
    wait_for(lambda: f.now == 2)
    qwait(900)
    assert f.most == 2 and sum(j["state"] == "queued" for j in w.swarm.jobs.values()) == 3
    busy = w.agent.working()
    w.open(busy[0])
    assert w.agent.busy() and w.agent.go.text() == "Stop"
    w.open(next(n for n in NAMES if n not in busy))
    assert not w.agent.busy() and set(w.agent.working()) == set(busy)          # trecerea la alt proiect nu oprește nimic
    f.go.set()
    wait_for(lambda: not w.swarm.busy(), 15000)
    now = durs()
    assert set(f.asked) == set(NAMES) and "tu lucrezi doar la clip-3" in f.asked["clip-3"]
    assert all(now[n] == pytest.approx(was[n] - (0 if n == "clip-2" else .3), abs=.05) for n in NAMES)
    assert w.swarm.jobs["clip-2"]["state"] == "failed" and "limita" in w.swarm.state("clip-2")[0]
    assert w.p.tl.duration == pytest.approx(now[w.p.dir.name], abs=.02)
    w.open("clip-3")
    assert [m["who"] for m in w.agent.log] == ["you", "agent"] and w.agent.session == "s-clip-3"
    w.swarm.revert()
    assert durs() == was and w.p.tl.duration == pytest.approx(was["clip-3"], abs=.02)


def test_stop_empties_the_queue(many):
    w, f = many, Gate()
    w.agent.runner = lambda: f
    w.swarm.b_all.click()
    w.swarm.box.setPlainText("ceva")
    w.swarm.ask()
    wait_for(lambda: f.now >= 1)
    w.swarm.b_stop.click()
    wait_for(lambda: not w.swarm.busy())
    qwait(800)
    assert not w.agent.working() and len(f.asked) < 5


def test_low_memory_runs_one_at_a_time(many, monkeypatch):
    w, f = many, Gate()
    monkeypatch.setattr(S, "free_mb", lambda: 200)
    w.agent.runner = lambda: f
    f.go.set()
    w.swarm.b_all.click()
    w.swarm.box.setPlainText("ceva")
    w.swarm.ask()
    wait_for(lambda: not w.swarm.busy(), 20000)
    assert f.most == 1 and len(f.asked) == 5


def test_apply_and_replace_text(many):
    w = many
    w.open("clip-1")
    w.go("Color")
    qwait(80)
    w.color.change({"sat": 0}, True)
    end = w.p.tl.duration
    w.do("title_add", at=.1, name="Text", text="Episodul X", style={}, dur=.4)
    w.do("title_add", at=end - .4, name="Text", text="Final", style={}, dur=.4)
    p = Project("clip-3")
    with p.edit() as tl:
        tl.clips[0].src_out -= .3
    w.swarm.picked = {"clip-1", "clip-2", "clip-3"}
    w.swarm.apply("Color")
    w.swarm.apply("Titles")
    w.swarm.apply("Titles")
    a = Project("clip-3").tl
    assert all(c.nodes.nodes[1].params == {"sat": 0} or any(n.params == {"sat": 0} for n in c.nodes.nodes) for c in a.clips)
    assert [t.text for t in a.texts] == ["Episodul X", "Final"] and a.duration - a.texts[1].end == pytest.approx(w.p.tl.duration - w.p.tl.texts[1].end, abs=.01)
    assert not Project("clip-10").tl.texts and len(Project("clip-1").tl.texts) == 2
    w.swarm.replace("Episodul X", "Episodul 7")
    assert {Project(n).tl.texts[0].text for n in ("clip-1", "clip-2", "clip-3")} == {"Episodul 7"} and w.p.tl.texts[0].text == "Episodul 7"
    w.swarm.revert()
    assert Project("clip-2").tl.texts[0].text == "Episodul X"


def test_one_project_per_file_then_render(many, talking_video, tmp_path):
    w = many
    files = [shutil.copy(talking_video, tmp_path / f"{n}.mp4") for n in ("Prispa bunicilor", "Întrebările casei")]
    (tmp_path / "stricat.mp4").write_bytes(b"nu e video")
    w.swarm.per_file([str(f) for f in files] + [str(tmp_path / "stricat.mp4")])
    new = {"Prispa-bunicilor", "Intrebarile-casei"}
    wait_for(lambda: w.swarm.picked == new, 15000)
    assert not (home() / "stricat").exists() and "1 fișiere nu au mers" in w.swarm.info.text()
    p = Project("Prispa-bunicilor")
    m = p.s.assets["a0"]
    assert len(p.tl.clips) == 1 and p.tl.duration == pytest.approx(m.duration, abs=.05) and p.tl.width / p.tl.height == pytest.approx(m.width / m.height, abs=.02)
    w.swarm.b_render.click()
    wait_for(lambda: not w.swarm.busy(), 90000)
    assert {f.stem for f in (home() / "Renders").glob("*.mp4")} == new, w.swarm.jobs
    assert w.swarm.state("Prispa-bunicilor")[0] == "randat"
    w.swarm.render()
    assert not w.swarm.busy() and "la zi" in w.swarm.info.text()
    from vedit.app import edits

    edits.trim(Project("Prispa-bunicilor"), "c0", "out", -.3)
    w.swarm.refresh()
    assert w.swarm.state("Prispa-bunicilor")[0] == "schimbat după randare"


def test_link_repeats_the_edit_on_the_same_place(many):
    """Introul mai scurt într-un timeline = mai scurt la toate; numără de la capătul apropiat; Ctrl+Z îl ia înapoi peste tot."""
    w = many
    from vedit.app import edits

    edits.split(Project("clip-2"), .5)                                    # montaje cu număr diferit de clipuri
    w.open("clip-1")
    w.swarm.picked = {"clip-1", "clip-2", "clip-3"}
    first = {n: Project(n).tl.clips[0].duration for n in NAMES}
    last = {n: Project(n).tl.clips[-1].duration for n in NAMES}
    w.do("trim", cid=w.p.tl.clips[0].id, edge="out", dt=-.1)
    assert Project("clip-2").tl.clips[0].duration == pytest.approx(first["clip-2"])       # Link e oprit
    w._history("undo")
    w.swarm.b_link.click()
    assert "2 proiecte legate" in w.linked.text()
    w.do("trim", cid=w.p.tl.clips[0].id, edge="out", dt=-.1)
    w.do("trim", cid=w.p.tl.clips[-1].id, edge="out", dt=-.2)
    w.do("title_add", at=.1, name="Text", text="Salut", style={}, dur=.3)
    wait_for(lambda: not w.swarm.busy())
    for n in ("clip-1", "clip-2", "clip-3"):
        tl = Project(n).tl
        assert tl.clips[0].duration == pytest.approx(first[n] - .1, abs=.01) and tl.clips[-1].duration == pytest.approx(last[n] - .2, abs=.01), n
        assert [x.text for x in tl.texts] == ["Salut"]
    assert Project("clip-10").tl.clips[0].duration == first["clip-10"]
    for _ in range(3):
        w._history("undo")
    wait_for(lambda: not w.swarm.busy())
    assert all(Project(n).tl.clips[0].duration == pytest.approx(first[n]) and not Project(n).tl.texts for n in NAMES)
    w._history("redo")
    wait_for(lambda: not w.swarm.busy())
    assert Project("clip-3").tl.clips[0].duration == pytest.approx(first["clip-3"] - .1, abs=.01)


def test_link_translation():
    from vedit.app import link
    from vedit.timeline import Clip, Timeline

    a = Timeline(clips=[Clip(id=f"c{k}", asset="a0", src_in=0, src_out=d) for k, d in enumerate((2, 5, 3))])
    b = Timeline(clips=[Clip(id=f"x{k}", asset="a0", src_in=0, src_out=d) for k, d in enumerate((4, 6, 6, 9, 1))])
    assert [link.twin(a, b, "clip", c) for c in ("c0", "c1", "c2")] == ["x0", "x1", "x4"] or link.twin(a, b, "clip", "c2") == "x4"
    assert link.when(a, b, .5) == .5 and link.when(a, b, 1.8) == pytest.approx(3.8) and link.when(a, b, 10) == pytest.approx(26)
    assert not link.can("append", {}) and not link.can("param", {"fn": "move_key"})
    with pytest.raises(link.Missing):
        link.translate(a, Timeline(), "trim", {"cid": "c0", "edge": "in", "dt": 1})


def test_auto_steps_without_agent(many):
    """Pauzele, subtitrările și sunetul, din dialog, pe lot; transcrierea e dată, ca testul să nu descarce modele."""
    from vedit.app import auto
    from vedit.app.autodialog import AutoDialog
    from vedit.transcribe import Transcript, Word

    w = many
    for n in ("clip-1", "clip-2"):
        p = Project(n)
        d = p.s.assets["a0"].duration
        p.set_transcript("a0", Transcript(language="ro", words=[Word(i=i, start=i * .3, end=i * .3 + .25, text=t) for i, t in enumerate(("Casa", "ăăă", "asta", "are", "87%")) if i * .3 < d]))
    w.swarm.picked = {"clip-1", "clip-2"}
    dlg = AutoDialog(w, {**w.AUTO, "steps": ["fillers", "subtitles", "sounds"]}, 2)
    assert dlg.go.text() == "Run on 2 Projects"
    dlg.boxes["music"].setChecked(True)
    assert not dlg.go.isEnabled()
    dlg.boxes["music"].setChecked(False)
    o = dlg.values()
    assert o["steps"] == ["fillers", "subtitles", "sounds"]
    was = durs()
    w.swarm.auto(o["steps"], o)
    wait_for(lambda: not w.swarm.busy(), 30000)
    for n in ("clip-1", "clip-2"):
        assert w.swarm.jobs[n]["state"] == "done", w.swarm.jobs[n]
        tl = Project(n).tl
        assert tl.captions and "ăăă" not in " ".join(c.text.lower() for c in tl.captions) and tl.duration < was[n]
    w.swarm.revert()
    assert durs() == was and not Project("clip-1").tl.captions
    assert auto.run(Project("clip-3"), ["music"], {"file": "/nu/exista.mp3"}) == ["Add Music: alege o piesă"]
