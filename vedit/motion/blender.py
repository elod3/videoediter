"""Blender ca al treilea motor de motion: blocurile `bl_*` sunt scripturi Python (bpy) randate de Blender fără
fereastră (`-b`), ca PNG-uri cu alfa, în același cache și în aceeași suprapunere ca blocurile HTML și ae_*.

Când îl folosești: 3D adevărat. Materiale fizice (crom, cupru, vopsea de mașină) luminate de HDRI-uri reale,
bevel care prinde lumina, umbre, motion blur pe obturator, modele 3D. Ce face HTML-ul (text plat, grafice) sau
EffectCraft (animatori de text, efecte 2D) rămâne acolo.

Rețetele stau în vedit/motion/bl/<nume>.py (blocul `bl_<nume>`), cu antetul:
    # @help: ce face
    # @params: {"word": "str*", ...}       (aceleași tipuri ca la blocurile HTML)
    # @dur: [1.2, 5]
    # @hits: [["whoosh", -0.12, -4], ["impact", 0.45, 0]]
    # @engine: eevee | cycles               (opțional; implicit eevee, cu Cycles pe procesor dacă nu e GPU)
Blocul `bl_script` primește codul direct (P.code), scris de agent după skill-ul motion-blender. Codul vede tot
`bpy` (tot Blenderul) plus biblioteca bl/_lib.py.

Siguranța: un script bpy e Python cu acces la tot ce poate procesul. Pe Linux Blender rulează în bwrap: fără
rețea, cu home-ul ascuns (doar Blender-ul și fonturile vedit, citire), singurul folder cu scriere = folderul de
lucru al blocului. Fără sandbox (Mac, Docker fără user namespaces) rețetele merg, dar `bl_script` e refuzat
într-un job cu lacăt pe proiect. Fișierele .blend se deschid mereu cu `-Y` (fără scripturi automate).
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .. import blender_setup as setup

HERE = Path(__file__).resolve().parent
BL = HERE / "bl"
FONT_DIRS = [HERE / "fonts", HERE.parent / "fonts"]

# familia din stil (ca în CSS) -> fișierul din motion/fonts. Fonturile variabile se încarcă în instanța
# implicită, deci familiile fără fișier static cad pe cel mai apropiat static.
FONT_FILES = {
    "Montserrat": "ArchivoBlack-Regular.ttf", "League Gothic": "LeagueGothic[wdth].ttf",
    "Kaushan Script": "KaushanScript-Regular.ttf", "Anton": "Anton-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf", "Instrument Serif": "InstrumentSerif-Regular.ttf",
    "Great Vibes": "GreatVibes-Regular.ttf", "DM Mono": "DMMono-Medium.ttf",
    "Barlow Condensed": "BarlowCondensed-ExtraBoldItalic.ttf", "Bebas Neue": "BebasNeue-Regular.ttf",
    "Playfair Display": "PlayfairDisplay-SemiBoldItalic.ttf", "Cormorant Garamond": "CormorantGaramond-SemiBoldItalic.ttf",
    "Bricolage Grotesque": "BricolageGrotesque-ExtraBold.ttf", "Syne": "Syne-ExtraBold.ttf",
    "Unbounded": "Unbounded-ExtraBold.ttf", "Inter Tight": "InterTight-Medium.ttf",
}


class BlenderError(RuntimeError):
    pass


def available() -> bool:
    return setup.available()


def recipes() -> dict[str, dict]:
    """Rețetele din vedit/motion/bl: {"bl_<nume>": {help, params, dur, hits, engine}}."""
    out = {}
    for f in sorted(BL.glob("*.py")):
        if f.name.startswith("_"):
            continue
        head = {}
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*#\s*@(\w+):\s*(.*)$", line)
            if m:
                head[m[1]] = m[2].strip()
            elif line.strip() and not line.strip().startswith("#"):
                break
        try:
            spec = {"help": head["help"], "params": json.loads(head.get("params", "{}")),
                    "dur": json.loads(head.get("dur", "[1, 6]")), "hits": json.loads(head.get("hits", "[]")),
                    "engine": "blender", "renderer": head.get("engine", "eevee")}
        except (KeyError, json.JSONDecodeError) as e:
            raise BlenderError(f"antet greșit în {f.name}: {e}") from e
        if "images" in head:
            imgs = json.loads(head["images"])
            spec["images"] = [k.rstrip("*") for k in imgs if k.endswith("*")]
            spec["optional_images"] = [k for k in imgs if not k.endswith("*")]
        out["bl_" + f.stem] = spec
    out["bl_script"] = {
        "help": "cod Python (bpy, tot Blenderul) scris de agent, cu biblioteca bl/_lib.py (text, mat, key, camera, "
                "studio, ypos, free_y, card); randat de Blender fără fereastră; citește întâi skill-ul motion-blender",
        "params": {"code": "code*", "values": "dict", "engine": "eevee|cycles"}, "dur": [0.5, 20], "hits": [],
        "engine": "blender", "renderer": "eevee", "images": [],
        "optional_images": ["image", "card1", "card2", "card3", "logo"], "behind_ok": True}
    out["bl_scene"] = {
        "help": "o scenă 3D a proiectului, construită cu blender_scene (tot Blenderul: modele, geometry nodes, "
                "particule, fizică, VFX pe filmare), pusă pe montaj; secunda 0 a blocului = primul cadru al scenei",
        "params": {"scene": "str*", "rev": "str", "engine": "eevee|cycles"}, "dur": [0.3, 60], "hits": [],
        "engine": "blender", "renderer": "eevee", "behind_ok": True}
    return out


def _font(family: str | None, fallback: str) -> str:
    name = FONT_FILES.get(family or "", FONT_FILES[fallback])
    return str(next((d / name for d in FONT_DIRS if (d / name).exists()), FONT_DIRS[0] / name))


def _style_vars(style: dict) -> dict:
    c = style.get("colors") or {}

    def hexok(v, d):
        return v if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else d

    return {
        "accent": hexok(c.get("accent"), "#F5C542"), "ink": hexok(c.get("ink_free") or c.get("ink"), "#FFFFFF"),
        "dark": hexok(c.get("bg"), "#0B0D10"), "accent2": hexok(c.get("accent2"), hexok(c.get("accent"), "#F5C542")),
        "font_display": _font(style.get("font_display"), "Montserrat"),
        "font_huge": _font(style.get("font_huge"), "League Gothic"),
        "font_script": _font(style.get("font_script"), "Kaushan Script"),
        "font_body": _font(style.get("font_body"), "Inter Tight"),
        "tempo": style.get("tempo") or "chill",
    }


def code_for(block: str, params: dict) -> str:
    return params.get("code", "") if block == "bl_script" else (BL / f"{block[3:]}.py").read_text(encoding="utf-8")


def job_data(job: dict) -> dict:
    """Ce vede codul din Blender: P, W, H, FPS, N, DUR, FACE, CAPS, LUMA, BEHIND, S, IMAGES (nume de fișier în
    folderul de lucru), ASSETS (id -> calea filmării, pentru VFX), ENGINE."""
    params = job["params"]
    scene = params.get("_scene") or {}
    f = scene.get("face")
    public = {k: v for k, v in params.items() if not k.startswith("_") and k not in ("code", "engine")}
    if job["block"] in ("bl_script", "bl_scene"):
        public = dict(params.get("values") or {})
    spec = recipes().get(job["block"], {})
    n = max(1, round(job["duration"] * job["fps"]))
    return {
        "P": public, "W": job["width"], "H": job["height"], "FPS": job["fps"], "N": n, "DUR": n / job["fps"],
        "FACE": {"x": f[0], "y": f[1], "w": f[2], "h": f[3]} if f and len(f) == 4 else None,
        "CAPS": params.get("_caps"), "LUMA": scene.get("luma"),
        "BEHIND": params.get("_layer") == "back" or bool(params.get("_behind")),
        "S": _style_vars(job["style"]),
        "IMAGES": {k: Path(v).name for k, v in (job.get("images") or {}).items()},
        "ASSETS": dict(job.get("assets") or {}),
        "DRAFT": bool(params.get("_draft")),
        "ENGINE": os.environ.get("VEDIT_BLENDER_ENGINE") or params.get("engine") or spec.get("renderer", "eevee"),
    }


# ---------------------------------------------------------------- sandbox
@functools.lru_cache(maxsize=1)
def sandbox_ok() -> bool:
    """bwrap merge aici (user namespaces pornite)? Pe Mac și în multe containere Docker, nu."""
    if os.environ.get("VEDIT_BLENDER_SANDBOX") == "0" or not shutil.which("bwrap"):
        return False
    try:
        r = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--unshare-net", "true"],
                           capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def check_script_allowed() -> None:
    """Codul bpy (bl_script, blender_scene) e Python ales de agent. Într-un job (lacăt pe proiect) merge doar în
    sandbox."""
    from ..guard import GuardError, project_lock

    if project_lock() and not sandbox_ok():
        raise GuardError("codul Blender e refuzat în acest job: Blender nu poate rula aici în sandbox (bwrap). "
                         "Folosește rețetele bl_* (doar parametri).")


def _wrap(cmd: list[str], work: Path, exe: str, read: list[str]) -> list[str]:
    if not sandbox_ok():
        return cmd
    home = Path.home().resolve()
    a = ["bwrap", "--ro-bind", "/", "/", "--dev-bind", "/dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
         "--tmpfs", str(home)]
    vh = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve()
    if home not in vh.parents and vh != home:
        a += ["--tmpfs", str(vh)]
    hidden = (home, vh)
    # Blender-ul (cu Python-ul lui), biblioteca, fonturile și filmările date blocului: doar citire
    for p in [Path(exe).resolve().parent, HERE, HERE.parent / "fonts", *(Path(x).resolve() for x in read)]:
        if any(h in p.parents for h in hidden) and p.exists():
            a += ["--ro-bind", str(p), str(p)]
    a += ["--bind", str(work), str(work), "--unshare-net", "--unshare-pid", "--unshare-ipc", "--die-with-parent",
          "--new-session", "--setenv", "HOME", str(work), "--unsetenv", "DISPLAY", "--unsetenv", "WAYLAND_DISPLAY",
          "--chdir", str(work)]
    return a + cmd


def _run(exe: str, work: Path, mode: str, timeout: float, read: list[str]) -> None:
    cmd = [exe, "-b", "--factory-startup", "-noaudio", "-Y", "--offline-mode", "--python-exit-code", "3",
           "--python", str(BL / "_driver.py"), "--", str(work / "job.json"), mode]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VEDIT_", "FAL_", "REPLICATE_", "HF_", "ANTHROPIC"))}
    env["BLENDER_USER_CONFIG"] = env["BLENDER_USER_SCRIPTS"] = str(work / ".blender")
    try:
        r = subprocess.run(_wrap(cmd, work, exe, read), cwd=work, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired as e:
        raise BlenderError(f"Blender n-a terminat în {timeout:.0f} s") from e
    if r.returncode != 0:
        raise BlenderError(_why(r.stdout + "\n" + r.stderr))


def _why(log: str) -> str:
    """Eroarea din log, cu rândul din codul blocului (block.py) sau din _lib.py."""
    lines = [x for x in log.splitlines() if x.strip()]
    tb = [i for i, x in enumerate(lines) if x.startswith("Traceback")]
    if tb:
        body = [x for x in lines[tb[-1]:] if not x.startswith("Error: script failed")]
        where = [x.strip() for x in body if 'File "block.py"' in x or 'File "_lib.py"' in x]
        msg = body[-1]
        if where:
            i = next(k for k, x in enumerate(body) if x.strip() == where[-1])
            src = body[i + 1].strip() if i + 1 < len(body) and not body[i + 1].strip().startswith("File") else ""
            m = re.search(r'File "(\w+\.py)", line (\d+)', where[-1])
            what = "codul tău" if m and m[1] == "block.py" else "_lib.py"
            return f"Blender: {msg} (rândul {m[2] if m else '?'} din {what})" + (f"\n    {src}" if src else "")
        return f"Blender: {msg}"
    bad = [x for x in lines if re.search(r"error|failed|unable", x, re.I)]
    return "Blender: " + " | ".join((bad or lines)[-4:])


def _gpu_failure(msg: str) -> bool:
    return bool(re.search(r"GPU|EGL|OpenGL|Vulkan|context|backend|ACCESS_VIOLATION|SIGSEGV", msg)) and "codul tău" not in msg


def _prepare(job: dict, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    for v in (job.get("images") or {}).values():
        shutil.copy(v, work / Path(v).name)
    if job.get("blend"):
        shutil.copy(job["blend"], work / "scene.blend")
    data = job_data(job)
    (work / "block.py").write_text(job.get("code") if job.get("code") is not None else
                                   code_for(job["block"], job["params"]), encoding="utf-8")
    shutil.copy(BL / "_lib.py", work / "_lib.py")
    (work / "job.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def _render(job: dict, work: Path, mode: str, timeout: float) -> None:
    data = _prepare(job, work)
    exe = setup.ensure()
    read = list((job.get("assets") or {}).values())
    try:
        _run(exe, work, mode, timeout, read)
    except BlenderError as e:
        if data["ENGINE"] != "eevee" or not _gpu_failure(str(e)):
            raise
        data["ENGINE"] = "cycles"   # fără GPU (VPS): EEVEE nu pornește, Cycles pe procesor da
        (work / "job.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        _run(exe, work, mode, timeout * 3, read)


def _scene_job(job: dict) -> dict:
    """bl_scene: scena înghețată la motion_add (VEDIT_HOME/.motion/scenes/<rev>.blend) + filmările ei."""
    if job["block"] != "bl_scene":
        return job
    rev = str(job["params"].get("rev") or "")
    blend = scenes_store() / f"{rev}.blend"
    if not re.fullmatch(r"[0-9a-f]{16}", rev) or not blend.exists():
        raise BlenderError(f"scena {job['params'].get('scene')!r} nu mai are copia de montaj ({rev or 'fără rev'}); "
                           "pune blocul din nou cu motion_add")
    meta = json.loads((scenes_store() / f"{rev}.json").read_text(encoding="utf-8"))
    return {**job, "blend": str(blend), "assets": meta.get("assets", {}), "code": ""}


def render_job(job: dict) -> Path:
    """Un bloc bl_*: PNG-uri cu alfa în out_dir (00000.png...), plus .blend de deschis în Blender, cu .done."""
    if job["block"] == "bl_script":
        check_script_allowed()
    out = Path(job["out_dir"])
    if (out / ".done").exists():
        return out
    job = _scene_job(job)
    work = out.with_name(out.name + ".blwork")   # pe disc, lângă cache (cadrele 1080x1920 nu încap în /tmp)
    shutil.rmtree(work, ignore_errors=True)
    try:
        n = max(1, round(job["duration"] * job["fps"]))
        _render(job, work, "anim", max(300.0, n * 20.0))
        frames = work / "frames"
        got = sorted(frames.glob("*.png"))
        if len(got) < n:
            raise BlenderError(f"Blender a randat {len(got)} cadre din {n}")
        if job["params"].get("_draft"):   # randat la jumătate: adus la mărimea montajului, ca restul cadrelor
            from ..ff import run

            big = work / "big"
            big.mkdir()
            run(["-y", "-start_number", "0", "-i", str(frames / "%05d.png"), "-vf",
                 f"scale={job['width']}:{job['height']}:flags=bicubic", "-start_number", "0", str(big / "%05d.png")],
                timeout=600)
            shutil.rmtree(frames)
            big.rename(frames)
        for x in ("block.blend", "block.py"):
            if (work / x).exists() and (work / x).stat().st_size:
                shutil.copy(work / x, frames / x)
        shutil.rmtree(out, ignore_errors=True)
        frames.rename(out)
        (out / ".done").write_text(str(n))
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render_jobs(jobs: list[dict]) -> None:
    """Pe rând: EEVEE ține GPU-ul ocupat, Cycles toate nucleele; două procese deodată doar se încurcă."""
    for j in jobs:
        render_job(j)


def _scratch(prefix: str) -> Path:
    import tempfile

    base = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".motion"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, suffix=".blwork", dir=base))


def still(block: str, params: dict, style: dict, width: int, height: int, duration: float, at: float,
          images: dict[str, str] | None = None) -> bytes:
    """Un cadru PNG (cu alfa) la secunda `at` din bloc, fără să randeze tot blocul."""
    if block == "bl_script":
        check_script_allowed()
    fps = 30.0
    job = _scene_job({"block": block, "params": params, "style": style, "width": width, "height": height,
                      "fps": fps, "duration": duration, "images": images or {}})
    work = _scratch("still_")
    try:
        frame = min(max(0, round(at * fps)), max(0, round(duration * fps) - 1))
        _render(job, work, f"still:{frame}", 300)
        return (work / "still.png").read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cache_files(block: str) -> list[Path]:
    files = [BL / "_driver.py", BL / "_lib.py"]
    if block not in ("bl_script", "bl_scene"):
        files.append(BL / f"{block[3:]}.py")
    return files


def cache_salt() -> bytes:
    """Versiunea de Blender intră în cheie: alt Blender = alte cadre."""
    try:
        exe = setup.find()
    except setup.BlenderMissing:
        return b"-"
    return ".".join(map(str, setup.version_of(exe))).encode()


# ---------------------------------------------------------------- scenele proiectului (pânza 3D a agentului)
SCENE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")


def scenes_store() -> Path:
    d = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".motion" / "scenes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def scene_path(project_dir: Path, name: str) -> Path:
    if not SCENE_NAME.fullmatch(name or ""):
        raise ValueError("numele scenei: litere mici, cifre, - și _ (maxim 32), ex. „logo-3d”")
    return project_dir / "blender" / f"{name}.blend"


def scene_exec(project_dir: Path, name: str, code: str, assets: dict[str, str], width: int, height: int,
               fps: float, duration: float, style: dict, values: dict | None = None) -> dict:
    """Rulează cod bpy pe scena `name` a proiectului (o face dacă lipsește) și o salvează. Scena veche rămâne ca
    <name>.prev.blend (un pas de undo). {"out": ce a tipărit codul, "scene": rezumatul}."""
    check_script_allowed()
    if not isinstance(code, str) or len(code) > 60000:
        raise ValueError("code: text Python de maxim 60000 de caractere")
    dest = scene_path(project_dir, name)
    job = {"block": "bl_scene", "params": {"values": values or {}}, "style": style, "width": width,
           "height": height, "fps": fps, "duration": duration, "assets": assets, "code": code,
           "blend": str(dest) if dest.exists() else None}
    work = _scratch(f"scene_{name}_")
    try:
        _render(job, work, "exec", 600)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.copy(dest, dest.with_suffix(".prev.blend"))
        shutil.copy(work / "scene.blend", dest.with_suffix(".tmp"))
        os.replace(dest.with_suffix(".tmp"), dest)
        (dest.with_suffix(".assets.json")).write_text(json.dumps(
            {**_scene_assets(dest), **assets}, ensure_ascii=False), encoding="utf-8")
        return {"out": (work / "out.txt").read_text(encoding="utf-8"),
                "scene": json.loads((work / "out.json").read_text(encoding="utf-8"))}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _scene_assets(blend: Path) -> dict:
    f = blend.with_suffix(".assets.json")
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def scene_undo(project_dir: Path, name: str) -> None:
    dest = scene_path(project_dir, name)
    prev = dest.with_suffix(".prev.blend")
    if not prev.exists():
        raise ValueError(f"scena {name} nu are un pas de undo")
    os.replace(prev, dest)


def scene_still(project_dir: Path, name: str, at: float, width: int, height: int, fps: float, style: dict) -> bytes:
    """Cadrul scenei la secunda `at` (din scenă), cu alfa."""
    dest = scene_path(project_dir, name)
    if not dest.exists():
        raise ValueError(f"nu există scena {name}; o faci cu blender_scene")
    job = {"block": "bl_scene", "params": {}, "style": style, "width": width, "height": height, "fps": fps,
           "duration": max(at + 1 / fps, 1 / fps), "assets": _scene_assets(dest), "code": "", "blend": str(dest)}
    work = _scratch(f"look_{name}_")
    try:
        _render(job, work, f"still:{max(0, round(at * fps))}", 300)
        return (work / "still.png").read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def snapshot(project_dir: Path, name: str) -> str:
    """Îngheață scena pentru montaj: copia ei după conținut (rev) în VEDIT_HOME/.motion/scenes. Montajul randează
    mereu copia, deci o scenă schimbată după aceea nu mută pe ascuns un render deja verificat."""
    dest = scene_path(project_dir, name)
    if not dest.exists():
        raise ValueError(f"nu există scena {name}; o faci cu blender_scene")
    rev = hashlib.sha1(dest.read_bytes()).hexdigest()[:16]
    store = scenes_store()
    if not (store / f"{rev}.blend").exists():
        shutil.copy(dest, store / f"{rev}.blend")
        (store / f"{rev}.json").write_text(json.dumps({"scene": name, "assets": _scene_assets(dest)},
                                                      ensure_ascii=False), encoding="utf-8")
    return rev


def scenes(project_dir: Path) -> list[str]:
    d = project_dir / "blender"
    return sorted(p.stem for p in d.glob("*.blend") if not p.name.endswith(".prev.blend")) if d.exists() else []
