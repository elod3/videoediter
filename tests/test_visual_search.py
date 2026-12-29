"""Căutarea după imagine (CLIP): gruparea cadrelor vecine în intervale, pragul „nimic relevant” și, cu modelul
disponibil local (VEDIT_CLIP_DIR), o căutare reală pe un clip sintetic roșu -> albastru."""
import os

import numpy as np
import pytest

from vedit import visual_search as vs
from vedit.ff import run
from vedit.project import Project


def _ix(times, vecs, every=1.0):
    return {"v": vs.INDEX_VERSION, "every": every, "times": times, "vec": np.asarray(vecs, np.float32)}


def test_search_groups_neighbours_and_ranks(monkeypatch):
    q = np.array([1.0, 0.0, 0.0], np.float32)
    monkeypatch.setattr(vs, "embed_text", lambda texts: q[None, :])
    hit, miss = [0.9, 0.1, 0.0], [0.0, 0.2, 0.9]
    a = _ix([0.5, 1.5, 2.5, 3.5, 9.5], [miss, hit, hit, miss, hit])
    b = _ix([0.5, 1.5], [miss, [0.95, 0.0, 0.1]])
    out = vs.search({"a0": a, "a1": b}, "red car")
    assert out[0]["asset"] == "a1" and out[0]["rel"] == 1.0
    a0 = [h for h in out if h["asset"] == "a0"]
    assert [(h["t0"], h["t1"]) for h in sorted(a0, key=lambda h: h["t0"])] == [(1.0, 3.0), (9.0, 10.0)]
    assert all(h["asset"] != "a0" or not (h["t0"] <= 3.5 <= h["t1"] and h["t0"] >= 3.0) for h in out)


def test_search_nothing_relevant_returns_little(monkeypatch):
    monkeypatch.setattr(vs, "embed_text", lambda texts: np.array([[0.0, 0.0, 1.0]], np.float32))
    flat = _ix([0.5, 1.5, 2.5, 3.5], [[1.0, 0.0, 0.0]] * 4)
    assert vs.search({"a0": flat}, "anything") != [] and len(vs.search({"a0": flat}, "x")) == 1  # un singur interval


def test_visual_search_validates(vhome, talking_video):
    p = Project("vs")
    p.add_asset(talking_video, "a0")
    with pytest.raises(ValueError, match="engleză"):
        p.visual_search("x")


needs_model = pytest.mark.skipif(not os.environ.get("VEDIT_CLIP_DIR"), reason="fără model CLIP local (VEDIT_CLIP_DIR)")


@needs_model
def test_visual_search_real_model(vhome, tmp_path):
    src = tmp_path / "rb.mp4"
    run(["-f", "lavfi", "-i", "color=c=0xD01818:s=320x240:d=4:r=10", "-f", "lavfi",
         "-i", "color=c=0x1830D0:s=320x240:d=4:r=10", "-filter_complex", "[0][1]concat=n=2:v=1[v]", "-map", "[v]",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)])
    p = Project("vs_real")
    p.add_asset(str(src), "a0")
    red = p.visual_search("a plain red color", top=1)
    blue = p.visual_search("a plain blue color", top=1)
    assert "index nou: a0" in red and "index nou" not in blue          # al doilea apel folosește cache-ul
    t_red = float(red.splitlines()[1].split()[1].split("-")[0])
    t_blue = float(blue.splitlines()[1].split()[1].split("-")[0])
    assert t_red < 4 <= t_blue, (red, blue)
