"""Blocurile de motion (HTML + GSAP în Chromium): validare, stiluri, culori din filmare, cadre cu alfa, randare."""
from pathlib import Path

import numpy as np
import pytest

from vedit import motion as mo
from vedit.project import Project
from vedit.style import grab_frame


def _has_chrome() -> bool:
    try:
        return bool(mo.engine.chrome_bin())
    except mo.MotionError:
        return False


needs_chrome = pytest.mark.skipif(not _has_chrome(), reason="fără Chromium")


def test_validate_rejects_bad_params():
    with pytest.raises(ValueError, match="necunoscut"):
        mo.validate("nu-exista", {}, 3, {})
    with pytest.raises(ValueError, match="lipsește text"):
        mo.validate("headline", {}, 3, {})
    with pytest.raises(ValueError, match="parametru necunoscut"):
        mo.validate("headline", {"text": "x", "html": "<b>"}, 3, {})
    with pytest.raises(ValueError, match="prea lung"):
        mo.validate("lower_third", {"name": "x" * 60}, 3, {})
    with pytest.raises(ValueError, match="aceeași lungime"):
        mo.validate("bars", {"labels": ["a", "b"], "values": [1]}, 4, {})
    with pytest.raises(ValueError, match="imaginea"):
        mo.validate("image_card", {}, 3, {})
    with pytest.raises(ValueError, match="una din"):
        mo.validate("headline", {"text": "x", "position": "stanga"}, 3, {})
    assert any("scurt" in w for w in mo.validate("list", {"items": ["a"]}, 1.2, {}))


def test_every_block_has_a_template_and_styles_resolve():
    from vedit.motion import blender as bl
    from vedit.motion import effectcraft as ec
    from vedit.motion import external as ex

    for b in mo.BLOCK_HELP:
        if b in ("ae_script", "bl_script", "bl_scene", "gd_script", "gd_project", "hf_script", "hf_project"):
            continue
        tpl = (ec.AE / f"{b[3:]}.jsx" if b.startswith("ae_") else bl.BL / f"{b[3:]}.py" if b.startswith("bl_")
               else ex.GD / f"{b[3:]}.gd" if b.startswith("gd_") else mo.BLOCKS / f"{b}.html")
        assert tpl.exists(), b
    for name in mo.styles_list():
        st = mo.resolve_style(name, {"accent": "#123456", "dark": "#010203", "dark2": "#020304"})
        assert st["colors"]["accent"] != "auto"
    st = mo.resolve_style("local", {"accent": "#123456", "dark": "#010203", "dark2": "#020304"}, brand_accent="#FF0000")
    assert st["colors"]["accent"] == "#FF0000" and st["colors"]["bg"] == "#010203"   # brandul bate filmarea


def test_palette_takes_the_dominant_hue():
    blue = np.zeros((40, 40, 3), np.uint8)
    blue[..., 2] = 200
    blue[:10, :10] = (120, 120, 120)                                   # puțin gri: ignorat
    pal = mo.palette_from_frames([blue])
    r, g, b = (int(pal["accent"][i:i + 2], 16) for i in (1, 3, 5))
    assert b > r and b > g                                             # accentul e albastru
    dr, dg, db = (int(pal["dark"][i:i + 2], 16) for i in (1, 3, 5))
    assert max(dr, dg, db) < 40                                        # fundalul: aceeași nuanță, foarte închisă


@needs_chrome
def test_frames_have_alpha_and_text_animates(tmp_path):
    style = mo.resolve_style("iman", {"accent": "#E8B04B"})
    d = mo.render_frames("headline", {"text": "Patruzeci de clienți", "highlight": ["patruzeci"], "shade": False}, style,
                         320, 568, 10, 2.0, tmp_path / "h")
    import cv2

    frames = sorted(d.glob("*.png"))
    assert len(frames) == 20 and (d / ".done").exists()
    first = cv2.imread(str(frames[0]), cv2.IMREAD_UNCHANGED)
    mid = cv2.imread(str(frames[10]), cv2.IMREAD_UNCHANGED)
    assert first.shape[2] == 4                                         # PNG cu transparență
    assert mid[..., 3].mean() > first[..., 3].mean() + 3               # textul a apărut (din blur)
    assert (mid[..., 3] == 0).mean() > 0.3                             # restul cadrului rămâne transparent
    again = mo.render_frames("headline", {"text": "x"}, style, 320, 568, 10, 2.0, tmp_path / "h")
    assert again == d and len(list(d.glob("*.png"))) == 20             # cache: nu se re-randează


