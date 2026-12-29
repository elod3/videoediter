"""Ce nu poate face placa video singură: textul (libass, prin ffmpeg) și Render Cache pentru efecte, Fusion și tranziții.

Ambele folosesc motorul de export, deci ce se vede în viewer e ce iese la randare. Lucrul merge în fundal; linia de
deasupra timeline-ului e roșie cât o bucată se pregătește și albastră când e gata.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import threading
from collections import OrderedDict
from concurrent import futures
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..captions import fonts_dir, to_ass
from ..ff import ffmpeg_bin, run
from ..render import _even, _solo_timeline, _xf_on, build_command
from ..timeline import Clip, Crop, Timeline

PIECE = 8.0          # bucata din cache pentru un clip lung, în secunde
_AT = re.compile(r"^Dialogue: [^,]*,(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+),")


class Text:
    """Titlurile, grafica și subtitrările ca imagini cu alfa, din același ASS pe care îl scrie exportul."""

    def __init__(self, notify=lambda: None):
        self.notify, self.docs, self.fps, self.size = notify, [], 25.0, (0, 0)
        self.cache: OrderedDict[tuple, tuple | None] = OrderedDict()
        self.bytes, self.lock = 0, threading.Lock()
        self.pool, self.asked = ThreadPoolExecutor(3, "vedit-text"), {}      # secunda cerută -> lucrul ei; trei deodată, ca să meargă mai repede decât redarea
        self.dir = Path(tempfile.mkdtemp(prefix="vedit_text_"))
        self.fonts, self.closed, self.of = None, False, None

    def close(self):
        self.closed = True
        self.pool.shutdown(wait=True, cancel_futures=True)
        shutil.rmtree(self.dir, ignore_errors=True)

    def load(self, tl: Timeline, size: tuple[int, int]):
        """Rândurile montajului, cu timpii lor; o schimbare golește doar secundele pe care le atinge."""
        docs = []
        if tl:
            front = [g for g in tl.graphics if not g.behind]
            if front:
                from ..graphics import graphics_ass

                docs.append(graphics_ass(tl.model_copy(update={"graphics": front}), tl.width, tl.height))
            t2 = tl.model_copy(update={"captions": []}) if tl.caption_engine == "motion" else tl
            if t2.captions or t2.texts:
                docs.append(to_ass(t2))
        out = []
        for d in docs:
            head, rows = [], []
            for line in d.splitlines():
                m = _AT.match(line)
                if m:
                    a = [float(x) for x in m.groups()]
                    rows.append((a[0] * 3600 + a[1] * 60 + a[2], a[3] * 3600 + a[4] * 60 + a[5], line))
                else:
                    head.append(line)
            out.append(("\n".join(head), rows))
        if self.fonts is None or tl.brand.font_file:
            self.fonts = fonts_dir(tl, str(self.dir))
        self.docs, self.fps, self.size = out, tl.fps, size

    def _doc(self, a: float, b: float) -> tuple[str, list[str]]:
        docs = []
        for head, rows in self.docs:
            hit = [r[2] for r in rows if r[0] < b and r[1] > a]
            if hit:
                docs.append(head + "\n" + "\n".join(hit) + "\n")
        return hashlib.sha1("".join(docs).encode()).hexdigest()[:16] if docs else "", docs

    def at(self, t: float, wait: bool):
        """(x, y, imagine RGBA) pentru cadrul de la `t`; None când nu e text (sau, la redare, nu e gata încă)."""
        n = round(t * self.fps)
        sec = int(n / self.fps)
        sig, docs = self._doc(sec, sec + 1)
        if not sig:
            return None
        key = (sig, self.size, n)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        if wait:
            self._render(sig, docs, n, 1)
            with self.lock:
                return self.cache.get(key)
        self.ahead(sec, 1)
        job = self.asked.get((sig, self.size, sec))
        if job:                        # la redare: mai bine sar câteva cadre decât să lipsească textul de pe ecran
            futures.wait([job], 1.5)
        with self.lock:
            return self.cache.get(key)

    def has(self, t: float) -> bool:
        """Cadrul de la `t` e gata (chiar dacă nu e niciun text pe el)."""
        sec = int(round(t * self.fps) / self.fps)
        sig, _ = self._doc(sec, sec + 1)
        with self.lock:
            return not sig or (sig, self.size, round(t * self.fps)) in self.cache

    def ahead(self, t: float, seconds: int = 3):
        """Pregătește secundele care urmează, ca redarea să nu aștepte."""
        for sec in range(int(t), int(t) + seconds):
            sig, docs = self._doc(sec, sec + 1)
            n = int(np.ceil(sec * self.fps - 1e-6))
            count = int(np.ceil((sec + 1) * self.fps - 1e-6)) - n
            job = (sig, self.size, sec)
            if not sig or job in self.asked or self.closed:
                continue
            with self.lock:
                if all((sig, self.size, k) in self.cache for k in range(n, n + count)):
                    continue

            def go(sig=sig, docs=docs, n=n, count=count, job=job):
                try:
                    self._render(sig, docs, n, count)
                    self.notify()
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    pass                                # textul rămâne pentru cadrul exact de la pauză
                finally:
                    self.asked.pop(job, None)

            self.asked[job] = f = self.pool.submit(go)
            if f.done():
                self.asked.pop(job, None)

    def _render(self, sig, docs, n, count):
        W, H = self.size
        chain = []
        for i, d in enumerate(docs):
            f = self.dir / f"{sig}_{i}.ass"
            if not f.exists():
                tmp = f.with_name(f"{f.name}.{threading.get_ident()}")
                tmp.write_text(d, encoding="utf-8")
                tmp.replace(f)
            chain.append(f"ass=filename={f.name}:fontsdir={self.fonts}")
        # `ass=alpha=1` ridică alfa la pătrat; din același text pe negru și pe alb iese transparența exactă
        one = f"setpts=PTS+{n / self.fps:.6f}/TB,format=yuv444p,{','.join(chain)},format=rgb24"
        r = subprocess.run([ffmpeg_bin(), "-v", "error", "-nostdin", *(x for c in ("black", "white") for x in ("-f", "lavfi", "-i", f"color=c={c}:s={W}x{H}:r={self.fps:g}")),
                            "-filter_complex", f"[0:v]{one}[a];[1:v]{one}[b];[a][b]vstack,setpts=PTS-STARTPTS[o]", "-map", "[o]", "-frames:v", str(count),
                            "-f", "rawvideo", "-"], capture_output=True, cwd=self.dir, timeout=60)
        if r.returncode:
            raise RuntimeError(r.stderr.decode(errors="replace")[-300:])
        last_raw, last = None, None
        for k, img in enumerate(np.frombuffer(r.stdout, np.uint8).reshape(-1, 2, H, W, 3)):
            if last_raw is None or not np.array_equal(img, last_raw):
                last_raw, last = img, self._crop(img)
            with self.lock:
                self.cache[(sig, (W, H), n + k)] = last
                self.cache.move_to_end((sig, (W, H), n + k))
        with self.lock:
            size = {id(v): v[2].nbytes for v in self.cache.values() if v}
            total = sum(size.values())
            while total > 160e6 and len(self.cache) > 60:
                _, v = self.cache.popitem(last=False)
                if v and not any(w is v for w in self.cache.values()):
                    total -= v[2].nbytes

    @staticmethod
    def _crop(pair):
        dark, light = pair
        a = 255 - (light[..., 1].astype(np.int16) - dark[..., 1]).clip(0, 255).astype(np.uint8)
        ys, xs = np.flatnonzero(a.any(1)), np.flatnonzero(a.any(0))
        if not len(ys):
            return None
        y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
        al = a[y0:y1, x0:x1, None]
        rgb = dark[y0:y1, x0:x1] * (255.0 / np.maximum(al, 1))
        return int(x0), int(y0), np.concatenate([rgb.clip(0, 255).astype(np.uint8), al], -1)


# ---------------- Render Cache ----------------
@dataclass
class Piece:
    kind: str            # "clip", "broll", "trans"
    id: str
    a: float             # timp de montaj
    b: float
    path: Path
    tl: Timeline         # ce se randează
    lead: float = 0.0    # secunde din fișier înaintea lui `a`


def heavy_clip(c: Clip) -> bool:
    """Are ceva ce viewerul nu calculează live (culoarea și transformarea sunt live)."""
    pv = c.privacy
    return bool((c.fusion and len(c.fusion.nodes) > 2) or any(n.on for n in c.ofx) or c.fx or c.fx_chain or c.bg or c.split or c.animate
                or c.keys or c.anim or (pv and (pv.boxes or pv.faces)) or c.retouch or c.denoise or c.sharpen)


def _bare(c: Clip) -> Clip:
    return c.model_copy(update={"nodes": None, "xf": None, "transition": None, "volume_db": 0.0, "vol_anim": [], "pan": 0.0,
                                "fade_in": 0.0, "fade_out": 0.0, "vin": 0.0, "vout": 0.0, "off": False})


def _slice(tl: Timeline, top) -> Timeline:
    """Ce e sub Adjustment Clip-ul `top`, cu tot cu el, pornit de la 0: V1, clipurile și titlurile de pe pistele de dedesubt."""
    a, b = top.start, min(top.end, tl.duration)
    sub = _solo_timeline(tl, tl.clips[0]).model_copy(update={"clips": [c.model_copy(deep=True) for c in tl.clips], "mix": {} if tl.shown("V1") else {"V1": {"off": True}}})
    end = sub.duration
    if b < end - .02:
        sub.remove_range(b, end)
    if a > .02:
        sub.remove_range(0, a)
    if sub.clips:
        sub.clips[0].transition = None
    rows = []
    stack = tl.stack()
    for x in stack[:next(k for k, q in enumerate(stack) if q.id == top.id) + 1]:
        if x.end <= a + .02 or x.start >= b - .02:
            continue
        cut = max(a - x.start, 0)
        rows.append(x.model_copy(update={"start": round(max(x.start - a, 0), 4), "src_in": round(x.src_in + cut, 4), "duration": round(min(x.end, b) - max(x.start, a), 4)}))
    sub.broll = rows
    for n, titles in tl.under().items():
        for x in titles if n < top.track else ():
            if x.end > a + .02 and x.start < b - .02:
                cut = max(a - x.start, 0)
                sub.texts = [*sub.texts, x.model_copy(update={"start": round(max(x.start - a, 0), 4), "end": round(min(x.end, b) - a, 4), "vin": 0.0, "vout": 0.0,
                                                              "keys": {k: [{**r, "t": r["t"] - cut} for r in q] for k, q in x.moving().items()}})]
    return sub


class Cache:
    """Bucățile de montaj randate în fundal. Cheia = tot ce schimbă imaginea bucății."""

    def __init__(self, project, notify=lambda: None):
        self.p, self.notify = project, notify
        self.dir = project.dir / "cache" / "app" / "render"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.pieces: list[Piece] = []
        self.failed: dict[str, str] = {}
        self.pool, self.busy, self.closed, self.near = ThreadPoolExecutor(1, "vedit-cache"), False, False, 0.0
        self.ready: set[str] = {f.name for f in self.dir.glob("*.mp4")}

    def close(self):
        self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _path(self, sub: Timeline) -> Path:
        s = self.p.s
        files = []
        for c in sub.clips:
            for aid in sorted({c.asset, c.angle} - {None}):
                m = s.assets.get(aid)
                if m:
                    try:
                        st = Path(sub.stabilized.get(aid, m.path)).stat()
                        files.append([aid, m.path, st.st_size, int(st.st_mtime)])
                    except OSError:
                        files.append([aid, m.path])
        data = [[{**c.model_dump(mode="json"), "id": ""} for c in sub.clips], sub.width, sub.height, sub.fps, sub.fill, files,
                *[{k: v.model_dump(mode="json") if hasattr(v, "model_dump") else v for k, v in d.items() if k in {f[0] for f in files}}
                  for d in (sub.grades, sub.inputs, sub.stabilized, sub.mattes, sub.face_masks, sub.skin_masks)]]
        if sub.texts:
            data.append([x.model_dump(mode="json") for x in sub.texts])
        if sub.broll:
            data.append([[b.model_dump(mode="json") for b in sub.broll], {k: [m.path, m.duration] for b in sub.broll if (m := s.assets.get(b.asset)) for k in (b.asset,)}, sub.mix])
        return self.dir / f"{hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:20]}.mp4"

    def _add(self, out, kind, i, a, b, sub, lead=0.0):
        out.append(Piece(kind, i, a, b, self._path(sub), sub, lead))

    def plan(self, tl: Timeline) -> None:
        out: list[Piece] = []
        starts = tl.starts()
        for k, (c, s) in enumerate(zip(tl.clips, starts)):
            if c.off or not tl.shown("V1"):
                continue
            if heavy_clip(c):
                b = _bare(c)
                whole = c.ramp() or c.freeze or c.fx or c.fx_chain or c.bg or c.split or c.animate or c.keys or c.anim
                n = 1 if whole else max(1, int(np.ceil(c.duration / PIECE)))
                span = (c.src_out - c.src_in) / n
                for j in range(n):
                    x = b if n == 1 else b.model_copy(update={"src_in": round(c.src_in + j * span, 4), "src_out": round(c.src_in + (j + 1) * span, 4)})
                    self._add(out, "clip", c.id, s + c.duration * j / n, s + c.duration * (j + 1) / n, _solo_timeline(tl, x))
            tr = c.transition
            if k and tr:
                left, d = tl.clips[k - 1], tr.duration
                lead = 0.0
                if not (left.ramp() or left.freeze):       # din clipul de dinainte intră doar coada
                    keep = min(left.body, d + .2)
                    lead = keep - d
                    left = left.model_copy(update={"src_in": round(left.src_out - keep * left.speed, 4)})
                else:
                    lead = left.duration - d
                right = c
                if not (c.ramp() or c.freeze):
                    right = c.model_copy(update={"src_out": round(c.src_in + min(c.body, d + .2) * c.speed, 4)})
                left = left.model_copy(update={"transition": None})
                sub = _solo_timeline(tl, left).model_copy(update={"clips": [left, right]})
                self._add(out, "trans", c.id, s, s + d, sub, lead)
        for b in tl.broll:
            if b.adjust or b.off or not (b.nodes or any(n.on for n in b.ofx)) or not tl.shown(f"V{b.track}") or b.frame:
                continue
            m = self.p.s.assets.get(b.asset)
            if not m:
                continue
            x = Clip(id=b.id, asset=b.asset, src_in=b.src_in, src_out=round(b.src_in + b.duration, 4), ofx=b.ofx, nodes=b.nodes, crop=b.crop if b.mode == "full" else Crop())
            sub = _solo_timeline(tl, x)
            if b.mode == "pip":
                sub = sub.model_copy(update={"width": _even(tl.width), "height": _even(tl.width * m.height / max(m.width, 1))})
            self._add(out, "broll", b.id, b.start, b.end, sub)
        for b in tl.broll:
            if b.adjust and not b.off and tl.shown(f"V{b.track}") and tl.shown("V1") and self._baked(tl, b, starts):
                self._add(out, "adjust", b.id, b.start, min(b.end, tl.duration), _slice(tl, b))
        self.pieces = out

    @staticmethod
    def _baked(tl, b, starts) -> bool:
        """Viewerul știe singur culoarea și transformarea unui Adjustment Clip; efectele, sau B-roll-ul și tranzițiile de sub el, nu."""
        if any(n.on for n in b.ofx):
            return True
        if not b.nodes and not _xf_on(b.look):
            return False
        if b.nodes and b.look and "opacity" in {k for d in b.look.live() for k in d}:       # culoarea intră treptat
            return True
        cross = lambda a, e: a < b.end and e > b.start  # noqa: E731
        stack = tl.stack()
        below = stack[:next(k for k, q in enumerate(stack) if q.id == b.id)]
        return any(cross(x.start, x.end) for x in below) or any(cross(x.start, x.end) for n, rows in tl.under().items() if n < b.track for x in rows) or \
            any(c.transition and cross(s, s + c.transition.duration) for c, s in zip(tl.clips, starts))

    def state(self) -> list[tuple[float, float, bool]]:
        """(de la, până la, gata) pentru linia de deasupra timeline-ului."""
        return [(q.a, q.b, q.path.name in self.ready) for q in self.pieces]

    def missing(self) -> int:
        return sum(q.path.name not in self.ready and q.path.name not in self.failed for q in self.pieces)

    def find(self, kind: str, i: str, t: float) -> tuple[str, float] | None:
        for q in self.pieces:
            if q.kind == kind and q.id == i and q.a - 1e-6 <= t < q.b + 1e-6 and q.path.name in self.ready:
                return str(q.path), t - q.a + q.lead
        return None

    def clear(self) -> int:
        """Șterge bucățile randate (se fac la loc când e nevoie)."""
        files = list(self.dir.glob("*.mp4"))
        for f in files:
            f.unlink(missing_ok=True)
        self.ready.clear()
        self.failed.clear()
        return len(files)

    def start(self, near: float = 0.0) -> None:
        """Randează ce lipsește, întâi lângă playhead."""
        self.near = near
        if self.busy or self.closed or not self.missing():
            return
        self.busy = True
        self.pool.submit(self._work)

    def _work(self):
        try:
            while not self.closed:
                todo = [q for q in self.pieces if q.path.name not in self.ready and q.path.name not in self.failed]
                if not todo:
                    break
                q = min(todo, key=lambda q: 0 if q.a <= self.near < q.b else abs(q.a - self.near))
                try:
                    self._make(q)
                    self.ready.add(q.path.name)
                except Exception as e:  # noqa: BLE001 - bucata rămâne roșie, cu motivul în bara de jos
                    self.failed[q.path.name] = str(e).strip().splitlines()[-1][:200] if str(e).strip() else type(e).__name__
                if not self.closed:
                    self.notify()
        finally:
            self.busy = False

    def _make(self, q: Piece):
        wd = tempfile.mkdtemp(prefix="vedit_cache_")
        try:
            args, cwd = build_command(q.tl, self.p.s.assets, "out.mp4", preview=True, workdir=wd, video_only=True)
            tmp = q.path.with_suffix(".part.mp4")
            run([*args[:-1], "-g", "12", "-bf", "0", str(tmp)], cwd=cwd, timeout=1800)
            tmp.replace(q.path)
        finally:
            shutil.rmtree(wd, ignore_errors=True)


__all__ = ["Text", "Cache", "Piece", "heavy_clip", "_xf_on"]
