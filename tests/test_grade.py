"""Corectorul „grade”: valorile neutre, fiecare control, cheia, și potrivirea numpy ↔ ffmpeg pe randare reală."""
import numpy as np
import pytest

from vedit import grade
from vedit.ff import run
from vedit.nodes import compile_graph
from vedit.style import grab_frame
from vedit.timeline import NodeGraph

RAMP = np.repeat(np.linspace(0, 1, 101, dtype=np.float32)[:, None], 3, 1)


def graph(*params):
    ids = [f"g{i}" for i in range(len(params))]
    seq = ["in", *ids, "out"]
    return NodeGraph.model_validate({
        "nodes": [{"id": "in", "type": "in"}, {"id": "out", "type": "out"},
                  *({"id": i, "type": "grade", "params": p} for i, p in zip(ids, params))],
        "edges": [{"src": a, "dst": b} for a, b in zip(seq, seq[1:])]})


def test_defaults_are_identity():
    g = grade.grid(9)
    assert np.abs(grade.apply(g, {}) - g).max() < 1e-6
    assert grade.neutral({"pivot": 0.2, "sat": 50}) and not grade.neutral({"sat": 51})


def test_wheels_anchor_points():
    lift = grade.apply(RAMP, {f"lift_{c}": 0.1 for c in "yrgb"})
    assert lift[0, 0] == pytest.approx(0.2) and lift[-1, 0] == pytest.approx(1)
    gain = grade.apply(RAMP, {f"gain_{c}": 0.8 for c in "yrgb"})
    assert gain[0, 0] == 0 and gain[-1, 0] == pytest.approx(0.8)
    gam = grade.apply(RAMP, {f"gamma_{c}": 0.2 for c in "yrgb"})
    assert gam[0, 0] == 0 and gam[-1, 0] == pytest.approx(1) and gam[50, 0] > 0.55


def test_lum_mix_keeps_luma():
    x = np.full((1, 3), 0.5, np.float32)
    out = grade.apply(x, {"gain_r": 1.3})
    assert out[0, 0] > 0.55 and out[0, 1] < 0.5 and float((out @ grade.LUMA)[0]) == pytest.approx(0.5, abs=1e-4)
    free = grade.apply(x, {"gain_r": 1.3, "lummix": 0})
    assert free[0, 1] == pytest.approx(0.5)


@pytest.mark.parametrize("p", [{"shad": 100}, {"shad": -100}, {"high": 100}, {"high": -100}, {"contrast": 2},
                               {"contrast": 0.3}, {"shad": -100, "high": 100}, {"c_y": "0:0 0.2:0.1 0.8:0.9 1:1"}])
def test_tone_controls_stay_monotonic(p):
    y = grade.apply(RAMP, p)[:, 0]
    top = 1.4 if p.get("high", 0) > 0 else 1        # luminile urcate trec de alb, ca nodul următor să le poată recupera
    assert (np.diff(y) >= -1e-5).all() and y.min() >= -1e-5 and y.max() <= top + 1e-5


def test_temp_tint_direction():
    x = np.full((1, 3), 0.5, np.float32)
    warm, mag = grade.apply(x, {"temp": 1500})[0], grade.apply(x, {"tint": 50})[0]
    assert warm[0] > 0.5 > warm[2] and mag[1] < 0.5 < mag[0]
    assert np.isfinite(grade.apply(x, {"temp": -4000})).all()


def test_saturation_hue_and_hue_curves():
    red = np.array([[0.8, 0.2, 0.2]], np.float32)
    assert np.ptp(grade.apply(red, {"sat": 0})) < 1e-5
    assert np.abs(grade.apply(red, {"hue": 100}) - red).max() > 0.3
    only = {"hs": "0:0 0.1:0.5 0.9:0.5"}      # doar roșul își pierde culoarea
    assert np.ptp(grade.apply(red, only)) < 0.05
    green = red[:, [1, 0, 2]]
    assert np.abs(grade.apply(green, only) - green).max() < 0.02


def test_curve_input_is_validated():
    for bad in ("0:0", "0:0 1:1;movie=x", "a:b c:d", "0:0 0:1"):
        with pytest.raises(ValueError):
            grade.clean_curve(bad)
    assert grade.clean_curve("1:1 0:0") == "0:0 1:1"


