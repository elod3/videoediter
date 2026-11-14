"""cut_check (tăieturi ascultate pe sunet) și frame_check (încadrare + text), pe date construite."""
import numpy as np
import pytest

from vedit import cutcheck, framecheck
from vedit.timeline import BRoll, Clip, Crop, Timeline
from vedit.transcribe import Transcript, Word

cv2 = pytest.importorskip("cv2")


def _env(spans, dur=20.0):
    """Anvelopă: vorbire (-20 dB) pe intervalele date, fond (-60 dB) în rest."""
    e = np.full(int(dur / cutcheck.HOP), -60.0, np.float32)
    for a, b in spans:
        e[int(a / cutcheck.HOP):int(b / cutcheck.HOP)] = -20.0
    return e


def _tr(spans):
    return Transcript(words=[Word(i=i, start=a, end=b, text=f"cuv{i}") for i, (a, b) in enumerate(spans)])


def _tl(clips, **kw):
    return Timeline(width=1080, height=1920, fps=30, clips=clips, **kw)


SPEECH = [(1.0, 2.0), (2.6, 4.0), (5.0, 6.0), (8.0, 9.5)]


def _run(clips, **kw):
    tl = _tl(clips, **kw)
    return cutcheck.check(tl, {"a0": _tr(SPEECH)}, envs={"a0": _env(SPEECH)})


def test_clean_cuts_pass():
    issues, stats = _run([Clip(id="c0", asset="a0", src_in=0.85, src_out=2.2),
                          Clip(id="c1", asset="a0", src_in=4.85, src_out=6.3)])
    assert issues == [], [i.line() for i in issues]
    assert stats["cadre"] == 2


def test_cut_inside_sound_and_clipped_ending():
    issues, _ = _run([Clip(id="c0", asset="a0", src_in=0.85, src_out=3.2),      # iese în mijlocul lui cuv1
                      Clip(id="c1", asset="a0", src_in=5.4, src_out=6.02)])     # intră în cuv2, final la 20 ms
    text = "\n".join(i.line() for i in issues)
    assert "c0 se termină în mijlocul unui sunet" in text and "cuv1" in text
    assert "c1 începe în mijlocul unui sunet" in text
    assert "finalul vine la" in text
    assert all(i.sev == "P1" for i in issues[:3])


def test_split_clip_is_not_a_cut():
    """Un clip despărțit pentru punch-in (aceeași sursă, fără gol) nu e tăietură de sunet."""
    issues, _ = _run([Clip(id="c0", asset="a0", src_in=0.85, src_out=3.2),
                      Clip(id="c1", asset="a0", src_in=3.2, src_out=4.3, crop=Crop(zoom=1.25))])
    assert not [i for i in issues if "sunet" in i.msg or "lipește" in i.msg]


def test_flash_half_jump_double_cut_metronome():
    clips = [Clip(id="c0", asset="a0", src_in=0.85, src_out=2.2),
             Clip(id="c1", asset="a0", src_in=2.45, src_out=2.55),                       # 3 cadre
             Clip(id="c2", asset="a0", src_in=4.85, src_out=6.3, crop=Crop(zoom=1.0)),
             Clip(id="c3", asset="a0", src_in=7.85, src_out=9.8, crop=Crop(zoom=1.08))]  # +8%
    tl = _tl(clips, broll=[BRoll(id="b0", asset="a1", src_in=0, start=1.45, duration=1.5)])  # la 3 cadre de tăietură
    issues, _ = cutcheck.check(tl, {"a0": _tr(SPEECH)}, envs={"a0": _env(SPEECH)})
    text = "\n".join(i.line() for i in issues)
    assert "c1 ține 3 cadre" in text
    assert "același cadru mărit cu 8%" in text
    assert "două tăieturi una după alta" in text
    same = [Clip(id=f"c{i}", asset="a0", src_in=i * 2.0, src_out=i * 2.0 + 1.5) for i in range(6)]
    issues, stats = cutcheck.check(_tl(same), {}, beat=True)
    assert any("metronom" in i.msg for i in issues) and "1-1-2" in issues[0].fix


def test_report_text():
    issues, stats = _run([Clip(id="c0", asset="a0", src_in=0.85, src_out=2.2)])
    assert "nimic de corectat" in cutcheck.report(issues, stats)


# ---------------- frame_check ----------------
class F:  # o față ca faces.Face
    def __init__(self, x, y, w, h, lm=None):
        self.x, self.y, self.w, self.h, self.lm = x, y, w, h, lm


def _frame(w=540, h=960, v=90):
    return np.full((h, w, 3), v, np.uint8)


