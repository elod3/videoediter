"""Motoarele gd_* (Godot) și hf_* (Hyperframes): rețete, instalator fixat, sandbox, cadre reale cu alfa."""
import re
import shutil

import numpy as np
import pytest

from vedit import motion as mo
from vedit.motion import engine, engines as en, external as ex
from vedit.project import Project

needs_gd = pytest.mark.skipif(not en.available("godot"), reason="fără Godot-ul lui vedit")
needs_hf = pytest.mark.skipif(not en.available("hyperframes"), reason="fără Hyperframes")
needs_box = pytest.mark.skipif(not en.sandbox_ok(), reason="fără bwrap")
ALB = '<div style="position:absolute;left:0;top:0;width:50%;height:100%;background:rgba(255,255,255,.5)"></div>'
CUB = """
func build():
	camera(Vector3(0, 0, 4))
	var m := mat("#ffffff")
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.albedo_color.a = 0.5
	var q := QuadMesh.new()
	mesh(q, m)
func at(t):
	cam.position.x = t
"""


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("VEDIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("VEDIT_ENGINES_AUTOINSTALL", "0")


def _style():
    return mo.resolve_style(next(iter(mo.styles_list())))


def _still(block, params, at=0.0, w=270, h=480, dur=1.0):
    import cv2

    return cv2.imdecode(np.frombuffer(engine.still(block, params, _style(), w, h, dur, at), np.uint8),
                        cv2.IMREAD_UNCHANGED)


def test_blocks_registered_and_validated(tmp_path):
    for b in ("gd_script", "gd_project", "gd_model", "gd_confetti", "gd_reveal", "hf_script", "hf_project"):
        assert b in mo.BLOCK_HELP and b in mo.blocks_help()
    with pytest.raises(ValueError, match="GDScript"):
        mo.validate("gd_script", {"code": 3}, 2, {})
    with pytest.raises(ValueError, match="există pe disc"):
        mo.validate("gd_model", {"model": str(tmp_path / "nu.glb")}, 3, {})
    (tmp_path / "x.txt").write_text("x")
    with pytest.raises(ValueError, match=".glb"):
        mo.validate("gd_model", {"model": str(tmp_path / "x.txt")}, 3, {})
    assert mo.hits("gd_confetti", {}, 2.0, 3.0) == [("pop", 2.0, 0)]


def test_pins_and_own_godot(monkeypatch, tmp_path):
    """Sume fixate, iar Godot-ul din PATH (al omului, pentru jocuri) nu e folosit niciodată."""
    assert all(re.fullmatch(r"[0-9a-f]{64}", p[1]) for p in en.GODOT_PINS.values())
    g = tmp_path / "bin" / "godot"
    g.parent.mkdir()
    g.write_text("#!/bin/sh\n")
    g.chmod(0o755)
    monkeypatch.setenv("PATH", str(g.parent))
    monkeypatch.setattr(en.bs, "opt_dir", lambda: tmp_path / "opt")
    monkeypatch.delenv("VEDIT_GODOT", raising=False)
    with pytest.raises(en.EngineError, match="vedit-engines install godot"):
        en.godot()


def test_code_and_paths_refused_in_locked_job(monkeypatch, tmp_path, talking_video):
    from vedit.guard import GuardError

    monkeypatch.setattr(en, "sandbox_ok", lambda: False)
    monkeypatch.setenv("VEDIT_PROJECT_LOCK", "p")
    for b in ("gd_script", "hf_script"):
        with pytest.raises(GuardError):
            mo.validate(b, {"code": "x"}, 1, {})
    p = Project("p")
    p.add_asset(talking_video)
    p.add_clip("a0", 0, 2)
    glb = tmp_path / "afara.glb"
    glb.write_bytes(b"x")
    with pytest.raises(GuardError):
        p.motion_add("gd_model", 0, 1.5, {"model": str(glb)})


def test_cache_follows_project_files(tmp_path):
    d = tmp_path / "pr"
    d.mkdir()
    (d / "index.html").write_text("a")
    a = ex.cache_extra("hf_project", {"path": str(d)})
    (d / "index.html").write_text("ab")
    assert ex.cache_extra("hf_project", {"path": str(d)}) != a


@needs_gd
def test_godot_alpha_is_straight():
    """Alb la 50%: PNG-ul trebuie să țină albul curat (255) și alfa la jumătate, nu culoare înmulțită cu alfa."""
    px = _still("gd_script", {"code": CUB})[240, 135]
    assert px[:3].min() >= 250 and 120 <= px[3] <= 136


@needs_gd
def test_godot_frames_and_determinism(tmp_path):
    job = dict(block="gd_confetti", params={}, style=_style(), width=270, height=480, fps=30, duration=1.5,
               images={})
    a = ex.render_job({**job, "out_dir": tmp_path / "a"})
    assert len(list(a.glob("*.png"))) == 45 and (a / ".done").exists()
    import cv2

    f = cv2.imread(str(a / "00030.png"), cv2.IMREAD_UNCHANGED).astype(int)
    assert f[..., 3].max() > 200 and (f[..., 3] == 0).mean() > 0.5
    s = _still("gd_confetti", {}, at=1.0, dur=1.5).astype(int)      # cadrul din preview = cadrul din render
    assert np.abs(s - f).mean() < 1.0


@needs_gd
def test_godot_script_error_is_reported():
    with pytest.raises(en.EngineError, match="nu_exista"):
        _still("gd_script", {"code": "func build():\n\tnu_exista()\n"})


@needs_gd
@needs_box
def test_godot_sandbox_and_project_untouched(tmp_path):
    """Un proiect Godot de pe disc se randează, dar scriptul lui nu poate scrie în el și nu vede home-ul."""
    d = tmp_path / "joc"
    d.mkdir()
    (d / "project.godot").write_text('config_version=5\n[application]\nconfig/name="t"\n')
    (d / "s.gd").write_text('extends Node3D\nfunc _ready():\n\tvar f := FileAccess.open("res://scris.txt", '
                            'FileAccess.WRITE)\n\tif f: f.store_string("x")\n')
    (d / "s.tscn").write_text(
        '[gd_scene load_steps=4 format=3]\n[ext_resource type="Script" path="res://s.gd" id="1"]\n'
        '[sub_resource type="StandardMaterial3D" id="m"]\nshading_mode = 0\nalbedo_color = Color(1, 0, 0, 1)\n'
        '[sub_resource type="BoxMesh" id="b"]\nmaterial = SubResource("m")\n'
        '[node name="R" type="Node3D"]\nscript = ExtResource("1")\n'
        '[node name="Cam" type="Camera3D" parent="."]\ntransform = Transform3D(1,0,0,0,1,0,0,0,1,0,0,3)\n'
        '[node name="B" type="MeshInstance3D" parent="."]\nmesh = SubResource("b")\n')
    before = sorted(x.name for x in d.rglob("*"))
    px = _still("gd_project", {"path": str(d), "scene": "res://s.tscn", "camera": "Cam"})[240, 135]
    assert px[2] > 240 and px[0] < 20 and px[3] == 255
    assert sorted(x.name for x in d.rglob("*")) == before


@needs_box
def test_box_has_no_network_and_no_home(tmp_path):
    w = tmp_path / "w"
    w.mkdir()
    from pathlib import Path

    log = en.run_boxed(["sh", "-c", f"ls -A {Path.home()} | wc -l; ls /sys/class/net; ip -o link 2>/dev/null | wc -l; "
                                    "echo x > ok"], w, [], {}, 20)
    assert log.split()[0] in ("0", "1") and (w / "ok").exists()
    with pytest.raises(en.EngineError, match="n-a terminat"):
        en.run_boxed(["sleep", "30"], w, [], {}, 0.5)


@needs_hf
def test_hyperframes_frames(tmp_path):
    job = dict(block="hf_script", params={"code": ALB}, style=_style(), width=270, height=480, fps=30, duration=0.5,
               images={})
    a = ex.render_job({**job, "out_dir": tmp_path / "a"})
    assert sorted(x.name for x in a.glob("*.png")) == [f"{i:05d}.png" for i in range(15)]
    import cv2

    f = cv2.imread(str(a / "00007.png"), cv2.IMREAD_UNCHANGED)
    assert f[240, 40, :3].min() >= 250 and 120 <= f[240, 40, 3] <= 136 and f[240, 220, 3] == 0


@needs_hf
def test_hyperframes_seek_and_project(tmp_path):
    code = '<div id="a" style="position:absolute;width:60px;height:480px;background:#f00"></div>' \
           '<script>tl.to("#a",{x:210,duration:1,ease:"none"},0)</script>'
    assert _still("hf_script", {"code": code}, at=0.0)[200, 30, 3] == 255
    assert _still("hf_script", {"code": code}, at=0.95)[200, 30, 3] == 0
    d = tmp_path / "pr"
    d.mkdir()
    shutil.copy(ex.HERE / "runtime" / "gsap.min.js", d)
    (d / "index.html").write_text(
        '<!doctype html><html><body style="margin:0"><script src="gsap.min.js"></script><div id="root" '
        'data-composition-id="main" data-start="0" data-width="270" data-height="480" data-duration="1" '
        'style="width:270px;height:480px;background:#0f0"></div><script>window.__timelines={main:gsap.timeline('
        '{paused:true}).to({},{duration:1})}</script></body></html>')
    assert _still("hf_project", {"path": str(d)})[200, 100, 1] > 240


def _cube_glb(path, normals=False, material="Gazon"):
    """Un cub de 1 m în .glb, ca din programele de arhitectură: fără normale, cu nume de material."""
    import json
    import struct

    v = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], "<f4")
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6],
                  [0, 6, 4], [1, 5, 7], [1, 7, 3]], "<u2")
    blob = v.tobytes() + f.tobytes()
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
         "materials": [{"name": material, "pbrMetallicRoughness": {"baseColorFactor": [.5, .5, .5, 1]}}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [0, 0, 0],
                        "max": [1, 1, 1]}, {"bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR"}],
         "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 96},
                         {"buffer": 0, "byteOffset": 96, "byteLength": 72}],
         "buffers": [{"byteLength": len(blob), "uri": "x.bin"}]}
    from vedit.assets3d import pack_glb

    path.write_bytes(pack_glb(json.dumps(j).encode(), {"x.bin": blob}.__getitem__))
    assert struct.unpack("<I", path.read_bytes()[8:12])[0] == path.stat().st_size
    return path


