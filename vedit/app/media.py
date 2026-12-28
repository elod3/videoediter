"""Media pentru redare: proxy-uri ușoare, sunet PCM mapat în memorie și compunerea unui cadru de montaj.

Proxy-ul poartă deja tot ce se aplică înaintea încadrării la randare (HDR → SDR, LUT de intrare, gradingul vechi
pe fișier: `render._lut`), deci peste el rămân doar încadrarea și nodurile clipului.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import av
import cv2
import numpy as np

from ..ff import run
from ..render import ASSETS, _lut, crop_box, media_path
from ..timeline import Timeline

RATE = 48000
PROXY_SIDE = 540      # latura mică a proxy-ului
PAD = 2.0             # secunde în plus la capete, ca un trim mic să nu ceară alt proxy


@dataclass
class Frame:
    """Un cadru de montaj: V1 (peste care vine culoarea) și ce stă deasupra, necolorat."""
    t: float
    clip: str | None
    base: np.ndarray                     # (H, W, 3) uint8
    over: np.ndarray | None = None       # (H, W, 4) uint8, alfa drept


class Library:
    """Proxy-urile și sunetul unui proiect. Lucrul greu merge pe un singur fir, în fundal."""

    def __init__(self, project, notify=lambda: None):
        self.p, self.notify = project, notify
        self.dir = project.dir / "cache" / "app"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.pool = ThreadPoolExecutor(1, "vedit-proxy")
        self.pending: dict[str, str] = {}
        self.failed: dict[str, str] = {}
        self.spans: dict[str, list[tuple[float, float, Path]]] = {}
        self._pcm: dict[str, np.ndarray] = {}
        self.lock = threading.Lock()
        self.closed = False

    def close(self):
        self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)

    # ---------- proxy ----------
    def _look(self, tl: Timeline, aid: str) -> tuple[str, str]:
        ASSETS.set(self.p.s.assets)
        m = self.p.s.assets[aid]
        path, lut = media_path(tl, aid, m), _lut(tl, aid)
        st = Path(path).stat()
        return path, lut + f"|{path}|{st.st_size}|{int(st.st_mtime)}|{PROXY_SIDE}"

    def prepare(self, tl: Timeline) -> None:
        """Cere ce lipsește pentru redarea montajului."""
        want = [(c.angle or c.asset, c.src_in, c.src_out) for c in tl.clips if not c.angle]
        want += [(c.angle, tl.angle_time(c, c.angle, c.src_in), tl.angle_time(c, c.angle, c.src_out)) for c in tl.clips if c.angle]
        want += [(b.asset, b.src_in, b.src_in + b.duration) for b in tl.broll]
        for aid, a, b in want:
            m = self.p.s.assets.get(aid)
            if m and m.has_video:
                self._proxy(tl, aid, max(0, a), min(b, m.duration or b))
        for aid in {c.asset for c in tl.clips} | {x.asset for x in (tl.music, tl.narration) if x}:
            m = self.p.s.assets.get(aid)
            if m and m.has_audio:
                self._sound(tl, aid)

    def _proxy(self, tl, aid, a, b):
        try:
            path, sig = self._look(tl, aid)
        except OSError:
            self.failed[aid] = "fișierul sursă lipsește"
            return
        key = hashlib.sha256(sig.encode()).hexdigest()[:12]
        with self.lock:
            have = self.spans.setdefault(f"{aid}:{key}", self._scan(aid, key))
        if any(x <= a + 0.02 and b <= y + 0.05 for x, y, _ in have):
            return
        a0, b0 = max(0.0, a - PAD), min(b + PAD, self.p.s.assets[aid].duration or b + PAD)
        out = self.dir / f"{aid}_{key}_{int(a0 * 1000)}_{int(b0 * 1000)}.mp4"
        lut = sig.split("|", 1)[0]

        def make():
            s = PROXY_SIDE
            tmp = out.with_suffix(".part.mp4")
            # micșorarea întâi când nu e HDR (mai puțini pixeli prin LUT); la HDR ordinea contează prea puțin aici
            run(["-y", "-ss", f"{a0:.3f}", "-t", f"{b0 - a0:.3f}", "-i", path, "-an", "-vf",
                 f"scale='if(gt(iw,ih),-2,{s})':'if(gt(iw,ih),{s},-2)':flags=bilinear,{lut}format=yuv420p",
                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-g", "12", "-bf", "0", "-threads", "4",
                 "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                 str(tmp)], timeout=1800)
            tmp.replace(out)
            with self.lock:
                self.spans[f"{aid}:{key}"].append((a0, b0, out))

        self._job(out.name, make)

    def _scan(self, aid, key):
        rows = []
        for f in self.dir.glob(f"{aid}_{key}_*.mp4"):
            if f.name.endswith(".part.mp4"):
                continue
            a, b = f.stem.rsplit("_", 2)[1:]
            rows.append((int(a) / 1000, int(b) / 1000, f))
        return rows

    def _job(self, name, fn):
        if name in self.pending or name in self.failed or self.closed:
            return
        self.pending[name] = name

        def go():
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - un fișier stricat nu oprește aplicația; motivul se arată în bară
                self.failed[name] = str(e).splitlines()[-1][:200] if str(e) else type(e).__name__
            finally:
                self.pending.pop(name, None)
                if not self.closed:
                    self.notify()

        self.pool.submit(go)

    def source(self, tl: Timeline, aid: str, t: float) -> tuple[str, float] | None:
        """(fișierul, timpul din el) pentru cadrul `t` al sursei; None cât timp proxy-ul nu e gata."""
        try:
            _, sig = self._look(tl, aid)
        except (OSError, KeyError):
            return None
        key = hashlib.sha256(sig.encode()).hexdigest()[:12]
        for a, b, f in self.spans.get(f"{aid}:{key}", []):
            if a <= t <= b + 0.05:
                return str(f), t - a
        return None

    # ---------- sunet ----------
    def _sound(self, tl, aid):
        if aid in self._pcm:
            return
        src = tl.voice.get(aid) or self.p.s.assets[aid].path
        try:
            st = Path(src).stat()
        except OSError:
            return
        key = hashlib.sha256(json.dumps([src, st.st_size, int(st.st_mtime)]).encode()).hexdigest()[:12]
        out = self.dir / f"{aid}_{key}.s16"

        def make():
            if not out.exists():
                tmp = out.with_suffix(".part")
                run(["-y", "-i", src, "-vn", "-ac", "2", "-ar", str(RATE), "-f", "s16le", str(tmp)], timeout=900)
                tmp.replace(out)
            if out.stat().st_size >= 4:
                self._pcm[aid] = np.memmap(out, np.int16, "r").reshape(-1, 2)

        self._job(out.name, make) if not out.exists() else make()

    def pcm(self, aid):
        return self._pcm.get(aid)

    def mix(self, tl: Timeline, starts: list[float], t0: float, n: int) -> np.ndarray:
        """`n` eșantioane stereo de la timpul `t0`: vocea clipurilor, muzica și voice-over-ul (fără sfx și ducking)."""
        out = np.zeros((n, 2), np.float32)

        def add(aid, at, src_in, dur, speed, db):
            x = self._pcm.get(aid)
            if x is None or db <= -90:
                return
            a, b = max(0, round((at - t0) * RATE)), min(n, round((at + dur - t0) * RATE))
            if b <= a:
                return
            pos = (src_in + (t0 + np.arange(a, b) / RATE - at) * speed) * RATE
            idx = np.round(pos).astype(np.int64)
            ok = (idx >= 0) & (idx < len(x))
            out[a:b][ok] += x[idx[ok]].astype(np.float32) * 10 ** (db / 20)

        for c, s in zip(tl.clips, starts):
            if s < t0 + n / RATE and s + c.duration > t0:
                add(c.asset, s, c.src_in, c.body, c.speed, c.volume_db)
        if tl.music:
            add(tl.music.asset, 0, tl.music.src_in, tl.duration, 1, tl.music.volume_db)
        if tl.narration:
            add(tl.narration.asset, tl.narration.start, 0, tl.duration, 1, tl.narration.volume_db)
        return np.clip(out, -32768, 32767).astype(np.int16)


class Reader:
    """Cadre dintr-un fișier: înainte se decodează la rând, altfel se sare la cadrul-cheie de dinainte."""

    def __init__(self, path: str):
        self.box = av.open(path)
        self.v = self.box.streams.video[0]
        self.v.thread_type = "AUTO"
        self.it, self.cur, self.next = None, None, None

    def close(self):
        self.box.close()

    def _pull(self):
        try:
            f = next(self.it)
        except (StopIteration, av.error.EOFError):
            return None
        return float(f.pts * self.v.time_base), f

    def at(self, t: float) -> np.ndarray | None:
        t = max(t, 0) + 1e-3
        if self.cur is None or t < self.cur[0] or t > self.cur[0] + 1.0:
            self.box.seek(int(max(t, 0) / self.v.time_base), stream=self.v, backward=True)
            self.it = self.box.decode(self.v)
            self.cur, self.next = None, self._pull()
        moved = self.cur is None
        while self.next is not None and (self.cur is None or self.next[0] <= t):
            self.cur, self.next, moved = self.next, self._pull(), True
        if self.cur is None:
            return None
        if moved:
            self.img = self.cur[1].to_ndarray(format="rgb24")
        return self.img


class Composer:
    """Cadrul de montaj la timpul t, din proxy-uri. Se folosește dintr-un singur fir."""

    def __init__(self, lib: Library, side: int = 960):
        self.lib, self.side = lib, side
        self.readers: OrderedDict[str, Reader] = OrderedDict()

    def close(self):
        for r in self.readers.values():
            r.close()
        self.readers.clear()

    def size(self, tl) -> tuple[int, int]:
        k = min(1.0, self.side / max(tl.width, tl.height))
        return round(tl.width * k / 2) * 2, round(tl.height * k / 2) * 2

    def _read(self, tl, aid, t):
        src = self.lib.source(tl, aid, t)
        if not src:
            return None
        if src[0] not in self.readers:
            self.readers[src[0]] = Reader(src[0])
            while len(self.readers) > 5:
                self.readers.popitem(last=False)[1].close()
        self.readers.move_to_end(src[0])
        return self.readers[src[0]].at(src[1])

    @staticmethod
    def _fit(img, box, src, W, H):
        """Decupajul `box` (în pixelii sursei) adus la W×H, exact cum îl face render.crop_box."""
        kx, ky = img.shape[1] / src[0], img.shape[0] / src[1]
        cw, ch, x, y = box
        x0, y0 = int(round(x * kx)), int(round(y * ky))
        part = img[y0:max(y0 + 1, int(round((y + ch) * ky))), x0:max(x0 + 1, int(round((x + cw) * kx)))]
        return cv2.resize(part, (W, H), interpolation=cv2.INTER_AREA if part.shape[1] > W else cv2.INTER_LINEAR)

    def frame(self, tl: Timeline, starts: list[float], t: float) -> Frame:
        W, H = self.size(tl)
        blank = np.zeros((H, W, 3), np.uint8)
        i = max((k for k, s in enumerate(starts) if s <= t + 1e-6), default=None)
        if i is None:
            return Frame(t, None, blank)
        c, assets = tl.clips[i], self.lib.p.s.assets
        aid = c.angle or c.asset
        st = min(c.src_at(t - starts[i]), max(c.src_in, c.src_out - 0.04))
        m = assets.get(aid)
        img = self._read(tl, aid, tl.angle_time(c, aid, st) if c.angle else st) if m else None
        base = blank
        if img is not None:
            if tl.fill == "crop":
                base = self._fit(img, crop_box(m.width, m.height, tl.width, tl.height, c), (m.width, m.height), W, H)
            else:
                k = min(W / img.shape[1], H / img.shape[0])
                w, h = max(1, round(img.shape[1] * k)), max(1, round(img.shape[0] * k))
                base = blank.copy()
                y, x = (H - h) // 2, (W - w) // 2
                base[y:y + h, x:x + w] = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        over = None
        for b in tl.broll:
            if not b.start <= t < b.end or b.asset not in assets:
                continue
            pic, bm = self._read(tl, b.asset, b.src_in + t - b.start), assets[b.asset]
            if pic is None:
                continue
            over = np.zeros((H, W, 4), np.uint8) if over is None else over
            if b.mode == "full":
                over[..., :3] = self._fit(pic, crop_box(bm.width, bm.height, tl.width, tl.height, b), (bm.width, bm.height), W, H)
                over[..., 3] = 255
            else:
                w = int(W * b.pip_scale)
                h = min(H, int(w * bm.height / max(bm.width, 1)))
                g = int(min(W, H) * 0.04)
                pos = b.pip_pos
                x = g if pos in ("tl", "bl", "left") else (W - w) // 2 if pos == "center" else W - w - g
                y = g if pos in ("tl", "tr") else H - h - g if pos in ("bl", "br") else (H - h) // 2
                over[y:y + h, x:x + w, :3] = cv2.resize(pic, (w, h), interpolation=cv2.INTER_AREA)
                over[y:y + h, x:x + w, 3] = 255
        return Frame(t, c.id, base, over)
