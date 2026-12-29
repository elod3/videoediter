"""Pozele din pagina Photo: decupajul și nodurile de culoare, developate la rezoluția lor întreagă.

Culoarea trece prin același compilator de noduri ca la video, dar fără 4:2:0: iese RGB pe 16 biți."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

EXT = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".heif", ".avif")
ASPECTS = {"Original": 0, "1:1": 1, "4:5": 4 / 5, "3:4": 3 / 4, "2:3": 2 / 3, "9:16": 9 / 16, "5:4": 5 / 4, "4:3": 4 / 3, "3:2": 3 / 2, "16:9": 16 / 9}
FORMATS = {"JPEG": ".jpg", "PNG": ".png", "TIFF 16-bit": ".tif"}


def load(path: str) -> np.ndarray:
    """Imaginea (H, W, 3), RGB, uint8 sau uint16, întoarsă cum trebuie (EXIF)."""
    import cv2

    try:
        x = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_ANYDEPTH)
    except OSError as e:
        raise ValueError(f"nu pot citi poza {Path(path).name}") from e
    if x is None:                                        # HEIC, AVIF: le citește ffmpeg
        from .ff import ffmpeg_bin

        r = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-frames:v", "1", "-pix_fmt", "rgb48be", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, timeout=60)
        x = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_ANYDEPTH) if r.stdout else None
        if x is None:
            raise ValueError(f"nu pot citi poza {Path(path).name}")
    if x.dtype not in (np.uint8, np.uint16):
        x = (np.clip(x, 0, 1) * 65535).astype(np.uint16)
    return cv2.cvtColor(x, cv2.COLOR_BGR2RGB)


def crop(x: np.ndarray, photo) -> np.ndarray:
    h, w = x.shape[:2]
    a = ASPECTS.get(photo.aspect, 0) or w / h
    c = photo.crop
    cw, ch = (w, w / a) if w / h < a else (h * a, h)
    z = max(c.zoom, 1)
    cw, ch = max(16, min(w, round(cw / z))) // 2 * 2, max(16, min(h, round(ch / z))) // 2 * 2
    x0, y0 = round((w - cw) * min(max(c.cx, 0), 1)), round((h - ch) * min(max(c.cy, 0), 1))
    return x[y0:y0 + ch, x0:x0 + cw]


def fit(x: np.ndarray, side: int) -> np.ndarray:
    import cv2

    h, w = x.shape[:2]
    k = side / max(h, w) if side else 1
    return x if k >= 1 else cv2.resize(x, (max(2, round(w * k / 2) * 2), max(2, round(h * k / 2) * 2)), interpolation=cv2.INTER_AREA)


def develop(x: np.ndarray, nodes, assets: dict | None = None) -> np.ndarray:
    """Trece imaginea prin noduri: RGB uint16."""
    from . import grade
    from .ff import ffmpeg_bin
    from .nodes import compile_graph
    from .render import ASSETS

    x = x if x.dtype == np.uint16 else x.astype(np.uint16) * 257
    h, w = x.shape[:2]
    extra: list[str] = []

    def media(aid, offset):
        m = (assets or {})[aid]
        extra.extend(["-ss", f"{offset % max(m.duration, .04):.3f}", "-i", m.path])
        return f"{extra.count('-i')}:v"

    a, s = ASSETS.set(assets or {}), grade.STILL.set(True)
    try:
        chain = compile_graph(nodes, "ph", w, h, fps=25, media=media, dur=.04, end="format=rgb48le")
    finally:
        ASSETS.reset(a)
        grade.STILL.reset(s)
    if not chain:
        return x
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{w}x{h}", "-r", "25", "-i", "-", *extra,
                        "-filter_complex", f"[0:v]null{chain}[o]", "-map", "[o]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"],
                       input=x.astype("<u2").tobytes(), capture_output=True, timeout=300)
    if len(r.stdout) != w * h * 6:
        raise RuntimeError("poza nu s-a putut developa: " + r.stderr.decode(errors="replace").strip()[-300:])
    return np.frombuffer(r.stdout, "<u2").reshape(h, w, 3)


def save(x: np.ndarray, path: Path, quality: int = 92) -> None:
    import cv2

    y = cv2.cvtColor(x, cv2.COLOR_RGB2BGR)
    if path.suffix != ".tif":
        y = ((y.astype(np.uint32) + 128) // 257).astype(np.uint8)
    opt = [cv2.IMWRITE_JPEG_QUALITY, int(quality), cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444] if path.suffix == ".jpg" else []
    ok, buf = cv2.imencode(path.suffix, y, opt)
    if not ok:
        raise RuntimeError(f"nu pot scrie {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.part")
    tmp.write_bytes(buf.tobytes())
    tmp.replace(path)


def export(photo, folder: Path, fmt: str = "JPEG", quality: int = 92, side: int = 0, assets: dict | None = None) -> Path:
    """Scrie poza developată în `folder`, fără să calce peste un fișier existent."""
    x = develop(fit(crop(load(photo.file), photo), side), photo.nodes, assets)
    stem, ext, n = Path(photo.file).stem, FORMATS[fmt], 1
    f = Path(folder) / f"{stem}{ext}"
    while f.exists():
        n += 1
        f = Path(folder) / f"{stem}_{n}{ext}"
    save(x, f, quality)
    return f
