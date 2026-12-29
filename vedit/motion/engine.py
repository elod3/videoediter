"""Randarea blocurilor de motion (HTML + GSAP) cadru cu cadru, în Chromium fără interfață, cu fundal transparent.

De ce așa: libass (graficele vechi) nu are blur animat, gradienți, măști, imagini, grafice sau easing real.
Un browser are tot, iar GSAP pe o cronologie OPRITĂ, mutată exact la fiecare cadru (`__seek(t)`), dă același
rezultat la fiecare randare. Cadrele ies PNG cu alfa și se suprapun în ffmpeg (render.py).

Siguranță: pagina e locală (file://), rețeaua e blocată (host-resolver-rules), profilul e temporar, iar
blocurile sunt șabloane din repo; agentul dă doar parametri (text, cifre, culori), niciodată HTML sau JS.
Comunicarea cu Chromium e prin --remote-debugging-pipe (fără porturi deschise).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .. import status
from .engines import EXTERNAL, ensure, kit

HERE = Path(__file__).parent
BLOCKS = HERE / "blocks"
RUNTIME = HERE / "runtime"
RUNTIME3D = HERE / "runtime3d"   # scenele ilustrate (ill_*): three.js 0.147 (MIT) + ill.js


def ill_model() -> Path:
    """Personajul scenelor ilustrate: manechinul + 43 de animații din Universal Animation Library (Quaternius, CC0)."""
    p = Path(os.environ.get("VEDIT_ILL_MODEL") or Path.home() / ".local/share/vedit/ill/UAL1_Standard.glb")
    if not p.is_file():
        raise MotionError(
            "lipsește personajul scenelor ilustrate: UAL1_Standard.glb (Universal Animation Library, Quaternius, CC0, "
            "quaternius.com) în ~/.local/share/vedit/ill/ sau calea în VEDIT_ILL_MODEL")
    return p



class MotionError(RuntimeError):
    pass


def chrome_bin(auto: bool = False) -> str:
    """Chromium-ul omului sau cel pus de vedit; cu auto=True îl și descarcă dacă nu e niciunul."""
    env = os.environ.get("VEDIT_CHROME") or kit("chrome")
    if env:
        return env
    for name in ("chromium", "chromium-browser", "google-chrome-stable", "google-chrome", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if os.path.exists(mac):
        return mac
    if auto:
        try:
            return ensure("chrome")
        except (RuntimeError, OSError) as e:
            raise MotionError(f"nu găsesc Chromium și nu l-am putut descărca: {e}") from e
    raise MotionError("nu găsesc Chromium/Chrome (setează VEDIT_CHROME sau `vedit-engines install chrome`)")


class _Pipe:
    """CDP peste --remote-debugging-pipe: mesaje JSON separate de \\0, pe fd 3 (noi -> Chrome) și 4 (Chrome -> noi)."""

    def __init__(self, width: int, height: int):
        self.prof = tempfile.mkdtemp(prefix="vedit_chrome_")
        r_ours, w_chrome = os.pipe()   # Chrome scrie pe fd 4 -> noi citim r_ours
        r_chrome, w_ours = os.pipe()   # noi scriem -> Chrome citește pe fd 3
        args = [chrome_bin(auto=True), "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={self.prof}",
                "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars",
                "--mute-audio", "--disable-extensions", "--disable-background-networking", "--disable-sync",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost", "--allow-file-access-from-files",
                "--force-device-scale-factor=1", "--font-render-hinting=none", f"--window-size={width},{height}",
                # fără ritmul de 60 Hz al ecranului: captura nu mai așteaptă vsync (~40 ms/cadru în loc de ~65)
                "--disable-gpu-vsync", "--disable-frame-rate-limit"]
        if os.environ.get("VEDIT_CHROME_NO_SANDBOX") == "1":  # doar în Docker (seccomp blochează namespace-urile);
            args.append("--no-sandbox")                      # pagina e oricum locală, fără rețea, doar șabloane
        args.append("about:blank")

        def fds():
            # prin fd temporare: dacă un capăt e deja 3 sau 4, dup2(x, x) nu face nimic și fd-ul rămâne CLOEXEC
            a, b = os.dup(r_chrome), os.dup(w_chrome)
            os.dup2(a, 3)
            os.dup2(b, 4)
            os.set_inheritable(3, True)
            os.set_inheritable(4, True)

        # close_fds=False: altfel subprocess închide fd 3/4 după preexec_fn. Restul fișierelor noastre nu trec
        # oricum în Chromium (în Python sunt ne-moștenibile implicit, PEP 446); doar dup2 face 3/4 moștenibile.
        # ce scrie Chromium la erori rămâne în profil: dacă se oprește, mesajul spune de ce
        self.log = os.path.join(self.prof, "chrome.log")
        with open(self.log, "wb") as err:
            if os.name == "nt":          # Windows n-are fd 3/4: Chromium primește direct cele două capete, ca numere
                import msvcrt

                ends = [msvcrt.get_osfhandle(r_chrome), msvcrt.get_osfhandle(w_chrome)]
                for h in ends:
                    os.set_handle_inheritable(h, True)
                args.insert(-1, "--remote-debugging-io-pipes={},{}".format(*ends))
                self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err,
                                             startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": ends}))
            else:
                self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=err, preexec_fn=fds, close_fds=False)
        os.close(r_chrome)
        os.close(w_chrome)
        self.r = os.fdopen(r_ours, "rb", buffering=0)
        self.w = os.fdopen(w_ours, "wb", buffering=0)
        self.buf = b""
        self.n = 0
        self.session = None

    def _died(self) -> str:
        try:
            with open(self.log, "rb") as f:
                tail = f.read()[-2000:].decode("utf-8", "replace")
        except OSError:
            tail = ""
        lines = [x for x in tail.splitlines() if "ERROR" in x or "FATAL" in x] or tail.splitlines()
        msg = "Chromium s-a oprit" + (f": {lines[-1].strip()[-300:]}" if lines else "")
        if "sandbox" in tail.lower():
            msg += (" (sandbox-ul lui Chromium nu poate porni aici: în Docker / CI setează "
                    "VEDIT_CHROME_NO_SANDBOX=1)")
        return msg

    def _read(self) -> dict:
        while b"\0" not in self.buf:
            chunk = self.r.read(1 << 20)
            if not chunk:
                raise MotionError(self._died())
            self.buf += chunk
        msg, self.buf = self.buf.split(b"\0", 1)
        return json.loads(msg)

    def call(self, method: str, params: dict | None = None, session: bool = True, timeout: float = 30) -> dict:
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if session and self.session:
            msg["sessionId"] = self.session
        self.w.write(json.dumps(msg).encode() + b"\0")
        t0 = time.monotonic()
        while True:
            m = self._read()
            if m.get("id") == self.n:
                if "error" in m:
                    raise MotionError(f"{method}: {m['error'].get('message')}")
                return m.get("result", {})
            if time.monotonic() - t0 > timeout:
                raise MotionError(f"{method}: fără răspuns de la Chromium")

    def open(self, url: str, width: int, height: int) -> None:
        if getattr(self, "target", None):  # același Chromium, alt bloc: tab-ul vechi se închide
            self.call("Target.closeTarget", {"targetId": self.target}, session=False)
        self.target = tid = self.call("Target.createTarget", {"url": "about:blank"}, session=False)["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": tid, "flatten": True},
                                 session=False)["sessionId"]
        self.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height,
                                                         "deviceScaleFactor": 1, "mobile": False})
        self.call("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
        self.call("Page.enable")
        self.call("Page.navigate", {"url": url})

    def eval(self, expr: str, timeout: float = 30):
        r = self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True},
                      timeout=timeout)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise MotionError("eroare în bloc: " + str(d.get("exception", {}).get("description") or d.get("text")))
        return r.get("result", {}).get("value")

    def shot(self) -> bytes:
        r = self.call("Page.captureScreenshot", {"format": "png", "fromSurface": True,
                                                 "optimizeForSpeed": True}, timeout=60)
        return _rgba(base64.b64decode(r["data"]))

    def close(self) -> None:
        try:
            self.call("Browser.close", session=False, timeout=5)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.prof, ignore_errors=True)


def page_for(block: str, params: dict, style: dict, width: int, height: int, duration: float,
             images: dict[str, str]) -> Path:
    """Pagina HTML a unui bloc, cu parametrii și stilul injectate ca JSON (nu ca HTML)."""
    src = BLOCKS / f"{block}.html"
    if not src.exists():
        raise MotionError(f"bloc necunoscut: {block}")
    d = Path(tempfile.mkdtemp(prefix="vedit_motion_"))
    data = {"params": params, "style": style, "width": width, "height": height, "duration": duration,
            "images": {k: Path(v).name for k, v in images.items()}}
    for k, v in images.items():  # imaginile din proiect, copiate lângă pagină (pagina nu vede altceva)
        shutil.copy(v, d / Path(v).name)
    for f in RUNTIME.iterdir():
        if f.is_file():
            shutil.copy(f, d / f.name)
    fonts = HERE.parent / "fonts"
    (d / "fonts").mkdir()
    for f in list(fonts.glob("*.ttf")) + list((HERE / "fonts").glob("*.ttf")) + list((HERE / "fonts").glob("*.woff2")):
        shutil.copy(f, d / "fonts" / f.name)
    extra = ""
    if block.startswith("ill_"):  # scenă 3D: three.js + încărcătorul glTF + ill.js + personajul
        for f in RUNTIME3D.iterdir():
            if f.is_file():
                shutil.copy(f, d / f.name)
        shutil.copy(ill_model(), d / "ual.glb")
        extra = "".join(f'<script src="{n}"></script>' for n in
                        ("three.min.js", "GLTFLoader.js", "SkeletonUtils.js", "ill.js"))
    frag = src.read_text(encoding="utf-8")  # blocul: <style> + <script>function build(V){...}</script>
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    libs = "".join(f'<script src="{n}"></script>' for n in
                   ("gsap.min.js", "SplitText.min.js", "ScrambleTextPlugin.min.js", "DrawSVGPlugin.min.js",
                    "CustomEase.min.js", "icons.js", "maps.js")) + extra
    html = ('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="base.css"></head><body>'
            f'<div id="stage"></div><script id="vedit-data" type="application/json">{payload}</script>{libs}'
            f'{frag}<script src="vedit.js"></script></body></html>')
    (d / "index.html").write_text(html, encoding="utf-8")
    return d


def _rgba(png: bytes) -> bytes:
    """Chromium scrie PNG RGB (fără alfa) când cadrul e complet opac (scenă pe tot ecranul). Un șir de cadre care
    trece din RGB în RGBA schimbă formatul la mijlocul fluxului, iar ffmpeg se blochează în graful complex.
    Toate cadrele ies deci RGBA (tipul de culoare 6 din antetul IHDR)."""
    if len(png) > 25 and png[25] == 6:
        return png
    try:
        import cv2
        import numpy as np
    except ImportError:                       # fără opencv: cadrul rămâne cum l-a dat Chromium
        return png
    im = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] == 3:
        im = cv2.cvtColor(im, cv2.COLOR_BGR2BGRA)
    return cv2.imencode(".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()


FRAMES_VERSION = "rgba1"   # schimbă-l când se schimbă felul în care se scriu cadrele: cache-ul vechi se reface


def cache_key(block: str, params: dict, style: dict, width: int, height: int, fps: float, duration: float,
              images: dict[str, str]) -> str:
    h = hashlib.sha1()
    h.update(json.dumps([FRAMES_VERSION, block, params, style, width, height, round(fps, 3), round(duration, 3)],
                        sort_keys=True, ensure_ascii=False).encode())
    for k in sorted(images):
        h.update(k.encode() + str(os.path.getmtime(images[k])).encode())
    if block.startswith("ae_"):  # rețetele EffectCraft: rețeta, biblioteca și versiunea lui EffectCraft
        from . import effectcraft as ec

        files = [ec.AE / "_lib.jsx", ec.AE / f"{block[3:]}.jsx"]
        h.update(ec.cli().encode() if ec.available() else b"-")
    elif block.startswith("bl_"):  # Blender: driverul, biblioteca, rețeta și versiunea lui Blender
        from . import blender as bl

        files = bl.cache_files(block)
        h.update(bl.cache_salt())
    elif block.startswith(("gd_", "hf_")):  # Godot, Hyperframes: versiunea fixată, biblioteca, proiectul de pe disc
        from . import external

        files = []
        h.update(external.cache_extra(block, params))
    else:
        files = [BLOCKS / f"{block}.html", *RUNTIME.iterdir()]
        if block.startswith("ill_"):
            files += [*RUNTIME3D.iterdir()]
            h.update(str(ill_model().stat().st_size).encode())
    for f in sorted(files):
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _wait_ready(cdp: _Pipe, block: str) -> None:
    t0 = time.monotonic()
    while not cdp.eval("!!(window.__vedit && window.__vedit.ready)"):
        if time.monotonic() - t0 > 20:
            err = cdp.eval("window.__vedit_error || ''")
            raise MotionError(f"blocul {block} nu s-a încărcat {err}")
        time.sleep(0.02)


def workers() -> int:
    """Câte procese Chromium randează în paralel. Captura e limitată de latența lui Chromium, nu de procesor,
    deci câteva procese umplu bine mașina; VEDIT_MOTION_WORKERS îl fixează (1 = ca înainte, secvențial)."""
    env = os.environ.get("VEDIT_MOTION_WORKERS")
    if env:
        return max(1, int(env))
    return max(1, min(6, (os.cpu_count() or 2) // 2))


def render_many(jobs: list[dict]) -> list[Path]:
    """Randează mai multe blocuri deodată: fiecare job = argumentele lui render_frames (block, params, style,
    width, height, fps, duration, out_dir, images). Blocurile lungi se împart în bucăți de cadre (seek-ul e fără
    stare, deci o bucată poate porni de oriunde), iar bucățile se împart între câteva procese Chromium, fiecare
    refolosit pentru mai multe blocuri. Cache: un out_dir cu .done nu se mai randează."""
    import queue
    import threading

    ext = [j for j in jobs if j["block"].startswith(EXTERNAL)]
    if ext:  # EffectCraft (effectcraft-cli), Blender, Godot, Hyperframes; restul de Chromium
        from . import blender, effectcraft, external

        effectcraft.render_jobs([j for j in ext if j["block"].startswith("ae_")])
        blender.render_jobs([j for j in ext if j["block"].startswith("bl_")])
        for j in ext:   # pe rând: fiecare umple deja placa video sau procesorul
            if j["block"].startswith(("gd_", "hf_")):
                external.render_job(j)
        outs_all = [Path(j["out_dir"]) for j in jobs]
        jobs = [j for j in jobs if not j["block"].startswith(EXTERNAL)]
        if not jobs:
            return outs_all
        render_many(jobs)
        return outs_all
    outs = [Path(j["out_dir"]) for j in jobs]
    todo, seen = [], set()
    for j, out in zip(jobs, outs):
        if (out / ".done").exists() or out in seen:  # aceeași cheie de două ori (ex. aceeași frază): o dată
            continue
        seen.add(out)
        n = max(1, int(round(j["duration"] * j["fps"])))
        todo.append({**j, "out_dir": out, "n": n, "images": j.get("images") or {}})
    if not todo:
        return outs
    k = workers()
    total = sum(t["n"] for t in todo)
    size = max(15, -(-total // k))  # bucăți egale între procese, dar nu sub ~0,5 s (pagina se încarcă o dată pe bucată)
    tasks: queue.Queue = queue.Queue()
    try:
        for t in todo:
            t["tmp"] = t["out_dir"].with_name(t["out_dir"].name + ".part")
            shutil.rmtree(t["tmp"], ignore_errors=True)
            t["tmp"].mkdir(parents=True)
            t["page"] = page_for(t["block"], t["params"], t["style"], t["width"], t["height"], t["duration"],
                                 t["images"])
            for i0 in range(0, t["n"], size):
                tasks.put((t, i0, min(i0 + size, t["n"])))
        errors: list[BaseException] = []

        def work():
            cdp, page = None, None
            try:
                while not errors:
                    try:
                        t, i0, i1 = tasks.get_nowait()
                    except queue.Empty:
                        return
                    if cdp is None:
                        cdp = _Pipe(t["width"], t["height"])
                    if page is not t["page"]:
                        cdp.open((t["page"] / "index.html").as_uri(), t["width"], t["height"])
                        _wait_ready(cdp, t["block"])
                        page = t["page"]
                    nb = int(t["params"].get("_blur") or 0)
                    for i in range(i0, i1):
                        if nb > 1:
                            png = _blurred(cdp, i, t["fps"], nb)
                        else:
                            cdp.eval(f"window.__vedit.seek({i / t['fps']:.6f})")
                            png = cdp.shot()
                        (t["tmp"] / f"{i:05d}.png").write_bytes(png)
            except BaseException as e:  # noqa: BLE001 - se ridică în firul principal
                errors.append(e)
            finally:
                if cdp is not None:
                    cdp.close()

        threads = [threading.Thread(target=work, daemon=True) for _ in range(min(k, tasks.qsize()))]
        for th in threads:
            th.start()
        while any(th.is_alive() for th in threads):  # cadrele gata, pentru indicatorul din notch (tahoe)
            status.update(phase="motion", done=sum(len(os.listdir(t["tmp"])) for t in todo), total=total)
            threads[0].join(1.0) if threads[0].is_alive() else time.sleep(1.0)
        for th in threads:
            th.join()
        if errors:
            raise errors[0]
        for t in todo:
            out = t["out_dir"]
            shutil.rmtree(out, ignore_errors=True)
            t["tmp"].rename(out)
            (out / ".done").write_text(str(t["n"]))
    finally:
        for t in todo:
            if "page" in t:
                shutil.rmtree(t["page"], ignore_errors=True)
            if "tmp" in t:
                shutil.rmtree(t["tmp"], ignore_errors=True)
    return outs


SHUTTER = 0.5   # obturator de 180° (jumătate de cadru), centrat pe cadru: implicitul din After Effects și din film


def _blurred(cdp: _Pipe, i: int, fps: float, samples: int) -> bytes:
    """Motion blur adevărat: media a `samples` momente din obturator (ca `openfilm render --blur` și After Effects).
    Pe alfa premultiplicat: altfel marginile textului alb pe transparent ies cu un halou închis."""
    import cv2
    import numpy as np

    acc = None
    for j in range(samples):
        t = (i + ((j + 0.5) / samples - 0.5) * SHUTTER) / fps
        cdp.eval(f"window.__vedit.seek({max(t, 0.0):.6f})")
        im = cv2.imdecode(np.frombuffer(_rgba(cdp.shot()), np.uint8), cv2.IMREAD_UNCHANGED).astype(np.float32)
        im[..., :3] *= im[..., 3:4] / 255.0
        acc = im if acc is None else acc + im
    acc /= samples
    a = acc[..., 3:4]
    acc[..., :3] = np.where(a > 0.5, acc[..., :3] * 255.0 / np.maximum(a, 1e-6), 0)
    out = np.clip(acc + 0.5, 0, 255).astype(np.uint8)
    return cv2.imencode(".png", out, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()


def render_frames(block: str, params: dict, style: dict, width: int, height: int, fps: float, duration: float,
                  out_dir: Path, images: dict[str, str] | None = None) -> Path:
    """Scrie out_dir/00000.png ... (alfa). Cache: dacă out_dir/.done există, nu mai randează."""
    return render_many([dict(block=block, params=params, style=style, width=width, height=height, fps=fps,
                             duration=duration, out_dir=out_dir, images=images)])[0]


def still(block: str, params: dict, style: dict, width: int, height: int, duration: float, at: float,
          images: dict[str, str] | None = None) -> bytes:
    """Un singur cadru PNG (pentru previzualizare rapidă / ochii agentului)."""
    if block.startswith("ae_"):
        from . import effectcraft

        return effectcraft.still(block, params, style, width, height, duration, at, images)
    if block.startswith("bl_"):
        from . import blender

        return blender.still(block, params, style, width, height, duration, at, images)
    if block.startswith(("gd_", "hf_")):
        from . import external

        return external.still(block, params, style, width, height, duration, at, images)
    page = page_for(block, params, style, width, height, duration, images or {})
    cdp = _Pipe(width, height)
    try:
        cdp.open((page / "index.html").as_uri(), width, height)
        _wait_ready(cdp, block)
        cdp.eval(f"window.__vedit.seek({at:.6f})")
        return cdp.shot()
    finally:
        cdp.close()
        shutil.rmtree(page, ignore_errors=True)


# textul pe care omul nu-l poate citi întreg: tăiat de marginea cadrului sau de caseta lui (overflow hidden / clip).
# Ideea și regula (o problemă abia când apare în cel puțin două cadre: o dată poate fi text care intră) vin din
# `openfilm look` (github.com/openfilm/openfilm, MIT); codul e scris pentru paginile vedit.
_CUT_TEXT = r"""(() => {
  const W = innerWidth, H = innerHeight, out = [];
  const shows = (el) => { for (let e = el; e; e = e.parentElement) { const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none' || Number(cs.opacity) < 0.05) return false; } return true; };
  const partly = (r, b) => { const inside = Math.max(0, Math.min(r.right, b.right) - Math.max(r.left, b.left)) *
      Math.max(0, Math.min(r.bottom, b.bottom) - Math.max(r.top, b.top));
    return inside > 0 && (r.left < b.left - 2 || r.right > b.right + 2 || r.top < b.top - 2 || r.bottom > b.bottom + 2); };
  const walk = document.createTreeWalker(document.getElementById('stage') || document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let n = walk.nextNode(); n && out.length < 30; n = walk.nextNode()) {
    const el = n.parentElement;
    if (!el || seen.has(el) || !n.textContent.trim()) continue;
    seen.add(el);
    const rg = document.createRange(); rg.selectNodeContents(n);
    const r = rg.getBoundingClientRect();
    if (!(r.width > 1 && r.height > 1) || !shows(el)) continue;
    const text = n.textContent.trim().slice(0, 40);
    if (partly(r, { left: 0, top: 0, right: W, bottom: H })) { out.push(['edge', text]); continue; }
    for (let a = el.parentElement; a && a.id !== 'stage' && a !== document.body; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (!/hidden|clip/.test(cs.overflowX + cs.overflowY)) continue;
      if (partly(r, a.getBoundingClientRect())) out.push(['box', text]);
      break;
    }
  }
  const fonts = [...(document.fonts || [])].filter((f) => f.status === 'error').map((f) => f.family);
  return JSON.stringify({ cut: out, fonts: [...new Set(fonts)], error: window.__vedit_error || '' });
})()"""


def inspect(block: str, params: dict, style: dict, width: int, height: int, duration: float,
            images: dict[str, str] | None = None, samples: int = 8) -> dict:
    """Problemele unui bloc pe care o captură nu le spune: text tăiat (în ≥ 2 din `samples` momente), fonturi care
    nu s-au încărcat, eroare în pagină. {"cut": [(motiv, text, [t...])], "fonts": [...], "error": str}."""
    if block.startswith(EXTERNAL):
        return {"cut": [], "fonts": [], "error": ""}
    page = page_for(block, params, style, width, height, duration, images or {})
    cdp = _Pipe(width, height)
    cut: dict[tuple[str, str], list[float]] = {}
    fonts: set[str] = set()
    error = ""
    try:
        cdp.open((page / "index.html").as_uri(), width, height)
        try:
            _wait_ready(cdp, block)
        except MotionError as e:
            return {"cut": [], "fonts": [], "error": str(e)}
        # momentele de după intrare și dinaintea ieșirii: acolo textul trebuie să fie întreg
        times = [round(duration * (0.15 + 0.7 * i / max(samples - 1, 1)), 3) for i in range(samples)]
        for t in times:
            cdp.eval(f"window.__vedit.seek({t:.6f})")
            r = json.loads(cdp.eval(_CUT_TEXT))
            for why, text in r["cut"]:
                ts = cut.setdefault((why, text), [])
                if t not in ts:
                    ts.append(t)
            fonts.update(r["fonts"])
            error = error or r["error"]
    finally:
        cdp.close()
        shutil.rmtree(page, ignore_errors=True)
    return {"cut": [(w, t, ts) for (w, t), ts in cut.items() if len(ts) >= 2], "fonts": sorted(fonts), "error": error}
