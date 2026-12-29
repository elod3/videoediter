"""Proba aplicației împachetate, pe orice sistem: `vedit --selftest` creează un proiect, îl colorează și îl randează."""
from __future__ import annotations

import faulthandler
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path


def _say(text: str) -> None:
    """Pasul curent, scris imediat: dacă proba se blochează, se vede unde."""
    f = os.environ.get("VEDIT_SELFTEST_LOG")
    if f:
        with open(f + ".pasi", "a", encoding="utf-8") as h:
            h.write(f"{time.strftime('%H:%M:%S')} {text}\n")


def run() -> int:
    if f := os.environ.get("VEDIT_SELFTEST_LOG"):
        run.stacks = open(f + ".fire", "w")  # noqa: SIM115 - rămâne deschis cât ține proba
        faulthandler.dump_traceback_later(int(os.environ.get("VEDIT_SELFTEST_MAX", 720)), exit=True, file=run.stacks)
    from .main import Main, make_app
    from .quiet import quiet_windows

    quiet_windows()
    with tempfile.TemporaryDirectory(prefix="vedit probă ", ignore_cleanup_errors=True) as d:   # spațiu + diacritice
        os.environ["VEDIT_HOME"] = d
        log = Path(os.environ.get("VEDIT_SELFTEST_LOG", Path(d) / "log.txt"))
        try:
            from ..ff import run as ff
            from ..project import Project

            src = Path(d) / "sursă.mp4"
            ff(["-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=2", "-f", "lavfi", "-i", "sine=d=2", "-shortest",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)])
            _say("proiect")
            p = Project("proba")
            p.add_asset(str(src))
            p.add_clip("a0", 0, 1.5)
            _say("fereastra")
            app = make_app()
            w = Main()
            w.show()
            w.open("proba")
            end = time.time() + 60
            while w.lib.pending and time.time() < end:
                app.processEvents()
                time.sleep(0.01)
            _say("Color")
            w.go("Color")
            w.color.change({"sat": 70, "contrast": 1.2, "w_shape": "circle"}, True)
            end = time.time() + 2
            while time.time() < end:
                app.processEvents()
                time.sleep(0.01)
            gl = w.cv.view.gl_error or "OpenGL ok"
            assert w.color.base is not None and w.color.base.any(), "viewerul n-a primit niciun cadru"
            _say("randare")
            r = Project("proba").render(preview=True, name="proba")
            assert Path(r["path"]).stat().st_size > 1000
            w.close()
            bad = deep(Path(d))
            log.write_text(f"{'PICAT' if bad else 'OK'} {sys.platform} · {gl}\n" + "".join(f"- {x}\n" for x in bad), encoding="utf-8")
            return int(bool(bad))
        except Exception:  # noqa: BLE001 - motivul merge în jurnal: aplicația n-are consolă
            import traceback

            log.write_text(traceback.format_exc(), encoding="utf-8")
            return 1


