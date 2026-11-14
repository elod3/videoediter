"""Planificarea încadrării automate: fețe detectate -> segmente cu (cx, cy) stabile.

Stilul e cel de "cameraman virtual" cu tăieturi, nu panoramare continuă: fiecare segment are
încadrare fixă, iar când subiectul se mută semnificativ (sau se schimbă scena) clipul e împărțit.
Asta arată natural pe jump-cut-uri și nu produce "tremurat".
"""
from __future__ import annotations

from statistics import median
from typing import Callable

from pydantic import BaseModel

from .faces import Face

HEADROOM = 0.10  # fața stă ~10% din înălțimea crop-ului deasupra centrului
OUT = 0.4        # centrul feței la peste 40% din lățimea crop-ului de centru = fața iese (parțial) din cadru
MIN_KEEP = 0.25  # un segment scurt în care altfel fața ar ieși din cadru rămâne tăietură de la atâtea secunde


class Segment(BaseModel):
    t0: float
    t1: float
    cx: float = 0.5
    cy: float = 0.5
    faces: int = 0
    flag: str = ""  # "" | "wide" (fețele nu încap împreună) | "no_face"


def crop_fraction(src_w: int, src_h: int, out_w: int, out_h: int, zoom: float = 1.0) -> tuple[float, float]:
    """Ce fracție din lățimea/înălțimea sursei acoperă crop-ul (aceeași logică ca render.crop_box)."""
    ar = out_w / out_h
    if src_w / src_h > ar:
        cw, ch = src_h * ar, src_h
    else:
        cw, ch = src_w, src_w / ar
    z = max(zoom, 1.0)
    return min(cw / z / src_w, 1.0), min(ch / z / src_h, 1.0)


def target(faces: list[Face], cwf: float, chf: float) -> tuple[float, float, int, bool] | None:
    """Unde ar trebui centrat crop-ul pentru un cadru: (cx, cy, nr_fețe, wide)."""
    if not faces:
        return None
    big = max(faces, key=lambda f: f.area)
    group = [f for f in faces if f.area >= 0.35 * big.area]  # ignoră fețele mici din fundal
    left, right = min(f.x for f in group), max(f.x + f.w for f in group)
    if right - left <= cwf * 0.9:
        cx, fcy, wide = (left + right) / 2, median(f.cy for f in group), False
    else:
        cx, fcy, wide = big.cx, big.cy, True
    return cx, fcy + chf * HEADROOM, len(group), wide


