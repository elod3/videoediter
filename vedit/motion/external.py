"""Blocurile gd_* (Godot) și hf_* (Hyperframes): PNG-uri cu alfa, în același cache ca restul motion-ului.

Godot: 3D în timp real (modele .glb, particule, fizică, plimbări prin clădiri), de zeci de ori mai rapid ca Blender.
Hyperframes (HeyGen, Apache-2.0): compoziții HTML scrise liber de agent, plus proiecte Hyperframes întregi.

Rețete: gd/<nume>.gd, cu antet `# @help/@params/@dur/@hits` (ca la Blender). `gd_script` / `hf_script` = codul
agentului; `gd_project` / `hf_project` = un proiect de pe disc, randat fără să fie modificat.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from ..imgio import imread

from .. import ff
from . import blender as bl
from . import engines as en
from .engines import EngineError

HERE = Path(__file__).resolve().parent
GD, HF = HERE / "gd", HERE / "hf"
IMAGES = ["image", "card1", "card2", "card3", "logo"]


def recipes() -> dict[str, dict]:
    code = {"code": "code*", "values": "dict"}
    base = {"hits": [], "images": [], "optional_images": IMAGES, "behind_ok": True}
    out = {
        "gd_script": {**base, "engine": "godot", "params": {**code, "model": "path", "blur": "num"}, "dur": [0.3, 60],
                      "help": "cod GDScript al agentului (tot Godot-ul 4: 3D în timp real, particule, fizică, .glb), "
                              "cu biblioteca gd/_lib.gd; fără alt stil cerut, iese realist (HDRI, scanări, motion blur); citește întâi motion_guide(\"godot\")"},
        "gd_project": {**base, "engine": "godot", "params": {"path": "path*", "scene": "str*", "camera": "str",
                                                              "from": "num"}, "dur": [0.3, 120], "full": True,
                       "help": "o scenă dintr-un proiect Godot de pe disc (path = folderul cu project.godot, scene = "
                               "res://x.tscn); proiectul doar se citește. from = secunda din scenă de unde începe"},
        "hf_script": {**base, "engine": "hyperframes", "params": code, "dur": [0.3, 60],
                      "help": "compoziție HTML + GSAP (și three.js) scrisă de agent, randată de Hyperframes; citește "
                              "întâi motion_guide(\"hyperframes\")"},
        "hf_project": {**base, "engine": "hyperframes", "params": {"path": "path*", "values": "dict"},
                       "dur": [0.3, 120], "full": True,
                       "help": "un proiect Hyperframes de pe disc (folderul cu index.html); values = variabilele "
                               "compoziției. Mărimea compoziției trebuie să fie cea a montajului"},
    }
    for f in sorted(GD.glob("[!_]*.gd")):
        head = dict(re.findall(r"^#\s*@(\w+):\s*(.*)$", f.read_text(encoding="utf-8"), re.M))
        out["gd_" + f.stem] = {**base, "engine": "godot", "help": head["help"], "params": json.loads(head["params"]),
                               "dur": json.loads(head["dur"]), "hits": json.loads(head.get("hits", "[]"))}
    return out


def _engine(block: str) -> str:
    return "godot" if block.startswith("gd_") else "hyperframes"


def cache_extra(block: str, params: dict) -> bytes:
    """Ce mai intră în cheia de cache: versiunea motorului, biblioteca, modelul sau proiectul de pe disc."""
    out = (en.GODOT if _engine(block) == "godot" else en.HYPERFRAMES).encode()
    for f in sorted((GD if _engine(block) == "godot" else HF).glob("*.*")) + [Path(__file__)]:
        out += f.read_bytes()
    for k in ("path", "model"):
        p = Path(str(params.get(k) or "")).expanduser()
        if params.get(k) and p.is_dir():
            out += en.tree_hash(p)
        elif params.get(k) and p.is_file():
            out += f"{p.stat().st_size}|{p.stat().st_mtime_ns}".encode()
    return out


def _data(job: dict, frames: int) -> dict:
    d = bl.job_data({**job, "block": "bl_script" if job["block"].endswith("_script") else job["block"]})
    d["N"] = frames
    d["S"]["fonts"] = {k: Path(v).name for k, v in d["S"].items() if k.startswith("font_")}
    return d


# ---------------------------------------------------------------- Godot
def _godot_cmd(exe: str, args: list[str]) -> tuple[list[str], dict]:
    """Godot are nevoie de un ecran ca să deseneze. Pe Linux îi dăm unul al lui, virtual, cu placa video adevărată;
    niciodată ecranul omului."""
    if not sys.platform.startswith("linux"):
        return [exe, "--position", "-4000,-4000", *args], {}
    if shutil.which("kwin_wayland") and Path("/dev/dri").exists():
        import shlex

        run = shlex.join([exe, "--display-driver", "wayland", *args])
        return ["kwin_wayland", "--virtual", "--width", "640", "--height", "360", "--socket", "vedit-gd",
                "--no-lockscreen", "--no-global-shortcuts", "--exit-with-session", run], {}
    if shutil.which("xvfb-run"):
        return ["xvfb-run", "-a", exe, "--display-driver", "x11", "--rendering-driver", "opengl3", *args], \
            {"LIBGL_ALWAYS_SOFTWARE": "1"}
    raise EngineError("Godot cere kwin_wayland sau xvfb-run (un ecran virtual)")


def _godot(job: dict, work: Path, frames: int, only: int) -> None:
    exe, P = en.ensure("godot"), job["params"]
    data = _data(job, frames)
    for f in {Path(v) for k, v in data["S"].items() if k.startswith("font_")}:
        shutil.copy(f, work / f.name)
    draft = bool(P.get("_draft"))
    data |= {"ONLY": only, "OUT": str(work / "frames"), "PROJECT": None, "DRAFT": draft,
             "BLUR": 1 if draft or job["block"] == "gd_project" else max(1, min(32, int((P.get("values") or {}).get("blur") or P.get("blur") or 6)))}
    needs = job["block"] != "gd_project" and str((P.get("values") or P).get("look", "real")) == "real"
    data["SCANS"] = en.ensure_scans() if needs else {"dir": "", "mat": {}}
    shutil.copy(GD / "_driver.gd", work / "_driver.gd")
    shutil.copy(GD / "_lib.gd", work / "_lib.gd")
    shutil.copy(GD / "project.godot", work / "project.godot")
    overlay, path = None, work
    if job["block"] == "gd_project":
        overlay = path = Path(P["path"]).expanduser().resolve()
        if not (path / "project.godot").is_file():
            raise EngineError(f"{path}: nu e un proiect Godot (lipsește project.godot)")
        data["PROJECT"] = {"scene": P["scene"], "camera": P.get("camera") or "", "from": float(P.get("from") or 0)}
    else:
        code = P["code"] if job["block"] == "gd_script" else (GD / f"{job['block'][3:]}.gd").read_text("utf-8")
        if not re.search(r"^\s*extends\b", code, re.M):
            code = 'extends "res://_lib.gd"\n' + code
        (work / "block.gd").write_text(code, encoding="utf-8")
        if P.get("model"):
            m = Path(P["model"]).expanduser()
            shutil.copy(m, work / ("model" + m.suffix.lower()))
            data["MODEL"] = "model" + m.suffix.lower()
            if job["block"] == "gd_reveal":
                from .edges import model_edges

                (work / "edges.bin").write_bytes(model_edges(m).tobytes())
    (work / "job.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    cmd, env = _godot_cmd(exe, ["--audio-driver", "Dummy", "--path", str(path), "--fixed-fps", str(round(job["fps"]) * data["BLUR"]),
                                "--disable-vsync", "--script", str(work / "_driver.gd"), "--", str(work / "job.json")])
    own = job["block"] != "gd_project"    # în proiectul omului, o eroare a unui script de-al lui nu oprește randarea
    log = en.run_boxed(cmd, work, [Path(exe).parent, *filter(None, [data["SCANS"]["dir"]])], env,
                       max(180.0, frames * 8.0), overlay, work / "ok",
                       "SCRIPT ERROR" if own else "")
    if not (work / "ok").exists() or (own and "SCRIPT ERROR" in log):   # Godot iese cu 0 și la greșeli de script
        bad = [x.strip() for x in log.splitlines() if re.search(r"ERROR|Parse Error|at: .*\.gd", x)]
        bad.sort(key=lambda x: "SCRIPT ERROR" not in x and "Parse Error" not in x)
        raise EngineError("Godot: " + (" | ".join(bad[:6]) or log.strip()[-600:]))


# ---------------------------------------------------------------- Hyperframes
def _page(job: dict, data: dict) -> str:
    css = (HERE / "runtime" / "base.css").read_text("utf-8")
    fonts = css[:css.index("* { box-sizing")]
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    libs = "".join(f'<script src="{n}"></script>' for n in
                   ("gsap.min.js", "SplitText.min.js", "DrawSVGPlugin.min.js", "CustomEase.min.js"))
    code = job["params"]["code"]
    if "THREE" in code:
        libs += '<script src="three.min.js"></script>'
    s = data["S"]
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{fonts}
*{{box-sizing:border-box}}html,body{{margin:0;background:transparent}}
#root{{position:relative;width:{data['W']}px;height:{data['H']}px;overflow:hidden;--accent:{s['accent']};
--accent2:{s['accent2']};--ink:{s['ink']};--dark:{s['dark']}}}</style>{libs}</head><body>
<div id="root" data-composition-id="main" data-start="0" data-width="{data['W']}" data-height="{data['H']}"
 data-duration="{data['DUR']:.4f}" data-fps="{data['FPS']}"><script>
const V={js}, tl=gsap.timeline({{paused:true}}), __f=[];
V.onFrame=f=>{{__f.push(f);f(0)}};
tl.to({{}},{{duration:V.DUR,ease:"none"}},0).eventCallback("onUpdate",()=>__f.forEach(f=>f(tl.time())));
</script>
{code}
</div><script>window.__timelines=window.__timelines||{{}};window.__timelines.main=tl;</script></body></html>"""