def test_qualifier_and_window():
    p = {"q_on": 1, "q_hc": 0, "q_hw": 0.1}
    k = grade.qualify(np.array([[0.8, 0.2, 0.2], [0.2, 0.8, 0.2], [0.5, 0.5, 0.5]], np.float32), p)
    assert k[0] == 1 and k[1] == 0 and k[2] == 0
    w = grade.window(200, 100, {"w_shape": "circle", "w_w": 0.2, "w_h": 0.2, "w_soft": 0})
    assert w[50, 100] == 1 and w[5, 5] == 0 and abs(w[50].sum() - 40) <= 2


def test_fuse_recovers_over_white():
    a, b = {f"gain_{c}": 1.5 for c in "yrgb"}, {f"gain_{c}": 1 / 1.5 for c in "yrgb"}
    assert len(grade.fuse([a, b])) == 1
    g = grade.grid(9)
    assert np.abs(grade.bake([a, b], 9)[..., :3] - g).max() < 1e-4
    assert len(grade.fuse([a, {**b, "w_shape": "circle"}, a])) == 3


CASES = {
    "primare": [{"gain_r": 1.2, "lift_b": 0.05, "gamma_g": -0.1, "contrast": 1.3, "sat": 70, "temp": 800}],
    "două noduri": [{"contrast": 1.2}, {"sat": 20, "c_r": "0:0.1 1:0.9"}],
    "fereastră": [{"contrast": 1.2}, {"gain_r": 1.5, "w_shape": "circle", "w_soft": 0.4, "w_rot": 20, "w_w": 0.5}],
    "calificator inversat": [{"sat": 0, "q_on": 1, "q_hc": 0.33, "q_hw": 0.3, "q_hs": 0.1, "inv": 1, "key": 0.8}],
}


@pytest.mark.parametrize("name", CASES)
def test_ffmpeg_matches_numpy(name, tmp_path, monkeypatch):
    """Ce iese din ffmpeg = ce spune matematica (deci și placa video, care aplică aceleași LUT-uri)."""
    monkeypatch.setenv("VEDIT_HOME", str(tmp_path / "home"))
    W, H, src, out = 320, 180, tmp_path / "s.png", tmp_path / "o.png"
    run(["-y", "-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0=0xB04030:c1=0x30A050:c2=0x3050B0:c3=0xE0D0C0:n=4:seed=3",
         "-frames:v", "1", "-pix_fmt", "rgb24", str(src)])
    g = graph(*CASES[name])
    frag = compile_graph(g, "p", W, H).removesuffix("format=yuv420p") + "format=rgb24"
    run(["-y", "-i", str(src), "-filter_complex", f"[0:v]null{frag}[o]", "-map", "[o]", "-frames:v", "1", str(out)])
    x = grab_frame(str(src), 0, W, H, width=W).astype(np.float32) / 255
    got = grab_frame(str(out), 0, W, H, width=W).astype(np.float32) / 255
    for n in (n for n in g.nodes if n.type == "grade"):
        k = grade.qualify(x, n.params) * grade.window(W, H, n.params)
        k = (1 - k if n.params.get("inv") else k) * n.params.get("key", 1)
        x = x + (np.clip(grade.apply(x, n.params), 0, 1) - x) * k[..., None]
    err = np.abs(np.clip(x, 0, 1) - got) * 255
    assert err.mean() < 1.0 and np.percentile(err, 99) < 4, (err.mean(), np.percentile(err, 99))


def test_mask_does_not_change_length(tmp_path, monkeypatch):
    from vedit.probe import probe

    monkeypatch.setenv("VEDIT_HOME", str(tmp_path / "home"))
    out = tmp_path / "o.mp4"
    frag = compile_graph(graph({"sat": 0, "w_shape": "linear"}), "p", 160, 90)
    run(["-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=2", "-filter_complex", f"[0:v]null{frag}[o]",
         "-map", "[o]", str(out)], timeout=30)
    assert probe(str(out)).duration == pytest.approx(2, abs=0.05)


