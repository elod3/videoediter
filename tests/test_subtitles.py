"""Closed captions to the Netflix standard (vedit/subtitles.py)."""
from vedit import subtitles as st
from vedit.timeline import Caption, Clip, Timeline


def tl_with(caps, cuts=()):
    edges = [0.0, *cuts, 60.0]
    clips = [Clip(id=f"c{i}", asset="a0", src_in=a, src_out=b) for i, (a, b) in enumerate(zip(edges, edges[1:]))]
    return Timeline(clips=clips, captions=caps, fps=25)


def chunks(words, start=0.0, wd=0.3, per=3):
    """Reel-style captions: `per` words each, `wd` seconds a word, back to back."""
    out, t = [], start
    for i in range(0, len(words), per):
        ws = words[i:i + per]
        out.append(Caption(start=t, end=t + wd * len(ws), text=" ".join(ws), word_durs=[wd] * len(ws)))
        t += wd * len(ws)
    return out


TEXT = ("Am construit casa asta în patru luni, cu pereți din lemn și izolație de paie. "
        "Consumul de încălzire a scăzut la o treime față de casa veche a familiei.").split()


def test_rebuilt_cues_meet_the_standard():
    tl = tl_with(chunks(TEXT))
    raw = [st.Cue(c.start, c.end, [c.text]) for c in tl.captions]
    assert st.check(raw, 25)                               # reel chunks are too short for a CC file
    cues = st.segment(tl)
    assert st.check(cues, 25) == []
    assert all(len(ln) <= 42 for c in cues for ln in c.lines) and all(len(c.lines) <= 2 for c in cues)
    assert " ".join(c.text for c in cues) == " ".join(TEXT)    # no word lost or moved
    assert any(c.lines[0].endswith(("luni,", "paie.")) for c in cues)  # breaks after punctuation


def test_line_break_never_strands_a_preposition():
    lines = st.break_lines("Am mers ieri dimineață cu toată echipa la șantierul din Brașov")
    assert lines and len(lines) == 2
    assert lines[0].split()[-1] not in st._STICKY
    assert st.break_lines("x" * 50 + " " + "y" * 50) is None


def test_cut_snapping_and_gap():
    caps = [Caption(start=10.2, end=11.0, text="Prima frază aici.", word_durs=[0.25, 0.25, 0.3]),
            Caption(start=11.05, end=12.5, text="A doua frază, ceva mai lungă.", word_durs=[0.3] * 5)]
    cues = st.segment(tl_with(caps, cuts=[10.0, 12.8]))
    assert cues[0].start == 10.0                           # in-time 0.2 s after a cut moves onto it
    assert cues[-1].end == round(12.8 - 2 / 25, 3)         # out-time before a cut runs to it, 2 frames short
    assert st.check(cues, 25) == []


def test_fast_speech_is_reported_not_hidden():
    fast = chunks(TEXT, wd=0.08)
    cues = st.segment(tl_with(fast))
    assert any("caractere pe secundă" in x for x in st.check(cues, 25))


def test_onscreen_flash():
    tl = tl_with([Caption(start=1.0, end=1.1, text="niciodată")])
    assert any("prea puțin" in x for x in st.check_onscreen(tl))


def test_srt_and_vtt_keep_two_lines():
    cues = st.segment(tl_with(chunks(TEXT)))
    srt = st.to_file(cues, "srt", offset=2.0)
    assert srt.startswith("1\n00:00:02,000 --> ")
    two = [b for b in srt.strip().split("\n\n") if len(b.split("\n")) == 4]
    assert two                                              # index, time, two lines
    assert st.to_file(cues, "vtt").startswith("WEBVTT\n\n00:00:00.000 --> ")


def test_tight_cut_keeps_the_edge_word():
    """Whisper stretches a word's end over the pause after it: a cut on the silence must keep the word."""
    from types import SimpleNamespace as W
    from vedit.captions import _inside
    costa = W(start=5.97, end=7.39)              # spoken ~5.97-6.6, then silence the model glued on
    assert _inside(costa, 4.20, 6.75)
    nu = W(start=55.74, end=56.36)               # starts a hair before the cut
    assert _inside(nu, 55.86, 57.66)
    assert not _inside(W(start=51.68, end=52.56), 49.40, 51.75)   # only 0.07 s of it inside
    assert not _inside(W(start=10.0, end=10.4), 4.20, 6.75)


def test_zoom_for_face_makes_a_close_up_without_upscaling():
    from vedit.faces import Face
    from vedit.reframe import Segment, zoom_for_face
    two = [Face(x=0.26, y=0.31, w=0.06, h=0.06, score=0.9), Face(x=0.62, y=0.30, w=0.06, h=0.06, score=0.9)]
    samples = [(t / 2, two) for t in range(10)]
    z = zoom_for_face(samples, Segment(t0=0, t1=5), 1.0, 1.0, 0.12, max_zoom=2.0)
    assert z == 2.0                                  # 6% face -> 12% needs 2x, the 4K limit
    assert zoom_for_face(samples, Segment(t0=0, t1=5), 1.0, 1.0, 0.30, max_zoom=2.0) == 2.0   # capped
    assert zoom_for_face(samples, Segment(t0=0, t1=5), 1.0, 1.0, 0.03, max_zoom=2.0) == 1.0   # never wider
    assert zoom_for_face([], Segment(t0=0, t1=5), 1.0, 1.0, 0.12) is None
