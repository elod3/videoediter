"""Fișierul de stare pentru indicatorul din notch: apare cât merge randarea și dispare după."""
import json
import os

from vedit import status


def test_job_writes_and_clears(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    f = tmp_path / "vedit" / f"{os.getpid()}.json"
    with status.job("proiect", "final"):
        status.update(phase="motion", done=3, total=10)
        st = json.loads(f.read_text())
        assert (st["project"], st["kind"], st["phase"], st["done"], st["total"]) == ("proiect", "final", "motion", 3, 10)
        assert status.progress_file().endswith(f"{os.getpid()}.progress")
        status.finished("/x/renders/final.mp4")
    assert not f.exists()
    last = json.loads((tmp_path / "vedit" / "last.json").read_text())
    assert (last["project"], last["path"]) == ("proiect", "/x/renders/final.mp4")
    assert status.progress_file() is None  # în afara unei randări ffmpeg nu primește -progress


def test_without_runtime_dir_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    with status.job("proiect", "preview"):
        status.update(phase="render")
        assert status.progress_file() is None


def test_library_skips_temp_renders(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with status.job("proiect", "final"):
        status.finished(str(tmp_path / "final.mp4"))       # tmp_path e în /tmp: un test, nu un clip
        status.finished("/home/cineva/proiect/renders/final.mp4")
    rows = [json.loads(line) for line in status.library().read_text().splitlines()]
    assert [r["path"] for r in rows] == ["/home/cineva/proiect/renders/final.mp4"]
