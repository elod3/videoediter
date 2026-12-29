"""Blender pentru vedit: găsirea lui și instalarea automată, când lipsește (ex. pe Mac-ul lui Luca).

Blender rulează mereu fără fereastră (`-b`), ca proces separat: o scenă care pică nu oprește serverul MCP. Așa
lucrează și fermele de randare (Flamenco, Deadline). Modulul `bpy` de pe PyPI ar fi tot Blender, dar e legat de o
singură versiune de Python (vedit rulează pe 3.14), deci nu se potrivește aici.

Ordinea în care se caută: VEDIT_BLENDER, apoi un Blender pus de vedit (~/.local/opt/blender-*, pe Mac
~/Applications/Blender *.app, pe Windows %LOCALAPPDATA%/vedit), apoi `blender` din PATH și /Applications/Blender.app.
E nevoie de cel puțin 4.2 (--offline-mode, EEVEE nou).

Instalarea ia arhiva oficială de pe download.blender.org și o verifică după SHA256 fixat aici, pentru versiunea
LTS de mai jos. Altă versiune (`vedit-blender install --version 5.2.2`) se verifică după fișierul .sha256 de pe
același server. Nu cere root: totul stă în home.

    vedit-blender status | install [--version X] | path
VEDIT_BLENDER_AUTOINSTALL=0 oprește instalarea automată la primul bloc bl_*.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

MIN_VERSION = (4, 2)
LTS = "5.2.3"
BASE = "https://download.blender.org/release"
# blender-5.2.3.sha256 de pe download.blender.org (descărcat 27 oct 2026). Intel Mac nu mai are build în 5.2.
PINNED = {
    "5.2.3": {
        "linux-x64": ("tar.xz", "78486c018b4443efe5e75ab54c290ed8c15abafd249b862c2c9ce2530a918eec"),
        "macos-arm64": ("dmg", "acc05374485a272342d4b323c15ac01953e7f697da2f1bad8af9c3bf087267a4"),
        "windows-x64": ("zip", "723f08a4401502561eb763cdeacf8745b31e5f3f154d287d3830d97cf75dc2fb"),
        "windows-arm64": ("zip", "a539e484b1200e4a2e463560eb1672b60de846850af0e867b52a08607b910698"),
    },
}


class BlenderMissing(RuntimeError):
    pass


def plat() -> str:
    m = platform.machine().lower()
    if sys.platform.startswith("linux") and m in ("x86_64", "amd64"):
        return "linux-x64"
    if sys.platform == "darwin":
        return "macos-arm64" if m == "arm64" else "macos-x64"
    if sys.platform == "win32":
        return "windows-arm64" if m == "arm64" else "windows-x64"
    return f"{sys.platform}-{m}"


def opt_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "vedit"
    if sys.platform == "darwin":
        return Path.home() / "Applications"
    return Path.home() / ".local" / "opt"


def _vtuple(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3])


def _ours() -> list[Path]:
    """Blender-ele puse de vedit, de la cel mai vechi la cel mai nou."""
    d = opt_dir()
    if sys.platform == "darwin":
        found = [(a, a / "Contents" / "MacOS" / "Blender") for a in d.glob("Blender *.app")]
    elif sys.platform == "win32":
        found = [(x, x / "blender.exe") for x in d.glob("blender-*")]
    else:
        found = [(x, x / "blender") for x in d.glob("blender-*-linux-x64")]
    found = [(a, b) for a, b in found if b.exists()]
    return [b for a, b in sorted(found, key=lambda ab: _vtuple(ab[0].name))]


@functools.lru_cache(maxsize=8)
def version_of(exe: str) -> tuple[int, ...]:
    try:
        r = subprocess.run([exe, "-b", "--factory-startup", "--version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ()
    m = re.search(r"Blender (\d+)\.(\d+)\.(\d+)", r.stdout)
    return tuple(int(x) for x in m.groups()) if m else ()


def find() -> str:
    """Calea executabilului Blender (≥ 4.2). BlenderMissing dacă nu e niciunul."""
    env = os.environ.get("VEDIT_BLENDER")
    if env:
        if not os.access(env, os.X_OK):
            raise BlenderMissing(f"VEDIT_BLENDER={env} nu e executabil")
        return env
    cands = [str(p) for p in reversed(_ours())]
    for c in (shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender"):
        if c and os.access(c, os.X_OK):
            cands.append(c)
    old = []
    for c in cands:
        v = version_of(c)
        if v[:2] >= MIN_VERSION:
            return c
        old.append(f"{c} ({'.'.join(map(str, v)) or '?'})")
    hint = f"; prea vechi: {', '.join(old)}" if old else ""
    raise BlenderMissing(f"lipsește Blender ≥ {MIN_VERSION[0]}.{MIN_VERSION[1]} (blocurile bl_*){hint}: "
                         "`vedit-blender install` (sau blender_setup din MCP) îl pune în home")


def available() -> bool:
    try:
        find()
        return True
    except BlenderMissing:
        return False


def _sha_for(version: str, p: str) -> tuple[str, str]:
    if version in PINNED and p in PINNED[version]:
        return PINNED[version][p]
    ext = {"linux-x64": "tar.xz", "macos-arm64": "dmg", "macos-x64": "dmg"}.get(p, "zip")
    mm = ".".join(version.split(".")[:2])
    with urllib.request.urlopen(f"{BASE}/Blender{mm}/blender-{version}.sha256", timeout=30) as r:
        for line in r.read().decode().splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == f"blender-{version}-{p}.{ext}":
                return ext, parts[0]
    raise BlenderMissing(f"Blender {version} nu are build pentru {p} pe download.blender.org")


def _download(url: str, dest: Path, sha: str, log) -> None:
    from .fetch import fetch

    part, shown = dest.with_name(dest.name + ".part"), [-1]

    def progress(got: int, total: int) -> None:
        pct = got * 100 // total if total else -1
        if pct >= 0 and pct // 5 != shown[0]:
            shown[0] = pct // 5
            log(f"{pct}% din {total / 1e6:.0f} MB")

    fetch(url, part, progress=progress)
    with open(part, "rb") as f:
        got = hashlib.file_digest(f, "sha256").hexdigest()
    if got != sha:
        part.unlink(missing_ok=True)
        raise BlenderMissing(f"SHA256 greșit pentru {url}: {got} (așteptat {sha}); n-am instalat nimic")
    part.rename(dest)


class _Lock:
    """Un singur proces instalează odată (două randări pornite deodată nu descarcă de două ori)."""

    def __init__(self, path: Path):
        self.path, self.f = path, None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.path, "w")
        if sys.platform != "win32":
            import fcntl

            fcntl.flock(self.f, fcntl.LOCK_EX)
        else:
            import msvcrt
            import time

            while True:
                try:
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.5)
        return self

    def __exit__(self, *a):
        self.f.close()


def install(version: str = LTS, log=lambda s: print(s, file=sys.stderr)) -> str:
    """Descarcă Blender-ul oficial, îl verifică și îl pune în home. Întoarce calea executabilului."""
    p = plat()
    if p not in ("linux-x64", "macos-arm64", "macos-x64", "windows-x64", "windows-arm64"):
        raise BlenderMissing(f"nu există Blender oficial pentru {p}")
    d = opt_dir()
    with _Lock(d / ".vedit-blender.lock"):
        for exe in _ours():   # l-a pus între timp alt proces
            if _vtuple(str(exe.parent if sys.platform != "darwin" else exe.parents[2])) == _vtuple(version):
                return str(exe)
        ext, sha = _sha_for(version, p)
        name = f"blender-{version}-{p}.{ext}"
        mm = ".".join(version.split(".")[:2])
        dl = d / ".vedit-download"       # pe disc: /tmp e adesea tmpfs mic, arhiva are ~400 MB
        dl.mkdir(parents=True, exist_ok=True)
        arch = dl / name
        log(f"descarc Blender {version} ({p}) de pe download.blender.org")
        if not arch.exists():
            _download(f"{BASE}/Blender{mm}/{name}", arch, sha, log)
        log("verificat SHA256, dezarhivez")
        try:
            exe = _unpack(arch, d, version, p)
        finally:
            arch.unlink(missing_ok=True)
        version_of.cache_clear()
        v = version_of(str(exe))
        if v[:2] < MIN_VERSION:
            raise BlenderMissing(f"Blender-ul instalat nu pornește ({exe})")
        log(f"gata: {exe}")
        return str(exe)


def _unpack(arch: Path, d: Path, version: str, p: str) -> Path:
    if p == "linux-x64":
        tmp = Path(tempfile.mkdtemp(dir=d, prefix=".blender-"))
        try:
            with tarfile.open(arch) as t:
                t.extractall(tmp, filter="data")
            src = next(tmp.iterdir())
            dest = d / f"blender-{version}-{p}"
            shutil.rmtree(dest, ignore_errors=True)
            src.rename(dest)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return dest / "blender"
    if p.startswith("macos"):
        mnt = Path(tempfile.mkdtemp(prefix="vedit-blender-"))
        subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mnt), str(arch)],
                       check=True, capture_output=True)
        try:
            app = next(mnt.glob("*.app"))
            dest = d / f"Blender {version}.app"
            shutil.rmtree(dest, ignore_errors=True)
            subprocess.run(["ditto", str(app), str(dest)], check=True)   # păstrează semnătura și symlinkurile
        finally:
            subprocess.run(["hdiutil", "detach", str(mnt), "-quiet"], check=False)
        return dest / "Contents" / "MacOS" / "Blender"
    with zipfile.ZipFile(arch) as z:
        top = z.namelist()[0].split("/")[0]
        z.extractall(d)
    dest = d / f"blender-{version}-{p}"
    if (d / top) != dest:
        shutil.rmtree(dest, ignore_errors=True)
        (d / top).rename(dest)
    return dest / "blender.exe"


def ensure(log=lambda s: print(s, file=sys.stderr)) -> str:
    """find(), iar dacă lipsește și nu e oprit prin VEDIT_BLENDER_AUTOINSTALL=0: install()."""
    try:
        return find()
    except BlenderMissing:
        if os.environ.get("VEDIT_BLENDER_AUTOINSTALL", "1") == "0":
            raise
        return install(log=log)


def status() -> str:
    try:
        exe = find()
    except BlenderMissing as e:
        return str(e)
    v = ".".join(map(str, version_of(exe)))
    return f"Blender {v}: {exe}"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="vedit-blender", description="Blender pentru blocurile bl_* din vedit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("path")
    i = sub.add_parser("install")
    i.add_argument("--version", default=LTS)
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(status())
    elif a.cmd == "path":
        print(find())
    else:
        print(install(a.version))


if __name__ == "__main__":
    main()
