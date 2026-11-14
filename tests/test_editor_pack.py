"""Pachetul de editor: catalogul Sonniss (căutare, tipuri, tăierea pe lovituri), tipurile noi de sfx și pista de
overlay-uri (blend peste montaj, doar în fereastra lui, ripple la tăieturi). Fără rețea: catalogul e în repo, iar
overlay-urile de test se fac cu ffmpeg."""
import json

import numpy as np
import pytest

from vedit import overlaylib, sfx, sfxcatalog, sfxlib
from vedit.ff import run
from vedit.probe import probe
from vedit.project import Project
from vedit.style import grab_frame
from vedit.timeline import SFX_KINDS


# ---------------------------------------------------------------- catalogul Sonniss

def test_catalog_loads_and_ids_are_stable():
    cat = sfxcatalog.load()
    assert len(cat["files"]) > 5000 and len(cat["archives"]) >= 70
    ids = [f["id"] for f in cat["files"]]
    assert len(set(ids)) == len(ids)
    assert all("__MACOSX" not in f["p"] for f in cat["files"])
    f = cat["files"][123]
    assert sfxcatalog.by_id(f["id"]) is f


def test_catalog_kinds_are_library_kinds():
    kinds = {r[0] for r in sfxcatalog.RULES}
    assert kinds <= set(SFX_KINDS) and kinds <= set(sfxlib.SHAPE)


@pytest.mark.parametrize("path,kind", [
    ("Rescopic Sound - Distinct Whooshes/Whoosh Air Fast 03.wav", "whoosh"),
    ("Cinematic Sound Design - Paper Foley/Encyclopedia Glossy Page Turn Muted.wav", "paper"),
    ("CB Sound Design - Essential Sounds Vol.01 Coins/coins_9.wav", "cash"),
    ("Federico Soler Fernandez - Effective Trailer Braams/Braam 04.wav", "braam"),
    ("344 Audio - UK Residential Room Tones/AMBRoom_Bedroom, Groundfloor_344 Audio.wav", "room_tone"),
    ("Used Bin Loops - Tape FX/Tape Stop 02.wav", "tape_stop"),
    # cuvântul întreg, nu o bucată: „dropPING” nu e ping, „loaDING” nu e ding (bug găsit cu CLAP)
    ("Sonic Bat - VFE/SBvfe2_Medium Rock Dropping 011.wav", None),
    ("UI Pack/loading_8.wav", None),
])
def test_classify(path, kind):
    assert sfxcatalog.classify(path) == kind


def test_search_ranks_editor_sounds_and_hides_game_audio():
    res = sfxcatalog.search("paper", n=10)
    assert res and all("paper" in f["p"].lower() for f in res)
    assert all(not sfxcatalog.avoided(f["p"]) for f in sfxcatalog.search("impact", n=40))
    cash = sfxcatalog.search("", kind="cash", n=5)
    assert cash and all(f["kind"] == "cash" for f in cash)


def test_split_hits_separates_a_sequence():
    sr = 48000
    hit = np.random.default_rng(1).normal(0, 0.3, (int(0.2 * sr), 2)).astype(np.float32)
    hit *= np.exp(-np.linspace(0, 6, len(hit)))[:, None]
    gap = np.zeros((int(0.6 * sr), 2), np.float32)
    x = np.vstack([hit, gap, hit * 0.8, gap, hit * 0.6])
    parts = sfxcatalog.split_hits(x, sr)
    assert len(parts) == 3
    assert len(sfxcatalog.split_hits(hit, sr)) == 1   # un singur sunet rămâne întreg


