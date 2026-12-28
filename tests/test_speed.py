"""Viteza randării: precrop (tăierea întâi), cache-ul pe clip (smart render), cadrele din Chromium în paralel și
cache-ul comun preview / final. Toate trebuie să dea ACEEAȘI imagine ca drumul lent."""
import os

import numpy as np
import pytest

from vedit import render as rd
from vedit.ff import run
from vedit.project import Project
from vedit.style import grab_frame


def _vertical(p, w=360, h=640):
    """9:16 mic (testele rămân rapide), crop pe sursa 16:9."""
    p.set_format("9:16")
    with p.edit() as tl:
        tl.width, tl.height = w, h


def _luma(rgb):
    return rgb.astype(float) @ np.array([0.299, 0.587, 0.114])


def _psnr(a, b) -> float:
    mse = np.mean((a.astype(float) - b.astype(float)) ** 2)
    return 99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse)


def test_precrop_keeps_the_exact_window_on_odd_x(vhome, talking_video, monkeypatch):
    """Retușul / LUT-ul / claritatea lucrează pe fereastra tăiată întâi; pe x impar imaginea nu se mută cu un
    pixel (crop pe yuv420p rotunjește la par)."""
    monkeypatch.setenv("VEDIT_CLIP_CACHE", "0")
    p = Project("pc")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 2)
    _vertical(p)
    cw, ch, x, _ = rd.crop_box(640, 360, 360, 640, p.tl.clips[0])
    with p.edit() as tl:  # centrul pus așa încât fereastra să înceapă pe un x impar
        tl.clips[0].crop.cx = (301 + cw / 2) / 640
    assert rd.crop_box(640, 360, 360, 640, p.tl.clips[0])[2] == 301
    p.color_grade("a0", preset="rece")
    cmd = " ".join(rd.build_command(p.tl, p.s.assets, str(vhome / "x.mp4"))[0])
    assert cmd.index("crop=204:360:300:0") < cmd.index("lut3d")      # tăiat întâi, pe margini pare, puțin mai lat
    out = p.render(preview=False)["path"]
    # referința: drumul vechi (LUT pe cadrul întreg, apoi fereastra exactă)
    lut = p.tl.grades["a0"].lut
    ref = str(vhome / "ref.mp4")
    run(["-y", "-i", talking_video, "-t", "2", "-vf",
         f"setpts=PTS-STARTPTS,scale=in_color_matrix=bt709:out_color_matrix=bt709,format=gbrp10le,lut3d=file='{lut}':"
         f"interp=tetrahedral,scale=out_color_matrix=bt709:out_range=tv,format=yuv444p10le,crop={cw}:{ch}:301:0,scale=360:640,"
         f"setsar=1,fps={p.tl.fps:g},format=yuv420p", "-c:v", "libx264", "-crf", "12", ref])
    for t in (0.5, 1.5):
        # luminanța: culoarea se mărește acum din yuv420p (după crop), deci pe muchiile saturate ale lui testsrc2
        # crominanța diferă puțin; o deplasare de un pixel s-ar vedea însă în luminanță
        a, b = (_luma(grab_frame(f, t, 360, 640, 360)) for f in (out, ref))
        assert _psnr(a, b) > 38, t
        # și nu e la fel de aproape de fereastra mutată cu un pixel (testul chiar vede o deplasare)
        shifted = np.roll(b, 2, axis=1)
        assert _psnr(a, b) > _psnr(a, shifted) + 3


def test_clip_cache_is_reused_until_the_clip_changes(vhome, talking_video):
    p = Project("cc")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 2)
    p.add_clip("a0", 4, 5.5)
    _vertical(p)
    c0 = p.tl.clips[0].id
    p.enhance(c0, "light", 0.3)                       # doar c0 e „scump”; c1 se citește direct din sursă
    cache = vhome / "projects" / ".clips"
    r = p.render(preview=True)
    files = sorted(cache.glob("*.mp4"))
    assert len(files) == 1
    assert abs(r["duration"] - 3.5) < 0.05
    stamp = files[0].stat().st_mtime_ns
    p.add_text(0, 1, "Titlu")                        # peste imagine: clipul nu se reface
    p.render(preview=False)
    assert sorted(cache.glob("*.mp4")) == files and files[0].stat().st_mtime_ns >= stamp
    p.enhance(c0, "light", 0.6)                       # clipul s-a schimbat: altă cheie
    p.render(preview=True)
    assert len(list(cache.glob("*.mp4"))) == 2
    info = p.qa()
    assert info["resolution"] == "360x640" and abs(info["duration"] - 3.5) < 0.1


