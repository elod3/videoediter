"""Reclamele din video-ul sursă: sponsorizări, autopromovare (curs, bootcamp, aplicația lui), „abonează-te”.

Un clipper le scoate înainte să caute momente bune: un short tăiat dintr-un pitch e o reclamă la produsul
altcuiva, iar `highlights.find` le notează sus (au cifre, „the best”, energie). Fără LLM și fără model:
- frazele primesc puncte după semnale (link în descriere, cod, %, bilet, www/.com; abonare; „I'm hosting”);
- numele produsului se învață din frazele cu semnal puternic și punctează orice altă frază unde apare;
- semnalele apropiate (sub `JOIN` s) fac un bloc; începutul se mută pe deschiderea pitch-ului.
Categoriile sunt cele din SponsorBlock (sponsor / selfpromo / interaction). Vezi
skills/shorts-from-longform/references/promo.md (surse + măsurătoarea pe The Trading Geek, 28 oct 2026).
"""
from __future__ import annotations

import re

from .highlights import _sentences

STRONG = re.compile("|".join([
    # en
    r"\blinks? (is |are )?(in|below|down)\b", r"\bin the description\b", r"\b(use|using) (my |the )?code\b",
    r"\bpromo code\b", r"\b\d+ ?(%|percent) off\b", r"\bsponsor(ed|ing)?\b", r"\bgrab (a|your) (ticket|spot|seat|copy)\b",
    r"\bsign up\b", r"\benroll\b", r"\bwait ?list\b", r"\bdiscount(ed)?\b", r"\bfree trial\b", r"\bwww\b",
    r"\.\s?com\b", r"\bcheck out\b", r"\bpartnered with\b", r"\bbrought to you by\b", r"\blimited (time|spots)\b",
    # ro
    r"\blinkul (e |este )?(în|in) (descriere|bio)\b", r"\b(în|in) descriere\b", r"\bcod(ul)? de reducere\b",
    r"\bsponsoriza", r"\bînscrie-te\b", r"\binscrie-te\b", r"\breducere de\b", r"\bpartener(ul)? (acestui|video)",
    # hu
    r"\bleírásban\b", r"\bkuponkód", r"\bszponzor", r"\bkedvezmény",
]), re.I)
INTERACTION = re.compile("|".join([
    r"\bsubscribe\b", r"\bhit the bell\b", r"\blike (and|this video)\b", r"\bcomment below\b", r"\bfollow me\b",
    r"\babonează-te\b", r"\baboneaza-te\b", r"\blasă un comentariu\b", r"\bdă like\b",
    r"\biratkozz fel\b", r"\bkövess\b",
]), re.I)
MEDIUM = re.compile("|".join([
    r"\bi'?m hosting\b", r"\bwe (built|created|made|launched)\b", r"\bbootcamp\b", r"\bsummit\b", r"\bmasterclass\b",
    r"\bmy (course|app|program|community|newsletter)\b", r"\bour (course|app|platform|program|community)\b",
    r"\bticket\b", r"\bmentorship\b",
    r"\bcursul meu\b", r"\baplicația noastră\b", r"\bam construit\b", r"\bcomunitatea mea\b",
]), re.I)
# unde începe de obicei un pitch (fraza de dinainte de primul semnal)
OPENER = re.compile(r"\b(if you('re| are)? (want|serious)|listen up|that('s| is) (exactly )?why|this video is|"
                    r"before we (start|continue|get)|quick(ly)? (break|word)|speaking of|dacă vrei|înainte să)\b", re.I)
_BRANDLIKE = re.compile(r"^[A-Z][A-Za-z0-9]+[A-Z]?[A-Za-z0-9]*$")
_COMMON = {"I", "I'm", "If", "And", "So", "The", "This", "That", "We", "You", "Click", "Check", "Go", "Not", "Whether",
           "Because", "Well", "Now", "Use", "On", "In", "It", "My", "Our"}

JOIN = 45.0       # două semnale la mai puțin de atât sunt același pitch (pitch-urile măsurate: 40-65 s)
SEED = 2.0        # scorul minim al unei fraze ca să pornească un bloc


