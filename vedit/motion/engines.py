"""Motoarele de motion instalate de vedit lângă Blender: Godot (gd_*) și Hyperframes (hf_*). Găsire, instalare cu
versiune și sumă fixate, și cutia (bwrap) în care rulează codul agentului.

Godot-ul de aici e DOAR al lui vedit: stă în ~/.local/opt/vedit-godot-<versiune>. Un Godot instalat de om (PATH,
~/.local/opt/godot*) nu e folosit și nu e atins: acela e pentru jocurile lui.

    vedit-engines status | install godot | install hyperframes
"""
from __future__ import annotations

import json
import os
import re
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


# Restul uneltelor, tot cu versiune și sumă fixate: nume -> (versiune, platformă -> (URL, SHA256, executabilul din arhivă))
_CR, _ND, _EC, _FP = "159.0.8154.112", "26.15.1", "0.13.0", "6.1.1"
_CRU = f"https://storage.googleapis.com/chrome-for-testing-public/{_CR}"
_NDU = f"https://nodejs.org/dist/v{_ND}/node-v{_ND}"
_ECU = f"https://github.com/storytold/effectcraft/releases/download/v{_EC}/effectcraft"
_FPU = f"https://github.com/eugeneware/ffmpeg-static/releases/download/b{_FP}/ffprobe"
KIT = {
    "ffprobe": (_FP, {       # doar pentru Hyperframes; ffmpeg-ul e deja în aplicație
        "linux-x64": (f"{_FPU}-linux-x64.gz", "25d9b6ccb05e3d9de9e04e31e2506d8dd7f9f0418981965ac6df12e8d3afd067", "ffprobe"),
        "macos-arm64": (f"{_FPU}-darwin-arm64.gz", "d986a8ec7b030899fe66a8a288ed809a3543338705a3ce178cfb85869c5d80be", "ffprobe"),
        "windows-x64": (f"{_FPU}-win32-x64.gz", "f309e6223ad89d2fe54bccd420a7709b66fd27540674e92309578ed491a43c8d", "ffprobe.exe")}),
    "chrome": (_CR, {
        "linux-x64": (f"{_CRU}/linux64/chrome-headless-shell-linux64.zip", "698e182d4e1144476a76e1453057a7cd8b4a5532270ff8813942df620b02a802",
                      "chrome-headless-shell-linux64/chrome-headless-shell"),
        "macos-arm64": (f"{_CRU}/mac-arm64/chrome-headless-shell-mac-arm64.zip", "8f64b835cbc04ab0a6f6cf014fcf5b1acd97bc386045e96d5e3d8fddc9714a54",
                        "chrome-headless-shell-mac-arm64/chrome-headless-shell"),
        "windows-x64": (f"{_CRU}/win64/chrome-headless-shell-win64.zip", "7ad3b156ffc0c19e6cb6ecb2767c00b4d97496425d1792688e1a98bed58e8ccd",
                        "chrome-headless-shell-win64/chrome-headless-shell.exe")}),
    "node": (_ND, {
        "linux-x64": (f"{_NDU}-linux-x64.tar.xz", "382e7f8a496c242fcfa2063d23d7904cb5b0629a6cb059e26548f047511e41ae", f"node-v{_ND}-linux-x64/bin/node"),
        "macos-arm64": (f"{_NDU}-darwin-arm64.tar.gz", "61736b6519adcc3142aba5a7cffe0763cd750f96b58a27ea4c95f109d9fe6515", f"node-v{_ND}-darwin-arm64/bin/node"),
        "windows-x64": (f"{_NDU}-win-x64.zip", "d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e", f"node-v{_ND}-win-x64/node.exe")}),
    "effectcraft": (_EC, {
        "linux-x64": (f"{_ECU}-{_EC}-linux-x86_64.tar.gz", "cb9c007f80802549f11efcf1e030c56c2a44ab11870a588850355dadfa5ab18c",
                      f"effectcraft-{_EC}-linux-x86_64/bin/effectcraft-cli"),
        "macos-arm64": (f"{_ECU}-cli-{_EC}-macos-universal.zip", "81babf492f2ce35ef9e2c3590d2647b69f507dd0485c7f72a4da426822caca93",
                        f"effectcraft-cli-{_EC}-macos-universal/effectcraft-cli"),
        "windows-x64": (f"{_ECU}-{_EC}-windows-x64-portable.zip", "441a1905165d80eb374bc89f653fdb04d2e528fbf690d9d5323d6820f4d924b2",
                        f"effectcraft-{_EC}-windows-x64-portable/effectcraft-cli.exe")}),
}


