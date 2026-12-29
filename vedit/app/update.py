"""Actualizarea aplicației: se uită la release-urile de pe GitHub, descarcă versiunea nouă, o verifică și o pune în locul
celei vechi.

Un program pornit nu-și poate schimba fișierele (pe Windows deloc), așa că schimbul îl face chiar versiunea nouă, pornită
din folderul de pregătire: așteaptă să se închidă cea veche, se copiază în locul ei și o deschide. Dacă ceva nu merge,
fișierele vechi revin la loc. Se ating doar fișierele aplicației, nu și ce mai e lângă ele.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from .. import __version__

REPO = "elod3/videoediter"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
PAGE = f"https://github.com/{REPO}/releases"
ASSET = {"darwin": "vedit-mac-apple-silicon.zip", "win32": "vedit-windows.zip"}.get(sys.platform, "vedit-linux.tar.gz")
BUSY = []                         # se pregătește o versiune: curățenia de la pornire nu se atinge de ea
NEW, OLD = ".vedit-nou", ".vedit-vechi"
EXE = "vedit.exe" if sys.platform == "win32" else "vedit"


def ver(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3])


def pick(rows: list[dict], now: str = __version__) -> dict | None:
    """Cel mai nou release al aplicației, dacă e mai nou decât `now` și are fișierul (cu sumă) pentru sistemul ăsta."""
    best = None
    for r in rows:
        tag = str(r.get("tag_name") or "")
        if not re.fullmatch(r"app-v\d+\.\d+\.\d+", tag) or r.get("draft") or r.get("prerelease") or ver(tag) <= ver(best["version"] if best else now):
            continue
        a = next((a for a in r.get("assets") or [] if a.get("name") == ASSET), None)
        url, sha = (a or {}).get("browser_download_url") or "", (a or {}).get("digest") or ""
        if url.startswith(f"{PAGE}/download/{tag}/") and re.fullmatch(r"sha256:[0-9a-f]{64}", sha):
            best = {"version": tag[5:], "url": url, "sha": sha[7:], "size": a.get("size") or 0, "page": f"{PAGE}/tag/{tag}"}
    return best


def check() -> dict | None:
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "vedit"})
    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 - adresă fixă
        return pick(json.load(r))


def packaged() -> bool:
    return bool(getattr(sys, "frozen", False))


def root() -> Path:
    """Ce se înlocuiește: vedit.app pe Mac, folderul aplicației în rest."""
    exe = Path(sys.executable).resolve()
    return exe.parents[2] if sys.platform == "darwin" else exe.parent


def _side(base: Path) -> Path:
    return base.parent if sys.platform == "darwin" else base


def _exe(base: Path) -> Path:
    return base / "Contents" / "MacOS" / EXE if sys.platform == "darwin" else base / EXE


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    return env | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}      # altă aplicație, nu un proces ajutător al celei de acum


def prepare(rel: dict, base: Path, progress=lambda s: None) -> Path:
    """Descarcă și dezarhivează versiunea nouă lângă cea veche și vede dacă pornește. Întoarce folderul ei."""
    from ..fetch import fetch
    from ..motion.engines import unpack

    if "AppTranslocation" in str(base):
        raise RuntimeError("Mută întâi vedit în Applications, deschide-l de acolo și încearcă din nou.")
    BUSY.append(1)
    new = _side(base) / NEW
    try:
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(exist_ok=True)
        (new / "proba").touch()
        if sys.platform != "darwin":
            (base / f"{OLD}.proba").touch()
            (base / f"{OLD}.proba").unlink()
    except OSError as e:
        raise RuntimeError(f"Nu am voie să scriu în {_side(base)}. Descarcă versiunea nouă de pe pagina ei.") from e
    try:
        if shutil.disk_usage(new).free < 3.5e9:
            raise RuntimeError("Actualizarea cere 3,5 GB liberi pe disc.")
        arch = new / ASSET
        fetch(rel["url"], arch, progress=lambda got, want: progress(f"Descarc vedit {rel['version']}: {got * 100 // want if want else 0}%"))
        progress("Verific și dezarhivez…")
        with open(arch, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != rel["sha"]:
                raise RuntimeError("Fișierul descărcat nu e întreg. Încearcă din nou.")
        unpack(arch, new)
        arch.unlink()
        app = new / ("vedit.app" if sys.platform == "darwin" else "vedit")
        r = subprocess.run([str(_exe(app)), "--version"], env=_env(), capture_output=True, timeout=180, check=False)
        if r.returncode:
            raise RuntimeError("Versiunea nouă nu pornește pe calculatorul ăsta. Rămâi pe cea de acum.")
        return app
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise


def hand_over(app: Path, base: Path) -> None:
    """Pornește versiunea nouă ca să facă schimbul; aplicația de acum trebuie să se închidă imediat după."""
    subprocess.Popen([str(_exe(app)), "--finish-update", str(os.getpid()), str(base)], env=_env(), cwd=str(Path.home()), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _wait_gone(pid: int, limit: float) -> bool:
    if sys.platform == "win32":
        import ctypes

        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x00100000, False, pid)      # SYNCHRONIZE
        if not h:
            return True
        gone = k.WaitForSingleObject(ctypes.c_void_p(h), int(limit * 1000)) == 0
        k.CloseHandle(ctypes.c_void_p(h))
        return gone
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.2)
    return False


def _move(src: Path, dst: Path, limit: float) -> None:
    """Pe Windows un fișier folosit încă (antivirus, Claude Code legat de aplicație) nu se poate muta: mai încearcă."""
    end = time.monotonic() + limit
    while True:
        try:
            return os.replace(src, dst)
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.5)


def swap(new: Path, base: Path, limit: float = 40) -> None:
    """Pune `new` peste `base`. La orice eroare, fișierele vechi revin la loc."""
    old = _side(base) / OLD
    shutil.rmtree(old, ignore_errors=True)
    old.mkdir(exist_ok=True)
    pairs = [(new, base)] if sys.platform == "darwin" else [(x, base / x.name) for x in sorted(new.iterdir())]
    done = []
    try:
        for src, dst in pairs:
            if dst.exists():
                _move(dst, old / dst.name, limit)
            done.append(dst)
            if sys.platform != "win32":
                os.replace(src, dst)
            elif src.is_dir():                      # versiunea nouă rulează chiar de aici, deci se copiază
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
    except BaseException:
        for dst in done:
            shutil.rmtree(dst, ignore_errors=True) if dst.is_dir() else dst.unlink(missing_ok=True)
            if (old / dst.name).exists():
                os.replace(old / dst.name, dst)
        raise


def launch(base: Path, error: str = "") -> None:
    env = _env() | {"VEDIT_UPDATE_ERROR": error}
    if os.environ.get("VEDIT_UPDATE_QUIET"):          # proba automată: nu deschide fereastra
        return
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-n", str(base), "--env", f"VEDIT_UPDATE_ERROR={error}"], env=env)
    else:
        subprocess.Popen([str(_exe(base))], env=env, cwd=str(Path.home()), start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def finish(pid: int, base: Path) -> int:
    """Rulat de versiunea nouă, din folderul de pregătire (`--finish-update`)."""
    if not _wait_gone(pid, 120):
        return 1                                       # omul n-a închis aplicația: rămâne cum era
    error = ""
    try:
        swap(root(), base)
    except OSError as e:
        error = "Actualizarea n-a reușit: " + ("fișierele aplicației sunt folosite. Închide Claude Code și încearcă din nou."
                                               if isinstance(e, PermissionError) else str(e)[:120])
    launch(base, error)
    return int(bool(error))


def clean(base: Path) -> None:
    """La pornire: ce a rămas de la actualizarea trecută."""
    for n in () if BUSY else (NEW, OLD):
        shutil.rmtree(_side(base) / n, ignore_errors=True)
