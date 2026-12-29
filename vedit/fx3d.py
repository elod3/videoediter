"""Nodurile Fusion „particles” (particule) și „shape3d” (text extrudat și forme 3D cu lumină), desenate cadru cu cadru.

Fiecare cadru depinde doar de momentul lui din sursă: preview-ul unui singur cadru și exportul întreg dau aceeași imagine.
Cadrele stau într-un video cu alfa, în cache-ul comun, și intră în lanț prin `movie`."""
from __future__ import annotations

import math

import numpy as np

STYLES = ("dust", "snow", "sparks", "bokeh", "confetti")
SHAPES = ("text", "plane", "cube", "sphere", "cylinder", "torus")
MOST = 2500                                          # particule vii deodată


def _n(lo, hi, d, label, anim=True):
    return {"min": lo, "max": hi, "def": d, "label": label, **({"anim": True} if anim else {})}


PARTICLES = {
    "style": {"enum": list(STYLES), "def": "dust", "label": "Style"},
    "rate": _n(0, 400, 40, "Number (per second)"), "life": _n(.2, 20, 4, "Lifespan (s)", False),
    "size": _n(.05, 20, 1, "Size"), "var": _n(0, 1, .5, "Size Variance", False),
    "speed": _n(0, 200, 12, "Velocity"), "angle": _n(-180, 180, 90, "Angle"), "spread": _n(0, 360, 40, "Angle Variance", False),
    "gravity": _n(-200, 200, 0, "Gravity", False), "wind": _n(-100, 100, 0, "Wind", False), "turb": _n(0, 20, 2, "Turbulence", False),
    "x": _n(-1, 2, .5, "Region X"), "y": _n(-1, 2, .5, "Region Y"), "w": _n(0, 3, 1, "Region Width", False), "h": _n(0, 3, 1, "Region Height", False),
    "color": {"color": True, "def": "#FFFFFF", "label": "Color"}, "color2": {"color": True, "def": "#FFD9A0", "label": "Color 2"},
    "opacity": _n(0, 1, .8, "Opacity"), "mode": {"enum": ["normal", "add"], "def": "normal", "label": "Apply Mode"}, "seed": _n(0, 9999, 1, "Random Seed", False),
}
SHAPE = {
    "shape": {"enum": list(SHAPES), "def": "text", "label": "Shape"},
    "text": {"text": True, "def": "3D", "label": "Text"}, "font": {"font": True, "def": "Open Sans", "label": "Font"},
    "asset": {"asset": True, "def": "", "label": "Texture"},
    "size": _n(1, 300, 40, "Size"), "depth": _n(0, 2, .25, "Extrusion Depth", False),
    "rx": _n(-3600, 3600, 10, "Rotation X"), "ry": _n(-3600, 3600, -25, "Rotation Y"), "rz": _n(-3600, 3600, 0, "Rotation Z"),
    "x": _n(-1, 2, .5, "Position X"), "y": _n(-1, 2, .5, "Position Y"), "z": _n(-20, .9, 0, "Position Z"),
    "fov": _n(5, 120, 40, "Camera FOV", False),
    "color": {"color": True, "def": "#E8E4DA", "label": "Color"}, "side": {"color": True, "def": "#A8703A", "label": "Side Color"},
    "lx": _n(-180, 180, -35, "Light X"), "ly": _n(-90, 90, 40, "Light Y"), "ambient": _n(0, 1, .35, "Ambient", False), "shine": _n(0, 1, .35, "Specular", False),
    "opacity": _n(0, 1, 1, "Opacity"),
}


def _rgb(h):
    return np.array([int(h.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4)], np.float32) / 255


def _hash(k, seed, j):
    """Număr „la întâmplare” 0..1, același pentru particula k la orice cadru."""
    x = np.sin(k * 12.9898 + j * 78.233 + seed * 37.719) * 43758.5453
    return x - np.floor(x)


