"""Montajul ca film OpenFilm (vedit/openfilm.py): film.html citit fără probleme de cititorul de referință OpenFilm
(integrations/openfilm/film-doc.mjs), blocurile ca pagini cu window.film, subtitrările ca WebVTT lângă clipuri."""
import re
import shutil

import pytest

from vedit.project import Project
from vedit.transcribe import Transcript, Word

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="fără Node (cititorul OpenFilm)")


@needs_node
def test_openfilm_export_is_a_valid_film(vhome, talking_video):
    pytest.importorskip("cv2")
    from vedit.motion.engine import chrome_bin

    try:
        chrome_bin()
    except Exception:  # noqa: BLE001
        pytest.skip("fără Chromium")
    p = Project("of")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 4)
    p.add_clip("a0", 4.5, 8)
    p.set_format("9:16")
    p.set_transcript("a0", Transcript(words=[Word(i=k, start=0.3 + 0.8 * k, end=0.7 + 0.8 * k, text=f"cuvânt{k}")
                                             for k in range(9)]))
    p.captions("a0", "bold_center")
    p.motion_add("headline", 0.5, 3.0, {"text": "Patruzeci de clienți"})
    p.motion_add("stat", 2.0, 5.0, {"value": 40, "label": "clienți noi"})    # se suprapune: altă pistă
    p.sfx_add("pop", 0.5)
    r = p.openfilm()
    assert r["problems"] == [] and r["pages"] == 2 and r["subtitles"]
    film = (p.dir / "renders" / "openfilm" / "film.html").read_text()
    assert 'content="width=1080, height=1920"' in film
    assert film.count("<iframe") == 2 and film.count("<section>") == 4    # 2 piste de pagini, V1, sfx
    page = next((p.dir / "renders" / "openfilm" / "scenes" / "m0").glob("m0_headline.html"))
    assert (page.parent / "vedit.js").exists() and "window.film" in (page.parent / "vedit.js").read_text()
    vtt = (p.dir / "renders" / "openfilm" / "assets" / "clips" / "00_c0.vtt").read_text()
    assert vtt.startswith("WEBVTT") and re.search(r"00:00:00\.\d{3} --> ", vtt)
    # un film stricat e prins de cititorul de referință
    from vedit.openfilm import check

    bad = p.dir / "renders" / "openfilm" / "bad.html"
    bad.write_text(film.replace('at="0.500"', 'at="0.500" speedx="2"'))
    assert check(bad)
