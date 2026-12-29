"""Paletele noi din Color (Log, HDR, ColorSlice, Warper, Blur, Motion Effects) și culoarea animată: export = matematică."""
import subprocess
import time

import cv2
import numpy as np
import pytest

from vedit import grade as G
from vedit.ff import ffmpeg_bin
from vedit.nodes import CATALOG, clean_anim, clean_params, compile_graph
from vedit.timeline import Edge, Node, NodeGraph

W, H, FPS = 320, 180, 25


def picture():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    hsv = np.stack([x / W * 360, .15 + .6 * (y / H), .25 + .6 * ((x // 40 + y // 45) % 2) * .8 + .1], -1).astype(np.float32)
    return np.clip(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), 0, 1)


def graph(params, anim=None):
    return NodeGraph(nodes=[Node(id="in", type="in"), Node(id="g1", type="grade", params=params, anim=anim or {}), Node(id="out", type="out")],
                     edges=[Edge(src="in", dst="g1"), Edge(src="g1", dst="out")])


def render(img, g, n=1, **kw):
    """`n` cadre cu aceeași imagine, trecute prin graf, ca float RGB."""
    raw = (img * 65535 + .5).astype("<u2").tobytes()
    chain = "[0:v]null" + compile_graph(g, "t", W, H, fps=FPS, **kw).replace(G.TO_YUV, "null") + ",format=gbrp16le,format=rgb48le[o]"
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-filter_complex", chain,
                        "-map", "[o]", "-f", "rawvideo", "-"], input=raw * n, capture_output=True, timeout=60)
    assert not r.returncode, r.stderr.decode()[-900:]
    out = np.frombuffer(r.stdout, "<u2").reshape(-1, H, W, 3).astype(np.float32) / 65535
    assert len(out) == n
    return out


POINT = [{"logs_r": .3, "logh_b": -.4}, {"zdk_e": 1.5, "zgl_s": 1.4}, {"zlt_x": .3, "zlt_y": -.2}, {"hd_cont": 1.3, "hd_temp": 1200}, {"hd_hue": 40, "hd_ofs": .05},
         {"csred_d": 1, "csblu_s": 2, "csgrn_h": .5}, {"cs_den": .6, "cs_dep": .4, "cs_sat": 1.5, "cs_bal": .5}, {"warp": "0.2:0.3:0.15:-0.1:0.25"}]


@pytest.fixture(autouse=True)
def _home(vhome):
    pass


@pytest.mark.parametrize("p", POINT, ids=lambda p: ",".join(p))
def test_export_equals_math(p):
    img = picture()
    want = np.clip(G.apply(img, p), 0, 1)
    assert np.abs(want - img).mean() > .003, "paleta nu face nimic"
    d = np.abs(render(img, graph(p))[0] - want)
    assert d.mean() < .006 and np.percentile(d, 99) < .05


def test_grays_stay_gray_and_defaults_do_nothing():
    ramp = np.repeat(np.linspace(0, 1, 64, dtype=np.float32)[:, None], 3, 1)
    for p in ({"csred_h": 1, "csblu_s": 3, "cs_den": 1}, {"cs_hue": .5}, {"warp": "0.4:0.4:0.2:0.2:0.1"}):
        assert np.abs(np.ptp(G.apply(ramp, p), -1)).max() < .01
    x = picture()
    assert np.abs(G.apply(x, {k: v["def"] for k, v in G.PARAMS.items()}) - x).max() < 1e-4
    assert G.neutral({k: v["def"] for k, v in G.PARAMS.items()})


def test_hdr_zones_touch_only_their_range():
    ramp = np.repeat(np.linspace(0, 1, 256, dtype=np.float32)[:, None], 3, 1)
    d = np.abs(G.apply(ramp, {"zdk_e": 2}) - ramp)[:, 0]
    l = np.abs(G.apply(ramp, {"zhi_e": -2}) - ramp)[:, 0]
    assert d[40] > .05 and d[200] < .01 and l[250] > .05 and l[40] < .01
    for k in ("zdk_e", "zsh_e", "zlt_e", "zhi_e", "zgl_e"):
        for v in (-2, 2):
            assert (np.diff(G.apply(ramp, {k: v})[:, 0]) > -2e-3).all(), f"{k}={v} răstoarnă tonurile"


def soft(img, p):
    """Ce trebuie să iasă din paleta Blur, cu gaussianul din OpenCV."""
    m = min(W, H)
    x = img.copy()
    for h, v, k in G.spatial(p):
        for c in range(3):
            if k[c]:
                b = cv2.GaussianBlur(x[..., c], (0, 0), max(h[c] * m, .01), sigmaY=max(v[c] * m, .01), borderType=cv2.BORDER_REPLICATE) if max(h[c], v[c]) * m > .05 else x[..., c]
                x[..., c] = np.clip(x[..., c] + k[c] * (b - x[..., c]), 0, 1)
    return x


@pytest.mark.parametrize("p", [{"bl_r": .7, "bl_g": .7, "bl_b": .7}, {"bl_r": .8}, {"bl_r": .2, "bl_g": .2, "bl_b": .2, "bl_mode": "sharpen"},
                               {"bl_r": .2, "bl_g": .2, "bl_b": .2, "bl_mode": "mist", "bl_mix": 60}, {"md": 60}], ids=lambda p: ",".join(map(str, p.values())))
def test_blur_palette(p):
    img = picture()
    want, got = soft(img, p), render(img, graph(p))[0]
    assert np.abs(want - img).mean() > .002
    assert np.abs(got - want).mean() < .012


def test_blur_only_inside_window():
    img = picture()
    got = render(img, graph({"bl_r": .9, "bl_g": .9, "bl_b": .9, "w_shape": "circle", "w_w": .3, "w_h": .3, "w_soft": .1}))[0]
    assert np.abs(got[:, :40] - img[:, :40]).max() < .004 and np.abs(got[70:110, 140:180] - img[70:110, 140:180]).mean() > .02


@pytest.mark.parametrize("p", [{"n_fr": 2, "n_tl": 60, "n_tc": 60}, {"n_sl": 60, "n_sc": 60, "n_rad": "large"}])
def test_noise_reduction(p):
    img = np.full((H, W, 3), .45, np.float32)
    rng = np.random.default_rng(3)
    noisy = np.clip(img + rng.normal(0, .02, (9, H, W, 3)), 0, 1).astype(np.float32)
    raw = (noisy * 65535 + .5).astype("<u2").tobytes()
    chain = "[0:v]null" + compile_graph(graph(p), "t", W, H, fps=FPS).replace(G.TO_YUV, "null") + ",format=gbrp16le,format=rgb48le[o]"
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-filter_complex", chain, "-map", "[o]",
                        "-f", "rawvideo", "-"], input=raw, capture_output=True, timeout=60)
    assert not r.returncode, r.stderr.decode()[-500:]
    out = np.frombuffer(r.stdout, "<u2").reshape(-1, H, W, 3)[4] / 65535
    assert out.std() < noisy[4].std() * .75 and abs(out.mean() - .45) < .01


