"""Clienții agenției: sistemul fiecăruia (ce repetăm în fiecare clip), rundele de revizie și cifrele de după postare.

Totul stă în VEDIT_HOME/.clients/<client>/: `system.json` (ClientSystem), `perf.jsonl` (o postare pe rând).
Proiectul e legat de client prin `ProjectState.client`. Rundele de revizie stau în proiect (`reviews.json`).
Skill-uri: client-system, client-review, performance-loop, music-rights."""
from __future__ import annotations

import json
import re
import statistics
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Account = Literal["business", "creator", "personal"]
PLATFORMS = ("instagram", "facebook", "tiktok", "youtube")
# licențele de muzică pe care le acceptă un cont business (comercial); restul cer dovadă (skill music-rights)
COMMERCIAL_OK = ("cc by", "cc0", "public domain", "royalty-free", "artlist", "epidemic", "musicbed", "soundstripe",
                 "meta sound collection", "commercial music library", "youtube audio library", "own", "proprie",
                 "comandată", "licențiat", "licensed")
# metricile pe care le citim, pe platformă (numele din API-uri / din Studio), toate numere
METRICS = {
    "instagram": ("views", "reach", "likes", "comments", "shares", "saved", "reposts", "ig_reels_avg_watch_time",
                  "reels_skip_rate", "follows"),
    "facebook": ("views", "reach", "likes", "comments", "shares", "avg_watch_time"),
    "tiktok": ("views", "likes", "comments", "shares", "saves", "avg_watch_time", "full_watch_rate", "follows"),
    "youtube": ("views", "likes", "comments", "shares", "avg_view_duration", "avg_view_pct", "viewed_vs_swiped",
                "ctr", "subscribers_gained"),
}


class ClientSystem(BaseModel):
    """Ce repetăm în fiecare clip al clientului, ca să-l recunoască omul înainte să citească numele
    (Romaniuk: un activ distinctiv trebuie să fie cunoscut și unic, deci folosit consecvent)."""
    name: str = ""
    accounts: dict[str, Account] = {}       # platformă → tipul contului (decide ce muzică e voie)
    motion_style: str | None = None
    motion_palette: dict[str, str] = {}
    caption_style: str | None = None
    brand_kit: str | None = None            # kit-ul salvat cu brand_kit (logo, culori, font, intro/outro)
    sound: str = ""                         # ex. „muzică sub voce la −22 dB, efecte rare și grele”
    thumbs: str = ""                        # sistemul de thumbnail: fundal, cine/ce e în față, accentul, textul
    hooks: list[str] = []                   # hook-uri care au mers (din performance-loop)
    rules: list[str] = []                   # ce vrea / ce nu vrea, cu vorbele clientului
    rounds: int = 2                         # runde de revizie incluse
    updated: str = ""


class Note(BaseModel):
    at: float
    end: float | None = None
    text: str
    clip: str | None = None
    heard: str = ""                         # ce se aude acolo (din transcriere)
    on_screen: list[str] = []               # grafice / blocuri de motion de acolo


class Round(BaseModel):
    n: int
    date: str
    render: str | None = None               # versiunea la care s-au dat notițele
    notes: list[Note] = []


def check_id(cid: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", cid or ""):
        raise ValueError("id-ul clientului: litere mici, cifre, _ și - (maxim 40), ex. alin-ionescu")
    return cid


def client_dir(cid: str) -> Path:
    from .project import home

    d = home() / ".clients" / check_id(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(cid: str) -> ClientSystem:
    f = client_dir(cid) / "system.json"
    return ClientSystem.model_validate_json(f.read_text()) if f.exists() else ClientSystem(name=cid)


def save(cid: str, cs: ClientSystem) -> None:
    cs.updated = time.strftime("%Y-%m-%d")
    f = client_dir(cid) / "system.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(cs.model_dump_json(indent=2))
    tmp.replace(f)


def view(cs: ClientSystem) -> str:
    rows = [f"client: {cs.name}" + (f" (actualizat {cs.updated})" if cs.updated else "")]
    if cs.accounts:
        rows.append("conturi: " + ", ".join(f"{p} {t}" for p, t in cs.accounts.items()))
    look = [x for x in (cs.motion_style and f"stil {cs.motion_style}", cs.caption_style and f"subtitrări {cs.caption_style}",
                        cs.motion_palette.get("accent") and f"accent {cs.motion_palette['accent']}",
                        cs.brand_kit and f"kit {cs.brand_kit}") if x]
    if look:
        rows.append("imagine: " + " · ".join(look))
    for label, v in (("sunet", cs.sound), ("thumbnail", cs.thumbs)):
        if v:
            rows.append(f"{label}: {v}")
    if cs.hooks:
        rows.append("hook-uri care au mers: " + "; ".join(cs.hooks))
    if cs.rules:
        rows.append("reguli: " + "; ".join(cs.rules))
    rows.append(f"runde de revizie incluse: {cs.rounds}")
    return "\n".join(rows)


# ------------------------------------------------------------------ revizii
TC = r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,2}))?|(\d+(?:[.,]\d+)?)\s*s\b"


