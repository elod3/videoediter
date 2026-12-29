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
                left.fade_out = right.fade_in = left.vout = right.vin = 0.0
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
        b = next(b for b in (*tl.broll, *tl.audio) if b.id == bid)
        adjust, v = getattr(b, "adjust", False), getattr(b, "speed", 1.0)
        dur = 1e9 if adjust else p.s.assets[b.asset].duration or 1e9
        if start is not None:
            b.start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
        elif edge == "in":
            if adjust and dt < -b.src_in:                 # fără fișier nu există „început”: cheile se mută la dreapta
                _shift(b, k := -b.src_in - max(dt, -b.start))
                b.src_in += k
            d = min(max(dt, -b.src_in / v, -b.start), b.duration - MIN)
            b.src_in, b.start, b.duration = round(b.src_in + d * v, 4), round(b.start + d, 4), round(b.duration - d, 4)
        else:
            b.duration = round(max(MIN, min(b.duration + dt, (dur - b.src_in) / v)), 4)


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


def _id(rows, k: str) -> str:
    used, n = {x.id for x in rows}, len(rows)
    while f"{k}{n}" in used:
        n += 1
    return f"{k}{n}"


def _broll(tl, aid, src_in, start, dur, track=None, **kw):
    """Un clip peste V1. `track`: pista pe care l-ai lăsat (ce era acolo se taie, ca în Resolve); None = prima liberă."""
    from ..timeline import BRoll

    start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
    dur = round(min(dur, tl.duration - start), 4)
    if track is None:
        track = _free(tl, start, start + dur)
    else:
        _carve(tl, track, start, start + dur)
    x = BRoll(id=_id(tl.broll, "b"), asset=aid, src_in=src_in, start=start, duration=dur, track=track, **kw)
    tl.broll.append(x)
    return x.id


# ---------------- piste ----------------
def _free(tl, a: float, b: float) -> int:
    """Cea mai de jos pistă video liberă, deasupra clipurilor peste care cade."""
    hit = lambda rows: {tl.level(x) for x in rows if x.start < b - 1e-6 and a < x.end - 1e-6}  # noqa: E731
    n = max(hit(tl.broll), default=1) + 1
    while n in hit(tl.texts):
        n += 1
    return n


def _piece(kind, x, a: float, b: float):
    """Bucata [a, b] (timp de montaj) dintr-un clip de peste V1, un titlu sau un clip de sunet."""
    d, cut, y = a - x.start, b < x.end - 1e-6, x.model_copy(deep=True)
    if kind == "title":
        y.start, y.end = round(a, 4), round(b, 4)
        if d > 1e-6:
            y.keys = {k: [{**r, "t": round(r["t"] - d, 3)} for r in rows if r["t"] - d >= -1e-6] or [{**rows[-1], "t": 0.0}] for k, rows in x.keys.items()}
    else:
        y.start, y.duration, y.src_in = round(a, 4), round(b - a, 4), round(x.src_in + d * getattr(x, "speed", 1.0), 4)
    for k, gone in zip(("fade_in", "fade_out") if kind == "audio" else ("vin", "vout"), (d > 1e-6, cut)):
        if gone:
            setattr(y, k, 0.0)
    return y


def _rows(tl, sound: bool):
    return (("audio", "audio"),) if sound else (("broll", "broll"), ("title", "texts"))


def _carve(tl, track: int, a: float, b: float, keep=(), sound: bool = False) -> None:
    """Eliberează [a, b] pe o pistă: ce era acolo se scurtează, se desparte sau dispare."""
    for kind, name in _rows(tl, sound):
        out = []
        for x in getattr(tl, name):
            on = (x.track if sound else tl.level(x)) == track
            if not on or x.id in keep or x.end <= a + 1e-6 or x.start >= b - 1e-6:
                out.append(x)
                continue
            left = a - x.start >= MIN
            if left:
                out.append(_piece(kind, x, x.start, a))
            if x.end - b >= MIN:
                y = _piece(kind, x, b, x.end)
                if left:
                    y.id = _tid(tl) if kind == "title" else _id([*getattr(tl, name), *out], kind[0] if kind == "broll" else "u")
                out.append(y)
        setattr(tl, name, out)


def _tidy(tl) -> None:
    """Butoanele unei piste care a dispărut nu rămân pentru următoarea cu același număr."""
    top, free = tl.top(), {f"A{x.track}" for x in tl.audio}
    tl.mix = {k: v for k, v in tl.mix.items() if not (k[1:].isdigit() and (k[0] == "V" and int(k[1:]) > top or k[0] == "A" and int(k[1:]) > 4 and k not in free))}


def _overlap(tl, x, sound: bool) -> set[str]:
    """Ce era deja suprapus cu `x` pe pista lui (așa le pune agentul uneori): mutarea nu le taie."""
    return {y.id for _, n in _rows(tl, sound) for y in getattr(tl, n) if (y.track == x.track if sound else tl.level(y) == tl.level(x)) and y.start < x.end and x.start < y.end}