def _text(img, text, y, scale, color=(255, 255, 255), thick=2):
    out = img.copy()
    cv2.putText(out, text, (40, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)
    return out


def test_text_size_contrast_and_safe_zone():
    clean = _frame()
    ok = framecheck.read(_text(clean, "CASA PASIVA", 500, 1.6, thick=4), clean, [])
    assert len(ok.lines) == 1 and ok.lines[0].h > 0.03 and ok.lines[0].contrast > 4.5
    assert ok.notes == []
    tiny = framecheck.read(_text(clean, "text prea mic pentru telefon", 500, 0.4, thick=1), clean, [])
    assert any(sev == "P1" and "nu se citește" in m for sev, m in tiny.notes)
    faint = framecheck.read(_text(clean, "CASA PASIVA", 500, 1.6, color=(140, 140, 140), thick=4), clean, [])
    assert any("contrast" in m for _, m in faint.notes)
    low = framecheck.read(_text(clean, "CASA", 900, 1.6, thick=4), clean, [])
    assert any("sub descriere" in m for _, m in low.notes)
    wide = _frame(960, 540)                                  # pe orizontal nu există interfață peste clip
    assert not any("descriere" in m for _, m in framecheck.read(_text(wide, "CASA", 500, 1.6, thick=4), wide, []).notes)


def test_text_on_full_card_and_noise():
    clean = _frame()
    card = np.zeros_like(clean)
    card[:] = (61, 200, 255)                                 # galben
    card = _text(card, "CADOURI", 500, 2.2, color=(46, 32, 163), thick=6)
    r = framecheck.read(card, clean, [F(0.3, 0.2, 0.4, 0.3)])
    assert len(r.lines) == 1 and r.lines[0].contrast > 3
    assert not any("acoperită" in m for _, m in r.notes)     # cartonașul pe tot ecranul acoperă fața voit
    rng = np.random.default_rng(0)
    noisy = np.clip(clean.astype(int) + rng.integers(-12, 13, clean.shape), 0, 255).astype(np.uint8)
    assert framecheck.read(noisy, clean, []).lines == []     # zgomotul de compresie nu e text


def test_framing_rules():
    v = _frame()
    good = framecheck.read(v, v, [F(0.3, 0.33, 0.4, 0.25, lm=[0.42, 0.45, 0.58, 0.45, 0.5, 0.5])])
    assert good.notes == [] and abs(good.eyes - 0.45) < 0.01
    low = framecheck.read(v, v, [F(0.3, 0.62, 0.4, 0.25, lm=[0.42, 0.74, 0.58, 0.74, 0.5, 0.8])])
    assert any("aer deasupra" in m for _, m in low.notes) and any("sub descrierea" in m for _, m in low.notes)
    small = framecheck.read(v, v, [F(0.45, 0.4, 0.1, 0.08, lm=[0.47, 0.43, 0.53, 0.43, 0.5, 0.45])])
    assert any("nu se vede expresia" in m for _, m in small.notes)
    h = _frame(960, 540)
    # orizontal: omul stă în dreapta și se uită tot spre dreapta
    nose = framecheck.read(h, h, [F(0.6, 0.15, 0.2, 0.35, lm=[0.66, 0.3, 0.74, 0.3, 0.73, 0.36])])
    assert any("spațiu de privire" in m for _, m in nose.notes)
    covered = framecheck.read(_text(v, "XXXXXXXX", 480, 3.0, thick=30), v, [F(0.1, 0.4, 0.8, 0.12)])
    assert any("acoperită" in m for _, m in covered.notes)


# ---------------- pauze cu prag automat, voce separată ----------------
def test_silences_auto_finds_pauses_over_noise(tmp_path, vhome):
    """Zgomot de fond la ~-34 dB (afară): pragul fix de -35 nu găsește nimic, cel automat găsește pauzele."""
    from vedit import analyze
    from vedit.ff import run
    from vedit.project import Project

    src = str(tmp_path / "afara.mp4")
    voice = "0.4*sin(2*PI*220*t)*(between(t,1,3)+between(t,4.5,7)+between(t,8,9.5))"
    run(["-y", "-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=10", "-f", "lavfi", "-i",
         f"aevalsrc='{voice}+0.03*(random(0)*2-1)':s=48000:d=10", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", src])
    assert analyze.silences(src, -35, 0.5) == []
    auto = analyze.silences_auto(src, 0.5)
    assert len(auto) in (3, 4) and abs(auto[1][0] - 3.0) < 0.15 and abs(auto[1][1] - 4.5) < 0.15
    p = Project("afara")
    aid = p.add_asset(src).split(":")[0]
    with pytest.raises(ValueError, match="noise_db=0"):
        p.auto_cut_silence(aid, -35, 0.5, 0.1)
    p.auto_cut_silence(aid, 0, 0.5, 0.1)
    assert len(p.tl.clips) == 3 and 5.5 < p.tl.duration < 7.2


def test_voice_isolate_needs_demucs_and_swaps_audio(tmp_path, vhome, monkeypatch, talking_video):
    from vedit import edit_ops
    from vedit.probe import probe
    from vedit.project import Project

    p = Project("voce")
    aid = p.add_asset(talking_video).split(":")[0]
    monkeypatch.setattr(edit_ops, "demucs_bin", lambda: None)
    with pytest.raises(RuntimeError, match="Demucs nu e instalat"):
        p.voice_isolate(aid)
    # un „demucs” de test: scrie ca voce un ton de 880 Hz, cât sursa
    fake = tmp_path / "demucs"
    fake.write_text("#!/bin/sh\nout=$5; in=$6\nmkdir -p \"$out/htdemucs_ft/in\"\n"
                    "ffmpeg -v error -y -f lavfi -i sine=frequency=880:duration=8 \"$out/htdemucs_ft/in/vocals.wav\"\n")
    fake.chmod(0o755)
    monkeypatch.setattr(edit_ops, "demucs_bin", lambda: str(fake))
    assert "vocea separată" in p.voice_isolate(aid)
    assert aid in p.tl.voice and abs(probe(p.tl.voice[aid]).duration - 8.0) < 0.1
    p.add_clip(aid, 0.0, 2.0)
    out = p.render(preview=True)["path"]
    import subprocess

    from vedit.ff import ffmpeg_bin
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", out, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.int16).astype(float)
    spec = np.abs(np.fft.rfft(x[:8000]))
    assert abs(int(spec.argmax()) - 880) < 15          # se aude vocea separată, nu tonul de 220 Hz al sursei
    assert "sunetul e din nou cel original" in p.voice_isolate(aid, off=True) and aid not in p.tl.voice


def test_client_recipe_keeps_look_and_skeleton_not_content(vhome, talking_video):
    from vedit.project import Project
    from vedit.timeline import Motion

    p = Project("aprobat")
    aid = p.add_asset(talking_video).split(":")[0]
    p.add_clip(aid, 0.0, 6.0)
    with pytest.raises(ValueError, match="client_link"):
        p.client_recipe("list")
    p.client_link("client-test")
    assert "nu are rețete" in p.client_recipe("list")
    with p.edit() as tl:
        tl.motion_style, tl.caption_style = "cadou", "karaoke"
        tl.motion.append(Motion(id="m0", block="word_card", start=1.5, end=2.5,
                                params={"word": "SECRET", "top": "prețul nostru", "tone": "accent", "enter": "hyper"}))
    text = p.client_recipe("save", "reel-sfat")
    assert "word_card" in text and "tone=accent" in text and "25%" in text
    assert "SECRET" not in text and "prețul" not in text            # conținutul nu intră în rețetă
    q = Project("urmator")
    q.add_clip(q.add_asset(talking_video).split(":")[0], 0.0, 4.0)
    q.client_link("client-test")
    out = q.client_recipe("apply", "reel-sfat")
    assert q.tl.motion_style == "cadou" and q.tl.caption_style == "karaoke" and q.tl.motion == []
    assert "scheletul" in out and "Nu copia textele" in out
    with pytest.raises(ValueError, match="inexistentă"):
        q.client_recipe("show", "alta")
    with pytest.raises(ValueError, match="numele rețetei"):
        q.client_recipe("show", "../x")


def test_snap_puts_edges_in_the_pause_not_on_whisper_times():
    """Whisper dă cuvântul [2.6, 4.2] deși sunetul se termină la 4.0 și următorul începe la 5.0 (cu cuvântul lui
    lungit înapoi până la 4.3): marginile ajung în liniște, cu aer, fără să intre în vecin."""
    ear = cutcheck._Ear(_env(SPEECH))
    a, b = cutcheck.snap(ear, 2.75, 4.2, 0.12, 0.12)        # intrarea dată de transcript e ÎN sunet (2.6-4.0)
    assert 2.45 <= a <= 2.6 and ear.loud(a - 0.02, a + 0.02) == 0
    assert 4.0 < b <= 4.2 and ear.loud(b - 0.02, b + 0.02) == 0
    a, b = cutcheck.snap(ear, 5.0, 6.0, 0.12, 0.3)          # ultimul fragment: 0,3 s de aer la final
    assert abs(b - 6.3) < 0.04
    a, b = cutcheck.snap(ear, 5.0, 6.0, 0.12, 0.3, lo=4.95, hi=6.1)   # vecinul din transcript limitează
    assert a >= 4.95 and b <= 6.1
    flat = cutcheck._Ear(np.full(2000, -30.0, np.float32))  # voce nedespărțită de fond: rămâne ± pad
    assert cutcheck.snap(flat, 5.0, 6.0, 0.12, 0.3) == (4.88, 6.12)


def test_broll_edge_near_a_cut_lands_on_the_cut(vhome, talking_video):
    from vedit.project import Project

    p = Project("dublu")
    aid = p.add_asset(talking_video).split(":")[0]
    p.add_clip(aid, 0.0, 2.0)
    p.add_clip(aid, 3.0, 6.0)                                # tăietură la 2.0 s
    p.broll_add(aid, 2.1, 1.5, src_in=6.0)                   # ar începe la 3 cadre după tăietură
    b = p.tl.broll[0]
    assert abs(b.start - 2.0) < 1e-6
    issues, _ = cutcheck.check(p.tl, {})
    assert not any("două tăieturi" in i.msg for i in issues)
    p.broll_add(aid, 3.2, 1.0, src_in=6.0)                   # departe de tăietură: neatins
    assert abs(p.tl.broll[1].start - 3.2) < 1e-6