def _secs(m: re.Match) -> float:
    if m[5]:
        return float(m[5].replace(",", "."))
    h, mi, s, frac = int(m[1] or 0), int(m[2]), int(m[3]), m[4]
    return h * 3600 + mi * 60 + s + (float("0." + frac) if frac else 0.0)


def parse_notes(text: str) -> list[Note]:
    """Notițele clientului, una pe rând: „0:12 scoate pauza”, „0:20-0:24 textul e prea mic”, „15s mai tare”.
    Rândurile fără timp devin notițe generale (at = -1)."""
    out = []
    for raw in (text or "").splitlines():
        line = raw.strip(" -•*\t")
        if not line:
            continue
        m = re.match(rf"^\[?({TC})\]?(?:\s*[-–]\s*\[?({TC})\]?)?\s*[:\-–]?\s*(.*)$", line)
        if m:
            t0 = _secs(re.match(TC, m[1]))
            t1 = _secs(re.match(TC, m[7])) if m[7] else None
            out.append(Note(at=t0, end=t1 if t1 and t1 > t0 else None, text=m[13].strip() or line))
        else:
            out.append(Note(at=-1, text=line))
    return out


def load_rounds(project_dir: Path) -> list[Round]:
    f = project_dir / "reviews.json"
    return [Round(**r) for r in json.loads(f.read_text())] if f.exists() else []


def save_rounds(project_dir: Path, rounds: list[Round]) -> None:
    f = project_dir / "reviews.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps([r.model_dump() for r in rounds], ensure_ascii=False, indent=2))
    tmp.replace(f)


# ------------------------------------------------------------------ performanță
def perf_add(cid: str, row: dict) -> None:
    with open(client_dir(cid) / "perf.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def perf_rows(cid: str) -> list[dict]:
    f = client_dir(cid) / "perf.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def rates(platform: str, m: dict, duration: float) -> dict:
    """Ratele care compară postări de mărimi diferite. Instagram: trimiterile și like-urile pe reach (Mosseri),
    cât din clip se vede, câți sar în primele 3 s. YouTube Shorts: viewed vs swiped. Fără reach: pe vizualizări."""
    base = m.get("reach") or m.get("views") or 0
    out = {}
    if base:
        for k in ("shares", "saved", "saves", "likes", "comments", "follows"):
            if m.get(k) is not None:
                out[f"{k}/1k"] = round(1000 * m[k] / base, 2)
    watch = m.get("ig_reels_avg_watch_time")
    if watch is not None and duration:
        out["watch_pct"] = round(100 * watch / 1000 / duration, 1)   # API-ul dă milisecunde
    elif m.get("avg_watch_time") is not None and duration:
        out["watch_pct"] = round(100 * m["avg_watch_time"] / duration, 1)
    elif m.get("avg_view_duration") is not None and duration:
        out["watch_pct"] = round(100 * m["avg_view_duration"] / duration, 1)
    for k in ("avg_view_pct", "viewed_vs_swiped", "full_watch_rate", "reels_skip_rate", "ctr"):
        if m.get(k) is not None:
            out[k] = m[k]
    return out


LOWER_IS_BETTER = {"reels_skip_rate"}


def perf_report(cid: str) -> str:
    rows = perf_rows(cid)
    if not rows:
        return "nicio postare înregistrată (perf_record după ce clipul are 48-72 h)"
    out = []
    for platform in sorted({r["platform"] for r in rows}):
        rs = [r for r in rows if r["platform"] == platform]
        keys = sorted({k for r in rs for k in r["rates"]})
        out.append(f"== {platform}: {len(rs)} postări")
        med = {k: statistics.median([r["rates"][k] for r in rs if k in r["rates"]]) for k in keys}
        out.append("mediana: " + " · ".join(f"{k} {v:g}" for k, v in med.items()))
        if len(rs) < 3:
            out.append("(sub 3 postări: nicio concluzie încă, doar notează)")
        main = next((k for k in ("shares/1k", "watch_pct", "viewed_vs_swiped", "avg_view_pct") if k in med), None)
        for r in sorted(rs, key=lambda r: r["rates"].get(main, 0), reverse=True):
            f = r.get("features", {})
            vs = []
            for k in keys:
                if k in r["rates"] and med[k]:
                    d = r["rates"][k] / med[k] - 1
                    if k in LOWER_IS_BETTER:
                        d = -d
                    if abs(d) >= 0.25:
                        vs.append(f"{k} {'+' if d > 0 else ''}{d * 100:.0f}%")
            feat = ", ".join(f"{k}={v}" for k, v in f.items() if v not in (None, "", [], 0))
            out.append(f"- {r['project']} ({r['date']}): {' · '.join(vs) or 'în jurul medianei'}\n    {feat}")
        if len(rs) >= 3 and main:
            out.append(f"Sortat după {main}. Caută ce au în comun primele față de ultimele (hook, durată, ritm, stil); "
                       "o diferență pe 3 postări e un indiciu, nu o regulă.")
    return "\n".join(out)
