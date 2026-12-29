"""Reclamele din sursă (vedit/promo.py): blocuri, numele produsului, mențiuni, legătura cu highlights.

Frazele sunt după tiparele măsurate pe The Trading Geek (28 oct 2026): pitch de bootcamp la mijloc, produsul lui la
final, același nume transcris în trei feluri de Whisper. Fără media: doar cuvinte cu timpi.
"""
from __future__ import annotations

from vedit import promo
from vedit.transcribe import Word


def words(script: list[tuple[float, str]]) -> list[Word]:
    """[(start, frază)] -> cuvinte la 0.3 s unul de altul."""
    out: list[Word] = []
    for t, sent in script:
        for k, tok in enumerate(sent.split()):
            out.append(Word(i=len(out), start=t + 0.3 * k, end=t + 0.3 * k + 0.25, text=tok))
    return out


CONTENT = [
    (0, "What's the best trading style for you?"),
    (5, "Most people ask the wrong question about the market."),
    (12, "Scalpers make many small decisions every day in the market."),
    (20, "Swing traders hold uncertainty overnight, which is a different kind of stress."),
    (30, "If you want to become consistent, listen up. I'm hosting the Mechanics Summit, a live bootcamp."),
    (45, "On day one we will read the market together."),
    (60, "Click the link below and grab a ticket while it's still at the discounted price."),
    (75, "The next factor is market conditions and the market changes."),
    (90, "This is where I will come to edge flow and set a maximum of three trades."),
    (100, "Your workflow and your cash flow matter less than your discipline in the market."),
    (110, "The traders who survive are the ones who adapt to the market."),
    (150, "That is exactly why we built AdFlow."),
    (160, "Check out AdFlow using the link in the description below."),
    (170, "If you enjoyed this video, make sure you subscribe."),
    (180, "So go to www.adflow.com and create your account right now."),
]


def test_blocks_brand_and_mentions():
    w = words(CONTENT)
    blocks, said = promo.analyze(w)
    assert [(round(b["start"]), round(b["end"])) for b in blocks] == [(30, 64), (150, 183)]
    assert blocks[0]["kind"] == "selfpromo" and "grab a ticket" in blocks[0]["cues"]
    assert "adflow" in blocks[1]["cues"] and "subscribe" in blocks[1]["cues"]
    # începutul e mutat pe deschiderea pitch-ului, nu pe începutul frazei
    assert w[[x.i for x in w].index(blocks[0]["w0"])].text == "If"
    # „edge flow” ≈ „adflow”; workflow / cash flow / market nu sunt produsul
    assert [m["said"] for m in said] == ["edge flow"]


def test_no_ads_in_plain_content():
    plain = [(t, s) for t, s in CONTENT if t in (0, 5, 12, 20, 75, 100, 110)]
    assert promo.analyze(words(plain)) == ([], [])


def test_sponsor_kind_and_sponsorblock_merge():
    w = words([(0, "Today's video is sponsored by Brilliant."), (5, "Use code TRADER for 20% off at the link below."),
               (40, "Back to the topic of risk.")])
    b = promo.find(w, sponsorblock=[{"segment": [4.0, 12.0], "category": "sponsor"}])
    assert len(b) == 1 and b[0]["kind"] == "sponsor" and b[0]["start"] == 0 and b[0]["end"] == 12.0
    assert promo.overlap(0, 24, b) == 0.5 and promo.overlap(20, 30, b) == 0.0


def test_youtube_id(tmp_path):
    (tmp_path / "BxCqYVEoFwA.mp4").write_bytes(b"")
    assert promo.youtube_id(str(tmp_path / "BxCqYVEoFwA.mp4")) == "BxCqYVEoFwA"
    assert promo.youtube_id(str(tmp_path / "Titlu [dQw4w9WgXcQ].mp4")) == "dQw4w9WgXcQ"
    assert promo.youtube_id(str(tmp_path / "interviu.mp4")) is None
