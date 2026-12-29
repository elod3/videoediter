"""Blender în vedit: instalatorul, rețetele bl_*, scenele proiectului (blender_scene), sandbox-ul și cookbook-ul."""
import re
from pathlib import Path

import numpy as np
import pytest

from vedit import blender_setup as bs
from vedit import motion as mo
from vedit.motion import blender as bl
from vedit.project import Project

needs_bl = pytest.mark.skipif(not bl.available(), reason="fără Blender ≥ 4.2")
COOKBOOK = Path(__file__).resolve().parents[1] / "skills" / "motion-blender" / "references" / "cookbook.md"


def _alpha(png: bytes) -> np.ndarray:
    import cv2

    a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    assert a.ndim == 3 and a.shape[2] == 4
    return a


def test_recipes_register_as_blocks():
    assert mo.BLOCK_HELP["bl_title_3d"]["engine"] == "blender"
    assert mo.validate("bl_title_3d", {"word": "PASIV", "material": "copper"}, 2.0, {}) == []
    with pytest.raises(ValueError, match="lipsește word"):
        mo.validate("bl_title_3d", {}, 2.0, {})
    with pytest.raises(ValueError, match="Python bpy"):
        mo.validate("bl_script", {"code": 12}, 2.0, {})
    assert [k for k, _, _ in mo.hits("bl_title_3d", {"word": "X"}, 3.0, 2.0)] == ["whoosh", "impact"]
    assert "bl_scene" in mo.BLOCK_HELP and mo.BLOCK_HELP["bl_scene"]["params"]["scene"] == "str*"


def test_pinned_downloads_cover_luca_and_vps():
    """Mac-ul lui Luca (M2), laptopul și VPS-ul (Linux x64), Windows: fiecare are arhivă cu SHA256 fixat."""
    pins = bs.PINNED[bs.LTS]
    for p in ("linux-x64", "macos-arm64", "windows-x64"):
        assert re.fullmatch(r"[0-9a-f]{64}", pins[p][1])
    assert bs._sha_for(bs.LTS, "macos-arm64") == pins["macos-arm64"]


def test_install_refuses_bad_checksum(tmp_path, monkeypatch):
    """O arhivă cu alt conținut decât SHA256-ul fixat nu se instalează (și nu rămâne pe disc)."""
    src = tmp_path / "fals.tar.xz"
    src.write_bytes(b"nu e blender")
    with pytest.raises(bs.BlenderMissing, match="SHA256 greșit"):
        bs._download(src.as_uri(), tmp_path / "out.tar.xz", "0" * 64, lambda s: None)
    assert not (tmp_path / "out.tar.xz").exists() and not (tmp_path / "out.tar.xz.part").exists()


def test_scene_names_are_safe(tmp_path):
    for bad in ("../x", "A", "", "a b", "x" * 40):
        with pytest.raises(ValueError, match="numele scenei"):
            bl.scene_path(tmp_path, bad)
    assert bl.scene_path(tmp_path, "logo-3d").name == "logo-3d.blend"


def test_code_refused_in_job_without_sandbox(monkeypatch):
    """Codul bpy e Python ales de agent: într-un job (lacăt pe proiect) fără bwrap e refuzat."""
    from vedit.guard import GuardError

    monkeypatch.setenv("VEDIT_PROJECT_LOCK", "p")
    monkeypatch.setattr(bl, "sandbox_ok", lambda: False)
    with pytest.raises(GuardError, match="sandbox"):
        mo.validate("bl_script", {"code": "print(1)"}, 1.0, {})
    with pytest.raises(GuardError):
        bl.scene_exec(Path("."), "x", "print(1)", {}, 64, 64, 30, 1, {})
    monkeypatch.delenv("VEDIT_PROJECT_LOCK")
    assert mo.validate("bl_script", {"code": "print(1)"}, 1.0, {}) == []


@needs_bl
def test_recipe_renders_with_alpha():
    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    a = _alpha(bl.still("bl_title_3d", {"word": "TEST", "material": "paint"}, style, 216, 384, 2.0, 1.2))
    assert 0.01 < (a[..., 3] > 0).mean() < 0.5      # se desenează, iar fundalul e transparent


@needs_bl
def test_script_errors_point_at_the_line():
    style = mo.resolve_style("reel", {})
    with pytest.raises(bl.BlenderError, match=r"NameError.*rândul 2 din codul tău"):
        bl.still("bl_script", {"code": "camera()\nnu_exista()"}, style, 64, 64, 1.0, 0)


