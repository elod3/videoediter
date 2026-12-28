"""Aplicația Qt: operațiile de montaj, redarea și potrivirea viewer ↔ randare. Fără ecran, testele de placă video se sar."""
import os
import sys

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")
os.environ["VEDIT_APP_MUTE"] = "1"
os.environ.pop("WAYLAND_DISPLAY", None)              # niciodată pe ecranul omului
if not os.environ.get("VEDIT_TEST_GL"):              # `VEDIT_TEST_GL=1 xvfb-run pytest` probează și placa video
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
elif sys.platform.startswith("linux"):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from vedit import grade  # noqa: E402
from vedit.app import edits, nodesview as nv  # noqa: E402
from vedit.project import Project  # noqa: E402



def qwait(ms):
    """`QTest.qWait` ține GIL-ul și înfometează firul de cadre; bucla asta îl lasă să lucreze, ca app.exec()."""
    from PySide6.QtWidgets import QApplication
    import time
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.002)


def wait_for(ok, ms=20000):
    for _ in range(ms // 20):
        if ok():
            return
        qwait(20)
    raise AssertionError("n-a venit la timp")


GL = pytest.mark.skipif(not os.environ.get("VEDIT_TEST_GL"), reason="cere VEDIT_TEST_GL=1 și un ecran virtual")


@pytest.fixture
def proj(vhome, talking_video):
    p = Project("app")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 1)
    p.add_clip("a0", 1, 2)
    return p


def test_split_trim_move_delete_undo(proj):
    p = proj
    new = edits.split(p, 0.5)
    assert [c.id for c in p.tl.clips] == ["c0", new, "c1"] and p.tl.duration == pytest.approx(2, abs=.05)
    edits.trim(p, "c0", "out", -0.2)
    assert p.tl.clip("c0").src_out == pytest.approx(0.3)
    edits.trim(p, "c0", "in", -5)
    assert p.tl.clip("c0").src_in == 0
    edits.move(p, "c1", 0)
    assert p.tl.clips[0].id == "c1"
    edits.delete(p, "clip", "c1")
    assert [c.id for c in p.tl.clips] == ["c0", new]
    p.undo()
    assert p.tl.clips[0].id == "c1"
    assert edits.split(p, 0.02) is None          # o bucată sub 0,1 s nu se taie


def test_broll_from_pool_and_between_tracks(proj):
    p = proj
    b = edits.place(p, "a0", 0.5, 0.2, 1.2)
    assert (p.tl.broll[0].start, p.tl.broll[0].src_in, p.tl.broll[0].duration) == (.5, .2, pytest.approx(1))
    edits.move(p, "c1", 0)                                  # stătea peste tăietură: rămâne peste cadrul de la care începea
    assert [x.id for x in p.tl.broll] == [b] and p.tl.broll[0].start == pytest.approx(1.5, abs=.05)
    c = edits.lower(p, b, 0)
    assert p.tl.clips[0].id == c and not p.tl.broll
    edits.lift(p, c, 0.4)
    assert len(p.tl.clips) == 2 and p.tl.broll[0].start == pytest.approx(.4, abs=.05)
    n = edits.append(p, "a0", None, 0.5, 0.9)
    assert (p.tl.clips[-1].id, p.tl.clips[-1].src_in, p.tl.clips[-1].src_out) == (n, .5, .9)


def _drop(w, mime, pos):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtWidgets import QApplication

    a = Qt.DropAction.CopyAction
    e = QDragEnterEvent(pos, a, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(w, e)
    assert e.isAccepted()
    QApplication.sendEvent(w, QDropEvent(QPointF(pos), a, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))


def test_drag_and_drop(win, talking_video, tmp_path):
    """Un fișier din afară lăsat pe timeline intră și în proiect, și în montaj; din Media Pool merge pe V1 sau pe V2."""
    import shutil

    from PySide6.QtCore import QMimeData, QUrl

    from vedit.app.timelineview import asset_mime

    w, tv = win, win.tv
    rows = {n: y + h // 2 for n, y, h in tv._tracks()}
    new = shutil.copy(talking_video, tmp_path / "altul cu spațiu.mp4")
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(new))])
    _drop(tv, m, QPoint(int(tv.x(1.9)), rows["V1"]))
    assert len(w.p.s.assets) == 2 and w.p.tl.clips[-1].asset == "a1" and len(w.p.tl.clips) == 3
    _drop(tv, m, QPoint(int(tv.x(0)), rows["V1"]))
    assert len(w.p.s.assets) == 2 and w.p.tl.clips[0].asset == "a1"      # același fișier nu intră de două ori în Media Pool
    _drop(tv, asset_mime("a0", 0.2, 0.8), QPoint(int(tv.x(0.5)), rows["V2"]))
    assert w.p.tl.broll[0].src_in == .2 and w.p.tl.broll[0].duration == pytest.approx(.6)
    assert tv.ghost is None


