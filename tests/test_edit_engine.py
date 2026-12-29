"""Transform, titluri, efecte pe clip, Fusion și mixerul: ce arată viewerul e ce iese la randare."""
import subprocess

import cv2
import numpy as np
import pytest

from vedit import nodes, titles, xform
from vedit.ff import ffmpeg_bin
from vedit.project import Project
from vedit.render import build_command, run
from vedit.timeline import Clip, Marker, Node, TextOverlay, Xform, BRoll

W, H = 320, 180


@pytest.fixture
def card(tmp_path):
    """Un cadru cu forme mari, netede: o deplasare de un pixel se vede, compresia nu."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.stack([80 + 120 * (x / W), 60 + 140 * (y / H), 90 + 80 * np.sin(x / 40)], -1)
    cv2.rectangle(img, (40, 30), (150, 120), (30, 200, 230), -1)
    cv2.circle(img, (230, 90), 45, (220, 60, 50), -1)
    img = cv2.GaussianBlur(img, (0, 0), 2).clip(0, 255).astype(np.uint8)
    cv2.imwrite(str(tmp_path / "card.png"), img)
    return tmp_path / "card.png", img


def through_ffmpeg(card, xf, src_t=0.0, frame=0):
    rows = xform.chain(xf.params, xf.anim, "q", W, H, 25, src_t, 1.0, "s", "x")
    fc = ";".join([f"[0:v]format=yuv444p,fps=25[s]", *rows, "[x]split[a][b]", "[b]format=yuv444p,lutyuv=y=16:u=128:v=128[k]",
                   "[k][a]overlay=format=yuv444:shortest=1,format=bgr24[o]"])
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-loop", "1", "-t", "2", "-i", str(card), "-filter_complex", fc, "-map", "[o]",
                        "-vf" if False else "-frames:v", str(frame + 1), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode()[-1500:]
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W, 3)[frame]


@pytest.mark.parametrize("p", [
    {"zoom_x": .6, "zoom_y": .6}, {"zoom_x": 1.8, "zoom_y": 1.2, "pos_x": .2, "pos_y": -.1}, {"rotate": 27, "anchor_x": .2, "anchor_y": -.1},
    {"pitch": 35, "yaw": -40, "zoom_x": .8, "zoom_y": .8}, {"flip_h": "da", "flip_v": "da", "opacity": .5},
    {"crop_l": .2, "crop_t": .1, "crop_b": .3, "crop_soft": .2, "rotate": -10}])
def test_transform_viewer_equals_render(card, p):
    path, img = card
    xf = Xform(params=p)
    pic, a = xform.warp(img, xform.values(xf.params, xf.anim, 0))
    mine = pic * (a[..., None] / 255.0)
    out = through_ffmpeg(path, xf)
    assert np.abs(mine - out).mean() < 2.0


def test_keyframed_transform_moves_like_the_viewer(card):
    path, img = card
    xf = Xform(params={"opacity": .9}, anim={"zoom_x": [{"t": 1, "v": 1}, {"t": 2, "v": .4, "ease": "linear"}], "rotate": [{"t": 1, "v": 0}, {"t": 2, "v": 60}],
                                             "crop_l": [{"t": 1, "v": 0}, {"t": 2, "v": .5}]})
    for n in (0, 10, 20):
        pic, a = xform.warp(img, xform.values(xf.params, xf.anim, 1 + n / 25))
        out = through_ffmpeg(path, xf, 1.0, n)
        assert np.abs(pic * (a[..., None] / 255.0) - out).mean() < 2.2, n


def test_title_events_and_injection():
    ev = titles.events({"text": "Salut {\\b1}\nlume", "bg_on": "da", "sh_on": "da", "font": "A,{x}"}, {}, 1, 3, 1920, 1080, 25)
    assert len(ev) == 3 and all(e.startswith("Dialogue") for e in ev)
    assert "{\\b1}" not in ev[-1] and "\\N" in ev[-1]
    moving = titles.events({"text": "x"}, {"x": [(0, .1, "linear"), (1, .9, "linear")]}, 0, 2, 1920, 1080, 25)
    assert 25 <= len(moving) <= 28
    assert TextOverlay(start=0, end=1, text="a").style is None
    with pytest.raises(ValueError):
        TextOverlay(start=0, end=1, text="a", style={}, keys={"font": [{"t": 0, "v": 1}]})


NEW = ("dblur", "boxblur", "denoise", "tint", "emboss", "posterize", "scanlines", "glitch", "shake", "lens", "blanking", "border", "text")


@pytest.mark.parametrize("kind", NEW)
def test_new_effects_render(card, kind, vhome):
    fc = "[0:v]format=yuv420p,fps=25" + nodes.compile_graph(nodes.serial([Node(id="e1", type=kind)]), "t", W, H, fps=25) + "[o]"
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-loop", "1", "-t", "1", "-i", str(card[0]), "-filter_complex", fc, "-map", "[o]", "-frames:v", "2",
                        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode()[-1500:]
    out = np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W, 3)[0].astype(int)
    d = np.abs(out - card[1]).mean()
    assert d > .15 and d < 130, (kind, d)


def test_disabled_node_passes_through(vhome):
    g = nodes.serial([Node(id="e1", type="invert", on=False)])
    assert nodes.compile_graph(g, "t", W, H) == ""


@pytest.fixture
def proj(vhome, talking_video):
    p = Project("engine")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 1)
    p.add_clip("a0", 1, 2)
    return p


def test_everything_together_renders(proj, tmp_path):
    p = proj
    with p.edit() as tl:
        a, b = tl.clips
        a.xf = Xform(params={"zoom_x": .7, "zoom_y": .7}, anim={"rotate": [{"t": 0, "v": 0}, {"t": 1, "v": 20}]})
        a.ofx = [Node(id="e1", type="dblur"), Node(id="e2", type="border")]
        a.fusion = nodes.serial([Node(id="t1", type="text", params={"text": "Fusion"})])
        a.vol_anim = [{"t": 0, "v": -30}, {"t": 1, "v": 0}]
        a.pan, a.fade_out = .5, .3
        b.off = True
        tl.texts = [TextOverlay(start=.2, end=1.5, text="Titlu", style={"size": 12, "bg_on": "da"}, keys={"y": [{"t": 0, "v": .9}, {"t": .5, "v": .5}]})]
        tl.broll = [BRoll(id="b0", asset="a0", src_in=0, start=.5, duration=1, xf=Xform(params={"zoom_x": .4, "zoom_y": .4, "pos_x": .25}), ofx=[Node(id="e1", type="invert")]),
                    BRoll(id="b1", asset="a0", src_in=.5, start=1.2, duration=.6, blend="screen", mode="pip")]
        tl.markers = [Marker(t=.5)]
        tl.mix = {"A1": {"db": -6.0}, "BUS": {"db": -3.0}}
    out = tmp_path / "o.mp4"
    args, wd = build_command(p.tl, p.s.assets, str(out), preview=True)
    run(args, cwd=wd, timeout=180)
    cap = cv2.VideoCapture(str(out))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    assert abs(n - p.tl.duration * p.tl.fps) <= 2
    cap.set(cv2.CAP_PROP_POS_FRAMES, n - 3)
    ok, last = cap.read()
    assert ok and last.mean() < 6                     # clipul dezactivat e negru, după ce s-au terminat V2 și titlul


def test_track_buttons(proj):
    tl = proj.tl.model_copy(deep=True)
    assert tl.gain("A1") == 0 and tl.shown("V2")
    tl.mix = {"A2": {"solo": True, "db": -3}, "V2": {"off": True}}
    assert tl.gain("A1") is None and tl.gain("A2") == -3 and not tl.shown("V2")


def test_markers_follow_the_cut(proj):
    with proj.edit() as tl:
        tl.markers = [Marker(id="m1", t=1.5)]
    with proj.edit() as tl:
        tl.clips[0].src_in = .5
    assert proj.tl.markers[0].t == pytest.approx(1.0, abs=.02)


# ---------- viewerul aplicației ----------
def _app():
    pytest.importorskip("PySide6")
    pytest.importorskip("av")
    from vedit.app import media

    return media


def _done(lib, ok, s=60):
    import time

    end = time.time() + s
    while not ok() and time.time() < end:
        time.sleep(.05)
    assert ok(), (lib.failed, lib.cache.failed)


def test_live_frame_equals_render(proj, tmp_path):
    """Titlu, transformare, efect, tranziție: cadrul din viewer (fără placa video) e cadrul randat."""
    media = _app()
    p = proj
    from vedit.timeline import Transition

    with p.edit() as tl:
        a, b = tl.clips
        a.xf = Xform(params={"zoom_x": .7, "zoom_y": .7, "rotate": 8})
        a.ofx = [Node(id="e1", type="posterize", params={"levels": 5})]
        b.transition = Transition(type="wipeleft", duration=.4)
        tl.texts = [TextOverlay(start=0, end=2, text="Titlu ăîș", style={"size": 14, "bg_on": "da", "sh_on": "da", "opacity": .8}, keys={"x": [{"t": 0, "v": .3}, {"t": 1, "v": .7}]})]
    lib = media.Library(p)
    try:
        lib.prepare(p.tl)
        lib.cache.start()
        _done(lib, lambda: not lib.pending and not lib.cache.missing())
        assert not lib.cache.failed and [q.kind for q in lib.cache.pieces] == ["clip", "trans"]
        comp = media.Composer(lib)
        out = tmp_path / "o.mp4"
        args, wd = build_command(p.tl, p.s.assets, str(out), preview=True)
        run(args, cwd=wd, timeout=180)
        cap = cv2.VideoCapture(str(out))
        fps = p.tl.fps
        for n in (5, int(.8 * fps), int(1.4 * fps)):
            f = comp.frame(p.tl, p.tl.starts(), (n + .02) / fps)
            pic = f.base.astype(np.float32)
            k = f.over[..., 3:] / 255.0
            pic = pic * (1 - k) + f.over[..., :3] * k
            cap.set(cv2.CAP_PROP_POS_FRAMES, n)
            ok, ref = cap.read()
            ref = cv2.cvtColor(cv2.resize(ref, pic.shape[1::-1], interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            cv2.imwrite(str(tmp_path / f"{n}.png"), np.hstack([pic, ref])[..., ::-1].astype(np.uint8))
            assert ok and np.abs(pic - ref).mean() < 3, (n, np.abs(pic - ref).mean())
            y, x = np.nonzero(f.over[..., 3] > 100)   # zona titlului, separat: pe tot cadrul o diferență mică s-ar pierde
            assert np.abs(pic - ref)[y, x].mean() < 7, (n, np.abs(pic - ref)[y, x].mean())
        comp.close()
    finally:
        lib.close()


def test_mixer_tracks(proj):
    media = _app()
    p = proj
    lib = media.Library(p)
    try:
        lib.prepare(p.tl)
        _done(lib, lambda: not lib.pending)
        tl = p.tl.model_copy(deep=True)
        st, n = tl.starts(), media.RATE
        rms = lambda x: float(np.sqrt((x.astype(np.float64) ** 2).mean(0)).max())  # noqa: E731
        full = rms(lib.mix(tl, st, 0, n))
        assert full > 50
        tl.mix = {"A1": {"db": -6.0}}
        assert rms(lib.mix(tl, st, 0, n)) == pytest.approx(full / 2, rel=.02)
        tl.mix = {}
        tl.clips[0].pan = 1.0
        assert np.abs(lib.mix(tl, st, 0, n)[:, 0]).max() == 0
        tl.clips[0].pan, tl.clips[0].vol_anim = 0, [{"t": 0, "v": -100}, {"t": 1, "v": -100}]
        assert np.abs(lib.mix(tl, st, 0, n)).max() <= 1
        assert set(lib.levels(tl, st, .5)) == {"A1", "BUS"}
    finally:
        lib.close()
