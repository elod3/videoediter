"""Graficul de retenție citit pe montaj (skill retention).

YouTube Studio și Instagram Insights arată câți mai sunt la fiecare secundă. Aici curba se pune peste timeline:
unde pleacă oamenii mai repede decât în restul clipului (cădere), unde se întorc (vârf: revăzut sau trimis) și ce
era atunci pe ecran. Definițiile sunt ale YouTube („Key moments for audience retention”): intro = câți mai sunt
după primele 30 s (la un short folosim 3 s, pragul la care Instagram numără un skip), cădere = pleacă sau sar,
vârf = revăd sau trimit, linie plată = se uită tot.
"""
from __future__ import annotations

import numpy as np


def parse(curve: str) -> list[tuple[float, float]]:
    """„0:100, 3:71, 10:55” → [(secunda, procent)], sortat. Procentul poate trece de 100 (revăzut)."""
    pts = []
    for part in curve.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"punct greșit „{part}”: scrie secunda:procent, ex. 0:100, 3:71, 10:55")
        t, v = part.split(":", 1)
        pts.append((float(t), float(v.strip().rstrip("%"))))
    if len(pts) < 3:
        raise ValueError("curba are nevoie de cel puțin 3 puncte (secunda:procent)")
    pts.sort()
    if any(b[0] <= a[0] for a, b in zip(pts, pts[1:])):
        raise ValueError("două puncte la aceeași secundă")
    if not all(0 <= v <= 300 for _, v in pts) or pts[0][0] < 0:
        raise ValueError("procentele între 0 și 300, secundele de la 0")
    return pts


def read(pts: list[tuple[float, float]], duration: float) -> dict:
    """Căderile și vârfurile, față de panta obișnuită a clipului. Întoarce {"hold", "end", "drops", "spikes"}."""
    t = np.array([p[0] for p in pts])
    v = np.array([p[1] for p in pts])
    hook_t = 3.0 if duration <= 95 else 30.0
    hold = float(np.interp(min(hook_t, t[-1]), t, v))
    slope = np.diff(v) / np.diff(t)                       # puncte procentuale pe secundă, pe fiecare segment
    # panta obișnuită: mediana segmentelor de după hook (în hook pleacă oricum cei mai mulți)
    body = slope[t[:-1] >= min(hook_t, t[-2])]
    base = float(np.median(body)) if len(body) else float(np.median(slope))
    drops, spikes = [], []
    for i, s in enumerate(slope):
        a, b = float(t[i]), float(t[i + 1])
        lost = float(v[i] - v[i + 1])
        if b <= hook_t + 1e-6:
            continue
        if s > 0.05 and -lost >= 1.0:
            spikes.append({"a": a, "b": b, "gain": round(-lost, 1)})
        elif s < min(2.0 * base, base - 0.4) and lost >= 2.0:
            drops.append({"a": a, "b": b, "lost": round(lost, 1), "rate": round(float(-s), 2)})
    drops.sort(key=lambda d: -d["lost"])
    return {"hook_t": hook_t, "hold": round(hold, 1), "end": round(float(v[-1]), 1), "base": round(-base, 2),
            "drops": drops[:5], "spikes": spikes[:5]}


def report(r: dict, context) -> str:
    """context(a, b) -> text scurt cu ce era pe ecran și ce se spunea între secundele a și b."""
    rows = [f"retenție: {r['hold']:.0f}% mai sunt după primele {r['hook_t']:g} s, {r['end']:.0f}% la final; "
            f"în rest se pierd ~{r['base']:.1f} puncte pe secundă"]
    for d in r["drops"]:
        rows.append(f"cădere {d['a']:.1f}-{d['b']:.1f}s: -{d['lost']:g} puncte ({d['rate']:g}/s) · {context(d['a'], d['b'])}")
    for s in r["spikes"]:
        rows.append(f"vârf {s['a']:.1f}-{s['b']:.1f}s: +{s['gain']:g} puncte (revăzut sau trimis) · {context(s['a'], s['b'])}")
    if not r["drops"] and not r["spikes"]:
        rows.append("- curbă lină: nicio cădere și niciun vârf peste panta obișnuită")
    return "\n".join(rows)