def test_patch_rejects_bad_values_and_rolls_back(proj):
    edits.patch(proj, "c0", crop={"zoom": 1.5}, volume_db=-6)
    assert proj.tl.clip("c0").crop.zoom == 1.5 and proj.tl.clip("c0").crop.cx == 0.5
    with pytest.raises(ValueError):
        edits.patch(proj, "c0", speed="x")
    assert proj.tl.clip("c0").speed == 1


def test_node_graph_operations(proj):
    g = nv.graph_of(proj.tl.clip("c0"))
    assert nv.is_empty(g) and nv.chain(g) == ["g1"]
    a = nv.insert_after(g, "g1", params={"sat": 0})
    b = nv.insert_after(g, "g1", "blur")
    assert nv.chain(g) == ["g1", b, a]
    stages, owner, off = nv.live_stages(g)
    assert len(stages) == 1 and owner == [[a]] and off == ["Blur"]
    nv.remove(g, b)
    assert nv.chain(g) == ["g1", a]
    edits.set_nodes(proj, {"c0": g})
    assert Project("app").tl.clip("c0").nodes.nodes[-1].params == {"sat": 0}


@pytest.fixture
def win(proj, monkeypatch):
    from vedit.app.main import Main, make_app

    make_app(["t"])
    w = Main()
    w.resize(1400, 860)
    w.show()
    w.open("app")
    wait_for(lambda: not w.lib.pending, 20000)
    qwait(150)
    yield w
    w.close()


