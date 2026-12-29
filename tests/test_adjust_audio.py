"""Adjustment Clip (efecte, culoare, transformare peste tot ce e dedesubt) și EQ / Dynamics pe piste."""
import subprocess

import cv2
import numpy as np
import pytest

from vedit import trackfx
from vedit.ff import ffmpeg_bin
from vedit.project import Project
from vedit.timeline import BRoll, Clip, Node, NodeGraph, Xform


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.setenv("VEDIT_HOME", str(tmp_path / "home"))
    src = tmp_path / "s.mp4"
    subprocess.run([ffmpeg_bin(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=4", "-f", "lavfi", "-i", "aevalsrc=0.5*sin(2*PI*100*t)|0.5*sin(2*PI*5000*t):s=48000:d=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "8", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", str(src)], check=True)
    p = Project("t")
    a = p.add_asset(str(src)).split(":")[0]
    with p.edit() as tl:
        tl.width, tl.height, tl.fps = 320, 180, 25
        tl.clips = [Clip(id="c0", asset=a, src_in=0, src_out=2), Clip(id="c1", asset=a, src_in=2, src_out=4)]
    return p


def shot(p, t):
    return cv2.resize(cv2.imread(p.frame_at(t, "x")), (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32)


def test_adjustment_covers_only_its_span(proj):
    p = proj
    before = {t: shot(p, t) for t in (.5, 1.5, 2.5, 3.6)}
    with p.edit() as tl:
        tl.broll = [BRoll(id="b0", asset="", src_in=0, start=1, duration=2, ofx=[Node(id="e1", type="invert")])]
    after = {t: shot(p, t) for t in before}
    for t in (.5, 3.6):
        assert np.abs(after[t] - before[t]).mean() < 1.5
    for t in (1.5, 2.5):                                  # peste tăietura dintre cele două clipuri
        assert np.abs(after[t] - (255 - before[t])).mean() < 8, t
    assert "ADJUSTMENT" in p.tl.view() and not p.missing_refs(p.tl)


def test_adjustment_color_and_zoom(proj):
    p = proj
    plain = shot(p, 1.5)
    g = NodeGraph.model_validate({"nodes": [{"id": "in", "type": "in"}, {"id": "n1", "type": "grade", "params": {"sat": 0}}, {"id": "out", "type": "out"}],
                                  "edges": [{"src": "in", "dst": "n1"}, {"src": "n1", "dst": "out"}]})
    with p.edit() as tl:
        tl.broll = [BRoll(id="b0", asset="", src_in=0, start=1, duration=2, nodes=g)]
    x = shot(p, 1.5)
    assert np.ptp(x, axis=2).mean() < 4 < np.ptp(plain, axis=2).mean()
    with p.edit() as tl:
        tl.broll[0].nodes, tl.broll[0].xf = None, Xform(params={"zoom_x": 2, "zoom_y": 2})
    want = cv2.resize(plain[45:135, 80:240], (320, 180))
    assert np.abs(cv2.GaussianBlur(shot(p, 1.5) - want, (0, 0), 2)).mean() < 6


def tone(x, f):
    t = np.arange(len(x)) / 48000
    return 2 * abs((x * np.exp(-2j * np.pi * f * t)).mean())


ROW = {"eq": True, "eq_log": -12, "eq_lof": 200, "eq_hig": 6, "eq_hif": 3000}


def test_eq_curve_matches_the_filter():
    pytest.importorskip("av")
    t = np.arange(48000) / 48000
    for f in (60, 200, 1000, 3000, 9000):
        x = np.repeat((.1 * np.sin(2 * np.pi * f * t))[:, None], 2, 1).astype(np.float32)
        got = 20 * np.log10(tone(trackfx.Stream(trackfx.chain(ROW)).run(x)[24000:, 0], f) / .1)
        assert abs(got - trackfx.response(ROW, [f])[0]) < .15, f


def test_stream_blocks_equal_one_piece():
    pytest.importorskip("av")
    rng = np.random.default_rng(1)
    x = (rng.normal(0, .15, (48000, 2)) * np.linspace(0, 2, 48000)[:, None]).astype(np.float32)
    spec = trackfx.chain({**ROW, "comp": True, "c_th": -24, "gate": True})
    a, s = trackfx.Stream(spec).run(x), trackfx.Stream(spec)
    b = np.concatenate([s.run(x[k:k + 1500]) for k in range(0, len(x), 1500)])
    assert a.shape == b.shape == x.shape and np.abs(a - b).max() < 1e-4
    assert trackfx.chain({"db": -3}) == "" and trackfx.chain(None) == ""


def test_eq_and_fader_in_export(proj, tmp_path):
    p = proj

    def pcm():
        out = p.render(preview=True)
        path = next(str(f) for f in sorted(p.dir.rglob("*.mp4"), key=lambda f: f.stat().st_mtime)[::-1])
        raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", "48000", "-"], capture_output=True).stdout
        assert out
        return np.frombuffer(raw, np.float32).reshape(-1, 2)[48000:144000]

    a = pcm()
    with p.edit() as tl:
        tl.mix = {"A1": {**ROW, "db": -4.0}}
    b = pcm()
    ratio = lambda x: 20 * np.log10(tone(x[:, 0], 100) / tone(x[:, 1], 5000))  # noqa: E731
    r = trackfx.response(ROW, [100, 5000])
    assert abs((ratio(b) - ratio(a)) - (r[0] - r[1])) < 1      # raportul nu depinde de normalizarea finală


def test_romanian_numbers_do_not_break_the_filters():
    pytest.importorskip("av")
    import locale

    was = locale.setlocale(locale.LC_NUMERIC)
    try:
        locale.setlocale(locale.LC_NUMERIC, "ro_RO.UTF-8")
    except locale.Error:
        pytest.skip("sistemul n-are localizarea ro_RO")
    try:
        assert trackfx.Stream(trackfx.chain({"eq": True, "eq_1g": 5.5})).run(np.zeros((480, 2), np.float32)).shape == (480, 2)
        assert locale.setlocale(locale.LC_NUMERIC) == "ro_RO.UTF-8"
    finally:
        locale.setlocale(locale.LC_NUMERIC, was)