def test_bed_takes_the_steady_part():
    sr = 48000
    rng = np.random.default_rng(2)
    x = rng.normal(0, 0.05, (60 * sr, 2)).astype(np.float32)
    x[5 * sr:5 * sr + sr // 10] = 0.9           # un vârf (ușă trântită) la început
    y = sfxcatalog._bed(x, sr)
    assert abs(len(y) / sr - sfxcatalog.BED_SECONDS) < 0.01
    assert np.abs(y).max() < 0.5                 # bucata aleasă ocolește vârful


# ---------------------------------------------------------------- sfx: tipuri noi, variantă, paturi

def test_new_kinds_have_synth_fallback_except_beds(vhome):
    for k in ("transition", "cash", "paper", "braam"):
        assert sfx.sfx_path(k).exists()
    assert set(sfx.BEDS) <= set(SFX_KINDS)


def test_sfx_add_variant_and_bed(vhome, talking_video, tmp_path):
    p = Project("pk")
    p.add_asset(talking_video)
    p.add_clip(next(iter(p.s.assets)), 0, 4)
    with pytest.raises(ValueError, match="pat de sunet"):
        p.sfx_add("room_tone", 0.5, -26)
    # o bibliotecă mică: un room tone și două variante de hârtie
    root = sfxlib.lib_dir()
    idx: dict = {}
    sr = 48000
    rng = np.random.default_rng(3)
    for kind, name, dur in (("room_tone", "rt", 30.0), ("paper", "p1", 0.5), ("paper", "p2", 0.5)):
        src = tmp_path / f"{name}.wav"
        sfx.write_wav(src, rng.normal(0, 0.1, (int(dur * sr), 2)).astype(np.float32))
        assert sfxlib._add(root, idx, src, kind, name, "test", "CC0")
    sfxlib._save_index(root, idx)
    assert abs(idx["room_tone"][0]["dur"] - 25.0) < 0.01   # patul e tăiat la lungimea lui
    p.sfx_add("room_tone", 0.0, -28, dur=3.5)
    var = sfxlib.rel_path("paper", "test", "p2")
    p.sfx_add("paper", 1.0, -10, variant=var)
    with pytest.raises(ValueError, match="nu e în bibliotecă"):
        p.sfx_add("paper", 1.5, -10, variant="paper/nu-exista.wav")
    s = [x for x in p.tl.sfx if x.kind == "paper"][0]
    assert sfx.sfx_path("paper", s.at, s.variant) == root / var
    out = p.render(preview=True, name="sfx")["path"]
    assert probe(out).has_audio


# ---------------------------------------------------------------- overlay-uri

def _fake_overlays(root, tmp_path):
    """Un „light leak” (pată albă pe negru, screen) și o granulație (gri 50% + zgomot, grainmerge)."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "light_leak").mkdir()
    (root / "grain").mkdir()
    run(["-f", "lavfi", "-i", "color=c=black:s=640x360:r=30:d=2", "-vf",
         "drawbox=x=200:y=0:w=240:h=360:color=0xffa040:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         str(root / "light_leak/leak.mp4")])
    run(["-f", "lavfi", "-i", "color=c=0x808080:s=640x360:r=30:d=2", "-vf", "noise=alls=40:allf=t",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(root / "grain/grain.mp4")])
    idx = {"light_leak": [{"file": "light_leak/leak.mp4", "dur": 2.0, "blend": "screen", "name": "leak"}],
           "grain": [{"file": "grain/grain.mp4", "dur": 2.0, "blend": "grainmerge", "name": "grain"}]}
    (root / "index.json").write_text(json.dumps(idx))


def test_overlay_blends_only_in_its_window_and_ripples(vhome, talking_video, tmp_path):
    _fake_overlays(overlaylib.lib_dir(), tmp_path)
    p = Project("ov")
    p.add_asset(talking_video)
    aid = next(iter(p.s.assets))
    p.add_clip(aid, 0, 6)
    base = p.render(preview=True, name="base")["path"]
    with pytest.raises(ValueError, match="overlay necunoscut"):
        p.overlay_add("confetti", 1, 1)
    p.overlay_add("light_leak", 2.0, 1.5, opacity=1.0)
    p.overlay_add("grain", 0.0, 6.0, opacity=0.5)
    assert "overlays=2" in p.tl.view()
    out = p.render(preview=True, name="ov")["path"]
    info = probe(out)
    assert abs(info.duration - 6) < 0.1          # blend nu lungește montajul

    def frame(path, t):
        return grab_frame(path, t, info.width, info.height).astype(int)

    # grainmerge: media rămâne (doar bob), deci luminozitatea nu se schimbă
    assert abs(frame(out, 1.0).mean() - frame(base, 1.0).mean()) < 4
    assert np.abs(frame(out, 1.0) - frame(base, 1.0)).mean() > 2      # dar se vede bobul
    # screen: în fereastră cadrul se luminează, în afara ei nu (în afară de bob)
    assert frame(out, 2.7).mean() - frame(base, 2.7).mean() > 15
    assert abs(frame(out, 4.5).mean() - frame(base, 4.5).mean()) < 4
    # ripple: tai prima secundă, overlay-ul se mută odată cu imaginea
    p.remove_range(0.0, 1.0)
    ov = [o for o in p.tl.overlays if o.kind == "light_leak"][0]
    assert abs(ov.start - 1.0) < 0.05 and abs(ov.duration - 1.5) < 0.05
