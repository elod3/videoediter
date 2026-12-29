"""Nodul „grade”: un corector complet, cu controalele și valorile din pagina Color a lui DaVinci Resolve.

O SINGURĂ matematică: `apply()` (numpy). Din ea se coace un LUT 3D, iar același LUT îl aplică și placa video în
aplicație (vedit/app/viewer.py) și ffmpeg la randare. De asta ce vezi în aplicație e ce iese la export.

Definițiile controalelor vin din manualul public Resolve 21; scările și curbele sunt potrivite după măsurători pe o
miră trecută prin Resolve 21.1. Formulele sunt ale noastre: diferă în medie cu cel mult ~2 trepte din 255.

Ordinea într-un nod: temp/tint → lift/gamma/gain/offset → rgb mixer → contrast → shadows/highlights → color boost, sat, hue →
curbe → curbe de nuanță. Cheia (qualifier × fereastră) se citește din imaginea care INTRĂ în nod.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import re
import subprocess
from contextvars import ContextVar
from pathlib import Path

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
_PT = r"-?\d(?:\.\d{1,5})?"
CURVE_RE = re.compile(rf"(?:{_PT}:{_PT})(?: {_PT}:{_PT}){{1,31}}")
CURVES = {"c_y": "Y", "c_r": "R", "c_g": "G", "c_b": "B"}
HUE_CURVES = {"hh": "Hue vs Hue", "hs": "Hue vs Sat", "hl": "Hue vs Lum", "ls": "Lum vs Sat", "ss": "Sat vs Sat"}
WINDOWS = ["none", "circle", "linear", "gradient"]
BLURS = ["blur", "sharpen", "mist"]
# HDR: zonele, cu pragul lor în stopuri față de griul de 18% și sensul (-1 = sub prag, 1 = peste, 0 = tot)
ZONES = {"bk": ("Black", -4.0, -1), "dk": ("Dark", -1.5, -1), "sh": ("Shadow", 1.0, -1), "lt": ("Light", -1.0, 1), "hi": ("Highlight", 1.5, 1),
         "sp": ("Specular", 2.2, 1), "gl": ("Global", 0.0, 0)}
SLICES = {"red": ("Red", 0), "skin": ("Skin", 24), "yel": ("Yellow", 60), "grn": ("Green", 120), "cyn": ("Cyan", 180), "blu": ("Blue", 240), "mag": ("Magenta", 300)}
MAX_PINS = 16
_PIN = r"-?[01](?:\.\d{1,4})?"
PINS_RE = re.compile(rf"(?:{_PIN}:{_PIN}:{_PIN}:{_PIN}:{_PIN})(?: {_PIN}:{_PIN}:{_PIN}:{_PIN}:{_PIN}){{0,{MAX_PINS - 1}}}")
STILL: ContextVar[bool] = ContextVar("vedit_grade_still", default=False)     # un singur cadru: nu se coc secvențe întregi


def _n(lo, hi, d, label=""):
    return {"min": lo, "max": hi, "def": d, "label": label, "anim": True}


PARAMS: dict[str, dict] = {
    "on": {**_n(0, 1, 1, "nodul e pornit"), "anim": False},
    **{f"lift_{c}": _n(-2, 2, 0, f"lift {c.upper()}") for c in "yrgb"},
    **{f"gamma_{c}": _n(-1, 1, 0, f"gamma {c.upper()}") for c in "yrgb"},
    **{f"gain_{c}": _n(0, 16, 1, f"gain {c.upper()}") for c in "yrgb"},
    **{f"offset_{c}": _n(-175, 225, 25, f"offset {c.upper()}") for c in "rgb"},
    "temp": _n(-4000, 4000, 0, "temperatură (+ = mai cald)"),
    "tint": _n(-100, 100, 0, "tentă (+ = magenta)"),
    "contrast": _n(0, 2, 1, "contrast"),
    "pivot": _n(0, 1, 0.435, "pivotul contrastului"),
    "boost": _n(-100, 100, 0, "color boost (vibrance)"),
    "shad": _n(-100, 100, 0, "shadows"),
    "high": _n(-100, 100, 0, "highlights"),
    "sat": _n(0, 100, 50, "saturație (50 = neschimbat)"),
    "hue": _n(0, 100, 50, "rotirea nuanțelor (50 = neschimbat)"),
    "lummix": _n(0, 100, 100, "lum mix"),
    # RGB Mixer: cât din fiecare canal de intrare (a doua literă) intră în cel de ieșire (prima)
    **{f"mx_{a}{b}": _n(-2, 2, int(a == b), f"mixer: {b.upper()} în {a.upper()}") for a in "rgb" for b in "rgb"},
    **{k: {"curve": True, "def": "", "label": f"curba {v} („x:y x:y”)"} for k, v in CURVES.items()},
    **{k: {"curve": True, "def": "", "label": f"{v} (0.5 = neutru)"} for k, v in HUE_CURVES.items()},
    # Log Wheels: umbre, tonuri medii, lumini, cu granițele lor
    **{f"log{z}_{c}": _n(-2, 2, 0, f"{n} {c.upper()}") for z, n in (("s", "shadow"), ("m", "midtone"), ("h", "highlight")) for c in "rgb"},
    "log_lo": _n(0, 1, .333, "low range"), "log_hi": _n(0, 1, .55, "high range"),
    # HDR Wheels, pe zone
    **{f"z{z}_{k}": q for z, (n, _, _) in ZONES.items() for k, q in (
        ("e", _n(-6, 6, 0, f"{n}: exposure (stopuri)")), ("s", _n(0, 3, 1, f"{n}: saturation")), ("x", _n(-1, 1, 0, f"{n}: balans X")), ("y", _n(-1, 1, 0, f"{n}: balans Y")))},
    **{f"z{z}_f": _n(0, 2, .22 if z != "dk" else .2, f"{n}: falloff") for z, (n, *_) in ZONES.items() if z != "gl"},
    "hd_temp": _n(-4000, 4000, 0, "HDR temp"), "hd_tint": _n(-100, 100, 0, "HDR tint"), "hd_hue": _n(-180, 180, 0, "HDR hue (°)"),
    "hd_cont": _n(0, 3, 1, "HDR contrast"), "hd_piv": _n(-4, 4, 0, "HDR pivot (stopuri)"), "hd_ofs": _n(-.5, .5, 0, "black offset"),
    # ColorSlice
    "cs_den": _n(-2, 2, 0, "density"), "cs_dep": _n(-1, 1, 0, "density depth"), "cs_sat": _n(0, 4, 1, "saturation"), "cs_bal": _n(-1, 1, 0, "saturation balance"),
    "cs_sdep": _n(-1, 1, 0, "saturation depth"), "cs_hue": _n(-1, 1, 0, "hue"),
    **{f"cs{z}_{k}": q for z, (n, _) in SLICES.items() for k, q in (
        ("c", _n(-1, 1, 0, f"{n}: center")), ("h", _n(-1, 1, 0, f"{n}: hue")), ("d", _n(-2, 2, 0, f"{n}: density")), ("s", _n(0, 4, 1, f"{n}: saturation")))},
    # Color Warper: ace „x:y:dx:dy:rază” în planul de cromă
    "warp": {"pins": True, "def": "", "label": "acele din Color Warper („x:y:dx:dy:rază”)"},
    # Blur / Sharpen / Mist; 0.5 = nimic, peste = blur, sub = sharpen
    "bl_mode": {"enum": BLURS, "def": "blur", "label": "paleta Blur: modul"},
    **{f"bl_{c}": _n(0, 1, .5, f"radius {c.upper()}") for c in "rgb"},
    **{f"br_{c}": _n(0, 1, .5, f"H/V ratio {c.upper()}") for c in "rgb"},
    **{f"bs_{c}": _n(0, 1, .25, f"scaling {c.upper()}") for c in "rgb"},
    "bl_mix": _n(0, 100, 100, "mix"),
    "md": _n(-100, 100, 0, "mid/detail"),
    # Motion Effects
    "n_fr": {**_n(0, 5, 0, "temporal NR: cadre"), "anim": False}, "n_tl": {**_n(0, 100, 0, "temporal luma"), "anim": False}, "n_tc": {**_n(0, 100, 0, "temporal chroma"), "anim": False},
    "n_rad": {"enum": ["small", "medium", "large"], "def": "small", "label": "spatial NR: raza"},
    "n_sl": {**_n(0, 100, 0, "spatial luma"), "anim": False}, "n_sc": {**_n(0, 100, 0, "spatial chroma"), "anim": False},
    "n_mb": {**_n(0, 100, 0, "motion blur"), "anim": False},
    # qualifier HSL
    "q_on": _n(0, 1, 0, "qualifier pornit"),
    "q_hc": _n(0, 1, 0.05, "hue centru"), "q_hw": _n(0, 1, 0.15, "hue lățime"), "q_hs": _n(0, 0.5, 0.05, "hue soft"),
    "q_sl": _n(0, 1, 0.1, "sat low"), "q_sh": _n(0, 1, 1, "sat high"), "q_ss": _n(0, 0.5, 0.05, "sat soft"),
    "q_ll": _n(0, 1, 0, "lum low"), "q_lh": _n(0, 1, 1, "lum high"), "q_ls": _n(0, 0.5, 0.05, "lum soft"),
    "q_blur": _n(0, 5, 0, "blur radius al cheii (% din cadru)"),
    # power window, în cadrul final: centru 0..1, jumătăți de axe în fracții din latura mică
    "w_shape": {"enum": WINDOWS, "def": "none", "label": "power window"},
    "w_x": _n(-0.5, 1.5, 0.5, "pan"), "w_y": _n(-0.5, 1.5, 0.5, "tilt"),
    "w_w": _n(0.01, 3, 0.3, "lățime"), "w_h": _n(0.01, 3, 0.3, "înălțime"),
    "w_rot": _n(-180, 180, 0, "rotire"), "w_soft": _n(0, 2, 0.25, "softness"),
    "inv": _n(0, 1, 0, "cheia inversată"),
    "key": _n(0, 1, 1, "key output gain"),
}


for _k, _v in PARAMS.items():
    if _k.startswith(("bl_", "br_", "bs_")) or _k in ("md", "q_on", "q_blur", "inv", "key"):
        _v["anim"] = False                                # la export n-ar avea cum să se schimbe de la un cadru la altul


def val(p: dict, k: str):
    return p.get(k, PARAMS[k]["def"])


def clean_curve(v) -> str:
    """Punctele unei curbe, „x:y x:y”: doar numere, sortate după x."""
    if v in ("", None):
        return ""
    if not isinstance(v, str) or not CURVE_RE.fullmatch(v):
        raise ValueError("nodul grade: curba se scrie „x:y x:y”, cu 2-32 de puncte")
    pts = {round(float(a), 4): round(float(b), 4) for a, b in (q.split(":") for q in v.split())}
    if len(pts) < 2:
        raise ValueError("nodul grade: curba are nevoie de cel puțin 2 puncte diferite")
    return " ".join(f"{min(max(x, 0), 1):g}:{min(max(y, 0), 1):g}" for x, y in sorted(pts.items()))


def clean_pins(v) -> str:
    """Acele din Color Warper: cel mult 16, numai numere."""
    if v in ("", None):
        return ""
    if not isinstance(v, str) or not PINS_RE.fullmatch(v):
        raise ValueError("nodul grade: warp se scrie „x:y:dx:dy:rază”, separate prin spațiu, cu valori între -1 și 1")
    return v


def pins(s: str) -> list[list[float]]:
    return [[float(x) for x in q.split(":")] for q in s.split()]


# ---------------- keyframe-uri ----------------
def animated(p: dict) -> bool:
    return bool(p.get("_anim"))


def at(p: dict, t: float) -> dict:
    """Parametrii nodului la momentul `t` din sursă (cheile stau în `_anim`)."""
    if not animated(p):
        return p
    from .nodes import interp

    return {**{k: v for k, v in p.items() if k != "_anim"}, **{k: interp([(r["t"], r["v"], r.get("ease", "smooth")) for r in rows], t) for k, rows in p["_anim"].items()}}


def points(s: str) -> list[tuple[float, float]]:
    return [tuple(map(float, q.split(":"))) for q in s.split()] if s else []


# ---------------- curbe ----------------
def spline(pts: list[tuple[float, float]], x, periodic: bool = False):
    """Cubică monotonă (Fritsch-Carlson): trece prin puncte fără să le depășească între ele."""
    if periodic:
        pts = [(a - 1, b) for a, b in pts] + pts + [(a + 1, b) for a, b in pts]
    # după rotunjiri sau înfășurare două puncte pot avea același x
    keep = [q for i, q in enumerate(pts) if i == 0 or q[0] - pts[i - 1][0] > 1e-5]
    if len(keep) == 1:
        return np.full_like(x, keep[0][1])
    X, Y = (np.array(v, np.float64) for v in zip(*keep))
    h, d = np.diff(X), np.diff(Y) / np.diff(X)
    m = np.concatenate([[d[0]], np.zeros(len(d) - 1), [d[-1]]])
    for i in range(1, len(d)):
        if d[i - 1] * d[i] > 0:
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (a + b) / (a / d[i - 1] + b / d[i])
    q = np.clip(x, X[0], X[-1])
    i = np.clip(np.searchsorted(X, q, side="right") - 1, 0, len(h) - 1)
    t = (q - X[i]) / h[i]
    y = ((1 + 2 * t) * (1 - t) ** 2 * Y[i] + t * (1 - t) ** 2 * h[i] * m[i]
         + t * t * (3 - 2 * t) * Y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])
    return y.astype(np.float32)


# ---------------- unelte de culoare ----------------
def _hsv(rgb):
    mx, mn = rgb.max(-1), rgb.min(-1)
    c = mx - mn
    s = np.where(mx > 1e-6, c / np.maximum(mx, 1e-6), 0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    k = np.maximum(c, 1e-6)
    h = np.where(mx == r, (g - b) / k % 6, np.where(mx == g, (b - r) / k + 2, (r - g) / k + 4)) / 6
    return np.where(c > 1e-6, h, 0) % 1.0, np.clip(s, 0, 1), mx


def _rotate(rgb, turn):
    """Rotește nuanța în planul de crominanță, cu luma păstrată. `turn`: fracție de cerc (scalar sau pe pixel)."""
    y = rgb @ LUMA
    cb, cr = rgb[..., 2] - y, rgb[..., 0] - y          # nescalate: așa se rotesc barele măsurate în Resolve
    a = 2 * np.pi * np.asarray(turn, np.float32)
    c, s = np.cos(a), np.sin(a)
    cb, cr = cb * c - cr * s, cb * s + cr * c
    r, b = y + cr, y + cb
    g = (y - LUMA[0] * r - LUMA[2] * b) / LUMA[1]
    return np.stack([r, g, b], -1)


def balance(temp: float, tint: float) -> np.ndarray:
    """Câștigul canalelor pentru Temp și Tint, măsurat pe griuri în Resolve (Temp 1000, Tint 30); luma albului rămâne."""
    k = np.exp(temp / 1000 * np.log([1.100, .985, .833]) + tint / 30 * np.log([1.040, .982, 1.033]))
    return (k / float(LUMA @ k)).astype(np.float32)


def _lgg(x, lift, gamma, gain):
    """Lift ține albul pe loc, gain ține negrul, gamma ține ambele capete. Scările sunt măsurate pe o miră în
    Resolve 21.1: lift 0,10 ridică negrul cu 0,20; gamma g dă exponentul 1/(1+4g), iar -g dă 1+4g."""
    x = x * gain
    x = x + 2 * lift * (1 - x)
    if gamma:
        g = 1 + 4 * gamma if gamma > 0 else 1 / (1 - 4 * gamma)
        x = np.where((x > 0) & (x < 1), np.clip(x, 0, 1) ** (1 / g), x)
    return x


# Răspunsul măsurat în Resolve 21.1 pe o rampă de gri (nivelurile _RAMP): curbele n-au o formulă publică.
_RAMP = np.array([0, .051, .151, .252, .351, .452, .551, .651, .751, .851, .951, 1])
_SCURVE = np.array([[.041, .125, .222, .335, .455, .573, .687, .789, .877, .960],
                    [.031, .094, .182, .312, .459, .604, .737, .836, .908, .970],
                    [.012, .035, .083, .217, .477, .733, .874, .933, .965, .987]])      # contrast 1,15 · 1,3 · 1,6
_SHAD = np.array([0, .048, .074, .079, .078, .070, .058, .044, .031, .019, .006, 0])         # shadows +50
_HIGH = np.array([0, .002, .004, .013, .024, .039, .057, .076, .099, .124, .149, .160])         # highlights -50


def _logit(x):
    return np.log(x / (1 - x))


def _sfit():
    """Cât se mută fiecare nivel în logit: a·(c-1) + b·(c-1)², potrivit pe cele trei contraste măsurate."""
    c = np.array([.15, .3, .6])
    d = _logit(_SCURVE) - _logit(_RAMP[1:-1])
    return np.linalg.lstsq(np.stack([c, c * c], 1), d, rcond=None)[0]


_SFIT = _sfit()


def _contrast(x, c, p):
    """S în jurul pivotului când contrastul crește (capetele nu se taie), liniar când scade."""
    if c == 1:
        return x
    p = min(max(p, 0.02), 0.98)
    if c < 1:
        return p + (x - p) * c
    q = np.clip(x, 1e-5, 1 - 1e-5)
    # curba e măsurată cu pivotul 0,435; alt pivot mută același S
    t = _logit(q) - _logit(p) + _logit(0.435)
    k = c - 1
    d = np.interp(t, _logit(_RAMP[1:-1]), _SFIT[0] * k + _SFIT[1] * k * k)
    s = 1 / (1 + np.exp(-(_logit(q) + d)))
    return np.where((x <= 0) | (x >= 1), x, s)


def _tone(y, shad, high):
    """Shadows și Highlights pe luma. Sensul nemăsurat (umbre în jos, lumini în sus) e inversa celui măsurat."""
    for amount, table, sign in ((shad / 50, _SHAD, 1), (-high / 50, _HIGH, -1)):
        if amount:
            to = _RAMP + sign * abs(amount) * table
            a, b = (_RAMP, to) if amount > 0 else (to, _RAMP)
            y = np.where(y > a[-1], y + b[-1] - a[-1], np.where(y < a[0], y + b[0] - a[0], np.interp(y, a, b)))
    return y


def _dirs(x: float, y: float) -> np.ndarray:
    """Balansul unei roți (x, y) ca exponent pe canale, cu suma zero: roșul la 103°, ca pe vectorscop."""
    a = np.deg2rad([103, 223, 343])
    return (x * np.cos(a) + y * np.sin(a)).astype(np.float32)


def _log(x, v):
    y = np.clip(x @ LUMA, 0, 1)
    lo, hi = min(v("log_lo"), v("log_hi") - .02), v("log_hi")
    s = 1 - _smooth(0, max(lo, .02), y)
    h = _smooth(hi, 1, y)
    for z, w in (("s", s), ("m", (1 - s) * (1 - h)), ("h", h)):
        x = x + w[..., None] * np.array([v(f"log{z}_{c}") for c in "rgb"], np.float32) / 2
    return x


def _hdr(x, v):
    """HDR Wheels: expunere, culoare și saturație pe zone de lumină, în lumină liniară, în stopuri față de 18%."""
    neg = np.minimum(x, 0)
    lin = np.maximum(x, 0) ** 2.4
    if v("hd_temp") or v("hd_tint"):
        lin = lin * balance(v("hd_temp"), v("hd_tint")) ** 2.4
    stops = np.log2(np.maximum(lin @ LUMA, 1e-6) / .18)
    if v("hd_cont") != 1:
        to = (stops - v("hd_piv")) * v("hd_cont") + v("hd_piv")
        lin = lin * (2 ** np.clip(to - stops, -12, 12))[..., None]
        stops = to
    sat = np.ones_like(stops)
    gain = np.zeros_like(lin)
    for z, (_, edge, side) in ZONES.items():
        e, s, q = v(f"z{z}_e"), v(f"z{z}_s"), _dirs(v(f"z{z}_x"), v(f"z{z}_y"))
        if not e and s == 1 and not q.any():
            continue
        w = np.ones_like(stops)
        if side:                                          # falloff-ul e jumătatea trecerii, în stopuri (0,22 → ~2 stopuri)
            half = max(.1 + v(f"z{z}_f") * 4.5, .8 * abs(e))      # o trecere mai scurtă ar răsturna tonurile
            w = _smooth(edge - half, edge + half, stops)
            w = w if side > 0 else 1 - w
        gain = gain + w[..., None] * (e + 2 * q)
        sat = sat * (1 + w * (s - 1))
    lin = lin * 2 ** gain
    if (sat != 1).any():
        y = (lin @ LUMA)[..., None]
        lin = np.maximum(y + (lin - y) * sat[..., None], 0)
    x = lin ** (1 / 2.4) + neg
    if v("hd_hue"):
        x = _rotate(x, v("hd_hue") / 360)
    if v("hd_ofs"):
        x = x + v("hd_ofs") * (1 - x)
    return x


def _slice(x, v):
    """ColorSlice: fiecare vector de culoare cu centrul, nuanța, densitatea (mai închis, ca pe film) și saturația lui."""
    h, s, _ = _hsv(np.clip(x, 0, 1))
    y = np.clip(x @ LUMA, 0, 1)
    sm = _smooth(0, .12, s)                               # griurile rămân griuri
    turn = np.full_like(y, v("cs_hue") / 6)
    den, sat = np.full_like(y, v("cs_den")), np.full_like(y, v("cs_sat"))
    for z, (_, deg) in SLICES.items():
        dh, d, k = v(f"cs{z}_h"), v(f"cs{z}_d"), v(f"cs{z}_s")
        if not dh and not d and k == 1:
            continue
        half = 26 / 360 if z == "skin" else 50 / 360
        off = np.abs((h - deg / 360 - v(f"cs{z}_c") / 12 + .5) % 1 - .5)
        w = 1 - _smooth(half * .25, half, off)
        turn, den, sat = turn + w * dh / 6, den + w * d, sat * (1 + w * (k - 1))
    if v("cs_dep"):
        den = den * np.clip(1 + v("cs_dep") * (1 - 2 * y), 0, 2)
    if v("cs_bal"):
        sat = 1 + (sat - 1) * np.clip(1 + v("cs_bal") * (1 - 2 * s), 0, 2)
    if (turn != 0).any():
        x = _rotate(x, turn * sm)
    Y = (x @ LUMA)[..., None]
    x = Y + (x - Y) * (1 + (sat - 1) * sm)[..., None]
    dark = np.maximum(sat - 1, 0) * v("cs_sdep") + den
    return x * (2 ** (-dark * s * sm))[..., None]


_CB, _CR = np.array([-.1146, -.3854, .5], np.float32), np.array([.5, -.4542, -.0458], np.float32)


def _warp(x, rows):
    """Color Warper: acele împing culorile din jurul lor în planul de cromă; luma rămâne."""
    y, u, w = x @ LUMA, x @ _CB, x @ _CR
    du, dw = np.zeros_like(u), np.zeros_like(u)
    for px, py, dx, dy, r in rows:                        # planul merge de la -1 la 1, adică de două ori Cb și Cr
        k = np.exp(-((2 * u - px) ** 2 + (2 * w - py) ** 2) / (2 * max(abs(r), .02) ** 2))
        du, dw = du + k * dx / 2, dw + k * dy / 2
    u, w = u + du, w + dw
    r, b = y + 1.5748 * w, y + 1.8556 * u
    return np.stack([r, (y - LUMA[0] * r - LUMA[2] * b) / LUMA[1], b], -1)


def _any(p, *pre) -> bool:
    return any(k.startswith(pre) and k in PARAMS and v != PARAMS[k]["def"] for k, v in p.items())


def apply(rgb: np.ndarray, p: dict) -> np.ndarray:
    """Corecția unui nod, fără cheie. rgb: float (..., 3), valori de afișare Rec.709 / gamma 2.4."""
    x = np.asarray(rgb, np.float32)
    v = lambda k: float(val(p, k))  # noqa: E731
    if v("temp") or v("tint"):
        x = x * balance(v("temp"), v("tint"))
    if any(v(f"{w}_{c}") != d for w, d in (("lift", 0), ("gamma", 0), ("gain", 1)) for c in "yrgb"):
        out = np.stack([_lgg(x[..., i], v(f"lift_{c}"), v(f"gamma_{c}"), v(f"gain_{c}")) for i, c in enumerate("rgb")], -1)
        # Y separat de RGB: luma o dă canalul Y, în proporția Lum Mix; legate împreună, diferența e zero
        want = _lgg(x @ LUMA, v("lift_y"), v("gamma_y"), v("gain_y"))
        x = out + (v("lummix") / 100 * (want - out @ LUMA))[..., None]
    if any(v(f"offset_{c}") != 25 for c in "rgb"):
        x = x + np.array([(v(f"offset_{c}") - 25) / 136 for c in "rgb"], np.float32)
    mix = np.array([[v(f"mx_{a}{b}") for b in "rgb"] for a in "rgb"], np.float32)
    if (mix != np.eye(3)).any():
        x = x @ mix.T
    if v("contrast") != 1:                               # și contrastul: luma trece prin curbă, canalele o urmează
        out = _contrast(x, v("contrast"), v("pivot"))
        x = out + (v("lummix") / 100 * (_contrast(x @ LUMA, v("contrast"), v("pivot")) - out @ LUMA))[..., None]
    if v("shad") or v("high"):
        y = x @ LUMA
        q = _tone(y, v("shad"), 0)                       # umbrele se înmulțesc, luminile se adună: așa ies barele măsurate
        x = x * np.where(y > 1e-4, q / np.maximum(y, 1e-4), 1)[..., None] + (_tone(q, 0, v("high")) - q)[..., None]
    if v("boost"):
        _, s, _ = _hsv(np.clip(x, 0, 1))
        y = (x @ LUMA)[..., None]
        x = y + (x - y) * (1 + v("boost") / 100 * (1.25 - 0.96 * s))[..., None]
    if v("sat") != 50:
        y = (x @ LUMA)[..., None]
        x = y + (x - y) * (v("sat") / 50)
    if v("hue") != 50:
        x = _rotate(x, (50 - v("hue")) / 100)
    if _any(p, "logs_", "logm_", "logh_"):
        x = _log(x, v)
    if _any(p, *(f"z{z}_" for z in ZONES), "hd_"):
        x = _hdr(x, v)
    if _any(p, "cs"):
        x = _slice(x, v)
    if val(p, "warp"):
        x = _warp(x, pins(p["warp"]))
    return _curves(x, p).astype(np.float32)


def _curves(x, p):
    for i, k in enumerate(("c_r", "c_g", "c_b")):
        if val(p, k):
            x = x.copy()
            x[..., i] = spline(points(val(p, k)), x[..., i])
    if val(p, "c_y"):  # Y legat de RGB, ca în Resolve cu „gang” pornit: aceeași curbă pe toate canalele
        x = spline(points(val(p, "c_y")), x)
    if any(val(p, k) for k in HUE_CURVES):
        h, s, _ = _hsv(np.clip(x, 0, 1))
        y = np.clip(x @ LUMA, 0, 1)
        fade = np.clip(s / 0.08, 0, 1)  # griurile n-au nuanță: fără treapta asta zgomotul s-ar colora
        k = np.ones_like(y)
        if val(p, "hs"):
            k = k * (1 + (2 * spline(points(val(p, "hs")), h, True) - 1) * fade)
        if val(p, "ls"):
            k = k * 2 * spline(points(val(p, "ls")), y)
        if val(p, "ss"):
            k = k * 2 * spline(points(val(p, "ss")), s)
        turn = (spline(points(val(p, "hh")), h, True) - 0.5) * fade if val(p, "hh") else None
        if turn is not None:
            x = _rotate(x, turn)
        Y = (x @ LUMA)[..., None]
        x = Y + (x - Y) * k[..., None]
        if val(p, "hl"):
            x = x * (1 + (spline(points(val(p, "hl")), h, True) - 0.5) * fade * np.clip(s * 2, 0, 1))[..., None]
    return x


# ---------------- cheia: qualifier și fereastră ----------------
def _smooth(a, b, x):
    if b - a < 1e-6:
        return (x >= b).astype(np.float32)
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def qualify(rgb, p: dict) -> np.ndarray:
    """Cheia HSL (0..1) a culorilor care intră în nod."""
    rgb = np.asarray(rgb, np.float32)
    if not val(p, "q_on"):
        return np.ones(rgb.shape[:-1], np.float32)
    h, s, _ = _hsv(np.clip(rgb, 0, 1))
    y = rgb @ LUMA
    v = lambda k: float(val(p, k))  # noqa: E731
    d = np.abs((h - v("q_hc") + 0.5) % 1 - 0.5)
    k = np.ones_like(y)
    if v("q_hw") < 1:
        k = 1 - _smooth(v("q_hw") / 2, v("q_hw") / 2 + v("q_hs"), d)
        k = np.where(s < 1e-3, 0, k)
    for x, lo, hi, so in ((s, v("q_sl"), v("q_sh"), v("q_ss")), (y, v("q_ll"), v("q_lh"), v("q_ls"))):
        if lo > 0:
            k = k * _smooth(lo - so, lo, x)
        if hi < 1:
            k = k * (1 - _smooth(hi, hi + so, x))
    return k.astype(np.float32)


def window(W: int, H: int, p: dict) -> np.ndarray:
    """Masca ferestrei (H, W), 0..1. Aceeași formulă e și în shaderul din vedit/app/viewer.py."""
    shape = val(p, "w_shape")
    if shape == "none":
        return np.ones((H, W), np.float32)
    v = lambda k: float(val(p, k))  # noqa: E731
    m = min(W, H)
    x = ((np.arange(W, dtype=np.float32) + 0.5) / W - v("w_x")) * W / m
    y = ((np.arange(H, dtype=np.float32) + 0.5) / H - v("w_y"))[:, None] * H / m
    a = np.deg2rad(v("w_rot"))
    u, w = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    soft = v("w_soft")
    if shape == "gradient":
        return (1 - _smooth(-v("w_h") * (0.5 + soft), v("w_h") * (0.5 + soft), w)).astype(np.float32)
    u, w = np.abs(u) / v("w_w"), np.abs(w) / v("w_h")
    d = np.hypot(u, w) if shape == "circle" else np.maximum(u, w)
    return (1 - _smooth(1.0, 1.0 + soft, d)).astype(np.float32)


def keyed(p: dict) -> bool:
    return bool(val(p, "q_on") or val(p, "w_shape") != "none" or val(p, "inv") or val(p, "key") < 1)


# ---------------- ce lucrează pe vecini, nu pe culoare ----------------
def spatial(p: dict) -> list[tuple[list[float], list[float], list[float]]]:
    """Paleta Blur și Mid/Detail: [(sigma orizontal, sigma vertical, cât)] pe R, G, B. Sigma e în fracții din latura
    mică; rezultatul = imaginea + cât·(încețoșata - imaginea): 1 = blur, negativ = claritate."""
    v = lambda k: float(val(p, k))  # noqa: E731
    out, mode = [], val(p, "bl_mode")
    H, V, K = [], [], []
    for c in "rgb":
        e, ratio = (v(f"bl_{c}") - .5) * 2, v(f"br_{c}")
        if mode == "mist":
            s, k = .03 * abs(e), .6 * v("bl_mix") / 100
        elif e >= 0:
            s, k = .04 * e, 1.0
        else:
            s, k = (.0014 if mode == "blur" else .0014 + .006 * v(f"bs_{c}")), e * 8 * v(f"bs_{c}")
        if not e:
            s = k = 0.0
        H.append(s * min(1, 2 * ratio))
        V.append(s * min(1, 2 * (1 - ratio)))
        K.append(k)
    if any(K):
        out.append((H, V, K))
    if v("md"):
        out.append(([.02] * 3, [.02] * 3, [-v("md") / 100 * .8] * 3))
    return out


def temporal(p: dict) -> bool:
    """Motion Effects: cere cadrele vecine sau e prea greu pentru placa video; se vede la pauză și din Render Cache."""
    v = lambda k: float(val(p, k))  # noqa: E731
    return bool(val(p, "on") and ((v("n_fr") and (v("n_tl") or v("n_tc"))) or v("n_sl") or v("n_sc") or v("n_mb")))


def alone(p: dict) -> bool:
    """Nodul nu se poate topi într-un LUT cu următorul."""
    return keyed(p) or bool(spatial(p)) or temporal(p) or any(k.startswith(("q_", "w_")) for k in p.get("_anim", {}))


def neutral(p: dict) -> bool:
    skip = ("q_", "w_", "inv", "key", "on", "pivot", "lummix", "log_", "bl_mode", "bl_mix", "br_", "bs_", "n_", "hd_piv", *(f"z{z}_f" for z in ZONES))
    if val(p, "on") and (temporal(p) or any(not k.startswith(skip) for k in p.get("_anim", {}))):
        return False
    return not val(p, "on") or all(v == PARAMS[k]["def"] for k, v in p.items() if k in PARAMS and not k.startswith(skip))


# ---------------- LUT-uri ----------------
def grid(n: int) -> np.ndarray:
    """Culorile unui LUT n³, cu roșul care variază cel mai repede (ordinea .cube și a texturilor 3D)."""
    a = np.linspace(0, 1, n, dtype=np.float32)
    b, g, r = np.meshgrid(a, a, a, indexing="ij")
    return np.stack([r, g, b], -1)


def bake(chain: list[dict], n: int = 33, t: float = 0.0) -> np.ndarray:
    """(n, n, n, 4): culoarea după toate nodurile din listă + cheia calificatorului (al ultimului, singurul care are)."""
    x = g = grid(n)
    chain = [at(p, t) for p in chain]
    for p in chain:
        if not neutral(p):
            x = apply(x, p)
    k = qualify(g, chain[-1]) if chain else np.ones(g.shape[:-1], np.float32)
    return np.concatenate([np.clip(x, 0, 1), k[..., None]], -1).astype(np.float32)


def fuse(chain: list[dict]) -> list[list[dict]]:
    """Grupează nodurile în trepte: cele fără cheie, unul după altul, se coc într-un singur LUT (în float, deci
    ce un nod împinge peste alb următorul poate recupera); un nod cu cheie e o treaptă singur."""
    out: list[list[dict]] = []
    for p in chain:
        if neutral(p):
            continue
        if alone(p) or not out or alone(out[-1][-1]):
            out.append([p])
        else:
            out[-1].append(p)
    return out


def ffpath(p) -> str:
    """O cale într-o opțiune de filtru ffmpeg, între apostrofuri: pe Windows `C:` s-ar citi ca separator."""
    return str(p).replace("\\", "/").replace(":", r"\:")


def _store(kind: str, ext: str, data: dict, write) -> Path:
    from .project import home

    key = hashlib.sha256(json.dumps([kind, "v1", data], sort_keys=True).encode()).hexdigest()[:20]
    out = home() / ".grades" / f"{kind}_{key}{ext}"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(f".{os.getpid()}_{threading.get_ident()}_{out.name}")
        write(tmp)
        tmp.replace(out)
    return out


def write_cube(path, table: np.ndarray) -> None:
    n = table.shape[0]
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        np.savetxt(f, table.reshape(-1, 3), fmt="%.6f")


# intrarea poate fi YUV fără etichetă: matricea se spune explicit, altfel ffmpeg presupune BT.601
HOLD = "tpad=stop=-1:stop_mode=clone"      # secvența ține cât clipul, nu clipul cât ea
TO_RGB = "scale=in_color_matrix=bt709,format=gbrp16le"
TO_YUV = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"


def _video(kind: str, data: dict, w: int, h: int, pix: str, fps: float, frames) -> Path:
    """O secvență fără pierderi (LUT-uri sau măști, câte una pe cadru), scrisă o dată și ținută în .grades."""
    def write(f):
        from .ff import ffmpeg_bin

        q = subprocess.Popen([ffmpeg_bin(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", pix, "-s", f"{w}x{h}", "-r", f"{fps:g}", "-i", "-",
                              "-c:v", "ffv1", "-g", "1", "-f", "matroska", str(f)], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for x in frames():
                q.stdin.write(x.tobytes())
        except BrokenPipeError:
            pass
        err = q.communicate()[1]
        if q.returncode:
            raise RuntimeError(err.decode(errors="replace")[-300:])

    return _store(kind, ".mkv", {**data, "w": w, "h": h, "fps": fps}, write)


def _times(stage: list[dict], pre, fps: float, src0: float, rate: float) -> list[float] | None:
    """Momentele din sursă ale cadrelor de copt; None dacă niciun parametru din `pre` nu e animat. După ultima cheie
    ffmpeg repetă ultimul cadru."""
    last = [rows[-1]["t"] for p in stage for k, rows in p.get("_anim", {}).items() if pre(k)]
    if not last:
        return None
    n = 1 if STILL.get() else min(max(int(math.ceil((max(last) - src0) / max(rate, 1e-6) * fps)) + 2, 1), 60000)
    return [src0 + k / fps * rate for k in range(n)]


def _u16(a) -> np.ndarray:
    return (np.clip(a, 0, 1) * 65535 + .5).astype("<u2")


def _hald(stage, times, key: bool, fps) -> str:
    """LUT-ul animat: câte un Hald CLUT de nivel 6 (36³) pe cadru."""
    def frames():
        last = sig = None
        for t in times:
            now = [at(p, t) for p in stage]
            if now != sig:
                b = bake(now, 36)
                sig, last = now, _u16(np.repeat(b[..., 3:], 3, -1) if key else b[..., :3]).reshape(216, 216, 3)
            yield last

    return ffpath(_video("hald", {"chain": stage, "key": key, "t": [times[0], times[-1], len(times)]}, 216, 216, "rgb48le", fps, frames))


def _spatial_ff(p: dict, tag: str, src: str, out: str, W: int, H: int) -> list[str]:
    rows, m, cur = [], min(W, H), src
    ops = spatial(p)
    for j, (h, v, k) in enumerate(ops):
        nxt = out if j == len(ops) - 1 else f"{tag}s{j}"
        a, b = f"{tag}s{j}a", f"{tag}s{j}b"
        same = len({(x, y, z) for x, y, z in zip(h, v, k)}) == 1
        sets = [(7, h[0], v[0], k[0])] if same else [(mask, h[c], v[c], k[c]) for c, mask in ((0, 4), (1, 1), (2, 2)) if k[c]]       # planele gbrp: G, B, R
        blur = ",".join(f"gblur=sigma={max(x * m, .01):.4f}:sigmaV={max(y * m, .01):.4f}:steps=3:planes={q}" for q, x, y, _ in sets)
        rows.append(f"[{cur}]split[{a}][{b}0]")
        rows.append(f"[{b}0]{blur}" + (f",split={len(sets)}" if len(sets) > 1 else "") + "".join(f"[{b}{i + 1}]" for i in range(len(sets))))
        for i, (q, _, _, z) in enumerate(sets):
            to = nxt if i == len(sets) - 1 else f"{a}{i}"
            rows.append(f"[{a}][{b}{i + 1}]mix=inputs=2:weights='{1 - z:.5f} {z:.5f}':scale=1:planes={q}[{to}]")
            a = to
        cur = nxt
    return rows


def _motion_ff(p: dict, W: int, H: int) -> str:
    """Motion Effects, înaintea culorii nodului: reducere de zgomot în timp și în cadru, motion blur."""
    v = lambda k: float(val(p, k))  # noqa: E731
    f = []
    if v("n_fr") and (v("n_tl") or v("n_tc")):
        a, c = v("n_tl") / 100 * .12, v("n_tc") / 100 * .12
        f.append(f"atadenoise=0a={a:.4f}:0b={a * 2:.4f}:1a={c:.4f}:1b={c * 2:.4f}:2a={c:.4f}:2b={c * 2:.4f}:s={int(v('n_fr')) * 2 + 3}")
    r = {"small": .0018, "medium": .0035, "large": .006}[val(p, "n_rad")] * min(W, H)
    for k, planes in (("n_sl", 1), ("n_sc", 6)):
        if v(k):
            f.append(f"bilateral=sigmaS={max(r, .8):.3f}:sigmaR={v(k) / 100 * .12:.4f}:planes={planes}")
    if f:
        f = ["scale=out_color_matrix=bt709:out_range=tv", "format=yuv444p12le", *f, "scale=in_color_matrix=bt709:in_range=tv", "format=gbrp16le"]
    if v("n_mb"):
        f.append(f"tmix=frames={2 * max(1, round(v('n_mb') / 25)) + 1}")
    return "".join(x + "," for x in f)


def ff_stage(stage: list[dict], tag: str, src: str, out: str, W: int, H: int, n: int = 65,
             fps: float = 30.0, src0: float = 0.0, rate: float = 1.0) -> list[str]:
    """Lanțurile ffmpeg ale unei trepte, din eticheta `src` în `out`. `fps`, `src0`, `rate`: pentru keyframe-uri."""
    if any(map(animated, stage)):
        return _ff_anim(stage, tag, src, out, W, H, n, fps, src0, rate)
    return _ff_chain(stage, tag, src, out, W, H, n)


def _ff_anim(stage, tag, src, out, W, H, n, fps, src0, rate) -> list[str]:
    win = _times(stage, lambda k: k.startswith("w_"), fps, src0, rate)
    key = _times(stage, lambda k: k.startswith("q_"), fps, src0, rate)
    col = _times(stage, lambda k: not k.startswith(("w_", "q_")), fps, src0, rate)
    p, cw, ch = stage[-1], max(2, W // 4 * 2), max(2, H // 4 * 2)
    mats = {}
    if win:
        def frames():
            last = sig = None
            for t in win:
                now = {k: v for k, v in at(p, t).items() if k.startswith("w_")}
                if now != sig:
                    sig, last = now, _u16(window(cw, ch, now))
                yield last

        f = _video("wins", {"w": {k: v for k, v in p.items() if k.startswith("w_")}, "a": {k: v for k, v in p["_anim"].items() if k.startswith("w_")},
                            "t": [win[0], win[-1], len(win)]}, cw, ch, "gray16le", fps, frames)
        mats["win"] = f"movie=filename='{ffpath(f)}',{HOLD},scale={W}:{H}:flags=bilinear,format=gbrp16le"
    if key:
        mats["key"] = _hald([p], key, True, fps)
    if col:
        mats["col"] = _hald(stage, col, False, fps)
    return _ff_chain([at(q, src0) for q in stage], tag, src, out, W, H, n, mats)


def _ff_chain(stage, tag, src, out, W, H, n, mats=None) -> list[str]:
    p, mats = stage[-1], mats or {}

    def lut_from(what, a, b, pre=""):
        """Un LUT din fișier .cube sau, animat, din secvența Hald."""
        if what in mats:
            return [f"movie=filename='{mats[what]}',{HOLD},format=rgb48le[{b}h]", f"[{a}]{pre}format=rgb48le[{b}m]", f"[{b}m][{b}h]haldclut=interp=tetrahedral:shortest=1,format=gbrp16le[{b}]"]     # haldclut încurcă planele la gbrp
        return None

    if mats or spatial(p) or temporal(p):
        cube = None if "col" in mats else _store("lut", ".cube", {"chain": stage, "n": n}, lambda f: write_cube(f, bake(stage, n)[..., :3]))
        pre, has = _motion_ff(p, W, H), bool(spatial(p))
        g = f"{tag}_g" if keyed(p) or "win" in mats or "key" in mats else out
        mid = f"{tag}_gs" if has else g
        a, b, k = (f"{tag}_{c}" for c in "abk")
        rows = [f"[{src}]{TO_RGB},split=3[{a}][{b}][{k}]"] if g != out else [f"[{src}]{TO_RGB}[{b}]"]
        rows += lut_from("col", b, mid, pre) or [f"[{b}]{pre}lut3d=file='{ffpath(cube)}':interp=tetrahedral[{mid}]"]
        if has:
            rows += _spatial_ff(p, f"{tag}_", mid, g, W, H)
        return rows if g == out else rows + _mask_ff(p, tag, W, H, n, mats, lut_from, out)
    cube = _store("lut", ".cube", {"chain": stage, "n": n}, lambda f: write_cube(f, bake(stage, n)[..., :3]))
    lut = f"lut3d=file='{ffpath(cube)}':interp=tetrahedral"
    if not keyed(p):
        return [f"[{src}]{TO_RGB},{lut}[{out}]"]
    a, b, k, g = (f"{tag}_{c}" for c in "abkg")
    return [f"[{src}]{TO_RGB},split=3[{a}][{b}][{k}]", f"[{b}]{lut}[{g}]", *_mask_ff(p, tag, W, H, n, mats, lut_from, out)]


def _mask_ff(p, tag, W, H, n, mats, lut_from, out) -> list[str]:
    """Cheia nodului (qualifier × fereastră) și amestecul: din imaginea intrată `a`, cea corectată `g` și copia pentru cheie `k`."""
    a, k, w, g, m = (f"{tag}_{c}" for c in "akwgm")
    q = {x: v for x, v in p.items() if x.startswith("q_")}
    kc = _store("key", ".cube", {"q": q, "n": n},
                lambda f: write_cube(f, np.repeat(bake([p], n)[..., 3:], 3, -1)))
    win = {x: v for x, v in p.items() if x.startswith("w_")}

    def mask(f):
        import cv2

        ok, buf = cv2.imencode(".png", (window(W, H, p) * 65535 + 0.5).astype(np.uint16))
        if not ok:
            raise RuntimeError("masca ferestrei nu s-a putut scrie")
        Path(f).write_bytes(buf.tobytes())   # nu cv2.imwrite: pe Windows nu știe căi cu diacritice

    png = _store("win", ".png", {"w": win, "W": W, "H": H}, mask)
    gain = float(val(p, "key"))
    final = f"(1-val/maxval)*{gain:.5f}*maxval" if val(p, "inv") else f"val*{gain:.5f}"
    blur = f",gblur=sigma={min(W, H) * float(val(p, 'q_blur')) / 100:.3f}" if val(p, "q_blur") else ""
    return [
        mats.get("win", f"movie=filename='{ffpath(png)}',format=gbrp16le") + f"[{w}]",
        *([*lut_from("key", k, f"{k}h"), f"[{k}h]null{blur}[{k}q]"] if "key" in mats else [f"[{k}]lut3d=file='{ffpath(kc)}':interp=tetrahedral{blur}[{k}q]"]),
        f"[{k}q][{w}]blend=all_mode=multiply:{'shortest=1' if 'win' in mats else 'eof_action=repeat'},"
        f"lutrgb=r='{final}':g='{final}':b='{final}'[{m}]",
        f"[{a}][{g}][{m}]maskedmerge[{out}]",
    ]


# ---------------- automat ----------------
def white_balance(patch) -> dict:
    """Pipeta de balans: Temp și Tint care fac gri culoarea aleasă."""
    x = np.clip(np.asarray(patch, np.float64), .02, 1)
    A = np.stack([np.log([1.100, .985, .833]) / 1000, np.log([1.040, .982, 1.033]) / 30, np.ones(3)], 1)
    t, n, _ = np.linalg.solve(A, -np.log(x))
    return {"temp": round(float(np.clip(t, -4000, 4000)), 1), "tint": round(float(np.clip(n, -100, 100)), 2)}


def point(patch, white: bool) -> dict:
    """Black Point / White Point: culoarea aleasă devine negru (din lift) sau alb (din gain)."""
    x = np.asarray(patch, np.float64)
    if white:
        return {f"gain_{c}": round(float(np.clip(1 / max(v, .1), .2, 8)), 4) for c, v in zip("yrgb", [x @ LUMA, *x])}
    return {f"lift_{c}": round(float(np.clip(-v / (2 * max(1 - v, .1)), -1, 0)), 4) for c, v in zip("yrgb", [x @ LUMA, *x])}


def auto_balance(rgb: np.ndarray) -> dict:
    """Butonul A: negrul și albul fiecărui canal aduse la același nivel, plus puțin contrast (din cadrul curent)."""
    x = np.asarray(rgb, np.float32).reshape(-1, 3)
    if x.max() > 1.5:
        x = x / 255
    lo, hi = np.percentile(x, 0.5, axis=0), np.percentile(x, 99.5, axis=0)
    hi = np.maximum(hi, lo + 0.1)
    black, white = 0.02, float(min(0.96, max(0.8, hi.mean())))
    # vrem f(lo)=black, f(hi)=white cu f(x) = x·g + l·(1 - x·g)
    s = (white - black) / (hi - lo)
    o = np.clip(black - lo * s, -0.4, 0.4)
    g = np.clip(s / (1 - o), 0.4, 2.5)
    out = {}
    for name, v in (("lift", o), ("gain", g)):
        out |= {f"{name}_{c}": round(float(v[i]), 4) for i, c in enumerate("rgb")}
        out[f"{name}_y"] = round(float(v @ LUMA), 4)
    return out
