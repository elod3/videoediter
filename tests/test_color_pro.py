"""Culoarea de nivel următor: secundara de piele, look-ul de film, halation, materialul log."""
import numpy as np
import pytest

from vedit import style as S
from vedit.project import Project


def _lab(rgb):
    return S.rgb_to_lab(np.array([rgb], dtype="float64"))[0]


def _apply(rgb, **adj):
    lab = S._transfer(S.rgb_to_lab(np.array([rgb], dtype="float64")), None, None, 0.0, S.Adjust(**adj))
    return lab[0]


def test_skin_secondary_moves_only_skin():
    skin, sky, grass = (0.78, 0.57, 0.45), (0.35, 0.55, 0.85), (0.30, 0.60, 0.25)
    h = lambda lab: float(np.degrees(np.arctan2(lab[2], lab[1])))  # noqa: E731
    before, after = _lab(skin), _apply(skin, skin_hue=10)
    assert 6 < h(after) - h(before) <= 10.5                      # pielea se rotește spre galben
    assert abs(after[0] - before[0]) < 0.5                       # luminozitatea rămâne
    for other in (sky, grass, (0.5, 0.5, 0.5)):
        assert np.allclose(_apply(other, skin_hue=10), _lab(other), atol=0.3)
    c = lambda lab: float(np.hypot(lab[1], lab[2]))  # noqa: E731
    assert c(_apply(skin, skin_sat=0.7)) < 0.8 * c(before)
    assert abs(c(_apply(sky, skin_sat=0.7)) - c(_lab(sky))) < 0.3


def test_film_curve_shoulder_toe_density():
    black, white, grey = _apply((0, 0, 0), film=1), _apply((1, 1, 1), film=1), _apply((0.466, 0.466, 0.466), film=1)
    assert 2 < black[0] < 6 and 93 < white[0] < 97               # negrul ridicat, albul sub plafon
    assert abs(grey[0] - _lab((0.466, 0.466, 0.466))[0]) < 3     # griul mediu rămâne pe loc
    # contrastul din mijloc crește: distanța dintre două griuri medii e mai mare decât înainte
    lo, hi = (0.35, 0.35, 0.35), (0.6, 0.6, 0.6)
    assert _apply(hi, film=1)[0] - _apply(lo, film=1)[0] > _lab(hi)[0] - _lab(lo)[0]
    red = (0.85, 0.15, 0.12)
    assert _apply(red, film=1)[0] < _lab(red)[0] - 3             # culoarea saturată e mai densă
    pale = (1.0, 0.9, 0.85)
    cc = lambda lab: float(np.hypot(lab[1], lab[2]))  # noqa: E731
    assert cc(_apply(pale, film=1)) < 0.85 * cc(_lab(pale))      # luminile își pierd culoarea
    assert "film" in S.PRESETS and S.PRESETS["film"].film > 0


def test_log_curves_match_published_reference_values():
    # valorile de referință din colour-science (18% gri codat)
    assert abs(float(S.log_decode(0.410557184750733, "slog3")) - 0.18) < 1e-6
    assert abs(float(S.log_decode(0.423311448760136, "vlog")) - 0.18) < 1e-6
    assert abs(float(S.log_decode(0.48827245852686763, "applelog")) - 0.18) < 1e-6
    assert abs(float(S.log_decode(95 / 1023, "slog3"))) < 1e-9   # negrul S-Log3 = cod 95
    m = np.linalg.inv(S._rgb_to_xyz(S._PRIM["rec709"])) @ S._rgb_to_xyz(S._PRIM["sgamut3cine"])
    assert np.allclose(m.sum(1), 1, atol=1e-6)                   # albul rămâne alb
    assert abs(m[0, 0] - 1.6269) < 2e-3 and abs(m[1, 1] - 1.4179) < 2e-3   # matricea din documentul Sony
    for prof, enc in (("slog3", 0.410557184750733), ("vlog", 0.423311448760136), ("applelog", 0.48827245852686763)):
        out = S.log_to_display(np.array([[enc] * 3, [0.0] * 3, [1.0] * 3]), prof)
        assert np.allclose(out[0], 0.461, atol=0.01)             # gri mediu → gri mediu sRGB
        assert out[1].max() < 0.02 and out[2].min() > 0.97
        ramp = S.log_to_display(np.linspace(0.1, 1, 60)[:, None].repeat(3, 1), prof)[:, 0]
        assert np.all(np.diff(ramp) >= -1e-9)                    # monoton


