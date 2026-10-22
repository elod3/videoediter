"""Skill-urile color-theory și sound-theory, măsurate: mix_check, sfx_auto fără mascare, biblioteca de sunete
(lovitura la început, ce se aude pe telefon) și color_check (pielea, cadranele, subiectul față de fundal)."""
import json

import cv2
import numpy as np
import pytest

from vedit import colorcheck, mixcheck, sfxlib
from vedit.faces import Face
from vedit.project import Project
from vedit.sfx import SR, write_wav
from vedit.timeline import Music, Sfx
from vedit.transcribe import Transcript, Word


def _burst(freq: float | None, dur: float = 0.4, at: float = 0.0, sr: int = SR) -> np.ndarray:
    t = np.arange(int(sr * (at + dur))) / sr
    x = np.zeros_like(t)
    on = t >= at
    sig = np.sin(2 * np.pi * freq * t) if freq else np.random.default_rng(1).standard_normal(len(t)) * 0.3
    x[on] = sig[on] * np.exp(-(t[on] - at) * 8)
    return np.stack([x, x], 1).astype(np.float32)


def test_analyze_sfx_phone_and_peak():
    low = mixcheck.analyze_sfx(_burst(60))
    noise = mixcheck.analyze_sfx(_burst(None))
    late = mixcheck.analyze_sfx(_burst(1000, at=0.5))
    assert low.phone < mixcheck.PHONE_MIN < 0.5 < noise.phone
    assert late.peak == pytest.approx(0.5, abs=0.03) and low.peak < 0.05
    assert -40 < noise.loud < 0


def test_check_masking_desync_layers_and_music():
    info = {"a": mixcheck.SfxInfo(0.0, 0.3, 0.5, -16.0), "late": mixcheck.SfxInfo(0.4, 0.8, 0.5, -16.0),
            "low": mixcheck.SfxInfo(0.0, 0.3, 0.01, -16.0)}
    words = [(1.05, "gratuit"), (3.0, "apoi")]
    loud = Sfx(id="x0", kind="impact", at=1.0, volume_db=0)
    out = mixcheck.check([loud], words, lambda s: info["a"], voice_db=-20)
    assert any("mascare" in i.msg and "gratuit" in i.msg for i in out)
    quiet = Sfx(id="x0", kind="impact", at=1.0, volume_db=-20)        # −36 dBFS, 16 dB sub voce: nu ascunde
    assert not mixcheck.check([quiet], words, lambda s: info["a"], voice_db=-20)
    out = mixcheck.check([Sfx(id="x1", kind="impact", at=2.0, volume_db=-30)], words, lambda s: info["late"])
    assert any("lovește abia" in i.msg for i in out)
    out = mixcheck.check([Sfx(id="x2", kind="whoosh", at=5.0, volume_db=-30)], [], lambda s: info["low"])
    assert any("telefonului" in i.msg and i.sev == "P1" for i in out)
    many = [Sfx(id=f"x{k}", kind="pop", at=6.0 + 0.1 * k, volume_db=-30) for k in range(3)]
    out = mixcheck.check(many, [], lambda s: info["a"])
    assert any("sună deodată" in i.msg for i in out) and any("într-o secundă" in i.msg for i in out)
    out = mixcheck.check([], words, lambda s: info["a"], music=Music(asset="m", volume_db=-8, duck=False))
    assert any("duck=false" in i.msg for i in out) and any("prea tare" in i.msg for i in out)


def test_mix_check_and_sfx_auto_unmask(vhome, talking_video):
    p = Project("mix")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 6)
    words = [Word(i=k, start=0.5 + 0.6 * k, end=0.5 + 0.6 * k + 0.4, text=f"cuvânt{k}") for k in range(9)]
    p.set_transcript("a0", Transcript(words=words))
    p.sfx_add("impact", words[3].start - 0.02, volume_db=6)               # pe începutul unui cuvânt, tare
    rep = p.mix_check()
    assert "mascare" in rep and "cuvânt3" in rep and "vocea:" in rep
    p.sfx_remove("all")
    p.graphic_add("title_card", words[5].start, words[5].start + 1.2, text="Titlu")   # impactul cade pe cuvânt
    p.sfx_auto(transitions=False, punch_ins=False, volume_db=6)
    assert any(x.kind == "impact" and x.volume_db < 6 - 3 for x in p.tl.sfx)          # coborât sub prag
    assert "mascare" not in p.mix_check()