def deep(d: Path) -> list[str]:
    """Tot ce poate cere un om de la aplicație, cu ffmpeg-ul și bibliotecile din pachet. Întoarce ce n-a mers."""
    from ..ff import run as ff
    from ..nodes import CATALOG
    from ..project import Project
    from ..timeline import TRANSITIONS
    from . import edits
    from .library import FILTERS, FUSION_TITLES, title_of

    bad, enc = [], ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"]
    tone, pic = ["-f", "lavfi", "-i", "sine=d=2"], ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=2"]

    def step(name, fn):
        _say(name)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - se adună toate, nu se oprește la prima
            text = str(e).strip()
            bad.append(f"{name}: {type(e).__name__} {text[-1500:]}")

    def film(p, name):
        r = p.render(preview=True, name=name)
        if Path(r["path"]).stat().st_size < 1000:
            raise RuntimeError("fișier gol")

    # ---- fișiere de la oameni: nume cu semne, telefon ținut vertical, fără sunet, poze, muzică
    odd = d / "Ion's clip, final [1] ăîș; 100%.mp4"
    kinds = {odd: [*pic, *tone, *enc], d / "fara sunet.mp4": [*pic, "-c:v", "libx264", "-pix_fmt", "yuv420p"],
             d / "web.webm": [*pic, *tone, "-c:v", "libvpx", "-c:a", "libopus", "-shortest"], d / "poza.jpg": [*pic, "-frames:v", "1"], d / "poza.png": [*pic, "-frames:v", "1"],
             d / "hevc10.mov": [*pic, *tone, "-c:v", "libx265", "-x265-params", "log-level=none", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1", "-c:a", "aac", "-shortest"],
             d / "muzica.mp3": tone, d / "voce.m4a": tone}
    p = Project("fisiere")
    for f, args in kinds.items():
        def one(f=f, args=args):
            ff(["-y", *args, str(f)])
            old = set(p.s.assets)
            p.add_asset(str(f))
            aid = next(a for a in p.s.assets if a not in old)
            if p.s.assets[aid].has_video:
                edits.append(p, aid, None, 0, min(p.s.assets[aid].duration or 1, 1))
            else:
                edits.audio_add(p, aid, 0.0, 0, 1)
        step(f.name, one)
    step("montaj din toate fișierele", lambda: film(p, "f"))

    # ---- tranzițiile, titlurile, efectele
    q = Project("efecte")
    q.add_asset(str(odd))
    for _ in range(2):
        edits.append(q, "a0", None, 0, .8)
    a, b = (c.id for c in q.tl.clips)
    for k in TRANSITIONS:
        step(f"tranziția {k}", lambda k=k: (edits.transition(q, b, k, duration=.3), film(q, "t")))
    step("scos tranziția", lambda: edits.transition(q, b, ""))
    for name in FUSION_TITLES:
        def title(name=name):
            text, style, anim = title_of(name, q.tl.width, q.tl.height)
            i = edits.title_add(q, 0, name, text, style, anim, 1.2)
            film(q, "w")
            edits.delete(q, "title", i)
        step(f"titlul {name}", title)
    for k in dict.fromkeys(k for _, ks in FILTERS for k in ks):
        def fx(k=k):
            old = q.tl.clip(a).ofx
            edits.effect_add(q, "clip", a, k)
            film(q, "e")
            with q.edit() as tl:
                tl.clip(a).ofx = list(old)
        if k in CATALOG:
            step(f"efectul {k}", fx)

    # ---- piste, fade-uri, culoare, sunet
    def layers():
        i = edits.place(q, "a0", .1, 0, 1, 4)
        edits.fields(q, "broll", i, vin=.2, vout=.2)
        edits.detach(q, a, 0.0)
        edits.fields(q, "clip", a, vin=.2)
        film(q, "p")
    step("piste și fade-uri", layers)
    step("Noise Reduction", lambda: (q.audio_clean("a0", "medium"), film(q, "n")))
    step("Dialogue Processor", lambda: (q.audio_clean("a0", "studio"), film(q, "n")))
    step("stabilizare", lambda: q.stabilize("a0"))
    step("export la calitate întreagă", lambda: q.render(preview=False, name="plin"))

    # ---- subtitrări, voiceover, fețe: bibliotecile sunt în pachet
    def speech():
        import ctranslate2  # noqa: F401
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
        from faster_whisper import WhisperModel  # noqa: F401

    step("bibliotecile de subtitrări", speech)

    def tools():                                       # ce pornește agentul: aplicația însăși, ca server de unelte
        import subprocess

        from .connect import command

        ask = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
               "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "proba", "version": "1"}}}
        x = subprocess.Popen(command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stop = threading.Timer(90, x.kill)
        stop.start()
        try:
            x.stdin.write((json.dumps(ask) + "\n").encode())
            x.stdin.flush()
            line = x.stdout.readline()
            if b'"serverInfo"' not in line:
                raise RuntimeError(f"fără răspuns: {line[:200]!r}")
        finally:
            stop.cancel()
            x.kill()
            x.wait()
    step("uneltele agentului", tools)
    if os.environ.get("VEDIT_SELFTEST_NET"):                # descarcă modelele mici și le și folosește
        def talk():
            from .. import tts
            from ..transcribe import transcribe

            wav = d / "vorbit.wav"
            tts.synth("This is a short test of the video editor.", "en", str(wav))
            words = " ".join(w.text for w in transcribe(str(wav), "tiny", "en").words).lower()
            if "test" not in words:
                raise RuntimeError(f"am auzit: {words!r}")
        step("voiceover și subtitrări", talk)
        engines(step)
        if getattr(sys, "frozen", False):
            step("actualizarea aplicației", lambda: updating(d))
    return bad


def engines(step) -> None:
    """Fiecare motor de animație: instalat ca din Help > Motion Engines, apoi un cadru adevărat."""
    import cv2
    import numpy as np

    from .. import motion as mo
    from ..motion import engine
    from .engines_dialog import ROWS, have, install

    half = '<div style="position:absolute;left:0;top:0;width:50%;height:100%;background:rgba(255,255,255,.5)"></div>'
    blocks = {"chrome": [("headline", {"text": "Test rapid"})], "effectcraft": [("ae_title_3d", {"word": "TEST"})],
              "hyperframes": [("hf_script", {"code": half})], "godot": [("gd_confetti", {})],
              "blender": [("bl_title_3d", {"word": "TEST"}), ("bl_script", {"code": "camera()\ntext('TEST', material=mat('emit', 'ink'))"})]}
    style = mo.resolve_style(next(iter(mo.styles_list())))

    def frame(b, params):
        mo.validate(b, params, 2.0, {})
        png = engine.still(b, params, style, 270, 480, 2.0, 1.0)
        a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)[..., 3]
        if a.shape != (480, 270) or not a.any() or a.min() == 255:
            raise RuntimeError(f"cadru greșit: {a.shape}, alfa {a.min()}-{a.max()}")

    for k, name, *_ in ROWS:
        def put(k=k):
            install(k, lambda s: None)
            if not have(k):
                raise RuntimeError("s-a instalat, dar nu e găsit")
        step(f"instalat {name}", put)
        for b, params in blocks[k]:
            step(f"{name}: {b}", lambda b=b, params=params: frame(b, params))


def updating(d: Path) -> None:
    """O copie a aplicației („versiunea veche”) se actualizează dintr-o arhivă, prin chiar pașii din aplicație."""
    import hashlib
    import shutil
    import subprocess
    import tarfile

    from . import update as u

    mac = sys.platform == "darwin"
    base = d / "Aplicații" / ("vedit.app" if mac else "vedit")
    shutil.copytree(u.root(), base, symlinks=True)
    mark = base / ("Contents/Resources" if mac else "_internal") / "vechi.txt"
    mark.write_text("vechi", encoding="utf-8")
    mine = u._side(base) / "al omului.txt"
    mine.write_text("x", encoding="utf-8")
    arch = d / u.ASSET
    if mac:
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(u.root()), str(arch)], check=True)
    elif sys.platform == "win32":
        shutil.make_archive(str(arch.with_suffix("")), "zip", u.root().parent, u.root().name)
    else:
        with tarfile.open(arch, "w:gz", compresslevel=1) as t:
            t.add(u.root(), "vedit")
    with open(arch, "rb") as f:
        rel = {"version": "9.9.9", "url": arch.as_uri(), "sha": hashlib.file_digest(f, "sha256").hexdigest()}
    app = u.prepare(rel, base)
    u.BUSY.clear()
    arch.unlink()
    old = subprocess.Popen([str(u._exe(base)), "--mcp"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=u._env())
    threading.Timer(4, old.kill).start()               # versiunea veche e încă pornită când începe schimbul
    threading.Thread(target=old.wait, daemon=True).start()
    r = subprocess.run([str(u._exe(app)), "--finish-update", str(old.pid), str(base)], env=u._env() | {"VEDIT_UPDATE_QUIET": "1"}, timeout=240, check=False)
    if r.returncode or mark.exists() or not mine.exists():
        raise RuntimeError(f"schimbul n-a mers: cod {r.returncode}, vechi {mark.exists()}, fișierul omului {mine.exists()}")
    subprocess.run([str(u._exe(base)), "--version"], env=u._env(), check=True, timeout=120)
    u.clean(base)
    if (u._side(base) / u.OLD).exists() or (u._side(base) / u.NEW).exists():
        raise RuntimeError("au rămas fișiere de la actualizare")
