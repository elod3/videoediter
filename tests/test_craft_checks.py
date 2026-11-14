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