def arrange(p, kind: str, i: str, start: float, track: int | None = None) -> None:
    """Un element tras pe timeline: la timpul `start`, pe pista `track`. Ce era acolo se taie, ca în Resolve."""
    with p.edit() as tl:
        if kind in ("graphic", "motion"):
            x = next(x for x in (tl.graphics if kind == "graphic" else tl.motion) if x.id == i)
            d = min(max(start, 0), max(tl.duration - MIN, 0)) - x.start
            x.start, x.end = round(x.start + d, 4), round(x.end + d, 4)
            return
        sound = kind == "audio"
        x = next(x for x in {"broll": tl.broll, "title": tl.texts, "audio": tl.audio}[kind] if x.id == i)
        now = x.track if sound else tl.level(x)
        keep = {x.id} | (_overlap(tl, x, sound) if track in (None, now) else set())
        d = x.end - x.start
        x.start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
        if kind == "title":
            x.end = round(min(x.start + d, tl.duration), 4)
        if track is not None and track != now:
            x.track = track
        _carve(tl, track or now, x.start, x.end, keep, sound)
        _tidy(tl)


def move_many(p, items: list[tuple[str, str]], dt: float, dv: int = 0) -> None:
    """Tot ce e ales, afară de V1, se mută împreună cu `dt` secunde și `dv` piste."""
    from .params import find

    with p.edit() as tl:
        rows = [(k, x) for k, i in items if k in ("broll", "title", "audio") and (x := find(tl, k, i))]
        if not rows:
            return
        dt = max(dt, -min(x.start for _, x in rows))
        low = min((tl.level(x) for k, x in rows if k != "audio"), default=2)
        lows = min((x.track for k, x in rows if k == "audio"), default=5)
        ids = {x.id for _, x in rows}
        for k, x in rows:
            d = x.end - x.start
            x.start = round(min(x.start + dt, max(tl.duration - MIN, 0)), 4)
            if k == "title":
                x.end = round(min(x.start + d, tl.duration), 4)
            if dv:
                x.track = x.track - min(dv, lows - 5) if k == "audio" else tl.level(x) + max(dv, 2 - low)
        for k, x in rows:
            _carve(tl, x.track if k == "audio" else tl.level(x), x.start, x.end, ids, k == "audio")
        _tidy(tl)


def cut_at(p, items: list[tuple[str, str]], t: float) -> list[tuple[str, str]]:
    """Lama pe orice altceva decât V1. Întoarce bucățile din dreapta."""
    from .params import find

    out = []
    with p.edit() as tl:
        t = _snap(tl, t)
        for kind, i in items:
            x = find(tl, kind, i) if kind in ("broll", "title", "audio") else None
            if x is None or not x.start + MIN <= t <= x.end - MIN:
                continue
            rows = {"broll": tl.broll, "title": tl.texts, "audio": tl.audio}[kind]
            k = rows.index(x)
            a, b = _piece(kind, x, x.start, t), _piece(kind, x, t, x.end)
            b.id = _tid(tl) if kind == "title" else _id(rows, "b" if kind == "broll" else "u")
            rows[k:k + 1] = [a, b]
            out.append((kind, b.id))
    return out


# ---------------- sunet pe piste libere ----------------
def _audio(tl, aid, src_in, start, dur, track=None, **kw) -> str:
    from ..timeline import AudioClip

    start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
    dur = round(min(dur, tl.duration - start), 4)
    if track is None:
        track = max([4, *(x.track for x in tl.audio)]) + 1
    _carve(tl, track, start, start + dur, sound=True)
    x = AudioClip(id=_id(tl.audio, "u"), asset=aid, src_in=round(src_in, 4), start=start, duration=dur, track=track, **kw)
    tl.audio.append(x)
    return x.id


def audio_add(p, aid: str, at: float, src_in: float | None = None, src_out: float | None = None, track: int | None = None) -> str:
    """Un sunet pe o pistă liberă, la timpul `at`; fără `track` se face o pistă nouă."""
    if not p.s.assets[aid].has_audio:
        raise ValueError("fișierul n-are sunet")
    if not p.tl.clips:
        raise ValueError("pune întâi un clip pe Video 1; sunetul stă sub el")
    a, b = _span(p, aid, src_in, src_out)
    with p.edit() as tl:
        return _audio(tl, aid, a, _snap(tl, at), b - a, track)


def detach(p, cid: str, at: float, track: int | None = None) -> str:
    """Sunetul unui clip de pe V1 coboară pe o pistă a lui; imaginea rămâne pe loc, fără sunet."""
    if not p.s.assets[p.tl.clip(cid).asset].has_audio:
        raise ValueError("clipul n-are sunet")
    with p.edit() as tl:
        c = tl.clip(cid)
        if c.volume_db <= -90 and not c.vol_anim:
            raise ValueError("sunetul clipului e deja pe altă pistă sau e oprit")
        i = _audio(tl, c.asset, c.src_in, at, c.body, track, speed=min(max((c.src_out - c.src_in) / c.body, .25), 4), volume_db=max(c.volume_db, -90), vol_anim=copy.deepcopy(c.vol_anim),
                   pan=c.pan, fade_in=c.fade_in, fade_out=c.fade_out)
        c.volume_db, c.vol_anim, c.fade_in, c.fade_out = -100.0, [], 0.0, 0.0
    return i


