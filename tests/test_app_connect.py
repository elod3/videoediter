"""Un singur vedit: folderul vechi e găsit, iar Claude Code din terminal e legat de aplicație."""
import json
import os
import sys

import pytest

from vedit.app import connect as C


def test_old_install_keeps_its_projects_folder(tmp_path):
    assert C.default_home(tmp_path) == tmp_path / "vedit"
    (tmp_path / "vedit").mkdir()
    (tmp_path / "vedit" / "pyproject.toml").touch()
    assert C.default_home(tmp_path) == tmp_path / "vedit" / "vedit_projects"


@pytest.mark.skipif(os.name == "nt", reason="script sh")
def test_connect_replaces_the_old_server_and_keeps_a_copy(tmp_path):
    exe, log, home = tmp_path / "claude", tmp_path / "log", tmp_path / "vedit" / "vedit_projects"
    exe.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\n')
    exe.chmod(0o755)
    home.mkdir(parents=True)
    f = home.parent / ".mcp.json"
    old = {"mcpServers": {"vedit": {"command": "vedit-mcp", "args": [], "env": {"A": "1"}}, "altul": {"command": "x"}}}
    f.write_text(json.dumps(old))
    C.connect(str(exe), home)
    C.connect(str(exe), home)
    new = json.loads(f.read_text())["mcpServers"]
    assert new["vedit"]["command"] == sys.executable and new["vedit"]["env"] == {"A": "1", "VEDIT_HOME": str(home)} and new["altul"] == {"command": "x"}
    assert json.loads((home.parent / ".mcp.json.vechi").read_text()) == old
    assert f"mcp add --scope user vedit -e VEDIT_HOME={home} -- {sys.executable}" in log.read_text()
    with pytest.raises(RuntimeError, match="nu e instalat"):
        C.connect(None, home)


def test_pictures_in_folders_with_diacritics(tmp_path):
    import numpy as np

    from vedit.imgio import imread, imwrite

    f = tmp_path / "Ștefan ăîâț" / "poză.png"
    f.parent.mkdir()
    x = np.arange(48, dtype=np.uint8).reshape(4, 4, 3)
    assert imwrite(f, x) and (imread(f) == x).all() and imread(tmp_path / "nu.png") is None