KEYS = [{"t": 1.0, "v": 1.0, "ease": "linear"}, {"t": 1.8, "v": 2.0, "ease": "linear"}]


def test_animated_color_and_window():
    img = picture()
    anim = {"gain_y": KEYS, "gain_r": KEYS, "gain_g": KEYS, "gain_b": KEYS}
    out = render(img, graph({}, anim), 25, src0=1.0)
    for k in (0, 10, 20, 24):
        want = np.clip(G.apply(img, G.at({"_anim": anim}, 1 + k / FPS)), 0, 1)
        assert np.abs(out[k] - want).mean() < .006, k
    p = {"w_shape": "circle", "w_w": .3, "w_h": .3, "sat": 0}
    move = {"w_x": [{"t": 1.0, "v": .2, "ease": "linear"}, {"t": 1.8, "v": .8, "ease": "linear"}]}
    out = render(img, graph(p, move), 25, src0=1.0)
    flat = G.apply(img, {"sat": 0})
    for k in (0, 10, 20, 24):
        m = G.window(W, H, G.at({**p, "_anim": move}, 1 + k / FPS))[..., None]
        assert np.abs(out[k] - (img * (1 - m) + flat * m)).mean() < .006, k
    assert len(render(img, graph(p, move), 5, src0=1.0)) == 5             # clip mai scurt decât cheile: nu se lungește
    assert len(render(img, graph({}, anim), 5, src0=1.0)) == 5
    fast = render(img, graph(p, move), 13, src0=1.0, rate=2.0)            # clip accelerat: cheile rămân în timpul sursei
    m = G.window(W, H, G.at({**p, "_anim": move}, 1.8))[..., None]
    assert np.abs(fast[10] - (img * (1 - m) + flat * m)).mean() < .006
    q = render(img, graph({"q_on": 1, "q_hw": .1, "sat": 0}, {"q_hc": [{"t": 1.0, "v": 0.0, "ease": "linear"}, {"t": 1.8, "v": .8, "ease": "linear"}]}), 21, src0=1.0)
    assert np.abs(q[0] - q[20]).mean() > .01


def test_validation_and_speed():
    with pytest.raises(ValueError):
        clean_params("grade", {"warp": "0.1:0.2;rm"})
    with pytest.raises(ValueError):
        clean_params("grade", {"warp": " ".join(["0:0:0:0:0"] * 17)})
    with pytest.raises(ValueError):
        clean_anim("grade", {"bl_r": [{"t": 0, "v": 1}]})
    assert clean_params("grade", {"zdk_e": 99})["zdk_e"] == 6 and "zdk_e" in CATALOG["grade"]["params"]
    full = {k: v for p in POINT for k, v in p.items()}
    t = time.perf_counter()
    for _ in range(3):
        G.bake([full], 33)
    assert (time.perf_counter() - t) / 3 < .12
