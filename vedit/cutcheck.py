"""Verificarea tăieturilor (skill edit-theory): ce se vede și se aude greșit la o tăietură, măsurat pe timeline.

Fără randare și fără LLM. Ce verifică:
- tăietura în sunet: marginea clipului cade unde vocea e tare și înainte, și după ea (ascultat pe anvelopa
  sursei, nu pe timpii din transcript: Whisper lungește cuvintele peste pauze); transcriptul dă doar numele cuvântului;
- finalul care taie respirația ultimului cuvânt;
- aerul mort la marginea unui clip vorbit și vorbirea lipită peste tăietură (fără respirație);
- cadrele-flash (sub 5 cadre) și tăietura dublă (B-roll care începe la câteva cadre de o tăietură de pe V1);
- săritura pe jumătate: același cadru, mărit cu 3-15% (nici identic, nici alt cadru: regula celor 30° / 20%);
- ritmul de metronom: cadre de aceeași lungime la rând (filmele au lungimi corelate și variate, Cutting 2010;
  la 31 de reels măsurate, variația lungimii cadrelor are mediana 0,57).
Pragurile și sursele: skills/edit-theory/references/.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from statistics import median

import numpy as np

from .timeline import Timeline

HOP = 0.01            # pasul anvelopei de sunet
CUT_WIN = 0.05        # tăietura e ÎN sunet dacă e tare atât înainte și atât după ea
TAIL_MIN = 0.15       # după ultimul sunet al clipului final: sub atât, finalul pare tăiat cu foarfeca
DEAD_IN, DEAD_OUT = 0.6, 0.9   # liniște la intrarea / ieșirea dintr-un clip vorbit
STUCK = 0.06          # aerul (liniștea) din jurul unei tăieturi între două fraze: sub atât se lipesc
FLASH_FRAMES = 5      # un cadru mai scurt de atât nu se citește (dacă nu e montaj pe beat)
DOUBLE = (0.045, 0.2)  # B-roll care începe / se termină la atât de o tăietură: două tăieturi la rând
HALF_JUMP = (1.03, 1.15)   # raportul de mărime între două cadre vecine din aceeași sursă
SAME_LEN = 0.12       # două cadre „la fel de lungi”: diferență sub 12%
METRONOME = 5         # atâtea cadre la fel de lungi la rând
CV_FLAT = 0.25        # variația lungimii cadrelor sub care ritmul e plat (măsurat: q25 = 0,40, mediana 0,57)


@dataclass
class Issue:
    sev: str            # P1 = se vede / se aude clar, P2 = cosmetic
    at: float | None
    msg: str
    fix: str

    def line(self) -> str:
        where = f"{self.at:6.2f}s " if self.at is not None else ""
        return f"[{self.sev}] {where}{self.msg} → {self.fix}"


def _words(c, tr) -> list:
    """Cuvintele din transcript care ating clipul (timp de sursă)."""
    if tr is None:
        return []
    return [w for w in tr.words if w.end > c.src_in - 1.5 and w.start < c.src_out + 1.5]


def envelope(path: str) -> np.ndarray:
    """Tăria sunetului unei surse, în dB, câte o valoare la HOP secunde (mono, 8 kHz, RMS pe 20 ms)."""
    from .ff import ffmpeg_bin

    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, timeout=600).stdout
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    hop = int(8000 * HOP)
    n = len(x) // hop
    if n < 4:
        return np.zeros(0, np.float32)
    e = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1))
    e = np.sqrt((e ** 2 + np.roll(e, 1) ** 2) / 2)            # fereastră de 20 ms
    return (20 * np.log10(np.maximum(e, 1e-5))).astype(np.float32)


class _Ear:
    """Sunetul unui clip la marginile lui: e tare (vorbire) sau liniște, față de vocea și zgomotul sursei."""

    def __init__(self, env: np.ndarray):
        self.env = env
        self.ok = False
        if len(env) > 50:
            floor, ref = np.percentile(env, 15), np.percentile(env, 92)
            self.ok = ref - floor >= 10                       # altfel nu se poate despărți vocea de fond
            self.thr = floor + 0.55 * (ref - floor)

    def loud(self, a: float, b: float) -> float:
        """Partea din [a, b] (secunde din sursă) în care se aude ceva peste prag."""
        i, j = max(int(a / HOP), 0), min(int(b / HOP) + 1, len(self.env))
        return float((self.env[i:j] > self.thr).mean()) if j > i else 0.0

    def quiet_after(self, t: float, limit: float) -> float:
        """Câtă liniște urmează după t (până la primul sunet), cel mult `limit`."""
        i = max(int(t / HOP), 0)
        seg = self.env[i: i + int(limit / HOP)] > self.thr
        hit = np.flatnonzero(seg[:-1] & seg[1:]) if len(seg) > 1 else []
        return float(hit[0] * HOP) if len(hit) else limit

    def quiet_before(self, t: float, limit: float) -> float:
        j = min(int(t / HOP), len(self.env))
        seg = (self.env[max(j - int(limit / HOP), 0): j] > self.thr)[::-1]
        hit = np.flatnonzero(seg[:-1] & seg[1:]) if len(seg) > 1 else []
        return float(hit[0] * HOP) if len(hit) else limit


def snap(ear: "_Ear", s: float, e: float, pad: float, tail: float, lo: float = 0.0, hi: float = 1e9
         ) -> tuple[float, float]:
    """Marginile unui fragment [s, e] (timpii cuvintelor din transcript) puse în liniște: intrarea în pauza
    dinaintea primului sunet, ieșirea în pauza de după ultimul, cu `pad` de aer (la ieșire `tail`). Dacă în
    0,3 s nu e nicio pauză (vorbire legată), rămâne varianta veche: timpul cuvântului ± pad. lo / hi = limite
    peste care nu se trece (cuvântul vecin care NU e în fragment)."""
    a, b = s - pad, e + pad
    if not ear.ok:
        return max(a, lo), min(b, hi)
    step = HOP
    # intrarea: cea mai târzie clipă de liniște de la s înapoi (cel mult 0,3 s)
    t = s + 0.03
    while t > s - 0.3 and ear.loud(t - 0.02, t + 0.02) > 0:
        t -= step
    if t > s - 0.3:
        if t >= s:      # transcriptul a pus începutul în liniște: sunetul începe de fapt mai târziu (cel mult 0,25 s)
            t = min(t + ear.quiet_after(t, 0.25), s + 0.25)
        run = ear.quiet_before(t, 0.5)
        a = t - min(pad, max(run - 0.02, 0.0))
    # ieșirea: prima clipă de liniște de la e înainte (cel mult 0,35 s)
    t = e - 0.03
    while t < e + 0.35 and ear.loud(t - 0.02, t + 0.02) > 0:
        t += step
    if t < e + 0.35:
        if t <= e:      # transcriptul a lungit cuvântul peste pauză: sunetul s-a terminat mai devreme
            t = max(t - ear.quiet_before(t, 0.25), e - 0.25)
        run = ear.quiet_after(t, 0.8)
        b = t + min(tail, max(run - 0.02, 0.0))
    return max(a, lo), min(b, hi)


def _near(ws: list, t: float):
    """Cuvântul din transcript cel mai aproape de momentul t (pentru mesaj)."""
    return min(ws, key=lambda w: 0 if w.start <= t <= w.end else min(abs(w.start - t), abs(w.end - t)), default=None)


def check(tl: Timeline, transcripts: dict, beat: bool = False, envs: dict | None = None) -> tuple[list[Issue], dict]:
    """transcripts: asset -> Transcript (doar cele deja făcute). envs: asset -> envelope(). beat=True: montaj pe
    muzică (cadrele scurte și lungimile de grilă sunt voite). Întoarce (probleme, cifre)."""
    out: list[Issue] = []
    clips, starts = tl.clips, tl.starts()
    if not clips:
        return out, {}
    frame = 1.0 / tl.fps
    ears = {a: _Ear(e) for a, e in (envs or {}).items()}
    heard = 0
    prev_tail: float | None = None      # liniștea de la capătul clipului anterior (None = nu s-a putut asculta)

    for i, (c, s) in enumerate(zip(clips, starts)):
        ear = ears.get(c.asset) if c.volume_db > -90 else None
        ws = _words(c, transcripts.get(c.asset))
        talk = [w for w in ws if w.end > c.src_in and w.start < c.src_out]
        p = clips[i - 1] if i else None
        # aceeași sursă, fără gol: sunetul curge peste tăietură (clip despărțit pentru punch-in), nimic de ascultat
        joined = p is not None and p.asset == c.asset and abs(p.src_out - c.src_in) < 1.5 * frame
        is_last = i == len(clips) - 1
        tail = None
        if ear is not None and ear.ok and talk and not beat:
            heard += 1
            lead = ear.quiet_after(c.src_in, 2.0)
            tail = ear.quiet_before(c.src_out, 2.0)
            # tăietura în sunet: e tare și imediat înainte, și imediat după margine
            if not joined and i and ear.loud(c.src_in - CUT_WIN, c.src_in) > 0.7 and ear.loud(c.src_in, c.src_in + CUT_WIN) > 0.7:
                w = _near(ws, c.src_in)
                out.append(Issue("P1", s, f"{c.id} începe în mijlocul unui sunet" + (f" (lângă „{w.text.strip()}”, w{w.i})" if w else ""),
                                 "mută intrarea pe liniștea dinaintea cuvântului (clip_trim, câteva cadre mai devreme sau "
                                 "după cuvânt)"))
            nxt = clips[i + 1] if not is_last else None
            joined_out = nxt is not None and nxt.asset == c.asset and abs(c.src_out - nxt.src_in) < 1.5 * frame
            if not joined_out and ear.loud(c.src_out - CUT_WIN, c.src_out) > 0.7 and ear.loud(c.src_out, c.src_out + CUT_WIN) > 0.7:
                w = _near(ws, c.src_out)
                out.append(Issue("P1", s + c.body, f"{c.id} se termină în mijlocul unui sunet" +
                                 (f" (lângă „{w.text.strip()}”, w{w.i})" if w else ""),
                                 "lungește clipul până în liniștea de după cuvânt (clip_trim) sau taie înaintea lui"))
            elif is_last and tail < TAIL_MIN:
                out.append(Issue("P1", s + c.body, f"finalul vine la {tail * 1000:.0f} ms după ultimul sunet: pare tăiat "
                                                   "cu foarfeca",
                                 "lasă 0,2-0,4 s după ultimul cuvânt (clip_trim) sau un freeze_frame scurt"))
            if lead > DEAD_IN and i and not joined:
                out.append(Issue("P2", s, f"{c.id}: {lead:.1f} s de liniște după tăietură",
                                 "intră cu 0,1-0,2 s înaintea cuvântului, dacă pauza nu e voită (reacție, privire)"))
            if tail > DEAD_OUT and not is_last and not joined_out:
                out.append(Issue("P2", s + c.body - tail, f"{c.id}: {tail:.1f} s de liniște înainte de tăietură",
                                 "ieși la 0,15-0,3 s după cuvânt; păstrează pauza doar după o idee grea"))
            if prev_tail is not None and not joined and prev_tail + lead < STUCK:
                out.append(Issue("P2", s, f"vorbirea se lipește peste tăietura dinaintea lui {c.id} "
                                          f"({(prev_tail + lead) * 1000:.0f} ms de aer)",
                                 "lasă 3-4 cadre de aer la una din margini: vorbirea fără respirație obosește"))
        prev_tail = tail

        # cadrul-flash
        if not beat and c.duration < FLASH_FRAMES * frame and len(clips) > 1:
            out.append(Issue("P1", s, f"{c.id} ține {c.duration / frame:.0f} cadre: clipește, nu se citește",
                             "scoate-l (clip_remove) sau lungește-l peste 0,3 s"))

        # săritura pe jumătate
        if p is not None and not c.transition:
            same = p.video_assets == c.video_assets and not (p.split or c.split)
            if same and abs(c.src_in - p.src_out) < 30 and not (p.anim or c.anim or p.keys or c.keys or p.animate or c.animate):
                r = max(c.crop.zoom, p.crop.zoom) / max(min(c.crop.zoom, p.crop.zoom), 1e-6)
                shift = abs(c.crop.cx - p.crop.cx) + abs(c.crop.cy - p.crop.cy)
                if HALF_JUMP[0] < r < HALF_JUMP[1] and shift < 0.08:
                    out.append(Issue("P2", s, f"{p.id}→{c.id}: același cadru mărit cu {(r - 1) * 100:.0f}%: pare o "
                                              "greșeală, nu o schimbare de plan",
                                     "ori aceeași încadrare, ori punch-in de cel puțin 20% (reframe zoom), ori B-roll "
                                     "peste tăietură"))

    # tăietura dublă: B-roll-ul începe / se termină la câteva cadre de o tăietură de pe V1
    cuts = starts[1:]
    for b in tl.broll:
        if b.mode != "full" or b.adjust:
            continue
        for edge, name in ((b.start, "începe"), (b.end, "se termină")):
            near = [t for t in cuts if DOUBLE[0] < abs(t - edge) < DOUBLE[1]]
            if near:
                d = edge - near[0]
                out.append(Issue("P2", edge, f"B-roll-ul {b.id} {name} la {abs(d) / frame:.0f} cadre de o tăietură: "
                                             "două tăieturi una după alta, ochiul vede un flash",
                                 "pune marginea B-roll-ului exact pe tăietură sau la peste 0,3 s de ea"))

    # ritmul
    lens = [c.duration for c in clips]
    stats: dict = {"cadre": len(lens), "durata": round(tl.duration, 1)}
    if len(lens) >= 2:
        stats["cadrul median"] = f"{median(lens):.1f} s"
        stats["primul cadru"] = f"{lens[0]:.1f} s"
    if len(lens) >= 4:
        mean = sum(lens) / len(lens)
        cv = (sum((x - mean) ** 2 for x in lens) / len(lens)) ** 0.5 / mean
        stats["variația lungimii"] = f"{cv:.2f}"
        run_len, best, where = 1, 1, 0
        for j in range(1, len(lens)):
            if abs(lens[j] - lens[j - 1]) <= SAME_LEN * max(lens[j], lens[j - 1]):
                run_len += 1
                if run_len > best:
                    best, where = run_len, j - run_len + 1
            else:
                run_len = 1
        if best >= METRONOME:
            out.append(Issue("P2", starts[where], f"{best} cadre la rând de aceeași lungime (~{lens[where]:.1f} s): "
                                                  "ritm de metronom, ochiul îl prezice",
                             "variază: un cadru de două ori mai lung pe ideea grea, două scurte pe enumerare" +
                             (" (pe beat: tipar 1-1-2 sau 2-1-1, nu 1-1-1-1)" if beat else "")))
        elif cv < CV_FLAT and len(lens) >= 6:
            out.append(Issue("P2", None, f"toate cadrele au cam aceeași lungime (variație {cv:.2f}; reels măsurate: 0,57)",
                             "lasă lungimea să urmeze conținutul: ideea grea respiră, enumerarea se strânge"))
    covered = sum(1 for t in cuts if any(b.mode == "full" and not b.adjust and b.start + 0.25 <= t <= b.end - 0.25 for b in tl.broll))
    if cuts:
        stats["tăieturi sub B-roll"] = f"{covered}/{len(cuts)}"
    if heard == 0 and not beat:
        stats["atenție"] = "sunetul de la tăieturi nu s-a verificat (fără transcriere sau voce prea aproape de zgomot)"
    order = {"P1": 0, "P2": 1}
    out.sort(key=lambda x: (order[x.sev], x.at if x.at is not None else -1))
    return out, stats


def report(issues: list[Issue], stats: dict) -> str:
    head = "tăieturi: " + ", ".join(f"{k} {v}" for k, v in stats.items())
    if not issues:
        return head + "\n- nimic de corectat"
    return head + "\n" + "\n".join(i.line() for i in issues[:25]) + \
        (f"\n… încă {len(issues) - 25}" if len(issues) > 25 else "")
