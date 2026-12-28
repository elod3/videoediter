"""Operațiile de montaj făcute cu mouse-ul. Toate trec prin Project.edit(): undo, ripple, salvare atomică."""
from __future__ import annotations

import copy

MIN = 0.1


def _new(tl) -> str:
    used, n = {c.id for c in tl.clips}, len(tl.clips)
    while f"c{n}" in used:
        n += 1
    return f"c{n}"


def _snap(tl, t):
    return round(t * tl.fps) / tl.fps


def index(tl, cid):
    return next(i for i, c in enumerate(tl.clips) if c.id == cid)


def split(p, t: float) -> str | None:
    """Lama: taie clipul V1 de la timpul t. Întoarce id-ul bucății din dreapta."""
    t = _snap(p.tl, t)
    for i, (c, s) in enumerate(zip(p.tl.clips, p.tl.starts())):
        if s < t < s + c.body:
            x = c.src_at(t - s)
            if x - c.src_in < MIN or c.src_out - x < MIN:
                return None
            with p.edit() as tl:
                left = tl.clips[i]
                if left.speed_to is not None and not left.ramp_span:
                    left.ramp_span = [left.src_in, left.src_out]
                right = left.model_copy(deep=True, update={"id": _new(tl), "src_in": round(x, 4), "transition": None})
                left.src_out, left.freeze = round(x, 4), 0.0
                tl.clips.insert(i + 1, right)
            return right.id
    return None


def delete(p, kind: str, i: str) -> None:
    with p.edit() as tl:
        if kind == "clip":
            tl.clips = [c for c in tl.clips if c.id != i]
            if tl.clips:
                tl.clips[0].transition = None
        elif kind == "broll":
            tl.broll = [b for b in tl.broll if b.id != i]


def trim(p, cid: str, edge: str, dt: float) -> None:
    """Mută un capăt al clipului cu `dt` secunde de montaj; restul montajului se strânge sau se lărgește."""
    with p.edit() as tl:
        c = tl.clips[index(tl, cid)]
        dur = p.s.assets[c.asset].duration or c.src_out
        if edge == "in":
            c.src_in = round(min(max(c.src_in + dt * c.speed, 0), c.src_out - MIN), 4)
        else:
            c.src_out = round(max(min(c.src_out + dt * c.speed, dur), c.src_in + MIN), 4)


def move(p, cid: str, to: int) -> None:
    with p.edit() as tl:
        i = index(tl, cid)
        c = tl.clips.pop(i)
        tl.clips.insert(to - 1 if to > i else to, c)
        tl.clips[0].transition = None


def broll_change(p, bid: str, start: float | None = None, edge: str = "", dt: float = 0.0) -> None:
    with p.edit() as tl:
        b = next(b for b in tl.broll if b.id == bid)
        dur = p.s.assets[b.asset].duration or 1e9
        if start is not None:
            b.start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
        elif edge == "in":
            d = min(max(dt, -b.src_in, -b.start), b.duration - MIN)
            b.src_in, b.start, b.duration = round(b.src_in + d, 4), round(b.start + d, 4), round(b.duration - d, 4)
        else:
            b.duration = round(max(MIN, min(b.duration + dt, dur - b.src_in)), 4)


def _span(p, aid, src_in, src_out):
    """Bucata din fișier care intră în montaj; pozele (clip fix lung) intră cu 5 secunde, ca în Resolve."""
    m = p.s.assets[aid]
    end = min(m.duration, 5.0) if p.s.meta.get(aid, {}).get("source") == "image" else m.duration
    a, b = max(0.0, src_in or 0.0), min(end if src_out is None else src_out, m.duration)
    if b - a < MIN:
        raise ValueError("bucata aleasă e prea scurtă")
    return round(a, 4), round(b, 4)


def append(p, aid: str, at: float | None = None, src_in: float | None = None, src_out: float | None = None) -> str:
    """Pune un fișier pe V1: la final sau la tăietura cea mai apropiată de `at`."""
    m = p.s.assets[aid]
    if not m.has_video:
        raise ValueError("doar fișierele video merg pe V1; sunetul se trage pe A2")
    a, b = _span(p, aid, src_in, src_out)
    with p.edit() as tl:
        from ..timeline import Clip

        marks = [*tl.starts(), tl.duration]
        i = len(tl.clips) if at is None else min(range(len(marks)), key=lambda k: abs(marks[k] - at))
        c = Clip(id=_new(tl), asset=aid, src_in=a, src_out=b)
        tl.clips.insert(i, c)
        tl.clips[0].transition = None
    return c.id


def _broll(tl, aid, src_in, start, dur, **kw):
    from ..timeline import BRoll

    used, n = {b.id for b in tl.broll}, len(tl.broll)
    while f"b{n}" in used:
        n += 1
    start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
    tl.broll.append(BRoll(id=f"b{n}", asset=aid, src_in=src_in, start=start, duration=round(min(dur, tl.duration - start), 4), **kw))
    return f"b{n}"


def place(p, aid: str, at: float, src_in: float | None = None, src_out: float | None = None) -> str:
    """Place on Top: fișierul intră pe V2, peste montaj, de la timpul `at`."""
    if not p.s.assets[aid].has_video:
        raise ValueError("doar fișierele video merg pe V2")
    if not p.tl.clips:
        return append(p, aid, None, src_in, src_out)
    a, b = _span(p, aid, src_in, src_out)
    with p.edit() as tl:
        return _broll(tl, aid, a, _snap(tl, at), b - a)


def lift(p, cid: str, at: float) -> str:
    """Clipul de pe V1 urcă pe V2; restul montajului se strânge."""
    if len(p.tl.clips) < 2:
        raise ValueError("pe V1 trebuie să rămână cel puțin un clip")
    with p.edit() as tl:
        c = tl.clips.pop(index(tl, cid))
        tl.clips[0].transition = None
        return _broll(tl, c.asset, c.src_in, _snap(tl, at), c.src_out - c.src_in, crop=c.crop)


def lower(p, bid: str, at: float) -> str:
    """Clipul de pe V2 coboară pe V1, la tăietura cea mai apropiată."""
    from ..timeline import Clip

    with p.edit() as tl:
        b = next(b for b in tl.broll if b.id == bid)
        marks = [*tl.starts(), tl.duration]
        i = min(range(len(marks)), key=lambda k: abs(marks[k] - at))
        tl.broll.remove(b)
        c = Clip(id=_new(tl), asset=b.asset, src_in=b.src_in, src_out=round(b.src_in + b.duration, 4), crop=b.crop)
        tl.clips.insert(i, c)
        tl.clips[0].transition = None
    return c.id


def patch(p, cid: str, crop: dict | None = None, **kw) -> None:
    with p.edit() as tl:
        i = index(tl, cid)
        c = tl.clips[i]
        if crop:
            kw["crop"] = c.crop.model_copy(update=crop)
        tl.clips[i] = type(c).model_validate({**c.model_dump(), **{k: v.model_dump() if hasattr(v, "model_dump") else v
                                                                  for k, v in kw.items()}})


def set_nodes(p, graphs: dict[str, dict | None]) -> None:
    """Grafurile de culoare ale unor clipuri (None = fără noduri)."""
    from ..timeline import NodeGraph

    with p.edit() as tl:
        for c in tl.clips:
            if c.id in graphs:
                g = graphs[c.id]
                c.nodes = NodeGraph.model_validate(copy.deepcopy(g)) if g else None
