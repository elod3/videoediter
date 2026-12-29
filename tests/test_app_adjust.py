"""Adjustment Clip, EQ / Dynamics și Record, prin fereastră."""
import cv2
import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from test_app import GL, proj, qwait, wait_for, win  # noqa: E402, F401
from vedit import trackfx  # noqa: E402
from vedit.app.channel import join_take  # noqa: E402


def put(w):
    w.go("Edit")
    w.player.seek(.2)
    qwait(60)
    w.use("adjust|")
    b = w.p.tl.broll[-1]
    assert b.adjust and w.sel == ("broll", b.id)
    return b.id


def test_adjustment_from_library_moves_and_grades(win):  # noqa: F811
    w = win
    i = put(w)
    w.do("effect_add", kind="broll", i=i, fx="invert")
    b = w.p.tl.broll[-1]
    s0, d0 = b.start, b.duration
    w.do("broll_change", bid=i, edge="out", dt=-.2)
    w.do("broll_change", bid=i, edge="in", dt=-.1)              # fără fișier, se poate lungi și în stânga
    b = w.p.tl.broll[-1]
    assert abs(b.start - (s0 - .1)) < 1e-6 and abs(b.duration - (d0 - .1)) < 1e-6 and b.src_in >= 0
    w.player.seek(b.start + .1)
    qwait(60)
    w.go("Color")
    qwait(60)
    assert w.color.cid == i
    w.color.change({"sat": 0}, True)
    assert w.p.tl.broll[-1].nodes and not w.p.tl.clip(w.cur).nodes
    w.page_tv().pick([("clip", w.cur)])
    qwait(30)
    assert w.color.cid == w.cur
    w.go("Edit")
    wait_for(lambda: w.lib.cache.find("adjust", i, w.player.t) is not None, 25000)
    w._undo() if hasattr(w, "_undo") else None


def test_adjustment_cache_equals_export(win):  # noqa: F811
    w = win
    i = put(w)
    w.do("effect_add", kind="broll", i=i, fx="invert")
    t = w.p.tl.broll[-1].start + .3
    wait_for(lambda: w.lib.cache.find("adjust", i, t) is not None, 25000)
    from vedit.app.media import Composer

    c = Composer(w.lib)
    f = c.frame(w.player.tl, w.player.starts, t)
    c.close()
    b = cv2.cvtColor(cv2.imread(w.p.frame_at(t, "cmp")), cv2.COLOR_BGR2RGB)
    b = cv2.resize(b, f.base.shape[1::-1], interpolation=cv2.INTER_AREA)
    assert f.graded and np.abs(cv2.GaussianBlur(f.base.astype(np.float32) - b, (0, 0), 3)).mean() < 4


@GL
def test_adjustment_color_viewer_equals_export(win):  # noqa: F811
    w = win
    i = put(w)
    w.color.change({"gain_r": 1.3}, True)
    w.player.seek(w.p.tl.broll[-1].start + .3)
    w.go("Color")
    w.page_tv().pick([("broll", i)])
    qwait(60)
    w.color.change({"sat": 10, "gain_b": 1.3}, True)
    got = []
    w.cv.view.graded.connect(lambda x: got.append(x.copy()))
    qwait(900)
    a = got[-1].astype(np.float32)
    b = cv2.cvtColor(cv2.imread(w.p.frame_at(w.player.t, "cmp")), cv2.COLOR_BGR2RGB)
    b = cv2.resize(b, a.shape[1::-1], interpolation=cv2.INTER_AREA).astype(np.float32)
    assert np.abs(cv2.GaussianBlur(a - b, (0, 0), 3)).mean() < 3


def test_eq_and_dynamics_windows(win):  # noqa: F811
    w = win
    w.go("Fairlight")
    m = w.fair.mixer
    QTest.mouseClick(m.strips["A1"].eq, Qt.MouseButton.LeftButton)
    q = m.windows["eq", "A1"]
    c = q.pic
    a = QPoint(round(np.log(400 / 20) / np.log(1000) * c.width()), c.height() // 2)
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(c, a - QPoint(0, 30))
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=a - QPoint(0, 40))
    row = w.p.tl.mix["A1"]
    assert row["eq"] and row["eq_1g"] > 3 and m.strips["A1"].eq.row == row
    before = w.lib.mix(w.player.tl.model_copy(update={"mix": {}}), w.player.starts, 0, 9600, "x").astype(np.float32)
    after = w.lib.mix(w.player.tl, w.player.starts, 0, 9600, "x").astype(np.float32)
    if np.abs(before).max() > 50:
        assert np.abs(before - after).max() > 1
    m.open("dyn", "A1", "Audio 1")
    m.windows["dyn", "A1"].sw["comp"].setChecked(True)
    assert "acompressor" in trackfx.chain(w.p.tl.mix["A1"])
    q.sw["eq"].setChecked(False)
    assert "equalizer" not in trackfx.chain(w.p.tl.mix["A1"])


def test_record_puts_voice_on_a3(win, monkeypatch):  # noqa: F811
    from vedit.app import channel

    monkeypatch.setattr(channel.Recorder, "start", lambda self: "microfon de probă")
    monkeypatch.setattr(channel.Recorder, "stop", lambda self: (np.sin(np.arange(24000) / 20) * 9000).astype(np.int16))
    w = win
    w.go("Fairlight")
    w.player.seek(.2)
    w.record()
    assert w.fair.rec.isChecked() and w._rec
    w.record()
    n = w.p.tl.narration
    assert n and abs(n.start - .2) < .05 and abs(w.p.s.assets[n.asset].duration - .5) < .05 and w._rec is None


def test_second_take_replaces_only_its_span():
    old, new = np.full(48000, 5, np.int16), np.full(24000, 9, np.int16)
    x, at = join_take(old, 1.0, new, 1.25)
    assert at == 1.0 and len(x) == 48000 and x[0] == 5 and x[20000] == 9 and x[-1] == 5
    x, at = join_take(old, 1.0, new, .0)
    assert at == 0 and len(x) == 96000 and x[0] == 9 and x[30000] == 0 and x[-1] == 5
