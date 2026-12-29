"""Automatizările fără agent: aceleași funcții pe care le folosește și el, la un buton, pe un proiect sau pe un lot.

Totul rulează pe calculator: vocea cu Whisper, tăieturile din sunet, fețele cu un detector local. Pașii merg mereu în
ordinea din STEPS, ca subtitrările să vină după tăieturi și efectele sonore după tranziții."""
from __future__ import annotations

MODELS = {"small": "Fast", "medium": "Accurate"}
LANGS = {"": "Detect", "ro": "Romanian", "en": "English", "hu": "Hungarian", "de": "German", "es": "Spanish", "fr": "French", "it": "Italian"}


def _speech(p) -> list[str]:
    """Filmările cu sunet care chiar sunt în montaj, în ordinea lor."""
    out = dict.fromkeys(c.asset for c in p.tl.clips if c.asset in p.s.assets and p.s.assets[c.asset].has_audio)
    if not out:
        raise ValueError("montajul nu are niciun clip cu sunet pe V1")
    return list(out)


def _heard(p, o) -> list[str]:
    """Transcrie ce încă nu e transcris (Whisper), cu modelul și limba alese. Întoarce filmările în care se vorbește."""
    rows = _speech(p)
    if p.tl.narration:
        rows.append(p.tl.narration.asset)
    out = [a for a in rows if p.transcript(a, o.get("model", "small"), o.get("lang") or None).words]
    if not out:
        raise ValueError("nu am auzit vorbire")
    return out


def clean(p, o):
    if o.get("voice") == "isolate":
        for a in _speech(p):
            p.voice_isolate(a)
    else:
        for a in _speech(p):
            p.audio_clean(a, o.get("voice", "medium"))


def silences(p, o):
    for a in _speech(p):
        p.auto_cut_silence(a, noise_db=0, min_silence=float(o.get("pause", .6)), padding=float(o.get("pad", .15)))


def fillers(p, o):
    for a in _heard(p, o):
        if any(c.asset == a for c in p.tl.clips):
            p.clean_speech(a, lang=o.get("lang", ""))


def reframe(p, o):
    p.set_format(o.get("format", "9:16"))
    p.auto_reframe()


def color(p, _):
    p.color_auto()


def pacing(p, o):
    p.auto_pacing(max_static=float(o.get("static", 4)))


def subtitles(p, o):
    for a in _heard(p, o):
        p.captions(a, o.get("style", "bold_center"))
    if o.get("emphasis", True):
        for a in dict.fromkeys(w.split(":")[0] for c in p.tl.captions for w in c.word_ids or ()):
            p.captions_emphasis("auto", a)


def sounds(p, _):
    p.sfx_auto()


def music(p, o):
    import os

    f = o.get("file") or ""
    if not os.path.isfile(f):
        raise ValueError("alege o piesă")
    aid = next((a for a, m in p.s.assets.items() if os.path.realpath(m.path) == os.path.realpath(f)), None) or p.add_asset(f).split(":")[0]
    p.set_music(aid, float(o.get("db", -18)))


def voiceover(p, o):
    p.voiceover(o["script"], o.get("lang") or "ro")
    if o.get("captions", True):
        p.captions(p.tl.narration.asset, p.tl.caption_style)


# cheie -> (numele, ce face, funcția, scurtătura)
STEPS = {
    "clean": ("Clean Voice", "scoate zgomotul de fond din voce", clean, "Ctrl+Alt+1"),
    "silences": ("Cut Silences", "taie pauzele și lasă puțin aer în jurul vorbelor", silences, "Ctrl+Alt+2"),
    "fillers": ("Remove Fillers", "scoate „ăăă”, „hmm” și cuvintele repetate din greșeală", fillers, "Ctrl+Alt+3"),
    "reframe": ("Smart Reframe", "schimbă formatul și ține fața în cadru", reframe, "Ctrl+Alt+4"),
    "color": ("Auto Color", "echilibrează lumina și albul, la fel pe toate clipurile", color, "Ctrl+Alt+5"),
    "pacing": ("Punch-in Zooms", "sparge cadrele statice lungi cu o apropiere, la final de cuvânt", pacing, "Ctrl+Alt+6"),
    "subtitles": ("Create Subtitles", "transcrie cu Whisper și scrie subtitrările, cuvânt cu cuvânt", subtitles, "Ctrl+Alt+7"),
    "music": ("Add Music", "pune piesa aleasă sub voce și o coboară când se vorbește", music, None),
    "sounds": ("Add Sound Effects", "whoosh pe tranziții, pop pe grafice", sounds, "Ctrl+Alt+8"),
}


def run(p, steps: list[str], o: dict, say=lambda _: None) -> list[str]:
    """Pașii aleși, în ordinea din STEPS. Un pas care nu merge se notează și nu îi oprește pe ceilalți."""
    bad = []
    for k in STEPS:
        if k in steps:
            say(STEPS[k][0])
            try:
                STEPS[k][2](p, o)
            except Exception as e:  # noqa: BLE001 - motivul ajunge la om, lângă proiect
                bad.append(f"{STEPS[k][0]}: {e}")
    if "voiceover" in steps:
        say("Voiceover")
        voiceover(p, o)
    return bad
