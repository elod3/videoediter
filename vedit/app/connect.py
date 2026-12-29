"""Un singur vedit pe calculator: Claude Code din terminal folosește uneltele aplicației, nu o instalare mai veche."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def default_home(user: Path | None = None) -> Path:
    """Unde caută aplicația proiectele prima dată: la versiunea fără interfață stau în ~/vedit/vedit_projects."""
    base = (user or Path.home()) / "vedit"
    old = base / "vedit_projects"
    return old if old.is_dir() or (base / "pyproject.toml").exists() else base


def command() -> list[str]:
    return [sys.executable, "--mcp"] if getattr(sys, "frozen", False) else [sys.executable, "-m", "vedit.mcp_server"]


def connect(claude: str | None, home: Path) -> str:
    """Leagă Claude Code de aplicația asta. Un .mcp.json vechi de lângă proiecte se schimbă și el (cu o copie .vechi)."""
    if not claude:
        raise RuntimeError("Claude Code nu e instalat pe calculatorul ăsta.")
    cmd, home = command(), home.resolve()
    if "AppTranslocation" in cmd[0]:
        raise RuntimeError("Mută întâi vedit în Applications, deschide-l de acolo și încearcă din nou.")
    subprocess.run([claude, "mcp", "remove", "--scope", "user", "vedit"], capture_output=True, text=True, timeout=60)      # poate să nu existe
    r = subprocess.run([claude, "mcp", "add", "--scope", "user", "vedit", "-e", f"VEDIT_HOME={home}", "--", *cmd], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-200:] or "Claude Code nu a primit legătura.")
    for f in (home / ".mcp.json", home.parent / ".mcp.json"):       # cel din folder are întâietate față de cel al userului
        try:
            cfg = json.loads(f.read_text(encoding="utf-8"))
            srv = cfg["mcpServers"]["vedit"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not f.with_name(".mcp.json.vechi").exists():
            shutil.copy(f, f.with_name(".mcp.json.vechi"))
        srv.update(command=cmd[0], args=cmd[1:], env={**srv.get("env", {}), "VEDIT_HOME": str(home)})
        f.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return "Claude Code folosește acum aplicația asta. Repornește-l dacă e deschis."
