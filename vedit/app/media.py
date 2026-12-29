"""Media pentru redare: proxy-uri ușoare, sunet PCM mapat în memorie și compunerea unui cadru de montaj.

Proxy-ul poartă deja tot ce se aplică înaintea încadrării la randare (HDR → SDR, LUT de intrare, gradingul vechi
pe fișier: `render._lut`), deci peste el rămân doar încadrarea și nodurile clipului.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import av
import cv2
import numpy as np

from ..ff import ffmpeg_bin, run
from ..render import ASSETS, _lut, crop_box, media_path
from .. import trackfx, xform
from ..timeline import Timeline
from .live import Cache, Text, _xf_on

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
    graded: bool = False                 # imaginea are deja culoarea (tranziție din cache)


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
        self._fx: dict[tuple[str, str], tuple[float, object]] = {}      # EQ și Dynamics: (cine ascultă, pista) -> (timpul următor, lanțul)
        self.no_adjust = False          # pagina Color: Adjustment Clip-ul se vede live, nu din Render Cache
        self.lock = threading.Lock()
        self.closed = False
        self.text, self.cache = Text(notify), Cache(project, notify)
        self.low: dict[int, Text] = {}  # titlurile care au un clip deasupra, pe piste

    def close(self):
        self.closed = True
        for x in (self.text, *self.low.values()):
            x.close()
        self.cache.close()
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
        want += [(b.asset, b.src_in, b.src_in + b.duration) for b in tl.broll if not b.adjust]
        for aid, a, b in want:
            m = self.p.s.assets.get(aid)
            if m and m.has_video:
                self._proxy(tl, aid, max(0, a), min(b, m.duration or b))
        for aid in {c.asset for c in tl.clips} | {x.asset for x in tl.audio} | {x.asset for x in (tl.music, tl.narration) if x}:
            m = self.p.s.assets.get(aid)
            if m and m.has_audio:
                self._sound(tl, aid)
        for x in tl.sfx:
            self._effect(x)
        self.cache.plan(tl)

    def _proxy(self, tl, aid, a, b):
        try:
            path, sig = self._look(tl, aid)
        except OSError:
            self.failed[aid] = "Media Offline"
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

    def _effect(self, x):
        """Un efect sonor: fișier din proiect sau din biblioteca vedit."""
        if x.kind in self.p.s.assets:
            m = self.p.s.assets[x.kind]
            if m.has_audio:
                self._sound(self.p.tl, x.kind)
            return
        name = f"sfx:{x.kind}:{x.variant}:{round(x.at, 3)}"

        def make():
            from ..sfx import sfx_path

            raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", str(sfx_path(x.kind, x.at, x.variant)), "-ac", "2", "-ar", str(RATE), "-f", "s16le", "-"],
                                 capture_output=True, timeout=60).stdout
            self._pcm[name] = np.frombuffer(raw[:len(raw) // 4 * 4], np.int16).reshape(-1, 2)

        if name not in self._pcm:
            self._job(name, make)

    def pcm(self, aid):
        return self._pcm.get(aid)

    def tracks(self, tl: Timeline, starts: list[float], t0: float, n: int) -> dict[str, np.ndarray]:
        """Pistele mixerului, cu volum, balans, fade-uri și keyframe-uri: A1 clipuri, A2 muzică, A3 voice-over, FX efecte."""
        from ..nodes import interp

        out: dict[str, np.ndarray] = {}

        def add(track, aid, at, src_in, dur, speed, db, c=None):
            x, g = self._pcm.get(aid), tl.gain(track)
            if g is not None and trackfx.chain(tl.mix.get(track)):
                g = 0.0                                # faderul vine după EQ și Dynamics
            if x is None or g is None or (db <= -90 and not (c and c.vol_anim)):
                return
            a, b = max(0, round((at - t0) * RATE)), min(n, round((at + dur - t0) * RATE))
            if b <= a:
                return
            rel = t0 + np.arange(a, b) / RATE - at
            idx = np.round((src_in + rel * speed) * RATE).astype(np.int64)
            ok = (idx >= 0) & (idx < len(x))
            part = np.zeros((b - a, 2), np.float32)
            part[ok] = x[idx[ok]]
            if c and c.vol_anim:                       # curba se citește la capetele blocului: la 5 ms nu se aude treapta
                rows = [(r["t"], r["v"], r.get("ease", "smooth")) for r in c.vol_anim]
                k = np.linspace(0, len(rel) - 1, max(2, len(rel) // 240)).astype(int)
                part *= np.interp(np.arange(len(rel)), k, [10 ** (interp(rows, src_in + rel[j] * speed) / 20) for j in k])[:, None].astype(np.float32)
                db = 0.0
            part *= 10 ** ((db + g) / 20)
            if c:
                if c.fade_in > .01:
                    part *= np.clip(rel / c.fade_in, 0, 1)[:, None].astype(np.float32)
                if c.fade_out > .01:
                    part *= np.clip((dur - rel) / c.fade_out, 0, 1)[:, None].astype(np.float32)
                if c.pan:
                    part *= np.float32([min(1, 1 - c.pan), min(1, 1 + c.pan)])
            out.setdefault(track, np.zeros((n, 2), np.float32))[a:b] += part

        for c, s in zip(tl.clips, starts):
            if s < t0 + n / RATE and s + c.duration > t0 and not c.off:
                add("A1", c.asset, s, c.src_in, c.body, c.speed, c.volume_db, c)
        for x in tl.audio:
            if not x.off and x.start < t0 + n / RATE and x.end > t0:
                add(f"A{x.track}", x.asset, x.start, x.src_in, x.duration, x.speed, x.volume_db, x)
        if tl.music:
            add("A2", tl.music.asset, 0, tl.music.src_in, tl.duration, 1, tl.music.volume_db)
        if tl.narration:
            add("A3", tl.narration.asset, tl.narration.start, 0, tl.duration, 1, tl.narration.volume_db)
        for x in tl.sfx:
            aid = x.kind if x.kind in self._pcm else f"sfx:{x.kind}:{x.variant}:{round(x.at, 3)}"
            pcm = self._pcm.get(aid)
            if pcm is not None and x.at < t0 + n / RATE and x.at + (d := x.dur or len(pcm) / RATE) > t0:
                add("FX", aid, x.at, 0, d, 1, x.volume_db)
        return out

    def _through(self, tl, rows, t0, n, who):
        """EQ și Dynamics pe piste. `who`: cine ascultă (redarea, măsurarea), fiecare cu starea lui; gol = o bucată ruptă."""
        for k in [k for k in ("A1", "A2", "A3", "FX", *sorted({f"A{x.track}" for x in tl.audio})) if trackfx.chain(tl.mix.get(k))]:
            g = tl.gain(k)
            if g is None:
                rows.pop(k, None)
                continue
            rows[k] = self._chain(tl, k, rows.get(k, np.zeros((n, 2), np.float32)), t0, who) * 10 ** (g / 20)
        return rows

    def _chain(self, tl, k, x, t0, who):
        spec = trackfx.chain(tl.mix.get(k))
        if not spec:
            return x
        t, s = self._fx.get((who, k), (None, None)) if who else (None, None)
        if s is None or abs(t - t0) > 1e-3:
            s = trackfx.Stream(spec)
        elif s.spec != spec:                           # ai mișcat un buton: lanțul nou intră treptat, fără pocnet
            old, s = s.run(x / 32768) * 32768, trackfx.Stream(spec)
            new, k_ = s.run(x / 32768) * 32768, np.linspace(0, 1, len(x), dtype=np.float32)[:, None]
            self._fx[who, k] = (t0 + len(x) / RATE, s)
            return old * (1 - k_) + new * k_
        if who:
            self._fx[who, k] = (t0 + len(x) / RATE, s)
        return s.run(x / 32768) * 32768

    def mix(self, tl: Timeline, starts: list[float], t0: float, n: int, who: str = "play") -> np.ndarray:
        """`n` eșantioane stereo de la timpul `t0` (fără ducking și normalizare, care vin la randare)."""
        g = tl.gain("BUS") if tl.mix.get("BUS") else 0.0
        out = np.zeros((n, 2), np.float32)
        if g is not None:
            for x in self._through(tl, self.tracks(tl, starts, t0, n), t0, n, who).values():
                out += x
            out = self._chain(tl, "BUS", out, t0, who)
            out *= 10 ** (g / 20)
        return np.clip(out, -32768, 32767).astype(np.int16)

    def levels(self, tl, starts, t0) -> dict[str, tuple[float, float]]:
        """Vârful fiecărei piste (dBFS, stânga și dreapta) într-o fereastră de 1/25 s, pentru meterele mixerului."""
        n, m = RATE // 25, 0
        if any(trackfx.chain(r) for r in tl.mix.values()):      # filtrele au nevoie de puțin sunet dinainte ca să se așeze
            m = int(min(t0, .15) * RATE)
        rows = self._through(tl, self.tracks(tl, starts, t0 - m / RATE, n + m), t0 - m / RATE, n + m, "")
        g = tl.gain("BUS") if tl.mix.get("BUS") else 0.0
        rows["BUS"] = self._chain(tl, "BUS", sum(rows.values(), np.zeros((n + m, 2), np.float32)), t0, "") * (0 if g is None else 10 ** (g / 20))
        return {k: tuple(20 * np.log10(np.maximum(np.abs(x[m:]).max(0) / 32768, 1e-5))) for k, x in rows.items()}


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

    def _open(self, src):
        if src[0] not in self.readers:
            self.readers[src[0]] = Reader(src[0])
            while len(self.readers) > 6:
                self.readers.popitem(last=False)[1].close()
        self.readers.move_to_end(src[0])
        return self.readers[src[0]].at(src[1])

    def _read(self, tl, aid, t):
        src = self.lib.source(tl, aid, t)
        return self._open(src) if src else None

    def _cached(self, kind, i, t):
        src = self.lib.cache.find(kind, i, t)
        return self._open(src) if src else None

    @staticmethod
    def _fit(img, box, src, W, H):
        """Decupajul `box` (în pixelii sursei) adus la W×H, exact cum îl face render.crop_box."""
        kx, ky = img.shape[1] / src[0], img.shape[0] / src[1]
        cw, ch, x, y = box
        x0, y0 = int(round(x * kx)), int(round(y * ky))
        part = img[y0:max(y0 + 1, int(round((y + ch) * ky))), x0:max(x0 + 1, int(round((x + cw) * kx)))]
        return cv2.resize(part, (W, H), interpolation=cv2.INTER_AREA if part.shape[1] > W else cv2.INTER_LINEAR)

    def _clip(self, tl, i, start, t, W, H):
        """(imaginea clipului V1, alfa ei sau None), înaintea culorii."""
        c, assets = tl.clips[i], self.lib.p.s.assets
        blank = np.zeros((H, W, 3), np.uint8)
        if c.off or not tl.shown("V1"):
            return blank, None
        aid = c.angle or c.asset
        st = min(c.src_at(t - start), max(c.src_in, c.src_out - 0.04))
        base = self._cached("clip", c.id, t)
        if base is not None:
            if base.shape[:2] != (H, W):
                base = cv2.resize(base, (W, H), interpolation=cv2.INTER_AREA)
        else:
            m = assets.get(aid)
            img = self._read(tl, aid, tl.angle_time(c, aid, st) if c.angle else st) if m else None
            base = blank
            if img is not None and tl.fill == "crop":
                base = self._fit(img, crop_box(m.width, m.height, tl.width, tl.height, c), (m.width, m.height), W, H)
            elif img is not None:
                k = min(W / img.shape[1], H / img.shape[0])
                w, h = max(1, round(img.shape[1] * k)), max(1, round(img.shape[0] * k))
                base = blank.copy()
                y, x = (H - h) // 2, (W - w) // 2
                base[y:y + h, x:x + w] = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        if _xf_on(c.look):
            return xform.warp(base, xform.values(*c.look.live(), c.src_in + (t - start) * c.speed))
        return base, None

    def _broll(self, tl, b, t, W, H):
        """(imagine W×H, alfa) pentru un clip de pe V2."""
        m = self.lib.p.s.assets[b.asset]
        done = self._cached("broll", b.id, t)
        pic = done if done is not None else self._read(tl, b.asset, b.src_in + t - b.start)
        if pic is None:
            return None
        if b.mode == "full":
            img = cv2.resize(pic, (W, H), interpolation=cv2.INTER_AREA) if done is not None else \
                self._fit(pic, crop_box(m.width, m.height, tl.width, tl.height, b), (m.width, m.height), W, H)
            a = np.full((H, W), 255, np.uint8)
        else:
            w = int(W * b.pip_scale)
            h = min(H, int(w * m.height / max(m.width, 1)))
            g, pos = int(min(W, H) * 0.04), b.pip_pos
            x = g if pos in ("tl", "bl", "left") else (W - w) // 2 if pos == "center" else W - w - g
            y = g if pos in ("tl", "tr") else H - h - g if pos in ("bl", "br") else (H - h) // 2
            img, a = np.zeros((H, W, 3), np.uint8), np.zeros((H, W), np.uint8)
            img[y:y + h, x:x + w] = cv2.resize(pic, (w, h), interpolation=cv2.INTER_AREA)
            a[y:y + h, x:x + w] = 255
        if b.chroma:                                   # aceeași formulă ca filtrul colorkey din randare
            key = np.float32([int(b.chroma.lstrip("#")[j:j + 2], 16) for j in (0, 2, 4)])
            d = np.sqrt(((img.astype(np.float32) - key) ** 2).sum(-1) / (3 * 255 ** 2))
            a = (a * np.clip((d - .32) / .08, 0, 1)).astype(np.uint8)
        if _xf_on(b.look):
            img, a = xform.warp(img, xform.values(*b.look.live(), b.src_in + t - b.start), a)
        return img, a

    @staticmethod
    def _put(over, img, a, x=0, y=0):
        """Pune (img, a) peste stratul `over`, cu alfa drept."""
        h, w = a.shape
        dst = over[y:y + h, x:x + w]
        if a.min() == 255:
            dst[..., :3], dst[..., 3] = img, 255
            return
        fa = a.astype(np.float32)[..., None] / 255
        ba = dst[..., 3:].astype(np.float32) / 255 * (1 - fa)
        out = fa + ba
        dst[..., :3] = ((img * fa + dst[..., :3] * ba) / np.maximum(out, 1e-4)).round().astype(np.uint8)
        dst[..., 3] = (out[..., 0] * 255).round().astype(np.uint8)

    def frame(self, tl: Timeline, starts: list[float], t: float, wait: bool = True) -> Frame:
        W, H = self.size(tl)
        i = max((k for k, s in enumerate(starts) if s <= t + 1e-6), default=None)
        if i is None:
            return Frame(t, None, np.zeros((H, W, 3), np.uint8))
        c, graded, over = tl.clips[i], False, None
        tr = c.transition if i else None
        base = self._cached("trans", c.id, t) if tr and t < starts[i] + tr.duration else None
        if base is not None:
            graded = True
            if base.shape[:2] != (H, W):
                base = cv2.resize(base, (W, H), interpolation=cv2.INTER_AREA)
        stack = [b for b in tl.stack() if b.start <= t < b.end]
        done, floor = None, 0                          # `floor`: până la ce pistă e totul deja în bucata din cache
        for k in range(len(stack) - 1, -1, -1):
            if stack[k].adjust and not self.lib.no_adjust and (done := self._cached("adjust", stack[k].id, t)) is not None:
                floor, stack = stack[k].track, stack[k + 1:]
                break
        if done is not None:                           # bucata de montaj de sub Adjustment Clip, gata randată cu tot cu el
            base, graded = done if done.shape[:2] == (H, W) else cv2.resize(done, (W, H), interpolation=cv2.INTER_AREA), True
        elif base is None:
            base, a = self._clip(tl, i, starts[i], t, W, H)
            if tr and t < starts[i] + tr.duration:     # până e gata în cache, tranziția se vede ca un cross dissolve
                old, oa = self._clip(tl, i - 1, starts[i - 1], t, W, H)
                k = (t - starts[i]) / tr.duration
                a1, a0 = (1.0 if q is None else q[..., None] / 255.0 for q in (a, oa))
                base, a = (base * a1 * k + old * a0 * (1 - k)).clip(0, 255).astype(np.uint8), None
            if a is not None:                          # în afara imaginii mutate rămâne negru, nu negru colorat
                over = np.zeros((H, W, 4), np.uint8)
                over[..., 3] = 255 - a
        low = {n: rows for n, rows in tl.under().items() if n >= floor}
        for b in stack:
            for n in sorted(q for q in low if q < b.track):
                over = self._title(tl, n, low.pop(n), t, wait, over, W, H)
            if b.adjust:
                base, over = self._adjusted(b, t, base, over)
            elif b.asset in self.lib.p.s.assets and (r := self._broll(tl, b, t, W, H)):
                over = np.zeros((H, W, 4), np.uint8) if over is None else over
                self._put(over, *r)
        for n in sorted(low):
            over = self._title(tl, n, low[n], t, wait, over, W, H)
        over = self._title(tl, 0, None, t, wait, over, W, H)
        return Frame(t, c.id, base, over, graded)

    @staticmethod
    def _adjusted(b, t, base, over):
        """Transformarea Adjustment Clip-ului mută tot ce e sub el."""
        if not _xf_on(b.look):
            return base, over
        v = xform.values(*b.look.live(), b.src_in + t - b.start)
        img, a = xform.warp(base, v)
        k = a[..., None].astype(np.float32) / 255
        base = (img * k + base * (1 - k)).round().astype(np.uint8)
        if over is not None:
            rgb, oa = xform.warp(over[..., :3].copy(), v, over[..., 3].copy())
            keep = over[..., 3:].astype(np.float32) * (1 - k)
            al = oa[..., None].astype(np.float32) + keep
            over = np.concatenate([((rgb * oa[..., None].astype(np.float32) + over[..., :3] * keep) / np.maximum(al, 1e-3)).round(), al], -1).clip(0, 255).astype(np.uint8)
        return base, over

    def _title(self, tl, n, rows, t, wait, over, W, H):
        """Titlurile de pe pista `n` care au ceva deasupra; n = 0: tot restul textului, peste imagine."""
        text = self.lib.text if not n else self.lib.low.get(n) or self.lib.low.setdefault(n, Text(self.lib.notify))
        if text.size != (W, H) or text.of is not tl:
            if n:
                show = tl.model_copy(update={"captions": [], "graphics": [], "texts": rows})
            else:
                hidden = {x.id for q in tl.under().values() for x in q}
                show = tl.seen()
                show = show.model_copy(update={"texts": [x for x in show.texts if x.id not in hidden]}) if hidden else show
            text.load(show, (W, H))
            text.of = tl
        r = text.at(t, wait)
        if r:
            over = np.zeros((H, W, 4), np.uint8) if over is None else over
            self._put(over, r[2][..., :3], r[2][..., 3], r[0], r[1])
        text.ahead(t)
        return over
