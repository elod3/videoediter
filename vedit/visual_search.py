"""Căutare în filmările proiectului după ce SE VEDE (nu după ce se spune): „mașina roșie”, „mâini care toarnă
beton”, „logo pe perete”. CLIP ViT-B/32 cuantizat, prin onnxruntime, local (fără torch, fără rețea după prima
descărcare).

Fiecare asset video se eșantionează o dată (un cadru la `every` secunde), iar vectorii cadrelor se țin în
cache-ul proiectului; o căutare înseamnă doar un vector de text și un produs scalar. CLIP înțelege engleză:
agentul traduce cererea clientului înainte (o descriere scurtă, concretă: obiect, culoare, acțiune).

  VEDIT_CLIP_DIR   director local cu vision.onnx, text.onnx, tokenizer.json (altfel se descarcă o dată, ~155 MB,
                   în VEDIT_HOME/.models/clip, cu sha256 verificat)
"""
from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path

import numpy as np

REPO = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/d15189d7028b43f1d3e65039190477f6af591c2a"
FILES = {  # nume local: (cale în repo, sha256)
    "vision.onnx": ("onnx/vision_model_quantized.onnx",
                    "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299"),
    "text.onnx": ("onnx/text_model_quantized.onnx",
                  "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a"),
    "tokenizer.json": ("tokenizer.json", "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd"),
}
SIZE = 224
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
INDEX_VERSION = 1   # schimbă-l când se schimbă felul în care se fac vectorii: indexurile vechi se refac


class SearchError(RuntimeError):
    pass


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def model_dir() -> Path:
    env = os.environ.get("VEDIT_CLIP_DIR")
    if env:
        d = Path(env)
        missing = [n for n in FILES if not (d / n).exists()]
        if missing:
            raise SearchError(f"VEDIT_CLIP_DIR={d}: lipsesc {', '.join(missing)}")
        return d
    from .project import home

    d = home() / ".models" / "clip"
    d.mkdir(parents=True, exist_ok=True)
    for name, (rel, sha) in FILES.items():
        dst = d / name
        if dst.exists():
            continue
        tmp = dst.with_suffix(".part")
        try:
            urllib.request.urlretrieve(f"{REPO}/{rel}", tmp)
        except OSError as e:
            raise SearchError(f"nu pot descărca modelul CLIP ({e}); setează VEDIT_CLIP_DIR") from e
        if _sha(tmp) != sha:  # fișierul fixat s-a schimbat (sau descărcarea e coruptă): nu-l folosim
            tmp.unlink(missing_ok=True)
            raise SearchError(f"modelul CLIP {name}: sha256 diferit de cel fixat; nu-l folosesc")
        tmp.replace(dst)
    return d


_SESS: dict[str, object] = {}


def _session(name: str):
    if name not in _SESS:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        _SESS[name] = ort.InferenceSession(str(model_dir() / f"{name}.onnx"), opts, providers=["CPUExecutionProvider"])
    return _SESS[name]


def _tokenizer():
    if "tok" not in _SESS:
        try:
            from tokenizers import Tokenizer
        except ImportError as e:
            raise SearchError("lipsește pachetul tokenizers (pip install -e '.[reframe]')") from e

        tok = Tokenizer.from_file(str(model_dir() / "tokenizer.json"))
        tok.enable_truncation(77)
        _SESS["tok"] = tok
    return _SESS["tok"]


def _norm(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)


def embed_text(texts: list[str]) -> np.ndarray:
    tok = _tokenizer()
    ids = [e.ids for e in tok.encode_batch([t.strip().lower() for t in texts])]
    n = max(len(x) for x in ids)
    # modelul exportat ia embedding-ul de la tokenul cu id-ul cel mai mare (EOS), deci completarea nu contează
    arr = np.array([x + [x[-1]] * (n - len(x)) for x in ids], np.int64)
    return _norm(_session("text").run(None, {"input_ids": arr})[0])


