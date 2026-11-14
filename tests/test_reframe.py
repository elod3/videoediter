

from vedit.faces import Face
from vedit.reframe import crop_fraction, plan, target

CWF, CHF = crop_fraction(1920, 1080, 1080, 1920)  # 9:16 din 16:9 ≈ 0.316 din lățime


def face(cx, w=0.08, cy=0.4):
    return Face(x=cx - w / 2, y=cy - w, w=w, h=2 * w)


def samples(cxs, fps=2.0, t0=0.0):
    return [(t0 + i / fps, [face(c)] if c is not None else []) for i, c in enumerate(cxs)]


def test_crop_fraction():
    assert round(CWF, 3) == 0.316 and CHF == 1.0
    assert crop_fraction(1920, 1080, 1920, 1080, 2.0) == (0.5, 0.5)


def test_steady_face_one_segment():
    segs = plan(samples([0.3, 0.31, 0.29, 0.3, 0.3, 0.32]), 0, 3, CWF, CHF)
    assert len(segs) == 1 and abs(segs[0].cx - 0.3) < 0.02 and segs[0].flag == ""


def test_subject_moves_splits_at_scene_cut():
    s = samples([0.25] * 6 + [0.75] * 6)  # t=0..5.5
    segs = plan(s, 0, 6, CWF, CHF, scene_cuts=[2.8])
    assert [(x.t0, x.t1) for x in segs] == [(0, 2.8), (2.8, 6)]
    assert abs(segs[0].cx - 0.25) < 0.01 and abs(segs[1].cx - 0.75) < 0.01
    # fără scene cut: tăietura la mijloc între eșantioane
    assert plan(s, 0, 6, CWF, CHF)[1].t0 == 2.75
    # cu refine: momentul exact găsit de detector
    assert plan(s, 0, 6, CWF, CHF, refine=lambda a, b, o, n: 2.92)[1].t0 == 2.92
    # split=False => un singur segment
    assert len(plan(s, 0, 6, CWF, CHF, split=False)) == 1


def test_single_outlier_does_not_split():
    segs = plan(samples([0.3, 0.3, 0.8, 0.3, 0.3, 0.3]), 0, 3, CWF, CHF)
    assert len(segs) == 1 and abs(segs[0].cx - 0.3) < 0.01


def test_short_segment_merged():
    segs = plan(samples([0.3] * 6 + [0.8] * 2 + [0.3] * 6), 0, 7, CWF, CHF, min_seg=1.5)
    assert all(s.t1 - s.t0 >= 1.5 for s in segs)


def test_speaker_moves_in_last_half_second():
    # 4 s pe stânga, apoi vorbitorul trece în dreapta în ultimul eșantion (fps 2 => 0,5 s): cadrul îl urmează
    segs = plan(samples([0.3] * 8 + [0.75]), 0, 4.5, CWF, CHF, min_seg=1.0)
    assert len(segs) == 2 and abs(segs[-1].cx - 0.75) < 0.01 and segs[-1].t1 == 4.5
    # o mișcare mică la coadă (fața rămâne în cadru) nu taie
    assert len(plan(samples([0.3] * 8 + [0.4]), 0, 4.5, CWF, CHF)) == 1
    # prea scurt pentru tăietură (0,15 s): cadrul se mută cât să le cuprindă pe amândouă
    s = samples([0.3] * 8 + [0.5], fps=2.0)
    one = plan(s, 0, 4.15, CWF, CHF, refine=lambda a, b, o, n: 4.0)
    assert len(one) == 1 and abs(one[0].cx - 0.5) <= 0.4 * CWF + 1e-3 and one[0].cx > 0.3


def test_two_faces_fit_or_wide():
    close = target([face(0.45), face(0.55)], CWF, CHF)
    assert abs(close[0] - 0.5) < 0.01 and close[2] == 2 and close[3] is False
    far = target([face(0.2, w=0.1), face(0.8)], CWF, CHF)
    assert abs(far[0] - 0.2) < 0.01 and far[3] is True  # încadrat pe cea mai mare
    # fețele mici din fundal sunt ignorate
    bg = target([face(0.2, w=0.1), face(0.9, w=0.03)], CWF, CHF)
    assert bg[2] == 1 and bg[3] is False


def test_no_face_and_gaps():
    assert plan(samples([None, None]), 0, 1, CWF, CHF)[0].flag == "no_face"
    segs = plan(samples([None, 0.4, None, 0.4]), 0, 2, CWF, CHF)
    assert len(segs) == 1 and abs(segs[0].cx - 0.4) < 0.01


def test_auto_reframe_end_to_end(vhome, moving_face_video):
    from vedit.probe import probe
    from vedit.project import Project

    p = Project("rf")
    p.add_asset(moving_face_video)
    p.add_clip("a0", 0, 6)
    p.set_format("9:16")
    rep = p.auto_reframe(punch_in=0.15)
    assert "Punch-in x1.15 aplicat pe 1 clipuri (c0r1)" in rep
    clips = p.tl.clips
    assert len(clips) == 2, rep
    assert abs(clips[0].src_out - 3.0) < 0.1                      # tăietura exact la schimbarea de poziție
    assert abs(clips[0].crop.cx - (120 + 130) / 1280) < 0.05, rep  # față stânga
    assert abs(clips[1].crop.cx - (900 + 130) / 1280) < 0.05, rep  # față dreapta
    assert [c.crop.zoom for c in clips] == [1.0, 1.15]
    assert abs(p.tl.duration - 6) < 0.05
    out = p.render(preview=True)
    assert probe(out["path"]).height == 960


def test_auto_reframe_sees_a_move_after_the_last_sample(vhome, tmp_path):
    """Omul se mută la 3,2 s, clipul se termină la 3,5: coada clipului (după ultimul eșantion de la 2 cadre/s) se
    privește des, deci tăietura de încadrare cade pe mutare, nu cu 0,2 s înaintea ei (cadru pe locul încă gol)."""
    import pytest
    cv2 = pytest.importorskip("cv2")
    from synth import face_image

    from vedit.ff import run
    from vedit.project import Project

    face = face_image(tmp_path)
    if face is None:
        pytest.skip("fără rețea pentru imaginea de test")
    png = tmp_path / "f.png"
    cv2.imwrite(str(png), cv2.resize(face, (260, 260)))
    src = tmp_path / "muta.mp4"
    run(["-y", "-f", "lavfi", "-i", "color=c=gray:s=1280x720:r=25:d=5", "-loop", "1", "-t", "5", "-i", str(png),
         "-f", "lavfi", "-i", "sine=f=200:d=5", "-filter_complex",
         "[0:v][1:v]overlay=x='if(lt(t,3.2),120,900)':y=230:shortest=1[v]", "-map", "[v]", "-map", "2:a",
         "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-t", "5", str(src)])
    p = Project("muta")
    aid = p.add_asset(str(src)).split(":")[0]
    p.add_clip(aid, 0.0, 3.5)
    p.set_format("9:16") if hasattr(p, "set_format") else p.timeline_format("9:16")
    p.auto_reframe()
    last = p.tl.clips[-1]
    assert last.crop.cx > 0.6, p.tl.view()          # finalul clipului e încadrat pe locul nou (fața la ~0,8)
    assert p.tl.clips[0].crop.cx < 0.3
    assert abs(last.src_in - 3.2) < 0.1, last.src_in
