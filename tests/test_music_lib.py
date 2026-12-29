"""Piesa găsită cu audio_search trebuie să ajungă în proiect cu tot cu licență."""
import pytest

from vedit import musiclib


def test_library_ref_maps_to_licensed_catalog_track():
    first = next(t for t in musiclib.catalog() if t["source"] == "incompetech")
    ref = "music:incompetech/" + first["file"]
    got = musiclib.get(ref)
    assert got["id"] == first["id"]
    assert got["license"] == "CC BY 4.0" and got["credit"]


def test_unlicensed_library_file_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("VEDIT_MUSIC_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="fără licență"):
        musiclib.get("music:altundeva/piesa-de-pe-spotify.mp3")


def test_fetch_all_skips_what_is_on_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("VEDIT_MUSIC_DIR", str(tmp_path))
    tracks = [t for t in musiclib.catalog() if t["source"] == "incompetech"]
    d = tmp_path / "incompetech"
    d.mkdir()
    for t in tracks:
        (d / t["file"]).write_bytes(b"\0" * 60_000)
    assert musiclib.fetch_all(delay=0) == {"new": 0, "failed": 0, "total": len(tracks)}