def to_audio(p, kind: str, i: str, start: float, track: int | None = None) -> str:
    """Muzica, voice-over-ul sau un efect cu fișier devine un clip de sunet obișnuit, pe o pistă liberă."""
    with p.edit() as tl:
        if kind == "music":
            aid, a, db = tl.music.asset, tl.music.src_in, tl.music.volume_db
            tl.music = None
        elif kind == "voice":
            aid, a, db = tl.narration.asset, 0.0, tl.narration.volume_db
            tl.narration = None
        else:
            x = next(x for x in tl.sfx if x.id == i)
            aid, a, db = x.kind, 0.0, x.volume_db
            tl.sfx = [y for y in tl.sfx if y.id != i]
        if aid not in p.s.assets:
            raise ValueError("efectul ăsta e făcut de vedit, nu e un fișier; rămâne pe pista de efecte")
        return _audio(tl, aid, a, start, p.s.assets[aid].duration - a, track, volume_db=db)


def as_music(p, i: str) -> None:
    """Un clip de sunet devine muzica montajului: se repetă cât ține clipul și coboară singură sub voce."""
    from ..timeline import Music

    with p.edit() as tl:
        x = next(x for x in tl.audio if x.id == i)
        tl.audio = [y for y in tl.audio if y.id != i]
        tl.music = Music(asset=x.asset, volume_db=min(x.volume_db, -12), src_in=x.src_in)
        _tidy(tl)


def place(p, aid: str, at: float, src_in: float | None = None, src_out: float | None = None, track: int | None = None) -> str:
    """Place on Top: fișierul intră peste montaj, de la timpul `at`, pe pista `track` sau pe prima liberă."""
    if not p.s.assets[aid].has_video:
        raise ValueError("doar fișierele video merg pe V2")
    if not p.tl.clips:
        return append(p, aid, None, src_in, src_out)
    a, b = _span(p, aid, src_in, src_out)
    with p.edit() as tl:
        return _broll(tl, aid, a, _snap(tl, at), b - a, track)


def lift(p, cid: str, at: float, track: int | None = None) -> str:
    """Clipul de pe V1 urcă pe o pistă de deasupra, cu efectele și culoarea lui; restul montajului se strânge."""
    if len(p.tl.clips) < 2:
        raise ValueError("pe V1 trebuie să rămână cel puțin un clip")
    with p.edit() as tl:
        c = tl.clips.pop(index(tl, cid))
        tl.clips[0].transition = None
        return _broll(tl, c.asset, c.src_in, _snap(tl, at), c.src_out - c.src_in, track, crop=c.crop, xf=c.xf, ofx=c.ofx, nodes=c.nodes, vin=c.vin, vout=c.vout)


def adjustment(p, at: float, dur: float = 5.0, track: int | None = None) -> str:
    """Adjustment Clip: efectele, culoarea și transformarea lui se aplică pe tot ce e dedesubt."""
    with p.edit() as tl:
        if not tl.clips:
            raise ValueError("pune întâi un clip pe timeline; Adjustment Clip-ul stă peste el")
        at = _snap(tl, min(max(at, 0), tl.duration - MIN))
        return _broll(tl, "", 0.0, at, dur, track)


def lower(p, bid: str, at: float) -> str:
    """Clipul de pe V2 coboară pe V1, la tăietura cea mai apropiată."""
    from ..timeline import Clip

    with p.edit() as tl:
        b = next(b for b in tl.broll if b.id == bid)
        marks = [*tl.starts(), tl.duration]
        i = min(range(len(marks)), key=lambda k: abs(marks[k] - at))
        tl.broll.remove(b)
        c = Clip(id=_new(tl), asset=b.asset, src_in=b.src_in, src_out=round(b.src_in + b.duration, 4), crop=b.crop, xf=b.xf, ofx=b.ofx, nodes=b.nodes, vin=b.vin, vout=b.vout)
        tl.clips.insert(i, c)
        tl.clips[0].transition = None
        _tidy(tl)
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
        for c in [*tl.clips, *(b for b in tl.broll if b.adjust)]:
            if c.id in graphs:
                g = graphs[c.id]
                c.nodes = NodeGraph.model_validate(copy.deepcopy(g)) if g else None


# ---------------- parametri și keyframe-uri (vedit/app/params.py) ----------------
def param(p, fn: str, **kw) -> None:
    from . import params

    with p.edit() as tl:
        getattr(params, fn)(tl, **kw)


def section(p, kind: str, i: str, name: str, on: bool) -> None:
    """Comutatorul roșu al unei secțiuni din Inspector."""
    from ..timeline import Xform
    from .params import find

    with p.edit() as tl:
        x = find(tl, kind, i)
        f = x.xf or Xform()
        x.xf = f.model_copy(update={"off": sorted({*f.off} - {name} | (set() if on else {name}))})


def dynamic_zoom(p, kind: str, i: str, on: bool) -> None:
    from ..timeline import Xform
    from .params import find

    with p.edit() as tl:
        x = find(tl, kind, i)
        f = x.xf or Xform()
        a, b = (x.src_in, x.src_out) if kind == "clip" else (x.src_in, x.src_in + x.duration)
        rest = {k: v for k, v in f.anim.items() if k not in ("zoom_x", "zoom_y")}
        if on:
            z = [{"t": round(a, 3), "v": 1.0, "ease": "linear"}, {"t": round(b, 3), "v": 1.2, "ease": "linear"}]
            rest |= {"zoom_x": z, "zoom_y": [dict(r) for r in z]}
        x.xf = Xform(params=f.params, anim=rest, off=f.off)


