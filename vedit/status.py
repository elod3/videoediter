"""Starea lucrului în curs, pentru cine vrea s-o arate (indicatorul din notch-ul rice-ului tahoe).

Un JSON per proces în `$XDG_RUNTIME_DIR/vedit/<pid>.json`, șters la final: proiectul, ce fel de randare,
etapa (`mattes`, `motion`, `render`) și cât s-a făcut din ea. În etapa `render` ffmpeg scrie progresul lui
(`-progress`) în `<pid>.progress`, lângă; cititorul ia de acolo `out_time_us` și îl împarte la `total`.
Nu influențează randarea: fără XDG_RUNTIME_DIR nu scrie nimic, iar o eroare de scriere e ignorată.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

_state: dict = {}


def folder() -> Path | None:
    run = os.environ.get("XDG_RUNTIME_DIR")
    return Path(run) / "vedit" if run else None


def progress_file() -> str | None:
    """unde scrie ffmpeg `-progress` pentru procesul ăsta (None = nimeni nu citește)"""
    d = folder()
    if d is None or not _state:
        return None
    return str(d / f"{os.getpid()}.progress")


def update(**kw) -> None:
    d = folder()
    if d is None or not _state:
        return
    now = time.time()
    if "phase" in kw and kw["phase"] != _state.get("phase"):
        _state["phase_at"] = now  # de când merge etapa: cât mai are se socotește din viteza ei
    _state.update(kw, at=now)
    try:
        d.mkdir(mode=0o700, exist_ok=True)
        tmp = d / f".{os.getpid()}.tmp"
        tmp.write_text(json.dumps(_state, ensure_ascii=False))
        tmp.replace(d / f"{os.getpid()}.json")
    except OSError:
        pass


def clear() -> None:
    _state.clear()
    d = folder()
    if d is None:
        return
    for name in (f"{os.getpid()}.json", f"{os.getpid()}.progress"):
        try:
            (d / name).unlink()
        except OSError:
            pass


def library() -> Path:
    """toate clipurile terminate, câte un JSON pe rând (pagina vedit din Dock-ul tahoe le arată)"""
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(data) / "vedit" / "renders.jsonl"


def finished(path: str) -> None:
    """clipul tocmai randat, în `last.json` (un click pe bifa din notch îl deschide) și în bibliotecă"""
    d = folder()
    if d is None or not _state:
        return
    entry = {"project": _state.get("project", ""), "kind": _state.get("kind", ""), "path": path, "at": time.time()}
    # clipurile din teste (în /tmp) nu intră în bibliotecă: dispar odată cu testul
    if not os.path.realpath(path).startswith(os.path.realpath(tempfile.gettempdir()) + os.sep):
        try:
            lib = library()
            lib.parent.mkdir(parents=True, exist_ok=True)
            with lib.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass
    try:
        d.mkdir(mode=0o700, exist_ok=True)
        tmp = d / f".{os.getpid()}.last"
        tmp.write_text(json.dumps(entry, ensure_ascii=False))
        tmp.replace(d / "last.json")
    except OSError:
        pass


@contextmanager
def job(project: str, kind: str):
    """o randare a proiectului; joburile imbricate (export_all → render) păstrează primul nume"""
    outer = bool(_state)
    if not outer:
        _state.update(pid=os.getpid(), project=project, kind=kind, started=time.time())
        update(phase="", done=None, total=None)
    try:
        yield
    finally:
        if not outer:
            clear()
