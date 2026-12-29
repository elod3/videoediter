"""Titlul din Inspector (Text+): parametrii și scrierea lui în ASS, cu keyframe-uri pe orice cifră.

Același text ASS ajunge în viewer și în randare, deci titlul arată la fel. Mărimile sunt procente din înălțimea cadrului,
pozițiile fracții din cadru; interfața le arată în pixeli.
"""
from __future__ import annotations

import re

MAX_TEXT = 2000


def _n(lo, hi, d, label, **kw):
    return {"min": lo, "max": hi, "def": d, "label": label, "anim": True, **kw}


def _yes(d, label):
    return {"enum": ["nu", "da"], "def": d, "label": label}


PARAMS = {
    "text": {"text": True, "def": "Title", "label": "Text"},
    "font": {"font": True, "def": "Open Sans", "label": "Font"},
    "bold": _yes("nu", "Bold"), "italic": _yes("nu", "Italic"), "upper": _yes("nu", "All Caps"),
    "size": _n(.2, 100, 9, "Size"), "tracking": _n(-20, 100, 0, "Tracking"),
    "align": {"enum": ["left", "center", "right"], "def": "center", "label": "Alignment"},
    "anchor": {"enum": ["top", "center", "bottom"], "def": "center", "label": "Anchor"},
    "color": {"color": True, "def": "#FFFFFF", "label": "Color"},
    "x": _n(-2, 3, .5, "Position X"), "y": _n(-2, 3, .5, "Position Y"),
    "zoom_x": _n(.01, 20, 1, "Zoom X"), "zoom_y": _n(.01, 20, 1, "Zoom Y"),
    "rotate": _n(-3600, 3600, 0, "Rotation Angle"), "opacity": _n(0, 1, 1, "Opacity"),
    "write": _n(0, 1, 1, "Write On"), "blur": _n(0, 20, 0, "Softness"),
    "stroke_w": _n(0, 10, 0, "Stroke Size"), "stroke": {"color": True, "def": "#000000", "label": "Stroke Color"},
    "sh_on": _yes("nu", "Drop Shadow"), "sh_color": {"color": True, "def": "#000000", "label": "Shadow Color"},
    "sh_x": _n(-20, 20, .4, "Offset X"), "sh_y": _n(-20, 20, .4, "Offset Y"),
    "sh_blur": _n(0, 20, .6, "Blur"), "sh_op": _n(0, 1, .75, "Opacity"),
    "bg_on": _yes("nu", "Background"), "bg_color": {"color": True, "def": "#000000", "label": "Background Color"},
    "bg_w": _n(0, 3, .5, "Width"), "bg_h": _n(0, 3, .15, "Height"), "bg_r": _n(0, 1, 0, "Corner Radius"),
    "bg_x": _n(-2, 2, 0, "Center X"), "bg_y": _n(-2, 2, 0, "Center Y"), "bg_op": _n(0, 1, .6, "Opacity"),
    "bg_line": {"color": True, "def": "#FFFFFF", "label": "Outline Color"}, "bg_lw": _n(0, 10, 0, "Outline Width"),
}


def clean_font(v) -> str:
    """Numele ajunge într-un tag ASS: fără virgule, acolade, bare și caractere de control."""
    return re.sub(r"[^\w .&'+-]", "", str(v), flags=re.UNICODE).strip()[:80] or PARAMS["font"]["def"]


def at(params: dict, keys: dict[str, list[tuple]], t: float) -> dict:
    from .nodes import interp

    out = {k: s["def"] for k, s in PARAMS.items()} | dict(params or {})
    for k, rows in keys.items():
        out[k] = interp(rows, t)
    return out


def _alpha(op: float) -> str:
    return f"&H{255 - round(255 * min(max(op, 0), 1)):02X}&"


def _box(w: float, h: float, r: float) -> str:
    """Dreptunghi cu colțuri rotunde, ca desen ASS, cu colțul din stânga sus în (0, 0)."""
    r = min(r, w / 2, h / 2)
    k = r * .4477
    n = lambda *v: " ".join(f"{x:.1f}" for x in v)  # noqa: E731
    if r < .5:
        return f"m 0 0 l {n(w, 0)} {n(w, h)} {n(0, h)}"
    return (f"m {n(r, 0)} l {n(w - r, 0)} b {n(w - k, 0, w, k, w, r)} l {n(w, h - r)} b {n(w, h - k, w - k, h, w - r, h)} "
            f"l {n(r, h)} b {n(k, h, 0, h - k, 0, h - r)} l {n(0, r)} b {n(0, k, k, 0, r, 0)}")