def test_clip_cache_gives_the_same_image(vhome, talking_video, monkeypatch):
    p = Project("same")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 2)
    _vertical(p)
    p.enhance(p.tl.clips[0].id, "medium", 0.4)
    p.color_grade("a0", preset="cald")
    with_cache = p.render(preview=False, name="cu")["path"]
    monkeypatch.setenv("VEDIT_CLIP_CACHE", "0")
    without = p.render(preview=False, name="fara")["path"]
    for t in (0.3, 1.2):
        assert _psnr(grab_frame(with_cache, t, 360, 640), grab_frame(without, t, 360, 640)) > 40


def test_prune_keeps_cache_under_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("VEDIT_CLIP_CACHE_GB", str(2500 / 1e9))
    for i in range(4):
        f = tmp_path / f"{i}.mp4"
        f.write_bytes(b"x" * 1000)
        os.utime(f, (i, i))
    rd._prune(tmp_path)
    assert sorted(f.name for f in tmp_path.glob("*.mp4")) == ["2.mp4", "3.mp4"]   # cele vechi pleacă primele


def _has_chrome() -> bool:
    from vedit import motion as mo
    try:
        return bool(mo.engine.chrome_bin())
    except mo.MotionError:
        return False


needs_chrome = pytest.mark.skipif(not _has_chrome(), reason="fără Chromium")


@needs_chrome
def test_parallel_frames_equal_sequential(tmp_path, monkeypatch):
    """Bucăți de cadre pe mai multe procese Chromium = aceleași cadre ca într-un singur proces."""
    import cv2

    from vedit import motion as mo

    style = mo.resolve_style("iman", {"accent": "#E8B04B"})
    params = {"text": "Patruzeci de clienți", "highlight": ["patruzeci"], "shade": False}
    monkeypatch.setenv("VEDIT_MOTION_WORKERS", "1")
    one = mo.render_frames("headline", params, style, 240, 426, 10, 4.0, tmp_path / "one")
    monkeypatch.setenv("VEDIT_MOTION_WORKERS", "3")
    jobs = [dict(block="headline", params=params, style=style, width=240, height=426, fps=10, duration=4.0,
                 out_dir=tmp_path / "many"),
            dict(block="headline", params={**params, "text": "Altceva"}, style=style, width=240, height=426, fps=10,
                 duration=1.0, out_dir=tmp_path / "other")]
    many, other = mo.render_many(jobs)
    assert len(list(many.glob("*.png"))) == 40 and len(list(other.glob("*.png"))) == 10
    assert not list(tmp_path.glob("*.part"))
    for i in (0, 7, 19, 33):
        a = cv2.imread(str(one / f"{i:05d}.png"), cv2.IMREAD_UNCHANGED)
        b = cv2.imread(str(many / f"{i:05d}.png"), cv2.IMREAD_UNCHANGED)
        assert a.shape == b.shape and np.abs(a.astype(int) - b.astype(int)).max() <= 2, i


@needs_chrome
def test_preview_and_final_share_motion_frames(vhome, talking_video):
    p = Project("share")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 2)
    _vertical(p, 270, 480)
    p.motion_add("headline", 0.2, 1.6, {"text": "Gata repede"})
    p.render(preview=True)
    frames = vhome / "projects" / ".motion"
    dirs = sorted(d.name for d in frames.iterdir() if (d / ".done").exists())
    assert len(dirs) == 1
    p.render(preview=False)                           # finalul nu mai randează nimic în Chromium
    assert sorted(d.name for d in frames.iterdir() if (d / ".done").exists()) == dirs


