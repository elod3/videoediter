"""Stilul unui clip de referință, măsurat (nu ghicit), și color grading prin LUT 3D.

* profil de stil: ritmul tăieturilor, culoarea (în spațiul LAB), audio, format
* color match: transfer statistic de culoare (Reinhard, în LAB) de la referință la sursă,
  „copt” într-un LUT .cube pe care ffmpeg îl aplică la randare (`lut3d`)
* preseturi și reglaje manuale (expunere, contrast, saturație, temperatură), tot prin LUT

Doar numpy + ffmpeg. Agentul primește cifre și sfaturi, nu impresii.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic import BaseModel

from .ff import ffmpeg_bin

# ---------------------------------------------------------------- sRGB <-> LAB (D65)
_M = [[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]]
_WHITE = (0.95047, 1.0, 1.08883)
_D = 6 / 29


def rgb_to_lab(rgb):
    """rgb: array (..., 3) în 0..1 (sRGB) -> LAB (L 0..100)."""
    import numpy as np

    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array(_M).T / np.array(_WHITE)
    f = np.where(xyz > _D ** 3, np.cbrt(xyz), xyz / (3 * _D ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_rgb(lab):
    import numpy as np

    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > _D, f ** 3, 3 * _D ** 2 * (f - 4 / 29)) * np.array(_WHITE)
    lin = xyz @ np.linalg.inv(np.array(_M)).T
    lin = np.clip(lin, 0, None)
    return np.clip(np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055), 0, 1)


# ---------------------------------------------------------------- statistici de culoare
class ColorStats(BaseModel):
    mean: list[float]      # L, a, b
    std: list[float]
    l_p5: float            # umbre
    l_p95: float           # lumini
    chroma: float          # saturație medie (sqrt(a²+b²))

    def summary(self) -> str:
        L, a, b = self.mean
        temp = "cald" if b > 8 else "rece" if b < 0 else "neutru"
        tint = " spre magenta" if a > 4 else " spre verde" if a < -3 else ""
        return (f"luminozitate {L:.0f}/100 · contrast {self.l_p95 - self.l_p5:.0f} (umbre {self.l_p5:.0f}, "
                f"lumini {self.l_p95:.0f}) · saturație {self.chroma:.0f} · {temp}{tint} (a {a:+.1f}, b {b:+.1f})")


def grab_frame(path: str, t: float, src_w: int, src_h: int, width: int = 160, pre: str = ""):
    """`pre` = filtru pus înaintea micșorării (ex. LUT-ul de intrare al unui material log)."""
    import numpy as np

    h = max(2, int(round(width * src_h / max(src_w, 1) / 2)) * 2)
    raw = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", path,
                          "-frames:v", "1", "-vf", f"{pre}scale={width}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    if len(raw) < width * h * 3:
        return None
    return np.frombuffer(raw[: width * h * 3], np.uint8).reshape(h, width, 3)


def color_stats(path: str, duration: float, src_w: int, src_h: int, n: int = 12,
                start: float = 0.0, end: float | None = None, pre: str = "") -> ColorStats:
    """Statistici LAB pe n cadre egal distanțate (căutare rapidă, nu decodează tot fișierul)."""
    import numpy as np

    end = duration if end is None else min(end, duration)
    span = max(end - start, 0.04)
    frames = [grab_frame(path, start + span * (i + 0.5) / n, src_w, src_h, pre=pre) for i in range(n)]
    frames = [f for f in frames if f is not None]
    if not frames:
        raise ValueError("nu am putut citi cadre din video")
    lab = rgb_to_lab(np.concatenate([f.reshape(-1, 3) for f in frames]).astype("float64") / 255)
    return ColorStats(
        mean=[round(float(x), 3) for x in lab.mean(0)], std=[round(float(x), 3) for x in lab.std(0)],
        l_p5=round(float(np.percentile(lab[:, 0], 5)), 2), l_p95=round(float(np.percentile(lab[:, 0], 95)), 2),
        chroma=round(float(np.sqrt(lab[:, 1] ** 2 + lab[:, 2] ** 2).mean()), 2),
    )


# ---------------------------------------------------------------- LUT 3D
class Adjust(BaseModel):
    """Reglaje manuale, aplicate după potrivirea cu referința."""
    exposure: float = 0.0      # puncte de L (-20..20)
    contrast: float = 1.0      # 0.5..1.6, în jurul lui L=50
    saturation: float = 1.0    # 0..2
    temperature: float = 0.0   # + cald / - rece (unități b)
    tint: float = 0.0          # + magenta / - verde (unități a)
    teal_orange: float = 0.0   # 0..1: umbre spre teal, lumini/piele spre portocaliu
    # secundara de piele: doar nuanțele de piele (unghiul h din LAB în jur de 52°, saturație medie) se rotesc /
    # se saturează; restul cadrului rămâne. Atenție: lemnul, cărămida și nisipul au aceeași nuanță și se mișcă odată
    skin_hue: float = 0.0      # grade: + spre galben, - spre roșu (-15..15)
    skin_sat: float = 1.0      # 0.5..1.5
    # look de peliculă (print): curbă cu umăr și talpă, negru ușor ridicat, alb sub albul hârtiei, culorile saturate
    # se închid (saturație „substractivă”), luminile își pierd culoarea
    film: float = 0.0          # 0..1


PRESETS: dict[str, Adjust] = {
    "cald": Adjust(temperature=7, tint=1.5),
    "rece": Adjust(temperature=-7, tint=-1),
    "contrast": Adjust(contrast=1.18, saturation=1.1),
    "desaturat": Adjust(saturation=0.72, contrast=1.05),
    "alb_negru": Adjust(saturation=0, contrast=1.15),
    "cinematic": Adjust(teal_orange=0.7, contrast=1.1, saturation=0.95),
    "luminos": Adjust(exposure=6, contrast=0.95, saturation=1.08),
    "editorial": Adjust(saturation=0.62, contrast=1.06, temperature=-3, tint=-1.5),  # desaturat, ușor rece
    "film": Adjust(film=0.8, teal_orange=0.25, saturation=0.96),                      # print: umăr moale, culori dense
    "film_cald": Adjust(film=0.8, teal_orange=0.2, temperature=4, tint=1, saturation=0.96),
}

SKIN_H, SKIN_W = 52.0, 24.0        # centrul și jumătatea ferestrei de nuanță a pielii în LAB (grade)


def _skin_weight(L, a, b):
    """Cât e un punct LAB „piele”: fereastră moale pe nuanță, pe saturație (8..60) și pe luminozitate (22..94)."""
    import numpy as np

    h = np.degrees(np.arctan2(b, a))
    c = np.hypot(a, b)
    wh = np.clip(1 - np.abs(h - SKIN_H) / SKIN_W, 0, 1)
    wh = wh * wh * (3 - 2 * wh)
    wc = np.clip((c - 8) / 8, 0, 1) * np.clip((60 - c) / 12, 0, 1)
    wl = np.clip((L - 22) / 12, 0, 1) * np.clip((94 - L) / 8, 0, 1)
    return wh * wc * wl


def _film(L, a, b, k: float):
    """Curba de print (tuning al nostru, pe componentele din „Digital Print Stock Design”, Kelly, SMPTE 2021):
    contrast în tonurile medii cu umăr și talpă, negru ridicat, plafon sub alb, saturație substractivă."""
    import numpy as np

    x = np.clip(L / 100, 0, 1)
    p = 1.0 + 0.32 * k
    sc = x ** p / (x ** p + (1 - x) ** p + 1e-9)            # S: umăr și talpă simetrice
    y = (0.035 * k) + sc * (1 - 0.035 * k - 0.045 * k)     # negrul urcă, albul rămâne sub plafon
    c = np.hypot(a, b)
    y = y - k * 0.0011 * c * y                             # culoarea saturată e mai densă (mai închisă)
    hi = np.clip((y - 0.72) / 0.28, 0, 1)
    lo = np.clip((0.12 - y) / 0.12, 0, 1)
    desat = 1 - k * (0.45 * hi * hi + 0.25 * lo)           # luminile și negrul adânc își pierd culoarea
    return np.clip(y * 100, 0, 100), a * desat, b * desat



def _transfer(lab, src: ColorStats | None, ref: ColorStats | None, strength: float, adj: Adjust):
    import numpy as np

    out = lab.copy()
    if src is not None and ref is not None:
        mu_s, mu_r = np.array(src.mean), np.array(ref.mean)
        sd_s, sd_r = np.maximum(np.array(src.std), 1e-3), np.array(ref.std)
        k = sd_r / sd_s
        k[0] = np.clip(k[0], 0.6, 1.6)          # luminanța: fără contrast extrem
        k[1:] = np.clip(k[1:], 0.0, 2.2)        # culoarea: poate ajunge la alb-negru, nu la neon
        matched = (lab - mu_s) * k + mu_r
        out = lab + strength * (matched - lab)
    L, a, b = out[..., 0], out[..., 1], out[..., 2]
    L = (L - 50) * adj.contrast + 50 + adj.exposure
    a, b = a * adj.saturation + adj.tint, b * adj.saturation + adj.temperature
    if adj.teal_orange:
        w = np.clip((L - 50) / 40, -1, 1) * adj.teal_orange   # -1 umbre .. +1 lumini
        a = a + np.where(w < 0, 5 * w, 4 * w)                  # umbre -> verde-albastru, lumini -> cald
        b = b + np.where(w < 0, 9 * w, 8 * w)
    if adj.film:
        L, a, b = _film(L, a, b, min(max(adj.film, 0.0), 1.0))
    if adj.skin_hue or adj.skin_sat != 1.0:
        w = _skin_weight(L, a, b)
        ang = np.radians(adj.skin_hue) * w
        a, b = a * np.cos(ang) - b * np.sin(ang), a * np.sin(ang) + b * np.cos(ang)
        k = 1 + w * (adj.skin_sat - 1)
        a, b = a * k, b * k
    return np.stack([np.clip(L, 0, 100), a, b], -1)


def write_lut(path: Path, src: ColorStats | None = None, ref: ColorStats | None = None, strength: float = 0.8,
              adj: Adjust | None = None, size: int = 33) -> Path:
    import numpy as np

    g = np.linspace(0, 1, size)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")          # .cube: R variază cel mai repede
    rgb = np.stack([r, gg, b], -1).reshape(-1, 3)
    out = lab_to_rgb(_transfer(rgb_to_lab(rgb), src, ref, max(0.0, min(strength, 1.0)), adj or Adjust()))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        fh.write(f'TITLE "vedit"\nLUT_3D_SIZE {size}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        fh.write("\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in out))
        fh.write("\n")
    return path


# ---------------------------------------------------------------- material log -> Rec.709
# Curbele sunt cele publicate de producători (verificate față de colour-science, nov. 2026): Sony „Technical
# Summary for S-Gamut3.Cine/S-Log3”, Panasonic „V-Log/V-Gamut Reference Manual”, Apple „Apple Log Profile White
# Paper” (2023). Primarele: aceleași documente; toate cu alb D65.
_PRIM = {
    "rec709": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060)),
    "sgamut3cine": ((0.766, 0.275), (0.225, 0.800), (0.089, -0.087)),
    "sgamut3": ((0.730, 0.280), (0.140, 0.855), (0.100, -0.050)),
    "vgamut": ((0.730, 0.280), (0.165, 0.840), (0.100, -0.030)),
    "rec2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046)),
}
_D65 = (0.3127, 0.3290)
LOG_PROFILES = {  # nume -> (curba, primarele, descriere)
    "slog3": ("slog3", "sgamut3cine", "Sony S-Log3 / S-Gamut3.Cine (FX3, FX30, A7S III, A7 IV)"),
    "slog3_sgamut3": ("slog3", "sgamut3", "Sony S-Log3 / S-Gamut3"),
    "vlog": ("vlog", "vgamut", "Panasonic V-Log / V-Gamut (GH5/6, S5, S1H)"),
    "applelog": ("applelog", "rec2020", "Apple Log, Rec.2020 (iPhone 15 Pro și mai noi)"),
}


def _rgb_to_xyz(prim) -> "np.ndarray":  # noqa: F821
    import numpy as np

    m = np.array([[x / y, 1.0, (1 - x - y) / y] for x, y in prim]).T
    w = np.array([_D65[0] / _D65[1], 1.0, (1 - _D65[0] - _D65[1]) / _D65[1]])
    return m * np.linalg.solve(m, w)


def log_decode(v, curve: str):
    """Valoarea codată (0..1, full range) -> reflectanță liniară a scenei (0,18 = gri mediu)."""
    import numpy as np

    v = np.asarray(v, dtype="float64")
    if curve == "slog3":
        return np.where(v >= 171.2102946929 / 1023, 10 ** ((v * 1023 - 420) / 261.5) * 0.19 - 0.01,
                        (v * 1023 - 95) * 0.01125 / (171.2102946929 - 95))
    if curve == "vlog":
        return np.where(v < 0.181, (v - 0.125) / 5.6, 10 ** ((v - 0.598206) / 0.241514) - 0.00873)
    if curve == "applelog":
        r0, rt, c, beta, gamma, delta = -0.05641088, 0.01, 47.28711236, 0.00964052, 0.08550479, 0.69336945
        pt = c * (rt - r0) ** 2
        return np.where(v >= pt, 2 ** ((v - delta) / gamma) - beta,
                        np.where(v >= 0, np.sqrt(np.clip(v, 0, None) / c) + r0, r0))
    raise ValueError(f"curbă log necunoscută: {curve}")


def log_to_display(rgb, profile: str):
    """Cadru log (0..1) -> sRGB / Rec.709 de afișat: curba producătorului, primarele camerei -> Rec.709, apoi o
    curbă de afișare neutră (gri mediu rămâne gri mediu, luminile se rotunjesc până la ~6 trepte peste gri).
    Nu e LUT-ul de look al producătorului (s709, V709): e o conversie neutră, peste care vine gradingul."""
    import numpy as np

    curve, prim, _ = LOG_PROFILES[profile]
    lin = log_decode(rgb, curve)
    m = np.linalg.inv(_rgb_to_xyz(_PRIM["rec709"])) @ _rgb_to_xyz(_PRIM[prim])
    lin = np.clip(lin @ m.T, 0, None)
    white = 0.18 * 2 ** 6.0
    x = lin * (1 + lin / white ** 2) / (1 + lin) * (1 + 0.18) / (1 + 0.18 / white ** 2)   # Reinhard extins, 0,18 fix
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def write_input_lut(path: Path, profile: str, size: int = 49) -> Path:
    import numpy as np

    g = np.linspace(0, 1, size)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    out = log_to_display(np.stack([r, gg, b], -1).reshape(-1, 3), profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        fh.write(f'TITLE "vedit {profile}"\nLUT_3D_SIZE {size}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        fh.write("\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in out))
        fh.write("\n")
    return path


def check_cube(path: str) -> int:
    """Un .cube 3D valid (al producătorului camerei): întoarce mărimea. Doar cifre și antetele cunoscute."""
    import re as _re

    size, rows = 0, 0
    with open(path, encoding="utf-8", errors="strict") as fh:
        for n, line in enumerate(fh):
            if n > 400_000:
                raise ValueError("LUT prea mare")
            t = line.strip()
            if not t or t.startswith("#") or t.startswith("TITLE"):
                continue
            if t.startswith("LUT_3D_SIZE"):
                size = int(t.split()[1])
            elif t.startswith(("DOMAIN_MIN", "DOMAIN_MAX", "LUT_3D_INPUT_RANGE")):
                continue
            elif _re.fullmatch(r"[-+0-9.eE]+\s+[-+0-9.eE]+\s+[-+0-9.eE]+", t):
                rows += 1
            else:
                raise ValueError(f"linie necunoscută în LUT (rândul {n + 1})")
    if not 2 <= size <= 129 or rows != size ** 3:
        raise ValueError("nu e un LUT 3D .cube complet (LUT_3D_SIZE și numărul de rânduri nu se potrivesc)")
    return size


# ---------------------------------------------------------------- ritm
class Rhythm(BaseModel):
    cuts: int
    cuts_per_min: float
    shot_median: float
    shot_p10: float
    shot_p90: float
    hook_cuts_3s: int

    def summary(self) -> str:
        return (f"{self.cuts_per_min:.0f} tăieturi/min · shot median {self.shot_median:.1f} s "
                f"(scurte {self.shot_p10:.1f} s, lungi {self.shot_p90:.1f} s) · {self.hook_cuts_3s} tăieturi în primele 3 s")


def rhythm_from_cuts(cut_times: list[float], duration: float) -> Rhythm:
    import numpy as np

    edges = [0.0, *sorted(t for t in cut_times if 0.05 < t < duration - 0.05), duration]
    shots = np.diff(edges)
    return Rhythm(cuts=len(edges) - 2, cuts_per_min=round((len(edges) - 2) / max(duration, 1e-3) * 60, 1),
                  shot_median=round(float(np.median(shots)), 2), shot_p10=round(float(np.percentile(shots, 10)), 2),
                  shot_p90=round(float(np.percentile(shots, 90)), 2),
                  hook_cuts_3s=sum(1 for t in edges[1:-1] if t < 3.0))


def compare(ours: dict, ref: dict) -> list[str]:
    """Sfaturi concrete: unde e montajul departe de referință și ce tool mută acul."""
    tips: list[str] = []
    ro, rr = ours.get("rhythm"), ref.get("rhythm")
    if ro and rr and rr["cuts_per_min"] > 0:
        ratio = ro["cuts_per_min"] / rr["cuts_per_min"]
        if ratio < 0.7:
            tips.append(f"ritm prea lent: {ro['cuts_per_min']:.0f} vs {rr['cuts_per_min']:.0f} tăieturi/min → "
                        f"cut_silences cu min_silence mai mic, cut_words pe umpluturi, sau punch-in alternat (auto_reframe punch_in)")
        elif ratio > 1.4:
            tips.append(f"ritm prea alert: {ro['cuts_per_min']:.0f} vs {rr['cuts_per_min']:.0f} tăieturi/min → "
                        f"min_silence mai mare sau fără punch-in")
        if rr["hook_cuts_3s"] >= 2 and ro["hook_cuts_3s"] < rr["hook_cuts_3s"] - 1:
            tips.append(f"hook: referința are {rr['hook_cuts_3s']} tăieturi în primele 3 s, tu {ro['hook_cuts_3s']} → "
                        f"deschide cu fraza cea mai tare (keep_words / clip_move) și taie mai des la început")
    co, cr = ours.get("color"), ref.get("color")
    if co and cr:
        dist = sum((x - y) ** 2 for x, y in zip(co["mean"], cr["mean"])) ** 0.5
        if dist > 6:
            tips.append(f"culoarea diferă (ΔE mediu {dist:.0f}) → color_match cu referința")
        if abs((co["l_p95"] - co["l_p5"]) - (cr["l_p95"] - cr["l_p5"])) > 12:
            tips.append("contrastul diferă mult → color_match sau color_grade(contrast=...)")
    lo, lr = ours.get("lufs"), ref.get("lufs")
    if lo is not None and lr is not None and abs(lo - lr) > 2:
        tips.append(f"volum {lo:.1f} vs {lr:.1f} LUFS → e normal dacă platforma cere -14; altfel ajustează loudness")
    return tips or ["aproape de referință pe toate măsurătorile; restul se judecă vizual (subtitrări, text, B-roll)"]