@needs_bl
@pytest.mark.skipif(not bl.sandbox_ok(), reason="fără bwrap")
def test_sandbox_hides_home_and_network():
    """În sandbox codul nu vede home-ul (chei, seiful vedit, alți clienți) și n-are rețea."""
    style = mo.resolve_style("reel", {})
    code = ("import os, socket\n"
            f"assert not os.path.exists({str(Path.home() / '.ssh')!r}), 'vede ~/.ssh'\n"
            f"assert not os.path.exists({str(Path.home() / '.config')!r}) or not os.listdir({str(Path.home() / '.config')!r})\n"
            "s = socket.socket()\n"
            "s.settimeout(2)\n"
            "try:\n"
            "    s.connect(('1.1.1.1', 443)); raise SystemExit('are rețea')\n"
            "except OSError:\n"
            "    pass\n"
            "camera()\n")
    _alpha(bl.still("bl_script", {"code": code}, style, 64, 64, 1.0, 0))


@needs_bl
def test_project_scene_is_a_canvas(vhome, talking_video):
    """blender_scene construiește scena în pași, blender_look o arată, bl_scene o pune pe montaj (copie înghețată,
    actualizată de următorul blender_scene), blender_undo o întoarce."""
    import cv2

    p = Project("bl")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 2)
    out = p.blender_scene("s1", "camera(lens=50, dist=10)\nb = text('A', 'huge', material=mat('emit', '#00FF00'), "
                                "depth=0, bevel=0, name='a')\nfit(b, 0.6, 0.6)\nprint('salut')", 1.0)
    assert "salut" in out and "a(font)" in out and "cadrele 0-29" in out
    out = p.blender_scene("s1", "import bpy\nbpy.data.objects['a'].location.z = ypos(0.3)\n"
                                "key(bpy.data.objects['a'], 'scale', [(0, 1), (DUR, 1.2)])")
    assert "a(font, anim)" in out
    look = p.blender_look("s1", "0,0.5")
    assert Path(look.split(" ")[0]).exists()
    p.motion_add("bl_scene", 0.5, 1.5, {"scene": "s1"})
    rev = p.tl.motion[0].params["rev"]
    p.blender_scene("s1", "bpy.data.objects['a'].location.z = ypos(0.5)")
    assert p.tl.motion[0].params["rev"] != rev      # montajul a trecut pe scena nouă
    img = cv2.imread(p.frame_at(1.0))
    green = (img[..., 1] > 200) & (img[..., 0] < 80) & (img[..., 2] < 80)
    assert green.mean() > 0.01
    p.blender_undo("s1")
    assert p.tl.motion[0].params["rev"] == rev
    assert "s1 (pe montaj: m" in p.blender_scenes()


def _snippets() -> list[tuple[str, str]]:
    md = COOKBOOK.read_text(encoding="utf-8")
    out, title = [], ""
    for m in re.finditer(r"^### ([^\n]+)$|```python\n(.*?)```", md, re.S | re.M):
        if m[1]:
            title = m[1]
        else:
            out.append((title, m[2]))
    return out


def test_cookbook_has_snippets():
    assert len(_snippets()) >= 12


@needs_bl
@pytest.mark.parametrize("title,code", _snippets(), ids=[t for t, _ in _snippets()])
def test_cookbook_snippets_run(vhome, title, code):
    """Fiecare bucată din cookbook rulează în Blender-ul instalat și desenează ceva."""
    import cv2

    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    png = vhome / "logo.png"
    im = np.zeros((120, 240, 4), np.uint8)
    im[20:100, 20:220] = (40, 40, 220, 255)
    cv2.imwrite(str(png), im)
    a = _alpha(bl.still("bl_script", {"code": code}, style, 108, 192, 2.0, 1.0, {"logo": str(png)}))
    assert a[..., 3].max() > 0, f"{title}: cadru gol"


@needs_bl
def test_draft_is_a_separate_fast_cache_at_full_size(tmp_path):
    """Preview-ul randează blocurile Blender „draft”: altă cheie de cache, cadre tot la mărimea montajului."""
    import cv2

    from vedit.motion.engine import cache_key

    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    full = {"word": "TEST", "material": "paint"}
    draft = {**full, "_draft": True}
    assert cache_key("bl_title_3d", full, style, 216, 384, 30, 0.1, {}) != \
        cache_key("bl_title_3d", draft, style, 216, 384, 30, 0.1, {})
    assert bl.job_data({"block": "bl_title_3d", "params": draft, "style": style, "width": 216, "height": 384,
                        "fps": 30.0, "duration": 0.1})["DRAFT"] is True
    out = bl.render_job({"block": "bl_title_3d", "params": draft, "style": style, "width": 216, "height": 384,
                         "fps": 30.0, "duration": 0.1, "images": {}, "out_dir": str(tmp_path / "d")})
    im = cv2.imread(str(out / "00000.png"), cv2.IMREAD_UNCHANGED)
    assert im.shape == (384, 216, 4) and (im[..., 3] > 0).mean() > 0.01


def test_crash_without_a_graphics_card_falls_back_to_cycles():
    assert bl._gpu_failure("Blender: Error   : EXCEPTION_ACCESS_VIOLATION")        # Windows fără driver OpenGL
    assert not bl._gpu_failure("Blender: NameError: context (rândul 2 din codul tău)")
