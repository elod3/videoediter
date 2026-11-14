"""Motorul de ascultare (vedit/listen.py): partea DSP pe media sintetică randată cu ffmpeg / numpy, cusăturile
ferestrelor Beat This! cu un model fals, indexul și căutarea CLAP cu vectori falși. Fără descărcări: modelele
reale se testează doar dacă VEDIT_LISTEN_MODELS arată spre un director cu ele."""
import json
import os
import time
import wave
from pathlib import Path

import numpy as np
import pytest
from drums import drum_track

from vedit import listen as L
from vedit.ff import run
from vedit.project import Project

SR = 22050


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    """Fără modele și fără rețea, cu excepția testelor marcate `real` (care folosesc VEDIT_LISTEN_MODELS)."""
    real = os.environ.get("VEDIT_LISTEN_MODELS")
    monkeypatch.setenv("VEDIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("VEDIT_LISTEN_OFFLINE", "1")
    monkeypatch.setenv("VEDIT_LISTEN_MODELS", str(tmp_path / "nomodels"))
    L._SESS.clear()
    L._TEXT_CACHE.clear()
    yield real


def _wav(path: Path, y: np.ndarray, sr: int = SR) -> str:
    y = np.clip(y, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((y * 32767).astype(np.int16).tobytes())
    return str(path)


def _fmeasure(est, ref, tol=0.07):
    est, ref = np.asarray(est), np.asarray(ref)
    tp, used = 0, set()
    for r in ref:
        j = int(np.abs(est - r).argmin())
        if abs(est[j] - r) <= tol and j not in used:
            used.add(j)
            tp += 1
    p, rc = tp / max(len(est), 1), tp / max(len(ref), 1)
    return 2 * p * rc / (p + rc) if p + rc else 0.0


# ------------------------------------------------------------------ DSP
def test_mel_banks_are_sane():
    fb = L._mel_slaney(513, 64, 50, 14000, 48000)
    assert fb.shape == (513, 64) and fb.min() >= 0
    assert (fb.sum(0) > 0).all()                                 # fiecare filtru prinde cel puțin un bin
    peaks = fb.argmax(0)
    assert (np.diff(peaks) >= 0).all()                           # filtrele urcă în frecvență
    k = L._mel_kaldi()
    # ca în Kaldi / torchaudio: la 512 puncte FFT câteva filtre de jos (mai înguste decât un bin) rămân goale
    assert k.shape == (257, 128) and k[-1].sum() == 0 and (k.sum(0) > 0).sum() >= 120


def test_feature_shapes():
    y = np.random.default_rng(0).standard_normal(48000 * 3).astype(np.float32) * 0.1
    assert L.clap_features(y).shape == (1, 1001, 64)             # 3 s se repetă până la 10 s (repeatpad)
    assert L.ast_features(y[:16000 * 3]).shape == (1, 1024, 128)
    times, chunks = L.clap_windows(np.zeros(48000 * 25, np.float32))
    assert times == [0.0, 10.0, 15.0] and all(len(c) == L.CLAP_LEN for c in chunks)


def test_peaks_minimal_postprocessing():
    lg = np.full(200, -5.0)
    lg[[10, 60, 61, 120]] = [2.0, 3.0, 3.0, 1.0]                 # 60 și 61 egale: un singur vârf, la mijloc
    lg[122] = 0.5                                                 # sub vecinul mai mare (±3 cadre): nu e vârf
    assert list(L._peaks(lg)) == [0.2, 1.21, 2.4]


def test_beat_this_window_stitching(monkeypatch):
    """Cusăturile dintre ferestrele de 1500 de cadre: un model fals care întoarce prima bandă a spectrului trebuie
    să dea înapoi exact spectrul, pe toată lungimea, inclusiv în ultima fereastră mutată la final."""
    class Fake:
        def run(self, _, feeds):
            x = feeds["spect"][0, :, 0]
            return [x[None].copy(), -x[None].copy()]

    n = 4000
    ramp = np.linspace(1, 9, n).astype(np.float32)
    monkeypatch.setattr(L, "_session", lambda key, path: Fake())
    monkeypatch.setattr(L, "model_dir", lambda name, download=True: Path("/nu-exista"))
    monkeypatch.setattr(L, "beat_this_logmel", lambda y: np.repeat(ramp[:, None], 128, 1))
    beat, down = L.beat_this(np.zeros(10))
    assert beat.shape == (n,) and np.allclose(beat, ramp) and np.allclose(down, -ramp)
    short = ramp[:300]
    monkeypatch.setattr(L, "beat_this_logmel", lambda y: np.repeat(short[:, None], 128, 1))
    assert np.allclose(L.beat_this(np.zeros(10))[0], short)


def test_rhythm_from_beats():
    beats = np.arange(0.5, 30, 0.5)                              # 120 BPM
    r = L._rhythm(beats, beats[::4], "test")
    assert abs(r["bpm"] - 120) < 0.1 and r["meter"] == 4 and r["stability"] == 1.0
    assert L._rhythm(beats, beats[::3], "test")["meter"] == 3


def _tone(freqs, dur, sr=SR):
    t = np.arange(int(dur * sr)) / sr
    return sum(np.sin(2 * np.pi * f * t) for f in freqs) / len(freqs)


def test_key_estimate_major_and_minor():
    hz = lambda n: 440 * 2 ** ((n - 69) / 12)  # noqa: E731
    # Sol major: I-IV-V-I (sol si re, do mi sol, re fa# la)
    prog = [[67, 71, 74], [60, 64, 67], [62, 66, 69], [67, 71, 74]]
    y = np.concatenate([_tone([hz(n) for n in ch] + [hz(ch[0] - 12)], 2.0) for ch in prog])
    k = L.key_estimate(L.chroma(y.astype(np.float32)))
    assert k["key_en"] == "G", k
    # La minor: i-iv-V-i (la do mi, re fa la, mi sol# si)
    prog = [[69, 72, 76], [62, 65, 69], [64, 68, 71], [69, 72, 76]]
    y = np.concatenate([_tone([hz(n) for n in ch] + [hz(ch[0] - 12)], 2.0) for ch in prog])
    assert L.key_estimate(L.chroma(y.astype(np.float32)))["key_en"] == "Am"


def test_structure_finds_the_loud_middle(tmp_path):
    """Liniștit (8 măsuri) → tare, alt timbru (16 măsuri) → liniștit (8): granițele la ±1 măsură, mijlocul e
    secțiunea cea mai tare, iar momentele au o intrare la începutul lui."""
    bpm, bar = 120, 2.0
    quiet = drum_track(str(tmp_path / "q.wav"), bpm, dur=16, offset=0.0, hat_level=0.05)
    loud = drum_track(str(tmp_path / "l.wav"), bpm, dur=32, offset=0.0, hat_level=0.6)
    yq = L.load(str(tmp_path / "q.wav"), SR) * 0.15
    yl = L.load(str(tmp_path / "l.wav"), SR)
    t = np.arange(len(yl)) / SR
    yl = yl + 0.3 * np.sin(2 * np.pi * 220 * t) * (np.sin(2 * np.pi * 2 * t) > 0)   # un sintetizator peste
    y = np.concatenate([yq, yl, yq]).astype(np.float32)
    f = _wav(tmp_path / "piece.wav", y / np.abs(y).max() * 0.9)
    dur = len(y) / SR
    loud_ = L.loudness(f)
    bounds = list(np.arange(0, dur - 0.25, bar)) + [dur]
    ch = L.chroma(y)
    tim, har, bl = L._bar_features(y, SR, bounds, ch, 2048, np.array(loud_["M"]))
    secs = L.structure(bounds, tim, har, bl)
    edges = [s["t0"] for s in secs[1:]]
    assert any(abs(e - 16) <= bar for e in edges) and any(abs(e - 48) <= bar for e in edges), secs
    mid = max(secs, key=lambda s: s["lufs"])
    assert mid["t0"] >= 14 and mid["t1"] <= 50 and secs[0]["label"] == "intro"
    mom = L.moments(secs, loud_, bounds, bl)
    assert any(m["kind"] in ("drop", "intrare") and abs(m["t"] - 16) <= bar for m in mom), mom


def test_sfx_shape_and_spectrum():
    sr = 48000
    t = np.arange(int(0.8 * sr)) / sr
    hit = np.random.default_rng(1).standard_normal(len(t)) * np.exp(-t * 18)
    s = L.sfx_shape(hit, sr)
    assert s["attack_ms"] < 15 and s["shape"].startswith("lovitură") and s["peak"] < 0.02 and 0.1 < s["audible"] < 0.2
    riser = np.sin(2 * np.pi * np.cumsum(np.linspace(200, 2000, len(t))) / sr) * np.linspace(0.01, 1, len(t)) ** 2
    assert L.sfx_shape(riser, sr)["shape"].startswith("urcare")
    sub = L.spectrum(np.sin(2 * np.pi * 50 * t), sr)
    assert sub["phone"] < 0.05 and sub["bands"]["sub"] + sub["bands"]["bas"] > 0.9
    assert "NU se aude pe telefon" in L._spec_line(sub)
    bright = L.spectrum(np.sin(2 * np.pi * 3000 * t), sr)
    assert bright["phone"] > 0.95 and bright["bands"]["prezență"] > 0.9


# ------------------------------------------------------------------ analiza întreagă, fără modele
def test_analyze_offline_music_and_cache(tmp_path):
    ref = drum_track(str(tmp_path / "d.wav"), 117, dur=24, offset=0.37)
    f = str(tmp_path / "d.wav")
    t0 = time.monotonic()
    info = L.analyze(f)
    first = time.monotonic() - t0
    assert info["kind"] == "music" and info["models"] == ["numpy"]       # fără AST/CLAP/Beat This!
    assert abs(info["rhythm"]["bpm"] - 117) < 2
    assert _fmeasure(info["rhythm"]["beats"], ref) > 0.9
    text = L.describe(info)
    for part in ("MUZICĂ", "BPM", "energie (0-9", "structură", "tăieturi curate"):
        assert part in text, text
    t0 = time.monotonic()
    again = L.analyze(f)
    assert again == info and time.monotonic() - t0 < first / 3        # a doua oară: din cache
    w = L._window(info, 5.0, 10.0)
    assert all(5 <= c["t"] < 10 for c in w["cuts"]) and all(5 <= b < 10 for b in w["rhythm"]["beats"])


def test_analyze_short_sound_is_sfx(tmp_path):
    sr = 48000
    t = np.arange(int(0.5 * sr)) / sr
    f = _wav(tmp_path / "hit.wav", np.random.default_rng(2).standard_normal(len(t)) * np.exp(-t * 25) * 0.8, sr)
    info = L.analyze(f)
    assert info["kind"] == "sfx" and info["sfx"]["attack_ms"] < 15
    assert "EFECT SONOR" in L.describe(info) and "atac" in L.describe(info)


def test_file_key_follows_content(tmp_path):
    a = _wav(tmp_path / "a.wav", np.zeros(1000))
    b = _wav(tmp_path / "b.wav", np.zeros(1000))
    c = _wav(tmp_path / "c.wav", np.ones(1000) * 0.1)
    assert L.file_key(a) == L.file_key(b) != L.file_key(c)


# ------------------------------------------------------------------ biblioteca: index + căutare (vectori falși)
def _fake_clap(monkeypatch):
    """Vector „CLAP” fals: banda de frecvență dominantă (jos / mijloc / sus) ca one-hot; textul după cuvinte."""
    def audio(chunks):
        out = []
        for c in chunks:
            p = np.abs(np.fft.rfft(c[:48000])) ** 2
            f = np.fft.rfftfreq(len(c[:48000]), 1 / 48000)
            v = np.zeros(512, np.float32)
            v[0 if f[p.argmax()] < 300 else 1 if f[p.argmax()] < 2000 else 2] = 1
            v[3] = 0.1
            out.append(v)
        return L._norm(np.stack(out))

    def text(texts):
        out = []
        for t in texts:
            v = np.zeros(512, np.float32)
            v[0 if "boom" in t or "low" in t else 2 if "bright" in t or "click" in t else 1] = 1
            out.append(v)
        return np.stack(out)

    monkeypatch.setattr(L, "clap_audio", audio)
    monkeypatch.setattr(L, "clap_text", text)


def _library(tmp_path) -> Path:
    sfx = Path(os.environ["VEDIT_SFX_DIR"])
    sr = 48000
    t = np.arange(sr) / sr
    items = {}
    for cat, hz in (("impact", 60), ("whoosh", 900), ("click", 5000)):
        (sfx / cat).mkdir(parents=True, exist_ok=True)
        _wav(sfx / cat / f"{cat}-1.wav", 0.5 * np.sin(2 * np.pi * hz * t), sr)
        items[cat] = [{"file": f"{cat}/{cat}-1.wav", "name": f"{cat} unu", "license": "CC0 1.0"}]
    (sfx / "index.json").write_text(json.dumps(items))
    music = Path(os.environ["VEDIT_MUSIC_DIR"]) / "own"
    music.mkdir(parents=True)
    y = np.concatenate([0.5 * np.sin(2 * np.pi * 440 * np.arange(12 * sr) / sr),
                        0.5 * np.sin(2 * np.pi * 70 * np.arange(12 * sr) / sr)])
    _wav(music / "piesa.wav", y, sr)
    return sfx


def test_index_and_search(tmp_path, monkeypatch):
    _fake_clap(monkeypatch)
    _library(tmp_path)
    r = L.index_library(progress=None)
    assert r == {**r, "files": 4, "new": 4}
    assert L.index_library(progress=None)["new"] == 0                     # neschimbate: nu se refac
    hits = L.search("a big low boom", scope="sfx", top=3)
    assert hits[0]["id"] == "sfx:impact/impact-1.wav" and hits[0]["license"] == "CC0 1.0"
    assert L.search("bright click", scope="sfx")[0]["cat"] == "click"
    m = L.search("low rumble", scope="music")
    assert m[0]["id"] == "music:own/piesa.wav" and m[0]["at"] is not None and m[0]["at"] >= 2  # momentul cu bas
    like = L.vector_of(str(Path(os.environ["VEDIT_SFX_DIR"]) / "whoosh" / "whoosh-1.wav"))
    assert L.search(like=like, scope="sfx")[0]["cat"] == "whoosh"
    assert "CC0" in L.format_hits(hits, "test")


def test_library_refs_cannot_escape(tmp_path):
    _library(tmp_path)
    assert L.resolve_library("sfx:impact/impact-1.wav").name == "impact-1.wav"
    for bad in ("sfx:../music/own/piesa.wav", "sfx:/etc/passwd", "music:../../x", "other:x", "sfx:"):
        with pytest.raises(ValueError):
            L.resolve_library(bad)


# ------------------------------------------------------------------ proiect + tool-urile MCP
def test_project_listen_music_with_speech(tmp_path, monkeypatch):
    f = str(tmp_path / "beat.wav")
    drum_track(f, 120, dur=20, offset=0.0)
    vid = tmp_path / "v.mp4"
    run(["-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=12", "-f", "lavfi",
         "-i", "sine=frequency=220:duration=12", "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
         "-c:a", "aac", str(vid)])
    p = Project("listen")
    p.add_asset(str(vid), "a0")
    p.add_asset(f, "m0")
    with p.edit():
        from vedit.timeline import Clip, Music

        p.s.timeline.clips = [Clip(id="c0", asset="a0", src_in=0, src_out=12)]
        p.s.timeline.music = Music(asset="m0", src_in=2.0)
    monkeypatch.setattr(L, "project_words", lambda p: [(1.0, 1.4), (1.5, 2.0), (8.0, 9.5)])
    out = L.project_listen(p)
    assert "muzica montajului (m0)" in out and "BPM" in out
    assert "vocea peste muzică: 2 fraze" in out and "prima intră la 3.0s" in out   # timp din piesă = montaj + 2
    assert "src_in" not in out and "timp montaj = timp piesă − 2.00" in out
    with pytest.raises(ValueError, match="kind"):
        L.project_listen(p, "m0", kind="zgomot")

    from vedit import mcp_server as srv

    assert srv.audio_listen(project="listen", asset="m0", start=4, end=8).startswith("m0 [4.0-8.0 s]")
    assert srv.audio_listen(project="listen", asset="sfx:../../etc/passwd").startswith("EROARE")
    assert "EROARE" in srv.audio_search(project="listen", query="")


def test_mcp_audio_search_builds_index(tmp_path, monkeypatch):
    _fake_clap(monkeypatch)
    _library(tmp_path)
    Project("caut")
    from vedit import mcp_server as srv

    out = srv.audio_search(project="caut", query="heavy low boom", scope="sfx", top=2)
    assert "index nou: 4 fișiere" in out and "sfx:impact/impact-1.wav" in out and out.startswith("[DATE")
    out = srv.audio_search(project="caut", like="sfx:whoosh/whoosh-1.wav", scope="sfx", top=2)
    assert "sfx:whoosh/whoosh-1.wav" not in out.split(">>>")[0].split("<<<")[1].split("\n", 2)[2]


# ------------------------------------------------------------------ modelele reale (doar cu VEDIT_LISTEN_MODELS)
def test_real_models(_offline, tmp_path, monkeypatch):
    if not _offline:
        pytest.skip("fără modele locale (VEDIT_LISTEN_MODELS)")
    monkeypatch.setenv("VEDIT_LISTEN_MODELS", _offline)
    ref = drum_track(str(tmp_path / "d.wav"), 128, dur=30, offset=0.37)
    info = L.analyze(str(tmp_path / "d.wav"), "music")
    assert info["rhythm"]["method"] == "beat_this" and abs(info["rhythm"]["bpm"] - 128) < 1
    assert _fmeasure(info["rhythm"]["beats"], ref) > 0.95
    sr = 48000
    t = np.arange(int(0.6 * sr)) / sr
    f = _wav(tmp_path / "w.wav", np.random.default_rng(3).standard_normal(len(t)) * np.sin(np.pi * t / 0.6) ** 2 * 0.5, sr)
    info = L.analyze(f, "sfx")
    assert info["tags"]["top"] and info["sfx_clap"]


# ------------------------------------------------------------------ verify-sfx (vectori falși)
def _verify_library(monkeypatch):
    """impact = bas, click = sus; un „click” sonniss care e de fapt bas și un „click” CC0 tot cu bas."""
    sfx = Path(os.environ["VEDIT_SFX_DIR"])
    sr = 48000
    t = np.arange(sr) / sr
    items = {"impact": [], "click": []}
    for name, kind, hz, src in (("i1", "impact", 60, "sonniss"), ("c1", "click", 5000, "sonniss"),
                                ("bad", "click", 60, "sonniss"), ("cc0", "click", 60, "kenney")):
        (sfx / kind).mkdir(parents=True, exist_ok=True)
        _wav(sfx / kind / f"{name}.wav", 0.5 * np.sin(2 * np.pi * hz * t), sr)
        items[kind].append({"file": f"{kind}/{name}.wav", "name": name, "source": src})
    (sfx / "index.json").write_text(json.dumps(items))

    def audio(chunks):  # jos → dimensiunea 0, sus → 2
        out = []
        for c in chunks:
            p = np.abs(np.fft.rfft(c[:48000])) ** 2
            v = np.zeros(512, np.float32)
            v[0 if np.fft.rfftfreq(len(c[:48000]), 1 / 48000)[p.argmax()] < 300 else 2] = 1
            out.append(v)
        return np.stack(out)

    def text(texts):
        out = []
        for t in texts:
            v = np.zeros(512, np.float32)
            v[0 if ("impact" in t or "boom" in t) else 2 if "click" in t else 5] = 1
            out.append(v)
        return np.stack(out)

    monkeypatch.setattr(L, "clap_audio", audio)
    monkeypatch.setattr(L, "clap_text", text)
    monkeypatch.setattr("vedit.sfx.SFX_HELP", {k: "" for k in ("impact", "click", "pop", "ding", "riser")})
    return sfx


def test_verify_sfx_reports_and_moves(monkeypatch):
    sfx = _verify_library(monkeypatch)
    sus = L.verify_sfx(progress=None, top=1)
    assert sorted(s["name"] for s in sus) == ["bad", "cc0"] and all(s["best"][0][0] == "impact" for s in sus)
    rep = L.format_verify(sus, 4)
    assert "2 sunete suspecte din 4" in rep and "click 2" in rep
    done = L.apply_verify(sus, "move")
    assert done == {"move": 1, "drop": 0, "skipped": 1}                    # doar sonniss se mută
    idx = json.loads((sfx / "index.json").read_text())
    assert [i["name"] for i in idx["click"]] == ["c1", "cc0"] and (sfx / "impact" / "bad.wav").exists()
    assert not (sfx / "click" / "bad.wav").exists() and idx["impact"][-1]["moved_from"] == "click"


def test_verify_sfx_drop(monkeypatch):
    sfx = _verify_library(monkeypatch)
    sus = L.verify_sfx(progress=None, top=1)
    assert L.apply_verify(sus, "drop")["drop"] == 1
    idx = json.loads((sfx / "index.json").read_text())
    assert "bad" not in [i["name"] for i in idx["click"]] and not (sfx / "click" / "bad.wav").exists()
    assert (sfx / "click" / "cc0.wav").exists()
    with pytest.raises(ValueError):
        L.apply_verify(sus, "rename")
