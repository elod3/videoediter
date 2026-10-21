"""Decuparea persoanei din cadru (fără green screen): o mască de portret per cadru.

Două motoare:
- RVM (Robust Video Matting, MobileNetV3 implicit / ResNet50, ONNX prin onnxruntime): recurent, ține minte cadrele anterioare, deci marginile
  nu pâlpâie și se descurcă pe fundal aglomerat (sală, birou plin). Implicit când există onnxruntime.
- MODNet (ONNX prin OpenCV DNN): un cadru odată; rezerva când lipsește onnxruntime.

Masca se calculează doar pe bucățile de sursă folosite de montaj (matte_spans, bucăți de 10 s ținute în cache) și se
salvează ca video în tonuri de gri aliniat cu sursa (`cache/<asset>.matte-*.mp4`); randarea o scalează și o aplică
(fundal blurat, colorat sau înlocuit).

Env:
  VEDIT_MATTE       auto (RVM dacă se poate, altfel MODNet) | rvm | modnet
  VEDIT_RVM_MODEL   cale / URL către modelul RVM sau „resnet50” (implicit rvm_mobilenetv3_fp32 de pe GitHub, ~15 MB)
  VEDIT_SEG_MODEL   cale sau URL către modelul MODNet (implicit de pe Hugging Face, ~25 MB); setat => MODNet
  VEDIT_MATTE_SIZE  latura mare a măștii RVM în px (implicit 1920, niciodată peste sursă)
  VEDIT_MATTE_FPS   cadre/s ale măștii RVM (implicit 30)
"""
from __future__ import annotations

import os
import subprocess
import urllib.request
from pathlib import Path

import numpy as np

from .ff import FFError, ffmpeg_bin

MODEL_URL = "https://huggingface.co/Xenova/modnet/resolve/main/onnx/model.onnx"
# implicit varianta MobileNetV3 (~15 MB): de ~3 ori mai rapidă decât ResNet50, cu aceleași margini pe păr (diferență
# medie 0,2% din pixeli pe interviul de test). ResNet50 rămâne pentru o singură poză (thumbnail) și la cerere.
RVM_URL = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
RVM_BEST_URL = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_resnet50_fp32.onnx"
CHUNK = 10.0     # masca unui video se calculează pe bucăți de atâtea secunde din sursă, doar unde e nevoie
PREROLL = 1.0    # secunde de dinaintea bucății, doar ca starea recurentă să fie deja „caldă” la începutul ei
# RVM la rezoluția sursei și la cadența montajului: la 720 px / 15 cadre/s marginea se înmuia la mărire și masca
# rămânea în urma mâinilor (fundalul vechi se vedea ca o dungă pe umeri și lângă degete). Rețeaua vede tot ~512 px;
# doar rafinarea marginilor lucrează la rezoluția întreagă: 1080p costă ~0,13 s pe cadru, față de 0,07 s la 720.
RVM_SIZE = int(os.environ.get("VEDIT_MATTE_SIZE", "1920"))
RVM_FPS = float(os.environ.get("VEDIT_MATTE_FPS", "30"))


def _fetch(src: str, name: str, env: str) -> Path:
    if not src.startswith(("http://", "https://")):
        return Path(src)
    from .project import home

    dst = home() / ".models" / name
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".part")
        try:
            urllib.request.urlretrieve(src, tmp)
        except OSError as e:
            raise RuntimeError(f"nu pot descărca modelul de decupare ({e}); setează {env}") from e
        tmp.replace(dst)
    return dst


def model_path() -> Path:
    return _fetch(os.environ.get("VEDIT_SEG_MODEL", MODEL_URL), "modnet.onnx", "VEDIT_SEG_MODEL")


def backend() -> str:
    """rvm sau modnet. Un VEDIT_SEG_MODEL setat explicit alege MODNet (compatibil cu instalările vechi)."""
    want = os.environ.get("VEDIT_MATTE", "auto").lower()
    if want == "modnet" or (want == "auto" and os.environ.get("VEDIT_SEG_MODEL")):
        return "modnet"
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        if want == "rvm":
            raise RuntimeError("VEDIT_MATTE=rvm cere onnxruntime: pip install onnxruntime") from None
        return "modnet"
    return "rvm"


def rvm_model(best: bool = False) -> tuple[str, str]:
    """(sursa, numele local) modelului RVM: VEDIT_RVM_MODEL (cale / URL / „resnet50”), altfel MobileNetV3."""
    env = os.environ.get("VEDIT_RVM_MODEL", "")
    if best or env.lower() == "resnet50":
        return RVM_BEST_URL, "rvm_resnet50.onnx"
    if env:
        return env, Path(env.split("?")[0]).name or "rvm_custom.onnx"
    return RVM_URL, "rvm_mobilenetv3.onnx"