def test_edges_skip_triangle_diagonals(tmp_path):
    from vedit.motion.edges import model_edges

    e = model_edges(_cube_glb(tmp_path / "c.glb"))
    assert e.shape == (12, 6)                                  # 12 muchii, nu și cele 6 diagonale
    assert np.allclose(np.linalg.norm(e[:, 3:] - e[:, :3], axis=1), 1)


@needs_gd
@pytest.mark.skipif(not (en.scans_dir() / "grass_diff.jpg").exists(), reason="fără materialele scanate")
def test_godot_real_look_and_reveal(tmp_path):
    """Un model fără texturi și fără normale iese cu material scanat după nume; planșa e albastră înainte de val."""
    g = str(_cube_glb(tmp_path / "c.glb"))
    a = _still("gd_model", {"model": g, "light": "day"}, at=1.0, dur=2.0)
    solid = a[a[..., 3] > 250][:, :3].astype(float)
    assert len(solid) > 3000 and solid[:, 1].mean() > solid[:, 0].mean() + 8 and solid.std() > 12     # verde, cu textură
    p = {"model": g, "at": 1.6, "_draft": True}
    before, after = (_still("gd_reveal", p, at=t, dur=3.5)[..., :3].reshape(-1, 3).mean(0) for t in (0.8, 3.4))
    assert before[0] > before[2] * 2 and after[1] > after[0] * 0.8


