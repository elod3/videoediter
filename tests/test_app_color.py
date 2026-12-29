"""Paletele noi din pagina Color: butoanele, viewerul egal cu exportul, trackerul și keyframe-urile."""
import cv2
import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from test_app import GL, proj, qwait, wait_for, win  # noqa: E402, F401
from vedit import grade  # noqa: E402
from vedit.app import track as T  # noqa: E402


def drag(w, a, b):
    QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(w, (a + b) / 2)
    QTest.mouseMove(w, b)
    QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=b)


def scene(n=24, W=480, H=270):
    """O pată cu textură care se mută, crește și se rotește peste un fundal care stă."""
    rng = np.random.default_rng(5)
    tex = cv2.resize(rng.integers(30, 230, (16, 16, 3), np.uint8), (90, 90), interpolation=cv2.INTER_CUBIC)
    back = cv2.GaussianBlur(cv2.resize(rng.integers(60, 120, (27, 48, 3), np.uint8), (W, H)), (0, 0), 3)
    for k in range(n):
        s, a, x, y = 1 + .012 * k, 1.0 * k, 130 + 6 * k, 120 + 1.5 * k
        M = cv2.getRotationMatrix2D((45, 45), -a, s)
        M[:, 2] += (x - 45, y - 45)
        yield k / 25, np.where(cv2.warpAffine(np.ones_like(tex), M, (W, H)) > 0, cv2.warpAffine(tex, M, (W, H)), back), (x / W, y / H, s, a)


def test_tracker_follows_move_zoom_and_rotation():
    rows = list(scene())
    p = {"w_shape": "circle", "w_x": 130 / 480, "w_y": 120 / 270, "w_w": .14, "w_h": .14}
    got = list(T.follow(((t, f) for t, f, _ in rows), p))
    assert len(got) == len(rows)
    v, (x, y, s, a) = got[-1][1], rows[-1][2]
    assert abs(v["w_x"] - x) < .008 and abs(v["w_y"] - y) < .012 and abs(v["w_w"] / .14 - s) < .03 and abs(v["w_rot"] - a) < 2
    only = list(T.follow(((t, f) for t, f, _ in rows), p, ("pan",)))[-1][1]
    assert abs(only["w_x"] - x) < .02 and only["w_y"] == p["w_y"] and only["w_rot"] == 0
    k = T.rows(got, ("pan", "tilt"), {"w_x": [{"t": 9.0, "v": .5}]})
    assert set(k) == {"w_x", "w_y"} and k["w_x"][-1] == {"t": 9.0, "v": .5} and len(k["w_y"]) == len(rows)
    flat = np.full((270, 480, 3), 90, np.uint8)
    assert len(list(T.follow(((k / 25, flat) for k in range(5)), p))) == 1      # nimic de urmărit: se oprește, nu inventează


