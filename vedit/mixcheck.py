"""Verificarea mixului (skill sound-theory): efectele sonore față de voce, de telefon și unele față de altele.

Ce verifică, pe timeline (fără randare):
- mascarea în timp: un efect cu atac puternic ascunde ~100 ms din ce urmează și ~20 ms din ce e înainte, deci
  un cuvânt care începe acolo își pierde prima silabă;
- telefonul: un efect cu aproape toată energia sub 300 Hz nu se aude pe difuzorul unui telefon;
- straturile (Murch, „legea celor 2,5”): trei efecte care sună deodată sau trei din aceeași familie într-o
  secundă se topesc într-un zgomot;
- densitatea față de tempo-ul look-ului și același fișier de trei ori la rând;
- muzica: nivelul și ducking-ul față de recomandarea stilului.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SR = 48000
# efectele care au un atac sau un corp destul de greu cât să mascheze vorba de după ele
MASKERS = {"impact", "bass_drop", "whoosh", "riser", "buildup", "swipe", "reverse", "glitch", "camera"}
FAMILY = {"whoosh": "aer", "swipe": "aer", "reverse": "aer", "riser": "aer", "buildup": "aer",
          "pop": "click", "click": "click", "camera": "click", "bleep": "click", "error": "click", "glitch": "click",
          "impact": "lovitură", "bass_drop": "lovitură", "ding": "ton"}
ONSET = {"impact", "bass_drop", "pop", "click", "ding", "camera", "glitch", "error"}
HIT_LATE = 0.15           # vârful mai târziu de atât, la un efect ONSET = desincronizat
PHONE_HZ = 300.0
PHONE_MIN = 0.05          # sub 5% din energie peste 300 Hz (partea de telefon cu ~13 dB sub restul): nu se aude
FWD_MASK, BACK_MASK = 0.12, 0.02
MASK_DB = 6.0             # un efect cu mai mult de atât sub voce nu-i mai ascunde silaba
# efecte pe 10 s, peste care tempo-ul e depășit
DENSITY = {"chill": 4.5, "": 6.0, "hyper": 10.0}   # alarmă, nu țintă (reels-pro: intro 4-6 lovituri în 10 s, corp 1 la 4-6 s)
# muzica sub voce (volume_db în vedit), pe profil: [cel mai încet, cel mai tare]
MUSIC_DB = {"sparse": (-26.0, -18.0), "chill": (-24.0, -16.0), "": (-22.0, -14.0), "hyper": (-20.0, -12.0)}


@dataclass
class Issue:
    sev: str            # P1 = se aude clar, P2 = cosmetic
    at: float | None
    msg: str
    fix: str

    def line(self) -> str:
        where = f"{self.at:6.2f}s " if self.at is not None else ""
        return f"[{self.sev}] {where}{self.msg} → {self.fix}"


@dataclass
class SfxInfo:
    peak: float         # secunde de la începutul fișierului până la vârful energiei (20 ms)
    dur: float          # până unde e un strat perceput (−20 dB sub vârf; coada mai încetă nu mai contează)
    phone: float        # partea din energie peste 300 Hz
    loud: float = -16.0  # dBFS, cea mai tare fereastră de 100 ms (ca sfxlib.prepare)


def analyze_sfx(x: np.ndarray, sr: int = SR) -> SfxInfo:
    """Vârful, durata audibilă și partea din energie care ajunge pe un difuzor de telefon."""
    mono = x.mean(1) if x.ndim == 2 else x
    if len(mono) < 64:
        return SfxInfo(0.0, 0.0, 1.0, -90.0)
    win = max(1, int(sr * 0.02))
    rms = np.sqrt(np.convolve(mono ** 2, np.ones(win) / win, mode="same"))
    p = int(rms.argmax())
    loud = rms > rms[p] * 10 ** (-20 / 20)
    end = len(rms) - int(np.argmax(loud[::-1]))
    spec = np.abs(np.fft.rfft(mono * np.hanning(len(mono)))) ** 2
    f = np.fft.rfftfreq(len(mono), 1 / sr)
    tot = float(spec[f > 20].sum()) or 1e-12
    w100 = max(1, min(len(mono), int(sr * 0.1)))
    loud = float(np.sqrt(np.convolve(mono ** 2, np.ones(w100) / w100, mode="valid").max()))
    return SfxInfo(round(p / sr, 3), round(end / sr, 3), float(spec[f >= PHONE_HZ].sum()) / tot,
                   round(20 * np.log10(max(loud, 1e-9)), 1))


def check(sfx: list, words: list[tuple[float, str]], info: Callable[[object], SfxInfo],
          tempo: str = "", profile: str = "", music=None, duration: float = 0.0,
          path_of: Callable[[object], str] | None = None, voice_db: float | None = None) -> list[Issue]:
    """`sfx`: Sfx-urile timeline-ului; `words`: (început pe timeline, text) pentru fiecare cuvânt rostit;
    `info(s)`: SfxInfo pentru fișierul efectului; `path_of(s)`: fișierul (pentru repetiții); `voice_db`: nivelul
    vocii cât vorbește omul (dBFS RMS, înainte de loudnorm, la fel ca efectele)."""
    out: list[Issue] = []
    items = sorted(sfx, key=lambda s: s.at)
    infos = {id(s): info(s) for s in items}
    onsets = sorted(words)

    # 1. mascarea în timp: un cuvânt care începe imediat după atacul unui efect greu
    for s in items:
        if s.kind not in MASKERS and s.kind in FAMILY:
            continue
        level = infos[id(s)].loud + s.volume_db
        if (level < voice_db - MASK_DB) if voice_db is not None else s.volume_db < -22:
            continue
        hit = s.at + infos[id(s)].peak
        for t, w in onsets:
            if hit - BACK_MASK <= t <= hit + FWD_MASK:
                quieter = (level - (voice_db - MASK_DB - 1)) if voice_db is not None else s.volume_db + 23
                rel = f", la {level - voice_db:+.0f} dB față de voce" if voice_db is not None else ""
                out.append(Issue("P1", round(hit, 2), f"{s.kind} ({s.id}{rel}) cade pe începutul cuvântului „{w}”: "
                                 "prima silabă se pierde (mascare)",
                                 f"mută-l cu ~{t - hit + 0.15:.2f} s mai devreme, în pauză, sau coboară-l cu "
                                 f"~{max(quieter, 1):.0f} dB"))
                break
            if t > hit + FWD_MASK:
                break

    # 1b. lovitura târzie: la efectele care trebuie să lovească pe cadru, vârful mult după momentul pus
    for s in items:
        if s.kind in ONSET and infos[id(s)].peak > HIT_LATE:
            out.append(Issue("P1", round(s.at, 2), f"{s.kind} ({s.id}) lovește abia la +{infos[id(s)].peak:.2f} s "
                             "după momentul pus: se aude după imagine", "alt sunet (vedit-sfx audit taie biblioteca pe "
                             f"lovitură) sau mută-l cu {infos[id(s)].peak:.2f} s mai devreme"))

    # 2. telefonul
    seen: set[str] = set()
    for s in items:
        i = infos[id(s)]
        key = path_of(s) if path_of else s.kind
        if i.phone < PHONE_MIN and key not in seen:
            seen.add(key)
            out.append(Issue("P2" if s.kind == "bass_drop" else "P1", round(s.at, 2), f"{s.kind} ({s.id}): partea peste {PHONE_HZ:.0f} Hz e cu "
                             f"{-10 * np.log10(max(i.phone, 1e-6)):.0f} dB sub restul: pe difuzorul telefonului nu se aude",
                             "pune peste el un strat de atac (click / crack) sau alege un sunet cu atac"))

    # 3. straturile: câte efecte sună deodată; trei din aceeași familie într-o secundă
    for k, s in enumerate(items):
        live = [o for o in items[:k] if o.at + infos[id(o)].dur > s.at + 0.03]
        if len(live) >= 2:
            out.append(Issue("P2", round(s.at, 2), f"{len(live) + 1} efecte sună deodată "
                             f"({', '.join(o.kind for o in live + [s])}): peste 2,5 straturi se aude zgomot",
                             "păstrează-l pe cel mai important; restul scoate-le sau mută-le"))
    fam_hits: set[float] = set()
    for k, s in enumerate(items):
        fam = FAMILY.get(s.kind)
        if not fam:
            continue
        same = [o for o in items[k:] if FAMILY.get(o.kind) == fam and o.at - s.at <= 1.0]
        if len(same) >= 3 and not any(abs(s.at - f) < 1.0 for f in fam_hits):
            fam_hits.add(s.at)
            out.append(Issue("P2", round(s.at, 2), f"{len(same)} sunete „{fam}” într-o secundă: se topesc într-unul",
                             "unul singur, pe lovitura cea mai importantă"))

    # 4. densitatea și repetițiile
    if duration > 0 and items:
        per10 = len(items) / duration * 10
        lim = DENSITY.get(tempo, DENSITY[""])
        if per10 > lim:
            out.append(Issue("P2", None, f"{per10:.1f} efecte la 10 s (tempo „{tempo or 'normal'}”: cel mult {lim:g})",
                             "taie efectele de pe mișcările mici; rămân loviturile care contează"))
    if path_of:
        run, prev = 1, None
        for s in items:
            p = path_of(s)
            run = run + 1 if p == prev else 1
            prev = p
            if run == 3:
                out.append(Issue("P2", round(s.at, 2), f"același sunet ({s.kind}) de trei ori la rând",
                                 "variază: alt efect din bibliotecă sau unul dintre ele scos"))

    # 5. muzica
    if music is not None:
        key = "sparse" if profile == "sparse" else tempo
        lo, hi = MUSIC_DB.get(key, MUSIC_DB[""])
        if words and not music.duck:
            out.append(Issue("P1", None, "muzica nu coboară sub voce (duck=false) deși se vorbește",
                             "music_set(..., duck=true)"))
        if words and music.volume_db > hi:
            out.append(Issue("P1", None, f"muzica la {music.volume_db:g} dB e prea tare pentru stilul ăsta "
                             f"(recomandat {lo:g}…{hi:g} dB sub voce)", f"music_set cu volume_db ≈ {(lo + hi) / 2:g}"))
        elif words and music.volume_db < lo - 4:
            out.append(Issue("P2", None, f"muzica la {music.volume_db:g} dB abia se aude (recomandat {lo:g}…{hi:g})",
                             "urc-o câțiva dB sau scoate-o de tot, dacă e intenționat"))
    out.sort(key=lambda i: (i.sev, i.at if i.at is not None else -1))
    return out


def report(issues: list[Issue], stats: dict) -> str:
    head = ", ".join(f"{k}: {v}" for k, v in stats.items())
    if not issues:
        return f"mix ok ({head})"
    p1 = sum(i.sev == "P1" for i in issues)
    return f"{len(issues)} observații ({p1} P1) · {head}\n" + "\n".join(i.line() for i in issues)


def decode(path: str | Path) -> np.ndarray:
    from .sfxlib import _decode

    return _decode(Path(path))