def _brands(cue_texts: list[str], all_texts: list[str]) -> set[str]:
    """Numele produsului: nume proprii din frazele cu semnal, prezente în cel puțin 2 dintre ele (sau după www),
    dar nu subiectul video-ului (un clip de trading spune „Market” peste tot: acela nu e un brand)."""
    seen: dict[str, int] = {}
    out: set[str] = set()
    for t in cue_texts:
        names = set()
        for k, tok in enumerate(re.findall(r"[A-Za-z0-9][\w'.-]*", t)):
            tok = tok.strip(".'")
            if k and tok not in _COMMON and _BRANDLIKE.match(tok) and len(tok) > 2:
                names.add(tok.lower())
        for x in names:
            seen[x] = seen.get(x, 0) + 1
        out |= {m.lower() for m in re.findall(r"www\s?\.\s?([a-z0-9-]+)", t, re.I)}
    out |= {x for x, c in seen.items() if c >= 2}
    low = [t.lower() for t in all_texts]
    return {x for x in out if sum(bool(re.search(rf"\b{re.escape(x)}\b", t)) for t in low) <= max(3, 0.08 * len(low))}


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _close(a: str, b: str) -> bool:
    """Același nume scris altfel de Whisper („AdFlow” / „edge flow” / „EdgeFlo”): Levenshtein ≤ 2, sau scheletul
    de consoane la distanța 1 (Whisper strică de obicei vocalele și prima silabă: „dgflw” ~ „dflw”). Minim 4
    consoane, ca „flow” sau „market” singure să nu se potrivească."""
    if a == b:
        return True
    if min(len(a), len(b)) >= 5 and abs(len(a) - len(b)) <= 2 and _lev(a, b) <= 2:
        return True
    ca, cb = re.sub(r"[aeiouy0-9]", "", a), re.sub(r"[aeiouy0-9]", "", b)
    return min(len(ca), len(cb)) >= 4 and _lev(ca, cb) <= 1


def mentions(words, blocks: list[dict], brands: set[str]) -> list[dict]:
    """Produsul pomenit în afara reclamelor (plasare de produs strecurată în conținut): [{start, end, w0, w1, said}].
    Caută și două cuvinte lipite („edge flow” ≈ „adflow”)."""
    out: list[dict] = []
    norm = [re.sub(r"[^a-z0-9]", "", w.text.lower()) for w in words]
    for k, w in enumerate(words):
        if any(b["start"] - 0.5 <= w.start <= b["end"] + 0.5 for b in blocks):
            continue
        for span in (1, 2):
            said = "".join(norm[k:k + span])
            if span == 2 and (k + 1 >= len(words) or words[k + 1].start - w.end > 0.4):
                continue
            if said and any(_close(said, x) for x in brands):
                end = words[k + span - 1]
                if not out or w.start - out[-1]["end"] > 1.0:
                    out.append({"start": round(w.start, 2), "end": round(end.end, 2), "w0": w.i, "w1": end.i,
                                "said": " ".join(x.text for x in words[k:k + span])})
                break
    return out


def find(words, sponsorblock: list[dict] | None = None) -> list[dict]:
    """Blocurile de reclamă, în timp sursă: [{start, end, w0, w1, kind, cues}] (kind: sponsor / selfpromo /
    interaction / sponsorblock). `sponsorblock`: segmentele din SponsorBlock, dacă există (au prioritate)."""
    return analyze(words, sponsorblock)[0]