def fields(p, kind: str, i: str, **kw) -> None:
    """Câmpuri simple ale unui element (pan, fade, blend, off, start, end...)."""
    from .params import find

    with p.edit() as tl:
        x = find(tl, kind, i)
        new = type(x).model_validate({**x.model_dump(), **kw})
        rows = {"clip": tl.clips, "broll": tl.broll, "title": tl.texts, "audio": tl.audio}[kind]
        rows[next(k for k, y in enumerate(rows) if y.id == i)] = new


# ---------------- efecte ----------------
def effect_add(p, kind: str, i: str, fx: str, params: dict | None = None) -> str:
    from ..timeline import Node
    from .params import find

    with p.edit() as tl:
        x = find(tl, kind, i)
        n = 1
        while any(q.id == f"e{n}" for q in x.ofx):
            n += 1
        x.ofx = [*x.ofx, Node(id=f"e{n}", type=fx, params=params or {})]
    return f"e{n}"


def effect_change(p, kind: str, i: str, node: str, what: str) -> None:
    """„toggle”, „up”, „down”, „delete” sau „reset” pe un efect."""
    from .params import find

    with p.edit() as tl:
        x = find(tl, kind, i)
        rows = list(x.ofx)
        k = next(k for k, n in enumerate(rows) if n.id == node)
        if what == "toggle":
            rows[k] = rows[k].model_copy(update={"on": not rows[k].on})
        elif what == "reset":
            rows[k] = rows[k].model_copy(update={"params": {}, "anim": {}})
        elif what == "delete":
            rows.pop(k)
        else:
            to = min(max(k + (1 if what == "down" else -1), 0), len(rows) - 1)
            rows.insert(to, rows.pop(k))
        x.ofx = rows


def set_fusion(p, cid: str, graph: dict | None) -> None:
    from ..timeline import NodeGraph

    with p.edit() as tl:
        tl.clip(cid).fusion = NodeGraph.model_validate(copy.deepcopy(graph)) if graph else None


# ---------------- tranziții ----------------
def handles(p, cid: str, dur: float) -> float:
    """Cât material de rezervă lipsește (secunde de montaj) pentru o tranziție care nu scurtează montajul."""
    tl = p.tl
    i = index(tl, cid)
    left, c = tl.clips[i - 1], tl.clips[i]
    spare = (p.s.assets[left.asset].duration - left.src_out) / left.speed + c.src_in / c.speed
    return max(0.0, dur - max(spare, 0))


def transition(p, cid: str, type: str | None = None, duration: float | None = None, trim: bool = False) -> None:
    """Pune, schimbă sau scoate (type=None) tranziția de la intrarea în clip.

    Montajul își păstrează lungimea: ce se suprapune vine din rezerva clipurilor. Cu `trim` (sau unde rezerva nu
    ajunge) clipurile intră una peste alta și montajul se scurtează, ca la „Trim Clips”."""
    from ..timeline import Transition

    with p.edit() as tl:
        i = index(tl, cid)
        if i == 0:
            raise ValueError("tranziția stă între două clipuri")
        left, c = tl.clips[i - 1], tl.clips[i]
        old = c.transition.duration if c.transition else 0.0
        if type is None and duration is None:
            new = 0.0
        else:
            new = duration if duration is not None else old or 1.0
            room = min(left.duration - (left.transition.duration if left.transition else 0), c.duration) - MIN + (old if not trim else 0)
            new = round(min(max(new, 2 / tl.fps), max(room, 2 / tl.fps)), 4)
        d = new - old
        if d > 0 and not trim:                       # rezerva: jumătate din stânga, jumătate din dreapta, restul de unde e
            sl = max((p.s.assets[left.asset].duration - left.src_out) / left.speed, 0)
            sr = max(c.src_in / c.speed, 0)
            a = min(max(d / 2, d - sr), sl)
            b = min(d - a, sr)
            left.src_out, c.src_in = round(left.src_out + a * left.speed, 4), round(c.src_in - b * c.speed, 4)
        elif d < 0:
            a = min(-d / 2, max(left.src_out - left.src_in - MIN, 0) / left.speed)
            left.src_out, c.src_in = round(left.src_out - a * left.speed, 4), round(c.src_in + (-d - a) * c.speed, 4)
        c.transition = Transition(type=type or (c.transition.type if c.transition else "fade"), duration=new) if new else None


def crossfade(p, cid: str, dur: float = .5) -> None:
    """Cross Fade doar pe sunet: clipul de dinainte coboară, cel de după urcă."""
    with p.edit() as tl:
        i = index(tl, cid)
        tl.clips[i].fade_in = round(min(dur, tl.clips[i].duration / 2), 3)
        if i:
            tl.clips[i - 1].fade_out = round(min(dur, tl.clips[i - 1].duration / 2), 3)


# ---------------- titluri ----------------
def new_title(name: str, text: str, style: dict, anim: dict | None, a: float, d: float, track: int):
    """Titlul din bibliotecă, `d` secunde de la `a`."""
    from ..timeline import TextOverlay

    return TextOverlay(start=a, end=round(a + d, 3), text=text, track=track, name=name, style=style,
                       keys={k: [{"t": round(f * d if 0 <= f <= 1 else f, 3), "v": v, "ease": e} for f, v, e in rows] for k, rows in (anim or {}).items()})


