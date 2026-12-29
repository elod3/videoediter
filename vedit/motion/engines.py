"""Motoarele de motion instalate de vedit lângă Blender: Godot (gd_*) și Hyperframes (hf_*). Găsire, instalare cu
versiune și sumă fixate, și cutia (bwrap) în care rulează codul agentului.

Godot-ul de aici e DOAR al lui vedit: stă în ~/.local/opt/vedit-godot-<versiune>. Un Godot instalat de om (PATH,
~/.local/opt/godot*) nu e folosit și nu e atins: acela e pentru jocurile lui.

    vedit-engines status | install godot | install hyperframes
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from ..imgio import imwrite

from .. import blender_setup as bs
from .blender import sandbox_ok

HERE = Path(__file__).resolve().parent
EXTERNAL = ("ae_", "bl_", "gd_", "hf_")     # blocurile randate de un program din afară, nu de Chromium-ul nostru

GODOT = "4.8"
_REL = f"https://github.com/godotengine/godot/releases/download/{GODOT}-stable/Godot_v{GODOT}-stable_"
GODOT_PINS = {   # platformă -> (fișier, SHA256 publicat pe pagina release-ului, executabilul din arhivă)
    "linux-x64": ("linux.x86_64.zip", "df6cc1aa1dab73ae61bfe9607a4cbcd8e9d8312f1c2792bc7234c2c3bb3b8893",
                  f"Godot_v{GODOT}-stable_linux.x86_64"),
    "macos-arm64": ("macos.arm64.zip", "dfeed8673bc0795672fd895cec7ec0b0a7fe11185b1bff75cfe9883af6f1868a",
                    "Godot.app/Contents/MacOS/Godot"),
    "windows-x64": ("win64.exe.zip", "a7e86c1dcbf8a1846f5f26c3d35a2bdd222459b5fc74c52f13f4422941e38001",
                    f"Godot_v{GODOT}-stable_win64.exe"),
}
HYPERFRAMES = "0.10.71"


class EngineError(RuntimeError):
    pass


def godot_dir() -> Path:
    return bs.opt_dir() / f"vedit-godot-{GODOT}"


def hyperframes_dir() -> Path:
    return bs.opt_dir() / f"vedit-hyperframes-{HYPERFRAMES}"


def godot() -> str:
    env = os.environ.get("VEDIT_GODOT")
    pin = GODOT_PINS.get(bs.plat())
    exe = Path(env) if env else (godot_dir() / pin[2] if pin else None)
    if exe is None or not os.access(exe, os.X_OK):
        raise EngineError(f"lipsește Godot-ul lui vedit ({exe or bs.plat()}): `vedit-engines install godot`")
    return str(exe)


def hyperframes() -> str:
    env = os.environ.get("VEDIT_HYPERFRAMES")
    exe = Path(env) if env else hyperframes_dir() / "node_modules/hyperframes/bin/hyperframes.mjs"
    if not exe.is_file():
        raise EngineError("lipsește Hyperframes: `vedit-engines install hyperframes` (cere Node.js ≥ 22.19)")
    if not shutil.which("node"):
        raise EngineError("Hyperframes cere Node.js ≥ 22.19 (nu găsesc `node`)")
    return str(exe)


def available(name: str) -> bool:
    try:
        {"godot": godot, "hyperframes": hyperframes}[name]()
        return True
    except EngineError:
        return False


def install(name: str) -> str:
    if name == "godot":
        pin = GODOT_PINS.get(bs.plat())
        if not pin:
            raise EngineError(f"nu am un Godot fixat pentru {bs.plat()}; pune calea în VEDIT_GODOT")
        d = godot_dir()
        with bs._Lock(bs.opt_dir() / ".vedit-godot.lock"):
            if not (d / pin[2]).exists():
                d.mkdir(parents=True, exist_ok=True)
                arch = d / "godot.zip"
                bs._download(_REL + pin[0], arch, pin[1], lambda s: print(s, file=sys.stderr))
                with zipfile.ZipFile(arch) as z:
                    z.extractall(d)
                arch.unlink()
                (d / pin[2]).chmod(0o755)
        return godot()
    if name == "hyperframes":
        d = hyperframes_dir()
        with bs._Lock(bs.opt_dir() / ".vedit-hyperframes.lock"):
            d.mkdir(parents=True, exist_ok=True)
            for f in ("package.json", "package-lock.json"):   # lockfile-ul fixează fiecare pachet prin SHA512
                shutil.copy(HERE / "hf" / f, d / f)
            r = subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=d,
                               capture_output=True, text=True, timeout=600, check=False)
            if r.returncode:
                raise EngineError("npm ci a eșuat: " + r.stderr[-400:])
        return hyperframes()
    if name == "scans":
        return ensure_scans()["dir"]
    raise EngineError("motor: godot, hyperframes sau scans")


def ensure(name: str) -> str:
    """Calea motorului; dacă lipsește îl instalează (VEDIT_ENGINES_AUTOINSTALL=0 oprește asta)."""
    if not available(name) and os.environ.get("VEDIT_ENGINES_AUTOINSTALL", "1") != "0":
        return install(name)
    return {"godot": godot, "hyperframes": hyperframes}[name]()


def pack_material(maps: dict[str, bytes], name: str, folder: Path) -> None:
    """Hărțile separate ale unui material (diff, nor, rough, ao, metal) -> cele trei fișiere citite de scan():
    <nume>_diff.jpg, <nume>_nor.jpg și <nume>_arm.jpg (roșu = ocluzie, verde = rugozitate, albastru = metal)."""
    import cv2
    import numpy as np

    folder.mkdir(parents=True, exist_ok=True)
    if "diff" not in maps:
        raise EngineError(f"{name}: lipsește harta de culoare")
    img = {k: cv2.imdecode(np.frombuffer(v, np.uint8), cv2.IMREAD_COLOR if k in ("diff", "nor") else
                           cv2.IMREAD_GRAYSCALE) for k, v in maps.items()}
    h, w = img["diff"].shape[:2]
    if "nor" not in img:
        img["nor"] = np.full((h, w, 3), (255, 128, 128), np.uint8)
    grey = [cv2.resize(img[k], (w, h)) if k in img else np.full((h, w), d, np.uint8)
            for k, d in (("metal", 0), ("rough", 200), ("ao", 255))]      # OpenCV scrie BGR
    for part, x in (("nor", img["nor"]), ("arm", cv2.merge(grey)), ("diff", img["diff"])):
        imwrite(str(folder / f"{name}_{part}.jpg"), x, [cv2.IMWRITE_JPEG_QUALITY, 94])


def scans_dir() -> Path:
    return bs.opt_dir() / "vedit-scans"


def ensure_scans() -> dict:
    """Luminile HDRI și materialele scanate (Poly Haven și ambientCG, CC0), pentru realismul implicit din gd_*. Se
    descarcă o dată (~60 MB), cu sumele fixate în gd/scans.json; cele aduse cu assets3d_get stau în extra.json.
    Întoarce {"dir": folderul, "mat": {nume: metri pe repetare}}."""
    pins = json.loads((HERE / "gd" / "scans.json").read_text(encoding="utf-8"))
    d = scans_dir()
    todo = [(d / f"{name}_{part}{Path(url).suffix}", url, sha) for kind in ("hdri", "mat")
            for name, x in pins[kind].items() for part, (url, sha) in x["files"].items()]
    todo = [t for t in todo if not t[0].exists()]
    zips = [(n, x) for n, x in pins["zip"].items() if not (d / f"{n}_diff.jpg").exists()]
    if todo or zips:
        if os.environ.get("VEDIT_ENGINES_AUTOINSTALL", "1") == "0":
            raise EngineError("lipsesc luminile și materialele reale: `vedit-engines install scans`, sau look=\"flat\"")
        d.mkdir(parents=True, exist_ok=True)

        def log(s: str) -> None:
            print(s, file=sys.stderr)

        with bs._Lock(bs.opt_dir() / ".vedit-scans.lock"):
            for f, url, sha in todo:
                if not f.exists():
                    bs._download(url, f, sha, log)
            for n, x in zips:
                arch = d / f"{n}.zip"
                bs._download(x["url"], arch, x["sha256"], log)
                with zipfile.ZipFile(arch) as z:
                    pack_material({k: z.read(v) for k, v in x["parts"].items()}, n, d)
                arch.unlink()
    mat = {k: v.get("meters", 1.0) for kind in ("mat", "zip") for k, v in pins[kind].items()}
    extra = d / "extra.json"
    if extra.exists():
        mat |= {k: v["meters"] for k, v in json.loads(extra.read_text(encoding="utf-8")).items() if "meters" in v}
    return {"dir": str(d), "mat": mat}


def status() -> str:
    out = []
    for n, f in (("godot", godot), ("hyperframes", hyperframes)):
        try:
            out.append(f"{n}: {f()}")
        except EngineError as e:
            out.append(f"{n}: {e}")
    return "\n".join(out) + f"\nsandbox bwrap: {'da' if sandbox_ok() else 'nu (codul e refuzat în joburi)'}"


def check_code_allowed(what: str) -> None:
    """Codul scris de agent merge într-un job (lacăt pe proiect) doar în sandbox, ca la Blender."""
    from ..guard import GuardError, project_lock

    if project_lock() and not sandbox_ok():
        raise GuardError(f"codul {what} e refuzat în acest job: nu poate rula aici în sandbox (bwrap)")


def run_boxed(cmd: list[str], work: Path, read: list[str | Path], env: dict[str, str], timeout: float,
              overlay: Path | None = None, done: Path | None = None, stop_on: str = "") -> str:
    """Rulează cmd cu scriere doar în `work`, fără rețea și cu home-ul ascuns. `overlay`: un folder de proiect văzut
    la locul lui, unde scrierile se pierd (proiectul omului rămâne neatins). `done`: fișierul care spune că treaba e gata (Godot nu se închide mereu
    singur); `stop_on`: text din log la care nu mai are rost să aștepte. Întoarce logul; EngineError la eroare."""
    clean = {k: v for k, v in os.environ.items()
             if k in ("PATH", "LANG", "LC_ALL", "TZ", "SYSTEMROOT", "TEMP", "TMP")}
    tmp = "/tmp" if sandbox_ok() else tempfile.gettempdir()   # scurt: Chromium și Wayland pun aici socketuri
    clean |= {"HOME": str(work), "XDG_RUNTIME_DIR": tmp, "TMPDIR": tmp} | env
    if sandbox_ok():
        a = ["bwrap", "--ro-bind", "/", "/", "--dev-bind", "/dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
             "--tmpfs", "/run/user", "--tmpfs", str(Path.home().resolve())]
        vh = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve()
        if vh.exists() and vh != Path.home().resolve():
            a += ["--tmpfs", str(vh)]
        for p in read:
            a += ["--ro-bind", str(Path(p).resolve()), str(Path(p).resolve())]
        if overlay:
            a += ["--overlay-src", str(overlay), "--tmp-overlay", str(overlay)]
        cmd = a + ["--bind", str(work), str(work), "--unshare-net", "--unshare-pid", "--unshare-ipc",
                   "--die-with-parent", "--new-session", "--chdir", str(work), *cmd]
    elif overlay:
        raise EngineError("un proiect din afară se randează doar în sandbox (Linux cu bwrap)")
    logf = work / "log.txt"
    with open(logf, "wb") as f:
        pr = subprocess.Popen(cmd, cwd=work, env=clean, stdin=subprocess.DEVNULL, stdout=f, stderr=f,
                              start_new_session=True)
        t0, over, why = time.monotonic(), None, ""
        try:
            while pr.poll() is None:
                time.sleep(0.05)
                now = time.monotonic()
                if over is None and ((done and done.exists()) or (stop_on and stop_on in logf.read_text("utf-8", "replace"))):
                    over = now    # a terminat (sau a greșit): are o secundă să se închidă singur
                if over is not None and now - over > 1:
                    break
                if now - t0 > timeout:
                    why = f"n-a terminat în {timeout:.0f} s. "
                    break
        finally:
            if pr.poll() is None:
                if os.name == "posix":
                    os.killpg(pr.pid, signal.SIGKILL)
                else:
                    pr.kill()
            pr.wait()
    log = logf.read_text(encoding="utf-8", errors="replace")
    if why or (over is None and pr.returncode):
        raise EngineError(why + log.strip()[-1500:])
    return log


def tree_hash(folder: Path) -> bytes:
    """Amprenta unui proiect (căi, mărimi, date), pentru cheia de cache: un fișier schimbat = alte cadre."""
    skip = {".godot", ".git", "node_modules", "renders", ".hyperframes"}
    rows = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        for f in sorted(files):
            st = os.stat(os.path.join(root, f))
            rows.append(f"{os.path.relpath(os.path.join(root, f), folder)}|{st.st_size}|{st.st_mtime_ns}")
    return "\n".join(rows).encode()


def main(argv: list[str] | None = None) -> None:
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["install"] and len(a) == 2:
        print(install(a[1]))
    else:
        print(status())


if __name__ == "__main__":
    main()