def test_window_timeline_with_mouse(win):
    w, tv = win, win.tv
    rows = {n: y + h // 2 for n, y, h in tv._tracks()}
    x = lambda t: int(tv.x(t))  # noqa: E731
    w.b_blade.click()
    QTest.mouseClick(tv, Qt.MouseButton.LeftButton, pos=QPoint(x(0.5), rows["V1"]))
    assert len(w.p.tl.clips) == 3
    w.b_sel.click()
    QTest.mouseClick(tv, Qt.MouseButton.LeftButton, pos=QPoint(x(0.25), rows["V1"]))
    assert tv.sel == ("clip", "c0") and w.inspector.cid == "c0"
    w._delete()
    assert len(w.p.tl.clips) == 2
    w._history("undo")
    assert len(w.p.tl.clips) == 3
    d = w.p.tl.duration
    QTest.mousePress(tv, Qt.MouseButton.LeftButton, pos=QPoint(x(d) - 2, rows["V1"]))
    QTest.mouseMove(tv, QPoint(x(d) - 40, rows["V1"]))
    QTest.mouseMove(tv, QPoint(x(d - 0.3), rows["V1"]))
    QTest.mouseRelease(tv, Qt.MouseButton.LeftButton, pos=QPoint(x(d - 0.3), rows["V1"]))
    assert w.p.tl.duration == pytest.approx(d - 0.3, abs=0.05)


def test_wheel_drag_is_one_undo_step(win):
    w = win
    w.go("Color")
    qwait(50)
    disc, n = w.color.prim.wheels[2].disc, len(w.p.s.history)
    c = disc.rect().center()
    QTest.mousePress(disc, Qt.MouseButton.LeftButton, pos=c)
    for k in (8, 16, 24):
        QTest.mouseMove(disc, c + QPoint(-k // 4, -k))
    QTest.mouseRelease(disc, Qt.MouseButton.LeftButton, pos=c + QPoint(-6, -24))
    p = next(n for n in w.p.tl.clip(w.cur).nodes.nodes if n.type == "grade").params
    assert p["gain_r"] > 1 and p["gain_b"] < 1 and len(w.p.s.history) == n + 1
    w._history("undo")
    assert w.p.tl.clip(w.cur).nodes is None and w.color.params() == {}


def test_wheel_is_geared_like_resolve(win):
    """24 px pe roată = ~0,1 pe canal, iar punctul abia se mișcă; inelul mută masterul; mânerele schimbă fereastra."""
    from PySide6.QtCore import QPointF

    w = win
    w.go("Color")
    qwait(50)
    disc = w.color.prim.wheels[2].disc
    c = disc.rect().center()
    QTest.mousePress(disc, Qt.MouseButton.LeftButton, pos=c)
    QTest.mouseMove(disc, c + QPoint(0, -24))
    QTest.mouseRelease(disc, Qt.MouseButton.LeftButton, pos=c + QPoint(0, -24))
    p = w.color.params()
    assert .03 < p["gain_r"] - 1 < .2 and np.hypot(*disc.xy) * .3 < .15
    before = p.get("gain_y", 1)
    _, r = disc._geo()
    edge = lambda a: c + QPoint(int(r * 1.16 * np.cos(np.deg2rad(a))), int(r * 1.16 * np.sin(np.deg2rad(a))))  # noqa: E731
    QTest.mousePress(disc, Qt.MouseButton.LeftButton, pos=edge(-90))
    QTest.mouseRelease(disc, Qt.MouseButton.LeftButton, pos=edge(-45))
    assert w.color.params()["gain_y"] - before == pytest.approx(.25, abs=.06)
    w.color.tabs["Window"].click()
    w.color.change({"w_shape": "circle"}, True)
    v = w.cv.view
    v.window_params = dict(w.color.params())
    H = dict((k, q) for k, q in v._handles(v.image_rect()))
    for kind, key in (("w", "w_w"), ("soft", "w_soft"), ("rot", "w_rot")):
        old, q = float(grade.val(w.color.params(), key)), dict(v._handles(v.image_rect()))[kind]
        QTest.mousePress(v, Qt.MouseButton.LeftButton, pos=q.toPoint())
        QTest.mouseRelease(v, Qt.MouseButton.LeftButton, pos=(q + QPointF(14, 14)).toPoint())
        assert float(grade.val(w.color.params(), key)) != old, kind
    assert set(H) == {"move", "rot", "wh", "w", "h", "soft"}
    qwait(250)
    assert w.color.node in w.color.nodes.pics


def test_agent_changes_are_picked_up_not_overwritten(win):
    q = Project("app")
    q.trim_clip("c0", src_out=0.6)
    win.do("patch", cid="c1", volume_db=-10)
    s = Project("app").tl
    assert s.clip("c0").src_out == pytest.approx(0.6) and s.clip("c1").volume_db == -10


def test_playback_moves_and_stops_at_end(win):
    seen = []
    win.player.frame.connect(lambda f: seen.append(f.t))
    win.player.play()
    wait_for(lambda: not win.player.playing, 6000)
    assert win.player.t >= win.player.dur - 0.1
    assert len(seen) > 8, len(seen)               # pe o mașină încărcată se sar cadre, nu se întârzie sunetul
    assert seen[:-1] == sorted(seen[:-1])        # la capăt se așază pe ultimul cadru întreg


def test_deliver_renders_the_open_project(win):
    w = win
    w.go("Color")
    w.color.change({"sat": 0}, True)
    w.go("Deliver")
    w.r_name.setText("proba")
    w.render_now()
    assert w.rendering and not w.r_go.isEnabled()
    for _ in range(600):
        if not w.rendering:
            break
        qwait(50)
    assert w.r_info.text().startswith("Gata"), w.r_info.text()
    assert (w.p.dir / "renders" / "proba.mp4").stat().st_size > 1000


@GL
def test_viewer_matches_export(win):
    """Aceeași imagine pe placa video și prin ffmpeg: două noduri, cu fereastră rotită și qualifier."""
    import cv2

    w = win
    w.go("Color")
    w.color.change({"gain_r": 1.15, "contrast": 1.25, "sat": 65, "temp": 600}, True)
    w.color.node_action("add", w.color.node)
    w.color.change({"w_shape": "circle", "w_rot": 25, "w_w": .5, "w_h": .25, "sat": 0, "q_on": 1, "q_hw": .8, "q_sl": .05}, True)
    got = []
    w.cv.view.graded.connect(lambda x: got.append(x.copy()))
    w.player.seek(0.2)     # 0,5 s cade între două cadre de 25 fps
    qwait(700)
    a = got[-1].astype(np.float32)
    H, W = a.shape[:2]
    jpg = w.p.clip_frame(w.cur, 0.2, max_side=max(W, H))
    b = cv2.cvtColor(cv2.imdecode(np.frombuffer(jpg, np.uint8), 1), cv2.COLOR_BGR2RGB).astype(np.float32)
    blur = lambda z: cv2.GaussianBlur(z, (0, 0), 3)  # noqa: E731  (proxy-ul și JPEG-ul diferă doar în detaliul fin)
    d = np.abs(blur(a) - blur(cv2.resize(b, (W, H))))
    assert w.cv.view.gl_error == "" and d.mean() < 2, d.mean()


@GL
def test_live_lut_equals_math(win):
    v, x = win.cv.view, (np.random.default_rng(1).random((90, 160, 3)) * 255).astype(np.uint8)
    from vedit.app.media import Frame

    p = {"gamma_b": .1, "contrast": 1.3, "w_shape": "linear", "w_w": .6, "w_h": .2, "w_rot": -30, "w_soft": .5, "inv": 1}
    win.go("Color")
    qwait(100)
    win.exact_timer.stop()
    win.player.frame.disconnect()
    got = []
    v.graded.connect(lambda z: got.append(z.copy()))
    v.set_stages([(grade.bake([p], 65), p)])
    v.set_frame(Frame(0, None, x))
    qwait(200)
    f = x.astype(np.float32) / 255
    k = (1 - grade.window(160, 90, p))[..., None]
    want = f + (np.clip(grade.apply(f, p), 0, 1) - f) * k
    assert np.abs(got[-1] / 255 - want).max() < 0.02
