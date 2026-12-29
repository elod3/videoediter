"""Transform-ul din Inspector (pagina Edit): zoom, poziție, rotație, ancoră, pitch, yaw, decupaj și opacitate, cu keyframe-uri.

O singură geometrie: `corners` spune unde ajung colțurile cadrului. Viewerul o folosește ca omografie, randarea o scrie
ca expresii pentru filtrul `perspective`. Pozițiile sunt fracții din cadru, ca preview-ul mic și finalul să arate la fel;
interfața le arată în pixeli. Cheile au timpul din SURSA clipului, ca la noduri (vedit/nodes.py).
"""
from __future__ import annotations

import math


def _n(lo, hi, d, label, **kw):
    return {"min": lo, "max": hi, "def": d, "label": label, "anim": True, **kw}


PARAMS = {
    "zoom_x": _n(.01, 20, 1, "Zoom X"), "zoom_y": _n(.01, 20, 1, "Zoom Y"),
    "pos_x": _n(-4, 4, 0, "Position X"), "pos_y": _n(-4, 4, 0, "Position Y"),
    "rotate": _n(-3600, 3600, 0, "Rotation Angle"),
    "anchor_x": _n(-4, 4, 0, "Anchor Point X"), "anchor_y": _n(-4, 4, 0, "Anchor Point Y"),
    "pitch": _n(-80, 80, 0, "Pitch"), "yaw": _n(-80, 80, 0, "Yaw"),
    "flip_h": {"enum": ["nu", "da"], "def": "nu", "label": "Flip orizontal"},
    "flip_v": {"enum": ["nu", "da"], "def": "nu", "label": "Flip vertical"},
    "crop_l": _n(0, 1, 0, "Crop Left"), "crop_r": _n(0, 1, 0, "Crop Right"),
    "crop_t": _n(0, 1, 0, "Crop Top"), "crop_b": _n(0, 1, 0, "Crop Bottom"),
    "crop_soft": _n(0, 1, 0, "Softness"),
    "opacity": _n(0, 1, 1, "Opacity"),
}
GEO = ("zoom_x", "zoom_y", "pos_x", "pos_y", "rotate", "anchor_x", "anchor_y", "pitch", "yaw")
CROP = ("crop_l", "crop_r", "crop_t", "crop_b", "crop_soft")
PAD = 4                                   # margine transparentă: în afara ei `perspective` repetă ultimul pixel
FOCAL = 2.0                               # distanța „camerei”, în lățimi de cadru


def values(params: dict, anim: dict, src_t: float) -> dict:
    """Toți parametrii la momentul `src_t` din sursă."""
    from .nodes import interp

    out = {k: s["def"] for k, s in PARAMS.items()} | dict(params or {})
    for k, rows in (anim or {}).items():
        if rows:
            out[k] = interp([(r["t"], r["v"], r.get("ease", "smooth")) for r in rows], src_t)
    return out


def neutral(params: dict, anim: dict) -> bool:
    return not any(anim.values() if anim else ()) and all(v == PARAMS[k]["def"] for k, v in (params or {}).items() if k in PARAMS)


def corners(v: dict, W: float, H: float, pad: float = 0) -> list[tuple[float, float]]:
    """Colțurile (stânga-sus, dreapta-sus, stânga-jos, dreapta-jos) după transformare, în pixeli."""
    ax, ay, f = v["anchor_x"] * W, v["anchor_y"] * H, FOCAL * W
    a, b, r = (math.radians(v[k]) for k in ("pitch", "yaw", "rotate"))
    out = []
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        x, y = v["zoom_x"] * (sx * (W / 2 + pad) - ax), v["zoom_y"] * (sy * (H / 2 + pad) - ay)
        y1, z1 = y * math.cos(a), y * math.sin(a)
        x2, z2 = x * math.cos(b) + z1 * math.sin(b), z1 * math.cos(b) - x * math.sin(b)
        s = f / max(f + z2, f * .05)
        x3, y3 = x2 * s, y1 * s
        out.append((W / 2 + ax + v["pos_x"] * W + x3 * math.cos(r) - y3 * math.sin(r),
                    H / 2 + ay + v["pos_y"] * H + x3 * math.sin(r) + y3 * math.cos(r)))
    return out


def _curves(params, anim, src0, rate, var):
    """parametru -> expresie ffmpeg în `var` (secunde de la începutul lanțului)."""
    from .nodes import _num, curve_expr

    out = {k: _num(float((params or {}).get(k, s["def"]))) for k, s in PARAMS.items() if "min" in s}
    for k, rows in (anim or {}).items():
        if rows:
            out[k] = curve_expr([((r["t"] - src0) / max(rate, 1e-6), r["v"], r.get("ease", "smooth")) for r in rows], var)
    return out


