"""Blocurile ae_* (EffectCraft): registrul rețetelor, scriptul generat, randarea cu alfa și montajul cap-coadă."""
import numpy as np
import pytest

from vedit import motion as mo
from vedit.motion import effectcraft as ec
from vedit.project import Project

needs_ec = pytest.mark.skipif(not ec.available(), reason="fără EffectCraft (effectcraft-cli)")


def test_recipes_register_as_blocks():
    assert "ae_title_3d" in mo.BLOCK_HELP and mo.BLOCK_HELP["ae_title_3d"]["engine"] == "effectcraft"
    assert mo.validate("ae_title_3d", {"word": "PASIV", "top": "casa"}, 2.0, {}) == []
    with pytest.raises(ValueError, match="lipsește word"):
        mo.validate("ae_title_3d", {}, 2.0, {})
    with pytest.raises(ValueError, match="cod JSX"):
        mo.validate("ae_script", {"code": 12}, 2.0, {})
    # loviturile vin din antetul rețetei (@hits), în timp de montaj
    assert [k for k, _, _ in mo.hits("ae_title_3d", {"word": "X"}, 3.0, 2.0)] == ["whoosh", "impact"]


def test_script_carries_scene_and_style():
    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    js = ec.script_for("ae_title_3d", {"word": "X", "_scene": {"face": [0.4, 0.3, 0.2, 0.1], "luma": [.7, .4, .3]},
                                       "_caps": 0.68, "_behind": True}, style, 1080, 1920, 30, 60, {})
    assert 'var P = {"word": "X"}' in js and '"x": 0.4' in js and "CAPS = 0.68" in js and "BEHIND = true" in js
    assert "DUR = 2.000000" in js and '"accent": "#E0262B"' in js and "function reveal" in js
    code = ec.script_for("ae_script", {"code": "text(P.t);", "values": {"t": "hei"}}, style, 1080, 1920, 30, 30, {})
    assert 'var P = {"t": "hei"}' in code and code.rstrip().endswith('app.project.save(new File("block.ecproj"));')


@needs_ec
def test_recipe_and_script_render_with_alpha():
    import cv2

    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    png = mo.still("ae_title_3d", {"word": "TEST", "top": "un rând"}, style, 270, 480, 2.0, 1.2)
    a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    assert a.shape[2] == 4 and 0.01 < (a[..., 3] > 0).mean() < 0.5     # se desenează, iar fundalul e transparent
    code = 'var r = rect(W * 0.5, H * 0.1, "#2050FF"); pop(r, 0.1);'
    b = cv2.imdecode(np.frombuffer(mo.still("ae_script", {"code": code}, style, 270, 480, 1.0, 0.8), np.uint8),
                     cv2.IMREAD_UNCHANGED)
    blue = (b[..., 0] > 200) & (b[..., 2] < 80) & (b[..., 3] > 200)
    assert 0.03 < blue.mean() < 0.08
    with pytest.raises(ec.EffectCraftError, match="system"):   # sandbox-ul: fără comenzi de sistem
        mo.still("ae_script", {"code": 'system.callSystem("true");'}, style, 270, 480, 1.0, 0.5)