@needs_chrome
def test_kinetic_and_map_blocks_draw(tmp_path):
    import cv2

    style = mo.resolve_style("arhitect", {"accent": "#F58B40", "dark": "#17120E", "dark2": "#26201B"})
    for block, p in (("kinetic", {"text": "Passive House", "italic": ["house"], "kicker": "standard"}),
                     ("map", {"title": "Încă un ideal", "italic": ["ideal"], "city": "Cluj-Napoca"})):
        a = cv2.imdecode(np.frombuffer(mo.still(block, p, style, 360, 640, 3.0, 0.05), np.uint8), cv2.IMREAD_UNCHANGED)
        b = cv2.imdecode(np.frombuffer(mo.still(block, p, style, 360, 640, 3.0, 2.2), np.uint8), cv2.IMREAD_UNCHANGED)
        assert b[..., 3].mean() > a[..., 3].mean() + 2, block            # textul / conturul a apărut
    with pytest.raises(ValueError):
        mo.validate("lower_third", {"name": "x", "position": "stanga"}, 3, {})
    assert not mo.validate("lower_third", {"name": "x", "position": "middle"}, 3, {})


@needs_chrome
def test_opaque_frames_still_have_alpha(tmp_path):
    # bars pe tot ecranul: cadre complet opace; Chromium le scrie RGB, iar trecerea RGB -> RGBA bloca ffmpeg
    style = mo.resolve_style("iman", {"accent": "#E8B04B", "dark": "#101010", "dark2": "#202020"})
    d = mo.render_frames("bars", {"labels": ["a", "b"], "values": [100, 10], "full": True}, style, 180, 320, 10, 1.0,
                         tmp_path / "b")
    assert {f.read_bytes()[25] for f in d.glob("*.png")} == {6}


@needs_chrome
def test_param_text_is_never_html(tmp_path):
    style = mo.resolve_style("iman")
    png = mo.still("headline", {"text": "<img src=x onerror=alert(1)> salut"}, style, 320, 568, 2.0, 1.5)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"                              # se randează ca text, nu ca element


@needs_chrome
def test_motion_block_in_render(vhome, talking_video):
    p = Project("mo")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 4)
    p.motion_style_set("iman", "#E8B04B")
    out = p.motion_add("stat", 1.0, 3.5, {"value": 40, "label": "clienți"})
    assert "m0" in out and len(p.tl.motion) == 1
    prev = p.motion_preview("m0")
    assert prev.endswith(".png")
    base = Project("mo_base")
    base.add_asset(talking_video)
    base.add_clip("a0", 0, 4)
    with_mo = grab_frame(p.render(preview=True)["path"], 2.5, 960, 540, width=320).astype(int)
    without = grab_frame(base.render(preview=True)["path"], 2.5, 960, 540, width=320).astype(int)
    assert np.abs(with_mo - without).mean() > 4                        # blocul se vede în cadru
    early_a = grab_frame(p.render(preview=True)["path"], 0.4, 960, 540, width=320).astype(int)
    early_b = grab_frame(base.render(preview=True)["path"], 0.4, 960, 540, width=320).astype(int)
    assert np.abs(early_a - early_b).mean() < 3                        # și doar în intervalul lui (rotunjiri la 8 biți)
    # tăietura de dinainte mută blocul (ripple), ca la grafice
    p.remove_range(0.0, 0.5)
    assert abs(p.tl.motion[0].start - 0.5) < 0.05