def _hyperframes(job: dict, work: Path, frames: int, only: int) -> None:
    from .engine import RUNTIME, RUNTIME3D, chrome_bin

    exe, P = en.ensure("hyperframes"), job["params"]
    node, chrome = en.node(), chrome_bin(auto=True)
    ffmpeg, ffprobe = ff.ffmpeg_bin(), ff.ffprobe_bin() or en.ensure("ffprobe")
    page, args = work / "page", []
    if job["block"] == "hf_project":
        src = Path(P["path"]).expanduser().resolve()
        if not (src / "index.html").is_file():
            raise EngineError(f"{src}: nu e un proiect Hyperframes (lipsește index.html)")
        shutil.copytree(src, page, symlinks=True, ignore=shutil.ignore_patterns(".git", "node_modules", "renders"))
        if P.get("values"):
            (work / "vars.json").write_text(json.dumps(P["values"], ensure_ascii=False), encoding="utf-8")
            args = ["--variables-file", str(work / "vars.json")]
    else:
        page.mkdir()
        for f in [*RUNTIME.glob("*.js"), RUNTIME3D / "three.min.js"]:
            shutil.copy(f, page / f.name)
        (page / "fonts").mkdir()
        for d in bl.FONT_DIRS:
            for f in [*d.glob("*.ttf"), *d.glob("*.woff2")]:
                shutil.copy(f, page / "fonts" / f.name)
        for v in (job.get("images") or {}).values():
            shutil.copy(v, page / Path(v).name)
        (page / "index.html").write_text(_page(job, _data(job, frames)), encoding="utf-8")
    fps = job["fps"]
    a, b = (only / fps, (only + 1) / fps) if only >= 0 else (0, frames / fps)
    raw = work / "raw"
    log = en.run_boxed(
        [node, exe, "render", str(page), "--format", "png-sequence", "-o", str(raw), "-f", f"{fps:g}",
         "--start", f"{a:.5f}", "--end", f"{b:.5f}", "--workers", "2", "--no-browser-gpu", *args], work,
        [Path(exe).parents[3], Path(node).resolve().parents[0 if os.name == "nt" else 1], *(Path(x).resolve().parent for x in (chrome, ffmpeg, ffprobe))],
        {"HYPERFRAMES_FFMPEG_PATH": ffmpeg, "HYPERFRAMES_FFPROBE_PATH": ffprobe, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_BROWSER_PATH": chrome,
         "PRODUCER_HEADLESS_SHELL_PATH": chrome, "HYPERFRAMES_RENDER_LOCK": "off"},
        max(180.0, frames * 3.0))
    bad = [x.strip() for x in log.splitlines() if re.search(r"pageerror|Uncaught|ReferenceError|TypeError|SyntaxError", x)]
    if bad:
        raise EngineError("Hyperframes, eroare în pagină: " + " | ".join(bad[:3])[:600])
    (work / "frames").mkdir(exist_ok=True)
    for i, f in enumerate(sorted(raw.glob("*.png"))):
        f.rename(work / "frames" / f"{i:05d}.png")


