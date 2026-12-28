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
import os
import re
from pathlib import Path

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
_PT = r"-?\d(?:\.\d{1,5})?"
CURVE_RE = re.compile(rf"(?:{_PT}:{_PT})(?: {_PT}:{_PT}){{1,31}}")
CURVES = {"c_y": "Y", "c_r": "R", "c_g": "G", "c_b": "B"}
HUE_CURVES = {"hh": "Hue vs Hue", "hs": "Hue vs Sat", "hl": "Hue vs Lum", "ls": "Lum vs Sat", "ss": "Sat vs Sat"}
WINDOWS = ["none", "circle", "linear", "gradient"]


def _n(lo, hi, d, label=""):
    return {"min": lo, "max": hi, "def": d, "label": label}


PARAMS: dict[str, dict] = {
    "on": _n(0, 1, 1, "nodul e pornit"),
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


def neutral(p: dict) -> bool:
    skip = ("q_", "w_", "inv", "key", "on", "pivot", "lummix")
    return not val(p, "on") or all(v == PARAMS[k]["def"] for k, v in p.items() if k in PARAMS and not k.startswith(skip))


# ---------------- LUT-uri ----------------
def grid(n: int) -> np.ndarray:
    """Culorile unui LUT n³, cu roșul care variază cel mai repede (ordinea .cube și a texturilor 3D)."""
    a = np.linspace(0, 1, n, dtype=np.float32)
    b, g, r = np.meshgrid(a, a, a, indexing="ij")
    return np.stack([r, g, b], -1)


def bake(chain: list[dict], n: int = 33) -> np.ndarray:
    """(n, n, n, 4): culoarea după toate nodurile din listă + cheia calificatorului (al ultimului, singurul care are)."""
    x = g = grid(n)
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
        if keyed(p) or not out or keyed(out[-1][-1]):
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
        tmp = out.with_name(f".{os.getpid()}_{out.name}")
        write(tmp)
        tmp.replace(out)
    return out


def write_cube(path, table: np.ndarray) -> None:
    n = table.shape[0]
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        np.savetxt(f, table.reshape(-1, 3), fmt="%.6f")


# intrarea poate fi YUV fără etichetă: matricea se spune explicit, altfel ffmpeg presupune BT.601
TO_RGB = "scale=in_color_matrix=bt709,format=gbrp16le"
TO_YUV = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"


def ff_stage(stage: list[dict], tag: str, src: str, out: str, W: int, H: int, n: int = 65) -> list[str]:
    """Lanțurile ffmpeg ale unei trepte, din eticheta `src` în `out`."""
    p = stage[-1]
    cube = _store("lut", ".cube", {"chain": stage, "n": n}, lambda f: write_cube(f, bake(stage, n)[..., :3]))
    lut = f"lut3d=file='{ffpath(cube)}':interp=tetrahedral"
    if not keyed(p):
        return [f"[{src}]{TO_RGB},{lut}[{out}]"]
    a, b, k, w, g, m = (f"{tag}_{c}" for c in "abkwgm")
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
        f"[{src}]{TO_RGB},split=3[{a}][{b}][{k}]",
        f"[{b}]{lut}[{g}]",
        f"movie=filename='{ffpath(png)}',format=gbrp16le[{w}]",
        f"[{k}]lut3d=file='{ffpath(kc)}':interp=tetrahedral{blur}[{k}q]",
        f"[{k}q][{w}]blend=all_mode=multiply:eof_action=repeat,"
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