def test_color_input_profile_and_manufacturer_lut(vhome, tmp_path):
    from vedit.ff import run
    from vedit.style import grab_frame

    # un cadru „log”: gri plat la codul gri-ului mediu S-Log3 (0,41), cu o bandă mai deschisă
    talking_video = str(tmp_path / "log.mp4")
    run(["-y", "-f", "lavfi", "-i", "color=0x696969:s=320x180:r=30:d=3", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=3", "-vf", "drawbox=x=0:y=0:w=160:h=180:color=0x8c8c8c:t=fill",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", talking_video])

    p = Project("log")
    aid = p.add_asset(talking_video).split(":")[0]
    p.add_clip(aid, 0.0, 2.0)
    with pytest.raises(ValueError, match="profile"):
        p.color_input(aid)
    with pytest.raises(ValueError, match="profil necunoscut"):
        p.color_input(aid, profile="clog9")
    msg = p.color_input(aid, profile="slog3")
    assert "S-Log3" in msg and p.tl.inputs[aid].endswith("in_slog3.cube")
    assert S.check_cube(p.tl.inputs[aid]) == 49
    plain = Project("plain")
    a2 = plain.add_asset(talking_video).split(":")[0]
    plain.add_clip(a2, 0.0, 2.0)
    f_log = grab_frame(p.render(preview=True)["path"], 1.0, 320, 180).astype(int)
    f_raw = grab_frame(plain.render(preview=True)["path"], 1.0, 320, 180).astype(int)
    assert np.abs(f_log - f_raw).mean() > 8                      # conversia chiar se aplică la randare
    assert abs(int(f_log[45, 120].mean()) - 118) < 8             # 0,41 codat S-Log3 = gri mediu → ~0,46 sRGB
    assert f_log[45, 40].mean() - f_log[45, 120].mean() > f_raw[45, 40].mean() - f_raw[45, 120].mean()  # contrast
    assert "scoasă" in p.color_input(aid, profile="none") and aid not in p.tl.inputs
    # LUT-ul producătorului: un .cube din proiect; unul stricat e refuzat
    good = p.dir / "sony.cube"
    S.write_lut(good, adj=S.Adjust(contrast=1.2), size=9)
    assert "LUT sony.cube" in p.color_input(aid, lut=str(good)) and S.check_cube(p.tl.inputs[aid]) == 9
    bad = p.dir / "rau.cube"
    bad.write_text("LUT_3D_SIZE 2\n0 0 0\nmovie=/etc/passwd\n")
    with pytest.raises(ValueError, match="linie necunoscută"):
        p.color_input(aid, lut=str(bad))


def test_halation_node_adds_red_glow_next_to_highlights(vhome, tmp_path):
    """Un pătrat alb pe negru: lângă el apare halou roșu (R > G > B), departe de el nu se schimbă nimic."""
    from vedit.ff import run
    from vedit.style import grab_frame

    src = str(tmp_path / "alb.mp4")
    run(["-y", "-f", "lavfi", "-i", "color=black:s=640x360:r=30:d=2", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
         "-vf", "drawbox=x=260:y=120:w=120:h=120:color=white:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", src])
    p = Project("halo")
    aid = p.add_asset(src).split(":")[0]
    p.add_clip(aid, 0.0, 2.0)
    cid = p.tl.clips[0].id
    graph = {"nodes": [{"id": "i", "type": "in"}, {"id": "h", "type": "halation", "params": {"size": 2, "intensity": 0.8}},
                       {"id": "o", "type": "out"}],
             "edges": [{"src": "i", "dst": "h", "port": "in"}, {"src": "h", "dst": "o", "port": "in"}]}
    import json
    p.clip_nodes(cid, json.dumps(graph))
    f = grab_frame(p.render(preview=True)["path"], 1.0, 640, 360, width=640).astype(int)
    h, w = f.shape[:2]
    near = f[h // 2 - 10:h // 2 + 10, int(w * 0.385):int(w * 0.40)].reshape(-1, 3).mean(0)   # imediat lângă pătrat
    far = f[10:30, 10:30].reshape(-1, 3).mean(0)
    assert near[0] > 10 and near[0] > 1.8 * near[1] and near[1] >= near[2]
    assert far.max() < 8