# parametri de probă pentru blocurile cu câmpuri obligatorii speciale (restul primesc un text)
_DET_PARAMS = {
    "stat": {"value": 12500, "suffix": " lei", "label": "în prima lună"},
    "bars": {"labels": ["ian", "feb", "mar"], "values": [3, 7, 12]},
    "line_chart": {"values": [1, 3, 2, 8]},
    "compare": {"left_label": "Înainte", "right_label": "După", "left_value": "3", "right_value": "40"},
    "day_counter": {"from": 1, "to": 30, "label": "zile"},
    "orbit_words": {"text": "Momentum is the most powerful force", "times": [0.1, 0.4, 0.7, 0.9, 1.2, 1.5],
                    "emphasis": ["powerful"]},
    "stack_title": {"word": "MOMENTUM", "top": "the most powerful", "accent": "force", "reveal": "glow"},
    "pin": {"label": "aici", "x": 0.5, "y": 0.5},
    "list": {"items": ["Ofertă clară", "Un pas", "Dovadă"]},
    "steps": {"items": ["Filmezi", "Montăm", "Postezi"]},
    "extrude": {"word": "MOMENTUM"},
    "review": {"name": "Ana", "text": "Super serviciu, recomand"},
    "comment_reply": {"user": "ion", "text": "Cât costă?"},
    "progress": {"value": 80, "label": "gata"},
    "ill_walk": {"goal": "$10K", "from": "$0"},
    "ill_steps": {"steps": ["$1K", "$10K", "$100K"]},
    "ill_desk": {"items": ["+$1,200", "Client nou"]},
}


@needs_chrome
def test_blocks_draw_the_same_frame_in_any_order():
    """Regula din protocolul OpenFilm: același t = aceeași imagine, oricare ar fi ordinea cadrelor. Randarea împarte
    blocurile lungi în bucăți pe mai multe procese, deci o bucată pornește din mijloc; un bloc care depinde de cadrul
    dinainte „sare” la îmbinare. Prinde: ScrambleText (litere după numărul de desenări), blur negativ din easing cu
    overshoot (CSS invalid, rămâne valoarea veche), `to` / onUpdate care nu revin la un seek înapoi."""
    import io
    import random
    import shutil

    from PIL import Image

    from vedit.motion import engine

    W, H, DUR = 270, 480, 3.0
    style = mo.resolve_style("iman", {"accent": "#E8B04B", "dark": "#101010", "dark2": "#181818"})
    times = [round(DUR * (i + 0.5) / 8, 3) for i in range(8)]
    order = times[:]
    random.Random(7).shuffle(order)

    def small(x):  # media pe 8x8: zgomotul de rasterizare de pe margini se pierde, un element schimbat nu
        h, w = x.shape[0] // 8 * 8, x.shape[1] // 8 * 8
        return x[:h, :w].reshape(h // 8, 8, w // 8, 8, 4).mean((1, 3))

    def shots(page, ts):
        cdp = engine._Pipe(W, H)
        try:
            cdp.open((page / "index.html").as_uri(), W, H)
            engine._wait_ready(cdp, "test")
            out = {}
            for t in ts:
                cdp.eval(f"window.__vedit.seek({t:.6f})")
                out[t] = small(np.asarray(Image.open(io.BytesIO(cdp.shot())).convert("RGBA"), np.float32))
            return out
        finally:
            cdp.close()

    try:
        engine.ill_model()
        has_ill = True
    except engine.MotionError:                # personajul scenelor ilustrate nu e instalat (CI)
        has_ill = False
    bad = {}
    for block, spec in mo.BLOCK_HELP.items():
        if block.startswith(("ae_", "bl_", "gd_", "hf_")) or block in ("image_card", "logo_reveal", "scene_card", "float_cards"):
            continue
        if block.startswith("ill_") and not has_ill:
            continue
        p = _DET_PARAMS.get(block) or {k: "Patruzeci de clienți" for k, t in spec["params"].items() if t == "str*"}
        page = engine.page_for(block, p, style, W, H, DUR, {})
        try:
            a, b = shots(page, times), shots(page, order)
        finally:
            shutil.rmtree(page, ignore_errors=True)
        worst = max(float(np.abs(a[t] - b[t]).max()) for t in times)
        if worst > 64:  # zgomotul de rasterizare (text cu blur și umbră) stă sub ~52; un element schimbat trece de 100
            bad[block] = round(worst)
    assert not bad, f"blocuri care depind de ordinea cadrelor: {bad}"


@needs_chrome
def test_inspect_finds_cut_text_and_reel_check_reports_it(vhome, talking_video, monkeypatch):
    from vedit.motion import engine
    from vedit.motion.engine import inspect

    style = mo.resolve_style("iman", {"accent": "#E8B04B"})
    ok = inspect("headline", {"text": "Patruzeci de clienți"}, style, 360, 640, 3)
    assert ok == {"cut": [], "fonts": [], "error": ""}
    long = "Antidisestablishmentarianismului" * 2        # peste validare: doar ca să vedem că verificarea prinde
    r = inspect("lower_third", {"name": long}, style, 360, 640, 3)
    assert r["cut"] and r["cut"][0][0] == "edge" and len(r["cut"][0][2]) >= 2

    p = Project("cut")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 6)
    p.set_format("9:16")
    p.motion_add("lower_third", 1.0, 4.0, {"name": "Ana Pop"})
    assert "tăiat" not in p.reel_check()
    monkeypatch.setattr(engine, "inspect", lambda *a, **k: {"cut": [("box", "Ana Pop", [1.0, 1.5])],
                                                           "fonts": ["Fraunces"], "error": ""})
    rep = p.reel_check()
    assert "textul „Ana Pop” e tăiat de caseta lui" in rep and "fontul „Fraunces” nu s-a încărcat" in rep


