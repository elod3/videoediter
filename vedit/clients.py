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

from pydantic import BaseModel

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


# ---------------- rețete: un clip aprobat ca model pentru următoarele ----------------
TEXT_KEYS = {"text", "word", "words", "items", "title", "subtitle", "label", "value", "to", "from", "quote", "author",
             "name", "role", "kicker", "small", "times", "code", "values", "rev", "scene"}


def recipe_dir(cid: str) -> Path:
    d = client_dir(cid) / "recipes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def recipe_name(name: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", name or ""):
        raise ValueError("numele rețetei: litere mici, cifre, _ și - (maxim 40), ex. reel-sfat")
    return name


def _settings(block: str, params: dict) -> dict:
    """Setările unui bloc (ton, intrare, poziție, culoare), fără conținutul lui: tot ce e text liber în specificația
    blocului rămâne al clipului din care vine."""
    from .motion import BLOCK_HELP

    spec = BLOCK_HELP.get(block, {}).get("params") or {}
    out = {}
    for k, v in params.items():
        if k.startswith("_") or k in TEXT_KEYS or isinstance(v, (list, dict)):
            continue
        kind = str(spec.get(k, ""))
        if kind.startswith("str") or (not kind and isinstance(v, str) and (" " in v or len(v) > 16)):
            continue
        out[k] = v
    return out


def recipe_from(tl, features: dict, grade: dict | None) -> dict:
    """Ce se repetă dintr-un montaj aprobat: aspectul (stil, paletă, subtitrări, culoare, sunet) și SCHELETUL
    (ce bloc, când, cât ține, cu ce setări), fără conținut: textele, cifrele și filmările rămân ale clipului lor."""
    dur = max(tl.duration, 0.1)
    beats = []
    for m in sorted(tl.motion, key=lambda m: m.start):
        beats.append({"at": round(m.start, 2), "pct": round(m.start / dur, 3), "dur": round(m.end - m.start, 2),
                      "block": m.block, "behind": m.behind, "full": m.full,
                      "params": _settings(m.block, m.params),
                      "sfx": sorted({x.kind for x in tl.sfx if abs(x.at - m.start) < 0.25})})
    for g in sorted(tl.graphics, key=lambda g: g.start):
        beats.append({"at": round(g.start, 2), "pct": round(g.start / dur, 3), "dur": round(g.end - g.start, 2),
                      "block": f"graphic:{g.kind}", "behind": g.behind, "full": False,
                      "params": {"position": g.position}, "sfx": []})
    beats.sort(key=lambda b: b["at"])
    lens = sorted(c.duration for c in tl.clips)
    zooms = sorted({round(c.crop.zoom, 2) for c in tl.clips})
    return {
        "look": {"motion_style": tl.motion_style, "motion_palette": dict(tl.motion_palette),
                 "caption_style": tl.caption_style, "caption_engine": tl.caption_engine, "caption_look": tl.caption_look,
                 "caption_y": tl.caption_y, "emphasis_color": tl.emphasis_color, "emphasis_scale": tl.emphasis_scale,
                 "motion_blur": tl.motion_blur, "loudness_lufs": tl.loudness_lufs,
                 "format": [tl.width, tl.height, tl.fps], "fill": tl.fill},
        "grade": grade or {},
        "music": {"volume_db": tl.music.volume_db, "duck": tl.music.duck} if tl.music else None,
        "rhythm": {"duration": round(dur, 1), "shots": len(lens), "shot_median": round(lens[len(lens) // 2], 2) if lens else 0,
                   "zooms": zooms, "transitions": sorted({c.transition.type for c in tl.clips if c.transition}),
                   "broll": len(tl.broll), "overlays": sorted({o.kind for o in tl.overlays})},
        "beats": beats, "features": features,
    }


def recipe_view(name: str, r: dict) -> str:
    lk, rh = r["look"], r["rhythm"]
    rows = [f"rețeta {name} ({r.get('saved', '')}, din {r.get('project', '?')}): {rh['duration']:g} s, {rh['shots']} cadre "
            f"(median {rh['shot_median']:g} s), punch-in {', '.join(f'x{z:g}' for z in rh['zooms'])}",
            f"aspect: stil {lk['motion_style']}, subtitrări {lk['caption_style']}"
            + (f" ({lk['caption_engine']} / {lk['caption_look']})" if lk["caption_engine"] == "motion" else "")
            + (f", muzica la {r['music']['volume_db']:g} dB" if r.get("music") else ", fără muzică")
            + (f", culoare {r['grade'].get('preset') or r['grade'].get('adjust')}" if r.get("grade") else "")]
    if rh["transitions"] or rh["overlays"] or rh["broll"]:
        rows.append("mai are: " + ", ".join(x for x in (
            rh["transitions"] and "tranziții " + "/".join(rh["transitions"]),
            rh["overlays"] and "overlay " + "/".join(rh["overlays"]), rh["broll"] and f"{rh['broll']} B-roll") if x))
    rows.append("scheletul (unde cade fiecare element, ca parte din durată; conținutul îl pui tu, din clipul nou):")
    for b in r["beats"]:
        extra = ", ".join(f"{k}={v}" for k, v in b["params"].items())
        rows.append(f"  {b['pct']:>4.0%} ({b['at']:g}s, ține {b['dur']:g}s) {b['block']}"
                    + (" în spate" if b["behind"] else "") + (" pe tot ecranul" if b["full"] else "")
                    + (f" [{extra}]" if extra else "") + (f" + sfx {'/'.join(b['sfx'])}" if b["sfx"] else ""))
    return "\n".join(rows)