def kit(name: str) -> str | None:
    """Executabilul pus de vedit (chrome, node, effectcraft), dacă e instalat."""
    ver, plats = KIT[name]
    if bs.plat() not in plats:
        return None
    exe = bs.opt_dir() / f"vedit-{name}-{ver}" / plats[bs.plat()][2]
    return str(exe) if exe.is_file() else None


def _err(s: str) -> None:
    if sys.stderr:                       # aplicația cu fereastră de pe Windows n-are consolă
        print(s, file=sys.stderr)


def _put(name: str, folder: Path, url: str, sha: str, rel: str, log) -> str:
    """Descarcă, verifică suma, dezarhivează alături și abia apoi mută la locul lui: jumătăți de instalare nu există."""
    with bs._Lock(bs.opt_dir() / f".vedit-{name}.lock"):
        if not (folder / rel).is_file():
            log(f"descarc {name}")
            tmp = folder.with_name(folder.name + ".nou")
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            try:
                arch = folder.with_name(folder.name + "-" + url.rsplit("/", 1)[1])
                bs._download(url, arch, sha, log)
                log("dezarhivez")
                unpack(arch, tmp)
                arch.unlink()
                (tmp / rel).chmod(0o755)
                shutil.rmtree(folder, ignore_errors=True)
                tmp.rename(folder)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    return str(folder / rel)


def unpack(arch: Path, dest: Path) -> None:
    if arch.name.endswith((".tar.gz", ".tar.xz")):
        import tarfile

        with tarfile.open(arch) as t:
            t.extractall(dest, filter="data")
    elif arch.name.endswith(".gz"):      # un singur program, comprimat
        import gzip

        with gzip.open(arch) as f, open(dest / ("ffprobe.exe" if sys.platform == "win32" else "ffprobe"), "wb") as g:
            shutil.copyfileobj(f, g)
    elif sys.platform == "darwin":       # zipfile pierde legăturile și drepturile din .app
        subprocess.run(["ditto", "-x", "-k", str(arch), str(dest)], check=True, capture_output=True)
    else:
        with zipfile.ZipFile(arch) as z:
            z.extractall(dest)


def godot() -> str:
    env = os.environ.get("VEDIT_GODOT")
    pin = GODOT_PINS.get(bs.plat())
    exe = Path(env) if env else (godot_dir() / pin[2] if pin else None)
    if exe is None or not os.access(exe, os.X_OK):
        raise EngineError(f"lipsește Godot-ul lui vedit ({exe or bs.plat()}): `vedit-engines install godot`")
    return str(exe)


def node(auto: bool = True) -> str | None:
    """Node.js ≥ 22.19 pentru Hyperframes: cel pus de vedit, apoi cel din sistem dacă e destul de nou."""
    if exe := os.environ.get("VEDIT_NODE") or kit("node"):
        return exe
    if exe := shutil.which("node"):
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, check=False)
        if tuple(int(x) for x in re.findall(r"\d+", r.stdout)[:2]) >= (22, 19):
            return exe
    return ensure("node") if auto else None