@pytest.mark.parametrize("tagged", [True, False])
@pytest.mark.parametrize("node", ["", "lut", "node"])
def test_clip_frame_and_export_have_true_colors(vhome, tmp_path, tagged, node):
    """Culori cunoscute, BT.709: și cadrul JPEG, și exportul le redau la câteva trepte din 255, cu sau fără nod de
    culoare, și când fișierul nu spune ce matrice are."""
    import cv2

    from vedit.project import Project

    src = tmp_path / "red.mp4"
    run(["-y", "-f", "lavfi", "-i", "color=c=0xC82828:s=320x180:r=25:d=1", "-vf",
         "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
         + ("" if tagged else ",setparams=colorspace=unknown:color_primaries=unknown:color_trc=unknown"),
         "-c:v", "libx264", "-crf", "4",
         *(("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709") if tagged else ()), str(src)])
    def mid(f):
        out = tmp_path / "o.png"
        run(["-y", "-i", str(f), "-frames:v", "1", "-vf",
             "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24", str(out)])
        x = cv2.imread(str(out))[..., ::-1]
        return x[x.shape[0] // 2, x.shape[1] // 2].astype(int)

    want = mid(src)                  # ce e chiar în fișier, după compresie
    assert np.abs(want - (200, 40, 40)).max() <= 5
    p = Project("colors")
    p.add_asset(str(src))
    p.add_clip("a0", 0, 0.8)
    if node == "lut":
        p.color_grade("a0", saturation=1.0, exposure=0.0001)
    if node == "node":
        with p.edit() as tl:      # o fereastră fără corecție vizibilă: imaginea trece prin RGB și se întoarce
            tl.clips[0].nodes = graph({"sat": 50.001, "w_shape": "circle"})
    jpg = cv2.imdecode(np.frombuffer(p.clip_frame("c0", 0.3), np.uint8), 1)[90, 160, ::-1]
    assert np.abs(jpg.astype(int) - want).max() <= 7
    assert np.abs(mid(p.render(preview=True)["path"]) - want).max() <= 7


@pytest.mark.parametrize("p,x,want", [
    ({"lift_y": .1}, .452, .562), ({"lift_r": .1}, .452, .538), ({"gamma_y": .1}, .452, .567),
    ({"gamma_y": .2}, .452, .644), ({"gamma_y": -.1}, .551, .433), ({"gain_y": 1.2}, .452, .543),
    ({"gain_r": 1.2}, .452, .524), ({"offset_r": 35}, .452, .525), ({"offset_r": 15}, .452, .378),
    ({"contrast": .7}, .452, .446)])
def test_controls_match_resolve_on_grey(p, x, want):
    """Valorile sunt citite din viewerul lui Resolve 21.1, pe o rampă de gri (canalul roșu)."""
    assert grade.apply(np.full((1, 3), x, np.float32), p)[0, 0] == pytest.approx(want, abs=.006)


def test_hue_turns_the_same_way_as_resolve():
    red = np.array([[.804, .2, .2]], np.float32)
    hue = np.clip(grade.apply(red, {"hue": 60}), 0, 1)[0]
    assert hue == pytest.approx([.784, .169, .498], abs=.012)


def test_tone_and_colour_match_resolve_measurements():
    """Bare trecute prin Resolve 21.1 (valorile citite din viewerul lui)."""
    red, teal = [.804, .2, .2], [.251, .702, .753]
    for p, src, want in (({"contrast": 1.3}, red, [.863, .122, .122]), ({"contrast": 1.6}, [.804, .604, .502], [.98, .851, .639]),
                         ({"gamma_y": .2}, teal, [.4, .851, .902]), ({"shad": 50}, teal, [.275, .761, .816]),
                         ({"high": -50}, red, [.78, .18, .18]), ({"boost": 50}, red, [.929, .165, .165]),
                         ({"temp": 1000}, [.502] * 3, [.553, .494, .42]), ({"hue": 60}, red, [.784, .169, .498])):
        assert np.clip(grade.apply(np.array(src, np.float32), p), 0, 1) == pytest.approx(want, abs=.016), p


def test_mixer_and_pickers():
    x = np.array([.5, .4, .3], np.float32)
    assert grade.apply(x, {"mx_rr": 0, "mx_rb": 1}) == pytest.approx([.3, .4, .3])
    y = grade.apply(x, grade.white_balance(x))
    assert np.ptp(y) < .01                                      # pipeta de balans face gri ce ai ales
    assert grade.apply(x, grade.point(x, True)) == pytest.approx([1, 1, 1], abs=.01)
    assert grade.apply(x * .2, grade.point(x * .2, False)) == pytest.approx([0, 0, 0], abs=.01)