# ---------------------------------------------------------------- comun
def _render(job: dict, work: Path, only: int = -1) -> Path:
    if job["block"].endswith(("_script", "_project")):
        en.check_code_allowed(_engine(job["block"]))
    n = max(1, round(job["duration"] * job["fps"]))
    for v in (job.get("images") or {}).values():
        shutil.copy(v, work / Path(v).name)
    (work / "frames").mkdir()
    (_godot if _engine(job["block"]) == "godot" else _hyperframes)(job, work, n, only)
    got = sorted((work / "frames").glob("*.png"))
    want = 1 if only >= 0 else n
    if len(got) < want:
        raise EngineError(f"{job['block']}: {len(got)} cadre din {want}")
    import cv2

    h, w = imread(str(got[0]), cv2.IMREAD_UNCHANGED).shape[:2]
    if (w, h) != (job["width"], job["height"]):
        raise EngineError(f"{job['block']}: cadrele au {w}x{h}, montajul are {job['width']}x{job['height']}")
    return work / "frames"


def render_job(job: dict) -> Path:
    out = Path(job["out_dir"])
    if (out / ".done").exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=out.name, suffix=".work", dir=out.parent))
    try:
        frames = _render(job, work)
        n = max(1, round(job["duration"] * job["fps"]))
        for f in sorted(frames.glob("*.png"))[n:]:
            f.unlink()
        shutil.rmtree(out, ignore_errors=True)
        frames.rename(out)
        (out / ".done").write_text(str(n))
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


def still(block: str, params: dict, style: dict, width: int, height: int, duration: float, at: float,
          images: dict[str, str] | None = None) -> bytes:
    fps = 30.0
    job = {"block": block, "params": params, "style": style, "width": width, "height": height, "fps": fps,
           "duration": duration, "images": images or {}}
    work = bl._scratch("still_")
    try:
        frames = _render(job, work, min(max(0, round(at * fps)), max(0, round(duration * fps) - 1)))
        return next(frames.glob("*.png")).read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)