def title_add(p, at: float, name: str, text: str, style: dict, anim: dict | None = None, dur: float = 5.0, track: int | None = None) -> str:
    """Un titlu nou. `anim`: parametru -> [(fracție din durată, valoare, ease)]."""
    if not p.tl.clips:
        raise ValueError("pune întâi un clip pe Video 1; titlul stă peste el")
    with p.edit() as tl:
        a = _snap(tl, min(max(at, 0), max(tl.duration - .5, 0)))
        d = round(min(dur, tl.duration - a), 3)
        if track is None:                                  # Video 3 sau, dacă e ocupată ori acoperită, prima de deasupra
            busy = {tl.level(y) for y in (*tl.broll, *tl.texts) if y.start < a + d - 1e-6 and a < y.end - 1e-6}
            track = max(3, *(n + 1 for n in busy)) if busy else 3
        else:
            _carve(tl, track, a, a + d)
        x = new_title(name, text, style, anim, a, d, track)
        tl.texts = [*tl.texts, x]
    return x.id


def title_move(p, i: str, start: float | None = None, edge: str = "", dt: float = 0.0) -> None:
    with p.edit() as tl:
        x = next(x for x in tl.texts if x.id == i)
        d = x.end - x.start
        if start is not None:
            x.start = round(min(max(start, 0), max(tl.duration - MIN, 0)), 4)
            x.end = round(min(x.start + d, tl.duration), 4)
        elif edge == "in":
            a = round(min(max(x.start + dt, 0), x.end - MIN), 4)
            x.keys = {k: [{**r, "t": round(r["t"] - (a - x.start), 3)} for r in rows if r["t"] - (a - x.start) >= -1e-6] or
                      [{**rows[-1], "t": 0.0}] for k, rows in x.keys.items()}
            x.start = a
        else:
            x.end = round(max(min(x.end + dt, tl.duration), x.start + MIN), 4)


def convert_title(p, i: str) -> None:
    """Un text vechi (pus de agent) devine titlu cu toți parametrii din Inspector."""
    with p.edit() as tl:
        x = next(x for x in tl.texts if x.id == i)
        if x.style is None:
            s = {"font": "Archivo Black" if not tl.caption_font else tl.caption_font, "size": (x.size or .07) * 100 * min(tl.width, tl.height) / tl.height,
                 "x": x.x if x.x is not None else .5, "y": x.y if x.y is not None else {"top": .12, "center": .5, "bottom": .85}[x.position], "stroke_w": .3}
            if x.color:
                s["color"] = x.color
            x.style = s
            if x.anim == "fade":
                d = min(x.anim_dur, (x.end - x.start) / 2)
                x.keys = {"opacity": [{"t": 0.0, "v": 0.0}, {"t": d, "v": 1.0}, {"t": x.end - x.start - d, "v": 1.0}, {"t": round(x.end - x.start, 3), "v": 0.0}]}
            x.anim = "none"
        type(x).model_validate(x.model_dump())


def _drop(tl, kind, i):
    if kind == "clip":
        tl.clips = [c for c in tl.clips if c.id != i]
        if tl.clips:
            tl.clips[0].transition = None
    elif kind == "broll":
        tl.broll = [b for b in tl.broll if b.id != i]
    elif kind == "title":
        tl.texts = [x for x in tl.texts if x.id != i]
    elif kind == "audio":
        tl.audio = [x for x in tl.audio if x.id != i]
    elif kind == "sfx":
        tl.sfx = [x for x in tl.sfx if x.id != i]
    elif kind == "graphic":
        tl.graphics = [x for x in tl.graphics if getattr(x, "id", "") != i]
    elif kind == "motion":
        tl.motion = [x for x in tl.motion if getattr(x, "id", "") != i]
    elif kind == "music":
        tl.music = None
    elif kind == "voice":
        tl.narration = None


def delete_many(p, items: list[tuple[str, str]]) -> None:
    for kind, i in [x for x in items if x[0] == "trans"]:
        transition(p, i)
    rest = [x for x in items if x[0] != "trans"]
    if rest:
        with p.edit() as tl:
            for kind, i in rest:
                _drop(tl, kind, i)
            _tidy(tl)


def enable(p, items: list[tuple[str, str]]) -> None:
    """D: pornește sau oprește clipurile alese (toate la fel)."""
    from .params import find

    with p.edit() as tl:
        rows = [x for k, i in items if k in ("clip", "broll", "audio") and (x := find(tl, k, i))]
        on = any(x.off for x in rows)
        for x in rows:
            x.off = not on


def join(p, cid: str) -> bool:
    """Alt+\\: lipește la loc clipul de cel de dinainte sau de după, dacă în sursă se continuă."""
    with p.edit() as tl:
        i = index(tl, cid)
        for a, b in ((i, i + 1), (i - 1, i)):
            if a >= 0 and b < len(tl.clips):
                x, y = tl.clips[a], tl.clips[b]
                if x.asset == y.asset and abs(x.src_out - y.src_in) < .02 and x.speed == y.speed and not y.transition:
                    x.src_out, x.freeze = y.src_out, y.freeze
                    tl.clips.pop(b)
                    return True
    return False


def swap(p, cid: str, d: int) -> None:
    i = index(p.tl, cid)
    if 0 <= i + d < len(p.tl.clips):
        with p.edit() as tl:
            tl.clips[i], tl.clips[i + d] = tl.clips[i + d], tl.clips[i]
            tl.clips[0].transition = None