class _RVM:
    """RVM cu starea recurentă: se cheamă cadru după cadru, în ordine."""

    def __init__(self, best: bool = False):
        import onnxruntime as ort

        src, name = rvm_model(best)
        path = _fetch(src, name, "VEDIT_RVM_MODEL")
        self.name = name
        prov = [p for p in ("CoreMLExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider")
                if p in ort.get_available_providers()]
        so = ort.SessionOptions()
        so.log_severity_level = 3   # CoreML anunță câte noduri preia: zgomot în logul jobului
        self.s = ort.InferenceSession(str(path), sess_options=so, providers=prov)
        self.reset()

    def reset(self):
        self.rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4

    def __call__(self, bgr: np.ndarray) -> np.ndarray:
        h, w = bgr.shape[:2]
        x = bgr[..., ::-1].astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        dr = np.array([min(1.0, 512 / max(w, h))], np.float32)   # rețeaua „vede” ~512 px, masca iese la rezoluția intrării
        _fgr, pha, *self.rec = self.s.run(None, {"src": x, "r1i": self.rec[0], "r2i": self.rec[1],
                                                  "r3i": self.rec[2], "r4i": self.rec[3], "downsample_ratio": dr})
        return pha[0, 0]


def _net():
    try:
        import cv2
    except ImportError as e:
        raise RuntimeError("decuparea cere OpenCV: pip install 'vedit[reframe]'") from e
    return cv2, cv2.dnn.readNetFromONNX(str(model_path()))


