"""EffectCraft ca al doilea motor de motion: blocurile `ae_*` sunt scripturi JSX în modelul de obiecte al lui After
Effects, randate de EffectCraft (storytold/effectcraft, MIT/Apache-2.0, clona open-source de After Effects) fără
fereastră, ca PNG-uri cu alfa, exact ca blocurile HTML (același cache, aceeași suprapunere în render).

Când îl folosești: ce nu se face bine în HTML. Animatori de text pe literă cu selectori, 3D real cu cameră și
lumini, motion blur adevărat, shape layers cu trim paths, expresii (wiggle, loopOut), cele ~300 de efecte (glow,
turbulent displace, CC-uri...), precomp-uri și track matte.

Rețetele stau în vedit/motion/ae/<nume>.jsx (blocul `ae_<nume>`), cu antetul:
    // @help: ce face
    // @params: {"word": "str*", ...}       (aceleași tipuri ca la blocurile HTML)
    // @dur: [1.2, 4]
    // @hits: [["whoosh", -0.12, -4], ["impact", 0.35, 0]]   (secunde din bloc, dB în plus)
Blocul `ae_script` primește codul direct (P.code), scris de agent după skill-ul motion-effectcraft.

Siguranța: scripturile rulează în sandbox-ul EffectCraft (fără comenzi de sistem, fără fișiere în afara folderului
proiectului) cu un folder de configurare al lui vedit, deci o preferință „Allow Scripts to Write Files” pornită în
aplicație nu se aplică aici.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .engines import ensure, kit

HERE = Path(__file__).resolve().parent
AE = HERE / "ae"
FONT_DIRS = [HERE / "fonts", HERE.parent / "fonts"]

# fonturile stilurilor (nume de familie, ca în CSS) -> numele PostScript pe care îl cere EffectCraft
PS_FONTS = {
    "Montserrat": "Montserrat-Black", "League Gothic": "LeagueGothic-Regular", "Kaushan Script": "KaushanScript-Regular",
    "Anton": "Anton-Regular", "Archivo": "Archivo-Regular", "Archivo Black": "ArchivoBlack-Regular",
    "Instrument Serif": "InstrumentSerif-Regular", "Caveat": "Caveat-Bold", "Great Vibes": "GreatVibes-Regular",
    "DM Mono": "DMMono-Medium", "Barlow Condensed": "BarlowCondensed-ExtraBoldItalic",
    "Barlow Condensed SemiBold": "BarlowCondensed-SemiBold", "Bebas Neue": "BebasNeue-Regular",
    "Playfair Display": "PlayfairDisplay-SemiBoldItalic", "Playfair Display Black": "PlayfairDisplay-ExtraBoldItalic",
    "Cormorant Garamond": "CormorantGaramond-SemiBoldItalic", "Bricolage Grotesque": "BricolageGrotesque-ExtraBold",
    "Bricolage Grotesque Medium": "BricolageGrotesque-Medium", "Syne": "Syne-ExtraBold",
    "Unbounded": "Unbounded-ExtraBold", "Inter Tight": "InterTight-Medium", "Inter Tight Italic": "InterTight-LightItalic",
}


CHUNK_FRAMES = 45     # cadre randate de un singur proces EffectCraft (memoria crește cu fiecare cadru)


class EffectCraftError(RuntimeError):
    pass


def cli(auto: bool = False) -> str:
    """Calea lui effectcraft-cli: VEDIT_EFFECTCRAFT, apoi cea mai nouă versiune din ~/.local/opt, apoi PATH."""
    env = os.environ.get("VEDIT_EFFECTCRAFT")
    if env:
        if not os.access(env, os.X_OK):
            raise EffectCraftError(f"VEDIT_EFFECTCRAFT={env} nu e executabil")
        return env

    def ver(p: str) -> tuple:
        m = re.search(r"effectcraft-(\d+)\.(\d+)\.(\d+)", p)
        return tuple(int(x) for x in m.groups()) if m else (0,)

    found = sorted(glob.glob(os.path.expanduser("~/.local/opt/effectcraft-*/bin/effectcraft-cli")), key=ver)
    if found:
        return found[-1]
    on_path = kit("effectcraft") or shutil.which("effectcraft-cli")
    if on_path:
        return on_path
    if auto:
        try:
            return ensure("effectcraft")
        except (RuntimeError, OSError) as e:
            raise EffectCraftError(f"lipsește EffectCraft (blocurile ae_*) și nu l-am putut descărca: {e}") from e
    raise EffectCraftError("lipsește EffectCraft (blocurile ae_*): `vedit-engines install effectcraft`")


def available() -> bool:
    try:
        cli()
        return True
    except EffectCraftError:
        return False


def _env() -> dict:
    env = dict(os.environ)
    env["EFFECTCRAFT_FONT_DIRS"] = os.pathsep.join(str(d) for d in FONT_DIRS if d.exists())
    # configurare proprie: preferințele aplicației (ex. scripturi cu acces la fișiere / rețea) nu ajung aici
    cfg = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".effectcraft"
    cfg.mkdir(parents=True, exist_ok=True)
    env["EFFECTCRAFT_CONFIG_DIR"] = str(cfg)
    return env


def recipes() -> dict[str, dict]:
    """Rețetele din vedit/motion/ae: {"ae_<nume>": {help, params, dur, hits, engine}}."""
    out = {}
    for f in sorted(AE.glob("*.jsx")):
        if f.name.startswith("_"):
            continue
        head = {}
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*//\s*@(\w+):\s*(.*)$", line)
            if m:
                head[m[1]] = m[2].strip()
            elif line.strip() and not line.strip().startswith("//"):
                break
        try:
            hits = head.get("hits", "[]")  # „times”: câte o lovitură pe fiecare cuvânt din P.times
            spec = {"help": head["help"], "params": json.loads(head.get("params", "{}")),
                    "dur": json.loads(head.get("dur", "[1, 6]")), "hits": hits if hits == "times" else json.loads(hits),
                    "engine": "effectcraft"}
        except (KeyError, json.JSONDecodeError) as e:
            raise EffectCraftError(f"antet greșit în {f.name}: {e}") from e
        if head.get("behind_ok") == "true":
            spec["behind_ok"] = True
        if "images" in head:  # pozele opționale ale rețetei (chei din `images` la motion_add)
            spec["images"], spec["optional_images"] = [], json.loads(head["images"])
        out["ae_" + f.stem] = spec
    out["ae_script"] = {
        "help": "cod JSX scris de agent (modelul de obiecte After Effects, biblioteca _lib.jsx: text, reveal, keys, "
                "slot, camera, exitAll...), randat de EffectCraft; citește întâi skill-ul motion-effectcraft",
        "params": {"code": "code*", "values": "dict"}, "dur": [0.5, 20], "hits": [], "engine": "effectcraft",
        "images": [], "optional_images": ["image", "card1", "card2", "card3", "logo"], "behind_ok": True}
    return out


def _style_vars(style: dict) -> dict:
    c = style.get("colors") or {}
    disp = style.get("font_display") or "Montserrat"
    return {
        "accent": c.get("accent") or "#f5c542", "ink": c.get("ink_free") or c.get("ink") or "#ffffff",
        "dark": c.get("bg") or "#0b0d10", "muted": c.get("muted_free") or "#d0d0d0",
        "font_display": disp, "font_display_ps": PS_FONTS.get(disp, "Montserrat-Black"),
        "font_huge_ps": PS_FONTS.get(style.get("font_huge") or "League Gothic", "LeagueGothic-Regular"),
        "font_script_ps": PS_FONTS.get(style.get("font_script") or "Kaushan Script", "KaushanScript-Regular"),
        "font_body_ps": PS_FONTS.get(style.get("font_body") or "Montserrat", "Montserrat-Black"),
        # look-urile (styles/*.json): fontul special (cuvântul-cheie, serif / script), al doilea accent, fundalul
        # scenelor pe tot ecranul, tempo-ul (chill / hyper) și animația „la 15 cadre” a textului (posterize)
        "font_special_ps": PS_FONTS.get(style.get("font_special") or "Cormorant Garamond", "CormorantGaramond-SemiBoldItalic"),
        "accent2": c.get("accent2") or c.get("accent") or "#f5c542",
        "bg2": c.get("bg2") if str(c.get("bg2", "")).startswith("#") else (c.get("bg") or "#0b0d10"),
        "tempo": style.get("tempo") or "chill", "posterize": int(style.get("posterize") or 0),
        "grain": float(style.get("grain") or 0), "font_light_ps": "InterTight-Medium",
    }


def script_for(block: str, params: dict, style: dict, width: int, height: int, fps: float, n_frames: int,
               images: dict[str, str]) -> str:
    """Scriptul complet: datele blocului + biblioteca + rețeta (sau codul agentului)."""
    scene = params.get("_scene") or {}
    f = scene.get("face")
    face = {"x": f[0], "y": f[1], "w": f[2], "h": f[3]} if f and len(f) == 4 else None
    public = {k: v for k, v in params.items() if not k.startswith("_") and k != "code"}
    if block == "ae_script":
        public = dict(params.get("values") or {})
    head = (f"var P = {json.dumps(public, ensure_ascii=False)};\n"
            f"var W = {width}, H = {height}, FPS = {fps:g}, DUR = {n_frames / fps:.6f};\n"
            f"var FACE = {json.dumps(face)}, CAPS = {json.dumps(params.get('_caps'))}, "
            f"LUMA = {json.dumps(scene.get('luma'))}, "
            f"BEHIND = {json.dumps(params.get('_layer') == 'back' or bool(params.get('_behind')))};\n"
            f"var S = {json.dumps(_style_vars(style), ensure_ascii=False)};\n"
            f"var IMAGES = {json.dumps({k: Path(v).name for k, v in images.items()}, ensure_ascii=False)};\n")
    lib = (AE / "_lib.jsx").read_text(encoding="utf-8")
    body = params.get("code", "") if block == "ae_script" else (AE / f"{block[3:]}.jsx").read_text(encoding="utf-8")
    return head + lib + "\n// ---- bloc\n" + body + "\napp.project.save(new File(\"block.ecproj\"));\n"


def _run(args: list[str], cwd: Path, timeout: float) -> str:
    try:
        r = subprocess.run([cli(auto=True), *args], cwd=cwd, env=_env(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           check=False)
    except subprocess.TimeoutExpired as e:
        raise EffectCraftError(f"EffectCraft n-a terminat în {timeout:.0f} s ({args[0]})") from e
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip().splitlines()
        raise EffectCraftError("EffectCraft: " + " | ".join(msg[-4:]))
    return r.stdout


def _project(job: dict, work: Path) -> Path:
    n = max(1, round(job["duration"] * job["fps"]))
    for v in (job.get("images") or {}).values():  # pozele lângă proiect: sandbox-ul citește doar de acolo
        shutil.copy(v, work / Path(v).name)
    (work / "block.jsx").write_text(script_for(job["block"], job["params"], job["style"], job["width"],
                                               job["height"], job["fps"], n, job.get("images") or {}),
                                    encoding="utf-8")
    try:
        _run(["script", "block.jsx", "--empty"], work, 120)
    except EffectCraftError as e:
        raise EffectCraftError(_where(str(e), (work / "block.jsx").read_text(encoding="utf-8"))) from None
    return work / "block.ecproj"


def _where(msg: str, js: str) -> str:
    """Eroarea din scriptul compus, tradusă în rândul din codul blocului (sau din _lib.jsx), cu textul lui."""
    m = re.search(r"block\.jsx:(\d+):(\d+)", msg)
    if not m:
        return msg
    lines = js.splitlines()
    n = int(m[1])
    mark = next((i + 1 for i, x in enumerate(lines) if x.startswith("// ---- bloc")), 0)
    lib0 = next((i + 1 for i, x in enumerate(lines) if x.startswith("/* Biblioteca comună")), 0)
    src = lines[n - 1].strip() if 0 < n <= len(lines) else ""
    where = (f"rândul {n - mark} din codul blocului" if n > mark else
             f"rândul {n - lib0 + 1} din _lib.jsx" if lib0 and n >= lib0 else f"rândul {n} din datele blocului")
    return f"{msg[:m.start()]}{where}, coloana {m[2]}: {msg[m.end():].lstrip(': ')}\n    {src}"


def render_job(job: dict) -> Path:
    """Un bloc ae_*: scriptul -> proiect .ecproj -> PNG-uri cu alfa în out_dir (00000.png...), cu .done."""
    out = Path(job["out_dir"])
    if (out / ".done").exists():
        return out
    tmp = out.with_name(out.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix="vedit_ae_"))
    try:
        proj = _project(job, work)
        n = max(1, round(job["duration"] * job["fps"]))
        # pe bucăți, câte un proces: EffectCraft ține în memorie cadrele randate, iar o scenă 3D lungă la 1080x1920
        # cu motion blur trecea de 5 GB și era oprită de sistem (pe un laptop cu 8 GB)
        step = CHUNK_FRAMES
        for a in range(0, n, step):
            b = min(n, a + step)
            _run(["render", "--project", str(proj), "--comp", "vedit", "--out", str(tmp / "[#####].png"),
                  "--format", "png", "--channels", "rgba", "--fps", f"{job['fps']:g}",
                  "--start", f"{a / job['fps']:.6f}", "--end", f"{b / job['fps']:.6f}"], work, max(120.0, (b - a) * 3.0))
        got = sorted(tmp.glob("*.png"))
        if len(got) < n:
            raise EffectCraftError(f"EffectCraft a randat {len(got)} cadre din {n}")
        shutil.copy(proj, tmp / "block.ecproj")      # proiectul, de deschis în EffectCraft pentru retușuri
        shutil.copy(work / "block.jsx", tmp / "block.jsx")
        shutil.rmtree(out, ignore_errors=True)
        tmp.rename(out)
        (out / ".done").write_text(str(n))
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)


def render_jobs(jobs: list[dict]) -> None:
    """Mai multe blocuri ae_* deodată. EffectCraft folosește deja toate nucleele la randare, deci două procese
    în paralel ajung (unul scrie scriptul cât celălalt randează)."""
    from concurrent.futures import ThreadPoolExecutor

    todo = [j for j in jobs if not (Path(j["out_dir"]) / ".done").exists()]
    if not todo:
        return
    with ThreadPoolExecutor(max_workers=min(2, len(todo))) as ex:
        list(ex.map(render_job, todo))


def still(block: str, params: dict, style: dict, width: int, height: int, duration: float, at: float,
          images: dict[str, str] | None = None) -> bytes:
    """Un cadru PNG (cu alfa) la secunda `at` din bloc, fără să randeze tot blocul."""
    fps = 30.0
    job = {"block": block, "params": params, "style": style, "width": width, "height": height, "fps": fps,
           "duration": duration, "images": images or {}}
    work = Path(tempfile.mkdtemp(prefix="vedit_ae_"))
    try:
        proj = _project(job, work)
        _run(["render-frame", "--project", str(proj), "--comp", "vedit", "--time", f"{at:.4f}", "--out",
              str(work / "still.png"), "--transparent"], work, 120)
        return (work / "still.png").read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)
