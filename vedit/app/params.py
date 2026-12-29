"""Un singur drum spre orice parametru al selecției: Inspectorul, panoul Keyframes, Fusion și viewerul scriu pe aici.

Calea unui parametru: „xf.zoom_x” (Transform), „txt.size” (titlu), „vol.db” (sunet), „ofx.<nod>.<param>” (efect) și
„fus.<nod>.<param>” (Fusion), „nod.<nod>.<param>” (Color). Cheile stau în timpul sursei clipului (la titluri: de la începutul titlului).
"""
from __future__ import annotations

from ..nodes import CATALOG, clean_anim, clean_params, interp
from ..timeline import Node, Timeline, Xform


def find(tl: Timeline, kind: str, i: str):
    rows = {"clip": tl.clips, "broll": tl.broll, "title": tl.texts, "audio": tl.audio, "sfx": tl.sfx}.get(kind, [])
    return next((x for x in rows if x.id == i), None)


def start(tl: Timeline, kind: str, x) -> float:
    return tl.starts()[next(k for k, c in enumerate(tl.clips) if c.id == x.id)] if kind == "clip" else x.start


def key_time(tl: Timeline, kind: str, x, t: float) -> float:
    """Timpul de montaj `t` în timpul cheilor."""
    d = t - start(tl, kind, x)
    if kind in ("clip", "audio"):
        return round(x.src_at(min(max(d, 0), x.body)), 3)
    return round(max(d, 0) + (x.src_in if kind == "broll" else 0), 3)


def tl_time(tl: Timeline, kind: str, x, k: float) -> float:
    s = start(tl, kind, x)
    return x.tl_at(s, k) if kind in ("clip", "audio") else s + k - (x.src_in if kind == "broll" else 0)


def _node(x, path) -> Node | None:
    if path[0] == "ofx":
        n = next((n for n in x.ofx if n.id == path[1]), None)
        return n or (Node(id="lens", type="lens", params={"k1": 0.0}) if path[1] == "lens" else None)
    g = x.nodes if path[0] == "nod" else x.fusion
    return next((n for n in g.nodes if n.id == path[1]), None) if g else None


def slot(x, path: str) -> tuple[str, str, dict, dict]:
    """(tipul din catalog, numele parametrului, params, anim) - copii, de scris înapoi cu `store`."""
    q = path.split(".")
    if q[0] == "xf":
        f = x.xf or Xform()
        return "xform", q[1], dict(f.params), dict(f.anim)
    if q[0] == "txt":
        return "text", q[1], {**(x.style or {}), "text": x.text}, dict(x.keys)
    if q[0] == "vol":
        return "volume", "db", {"db": x.volume_db}, {"db": x.vol_anim} if x.vol_anim else {}
    n = _node(x, q)
    if n is None:
        raise ValueError(f"parametru inexistent: {path}")
    return n.type, q[2], dict(n.params), dict(n.anim)


def store(x, path: str, params: dict, anim: dict) -> None:
    q = path.split(".")
    kind = slot(x, path)[0]
    params, anim = clean_params(kind, params), clean_anim(kind, {k: v for k, v in anim.items() if v})
    if q[0] == "xf":
        x.xf = Xform(params=params, anim=anim, off=x.xf.off if x.xf else [])
    elif q[0] == "txt":
        x.text = params.pop("text", x.text)
        x.style, x.keys = params, anim
    elif q[0] == "vol":
        x.volume_db, x.vol_anim = params.get("db", 0.0), anim.get("db", [])
    else:
        n = _node(x, q)
        if q[0] == "ofx" and all(m.id != n.id for m in x.ofx):
            x.ofx = [n, *x.ofx]
        n.params, n.anim = params, anim


def spec(x, path: str) -> dict:
    kind, k, *_ = slot(x, path)
    return CATALOG[kind]["params"][k]


def value(x, path: str, kt: float):
    kind, k, params, anim = slot(x, path)
    if anim.get(k):
        return interp([(r["t"], r["v"], r.get("ease", "smooth")) for r in anim[k]], kt)
    return params.get(k, CATALOG[kind]["params"][k]["def"])


def keys(x, path: str) -> list[dict]:
    return slot(x, path)[3].get(path.split(".")[-1] if path[:3] != "vol" else "db", [])