def analyze(words, sponsorblock: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """(blocurile de reclamă, mențiunile produsului în afara lor); vezi `find` și `mentions`."""
    blocks: list[dict] = []
    brands: set[str] = set()
    if words:
        sents = _sentences(words)
        texts = [" ".join(w.text for w in words[a:b + 1]) for a, b in sents]
        brands = _brands([t for t in texts if STRONG.search(t) or MEDIUM.search(t)], texts)
        rows = []
        for (a, b), t in zip(sents, texts):
            cues = [m.group(0).strip().lower() for m in STRONG.finditer(t)]
            inter = [m.group(0).strip().lower() for m in INTERACTION.finditer(t)]
            med = [m.group(0).strip().lower() for m in MEDIUM.finditer(t)]
            low = t.lower().replace(" .", ".")
            br = sorted(x for x in brands if re.search(rf"\b{re.escape(x)}\b", low))
            score = 3.0 * bool(cues) + 2.0 * bool(inter) + 1.0 * len(set(med)) + 1.5 * bool(br)
            rows.append({"a": a, "b": b, "t": t, "score": score, "cues": cues + inter + med + br,
                         "kind": "interaction" if inter and not cues and not med else
                                 "sponsor" if any("sponsor" in c or "partner" in c or "brought" in c for c in cues)
                                 else "selfpromo"})
        seeds = [k for k, r in enumerate(rows) if r["score"] >= SEED]
        groups: list[list[int]] = []
        for k in seeds:
            if groups and words[rows[k]["a"]].start - words[rows[groups[-1][-1]]["b"]].end <= JOIN:
                groups[-1].append(k)
            else:
                groups.append([k])
        for g in groups:
            first, last = g[0], g[-1]
            a = rows[first]["a"]
            # deschiderea pitch-ului: în fraza de start sau în cea de dinainte (max ~20 s înapoi)
            for k in (first, first - 1):
                if k < 0:
                    continue
                m = OPENER.search(rows[k]["t"])
                if m and words[rows[first]["a"]].start - words[rows[k]["a"]].start < 20:
                    pre = len(re.findall(r"\S+", rows[k]["t"][:m.start()]))
                    a = rows[k]["a"] + pre
                    break
            b = rows[last]["b"]
            cues = []
            for k in range(first, last + 1):
                cues += [c for c in rows[k]["cues"] if c not in cues]
            kinds = {rows[k]["kind"] for k in g}
            kind = "sponsor" if "sponsor" in kinds else "selfpromo" if "selfpromo" in kinds else "interaction"
            # un singur „subscribe” la final nu e un bloc de sărit în highlights, dar îl raportăm
            blocks.append({"start": round(words[a].start, 2), "end": round(words[b].end, 2), "w0": words[a].i,
                           "w1": words[b].i, "kind": kind, "cues": cues[:8]})
    for s in sponsorblock or []:
        seg = s.get("segment") or [0, 0]
        if seg[1] - seg[0] < 1:
            continue
        inside = [w for w in words if seg[0] - 0.3 <= w.start < seg[1]] if words else []
        blocks.append({"start": round(seg[0], 2), "end": round(seg[1], 2),
                       "w0": inside[0].i if inside else None, "w1": inside[-1].i if inside else None,
                       "kind": f"sponsorblock:{s.get('category', '?')}", "cues": ["SponsorBlock"]})
    blocks = _merge(blocks)
    return blocks, mentions(words, blocks, brands) if words and brands else []


def _merge(blocks: list[dict]) -> list[dict]:
    blocks = sorted(blocks, key=lambda x: x["start"])
    out: list[dict] = []
    for b in blocks:
        if out and b["start"] <= out[-1]["end"] + 1.0:
            o = out[-1]
            if b["end"] > o["end"]:
                o["end"], o["w1"] = b["end"], b["w1"] if b["w1"] is not None else o["w1"]
            o["cues"] = o["cues"] + [c for c in b["cues"] if c not in o["cues"]]
            if b["kind"].startswith("sponsorblock") or o["kind"] == "interaction":
                o["kind"] = b["kind"] if o["kind"] == "interaction" else o["kind"]
        else:
            out.append(dict(b))
    return out


def overlap(start: float, end: float, blocks: list[dict]) -> float:
    """Ce parte din [start, end) cade într-o reclamă (0..1)."""
    if end <= start:
        return 0.0
    hit = sum(max(0.0, min(end, b["end"]) - max(start, b["start"])) for b in blocks)
    return min(1.0, hit / (end - start))


def youtube_id(path: str) -> str | None:
    """Id-ul YouTube al unui fișier descărcat cu yt-dlp: din `<id>.info.json` alături sau din nume ([id] sau id.ext)."""
    import json
    from pathlib import Path

    p = Path(path)
    info = p.with_suffix(".info.json")
    if info.exists():
        try:
            d = json.loads(info.read_text())
            if str(d.get("extractor_key", "")).lower() == "youtube" and re.fullmatch(r"[\w-]{11}", d.get("id", "")):
                return d["id"]
        except (OSError, ValueError):
            pass
    m = re.search(r"\[([\w-]{11})\]", p.stem) or re.fullmatch(r"([\w-]{11})", p.stem)
    return m.group(1) if m else None


def sponsorblock(video_id: str, timeout: float = 6.0) -> list[dict]:
    """Segmentele SponsorBlock (sponsor, selfpromo, interaction) prin prefixul de hash (API-ul nu află id-ul
    exact). Baza lor e CC BY-NC-SA 4.0: o folosim doar dacă VEDIT_SPONSORBLOCK=1. Rețea căzută = listă goală."""
    import hashlib
    import json
    import urllib.parse
    import urllib.request

    h = hashlib.sha256(video_id.encode()).hexdigest()[:4]
    q = urllib.parse.urlencode({"service": "YouTube",
                                "categories": json.dumps(["sponsor", "selfpromo", "interaction"]),
                                "actionTypes": json.dumps(["skip", "mute"])})
    try:
        with urllib.request.urlopen(f"https://sponsor.ajay.app/api/skipSegments/{h}?{q}", timeout=timeout) as r:
            data = json.loads(r.read(2_000_000))
    except Exception:
        return []
    for v in data if isinstance(data, list) else []:
        if v.get("videoID") == video_id:
            return [{"segment": [float(x) for x in s.get("segment", [0, 0])[:2]], "category": str(s.get("category"))}
                    for s in v.get("segments", []) if isinstance(s, dict)]
    return []
