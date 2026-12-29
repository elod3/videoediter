"""Citirea unui cadru ca pe scopurile unui colorist (skill color-theory).

- pielea: unghiul ei pe vectorscop față de linia pielii (~123° în planul Cb/Cr) și saturația;
- separarea culorilor: câte cadrane ale vectorscopului țin cel puțin 10% din culoare (Cullen Kelly: cel puțin două);
- expunerea: cât e ars (alb pur) și cât e strivit (negru pur), luminozitatea medie;
- subiectul față de fundal: diferența de luminozitate, de claritate și de saturație (thumbnailuri: 94% din cele
  ale canalelor mari separă subiectul prin cel puțin una).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

SKIN_LINE = 123.0        # grade, unghiul liniei pielii pe vectorscop (I-line)
SKIN_TOL = 15.0          # cât poate devia pielea luminată neutru înainte să pară bolnavă / congestionată
SKIN_HOT = 0.35          # saturația pielii peste care pare portocalie (thumbnailurile mari: mediana 0,25)
QUAD_MIN = 0.10          # un cadran „ocupat” are cel puțin atâta din masa de culoare


@dataclass
class Reading:
    mean_l: float                         # luminozitatea medie, L* 0-100
    clipped: float                        # partea din cadru arsă (toate canalele ≥ 250); textul alb intră aici
    face_clipped: float                   # partea arsă din fețe (pielea arsă se vede, textul alb nu contează)
    crushed: float                        # partea strivită (toate canalele ≤ 5)
    quadrants: int                        # câte cadrane ale vectorscopului sunt ocupate
    chroma: float                         # saturația medie (distanța de centru pe vectorscop, 0-1)
    skin_angle: float | None = None       # unghiul mediu al pielii, grade
    skin_chroma: float | None = None
    person: float = 0.0                   # partea din cadru ocupată de persoană
    d_l: float | None = None              # L* subiect − fundal
    sharp_ratio: float | None = None      # claritatea subiectului / a fundalului
    d_sat: float | None = None            # saturația subiectului − a fundalului
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def _vectorscope(bgr: np.ndarray):
    import cv2

    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    cr, cb = (ycc[..., 1] - 128) / 128, (ycc[..., 2] - 128) / 128
    return ycc[..., 0], cb, cr


def read(bgr: np.ndarray, mask: np.ndarray | None = None, faces: list | None = None) -> Reading:
    """`mask`: masca persoanei 0..1 (segment.matte_image), opțională; `faces`: fețele (faces.Face, normalizate)."""
    import cv2

    h, w = bgr.shape[:2]
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = lab[..., 0] * 100 / 255
    y, cb, cr = _vectorscope(bgr)
    chroma = np.hypot(cb, cr)
    ang = (np.degrees(np.arctan2(cr, cb)) + 360) % 360
    # cadranele, ponderate cu saturația: pixelii gri nu contează
    wq = chroma * (chroma > 0.04)
    tot = float(wq.sum()) or 1e-9
    quads = [float(wq[(cb >= 0) & (cr >= 0)].sum()), float(wq[(cb < 0) & (cr >= 0)].sum()),
             float(wq[(cb < 0) & (cr < 0)].sum()), float(wq[(cb >= 0) & (cr < 0)].sum())]
    hot = bgr.min(2) >= 250
    r = Reading(mean_l=float(L.mean()), clipped=float(hot.mean()), face_clipped=0.0,
                crushed=float((bgr.max(2) <= 5).mean()), quadrants=sum(q / tot >= QUAD_MIN for q in quads),
                chroma=float(chroma.mean()))

    # pielea: pixelii din fețe (sau din persoană) care au culoare de piele, luminați (nu umbră, nu ars)
    region = np.zeros((h, w), bool)
    for f in faces or []:
        x0, y0 = int(f.x * w + f.w * w * 0.2), int(f.y * h + f.h * h * 0.15)
        x1, y1 = int(f.x * w + f.w * w * 0.8), int(f.y * h + f.h * h * 0.85)
        region[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)] = True
    if not region.any() and mask is not None:
        region = mask > 0.5
    if region.any():
        r.face_clipped = float(hot[region].mean())
    skin = region & (ang > 60) & (ang < 200) & (chroma > 0.03) & (y > 50) & (y < 235)   # magenta … galben-verde
    if skin.sum() > 200:
        r.skin_angle = float(np.degrees(np.arctan2(cr[skin].mean(), cb[skin].mean())) % 360)
        r.skin_chroma = float(chroma[skin].mean())

    if mask is not None:
        fg, bg = mask > 0.5, mask < 0.1
        r.person = float(fg.mean())
        if r.person > 0.03 and bg.mean() > 0.05:
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
            sat = hsv[..., 1] / 255
            lap = np.abs(cv2.Laplacian(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), cv2.CV_32F))
            r.d_l = float(L[fg].mean() - L[bg].mean())
            r.sharp_ratio = float(lap[fg].mean() / max(lap[bg].mean(), 1e-3))
            r.d_sat = float(sat[fg].mean() - sat[bg].mean())
    r.notes = advice(r)
    return r


def advice(r: Reading) -> list[str]:
    out = []
    if r.skin_angle is not None:
        dev = (r.skin_angle - SKIN_LINE + 180) % 360 - 180
        # pe vectorscop roșul e la ~103°, galbenul la ~167°: peste linie = spre galben, sub ea = spre roșu
        if dev > SKIN_TOL:
            out.append(f"pielea e cu {dev:.0f}° spre galben/verde față de linia pielii: pare bolnavă → "
                       f"color_grade(skin_hue={-min(dev * 0.8, 15):.0f}) mută doar pielea; dacă tot cadrul e verzui, tint spre magenta")
        elif dev < -SKIN_TOL:
            out.append(f"pielea e cu {-dev:.0f}° spre roșu/magenta față de linia pielii: pare congestionată → "
                       f"color_grade(skin_hue={min(-dev * 0.8, 15):.0f}) mută doar pielea; dacă tot cadrul e roz, tint spre verde")
        if r.skin_chroma is not None and r.skin_chroma > SKIN_HOT:
            out.append(f"pielea e foarte saturată ({r.skin_chroma:.2f}): pe un thumbnail poate fi voit, în video pare "
                       "portocalie → color_grade(skin_sat=0.85) sau teal_orange mai jos")
    if r.quadrants < 2 and r.chroma > 0.03:
        out.append("toată culoarea stă într-un singur cadran: cadru plat, fără separare → răcește umbrele / "
                   "încălzește luminile (teal_orange), dacă nu e o lume monocromă voită")
    if r.face_clipped > 0.02:
        out.append(f"{r.face_clipped:.0%} din față e arsă (alb pur) → exposure mai jos; pielea arsă nu se mai repară")
    elif r.clipped > 0.15:
        out.append(f"{r.clipped:.0%} din cadru e alb pur: dacă nu e text sau un fundal alb voit, exposure mai jos")
    if r.crushed > 0.15:
        out.append(f"{r.crushed:.0%} din cadru e strivit (negru pur) → ridică umbrele, dacă nu e voit")
    if r.d_l is not None:
        cues = [abs(r.d_l) > 10, (r.sharp_ratio or 0) > 1.3, (r.d_sat or 0) > 0.08]
        if not any(cues):
            out.append("subiectul nu se desparte de fundal (nici luminozitate, nici claritate, nici saturație) → "
                       "fundalul mai întunecat / estompat (background mode=dim sau blur) sau subiectul mai luminos")
    return out


def report(r: Reading, where: str) -> str:
    rows = [(f"{where}: L* mediu {r.mean_l:.0f}, cadrane ocupate {r.quadrants}/4, saturație {r.chroma:.2f}, "
             f"ars {r.clipped:.1%} (din fețe {r.face_clipped:.1%}), strivit {r.crushed:.1%}")]
    if r.skin_angle is not None:
        rows.append(f"pielea: {r.skin_angle:.0f}° (linia pielii {SKIN_LINE:.0f}°), saturație {r.skin_chroma:.2f}")
    if r.d_l is not None:
        rows.append(f"subiect vs fundal: ΔL* {r.d_l:+.0f}, claritate ×{r.sharp_ratio:.1f}, saturație "
                    f"{r.d_sat:+.2f}, persoana {r.person:.0%} din cadru")
    rows += [f"- {n}" for n in r.notes] or ["- nimic de corectat"]
    return "\n".join(rows)