def plan(samples: list[tuple[float, list[Face]]], t0: float, t1: float, cwf: float, chf: float, *,
         split: bool = True, shift: float = 0.25, persist: int = 2, min_seg: float = 1.0,
         scene_cuts: list[float] | None = None,
         refine: Callable[[float, float, float, float], float] | None = None) -> list[Segment]:
    """refine(prev_t, cur_t, cx_vechi, cx_nou) -> momentul exact al schimbării (caută cadre mai dese)."""
    pts = [(t, target(fs, cwf, chf)) for t, fs in samples if t0 - 1e-6 <= t < t1]
    if not any(p for _, p in pts):
        return [Segment(t0=t0, t1=t1, flag="no_face")]
    # completează cadrele fără față cu vecinul cel mai apropiat (înainte, apoi înapoi)
    detected = [p is not None for _, p in pts]
    last = None
    filled = []
    for t, p in pts:
        last = p or last
        filled.append((t, last))
    first = next(p for _, p in filled if p)
    filled = [(t, p or first) for t, p in filled]

    cx = [p[0] for _, p in filled]
    thr = shift * cwf
    groups: list[list[int]] = [[0]]
    for j in range(1, len(filled)):
        anchor = median(cx[k] for k in groups[-1])
        run = range(j, min(len(filled), j + persist))
        # la coada clipului rămân mai puține eșantioane decât `persist`: mutarea contează doar dacă fața ar ieși
        tail_out = len(run) < persist and all(abs(cx[k] - anchor) > OUT * cwf for k in run)
        if split and (len(run) == persist or tail_out) and all(abs(cx[k] - anchor) > thr for k in run):
            groups.append([j])
        else:
            groups[-1].append(j)

    # limite de segment: la tăietura de scenă dacă există una între eșantioane, altfel la mijloc
    bounds = [t0]
    for gi, g in enumerate(groups[1:], 1):
        prev_t, cur_t = filled[g[0] - 1][0], filled[g[0]][0]
        cuts = [c for c in (scene_cuts or []) if prev_t < c <= cur_t]
        if cuts:
            b = cuts[0]
        elif refine:
            b = refine(prev_t, cur_t, median(cx[k] for k in groups[gi - 1]), median(cx[k] for k in g))
        else:
            b = (prev_t + cur_t) / 2
        bounds.append(round(b, 3))
    bounds.append(t1)

    segs = []
    for i, g in enumerate(groups):
        ps = [filled[k][1] for k in g]
        segs.append(Segment(
            t0=bounds[i], t1=bounds[i + 1],
            cx=round(median(p[0] for p in ps), 3), cy=round(median(p[1] for p in ps), 3),
            faces=max(p[2] for p in ps),
            flag="no_face" if not any(detected[k] for k in g)
            else "wide" if sum(p[3] for p in ps) * 2 > len(ps) else "",
        ))
    # segmentele prea scurte arată ca un glitch => lipește-le de vecin
    # ...dar nu la coadă, când lipirea ar scoate fața din cadru: vorbitorul se mută în ultima jumătate de secundă și
    # nu mai revine în clipul ăsta (la mijloc, o abatere scurtă e de obicei o aplecare, iar omul se întoarce)
    merged: list[Segment] = []
    for s in segs:
        if merged and (s.t1 - s.t0 < min_seg or merged[-1].t1 - merged[-1].t0 < min_seg):
            a, b = merged[-1], s
            keep, lost = (a, b) if a.t1 - a.t0 >= b.t1 - b.t0 else (b, a)
            dx = abs(keep.cx - lost.cx)
            if s is segs[-1] and dx > OUT * cwf and lost.flag != "no_face":
                if lost.t1 - lost.t0 >= MIN_KEEP:   # tăietura scurtă e mai puțin rea decât un cadru fără om
                    merged.append(s)
                    continue
                if dx <= 0.8 * cwf:                 # prea scurt pentru tăietură: cadrul le cuprinde pe amândouă
                    w = (lost.t1 - lost.t0) / (a.t1 - a.t0 + b.t1 - b.t0)
                    mid = keep.cx + (lost.cx - keep.cx) * max(w, 1 - OUT * cwf / dx)
                    keep = keep.model_copy(update={"cx": round(mid, 3)})
            merged[-1] = keep.model_copy(update={"t0": a.t0, "t1": b.t1})
        else:
            merged.append(s)
    return merged


def zoom_for_face(samples, seg: Segment, cwf: float, chf: float, target: float, max_zoom: float = 2.0) -> float | None:
    """Zoom that makes the framed face `target` of the output height (0.10-0.16 = a talking close-up on a phone).
    The face is the one nearest the segment's centre, median over the segment. Never past `max_zoom`, which the
    caller sets so the crop is not upscaled (4K source -> 1080 output: 2x). None when no face is found."""
    hs = []
    for t, faces in samples:
        if not (seg.t0 <= t <= seg.t1) or not faces:
            continue
        if cwf >= 1.0:   # no window yet (estimate for the whole clip): every face counts
            hs += [f.h for f in faces]
            continue
        f = min(faces, key=lambda f: abs(f.x + f.w / 2 - seg.cx) + abs(f.y + f.h / 2 - seg.cy))
        if abs(f.x + f.w / 2 - seg.cx) <= cwf / 2:
            hs.append(f.h)
    if not hs:
        return None
    hs.sort()
    h = hs[len(hs) // 2]
    z = target * chf / max(h, 1e-3)
    return round(min(max(z, 1.0), max(max_zoom, 1.0)), 3)