def test_assets3d_rules(tmp_path, monkeypatch):
    import zipfile

    from vedit import assets3d as a3
    from vedit.sources import SourceError

    monkeypatch.setattr(en, "scans_dir", lambda: tmp_path / "scans")
    g = _cube_glb(tmp_path / "c.glb")
    ok = dict(name="Masă", title="Masa", author="Ana", url="https://sketchfab.com/x")
    with pytest.raises(SourceError, match="nu merge"):
        a3.add(tmp_path, g, lic="CC-BY-NC", **ok)
    assert "gd_model" in a3.add(tmp_path, g, lic="CC-BY", **ok)
    assert "Ana, CC-BY" in (tmp_path / "3d" / "CREDITE.md").read_text(encoding="utf-8")
    with pytest.raises(SourceError, match="id:"):
        a3.get(tmp_path, "polyhaven", "../../etc", "model")
    import cv2

    png = cv2.imencode(".png", np.full((8, 8, 3), 90, np.uint8))[1].tobytes()
    with zipfile.ZipFile(tmp_path / "m.zip", "w") as z:
        for n in ("T_Oak_BaseColor.png", "T_Oak_Normal.png", "T_Oak_Roughness.png"):
            z.writestr(n, png)
    a3.add(tmp_path, tmp_path / "m.zip", "stejar", "Oak", "Quixel", "Fab Standard", "https://www.fab.com/listings/x")
    assert (tmp_path / "scans" / "stejar_arm.jpg").exists()
    with pytest.raises(SourceError, match="material de bază"):
        a3.add(tmp_path, tmp_path / "m.zip", "oak", "Oak", "Q", "CC0", "https://x.y/z")


def test_kit_is_pinned_for_every_system_we_ship():
    for name, (ver, plats) in en.KIT.items():
        assert set(plats) == {"linux-x64", "macos-arm64", "windows-x64"}, name
        assert all(ver in url and url.startswith("https://") and re.fullmatch(r"[0-9a-f]{64}", sha) for url, sha, _ in plats.values())
