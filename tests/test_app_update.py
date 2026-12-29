"""Actualizarea aplicației: ce release se alege, ce se refuză și că fișierele vechi revin la loc la o eroare."""
import os
import sys

import pytest

from vedit.app import update as U


def _rel(v, **k):
    tag = f"app-v{v}"
    a = {"name": U.ASSET, "browser_download_url": f"{U.PAGE}/download/{tag}/{U.ASSET}", "digest": "sha256:" + "a" * 64, "size": 5}
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": [a | k.pop("asset", {})]} | k


def test_newest_release_with_a_file_for_this_system():
    rows = [_rel("0.3.0"), _rel("0.10.0"), _rel("0.9.9"), _rel("2.0.0", draft=True), _rel("3.0.0", prerelease=True), _rel("4.0.0", tag_name="v4.0.0")]
    assert U.pick(rows, "0.2.1")["version"] == "0.10.0"
    assert U.pick(rows, "0.10.0") is None and U.pick([], "0.1.0") is None
    for bad in ({"name": "alt.zip"}, {"digest": None}, {"browser_download_url": "https://example.com/vedit.zip"}):
        assert U.pick([_rel("9.0.0", asset=bad)], "0.2.1") is None


def _apps(tmp_path):
    base, new = tmp_path / "vedit", tmp_path / "nou" / "vedit"
    for d, v in ((base, "vechi"), (new, "nou")):
        (d / "_internal").mkdir(parents=True)
        (d / "_internal" / "x").write_text(v)
        (d / "vedit").write_text(v)
    (base / "film.mp4").write_text("al omului")
    return base, new


@pytest.mark.skipif(sys.platform != "linux", reason="pe Mac și Windows îl probează --selftest, pe aplicația adevărată")
def test_swap_keeps_other_files_and_rolls_back(tmp_path, monkeypatch):
    base, new = _apps(tmp_path)
    real, n = os.replace, [0]

    def fail(a, b):
        n[0] += 1
        if n[0] == 4:
            raise OSError("disc plin")
        real(a, b)

    monkeypatch.setattr(U.os, "replace", fail)
    with pytest.raises(OSError, match="disc plin"):
        U.swap(new, base)
    assert {(base / f).read_text() for f in ("vedit", "_internal/x")} == {"vechi"} and (base / "film.mp4").exists()
    monkeypatch.setattr(U.os, "replace", real)
    base, new = _apps(tmp_path / "2")
    U.swap(new, base)
    assert {(base / f).read_text() for f in ("vedit", "_internal/x")} == {"nou"} and (base / "film.mp4").read_text() == "al omului"
    U.clean(base)
    assert not (base / U.OLD).exists()


@pytest.mark.skipif(sys.platform != "linux", reason="arhivă tar")
def test_damaged_download_is_refused(tmp_path, monkeypatch):
    base, _ = _apps(tmp_path)
    f = tmp_path / U.ASSET
    f.write_bytes(b"nu e vedit")
    monkeypatch.setattr(U, "BUSY", [])
    monkeypatch.setattr(U.shutil, "disk_usage", lambda p: type("D", (), {"free": 9e9}))
    with pytest.raises(RuntimeError, match="nu e întreg"):
        U.prepare({"version": "9.9.9", "url": f.as_uri(), "sha": "0" * 64}, base)
    assert not (base / U.NEW).exists() and (base / "vedit").read_text() == "vechi"