@needs_chrome
def test_motion_blur_averages_the_shutter_without_dark_halo(tmp_path):
    """Motion blur (obturator 180°, media pe alfa premultiplicat): pe o mișcare rapidă apar margini semi-transparente,
    iar culoarea lor rămâne a textului (alb), nu se închide spre negru (haloul de la media pe alfa simplu)."""
    import cv2

    style = mo.resolve_style("iman", {"accent": "#E8B04B", "dark": "#101010", "dark2": "#181818"})
    p = {"text": "Momentum is the most powerful force", "times": [0.1, 0.4, 0.7, 0.9, 1.2, 1.5], "layout": "fly"}
    sharp = mo.render_frames("orbit_words", p, style, 270, 480, 24, 2.0, tmp_path / "s")
    blur = mo.render_frames("orbit_words", {**p, "_blur": 6}, style, 270, 480, 24, 2.0, tmp_path / "b")

    def frame(d, i):
        return cv2.imread(str(Path(d) / f"{i:05d}.png"), cv2.IMREAD_UNCHANGED).astype(np.float32)

    diffs = [np.abs(frame(sharp, i) - frame(blur, i)).mean() for i in range(48)]
    i = int(np.argmax(diffs))
    assert diffs[i] > 1.0                                   # blur-ul schimbă cadrele cu mișcare
    b, s = frame(blur, i), frame(sharp, i)
    soft = lambda x: (x[..., 3] > 20) & (x[..., 3] < 200)  # noqa: E731  marginile semi-transparente
    assert soft(b).sum() > soft(s).sum()                    # blur-ul lățește marginile
    # pe alfa simplu, media cu pixelii transparenți (negri) ar închide marginile; pe premultiplicat rămân ca textul
    assert b[soft(b)][:, :3].mean() > 0.8 * s[soft(s)][:, :3].mean()


@needs_chrome
def test_numbers_follow_the_spoken_language():
    from vedit.motion import engine

    style = mo.resolve_style("iman", {"accent": "#E8B04B"})
    out = {}
    for lang in ("", "en"):
        p = {"value": 1250000, "prefix": "$", **({"_lang": lang} if lang else {})}
        page = engine.page_for("stat", p, style, 270, 480, 2.0, {})
        cdp = engine._Pipe(270, 480)
        try:
            cdp.open((page / "index.html").as_uri(), 270, 480)
            engine._wait_ready(cdp, "stat")
            cdp.eval("window.__vedit.seek(1.9)")
            out[lang] = cdp.eval("document.getElementById('num').textContent")
        finally:
            cdp.close()
    assert out == {"": "$1.250.000", "en": "$1,250,000"}