# ---------------- particule ----------------
def particles(get, t: float, W: int, H: int) -> np.ndarray:
    """Cadrul de la timpul `t` (secunde din sursă): RGBA uint8 cu alfa drept. `get(param, timp)` dă valoarea."""
    v = lambda k, at=t: get(k, at)  # noqa: E731
    acc = np.zeros((H, W, 4), np.float32)                # culoare premultiplicată + alfa
    life, seed, style = v("life"), v("seed"), v("style")
    top = max(float(get("rate", None)), 1e-6)            # cu keyframe-uri: ritmul maxim; restul se răresc la naștere
    k = np.arange(max(math.ceil((t - life) * top), int(-life * top)), math.floor(t * top) + 1, dtype=np.float64)[-MOST:]
    born = k / top
    if get.keyed("rate") and len(k):
        k = k[_hash(k, seed, 0) * top < np.array([v("rate", max(b, 0)) for b in born])]
        born = k / top
    if not len(k) or v("rate") == 0 and not get.keyed("rate"):
        return np.zeros((H, W, 4), np.uint8)
    age = t - born
    h = lambda j: _hash(k, seed, j)  # noqa: E731
    each = lambda q: np.array([v(q, max(b, 0)) for b in born]) if get.keyed(q) else np.full(len(k), float(v(q)))  # noqa: E731
    a = np.radians(each("angle") + (h(1) - .5) * v("spread"))
    sp = each("speed") / 100 * (.6 + .8 * h(2))
    f = v("turb") / 100
    wob = lambda j: f * (np.sin(age * (1 + h(j)) + h(j + 1) * 6.28) - np.sin(h(j + 1) * 6.28))  # noqa: E731
    X = (each("x") + (h(3) - .5) * v("w")) * W / H + np.cos(a) * sp * age + v("wind") / 200 * age ** 2 * .3 + wob(5)
    Y = each("y") + (h(4) - .5) * v("h") - np.sin(a) * sp * age + v("gravity") / 200 * age ** 2 + wob(7)
    r = np.maximum(each("size") / 200 * H * (1 - v("var") * h(9)), .35)
    fade = np.clip(age / max(life * .12, .02), 0, 1) * np.clip((life - age) / (life * (.6 if style == "sparks" else .25)), 0, 1)
    al = fade * v("opacity") * (.55 + .45 * h(10))
    c1, c2 = _rgb(v("color")), _rgb(v("color2"))
    col = c1 + (c2 - c1) * h(11)[:, None]
    vx, vy = np.cos(a) * sp + v("wind") / 100 * age * .3, -np.sin(a) * sp + v("gravity") / 100 * age
    for i in range(len(k)):
        x, y, s = X[i] * H, Y[i] * H, r[i]
        ext = s * (1 if style != "sparks" else 1 + min(math.hypot(vx[i], vy[i]) * H * .035 / s, 14)) + 1.5
        x0, x1, y0, y1 = max(int(x - ext), 0), min(int(x + ext) + 2, W), max(int(y - ext), 0), min(int(y + ext) + 2, H)
        if x0 >= x1 or y0 >= y1 or al[i] < .004:
            continue
        gy, gx = np.ogrid[y0:y1, x0:x1]
        gx, gy = gx + .5 - x, gy + .5 - y
        if style in ("dust", "snow"):
            d = np.sqrt(gx * gx + gy * gy) / s
            m = np.clip(1 - d, 0, 1) ** (1.6 if style == "dust" else .7)
        elif style == "bokeh":
            d = np.sqrt(gx * gx + gy * gy)
            m = np.clip(s - d + .5, 0, 1) * (.45 + .55 * np.clip((d / s - .72) / .28, 0, 1) ** 2)
        elif style == "sparks":
            q = math.atan2(vy[i], vx[i])
            u, w = gx * math.cos(q) + gy * math.sin(q), -gx * math.sin(q) + gy * math.cos(q)
            m = np.clip(1 - np.abs(w) / (s * .5 + .5), 0, 1) * np.clip(1 - np.abs(u) / ext, 0, 1)
        else:                                            # confetti: hârtii care se întorc în aer
            q, turn = h(12)[i] * 6.28 + age[i] * (h(13)[i] - .5) * 8, abs(math.cos(age[i] * (2 + 4 * h(14)[i]) + h(15)[i] * 6.28))
            u, w = gx * math.cos(q) + gy * math.sin(q), -gx * math.sin(q) + gy * math.cos(q)
            m = np.clip(s - np.abs(u) + .5, 0, 1) * np.clip(s * .6 * max(turn, .08) - np.abs(w) + .5, 0, 1)
        m = (m * al[i]).astype(np.float32)[..., None]
        p = acc[y0:y1, x0:x1]
        p[..., :3] = p[..., :3] * (1 - m) + col[i].astype(np.float32) * m
        p[..., 3:] = p[..., 3:] * (1 - m) + m
    if v("mode") == "add":                               # la „add” culoarea se adună cu imaginea: rămâne premultiplicată
        acc[..., 3] = 1
        return (np.clip(acc, 0, 1) * 255 + .5).astype(np.uint8)
    rgb = acc[..., :3] / np.maximum(acc[..., 3:], 1e-4)
    return (np.clip(np.concatenate([rgb, acc[..., 3:]], -1), 0, 1) * 255 + .5).astype(np.uint8)