def embed_frames(frames: np.ndarray) -> np.ndarray:
    """frames: N x 224 x 224 x 3, RGB uint8 (deja redimensionate și tăiate pe centru)."""
    x = (frames.astype(np.float32) / 255.0 - MEAN) / STD
    x = np.ascontiguousarray(x.transpose(0, 3, 1, 2))
    out = [_session("vision").run(None, {"pixel_values": x[i:i + 16]})[0] for i in range(0, len(x), 16)]
    return _norm(np.concatenate(out))


def sample_frames(path: str, duration: float, every: float) -> tuple[list[float], np.ndarray]:
    """Un cadru la `every` secunde, într-o singură trecere ffmpeg: latura mică 224 (bicubic, ca la antrenare),
    apoi tăiat pe centru 224 x 224."""
    import subprocess

    from .ff import ffmpeg_bin

    every = max(0.25, every)
    vf = (f"fps=1/{every:g}:start_time=0,scale='if(gt(iw,ih),-2,{SIZE})':'if(gt(iw,ih),{SIZE},-2)':flags=bicubic,"
          f"crop={SIZE}:{SIZE},format=rgb24")
    cmd = [ffmpeg_bin(), "-v", "error", "-nostdin", "-i", path, "-an", "-vf", vf, "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, check=False, capture_output=True, timeout=max(120.0, duration * 2)).stdout
    n = len(raw) // (SIZE * SIZE * 3)
    if not n:
        raise SearchError(f"nu pot citi cadre din {Path(path).name}")
    frames = np.frombuffer(raw[: n * SIZE * SIZE * 3], np.uint8).reshape(n, SIZE, SIZE, 3)
    times = [round(min(i * every + every / 2, max(duration - 0.05, 0)), 2) for i in range(n)]
    return times, frames


def index_asset(path: str, duration: float, every: float = 1.0) -> dict:
    times, frames = sample_frames(path, duration, every)
    vec = embed_frames(frames).astype(np.float16)  # 512 x 2 octeți pe cadru: o oră la 1 s ≈ 3,7 MB
    return {"v": INDEX_VERSION, "every": every, "times": times, "vec": vec.tolist()}


def search(indexes: dict[str, dict], query: str, top: int = 8, gap: float = 2.0) -> list[dict]:
    """Cele mai bune momente pentru `query`, pe toate asset-urile. Cadrele vecine care se potrivesc se unesc într-un
    interval (t0-t1), cu scorul celui mai bun cadru. Scorul e relativ: comparat cu restul cadrelor din proiect."""
    q = embed_text([query])[0]
    rows = []
    for aid, ix in indexes.items():
        v = np.asarray(ix["vec"], np.float32)
        for t, s in zip(ix["times"], v @ q):
            rows.append((aid, t, float(s), ix["every"]))
    if not rows:
        return []
    scores = np.array([r[2] for r in rows])
    # pragul: cel puțin la jumătatea drumului dintre media proiectului și cel mai bun cadru (nu „tot ce e peste
    # medie”); merge și când multe cadre se potrivesc, și când nu se potrivește nimic anume
    floor = float(scores.mean() + 0.5 * (scores.max() - scores.mean()))
    hits = sorted([r for r in rows if r[2] >= floor], key=lambda r: (r[0], r[1]))
    spans: list[dict] = []
    for aid, t, s, every in hits:
        last = spans[-1] if spans else None
        if last and last["asset"] == aid and t - last["t1"] <= gap:
            last["t1"] = round(t + every / 2, 2)
            if s > last["score"]:
                last["score"], last["best"] = s, t
        else:
            spans.append({"asset": aid, "t0": round(max(t - every / 2, 0), 2), "t1": round(t + every / 2, 2),
                          "best": t, "score": s})
    spans.sort(key=lambda x: -x["score"])
    best = spans[0]["score"] if spans else 0
    for x in spans:
        x["score"] = round(x["score"], 3)
        x["rel"] = round(x["score"] / best, 2) if best else 0
    return spans[:top]