def _look(v: dict, W: int, H: int) -> list[tuple[int, str]]:
    """(strat, textul evenimentului) pentru o stare a titlului."""
    from .captions import _esc, ass_color

    x, y, op = v["x"] * W, v["y"] * H, min(max(v["opacity"], 0), 1)
    col = lambda k: ass_color(v[k], inline=True)  # noqa: E731
    out = []
    if op <= .002:
        return out
    turn = f"\\org({x:.1f},{y:.1f})\\frz{-v['rotate']:.3f}"
    if v["bg_on"] == "da" and v["bg_w"] > 0 and v["bg_h"] > 0:
        w, h = v["bg_w"] * W * v["zoom_x"], v["bg_h"] * H * v["zoom_y"]
        bx, by = x + v["bg_x"] * W, y + v["bg_y"] * H
        lw = v["bg_lw"] * H / 100
        a = _alpha(op * v["bg_op"])
        out.append((1, f"{{\\an5\\pos({bx:.1f},{by:.1f}){turn}\\fscx100\\fscy100\\bord{lw:.2f}\\shad0\\1c{col('bg_color')}\\3c{col('bg_line')}"
                       f"\\1a{a}\\3a{a}\\p1}}{_box(w, h, v['bg_r'] * min(w, h) / 2)}"))
    text = v["text"].upper() if v["upper"] == "da" else v["text"]
    if v["write"] < 1:                          # literele care n-au venit încă țin locul, ca textul să nu sară
        n = round(len(text) * max(v["write"], 0))
        shown, rest = text[:n], text[n:]
    else:
        shown, rest = text, ""
    body = _esc(shown) + (f"{{\\alpha&HFF&}}{_esc(rest)}" if rest else "")
    an = {"bottom": 0, "center": 3, "top": 6}[v["anchor"]] + {"left": 1, "center": 2, "right": 3}[v["align"]]
    base = (f"\\an{an}{turn}\\fn{v['font']}\\b{int(v['bold'] == 'da')}\\i{int(v['italic'] == 'da')}\\fs{v['size'] * H / 100:.2f}"
            f"\\fsp{v['tracking'] * H / 1000:.2f}\\fscx{v['zoom_x'] * 100:.2f}\\fscy{v['zoom_y'] * 100:.2f}\\shad0\\q2")
    lw = v["stroke_w"] * H / 100
    if v["sh_on"] == "da" and v["sh_op"] > 0:
        a = _alpha(op * v["sh_op"])
        out.append((2, f"{{\\pos({x + v['sh_x'] * H / 100:.1f},{y + v['sh_y'] * H / 100:.1f}){base}\\bord{lw:.2f}\\1c{col('sh_color')}\\3c{col('sh_color')}"
                       f"\\1a{a}\\3a{a}\\blur{v['sh_blur'] * H / 200:.2f}}}{body}"))
    a = _alpha(op)
    out.append((3, f"{{\\pos({x:.1f},{y:.1f}){base}\\bord{lw:.2f}\\1c{col('color')}\\3c{col('stroke')}\\1a{a}\\3a{a}"
                   f"\\blur{v['blur'] * H / 200:.2f}}}{body}"))
    return out


def events(params: dict, keys: dict[str, list[tuple]], start: float, end: float, W: int, H: int, fps: float, layer: int = 1) -> list[str]:
    """Rândurile Dialogue ale unui titlu între `start` și `end`. `keys`: parametru -> [(t de la `start`, v, ease)]; cât
    timp ceva se mișcă iese câte un rând pe cadru, altfel unul singur."""
    from .captions import _ts

    keys = {k: v for k, v in keys.items() if v and k in PARAMS}
    moving = [v for v in keys.values() if len(v) > 1]
    dur, cuts = end - start, [0.0]
    if moving:
        a, b = max(0.0, min(v[0][0] for v in moving)), min(dur, max(v[-1][0] for v in moving))
        # hotarele cad la jumătatea dintre cadre: rotunjirea ASS la sutimi nu mută nicio stare pe alt cadru
        k = int((a + start) * fps)
        while (t := (k + .5) / fps - start) < b + 1 / fps:
            if t > 0:
                cuts.append(t)
            k += 1
    cuts = [c for c in cuts if c < dur] + [dur]
    out, last = [], None
    for a, b in zip(cuts, cuts[1:]):
        rows = _look(at(params, keys, min(a + .5 / fps, dur) if len(cuts) > 2 else 0), W, H)
        if last and last[2] == rows:
            last[1] = b
            continue
        last = [a, b, rows]
        out.append(last)
    return [f"Dialogue: {layer * 10 + n},{_ts(start + a)},{_ts(start + b)},Title,,0,0,0,,{text}" for a, b, rows in out for n, text in rows]


def header(W: int, H: int, font: str = "Open Sans") -> list[str]:
    return ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Title,{font},40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1", "", "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]


def ff_filter(params: dict, keys: dict[str, list[tuple]], W: int, H: int, fps: float) -> str:
    """Filtrul `ass` al nodului Text+ din Fusion, pe tot clipul."""
    from .captions import FONTS_DIR
    from .grade import _store, ffpath

    doc = "\n".join([*header(W, H), *events(params, keys, 0, 6 * 3600, W, H, fps)]) + "\n"
    f = _store("title", ".ass", {"doc": doc}, lambda p: open(p, "w", encoding="utf-8").write(doc))
    return f"ass=filename='{ffpath(f)}':fontsdir='{ffpath(FONTS_DIR)}'"