@needs_ec
def test_ae_block_in_the_edit(vhome, talking_video):
    import cv2

    p = Project("ae")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 3)
    p.motion_add("ae_script", 0.5, 2.5, {"code": 'var r = rect(W, H * 0.2, "#00FF00", {y: H * 0.5}); '
                                                   'keys(tr(r, "opacity"), [[0, 0], [0.2, 100]]);'})
    img = cv2.imread(p.frame_at(1.5))
    h, w = img.shape[:2]
    mid = img[int(h * 0.47):int(h * 0.53), w // 4:3 * w // 4].astype(int)
    assert (mid[..., 1] > 200).mean() > 0.9 and (mid[..., 2] < 60).mean() > 0.9   # banda verde e în cadru


@needs_ec
def test_cookbook_snippets_run():
    """Fiecare bloc ```js din skill-ul motion-effectcraft (cookbook.md) rulează în EffectCraft-ul instalat:
    documentația pentru agent nu are voie să conțină cod care nu merge."""
    import re
    import shutil
    import tempfile
    from pathlib import Path

    md = Path(__file__).resolve().parents[1] / "skills" / "motion-effectcraft" / "references" / "cookbook.md"
    snippets = re.findall(r"^### (.+?)\n.*?```js\n(.*?)```", md.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE)
    assert len(snippets) >= 20
    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    bad = []
    for title, code in snippets:
        work = Path(tempfile.mkdtemp(prefix="vedit_cook_"))
        try:
            ec._project({"block": "ae_script", "params": {"code": code, "_scene": {"face": [0.4, 0.3, 0.2, 0.1]}},
                         "style": style, "width": 540, "height": 960, "fps": 30, "duration": 2.0}, work)
        except ec.EffectCraftError as e:
            bad.append(f"{title}: {e}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    assert not bad, "\n".join(bad)


def test_looks_have_their_fonts_and_tempo():
    import shutil
    import subprocess
    from pathlib import Path

    if not shutil.which("fc-scan"):
        pytest.skip("fără fontconfig (fc-scan)")
    fonts = Path(mo.__file__).parent / "fonts"
    have = {subprocess.run(["fc-scan", "--format", "%{postscriptname}\n", str(p)], capture_output=True,
                           text=True).stdout.split("\n")[0] for p in fonts.glob("*.ttf")}
    have |= {"LeagueGothic-Regular", "Montserrat-Black"}     # fonturi variabile: instanța aleasă după nume
    for name, st in mo.styles_list().items():
        if "tempo" not in st:
            continue                                         # pachetele vechi, fără tempo
        assert st["tempo"] in ("chill", "hyper"), name
        for key in ("font_display", "font_special", "font_huge"):
            ps = ec.PS_FONTS.get(st[key])
            assert ps and ps in have, f"{name}.{key}={st[key]} fără fișier .ttf"
        mo.resolve_style(name)                               # culorile sunt valide


def test_canvas_and_phrase_sounds_follow_the_camera_and_stars():
    hs = mo.hits("ae_canvas", {"stops": ["a", "b", "c"], "times": [0, 3, 6]}, 10.0, 8.0)
    whooshes = [at for k, at, _ in hs if k == "whoosh"]
    assert len(whooshes) == 2 and abs(whooshes[0] + 0.38 - (13 - 0.5)) < 0.01   # vârful pe mijlocul zborului
    hs = mo.hits("ae_phrase", {"text": "nu muncești pentru *bani*", "times": [0, 0.3, 0.6, 0.9]}, 0.0, 3.0)
    assert ("impact", 0.9, 0) in hs                          # cuvântul cu stele e lovitura
    with pytest.raises(ValueError):
        mo.validate("ae_canvas", {}, 4.0, {})                # stops e obligatoriu


def test_sfx_auto_follows_the_tempo(vhome, talking_video):
    p = Project("tempo")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 8)
    for t in (0.5, 2.0, 3.5, 5.0):
        p.motion_add("ae_title_3d", t, t + 1.4, {"word": "UNU"})
    counts = {}
    for look in ("hyper", "iman_paper"):
        p.motion_style_set(look, palette="")
        p.sfx_auto()
        counts[look] = sum(1 for x in p.tl.sfx if x.kind == "whoosh")
    assert counts["hyper"] > counts["iman_paper"]           # chill: whoosh-uri rare


@needs_ec
def test_canvas_and_phrase_render():
    st = mo.resolve_style("iman_paper")
    a = ec.still("ae_canvas", {"stops": ["din *nimic*", "spre *ceva*"], "times": [0, 2]}, st, 270, 480, 4.0, 3.0)
    b = ec.still("ae_phrase", {"text": "nu pentru *bani*"}, mo.resolve_style("hyper"), 270, 480, 2.0, 1.2)
    import cv2

    ca = cv2.imdecode(np.frombuffer(a, np.uint8), cv2.IMREAD_UNCHANGED)
    cb = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_UNCHANGED)
    assert ca.ndim == 3 and (ca.shape[2] == 3 or ca[..., 3].min() == 255)   # canvas: pe tot ecranul, opac
    assert 0 < (cb[..., 3] > 0).mean() < 0.9                 # fraza: text peste video, restul transparent


def test_sparse_looks_skip_word_pops_and_music_lifts_on_full_scenes(vhome, talking_video):
    from vedit.render import _music_lift

    p = Project("sparse")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 8)
    p.motion_add("ae_phrase", 0.5, 3.0, {"text": "nu pentru *bani* ci pentru timp", "times": [0, 0.3, 0.6, 0.9, 1.2]})
    p.motion_add("ae_canvas", 3.5, 7.5, {"stops": ["unu", "doi"], "times": [0, 2]})
    p.motion_style_set("hyper", palette="")
    p.sfx_auto()
    assert any(x.kind == "pop" for x in p.tl.sfx)
    p.motion_style_set("iman_paper", palette="")
    p.sfx_auto()
    kinds = [x.kind for x in p.tl.sfx]
    assert "pop" not in kinds and "click" not in kinds and "impact" in kinds   # thump-uri, nu pop-uri
    lift = _music_lift(p.tl)
    assert "3.500" in lift and "7.500" in lift and "eval=frame" in lift


@needs_ec
def test_ticker_renders():
    import cv2

    png = ec.still("ae_ticker", {"phrases": ["*unu* doi", "*trei* patru"]}, mo.resolve_style("iman_neon"),
                   270, 480, 4.0, 1.0)
    a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    assert 0.002 < (a[..., 3] > 0).mean() < 0.2
