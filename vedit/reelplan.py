"""Planul unui reel din transcript: cuvintele-lovitură și scenele (skill reels-pro, §0), ca agentul să pornească de
la un schelet bun și doar să decidă. Determinist, fără LLM: scor pe cuvânt (cifre, cuvinte cu sens, pauza de după,
hook-ul), lovituri la cel puțin ~2 s una de alta, blocul potrivit pentru fiecare."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

STOP = set("""
și sau dar că ca cu de din la în pe pentru prin fără spre după până ce care cine cum când unde nu da mai foarte
un o unui unei niște al ale ai a lui lor le îi îl mă te se ne vă eu tu el ea noi voi ei ele ăsta asta ăla aia acest
această acel acea este e sunt era fost fi am ai are avem aveți au vom va vor să ar aș îmi îți își ți mi
the a an and or but if then so of to in on at for with from by as is are was were be been it its this that these
those you your we our they their he she his her i me my do does did not no yes just very really can will would
tine mine sine noi voi ei apoi acum aici atunci doar chiar deja încă mult puțin tot toate toți fiecare nimic ceva
cineva altceva complet foarte prea atât cât cum așa then now here there only even already still much all every
""".split())
# mărci de discurs: vorbitorul face pauză după ele („in my opinion,”, „I always say,”), dar nu sunt ideea frazei
FILLER = set("""
say said says opinion think know mean guess basically actually literally honestly right okay ok like well anyway
course sure obviously probably maybe kind sort thing things stuff guys listen look see life way lot
zic zis părerea cred știi adică practic deci gen bine păi oricum sigur poate fel chestie chestii lucru lucruri
""".split())
NUM = re.compile(r"\d")
UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "unu": 1, "doi": 2, "două": 2, "trei": 3, "patru": 4,
         "cinci": 5, "zece": 10, "douăzeci": 20, "treizeci": 30, "patruzeci": 40, "cincizeci": 50}
SCALE = {"hundred": 100, "sute": 100, "sută": 100, "thousand": 1000, "mii": 1000, "mie": 1000, "k": 1000,
         "million": 10 ** 6, "millions": 10 ** 6, "milion": 10 ** 6, "milioane": 10 ** 6, "billion": 10 ** 9,
         "miliard": 10 ** 9, "miliarde": 10 ** 9}
MONEY = {"dollars": "$", "dollar": "$", "bucks": "$", "lei": " lei", "euro": " €", "euros": " €", "eur": " €"}


def _numberish(w: str) -> bool:
    c = w.lower().strip(".,!?")
    return bool(NUM.search(c)) or c in UNITS or c in SCALE


def amount(words: list, i: int) -> tuple[float, str, str, str] | None:
    """Suma rostită în jurul cuvântului i („your first hundred thousand dollars”, „$10 ,000”, „40 de mii de lei”):
    (valoare, prefix, sufix, eticheta de după). None dacă nu e o sumă / cifră."""
    lo = i
    while lo > 0 and _numberish(words[lo - 1][0]):
        lo -= 1
    hi = i

    def joins(k: int) -> bool:  # „40 de mii”: „de” leagă cifra de ordinul ei
        return (_clean(words[k][0]) == "de" and k + 1 < len(words)
                and words[k + 1][0].lower().strip(".,!?") in SCALE)

    while hi + 1 < len(words) and (_numberish(words[hi + 1][0]) or words[hi + 1][0].strip().startswith(",")
                                   or joins(hi + 1)):
        hi += 1
    toks = [words[k][0].strip() for k in range(lo, hi + 1)]
    if not any(_numberish(t) for t in toks):
        return None
    total, cur, money = 0, 0, ""
    for t in toks:
        c = t.lower().strip(".!?")
        if c.startswith("$"):
            money = "$"
        digits = re.sub(r"[^\d.]", "", c.replace(",", ""))
        if c.startswith(",") and digits:            # „$10” „,000” (whisper taie cifrele)
            cur = cur * 10 ** len(digits) + int(digits)
        elif digits:
            cur += float(digits) if "." in digits else int(digits)
        elif c in UNITS:
            cur += UNITS[c]
        elif c in SCALE:
            if SCALE[c] == 100:
                cur = (cur or 1) * 100
            else:
                total += (cur or 1) * SCALE[c]
                cur = 0
    value = total + cur
    # eticheta: cuvintele de după, doar din aceeași propoziție (nu sare peste „.”, „,” sau „?”)
    after = []
    if words[hi][0].rstrip()[-1:] not in ".,!?":
        for w in words[hi + 1:hi + 5]:
            after.append(w[0])
            if w[0].rstrip()[-1:] in ".,!?":
                break
    if len(after) > 1 and _clean(after[0]) == "de" and _clean(after[1]) in MONEY:
        after = after[1:]
    if after and _clean(after[0]) in MONEY:
        money = money or MONEY[_clean(after[0])]
        after = after[1:] if after[0].rstrip()[-1:] not in ".,!?" else []
    if after and _clean(after[0]) in ("de",):
        after = after[1:]
    if not value:
        return None
    label = " ".join(a.strip(".,!?") for a in after[:2] if _clean(a) not in STOP)
    prefix = money if money == "$" else ""
    suffix = money if money and money != "$" else ""
    return value, prefix, suffix, label
TIME_UNITS = {"zile", "zi", "days", "day", "săptămâni", "weeks", "luni", "months", "ani", "years", "ore", "hours"}


@dataclass
class Hit:
    t: float            # timp de montaj (începutul cuvântului)
    end: float
    word: str
    before: list[str]   # 2-4 cuvinte dinainte (rândul mic)
    after: list[str]
    phrase: list[tuple[str, float]]  # fraza scurtă în jurul lui (cuvânt, timp de montaj)
    score: float


def _clean(w: str) -> str:
    return re.sub(r"[^\w%]", "", w.lower())


def words_on_timeline(tl, transcripts: dict) -> list[tuple[str, float, float, str]]:
    """(text, start, end, id) pentru cuvintele care se aud în montaj, în timp de montaj."""
    out = []
    for c, s in zip(tl.clips, tl.starts()):
        tr = transcripts.get(c.asset)
        if tr is None:
            continue
        for w in tr.words:
            if c.src_in <= w.start < c.src_out - 0.05:
                a = c.tl_at(s, w.start)
                b = c.tl_at(s, min(w.end, c.src_out))
                out.append((w.text.strip(), round(a, 3), round(b, 3), f"{c.asset}:w{w.i}"))
    return sorted(out, key=lambda x: x[1])


def pick(words: list[tuple[str, float, float, str]], duration: float, max_hits: int = 6,
         min_gap: float = 2.0) -> list[Hit]:
    """Cuvintele-lovitură. Ponderile vin din ce pun editorii lui Iman pe ecran (OCR pe 6 clipuri, 84 de ferestre,
    oct. 2026, skill reels-pro): un cuvânt urmat de o pauză ajunge pe ecran de 2x mai des (28% vs 14%); lungimea
    cuvântului aproape nu contează; ce intră sunt fraze nominale („upfront capital”), enumerări („no resources, no
    money”) și cuvântul temei. Scorul ăsta nimerește cuvântul lor în 33% din ferestre, cel vechi (după lungime) în 25%."""
    from collections import Counter

    counts = Counter(_clean(w[0]) for w in words)
    content = [bool(_clean(w[0])) and _clean(w[0]) not in STOP for w in words]
    scored = []
    for i, (txt, a, b, _id) in enumerate(words):
        cw = _clean(txt)
        if not content[i] or cw in FILLER:
            continue
        sc = 0.0
        if NUM.search(cw) or cw in SCALE:
            sc += 5.0                                      # cifrele (și „million”, „mii”) sunt dovezi: aproape mereu lovitură
        sc += min(len(cw), 9) / 6                          # lungimea: puțin (măsurat, nu prezice)
        nxt = words[i + 1][1] if i + 1 < len(words) else duration
        pause = nxt - b
        sc += 2.0 * (pause > 0.25) + 1.0 * (pause > 0.5)   # pauza de după: vorbitorul apasă pe cuvânt / își încheie ideea
        if txt.rstrip()[-1:] in ".!?,":
            sc += 0.6
        if (i and content[i - 1]) or (i + 1 < len(words) and content[i + 1]):
            sc += 0.8                                      # într-o frază nominală („negative momentum”)
        if i and _clean(words[i - 1][0]) in ("no", "not", "never", "nu", "fără", "niciodată"):
            sc += 1.0                                      # enumerare / negație apăsată
        sc += 0.4 * min(counts[cw], 6) / 3                 # cuvântul temei, repetat
        if a < 2.5:
            sc += 1.5                                      # hook-ul
        if cw.isupper() or txt[:1].isupper() and i and words[i - 1][0][-1:] not in ".!?":
            sc += 0.4                                      # nume propriu în mijlocul frazei
        if counts[cw] >= 2 and i and content[i - 1] and _clean(words[i - 1][0]) not in FILLER:
            i -= 1                                         # „stoner friends”, „gamer friends”: lovitura e pe ce diferă
        scored.append((sc, i))
    score: dict[int, float] = {}
    for sc, i in scored:
        score[i] = max(sc, score.get(i, sc))
    chosen: list[int] = []
    hook = [(sc, i) for sc, i in scored if words[i][1] < 2.5]
    if hook:  # editorul pune mereu ceva în primele secunde: aici se pierd cei mai mulți oameni
        chosen.append(max(hook)[1])
    for sc, i in sorted(scored, reverse=True):
        if _clean(words[i][0]) in {_clean(words[j][0]) for j in chosen}:
            # același cuvânt a doua oară („stoner friends”, „gamer friends”): lovitura e pe ce diferă, determinantul
            if i and content[i - 1] and _clean(words[i - 1][0]) not in FILLER:
                i = i - 1
            else:
                continue
            score[i] = sc
        a = words[i][1]
        if i not in chosen and all(abs(a - words[j][1]) >= min_gap for j in chosen):
            chosen.append(i)
        if len(chosen) >= max_hits:
            break
    hits = []
    for i in sorted(chosen):
        txt, a, b, _ = words[i]
        before = []
        for w in reversed(words[max(0, i - 4):i]):  # rândul mic: doar din aceeași frază
            if a - w[1] > 2.0 or w[0].rstrip()[-1:] in ".!?":
                break
            before.insert(0, w[0])
        after = [w[0] for w in words[i + 1:i + 3] if w[1] - b < 1.0]
        lo = max(0, i - 3)
        phrase = [(w[0], w[1]) for w in words[lo:i + 3] if abs(w[1] - a) < 1.8]
        hits.append(Hit(a, b, txt, before, after, phrase, round(score[i], 2)))
    return hits


def compact(value: float, prefix: str = "", suffix: str = "") -> str:
    """12500 → 12.5K, 1000000 → 1M (cuvântul uriaș al unei sume)."""
    for d, u in ((10 ** 9, "B"), (10 ** 6, "M"), (10 ** 3, "K")):
        if value >= d:
            n = value / d
            num = f"{n:.1f}".rstrip("0").rstrip(".") if n % 1 else str(int(n))
            return f"{prefix}{num}{u}{suffix}"
    return f"{prefix}{value:g}{suffix}"


def scene(h: Hit, k: int, next_t: float, clip_start: float = 0.0, words: list | None = None,
          idx: int | None = None, stats_before: int = 0) -> dict | None:
    """Blocul propus pentru o lovitură (motion_add), în interiorul clipului lui: un bloc din spatele persoanei care
    trece peste tăietură se vede lipit de cadrul vechi. Lângă o tăietură, blocul începe mai devreme; dacă nu încape
    nici așa (clip prea scurt), lovitura se sare (None)."""
    w = re.sub(r"[^\w%ăâîșțĂÂÎȘȚ-]", "", h.word)
    limit = next_t - 0.2
    start = max(h.t - 0.15, clip_start, 0.0)
    if limit - start < 1.2:
        start = max(clip_start, limit - 1.2)
    if limit - start < 1.0 or start > h.t:
        return None
    start = round(start, 2)
    end = round(min(max(h.t + 1.4, start + 1.2), limit), 2)
    nxt = _clean(h.after[0]) if h.after else ""
    got = amount(words, idx) if words is not None and idx is not None else None
    if got and (got[1] or got[2] or got[0] >= 100) and not (nxt in TIME_UNITS and got[0] < 100):
        value, prefix, suffix, label = got
        if stats_before >= 2:   # a treia cifră animată la rând e monotonă: suma devine cuvântul uriaș
            return {"block": "stack_title", "start": start, "end": end, "behind": True,
                    "params": {k2: v for k2, v in {"word": compact(value, prefix, suffix), "top": label,
                                                   "reveal": "blur"}.items() if v}}
        return {"block": "stat", "start": start, "end": round(min(max(end, start + 2.0), limit), 2),
                "params": {k2: v for k2, v in {"value": value, "prefix": prefix, "suffix": suffix,
                                               "label": label}.items() if v not in ("", None)}, "behind": False}
    if NUM.search(w) and nxt in TIME_UNITS:
        n = int(re.sub(r"\D", "", w) or 1)
        return {"block": "day_counter", "start": start, "end": round(max(end, start + 1.5), 2),
                "params": {"from": 1, "to": min(n, 99), "label": h.after[0]}, "behind": False}
    end = round(end, 2)
    if k % 3 == 1 and 3 <= len(h.phrase) <= 6:
        t0 = h.phrase[0][1]
        stop = min(max(end, t0 + 1.6), next_t - 0.2)
        # doar cuvintele rostite cât ține blocul (blocul se oprește la lovitura / tăietura următoare)
        phrase = [p for p in h.phrase if p[1] - t0 + 0.05 < stop - (t0 - 0.05) - 0.3]
        if len(phrase) >= 3:
            return {"block": "orbit_words", "start": round(t0 - 0.05, 2), "end": round(stop, 2),
                    "params": {"text": " ".join(p[0] for p in phrase),
                               "times": [round(p[1] - t0 + 0.05, 2) for p in phrase],
                               "emphasis": [_clean(h.word)], "layout": "arc"}, "behind": True}
    top = " ".join(h.before[-4:])[:40]
    return {"block": "stack_title", "start": start, "end": end,
            "params": {k2: v for k2, v in {"top": top, "word": w.upper() if len(w) <= 6 else w.capitalize(),
                                           "reveal": "pixel" if k == 0 else "blur"}.items() if v},
            "behind": True}


def plan(tl, transcripts: dict, max_hits: int = 6) -> str:
    words = words_on_timeline(tl, transcripts)
    if not words:
        return "nu am transcript pentru clipurile din montaj: rulează transcript_get pe asset-uri"
    reel = tl.height > tl.width
    hits = pick(words, tl.duration, max_hits=max_hits, min_gap=2.0 if reel else 6.0)
    starts = tl.starts()
    lines = [f"plan de reel: {len(hits)} lovituri în {tl.duration:.1f} s (o scenă la ~{tl.duration / max(len(hits), 1):.1f} s)"]
    index = {w[1]: i for i, w in enumerate(words)}
    blocks: list[str] = []
    for k, h in enumerate(hits):
        nxt = hits[k + 1].t if k + 1 < len(hits) else tl.duration
        # nu trece blocul din spate peste o tăietură: rămâne în clipul în care se rostește cuvântul
        cut = next((s for s in starts[1:] if h.t < s < nxt), None)
        clip_start = max([s for s in starts if s <= h.t] or [0.0])
        run = 0
        for prev in reversed(blocks):
            if prev != "stat":
                break
            run += 1
        sc = scene(h, k, min(nxt, cut) if cut else nxt, clip_start, words, index.get(h.t), run)
        if sc is None:
            lines.append(f"{h.t:6.2f}s  „{h.word}”  → sărit: clipul e prea scurt pentru un bloc (pune un punch-in)")
            continue
        blocks.append(sc["block"])
        dur = sc["end"] - sc["start"]
        lines.append(f"{h.t:6.2f}s  „{h.word}”  → {sc['block']} ({dur:.1f} s){'  [în spate]' if sc['behind'] else ''}")
        lines.append("        motion_add(" + json.dumps({k2: v for k2, v in sc.items()}, ensure_ascii=False) + ")")
    lines.append("Verifică fiecare cu motion_preview; schimbă ce nu e ideea frazei. Apoi sfx_auto și reel_check.")
    return "\n".join(lines)