class _Matter:
    """Masca unui șir de cadre consecutive: RVM (recurent), RVM ∪ MODNet (keep=subject) sau doar MODNet.
    reset() la fiecare șir nou (bucată de video): starea și netezirea în timp pornesc de la zero."""

    def __init__(self, width: int, height: int, keep: str, fps: float, size: int):
        self.rvm = _RVM() if backend() == "rvm" else None
        self.both = self.rvm is not None and keep == "subject"
        if self.rvm is None or self.both:
            self.cv2, self.net = _net()
        if self.rvm is not None:  # RVM: rezoluția sursei (marginile părului) și cadența montajului (e recurent)
            fps, size = max(fps, RVM_FPS), min(max(size, RVM_SIZE), max(width, height))
            s = size / max(width, height)
            self.mw, self.mh = max(32, int(width * s) // 2 * 2), max(32, int(height * s) // 2 * 2)
        else:
            s = size / max(width, height)
            self.mw, self.mh = max(32, int(width * s) // 32 * 32), max(32, int(height * s) // 32 * 32)
        # MODNet pe lângă RVM: la 512 px pe latura mare (rezoluția la care a fost antrenat), de 2x mai ieftin
        k = min(1.0, 512 / max(self.mw, self.mh))
        self.nw, self.nh = max(32, int(self.mw * k) // 32 * 32), max(32, int(self.mh * k) // 32 * 32)
        self.fps = fps
        self.tag = f"{self.rvm.name if self.rvm else 'modnet'}-{keep}-{self.mw}x{self.mh}@{fps:g}"
        self.reset()

    def reset(self):
        self.prev = self.mo = None
        self.k = 0
        if self.rvm is not None:
            self.rvm.reset()

    def __call__(self, img: np.ndarray) -> np.ndarray:
        cv2 = getattr(self, "cv2", None)
        if self.rvm is not None:
            if self.prev is None:  # starea recurentă „se încălzește” pe primul cadru: prima mască e deja stabilă
                for _ in range(3):
                    self.rvm(img)
            m = self.rvm(img)
            if self.both:  # MODNet ține și obiectele legate de om (scaunul); RVM dă marginile și stabilitatea
                # obiectele se mișcă încet: MODNet la fiecare al doilea cadru (cât netezirea în timp), RVM la fiecare
                if self.mo is None or self.k % 2 == 0:
                    self.net.setInput(cv2.dnn.blobFromImage(img, 1 / 127.5, (self.nw, self.nh),
                                                            (127.5, 127.5, 127.5), swapRB=True))
                    mo = cv2.resize(self.net.forward()[0, 0], (self.mw, self.mh))
                    self.mo = mo if self.prev is None else 0.65 * mo + 0.35 * self.prev
                m = np.maximum(m, self.mo)
            self.k += 1
            self.prev = m
        else:
            self.net.setInput(cv2.dnn.blobFromImage(img, 1 / 127.5, (self.mw, self.mh), (127.5, 127.5, 127.5),
                                                    swapRB=True))
            m = self.net.forward()[0, 0]
            self.prev = m if self.prev is None else 0.65 * m + 0.35 * self.prev  # marginile nu pâlpâie
        return (np.clip(self.prev, 0, 1) * 255).astype(np.uint8)


def _encoder(path: str, mw: int, mh: int, fps: float, extra: list[str] | None = None) -> subprocess.Popen:
    # aceiași parametri peste tot: bucățile se lipesc apoi cu concat fără re-encodare
    return subprocess.Popen([ffmpeg_bin(), "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                             "-s", f"{mw}x{mh}", "-r", f"{fps:g}", "-i", "-", *(extra or []), "-c:v", "libx264",
                             "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)


def _decoder(src: str, mw: int, mh: int, fps: float, ss: float = 0.0, t: float | None = None) -> subprocess.Popen:
    cut = (["-ss", f"{ss:.3f}"] if ss > 0 else []) + (["-t", f"{t:.3f}"] if t else [])
    return subprocess.Popen([ffmpeg_bin(), "-v", "error", "-nostdin", *cut, "-i", src, "-vf",
                             f"fps={fps:g},scale={mw}:{mh}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                            stdout=subprocess.PIPE)


def _finish(enc: subprocess.Popen, dec: subprocess.Popen | None, tmp: str, out: str, ok: bool) -> None:
    enc.stdin.close()
    if dec is not None:
        dec.stdout.close()
        dec.wait()
    enc.wait()
    if enc.returncode != 0 or not ok:
        Path(tmp).unlink(missing_ok=True)
        raise FFError("nu am putut calcula masca (clip fără cadre?)")
    os.replace(tmp, out)


def matte_video(src: str, out: str, width: int, height: int, fps: float = 10.0, size: int = 448,
                until: float | None = None, still: float = 0.0, keep: str = "subject") -> str:
    """Scrie masca de portret a lui `src` ca video gri (alb = persoana), la `fps` cadre/s, de la început.
    until: doar primele `until` secunde. still>0: sursa e o poză (clip fix): o singură mască, repetată `still`
    secunde. keep (doar cu RVM): „person” = doar omul (curat pe fundal aglomerat); „subject” = omul plus ce ține
    de el (scaunul, masa, obiectul din mână): RVM ∪ MODNet. Pentru video lung: matte_spans (doar unde e nevoie)."""
    mt = _Matter(width, height, keep, fps, size)
    dec = _decoder(src, mt.mw, mt.mh, mt.fps, t=0.05 if still else until)
    tmp = str(Path(out).with_name("." + Path(out).name))
    # poză: un singur cadru de mască, repetat (tpad) cât durează clipul fix
    enc = _encoder(tmp, mt.mw, mt.mh, mt.fps, ["-vf", f"tpad=stop_mode=clone:stop_duration={still:g}"] if still else [])
    n, got = mt.mw * mt.mh * 3, False
    try:
        while True:
            buf = dec.stdout.read(n)
            if len(buf) < n:
                break
            enc.stdin.write(mt(np.frombuffer(buf, np.uint8).reshape(mt.mh, mt.mw, 3)).tobytes())
            got = True
    finally:
        _finish(enc, dec, tmp, out, got)
    return out


def matte_spans(src: str, out: str, width: int, height: int, duration: float, spans: list[tuple[float, float]],
                keep: str = "subject", fps: float = 10.0, size: int = 448) -> bool:
    """Masca lui `src` doar pe intervalele `spans` (secunde din sursă), aliniată în timp cu sursa: bucăți de CHUNK
    secunde, ținute în `<out>.chunks/` și lipite (concat, fără re-encodare) în `out`; unde nu e nevoie de mască,
    cadrele sunt negre. Un interviu de 20 de minute din care reel-ul ia 30 s cere ~4 bucăți, nu 20 de minute.
    Bucățile deja calculate se refolosesc; întoarce True dacă `out` s-a schimbat."""
    import json
    import shutil

    mt = _Matter(width, height, keep, fps, size)
    cdir = Path(out).with_name(Path(out).name + ".chunks")
    meta = cdir / "params.json"
    if cdir.exists() and (not meta.exists() or json.loads(meta.read_text()).get("tag") != mt.tag):
        shutil.rmtree(cdir)                          # alt model / rezoluție: bucățile vechi nu se potrivesc
    cdir.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"tag": mt.tag}))
    # durata asset-ului poate veni din pista audio (câțiva ms peste ultimul cadru): fără bucăți mai scurte de un cadru
    last = max(0, int((duration - 1.0 / mt.fps) // CHUNK))
    need = sorted({i for a, b in spans if b > a
                   for i in range(int(max(a, 0) // CHUNK), min(last, int((min(b, duration) - 1e-3) // CHUNK)) + 1)})
    chunk = lambda i: cdir / f"c{i:05d}.mp4"  # noqa: E731
    missing = [i for i in need if not chunk(i).exists()]
    n = mt.mw * mt.mh * 3
    for i in missing:
        a, b = i * CHUNK, min((i + 1) * CHUNK, duration)
        pre = min(PREROLL, a)
        frames = max(1, int(round((b - a) * mt.fps)))
        skip = int(round(pre * mt.fps))
        dec = _decoder(src, mt.mw, mt.mh, mt.fps, ss=a - pre, t=b - a + pre)
        tmp = str(chunk(i).with_name("." + chunk(i).name))
        enc = _encoder(tmp, mt.mw, mt.mh, mt.fps)
        mt.reset()
        k, last_m = 0, None
        try:
            while k < skip + frames:
                buf = dec.stdout.read(n)
                if len(buf) < n:
                    break
                m = mt(np.frombuffer(buf, np.uint8).reshape(mt.mh, mt.mw, 3))
                if k >= skip:
                    enc.stdin.write(m.tobytes())
                last_m = m
                k += 1
            k = max(k, skip)
            while last_m is not None and k < skip + frames:  # final de fișier: ultima mască, repetată
                enc.stdin.write(last_m.tobytes())
                k += 1
        finally:
            _finish(enc, dec, tmp, str(chunk(i)), last_m is not None)
    have = sorted(int(f.stem[1:]) for f in cdir.glob("c*.mp4"))
    listing = cdir / "list.txt"
    want = "".join(f"file '{(chunk(i) if i in have else cdir / 'black.mp4').name}'\n"
                   for i in range(0, (have[-1] + 1) if have else 0))
    if not missing and Path(out).exists() and listing.exists() and listing.read_text() == want:
        return False
    if any(i not in have for i in range(have[-1] + 1 if have else 0)) and not (cdir / "black.mp4").exists():
        tmp = str(cdir / ".black.mp4")
        enc = _encoder(tmp, mt.mw, mt.mh, mt.fps)
        zero = bytes(mt.mw * mt.mh)
        for _ in range(int(round(CHUNK * mt.fps))):
            enc.stdin.write(zero)
        _finish(enc, None, tmp, str(cdir / "black.mp4"), True)
    listing.write_text(want)
    tmp = str(Path(out).with_name("." + Path(out).name))
    from .ff import run

    run(["-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-f", "mp4", tmp], timeout=300)
    os.replace(tmp, out)
    return True


def matte_image(bgr: np.ndarray, size: int = 512) -> np.ndarray:
    """Masca persoanei (0..1, float32) pentru o singură imagine BGR, la rezoluția ei."""
    if backend() == "rvm":
        import cv2

        h, w = bgr.shape[:2]
        k = min(1.0, 1024 / max(w, h))
        img = cv2.resize(bgr, (max(2, int(w * k)), max(2, int(h * k)))) if k < 1 else bgr
        rvm = _RVM(best=True)   # o singură poză: modelul mare, costul nu contează
        for _ in range(3):  # aceeași poză de câteva ori: starea recurentă se stabilizează
            m = rvm(np.ascontiguousarray(img))
        return cv2.resize(m, (w, h)).clip(0, 1).astype(np.float32)
    cv2, net = _net()
    h, w = bgr.shape[:2]
    s = size / max(w, h)
    mw, mh = max(32, int(w * s) // 32 * 32), max(32, int(h * s) // 32 * 32)
    net.setInput(cv2.dnn.blobFromImage(bgr, 1 / 127.5, (mw, mh), (127.5, 127.5, 127.5), swapRB=True))
    return cv2.resize(net.forward()[0, 0], (w, h)).clip(0, 1).astype(np.float32)


def sticker_background(bgr: np.ndarray) -> np.ndarray:
    import cv2

    h, w = bgr.shape[:2]
    return (cv2.GaussianBlur(bgr, (0, 0), max(w, h) * 0.02) * 0.5).astype(np.uint8)


def sticker_thumbnail(bgr: np.ndarray, background: np.ndarray | None = None, outline: float = 0.012) -> np.ndarray:
    """Stil thumbnail YouTube: fundal încețoșat și întunecat (poate avea deja titlul pe el, ca textul să stea
    în spatele persoanei), persoana decupată cu contur alb în jur."""
    import cv2

    h, w = bgr.shape[:2]
    m = matte_image(bgr)
    bg = (background if background is not None else sticker_background(bgr)).astype(np.float32)
    k = max(3, int(min(w, h) * outline) | 1)
    ring = cv2.dilate((m > 0.5).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    ring = cv2.GaussianBlur(ring.astype(np.float32), (0, 0), 1.2)[..., None]
    out = bg * (1 - ring) + 255 * ring                      # conturul alb
    mm = m[..., None]
    out = out * (1 - mm) + bgr * mm                         # persoana deasupra
    return out.clip(0, 255).astype(np.uint8)