def hyperframes() -> str:
    env = os.environ.get("VEDIT_HYPERFRAMES")
    exe = Path(env) if env else hyperframes_dir() / "node_modules/hyperframes/bin/hyperframes.mjs"
    if not exe.is_file():
        raise EngineError("lipsește Hyperframes: `vedit-engines install hyperframes`")
    return str(exe)


def available(name: str) -> bool:
    try:
        return bool({"godot": godot, "hyperframes": hyperframes}[name]())
    except EngineError:
        return False


def install(name: str, log=_err) -> str:
    if name == "godot":
        pin = GODOT_PINS.get(bs.plat())
        if not pin:
            raise EngineError(f"nu am un Godot fixat pentru {bs.plat()}; pune calea în VEDIT_GODOT")
        _put("godot", godot_dir(), _REL + pin[0], pin[1], pin[2], log)
        return godot()
    if name in KIT:
        ver, plats = KIT[name]
        if bs.plat() not in plats:
            raise EngineError(f"nu am un {name} fixat pentru {bs.plat()}")
        return _put(name, bs.opt_dir() / f"vedit-{name}-{ver}", *plats[bs.plat()], log)
    if name == "hyperframes":
        exe, d = node(auto=False) or install("node", log), hyperframes_dir()
        with bs._Lock(bs.opt_dir() / ".vedit-hyperframes.lock"):
            if available("hyperframes"):
                return hyperframes()
            log("instalez Hyperframes")
            d.mkdir(parents=True, exist_ok=True)
            for f in ("package.json", "package-lock.json"):   # lockfile-ul fixează fiecare pachet prin SHA512
                shutil.copy(HERE / "hf" / f, d / f)
            top = Path(exe).resolve().parent                    # npm-ul care vine cu Node-ul ales
            cli = next((c for c in (top / "node_modules/npm/bin/npm-cli.js", top.parent / "lib/node_modules/npm/bin/npm-cli.js") if c.is_file()), None)
            npm = [exe, str(cli)] if cli else [shutil.which("npm") or "npm"]
            r = subprocess.run([*npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=d,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False)
            if r.returncode:
                shutil.rmtree(d / "node_modules", ignore_errors=True)
                raise EngineError("npm ci a eșuat: " + r.stderr[-400:])
        return hyperframes()
    if name == "scans":
        return ensure_scans()["dir"]
    raise EngineError("motor: godot, hyperframes, effectcraft, chrome, node, ffprobe sau scans")


def ensure(name: str) -> str:
    """Calea motorului; dacă lipsește îl instalează (VEDIT_ENGINES_AUTOINSTALL=0 oprește asta)."""
    have = kit(name) if name in KIT else available(name)
    if not have and os.environ.get("VEDIT_ENGINES_AUTOINSTALL", "1") != "0":
        return install(name)
    if name in KIT:
        if not have:
            raise EngineError(f"lipsește {name}: `vedit-engines install {name}`")
        return have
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

        with bs._Lock(bs.opt_dir() / ".vedit-scans.lock"):
            for f, url, sha in todo:
                if not f.exists():
                    bs._download(url, f, sha, _err)
            for n, x in zips:
                arch = d / f"{n}.zip"
                bs._download(x["url"], arch, x["sha256"], _err)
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
    out += [f"{n}: {kit(n) or 'nepus de vedit (se descarcă la nevoie)'}" for n in KIT]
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
             if k in ("PATH", "LANG", "LC_ALL", "TZ") or (os.name == "nt" and k.upper() in (
                 "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "PROGRAMDATA", "PROGRAMFILES",
                 "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"))}
    tmp = "/tmp" if sandbox_ok() else tempfile.gettempdir()   # scurt: Chromium și Wayland pun aici socketuri
    clean |= {"HOME": str(work), "XDG_RUNTIME_DIR": tmp, "TMPDIR": tmp} | env
    if os.name == "nt":
        clean |= {"USERPROFILE": str(work), "APPDATA": str(work), "LOCALAPPDATA": str(work)}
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