def test_sfxlib_audit_trims_late_hits_and_pick_prefers_audible(tmp_path, monkeypatch):
    root = tmp_path / "lib"
    (root / "impact").mkdir(parents=True)
    (root / "whoosh").mkdir()
    write_wav(root / "impact" / "late.wav", _burst(800, dur=0.6, at=0.8))
    write_wav(root / "whoosh" / "low.wav", _burst(60, dur=0.7))
    write_wav(root / "whoosh" / "air.wav", _burst(None, dur=0.7))
    idx = {"impact": [{"file": "impact/late.wav", "q": 1}],
           "whoosh": [{"file": "whoosh/low.wav", "q": 2}, {"file": "whoosh/air.wav", "q": 1}]}
    (root / "index.json").write_text(json.dumps(idx))
    monkeypatch.setenv("VEDIT_SFX_DIR", str(root))
    fixed = sfxlib.audit(root)
    assert fixed == {"impact": 1}
    new = sfxlib.index(root)
    assert new["impact"][0]["peak"] < 0.06
    assert {x["file"]: x["phone"] < mixcheck.PHONE_MIN for x in new["whoosh"]} == {"whoosh/low.wav": True,
                                                                                     "whoosh/air.wav": False}
    # sunetul de calitate mai bună (q 2) e doar bas: pe telefon nu se aude, deci alege celălalt
    assert {sfxlib.pick("whoosh", t / 10).name for t in range(20)} == {"air.wav"}


def _skin(h: int, w: int, bgr=(120, 150, 205)) -> np.ndarray:
    return np.full((h, w, 3), bgr, np.uint8)


def test_color_check_reads_skin_quadrants_and_separation():
    img = _skin(200, 200)
    face = [Face(x=0.25, y=0.25, w=0.5, h=0.5)]
    r = colorcheck.read(img, None, face)
    assert r.skin_angle == pytest.approx(colorcheck.SKIN_LINE, abs=colorcheck.SKIN_TOL)
    assert not any("pielea" in n for n in r.notes)
    sick = colorcheck.read(_skin(200, 200, (110, 175, 175)), None, face)       # spre galben-verde
    assert any("bolnavă" in n for n in sick.notes)
    red = colorcheck.read(_skin(200, 200, (150, 130, 210)), None, face)        # spre roșu-magenta
    assert any("congestionată" in n for n in red.notes)
    flat = colorcheck.read(np.full((100, 100, 3), (60, 120, 200), np.uint8))   # o singură culoare caldă
    assert flat.quadrants == 1 and any("un singur cadran" in n for n in flat.notes)
    split = np.zeros((100, 100, 3), np.uint8)
    split[:, :50] = (60, 120, 210)                                             # cald
    split[:, 50:] = (200, 140, 60)                                             # rece
    assert colorcheck.read(split).quadrants >= 2
    # subiectul luminos pe fundal întunecat se desparte; același subiect pe fundal la fel de luminos, nu
    scene = np.full((200, 200, 3), 40, np.uint8)
    scene[50:150, 60:140] = (150, 170, 200)
    mask = np.zeros((200, 200), np.float32)
    mask[50:150, 60:140] = 1
    assert colorcheck.read(scene, mask).d_l > 30
    same = np.full((200, 200, 3), (150, 170, 200), np.uint8)
    r = colorcheck.read(same, mask)
    assert any("nu se desparte" in n for n in r.notes)
    burnt = colorcheck.read(np.full((100, 100, 3), 255, np.uint8), None, [Face(x=0.2, y=0.2, w=0.6, h=0.6)])
    assert any("arsă" in n for n in burnt.notes)


def test_color_check_tool_on_project_frame_and_image(vhome, talking_video):
    p = Project("cc")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 3)
    rep = p.color_check(1.0)
    assert "cadrul de la 1.00s" in rep and "cadrane ocupate" in rep
    img = p.dir / "renders" / "thumb.png"
    cv2.imwrite(str(img), _skin(90, 160))
    assert "thumb.png" in p.color_check(path=str(img))


def test_guides_exist_and_hook_points_to_them():
    import subprocess
    import sys
    from pathlib import Path

    from vedit.mcp_server import GUIDES

    root = Path(__file__).resolve().parents[1]
    for rel in GUIDES.values():
        assert (root / "skills" / rel).is_file(), rel
    hook = root / "scripts" / "hooks" / "motion_skills.py"

    def ctx(prompt: str) -> str:
        return subprocess.run([sys.executable, str(hook)], input=json.dumps({"prompt": prompt}), text=True, check=True,
                              capture_output=True).stdout

    assert "sound-theory" in ctx("fă sunetul mai bun") and "color-theory" in ctx("contrastul din thumbnail")
    assert ctx("salut, ce faci") == ""