def trim_to(p, edge: str, t: float) -> None:
    """Shift+[ și Shift+]: capătul clipului de sub playhead vine la playhead."""
    for c, s in zip(p.tl.clips, p.tl.starts()):
        if s < t < s + c.duration:
            return trim(p, c.id, edge, t - s if edge == "in" else t - s - c.duration)


def fade_to(p, edge: str, t: float) -> None:
    """Alt+Shift+D / G: fade de imagine și de sunet până la (de la) playhead."""
    for c, s in zip(p.tl.clips, p.tl.starts()):
        if s < t < s + c.duration:
            with p.edit() as tl:
                x = tl.clip(c.id)
                for k in (f"fade_{edge}", f"v{edge}"):
                    setattr(x, k, round(t - s if edge == "in" else s + c.duration - t, 3))
            return


def duration(p, kind: str, i: str, dur: float) -> None:
    """Ctrl+D: durata nouă a elementului."""
    from .params import find

    x = find(p.tl, kind, i)
    now = x.end - x.start if kind == "title" else x.duration
    if kind == "clip":
        trim(p, i, "out", dur - now)
    elif kind in ("broll", "audio"):
        broll_change(p, i, edge="out", dt=dur - now)
    else:
        title_move(p, i, edge="out", dt=dur - now)


def slip(p, cid: str, dt: float) -> None:
    """Slip: același loc și aceeași durată, alt moment din sursă."""
    with p.edit() as tl:
        c = tl.clip(cid)
        d = min(max(dt * c.speed, -c.src_in), p.s.assets[c.asset].duration - c.src_out)
        c.src_in, c.src_out = round(c.src_in + d, 4), round(c.src_out + d, 4)


def roll(p, cid: str, dt: float) -> None:
    """Roll: tăietura din fața clipului se mută, montajul rămâne la fel de lung."""
    with p.edit() as tl:
        i = index(tl, cid)
        if i == 0:
            return
        a, b = tl.clips[i - 1], tl.clips[i]
        d = min(max(dt, -(a.src_out - a.src_in - MIN) / a.speed, -b.src_in / b.speed),
                (b.src_out - b.src_in - MIN) / b.speed, (p.s.assets[a.asset].duration - a.src_out) / a.speed)
        a.src_out, b.src_in = round(a.src_out + d * a.speed, 4), round(b.src_in + d * b.speed, 4)


def overwrite(p, aid: str, at: float, src_in: float | None = None, src_out: float | None = None) -> str:
    """F10: bucata din Source intră la playhead peste ce era, fără să împingă montajul."""
    a, b = _span(p, aid, src_in, src_out)
    if not p.tl.clips or at >= p.tl.duration - MIN:
        return append(p, aid, None, a, b)
    with p.edit() as tl:
        from ..timeline import Clip

        at = _snap(tl, at)
        end = min(at + b - a, tl.duration)
        tl.remove_range(at, end)
        marks = [*tl.starts(), tl.duration]
        i = min(range(len(marks)), key=lambda k: abs(marks[k] - at))
        if marks[i] < at - 1e-3 and i == len(marks) - 1:
            i = len(tl.clips)
        c = Clip(id=_new(tl), asset=aid, src_in=a, src_out=b)
        tl.clips.insert(i, c)
        tl.clips[0].transition = None
    return c.id


def replace(p, cid: str, aid: str, src_in: float | None = None) -> None:
    """F11: alt material în locul clipului, cu aceeași durată, efecte și culoare."""
    with p.edit() as tl:
        c = tl.clip(cid)
        need, m = c.src_out - c.src_in, p.s.assets[aid]
        if not m.has_video:
            raise ValueError("înlocuirea cere un fișier video")
        a = min(src_in or 0.0, max(m.duration - need, 0))
        d = a - c.src_in
        c.asset, c.angle, c.src_in, c.src_out = aid, None, round(a, 4), round(min(a + need, m.duration), 4)
        _shift(c, d)


def _shift(c, d):
    """Cheile se mută odată cu sursa."""
    for box in [c.xf, *c.ofx, *(c.fusion.nodes if getattr(c, "fusion", None) else []), *(c.nodes.nodes if getattr(c, "nodes", None) else [])]:
        if box:
            box.anim = {k: [{**r, "t": round(max(r["t"] + d, 0), 3)} for r in rows] for k, rows in box.anim.items()}


# ---------------- clipboard ----------------
def copy_items(p, items: list[tuple[str, str]]) -> list[tuple[str, dict]]:
    from .params import find

    out = []
    for kind, i in items:
        x = find(p.tl, kind, i)
        if x is not None:
            out.append((kind, x.model_dump(mode="json")))
    order = {c.id: k for k, c in enumerate(p.tl.clips)}
    return sorted(out, key=lambda r: order.get(r[1]["id"], 0) if r[0] == "clip" else r[1]["start"])