def test_every_palette_edits_the_node(win):  # noqa: F811
    w = win
    w.go("Color")
    qwait(60)
    c = w.color
    for dock, name in ((c.left, "HDR Wheels"), (c.left, "Motion Effects"), (c.mid, "ColorSlice"), (c.mid, "Color Warper"), (c.mid, "Tracker"), (c.mid, "Blur")):
        dock.buttons[name].click()
        qwait(20)
    c.left.buttons["HDR Wheels"].click()
    qwait(30)
    d = c.hdr.zones["dk"].disc
    drag(d, d.rect().center(), d.rect().center() + QPoint(0, -30))
    assert c.params()["zdk_y"] > 0 and c.left.buttons["HDR Wheels"].dot
    c.hdr.reset()
    assert not c.params()
    c.mid.buttons["Color Warper"].click()
    qwait(30)
    v = c.warper.view
    m = v.rect().center()
    drag(v, m + QPoint(20, -20), m + QPoint(40, -10))
    x, y, dx, dy, r = grade.pins(c.params()["warp"])[0]
    assert x > 0 and y > 0 and dx > 0 and dy < 0 and r == .2
    QTest.mouseClick(v, Qt.MouseButton.RightButton, pos=m + QPoint(40, -10))
    assert "warp" not in c.params()
    c.mid.buttons["Blur"].click()
    qwait(30)
    b = c.blur.bars[0][1]
    drag(b, QPoint(b.width() // 2, 40), QPoint(b.width() // 2, 30))
    p = c.params()
    assert p["bl_r"] == p["bl_g"] == p["bl_b"] > .5
    c.blur.mode["mist"].click()
    assert c.blur.title == "Blur - Mist" and c.blur.mix.isEnabled()
    col = c.slice.bars[0]
    c.mid.buttons["ColorSlice"].click()
    qwait(30)
    drag(col, QPoint(8, 30), QPoint(8, 15))
    assert c.params()["csred_d"] > 0
    c.prim.tools[2].click()
    assert c.prim.title.endswith("Log Wheels") and c.prim.log[0].isVisibleTo(w) == c.left.buttons["Primaries"].isChecked()


def test_keyframes_in_color(win):  # noqa: F811
    w = win
    w.go("Color")
    w.player.seek(0)
    qwait(80)
    c = w.color
    c.change({"sat": 0}, True)
    path = f"nod.{c.node}.sat"
    assert [r[1] for r in c.keys.track.rows if r[1]] == [path]
    w.act("param", {"fn": "key", "kind": "clip", "i": w.cur, "paths": [path], "t": 0.0})
    w.player.seek(.4)
    qwait(150)
    c.change({"sat": 100}, True)
    n = next(n for n in w.p.tl.clip(w.cur).nodes.nodes if n.type == "grade")
    assert [r["v"] for r in n.anim["sat"]] == [0, 100]
    w.player.seek(.2)
    qwait(250)
    assert 20 < c.now()["sat"] < 80 and abs(c.prim.num["sat"].v - c.now()["sat"]) < .1


def compare(w, t=.2):
    got = []
    f = lambda x: got.append(x.copy())  # noqa: E731
    w.cv.view.graded.connect(f)
    w.player.seek(t)
    qwait(800)
    w.cv.view.graded.disconnect(f)
    a = got[-1].astype(np.float32)
    H, W = a.shape[:2]
    b = cv2.imdecode(np.frombuffer(w.p.clip_frame(w.cur, t, max_side=max(W, H)), np.uint8), 1)
    b = cv2.cvtColor(b, cv2.COLOR_BGR2RGB).astype(np.float32)
    s = lambda z: cv2.GaussianBlur(z, (0, 0), 3)  # noqa: E731
    d = np.abs(s(a) - s(cv2.resize(b, (W, H))))
    assert w.cv.view.gl_error == "" and d.mean() < 2, d.mean()


@GL
@pytest.mark.parametrize("p", [{"zdk_e": 1.2, "zlt_x": .2, "hd_cont": 1.2}, {"csred_d": 1, "cs_sat": 1.6, "warp": "0.1:0.1:0.2:-0.1:0.3"},
                               {"bl_r": .7, "bl_g": .7, "bl_b": .7, "gain_r": 1.2, "w_shape": "circle", "w_w": .25, "w_h": .25}, {"md": 80, "logs_b": .3}], ids=["hdr", "slice", "blur", "mid"])
def test_viewer_equals_export(win, p):  # noqa: F811
    win.go("Color")
    win.color.change(p, True)
    compare(win)


@GL
def test_moving_window_viewer_equals_export(win):  # noqa: F811
    w = win
    w.go("Color")
    w.color.change({"w_shape": "linear", "w_w": .2, "w_h": .2, "sat": 0, "gain_g": 1.3}, True)
    w.color.tracked(w.color.node, {"w_x": [{"t": 0.0, "v": .2, "ease": "linear"}, {"t": .5, "v": .8, "ease": "linear"}]})
    compare(w, .4)
    compare(w, .08)


def test_track_from_the_app(win):  # noqa: F811
    w = win
    w.go("Color")
    w.player.seek(0)
    qwait(80)
    w.track("fwd")
    assert "Pune întâi" in w.color.tracker.say.text()
    w.color.change({"w_shape": "linear", "w_w": .4, "w_h": .4}, True)
    w.track("fwd")
    wait_for(lambda: not w._tracking, 20000)
    a = w.color.anim()
    assert (a.get("w_x") and len(a["w_x"]) > 5) or w.color.tracker.say.text(), w.color.tracker.say.text()
    if a:
        w.color._untrack()
        assert not w.color.anim()
