"""Citirea unui cadru ca un operator și ca un tipograf (skill-urile composition și typography).

Primește același cadru de două ori: `full` (cu tot ce e peste imagine) și `clean` (doar imaginea). Diferența dintre
ele e stratul de text și grafică, deci nu e nevoie de OCR.

Încadrarea (pe `clean`, cu fața găsită de YuNet):
- linia ochilor: pe orizontal la o treime de sus (Thompson, *Grammar of the Shot*); pe vertical, la 23 de reels
  vorbite măsurate, mediana e 47% de sus (jumătate între 40% și 63%), fiindcă jos stau subtitrările și interfața;
- capul tăiat sus / prea mult aer deasupra, mărimea feței, spațiul de privire (nasul spre marginea apropiată);
- fața sub interfața aplicației (vertical).
Textul (stratul de deasupra):
- rândul prea mic pentru telefon: x-înălțimea sub ~0,2° (pragul de citire fluentă, Legge & Bigelow 2011) înseamnă
  un rând sub ~1,5% din înălțimea cadrului ținut la 30 cm; reels măsurate: mediana 2,9%, sfertul de jos 2,5%;
- contrastul de luminanță al textului cu ce e sub el (WCAG: 3:1 text mare, 4,5:1 text mic);
- textul sub interfață (zonele sigure) și textul peste față.
Pragurile și sursele: skills/composition/references/ și skills/typography/references/.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# zonele acoperite de interfață pe un clip vertical, ca fracție din cadru. Organic: sus titlul / căutarea, jos
# numele + descrierea + sunetul, dreapta coloana de butoane. Reclame: marginile cerute de Meta pentru Reels
# (14% sus, 35% jos, 6% lateral), preluate din ghiduri secundare — pagina oficială nu s-a putut citi.
UI = {"organic": {"top": 0.08, "bottom": 0.20, "side": 0.0, "rail": (0.86, 0.45)},
      "ads": {"top": 0.14, "bottom": 0.35, "side": 0.06, "rail": (0.86, 0.45)}}
EYES_V = (0.28, 0.60)       # linia ochilor pe vertical (de sus): în afara ei fața e prea sus / prea jos
EYES_H = (0.24, 0.45)       # pe orizontal: o treime de sus, cu toleranță
FACE_MIN_V = 0.12           # fața din înălțime, pe un clip vorbit vertical (reels cu ≥ 5k like-uri: 25%)
TEXT_TINY, TEXT_SMALL = 0.015, 0.022   # înălțimea unui rând, din înălțimea cadrului
DIFF = 28                   # diferența de culoare (0-255) de la care un pixel ține de stratul de deasupra


@dataclass
class Line:
    y0: float
    y1: float
    x0: float
    x1: float
    contrast: float | None = None

    @property
    def h(self) -> float:
        return self.y1 - self.y0


@dataclass
class Reading:
    vertical: bool
    face: tuple[float, float, float, float] | None = None   # x, y, w, h
    eyes: float | None = None           # linia ochilor, de sus (0..1)
    look: float = 0.0                   # încotro e întors capul: <0 spre stânga cadrului, >0 spre dreapta
    lines: list[Line] = field(default_factory=list)
    cover: float = 0.0                  # cât din cadru acoperă stratul de text și grafică
    on_face: float = 0.0                # cât din față e acoperit
    notes: list[tuple[str, str]] = field(default_factory=list)   # (gravitate, text)


def _lum(bgr: np.ndarray) -> np.ndarray:
    """Luminanța relativă WCAG (0..1), pe sRGB liniarizat."""
    c = bgr.astype(np.float32) / 255
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.0722 * c[..., 0] + 0.7152 * c[..., 1] + 0.2126 * c[..., 2]


def _ratio(a: float, b: float) -> float:
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def text_lines(full: np.ndarray, clean: np.ndarray) -> tuple[list[Line], np.ndarray]:
    """Rândurile de text din stratul de deasupra și masca lui. Un rând = o bandă orizontală de pixeli schimbați care
    are „dinți” (litere: multe treceri plin-gol pe orizontală), nu o bară sau un panou plin."""
    import cv2

    h, w = full.shape[:2]
    diff = np.abs(full.astype(np.int16) - clean.astype(np.int16)).max(2)
    mask = diff > DIFF
    if mask.mean() < 0.9:       # zgomotul de compresie și granulația dau diferențe mici peste tot: pragul urcă cu ele
        mask = diff > max(DIFF, 3 * float(np.median(diff)) + 20)
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).astype(bool)
    if mask.mean() < 0.0005:
        return [], mask
    lum_f = _lum(full)
    # literele: în panouri pline, textul e ce diferă de culoarea dominantă a panoului
    rows = mask.mean(1)
    lines: list[Line] = []
    on = rows > 0.004
    y = 0
    while y < h:
        if not on[y]:
            y += 1
            continue
        y1 = y
        while y1 < h and on[y1]:
            y1 += 1
        band = mask[y:y1]
        cols = np.flatnonzero(band.any(0))
        x0, x1 = int(cols[0]), int(cols[-1]) + 1
        sub_l = lum_f[y:y1, x0:x1]
        sub_m = band[:, x0:x1]
        fill = float(sub_m.mean())
        if fill > 0.8:              # panou plin: literele sunt cele care se despart de mediana panoului
            med = float(np.median(sub_l))
            dev = np.abs(sub_l - med)       # vigneta și textura panoului se abat puțin; literele, mult
            glyph = dev > max(0.12, 0.5 * float(np.percentile(dev, 99)))
        else:
            glyph = sub_m
        # dinții: treceri pe orizontală, pe rândul din mijloc al benzii de litere
        gr = np.flatnonzero(glyph.mean(1) > 0.01)
        if len(gr) >= 3:
            g0, g1 = int(gr[0]), int(gr[-1]) + 1
            # două rânduri într-un panou: mijlocul benzii poate cădea între ele, deci se numără pe mai multe rânduri
            teeth = max(int(np.abs(np.diff(glyph[g0 + int((g1 - g0) * q)].astype(np.int8))).sum())
                        for q in (0.15, 0.3, 0.5, 0.7, 0.85))
            gh = (g1 - g0) / h
            if teeth >= 8 and gh >= 0.006:
                # un rând de litere poate fi lipit de altele: desparte după golurile din profilul vertical
                prof = glyph[g0:g1].mean(1)
                cut = prof < 0.15 * prof.max()
                a = 0
                segs = []
                for k in range(len(prof) + 1):
                    if k == len(prof) or cut[k]:
                        if k - a >= max(0.006 * h, 3):
                            segs.append((a, k))
                        a = k + 1
                for a, b in segs or [(0, g1 - g0)]:
                    gl = glyph[g0 + a:g0 + b]
                    gc = np.flatnonzero(gl.any(0))
                    if len(gc) < 4:
                        continue
                    ll = sub_l[g0 + a:g0 + b]
                    fg = ll[gl]
                    # fundalul rândului: ce e sub el în cadrul curat dacă nu e panou, altfel restul panoului
                    if fill > 0.8:
                        bgv = ll[~gl]
                    else:
                        ring = cv2.dilate(gl.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~gl
                        bgv = ll[ring]
                    con = _ratio(float(np.median(fg)), float(np.median(bgv))) if len(fg) > 20 and len(bgv) > 20 else None
                    lines.append(Line((y + g0 + a) / h, (y + g0 + b) / h, (x0 + gc[0]) / w, (x0 + gc[-1] + 1) / w, con))
        y = y1
    # diacriticele, cozile literelor și umbrele ies ca „rânduri” subțiri lipite de rândul lor: nu sunt text separat
    lines = [ln for ln in lines if ln.h >= 0.012 or not any(
        o is not ln and o.h > ln.h and min(abs(ln.y0 - o.y1), abs(o.y0 - ln.y1)) < 0.02 for o in lines)]
    return lines, mask


def read(full: np.ndarray, clean: np.ndarray | None, faces: list, platform: str = "organic") -> Reading:
    """faces: fețele din cadrul curat (faces.Face, normalizate). clean=None: doar încadrarea."""
    h, w = full.shape[:2]
    r = Reading(vertical=h > w)
    ui = UI.get(platform, UI["organic"])
    if faces:
        f = max(faces, key=lambda x: x.w * x.h)
        r.face = (f.x, f.y, f.w, f.h)
        if f.lm and len(f.lm) >= 6:
            r.eyes = (f.lm[1] + f.lm[3]) / 2
            ex, dist = (f.lm[0] + f.lm[2]) / 2, abs(f.lm[0] - f.lm[2]) or 1e-6
            r.look = float(np.clip((f.lm[4] - ex) / dist, -1, 1))     # nasul față de mijlocul ochilor
        else:
            r.eyes = f.y + 0.42 * f.h
    if clean is not None:
        r.lines, mask = text_lines(full, clean)
        r.cover = float(mask.mean())
        if r.face:
            x, y, fw, fh = r.face
            box = mask[int(max(y, 0) * h):int(min(y + fh, 1) * h), int(max(x, 0) * w):int(min(x + fw, 1) * w)]
            r.on_face = float(box.mean()) if box.size else 0.0
    r.notes = advice(r, ui)
    return r


def advice(r: Reading, ui: dict) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if r.face:
        x, y, fw, fh = r.face
        lo, hi = EYES_V if r.vertical else EYES_H
        close = fh > 0.45                      # prim-plan strâns: capul poate ieși din cadru, ochii rămân sus
        if r.eyes is not None and not close:
            if r.eyes > hi:
                out.append(("P1" if r.eyes > hi + 0.12 else "P2",
                            f"ochii la {r.eyes:.0%} de sus: prea mult aer deasupra capului, fața cade spre "
                            f"{'subtitrări' if r.vertical else 'marginea de jos'} → reframe cu cy mai jos (ochii la "
                            f"{'40-50%' if r.vertical else '~33%'})"))
            elif r.eyes < lo:
                out.append(("P2", f"ochii la {r.eyes:.0%} de sus: fața e lipită de marginea de sus → reframe cu cy mai sus"))
        top = y - 0.22 * fh                    # creștetul, estimat din cutia feței
        if top < 0.0 and not close:
            out.append(("P2", "creștetul iese din cadru la un plan mediu: pare o încadrare ratată → mai puțin zoom "
                              "sau cy mai sus; capul se taie doar la prim-plan strâns"))
        if r.vertical and fh < FACE_MIN_V:
            out.append(("P2", f"fața e {fh:.0%} din înălțime: pe telefon nu se vede expresia → "
                              "auto_reframe(face_size=0.2) sau punch-in"))
        cx = x + fw / 2
        if abs(r.look) > 0.22 and not r.vertical:
            # privește spre dreapta cadrului și stă în dreapta (sau invers): fără spațiu de privire
            if (r.look > 0 and cx > 0.58) or (r.look < 0 and cx < 0.42):
                out.append(("P2", "omul privește spre marginea de care e lipit: fără spațiu de privire → mută-l pe "
                                  "treimea opusă direcției în care se uită (reframe cx)"))
        if r.vertical:
            if y + fh > 1 - ui["bottom"] + 0.02:
                out.append(("P1", "fața coboară sub descrierea și butoanele aplicației → reframe cu fața mai sus"))
        if 0.25 < r.on_face and r.cover < 0.85:      # un cartonaș pe tot ecranul acoperă fața voit
            out.append(("P1", f"{r.on_face:.0%} din față e acoperită de text / grafică → mută blocul (y, slot) sau "
                              "pune-l în spatele persoanei (behind)"))
    for ln in r.lines:
        where = f"rândul de la {ln.y0:.0%} de sus"
        if ln.h < TEXT_TINY:
            out.append(("P1", f"{where} are {ln.h:.1%} din înălțime: pe telefon nu se citește (prag 1,5%; reels "
                              "măsurate 2,9%) → text mai mare sau mai puține cuvinte"))
        elif ln.h < TEXT_SMALL:
            out.append(("P2", f"{where} are {ln.h:.1%} din înălțime: mic pentru telefon (sfertul de jos al reelurilor "
                              "măsurate e 2,5%) → mărește-l dacă trebuie citit, lasă-l dacă e doar etichetă"))
        if ln.contrast is not None:
            need = 3.0 if ln.h >= 0.03 else 4.5
            if ln.contrast < need:
                out.append(("P1" if ln.contrast < 2.2 else "P2",
                            f"{where}: contrast {ln.contrast:.1f}:1 cu ce e sub el (minim {need:g}:1) → cerneală opusă "
                            "fundalului, umbră moale sau panou; diferența de luminozitate, nu de culoare"))
        if r.vertical:
            rx, ry = ui["rail"]
            if ln.y0 < ui["top"] - 0.01:
                out.append(("P1", f"{where} intră sub bara de sus a aplicației (primele {ui['top']:.0%}) → coboară-l"))
            if ln.y1 > 1 - ui["bottom"] + 0.01:
                out.append(("P1", f"text la {ln.y1:.0%} de sus: sub descriere și sunet (ultimele {ui['bottom']:.0%}) "
                                  "→ urcă-l; subtitrările stau la ~70%"))
            elif ln.x1 > rx + 0.01 and ln.y1 > ry:
                out.append(("P2", f"{where} ajunge sub coloana de butoane din dreapta → scurtează rândul sau mută-l "
                                  "spre stânga"))
            if ui["side"] and (ln.x0 < ui["side"] - 0.005 or ln.x1 > 1 - ui["side"] + 0.005):
                out.append(("P2", f"{where} iese din marginea laterală de {ui['side']:.0%} cerută la reclame"))
    # aceeași problemă pe multe rânduri: o singură linie
    seen, uniq = set(), []
    for sev, msg in out:
        key = msg.split("→")[-1]
        if key not in seen:
            seen.add(key)
            uniq.append((sev, msg))
    return sorted(uniq, key=lambda x: x[0])


def report(r: Reading, where: str) -> str:
    head = [f"{where}: {'vertical' if r.vertical else 'orizontal'}"]
    if r.face:
        head.append(f"fața {r.face[3]:.0%} din înălțime, ochii la {r.eyes:.0%} de sus" if r.eyes is not None
                    else f"fața {r.face[3]:.0%} din înălțime")
    else:
        head.append("fără față")
    if r.lines:
        hs = sorted(ln.h for ln in r.lines)
        head.append(f"{len(r.lines)} rânduri de text, {hs[0]:.1%}-{hs[-1]:.1%} din înălțime")
    elif r.cover > 0.0005:
        head.append("grafică fără text citibil")
    rows = [", ".join(head)]
    rows += [f"[{sev}] {msg}" for sev, msg in r.notes] or ["- nimic de corectat"]
    return "\n".join(rows)