def paste(p, items: list[tuple[str, dict]], at: float) -> list[tuple[str, str]]:
    """Ctrl+V: clipurile V1 intră la tăietura de lângă playhead, titlurile și V2 chiar la playhead."""
    from ..timeline import AudioClip, BRoll, Clip, TextOverlay

    out = []
    with p.edit() as tl:
        marks = [*tl.starts(), tl.duration]
        k = min(range(len(marks)), key=lambda k: abs(marks[k] - at))
        base = min((d["start"] for kind, d in items if kind != "clip"), default=0)
        for kind, d in items:
            if kind == "clip":
                c = Clip.model_validate({**d, "id": _new(tl)})
                tl.clips.insert(k, c)
                k += 1
                out.append((kind, c.id))
        tl.clips[0].transition = None
        for kind, d in items:
            t = round(min(at + d.get("start", 0) - base, max(tl.duration - MIN, 0)), 4)
            if kind == "broll":
                n = _id(tl.broll, "b")
                _carve(tl, d.get("track", 2), t, min(t + d["duration"], tl.duration))
                tl.broll.append(BRoll.model_validate({**d, "id": n, "start": t, "duration": min(d["duration"], tl.duration - t)}))
                out.append((kind, n))
            elif kind == "title":
                x = TextOverlay.model_validate({**{q: v for q, v in d.items() if q != "id"}, "start": t, "end": min(t + d["end"] - d["start"], tl.duration)})
                tl.texts.append(x)
                out.append((kind, x.id))
            elif kind == "audio":
                x = AudioClip.model_validate({**d, "id": _id(tl.audio, "u"), "start": t, "duration": min(d["duration"], tl.duration - t)})
                _carve(tl, x.track, x.start, x.end, sound=True)
                tl.audio.append(x)
                out.append((kind, x.id))
    return out


ATTRS = (("Color Corrector", ("nodes",)), ("Plugins (efecte)", ("ofx",)), ("Fusion", ("fusion",)), ("Transform, Cropping, Composite", ("xf", "crop")),
         ("Volume, Pan, Fade", ("volume_db", "vol_anim", "pan", "fade_in", "fade_out")), ("Speed", ("speed",)))


def paste_attributes(p, src: dict, items: list[tuple[str, str]], names: list[str]) -> None:
    from .params import find

    keep = [k for name, ks in ATTRS if name in names for k in ks]
    with p.edit() as tl:
        for kind, i in items:
            x = find(tl, kind, i)
            if x is None or kind not in ("clip", "broll"):
                continue
            new = type(x).model_validate({**x.model_dump(), **{k: copy.deepcopy(src[k]) for k in keep if k in src and k in type(x).model_fields}})
            d = new.src_in - src.get("src_in", 0)
            moved = new.model_copy(deep=True)
            _shift(moved, d)                       # cheile păstrează distanța de la începutul clipului
            for k in ("xf", "ofx", "fusion", "nodes"):
                if k not in keep and k in type(x).model_fields:
                    setattr(moved, k, getattr(x, k))
            if kind == "clip" and "vol_anim" in keep:
                moved.vol_anim = [{**r, "t": round(max(r["t"] + d, 0), 3)} for r in moved.vol_anim]
            rows = tl.clips if kind == "clip" else tl.broll
            rows[next(k for k, y in enumerate(rows) if y.id == i)] = moved


def remove_attributes(p, items: list[tuple[str, str]]) -> None:
    """Scoate efectele, Fusion, transformarea și culoarea."""
    from .params import find

    with p.edit() as tl:
        for kind, i in items:
            x = find(tl, kind, i)
            for k, v in (("xf", None), ("ofx", []), ("fusion", None), ("nodes", None)):
                if x is not None and kind != "title" and k in type(x).model_fields:
                    setattr(x, k, v)


# ---------------- markere, piste, sunet ----------------
def photo_add(p, files: list[str]) -> list[str]:
    from ..timeline import Photo

    with p.edit() as tl:
        have = {x.file for x in tl.photos}
        new = [Photo(file=f) for f in files if f not in have]
        tl.photos = [*tl.photos, *new]
    return [x.id for x in new] or [x.id for x in p.tl.photos if x.file in files]


def photo_change(p, i: str, crop: dict | None = None, **kw) -> None:
    with p.edit() as tl:
        x = next(x for x in tl.photos if x.id == i)
        new = type(x).model_validate({**x.model_dump(), **kw, "crop": {**x.crop.model_dump(), **(crop or {})}})
        tl.photos = [new if y.id == i else y for y in tl.photos]


def photo_nodes(p, graphs: dict[str, dict | None]) -> None:
    from ..timeline import NodeGraph

    with p.edit() as tl:
        for x in tl.photos:
            if x.id in graphs:
                g = graphs[x.id]
                x.nodes = NodeGraph.model_validate(copy.deepcopy(g)) if g else None


def photo_remove(p, ids: list[str]) -> None:
    with p.edit() as tl:
        tl.photos = [x for x in tl.photos if x.id not in ids]


def marker(p, t: float, i: str | None = None, **kw) -> None:
    """Pune un marker (M), sau îl schimbă pe cel cu id-ul dat."""
    from ..timeline import Marker

    with p.edit() as tl:
        if i:
            tl.markers = [Marker.model_validate({**m.model_dump(), **kw}) if m.id == i else m for m in tl.markers]
        elif all(abs(m.t - t) > .5 / tl.fps for m in tl.markers):
            tl.markers = sorted([*tl.markers, Marker(t=round(t, 4), **kw)], key=lambda m: m.t)


def marker_delete(p, ids: list[str]) -> None:
    with p.edit() as tl:
        tl.markers = [m for m in tl.markers if m.id not in ids]