# ---------------- 3D ----------------
def _turn(rx, ry, rz):
    a, b, c = (math.radians(q) for q in (rx, ry, rz))
    X = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Y = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return Z @ X @ Y


class Scene:
    """Un corp în fața camerei. Unitatea = înălțimea cadrului; Z vine spre privitor, camera stă la distanța focală."""
    SS = 2                                               # desenat la dublu, apoi micșorat: margini netede

    def __init__(self, get, t, W, H):
        v = self.v = lambda k: get(k, t)
        self.W, self.H, self.R = W * self.SS, H * self.SS, _turn(v("rx"), v("ry"), v("rz"))
        self.f = .5 / math.tan(math.radians(v("fov")) / 2)
        self.at = np.array([(v("x") - .5) * W / H, .5 - v("y"), v("z") * self.f])
        a, b = math.radians(v("lx")), math.radians(v("ly"))
        self.L = np.array([math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)])
        self.cam = np.array([0, 0, self.f])
        self.out = np.zeros((self.H, self.W, 4), np.uint8)

    def world(self, p):
        return np.asarray(p, float) @ self.R.T + self.at

    def screen(self, w):
        k = self.f / np.maximum(self.f - w[..., 2], .02)
        return np.stack([self.W / 2 + w[..., 0] * k * self.H, self.H / 2 - w[..., 1] * k * self.H], -1)

    def shade(self, n, p, col):
        """Lumina pe fețele cu normala `n` în punctul `p` (lume)."""
        amb, sh = self.v("ambient"), self.v("shine")
        d = np.clip(n @ self.L, 0, 1)[..., None]
        e = self.cam - p
        e = e / np.maximum(np.linalg.norm(e, axis=-1, keepdims=True), 1e-6)
        h = e + self.L
        h = h / np.maximum(np.linalg.norm(h, axis=-1, keepdims=True), 1e-6)
        s = np.clip((n * h).sum(-1), 0, 1)[..., None] ** 40 * sh * (d > 0)
        return np.clip(col * (amb + (1 - amb) * d) + s, 0, 1)

    def facing(self, n, p):
        return ((self.cam - p) * n).sum(-1) > 1e-6

    def quads(self, P, N, col):
        """Patrulatere (n, 4, 3) cu normale (n, 3), de la cel mai departe la cel mai aproape."""
        import cv2

        Pw, Nw = self.world(P), np.asarray(N, float) @ self.R.T
        mid = Pw.mean(1)
        keep = self.facing(Nw, mid) & (Pw[..., 2].max(1) < self.f - .02)
        Pw, Nw, mid = Pw[keep], Nw[keep], mid[keep]
        c = self.shade(Nw, mid, col[keep] if np.ndim(col) > 1 else col)
        xy = np.clip(np.round(self.screen(Pw) * 16), -2 ** 24, 2 ** 24).astype(np.int32)
        for i in np.argsort(np.linalg.norm(mid - self.cam, axis=1))[::-1]:
            cv2.fillConvexPoly(self.out, xy[i], (*(c[i] * 255).round().tolist(), 255), cv2.LINE_8, 4)

    def face(self, corners, n, pic):
        """O față plană cu imaginea `pic` (RGBA); colțurile: stânga-sus, dreapta-sus, dreapta-jos, stânga-jos."""
        import cv2

        w, nw = self.world(corners), np.asarray(n, float) @ self.R.T
        if not self.facing(nw, w.mean(0)) or w[:, 2].max() >= self.f - .02:
            return
        h, wd = pic.shape[:2]
        M = cv2.getPerspectiveTransform(np.float32([(0, 0), (wd, 0), (wd, h), (0, h)]), self.screen(w).astype(np.float32))
        lit = pic.copy()
        lit[..., :3] = (self.shade(nw[None], w.mean(0)[None], pic[..., :3].reshape(-1, 3).astype(np.float32) / 255) * 255).reshape(h, wd, 3)
        top = cv2.warpPerspective(lit, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        a = top[..., 3:].astype(np.float32) / 255
        ys, xs = np.flatnonzero(a.any((1, 2))), np.flatnonzero(a.any((0, 2)))
        if len(ys):
            s = np.s_[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
            a, old = a[s], self.out[s].astype(np.float32)
            oa = old[..., 3:] / 255 * (1 - a)
            al = a + oa
            self.out[s] = np.concatenate([(top[s][..., :3] * a + old[..., :3] * oa) / np.maximum(al, 1e-4), al * 255], -1).round().astype(np.uint8)

    def done(self, W, H):
        import cv2

        x = self.out.astype(np.float32)
        x[..., :3] *= x[..., 3:] / 255
        x = cv2.resize(x, (W, H), interpolation=cv2.INTER_AREA)
        x[..., :3] /= np.maximum(x[..., 3:] / 255, 1e-4)
        x[..., 3] *= self.v("opacity")
        return np.clip(x + .5, 0, 255).astype(np.uint8)


def _solid(col, h=8, w=8):
    return np.dstack([np.full((h, w, 3), np.round(col * 255), np.uint8), np.full((h, w), 255, np.uint8)])


def _outline(mask):
    """Conturul literelor: segmente (n, 2, 2) în pixelii măștii și normalele lor spre afară."""
    import cv2

    segs, norms = [], []
    H, W = mask.shape
    for c in cv2.findContours((mask > 127).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0]:
        c = cv2.approxPolyDP(c, .6, True)[:, 0].astype(float) + .5
        if len(c) < 3:
            continue
        a, b = c, np.roll(c, -1, 0)
        d = b - a
        n = np.stack([d[:, 1], -d[:, 0]], 1) / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
        q = ((a + b) / 2 + n * 2).round().astype(int)
        inside = mask[np.clip(q[:, 1], 0, H - 1), np.clip(q[:, 0], 0, W - 1)] > 127
        flip = -1 if inside.mean() > .5 else 1           # tot conturul are același sens
        segs.append(np.stack([a, b], 1))
        norms.append(n * flip)
    return (np.concatenate(segs), np.concatenate(norms)) if segs else (np.zeros((0, 2, 2)), np.zeros((0, 2)))


def shape(get, t: float, W: int, H: int, mask=None, tex=None) -> np.ndarray:
    """Cadrul 3D de la timpul `t`: RGBA uint8. `mask`: textul (gri); `tex`: imaginea de pe suprafață (RGB)."""
    s, v = Scene(get, t, W, H), lambda k: get(k, t)
    size, kind, col, side = v("size") / 100, v("shape"), _rgb(v("color")), _rgb(v("side"))
    skin = _solid(col) if tex is None else np.dstack([tex, np.full(tex.shape[:2], 255, np.uint8)])
    if kind == "text":
        if mask is None or not mask.any():
            return np.zeros((H, W, 4), np.uint8)
        h, w = mask.shape
        k, d = size / h, v("depth") * size / 2
        seg, n = _outline(mask)
        if d > 1e-4 and len(seg):
            q = np.stack([(seg[..., 0] - w / 2) * k, (h / 2 - seg[..., 1]) * k], -1)
            P = np.stack([np.column_stack([q[:, j], np.full(len(q), z)]) for j, z in ((0, d), (1, d), (1, -d), (0, -d))], 1)
            s.quads(P, np.column_stack([n[:, 0], -n[:, 1], np.zeros(len(n))]), side)
        pic = np.dstack([np.full((h, w, 3), np.round(col * 255), np.uint8), mask])
        x, y = w / 2 * k, h / 2 * k
        s.face([(-x, y, d), (x, y, d), (x, -y, d), (-x, -y, d)], (0, 0, 1), pic)
        s.face([(x, y, -d), (-x, y, -d), (-x, -y, -d), (x, -y, -d)], (0, 0, -1), pic[:, ::-1])
    elif kind in ("plane", "cube"):
        asp = skin.shape[1] / skin.shape[0] if tex is not None and kind == "plane" else 16 / 9 if kind == "plane" else 1
        x, y, z = size / 2 * asp, size / 2, size / 2 if kind == "cube" else 0
        F = [((0, 0, 1), [(-x, y, z), (x, y, z), (x, -y, z), (-x, -y, z)]), ((0, 0, -1), [(x, y, -z), (-x, y, -z), (-x, -y, -z), (x, -y, -z)])]
        if kind == "cube":
            F += [((1, 0, 0), [(x, y, z), (x, y, -z), (x, -y, -z), (x, -y, z)]), ((-1, 0, 0), [(-x, y, -z), (-x, y, z), (-x, -y, z), (-x, -y, -z)]),
                  ((0, 1, 0), [(-x, y, -z), (x, y, -z), (x, y, z), (-x, y, z)]), ((0, -1, 0), [(-x, -y, z), (x, -y, z), (x, -y, -z), (-x, -y, -z)])]
        for n, c in F:
            s.face(c, n, skin if n[2] or tex is not None else _solid(side))
    else:
        nu, nv = 128, 64
        u, w = np.meshgrid(np.linspace(0, 2 * np.pi, nu + 1), np.linspace(0, 1, nv + 1), indexing="ij")
        r = size / 2
        if kind == "sphere":
            f = lambda u, w: np.stack([np.sin(u) * np.sin(w * np.pi), np.cos(w * np.pi), np.cos(u) * np.sin(w * np.pi)], -1)  # noqa: E731
            pos, nor = lambda u, w: r * f(u, w), f
        elif kind == "torus":
            q = r * min(max(v("depth"), .05), .9) * .5 + r * .08
            nor = lambda u, w: np.stack([np.cos(u) * np.cos(w * 2 * np.pi), np.sin(u) * np.cos(w * 2 * np.pi), np.sin(w * 2 * np.pi)], -1)  # noqa: E731
            pos = lambda u, w: np.stack([np.cos(u) * (r - q), np.sin(u) * (r - q), 0 * u], -1) + q * nor(u, w)  # noqa: E731
        else:
            nor = lambda u, w: np.stack([np.sin(u), 0 * u, np.cos(u)], -1)  # noqa: E731
            pos = lambda u, w: np.stack([np.sin(u) * r * .6, r * (1 - 2 * w), np.cos(u) * r * .6], -1)  # noqa: E731
        G = pos(u, w)
        P = np.stack([G[:-1, :-1], G[1:, :-1], G[1:, 1:], G[:-1, 1:]], 2).reshape(-1, 4, 3)
        um, wm = (u[:-1, :-1] + u[1:, 1:]) / 2, (w[:-1, :-1] + w[1:, 1:]) / 2
        c = col
        if tex is not None:
            c = tex[np.clip((wm * tex.shape[0]).astype(int), 0, tex.shape[0] - 1), np.clip((um / (2 * np.pi) * tex.shape[1]).astype(int), 0, tex.shape[1] - 1)].reshape(-1, 3) / 255
        s.quads(P, nor(um, wm).reshape(-1, 3), c)
        if kind == "cylinder":
            a = np.linspace(0, 2 * np.pi, nu, endpoint=False)
            for y in (r, -r):
                rim = np.stack([np.sin(a) * r * .6, np.full(nu, y), np.cos(a) * r * .6], 1)
                cap = np.stack([np.tile([0, y, 0], (nu, 1)), rim, np.roll(rim, -1, 0), np.tile([0, y, 0], (nu, 1))], 1)
                s.quads(cap, np.tile([0, np.sign(y), 0], (nu, 1)), side)
    return s.done(W, H)


# ---------------- în lanțul ffmpeg ----------------
class _Get:
    """Valoarea unui parametru la un moment din sursă; `None` ca timp: cea mai mare valoare."""

    def __init__(self, spec, params, anim):
        self.spec, self.params = spec, params
        self.rows = {k: [(r["t"], r["v"], r.get("ease", "smooth")) for r in rows] for k, rows in (anim or {}).items() if rows}

    def keyed(self, k):
        return k in self.rows

    def __call__(self, k, t):
        from .nodes import interp

        if k in self.rows:
            return max(r[1] for r in self.rows[k]) if t is None else interp(self.rows[k], t)
        return self.params.get(k, self.spec[k]["def"])


def _text_mask(text: str, font: str):
    """Textul, alb pe negru, tăiat la marginile lui; literele trec prin libass, ca toate titlurile."""
    import cv2

    from . import titles
    from .ff import run
    from .grade import _store

    lines = text.split("\n")
    H = 240 * max(len(lines), 1)
    W = min(max(240 * max(map(len, lines), default=1), 480), 7600)

    def make(f):
        flt = titles.ff_filter({"text": text, "font": font, "bold": "da", "size": 130 / H * 100, "color": "#FFFFFF"}, {}, W, H, 1)
        run(["-y", "-f", "lavfi", "-i", f"color=black:s={W // 2 * 2}x{H}:r=1:d=1", "-vf", flt, "-frames:v", "1", "-pix_fmt", "gray", "-f", "image2", "-c:v", "png", str(f)], timeout=60)

    img = cv2.imdecode(np.fromfile(str(_store("mask3d", ".png", {"text": text, "font": font, "v": 1}, make)), np.uint8), cv2.IMREAD_GRAYSCALE)
    ys, xs = np.flatnonzero(img.max(1) > 8), np.flatnonzero(img.max(0) > 8)
    return cv2.copyMakeBorder(img[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1], 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=0) if len(ys) else None


def _texture(aid: str):
    """Primul cadru al fișierului ales, cel mult 1024 px."""
    import cv2

    from .ff import run
    from .grade import _store
    from .render import ASSETS

    m = ASSETS.get().get(aid) if aid else None
    if m is None:
        return None
    f = _store("tex3d", ".png", {"path": m.path, "dur": m.duration}, lambda f: run(
        ["-y", "-i", m.path, "-frames:v", "1", "-vf", "scale=1024:1024:force_original_aspect_ratio=decrease", "-f", "image2", "-c:v", "png", str(f)], timeout=60))
    return cv2.cvtColor(cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)


def ff(kind: str, params: dict, anim: dict, src: str, out: str, W: int, H: int, fps: float, src0: float, rate: float, dur: float) -> list[str]:
    """Lanțurile nodului: din [src] în [out]."""
    from .grade import HOLD, STILL, _video, ffpath

    get = _Get(PARTICLES if kind == "particles" else SHAPE, params, anim)
    n = 1 if STILL.get() else max(1, min(int(math.ceil(dur * fps)) + 1, 60000))
    if kind == "shape3d" and not get.rows:
        n = 1                                            # nimic nu se mișcă: un singur cadru, ținut
    data = {"p": params, "a": anim, "t0": round(src0, 4), "rate": rate, "n": n, "v": 1}
    mask = _text_mask(get("text", 0), get("font", 0)) if kind == "shape3d" and get("shape", 0) == "text" else None
    tex = _texture(get("asset", 0)) if kind == "shape3d" and get("shape", 0) != "text" else None

    def frames():
        for k in range(n):
            t = src0 + k / fps * rate
            yield particles(get, t, W, H) if kind == "particles" else shape(get, t, W, H, mask, tex)

    f = ffpath(_video(kind, data, W, H, "rgba", fps, frames))
    if kind == "particles" and get("mode", 0) == "add":
        return [f"movie=filename='{f}',{HOLD},format=gbrp[{out}_p]", f"[{src}]format=gbrp[{out}_q]", f"[{out}_q][{out}_p]blend=all_mode=addition:shortest=1,format=yuv420p[{out}]"]
    return [f"movie=filename='{f}',{HOLD},format=yuva444p[{out}_p]", f"[{src}][{out}_p]overlay=format=auto:shortest=1,format=yuv420p[{out}]"]
