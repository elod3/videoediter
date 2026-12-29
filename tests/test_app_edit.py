"""Editorul complet din aplicație: Effects, Inspector, keyframe-uri, Fusion, Fairlight, Cut, comenzile din meniuri."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from test_app import _drop, proj, qwait, wait_for, win  # noqa: E402, F401
from vedit.app import edits, fusionpage as fp, params as P  # noqa: E402
from vedit.app.library import mime, tree  # noqa: E402


def rows(tv):
    return {n: (y, h) for n, y, h in tv._tracks()}


def test_every_effect_in_the_library_works(win):
    """Fiecare rând din Effects (în afară de cele lungi, pe sunet) face ceva și proiectul rămâne valid."""
    w = win
    for _, cats in tree():
        for _, secs in cats:
            for _, items in secs:
                for name, what in items:
                    kind = what.split("|")[0]
                    if kind in ("afx", "gen", "fusion"):
                        continue
                    before = w.p.tl.model_dump()
                    w.player.seek(.5)
                    w._transition = lambda cid, key: w.do("transition", cid=cid, type=key, trim=True)
                    w.use(what)
                    assert w.p.tl.model_dump() != before or what.startswith("afade"), name
                    w._history("undo")


def test_drop_title_effect_and_transition(win, monkeypatch):
    w, tv = win, win.tv
    monkeypatch.setattr(edits, "handles", lambda *_: 0)          # altfel întreabă Trim / Cancel
    R, x = rows(tv), lambda t: int(tv.x(t))
    _drop(tv, mime("title|Text+"), QPoint(x(.5), R["V3"][0] + 5))
    assert w.p.tl.texts[0].text == "Custom Title" and tv.sel == ("title", w.p.tl.texts[0].id)
    _drop(tv, mime("fx|glow"), QPoint(x(.3), R["V1"][0] + 30))
    assert w.p.tl.clips[0].ofx[0].type == "glow" and w.inspector.tab == "Effects"
    _drop(tv, mime("trans|wipeleft"), QPoint(x(1.02), R["V1"][0] + 10))
    assert w.p.tl.clips[1].transition.type == "wipeleft" and tv.sel == ("trans", "c1") and w.inspector.tab == "Transition"
    w._delete()
    assert w.p.tl.clips[1].transition is None and len(w.p.tl.clips) == 2


def test_title_moves_trims_and_retypes(win):
    w, tv = win, win.tv
    w.player.seek(0)
    w.use("title|Text")
    i = w.p.tl.texts[0].id
    end = w.p.tl.texts[0].end
    y = rows(tv)["V3"][0] + 6
    x = lambda t: int(tv.x(t))  # noqa: E731
    QTest.mousePress(tv, Qt.MouseButton.LeftButton, pos=QPoint(x(end) - 2, y))
    QTest.mouseMove(tv, QPoint(x(end) - 30, y))
    QTest.mouseMove(tv, QPoint(x(1.3), y))
    QTest.mouseRelease(tv, Qt.MouseButton.LeftButton, pos=QPoint(x(1.3), y))
    assert w.p.tl.texts[0].end == pytest.approx(1.3, abs=.05)
    w.inspector.box.setPlainText("Salut")
    assert w.player.tl.texts[0].text == "Salut" and w.p.tl.texts[0].text == "Basic Title"      # întâi se vede, apoi se salvează
    wait_for(lambda: w.p.tl.texts[0].text == "Salut", 3000)
    assert w.inspector.i == i


def test_inspector_rows_write_and_keyframe(win):
    w = win
    w.tv.pick([("clip", "c0")])
    sect = w.inspector.sections[0]
    zoom = next(r for r in sect.rows if r.paths == ["xf.zoom_x", "xf.zoom_y"])
    w.player.seek(.2)
    zoom.key.hit.emit()
    w.player.seek(.8)
    w.inspector.send({"xf.zoom_x": 2.0}, False)
    assert P.value(w.player.tl.clips[0], "xf.zoom_y", .8) == 2 and P.value(w.p.tl.clips[0], "xf.zoom_x", .8) == 1
    w.inspector.send({"xf.zoom_x": 2.0}, True)
    a = w.p.tl.clips[0].xf.anim
    assert [r["v"] for r in a["zoom_x"]] == [1, 2] and [r["v"] for r in a["zoom_y"]] == [1, 2]
    assert zoom.key.state == 2
    zoom.key.jump.emit(-1)
    assert w.player.t == pytest.approx(.2, abs=.03)
    tr = w.keys.track
    assert len(tr._dots()) == 4
    tr.sel = ("xf.zoom_x", a["zoom_x"][1]["t"])
    assert tr.delete_selected() and len(w.p.tl.clips[0].xf.anim["zoom_x"]) == 1
    w.inspector.reset(["xf.zoom_x", "xf.zoom_y"])
    assert not w.p.tl.clips[0].xf.anim


def test_keyframe_panel_mouse(win):
    w = win
    w._low(w.keys)
    w.tv.pick([("clip", "c0")])
    for t, v in ((.1, 0), (.7, 100)):
        w.player.seek(t)
        w.do("param", fn="key", kind="clip", i="c0", paths=["xf.opacity"], t=t, on=True)
        w.do("param", fn="put", kind="clip", i="c0", values={"xf.opacity": v / 100}, t=t)
    tr = w.keys.track
    q = next(q for p, r, q, _ in tr._dots() if r["t"] > .5)
    to = QPoint(int(tr._px(.4)), int(q.y()))
    QTest.mousePress(tr, Qt.MouseButton.LeftButton, pos=q.toPoint())
    QTest.mouseMove(tr, to)
    QTest.mouseRelease(tr, Qt.MouseButton.LeftButton, pos=to)
    assert w.p.tl.clips[0].xf.anim["opacity"][1]["t"] == pytest.approx(.4, abs=.05)


def test_viewer_handles_move_scale_and_rotate(win):
    w = win
    w.player.seek(.5)
    w.tv.pick([("clip", "c0")])
    v = w.ev.view
    assert v.box and v.box["kind"] == "xf"
    r = v.image_rect()
    c = r.center().toPoint()
    QTest.mousePress(v, Qt.MouseButton.LeftButton, pos=c)
    QTest.mouseMove(v, c + QPoint(int(r.width() / 4), 0))
    QTest.mouseRelease(v, Qt.MouseButton.LeftButton, pos=c + QPoint(int(r.width() / 4), 0))
    assert w.p.tl.clips[0].xf.params["pos_x"] == pytest.approx(.25, abs=.02)
    w.use("title|Text")
    assert v.box["kind"] == "txt" and v.box["ext"][0] > 50


def test_track_buttons_and_multi_select(win):
    w, tv = win, win.tv
    y, h = rows(tv)["A1"]
    b = dict(tv._buttons("A1", y, h))
    QTest.mouseClick(tv, Qt.MouseButton.LeftButton, pos=b["M"].center().toPoint())
    assert w.p.tl.mix["A1"]["mute"] and w.p.tl.gain("A1") is None
    y, h = rows(tv)["V1"]
    QTest.mouseClick(tv, Qt.MouseButton.LeftButton, pos=QPoint(int(tv.x(.3)), y + 40))
    QTest.mouseClick(tv, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, QPoint(int(tv.x(1.5)), y + 40))
    assert set(tv.picked()) == {("clip", "c0"), ("clip", "c1")}
    w.do("enable", items=w.items())
    assert all(c.off for c in w.p.tl.clips)


def test_clipboard_markers_and_ranges(win):
    w = win
    w.tv.pick([("clip", "c0")])
    w.do("effect_add", kind="clip", i="c0", fx="blur")
    w.copy()
    w.player.seek(w.player.dur)
    w.paste()
    assert len(w.p.tl.clips) == 3 and w.p.tl.clips[-1].ofx[0].type == "blur"
    w.do("paste_attributes", src=w.attrs, items=[("clip", "c1")], names=["Plugins (efecte)"])
    assert w.p.tl.clip("c1").ofx[0].type == "blur"
    w.player.seek(.4)
    w.add_marker()
    assert w.p.tl.markers[0].t == pytest.approx(.4)
    w.to_marker(1)
    w.drop_marker()
    assert not w.p.tl.markers
    d = w.p.tl.duration
    w.player.seek(.5)
    w.mark(0)
    w.player.seek(1.0)
    w.mark(1)
    w.delete_range()
    assert w.p.tl.duration == pytest.approx(d - .54, abs=.05) and w.tv.span == [None, None]


@pytest.mark.parametrize("what", ["overwrite", "replace", "insert", "place", "append"])
def test_put_in(win, what):
    w = win
    d = w.p.tl.duration
    w.player.seek(.5)
    w._from_source(what, "a0", 0, .4)
    e = {"overwrite": d, "replace": d, "place": d}.get(what, d + .4)
    assert w.p.tl.duration == pytest.approx(e, abs=.05)


def test_transition_keeps_length_when_there_are_handles(proj):
    edits.trim(proj, "c0", "out", -.4)
    edits.trim(proj, "c1", "in", .4)
    d = proj.tl.duration
    edits.transition(proj, "c1", "fade", .5)
    assert edits.handles(proj, "c1", .5) >= 0 and proj.tl.duration == pytest.approx(d, abs=.02)
    edits.transition(proj, "c1", duration=.3)
    assert proj.tl.duration == pytest.approx(d, abs=.02) and proj.tl.clips[1].transition.duration == .3
    edits.transition(proj, "c1")
    assert proj.tl.duration == pytest.approx(d, abs=.02) and proj.tl.clips[1].transition is None


def test_fusion_graph_wiring(win):
    w = win
    w.player.seek(.3)
    w.go("Fusion")
    g = w.fusion.graph
    g.act("add", "blur")
    g.act("add", "window")          # elipsa pe blur: original + blur doar în mască
    kinds = {n.type for n in w.p.tl.clips[0].fusion.nodes}
    assert kinds == {"in", "out", "blur", "merge", "window"}
    m = next(n.id for n in w.p.tl.clips[0].fusion.nodes if n.type == "merge")
    assert {e.port for e in w.p.tl.clips[0].fusion.edges if e.dst == m} == {"bg", "fg", "mask"}
    g.sel = m
    g.act("add", "text")
    assert w.fusion.inspector.node == g.sel and w.fusion.inspector.sections
    w.fusion.inspector.send({f"fus.{g.sel}.size": 20.0}, True)
    assert P.value(w.p.tl.clips[0], f"fus.{g.sel}.size", 0) == 20
    wait_for(lambda: w.fusion.pics[2].img is not None, 15000)
    g.act("delete")
    assert "text" not in {n.type for n in w.p.tl.clips[0].fusion.nodes}


@pytest.mark.parametrize("kind", [k for _, ks in fp.MENU for k in ks])
def test_fusion_tools_all_connect(kind):
    from vedit.nodes import check_graph
    from vedit.timeline import NodeGraph

    g = fp.empty()
    a = fp.add(g, "blur", "in")
    fp.add(g, kind, a)
    n = NodeGraph.model_validate(g)
    check_graph(n.nodes, n.edges)
    seen, todo = set(), ["out"]              # tot ce s-a pus ajunge la ieșire
    while todo:
        i = todo.pop()
        seen.add(i)
        todo += [e["src"] for e in g["edges"] if e["dst"] == i]
    assert seen == {x["id"] for x in g["nodes"]}


def test_fairlight_loudness_and_mixer(win):
    w = win
    w.go("Fairlight")
    wait_for(lambda: not w.lib.pending)
    from vedit.app.fairlight import loudness

    r = loudness(w.lib, w.player.tl, w.player.starts, w.player.dur)
    assert -70 < r["True Peak"] < 6
    w.fair.mixer.live("A1", -12.0, False)
    assert w.player.tl.gain("A1") == -12 and w.p.tl.gain("A1") == 0
    w.fair.mixer.live("A1", -12.0, True)
    assert w.p.tl.gain("A1") == -12 and w.fair.mixer.strips["A1"].fader.db == -12


def test_cut_page_keeps_playhead_still(win):
    w = win
    w.go("Cut")
    qwait(30)
    x = w.tv_cut.x(w.player.t)
    w.player.seek(1.2)
    assert w.tv_cut.x(w.player.t) == pytest.approx(x, abs=1)


def test_generator_lands_on_timeline(win):
    w = win
    n = len(w.p.tl.clips)
    w.use("gen|SMPTE Color Bar", ("V1", ""), w.player.dur)
    wait_for(lambda: len(w.p.tl.clips) == n + 1, 60000)
    assert w.p.tl.clips[-1].duration == 5


def test_no_two_actions_share_a_key_on_a_page(win):
    for page in win.widgets:
        win.go(page)
        seen = {}
        for a, _ in win.actions_:
            for k in a.shortcuts() if a.isEnabled() else ():
                assert k.toString() not in seen, (page, k.toString(), a.text(), seen.get(k.toString()))
                seen[k.toString()] = a.text()