def track(p, name: str, **kw) -> None:
    """Butoanele din capul pistei și mixerul: off, lock, mute, solo (comutate cu None) și db."""
    with p.edit() as tl:
        row = dict(tl.mix.get(name, {}))
        for k, v in kw.items():
            row[k] = not row.get(k) if v is None else v
        tl.mix = {**{k: v for k, v in tl.mix.items() if k != name}, **({name: row} if any(row.values()) else {})}


def music(p, **kw) -> None:
    with p.edit() as tl:
        if tl.music:
            tl.music = type(tl.music).model_validate({**tl.music.model_dump(), **kw})


def voice(p, **kw) -> None:
    with p.edit() as tl:
        if tl.narration:
            tl.narration = type(tl.narration).model_validate({**tl.narration.model_dump(), **kw})


def narrate(p, path: str, start: float) -> None:
    """O înregistrare de voce devine pista A3 (volumul celei dinainte rămâne)."""
    from ..timeline import Narration

    aid = p.add_asset(path).split(":")[0]
    with p.edit() as tl:
        tl.narration = Narration(asset=aid, start=round(start, 4), volume_db=tl.narration.volume_db if tl.narration else 0.0)


def sfx_put(p, kind: str, at: float, volume_db: float = -8.0) -> str:
    from ..timeline import Sfx

    with p.edit() as tl:
        n = 0
        while any(x.id == f"s{n}" for x in tl.sfx):
            n += 1
        tl.sfx = [*tl.sfx, Sfx(id=f"s{n}", kind=kind, at=round(max(at, 0), 3), volume_db=volume_db)]
    return f"s{n}"


def sfx_change(p, i: str, **kw) -> None:
    with p.edit() as tl:
        tl.sfx = [type(x).model_validate({**x.model_dump(), **kw}) if x.id == i else x for x in tl.sfx]


def settings(p, **kw) -> None:
    with p.edit() as tl:
        for k, v in kw.items():
            setattr(tl, k, v)


def delete_range(p, a: float, b: float) -> None:
    """Scoate tot ce e între In și Out."""
    with p.edit() as tl:
        if b - a >= tl.duration - MIN:
            raise ValueError("zona dintre In și Out e tot montajul")
        tl.remove_range(a, b)


LOOKS = {
    "Color": "nodurile de culoare ale clipului de sub playhead, pe toate clipurile",
    "Captions Style": "fontul, stilul, locul și culorile subtitrărilor; textul rămâne al fiecăruia",
    "Titles": "titlurile; cele din a doua jumătate se așază față de final",
    "Sound": "volumul pistelor și ținta de loudness",
    "Format": "rezoluția, fps și felul în care imaginea umple cadrul",
}
_CAPS = ("caption_style", "caption_font", "caption_speaker_colors", "caption_engine", "caption_look", "caption_y", "emphasis_color", "emphasis_scale")


def look_from(p, src, cid: str | None, names: list[str]) -> None:
    """Ia din montajul `src` doar ce e ales (vezi LOOKS); restul proiectului `p` rămâne al lui."""
    nodes = next((c.nodes for c in src.clips if c.id == cid), None)
    if nodes is not None:                                 # keyframe-urile țin de filmarea lor, nu se pot muta pe alta
        nodes = nodes.model_copy(deep=True)
        for n in nodes.nodes:
            n.anim = {}
    with p.edit() as tl:
        if "Color" in names:
            for c in tl.clips:
                c.nodes = copy.deepcopy(nodes)
        if "Captions Style" in names:
            for k in _CAPS:
                setattr(tl, k, copy.deepcopy(getattr(src, k)))
        if "Sound" in names:
            tl.mix, tl.loudness_lufs = copy.deepcopy(src.mix), src.loudness_lufs
        if "Format" in names:
            tl.width, tl.height, tl.fps, tl.fill = src.width, src.height, src.fps, src.fill
        if "Titles" in names:
            have = {(x.text, x.name) for x in tl.texts}   # pus a doua oară, același titlu nu se dublează
            for x in src.texts:
                d = tl.duration - src.duration if x.start > src.duration / 2 else 0.0
                a, b = max(x.start + d, 0.0), min(x.end + d, tl.duration)
                if (x.text, x.name) not in have and b - a >= MIN:
                    new = x.model_copy(deep=True, update={"start": round(a, 3), "end": round(b, 3)})
                    new.id = _tid(tl)
                    tl.texts.append(new)


def _tid(tl) -> str:
    used, n = {x.id for x in tl.texts}, len(tl.texts)
    while f"t{n}" in used:
        n += 1
    return f"t{n}"


def replace_text(p, find: str, to: str) -> int:
    """Înlocuiește un text în titluri și în subtitrări; întoarce de câte ori l-a găsit."""
    rows = [x for x in [*p.tl.texts, *p.tl.captions] if find in x.text]
    n = sum(x.text.count(find) for x in rows)
    if find and n:
        with p.edit() as tl:
            for x in [*tl.texts, *tl.captions]:
                x.text = x.text.replace(find, to)
    return n if find else 0


def restore(p, was):
    """Montajul întreg, cum era la un moment dat (înaintea unei cereri către agent); se poate da înapoi ca orice pas."""
    from ..project import MAX_HISTORY

    p.s.history = (p.s.history + [p.tl])[-MAX_HISTORY:]
    p.s.future = []
    p.s.timeline = was.model_copy(deep=True)
    p.save()