def _near(rows, kt, eps):
    return next((r for r in rows if abs(r["t"] - kt) <= eps), None)


# ---------- modificări pe un Timeline (al proiectului sau copia din player, pentru previzualizare cât tragi) ----------
def put(tl: Timeline, kind: str, i: str, values: dict, t: float) -> None:
    """Scrie valori; un parametru care are deja keyframe-uri primește unul la playhead, ca în Resolve."""
    x = find(tl, kind, i)
    kt = key_time(tl, kind, x, t)
    for path, v in values.items():
        _, k, params, anim = slot(x, path)
        if anim.get(k):
            rows = [dict(r) for r in anim[k]]
            r = _near(rows, kt, .6 / tl.fps)
            if r:
                r["v"] = v
            else:
                before = [q for q in rows if q["t"] < kt]
                rows.append({"t": kt, "v": v, "ease": before[-1].get("ease", "smooth") if before else "smooth"})
            anim[k] = rows
        else:
            params[k] = v
        store(x, path, params, anim)


def key(tl, kind, i, paths, t, on: bool | None = None) -> None:
    """Rombul: pune sau scoate un keyframe la playhead. `on`: None = comută."""
    x = find(tl, kind, i)
    kt = key_time(tl, kind, x, t)
    if on is None:
        on = not all(_near(keys(x, p), kt, .6 / tl.fps) for p in paths)
    for path in paths:
        now = value(x, path, kt)
        _, k, params, anim = slot(x, path)
        rows = [r for r in anim.get(k, []) if abs(r["t"] - kt) > .6 / tl.fps]
        if on:
            rows.append({"t": kt, "v": now, "ease": "smooth"})
        elif not rows:
            params[k] = now                            # fără chei rămâne valoarea care se vede
        anim[k] = rows
        store(x, path, params, anim)


def reset(tl, kind, i, paths) -> None:
    x = find(tl, kind, i)
    for path in paths:
        _, k, params, anim = slot(x, path)
        params.pop(k, None)
        anim.pop(k, None)
        if path.startswith("txt.") and k == "text":
            continue
        store(x, path, params, anim)


def move_key(tl, kind, i, path, old: float, new: float, v: float | None = None, ease: str | None = None) -> None:
    x = find(tl, kind, i)
    _, k, params, anim = slot(x, path)
    rows = [dict(r) for r in anim.get(k, [])]
    r = _near(rows, old, 1e-3)
    if r:
        rows = [q for q in rows if q is r or abs(q["t"] - new) > 1e-3]
        r["t"] = round(max(new, 0), 3)
        if v is not None:
            r["v"] = v
        if ease:
            r["ease"] = ease
        anim[k] = rows
        store(x, path, params, anim)


def drop_key(tl, kind, i, path, at: float) -> None:
    x = find(tl, kind, i)
    _, k, params, anim = slot(x, path)
    rows = [r for r in anim.get(k, []) if abs(r["t"] - at) > 1e-3]
    if not rows and anim.get(k):
        params[k] = anim[k][0]["v"]
    anim[k] = rows
    store(x, path, params, anim)


def neighbour(tl, kind, i, paths, t: float, d: int) -> float | None:
    """Timpul de montaj al keyframe-ului de dinainte sau de după playhead."""
    x = find(tl, kind, i)
    ts = sorted({tl_time(tl, kind, x, r["t"]) for p in paths for r in keys(x, p)})
    eps = .6 / tl.fps
    hit = [q for q in ts if (q - t) * d > eps]
    return (hit[0] if d > 0 else hit[-1]) if hit else None


# ---------- lista parametrilor selecției, pentru panoul Keyframes ----------
XF = (("Transform", ("zoom_x", "zoom_y", "pos_x", "pos_y", "rotate", "anchor_x", "anchor_y", "pitch", "yaw")),
      ("Cropping", ("crop_l", "crop_r", "crop_t", "crop_b", "crop_soft")), ("Composite", ("opacity",)))


