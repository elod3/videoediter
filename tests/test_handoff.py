"""Pachetul de predare: FCP 7 XML + media, deschis în FilmCraft, arată ca montajul din vedit."""
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from vedit import handoff
from vedit.project import Project
from vedit.timeline import Caption

needs_fc = pytest.mark.skipif(handoff.filmcraft_cli() is None, reason="fără FilmCraft (filmcraft-cli)")


def _chrome() -> bool:
    from vedit import motion as mo

    try:
        return bool(mo.engine.chrome_bin())
    except mo.MotionError:
        return False


@pytest.mark.skipif(not _chrome(), reason="fără Chromium")
def test_handoff_package(vhome, talking_video):
    import cv2

    p = Project("predare")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 2)
    p.add_clip("a0", 3, 5)
    p.transition_set("c1", "invertwhip", 0.2)
    p.motion_add("headline", 0.5, 2.5, {"text": "Titlu de test", "position": "top", "shade": False})
    p.sfx_add("pop", 0.6, -10)
    with p.edit() as tl:
        tl.captions = [Caption(start=0.2, end=1.6, text="prima frază"), Caption(start=2.2, end=3.6, text="a doua")]
        tl.caption_engine = "motion"
    r = p.handoff()
    root = ET.parse(r["xml"]).getroot()
    tracks = root.findall("./sequence/media/video/track")
    assert len(tracks) == 3                                  # V1 clipuri, V2 titlul, V3 subtitrările
    v1 = tracks[0].findall("clipitem")
    assert [int(c.find("start").text) for c in v1] == [0, round(2 * p.tl.fps)]   # tăietura rămâne tăietură
    assert any("invertwhip" in x for x in r["lost"])        # ce nu trece e spus
    mov = next(iter(sorted((p.dir / "renders" / "handoff" / "media").glob("motion_*.mov"))))
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=pix_fmt",
                            "-of", "csv=p=0", str(mov)], capture_output=True, text=True, check=True).stdout.strip()
    assert probe.startswith("yuva")                          # blocul are canal alfa
    assert len(root.findall("./sequence/media/audio/track")) == 2   # vocea + efectele sonore
    if handoff.filmcraft_cli() and r["fcproj"]:
        out = p.dir / "renders" / "fc.png"
        subprocess.run([handoff.filmcraft_cli(), "--project", r["fcproj"], "render", "--seconds", "1.5", "--out",
                        str(out)], check=True, capture_output=True)
        fc = cv2.imread(str(out)).astype(int)
        vd = cv2.imread(p.frame_at(1.5)).astype(int)
        vd = cv2.resize(vd.astype(np.uint8), (fc.shape[1], fc.shape[0])).astype(int)
        assert np.abs(fc - vd).mean() < 12                   # FilmCraft arată același cadru ca vedit


@needs_fc
def test_filmcraft_found():
    assert handoff.filmcraft_cli().endswith("filmcraft-cli")