# ---------------- masca persoanei pe bucăți (doar unde e nevoie) ----------------
class _FakeMatter:
    """În locul rețelelor: masca = alb peste tot unde s-a calculat (logica bucăților, fără modele descărcate)."""
    calls = 0

    def __init__(self, width, height, keep, fps, size):
        self.mw, self.mh, self.fps, self.tag = 64, 36, 10.0, f"fake-{keep}"

    def reset(self):
        pass

    def __call__(self, img):
        _FakeMatter.calls += 1
        return np.full((self.mh, self.mw), 255, np.uint8)


def _mask_frames(path):
    from vedit.ff import ffmpeg_bin
    import subprocess

    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 36, 64)


@pytest.fixture
def fake_matte(monkeypatch):
    from vedit import segment

    monkeypatch.setattr(segment, "_Matter", _FakeMatter)
    monkeypatch.setattr(segment, "CHUNK", 2.0)
    monkeypatch.setattr(segment, "PREROLL", 0.5)
    _FakeMatter.calls = 0
    return segment


def test_matte_only_where_needed_and_aligned(tmp_path, talking_video, fake_matte):
    out = str(tmp_path / "a0.matte.mp4")
    assert fake_matte.matte_spans(talking_video, out, 640, 360, 8.0, [(4.2, 5.1)])
    fr = _mask_frames(out)
    assert len(fr) == 60                                    # bucățile 0..2 (6 s la 10 fps), aliniate cu sursa
    assert fr[:40].max() == 0 and fr[40:].min() > 200       # 0-4 s negru (necerut), 4-6 s masca
    assert _FakeMatter.calls == 25                          # 20 de cadre + 5 de încălzire, nu 60
    assert not fake_matte.matte_spans(talking_video, out, 640, 360, 8.0, [(4.5, 5.0)])  # deja acoperit
    _FakeMatter.calls = 0
    assert fake_matte.matte_spans(talking_video, out, 640, 360, 8.0, [(0.5, 1.0)])     # doar bucata 0
    assert _FakeMatter.calls == 20
    fr = _mask_frames(out)
    assert fr[:20].min() > 200 and fr[20:40].max() == 0 and fr[40:].min() > 200


def test_render_completes_the_matte_for_new_clips(vhome, talking_video, fake_matte):
    p = Project("mt")
    p.add_asset(talking_video)
    p.add_clip("a0", 0.5, 1.5)
    _vertical(p)
    p.background("all", "dim")
    path = p.tl.mattes["a0"]
    assert len(_mask_frames(path)) == 20                    # doar bucata 0
    p.add_clip("a0", 6.2, 7.0)                              # un clip nou, dintr-o parte fără mască
    with p.edit() as tl:
        tl.clips[-1].bg = tl.clips[0].bg
    r = p.render(preview=True)
    fr = _mask_frames(p.tl.mattes["a0"])
    assert len(fr) == 80 and fr[60:].min() > 200            # randarea a calculat bucata 3, cu masca
    assert abs(r["duration"] - 1.8) < 0.05


def test_batch_runs_steps_in_order_and_stops_on_error(vhome, talking_video):
    from vedit import mcp_server as m

    p = Project("bt")
    p.add_asset(talking_video)
    out = m.batch("bt", [{"tool": "clip_add", "args": {"asset": "a0", "src_in": 0, "src_out": 2}},
                         {"tool": "clip_add", "args": {"asset": "a0", "src_in": 4, "src_out": 5}},
                         {"tool": "timeline_format", "args": {"fmt": "9:16"}},
                         {"tool": "text_add", "args": {"start": 0, "end": 1, "text": "Salut"}}])
    assert out.count("\n") >= 4 and "EROARE" not in out and "ultimul pas reușit" in out
    p = Project("bt")
    assert len(p.tl.clips) == 2 and p.tl.height > p.tl.width and len(p.tl.texts) == 1
    out = m.batch("bt", '[{"tool": "clip_remove", "args": {"clip_id": "nu-exista"}},'
                        ' {"tool": "text_add", "args": {"start": 0, "end": 1, "text": "Nu"}}]')
    assert "oprit la pasul 1" in out and len(Project("bt").tl.texts) == 1          # al doilea pas n-a rulat
    out = m.batch("bt", [{"tool": "nu_exista"}, {"tool": "text_add", "args": {"start": 0, "end": 1, "text": "Da"}}],
                  keep_going=True)
    assert "tool necunoscut" in out and len(Project("bt").tl.texts) == 2