def groups(kind: str, x) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(grup, [(cale, etichetă)])] cu tot ce se poate anima."""
    out = []
    if kind in ("clip", "broll"):
        P = CATALOG["xform"]["params"]
        out += [(g, [(f"xf.{k}", P[k]["label"]) for k in ks]) for g, ks in XF]
        if kind == "clip":
            out.append(("Audio", [("vol.db", "Volume")]))
        from .library import label as word

        for pre, nodes in (("ofx", x.ofx), ("fus", x.fusion.nodes if kind == "clip" and x.fusion else [])):
            for n in nodes:
                rows = [(f"{pre}.{n.id}.{k}", word(s["label"])) for k, s in CATALOG[n.type]["params"].items() if s.get("anim")]
                if rows:
                    out.append((label(n), rows))
    elif kind == "title" and x.style is not None:
        P = CATALOG["text"]["params"]
        sect = lambda k: "Background" if k.startswith("bg_") else "Drop Shadow" if k.startswith("sh_") else "Title"  # noqa: E731
        for g in ("Title", "Drop Shadow", "Background"):
            out.append((g, [(f"txt.{k}", s["label"]) for k, s in P.items() if s.get("anim") and sect(k) == g]))
    return out


GRADE = {"temp": "Temp", "tint": "Tint", "contrast": "Contrast", "pivot": "Pivot", "boost": "Color Boost", "shad": "Shadows", "high": "Highlights", "sat": "Saturation", "hue": "Hue",
         "lummix": "Lum Mix", "log_lo": "Low Range", "log_hi": "High Range", "w_x": "Window Pan", "w_y": "Window Tilt", "w_w": "Window Width", "w_h": "Window Height",
         "w_rot": "Window Rotate", "w_soft": "Window Soft", "q_hc": "Hue Center", "q_hw": "Hue Width", "q_hs": "Hue Soft", "q_sl": "Sat Low", "q_sh": "Sat High", "q_ss": "Sat Soft",
         "q_ll": "Lum Low", "q_lh": "Lum High", "q_ls": "Lum Soft", "hd_temp": "HDR Temp", "hd_tint": "HDR Tint", "hd_hue": "HDR Hue", "hd_cont": "HDR Contrast", "hd_piv": "HDR Pivot",
         "hd_ofs": "HDR Black Offset", "cs_den": "Density", "cs_dep": "Density Depth", "cs_sat": "Slice Saturation", "cs_bal": "Sat Balance", "cs_sdep": "Sat Depth", "cs_hue": "Slice Hue"}


def grade_name(k: str) -> str:
    """Numele unui parametru de culoare, cum scrie și pe palete."""
    from ..grade import SLICES, ZONES

    if k in GRADE:
        return GRADE[k]
    a, _, b = k.partition("_")
    ch = {"r": "Red", "g": "Green", "b": "Blue", "y": "Luma"}
    if a in ("lift", "gamma", "gain", "offset"):
        return f"{a.capitalize()} {ch[b]}"
    if a in ("logs", "logm", "logh"):
        return f"{ {'s': 'Shadow', 'm': 'Midtone', 'h': 'Highlight'}[a[3]]} {ch[b]}"
    if a == "mx":
        return f"{ch[b[0]]} Out, {ch[b[1]]}"
    if a[:1] == "z" and a[1:] in ZONES:
        return f"{ZONES[a[1:]][0]} " + {"e": "Exposure", "s": "Saturation", "x": "X", "y": "Y", "f": "Falloff"}[b]
    if a[:2] == "cs" and a[2:] in SLICES:
        return f"{SLICES[a[2:]][0]} " + {"c": "Center", "h": "Hue", "d": "Density", "s": "Saturation"}[b]
    return k


def color_groups(x) -> list[tuple[str, list[tuple[str, str]]]]:
    """Nodurile de culoare ale clipului, cu parametrii schimbați în ele."""
    out = []
    for k, n in enumerate((n for n in x.nodes.nodes if n.type == "grade") if x.nodes else (), 1):
        rows = [(f"nod.{n.id}.{p}", grade_name(p)) for p, s in CATALOG["grade"]["params"].items() if s.get("anim") and (p in n.params or n.anim.get(p))]
        if rows:
            out.append((f"Node {k:02d}", rows))
    return out


def label(n) -> str:
    from .library import FX_NAMES

    return FX_NAMES.get(n.type, CATALOG[n.type]["label"])