def chain(params: dict, anim: dict, tag: str, W: int, H: int, fps: float, src0: float, rate: float, src: str, out: str,
          matte: str = "") -> list[str]:
    """Lanțurile care duc imaginea [src] (W×H) în [out]: același cadru, cu alfa (yuva444p).
    `matte`: eticheta unui alfa deja existent (gri, W×H), care se mișcă odată cu imaginea."""
    from .nodes import _num

    e = _curves(params, anim, src0, rate, "T")
    flips = "".join(f"{f}," for k, f in (("flip_h", "hflip"), ("flip_v", "vflip")) if (params or {}).get(k) == "da")
    moving = {k for k, rows in (anim or {}).items() if rows and len(rows) > 1}
    crop = any(k in moving or float((params or {}).get(k, 0)) for k in CROP[:4]) or any((anim or {}).get(k) for k in CROP[:4])
    op = f"clip({e['opacity']},0,1)"
    if not crop:                                        # masca e plină: o culoare calculată pe câțiva pixeli și mărită
        mask = f"scale=16:16,format=gray,geq=lum='255*{op}',scale={W}:{H}:flags=neighbor"
    else:                                               # marginea moale intră spre interior, ca în Resolve
        s = f"max(0.6,({e['crop_soft']})*{min(W, H) / 2:g})"
        d = [f"(X+0.5-({e['crop_l']})*W)", f"(W-({e['crop_r']})*W-X-0.5)", f"(Y+0.5-({e['crop_t']})*H)", f"(H-({e['crop_b']})*H-Y-0.5)"]
        edge = f"min(min({d[0]},{d[1]}),min({d[2]},{d[3]}))"
        mask = f"format=gray,geq=lum='255*{op}*clip({edge}/{s}+0.5,0,1)'"
    p = PAD
    if not (moving & {"opacity", *CROP}):              # masca nu se schimbă: se calculează o singură dată
        mask = f"trim=end_frame=1,{mask},loop=loop=-1:size=1:start=0,setpts=N/({fps:g}*TB)"
    flat = f"{tag}n" if matte else f"{tag}m0"
    rows = [f"[{src}]{flips}split[{tag}a][{tag}b]",
            f"[{tag}a]format=yuv444p,pad={W + 2 * p}:{H + 2 * p}:{p}:{p},fillborders={p}:{p}:{p}:{p}:mode=smear[{tag}c]",
            f"[{tag}b]{mask}[{flat}]"]
    if matte:
        rows.append(f"[{matte}]{flips}format=gray[{tag}k];[{tag}k][{tag}n]blend=all_mode=multiply:shortest=1[{tag}m0]")
    rows.append(f"[{tag}m0]pad={W + 2 * p}:{H + 2 * p}:{p}:{p}:color=black[{tag}m]")
    PW, PH = W + 2 * p, H + 2 * p
    if moving & set(GEO):
        g = _curves(params, anim, src0, rate, "ld(9)")
        pts = []
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            pre = (f"st(9,(on-1)/{fps:g});st(0,{g['rotate']}*PI/180);st(1,{g['pitch']}*PI/180);st(2,{g['yaw']}*PI/180);"
                   f"st(3,({g['zoom_x']})*({_num(sx * PW / 2)}-({g['anchor_x']})*{W}));"
                   f"st(4,({g['zoom_y']})*({_num(sy * PH / 2)}-({g['anchor_y']})*{H}));"
                   f"st(5,ld(4)*sin(ld(1)));st(6,{FOCAL * W:g}/max({FOCAL * W:g}+ld(5)*cos(ld(2))-ld(3)*sin(ld(2)),{FOCAL * W * .05:g}));"
                   "st(7,(ld(3)*cos(ld(2))+ld(5)*sin(ld(2)))*ld(6));st(8,ld(4)*cos(ld(1))*ld(6));")
            pts.append((pre + f"{PW / 2:g}+(({g['anchor_x']})+({g['pos_x']}))*{W}+ld(7)*cos(ld(0))-ld(8)*sin(ld(0))",
                        pre + f"{PH / 2:g}+(({g['anchor_y']})+({g['pos_y']}))*{H}+ld(7)*sin(ld(0))+ld(8)*cos(ld(0))"))
        ev = "frame"
    else:
        c = corners(values(params, anim, src0), W, H, p)
        pts, ev = [(f"{x + p:.4f}", f"{y + p:.4f}") for x, y in c], "init"
    where = ":".join(f"x{i}='{x}':y{i}='{y}'" for i, (x, y) in enumerate(pts))
    rows.append(f"[{tag}c][{tag}m]alphamerge=shortest=1,format=yuva444p,perspective={where}:sense=destination:interpolation=linear:eval={ev},"
                f"crop={W}:{H}:{p}:{p},setsar=1[{out}]")
    return rows


def warp(img, v: dict, matte=None):
    """Aceeași transformare pentru viewer: (imaginea mutată, alfa ei), ambele uint8. `img`: (H, W, 3)."""
    import cv2
    import numpy as np

    H, W = img.shape[:2]
    if v["flip_h"] == "da":
        img, matte = img[:, ::-1], None if matte is None else matte[:, ::-1]
    if v["flip_v"] == "da":
        img, matte = img[::-1], None if matte is None else matte[::-1]
    a = np.full((H, W), 255 * min(max(v["opacity"], 0), 1), np.float32)
    if any(v[k] for k in CROP[:4]):
        s = max(.6, v["crop_soft"] * min(W, H) / 2)
        x, y = np.arange(W, dtype=np.float32) + .5, np.arange(H, dtype=np.float32) + .5
        dx = np.minimum(x - v["crop_l"] * W, W - v["crop_r"] * W - x)
        dy = np.minimum(y - v["crop_t"] * H, H - v["crop_b"] * H - y)
        a *= np.clip(np.minimum(dx[None], dy[:, None]) / s + .5, 0, 1)
    if matte is not None:
        a *= matte.astype(np.float32) / 255
    a = np.ascontiguousarray(a.round().astype(np.uint8))
    if all(abs(v[k] - PARAMS[k]["def"]) < 1e-9 for k in GEO if k not in ("anchor_x", "anchor_y")):
        return np.ascontiguousarray(img), a
    src = np.float32([(-.5, -.5), (W - .5, -.5), (-.5, H - .5), (W - .5, H - .5)])
    M = cv2.getPerspectiveTransform(src, np.float32(corners(v, W, H)) - .5)
    img = np.ascontiguousarray(img)
    return (cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE),
            cv2.warpPerspective(a, M, (W, H), flags=cv2.INTER_LINEAR))
