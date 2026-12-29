"""Link: ce faci în proiectul deschis se face și în celelalte bifate, pe elementul de pe același loc.

Primul clip rămâne primul, ultimul rămâne ultimul (se numără de la capătul mai apropiat), iar un moment din montaj
înseamnă același loc din același clip. Ce ține de un fișier anume (un clip nou pe timeline) nu se poate copia."""
from __future__ import annotations

import copy

OPS = {"trim", "delete", "delete_many", "patch", "param", "section", "dynamic_zoom", "fields", "effect_add", "transition", "crossfade", "title_add", "title_move",
       "trim_to", "fade_to", "duration", "roll", "slip", "split", "sfx_put", "sfx_change", "track", "music", "voice", "settings", "delete_range", "set_nodes",
       "enable", "swap", "move", "join", "marker", "remove_attributes"}
LISTS = {"clip": "clips", "broll": "broll", "title": "texts", "sfx": "sfx", "audio": "audio", "marker": "markers"}


def can(what: str, kw: dict) -> bool:
    return what in OPS and not (what == "param" and kw.get("fn") not in ("put", "key", "reset"))


def twin(src, dst, kind: str, i: str) -> str | None:
    """Elementul din `dst` aflat pe același loc ca `i` din `src`."""
    a, b = getattr(src, LISTS.get(kind, ""), []), getattr(dst, LISTS.get(kind, ""), [])
    k = next((k for k, x in enumerate(a) if x.id == i), None)
    if k is None:
        return None
    if kind == "title":                                   # titlurile se recunosc întâi după text
        same = [x.id for x in b if (x.name, x.text) == (a[k].name, a[k].text)]
        if len(same) == 1:
            return same[0]
    j = k if k < len(a) - 1 or k == 0 else len(b) - 1
    if k and k >= len(a) / 2:
        j = len(b) - (len(a) - k)
    return b[j].id if 0 <= j < len(b) else None


def when(src, dst, t: float) -> float:
    """Același moment în celălalt montaj: același clip, la fel de departe de capătul lui mai apropiat."""
    for c, s in zip(src.clips, src.starts()):
        if s <= t < s + c.duration or c is src.clips[-1]:
            i = twin(src, dst, "clip", c.id)
            if i is None:
                break
            d, z = next((d, z) for d, z in zip(dst.clips, dst.starts()) if d.id == i)
            o = t - s
            o = o if o <= c.duration / 2 else d.duration - (c.duration - o)
            return z + min(max(o, 0.0), d.duration)
    return min(t, dst.duration)


class Missing(ValueError):
    pass


def translate(src, dst, what: str, kw: dict) -> dict:
    """Argumentele operației, pentru celălalt montaj. Missing dacă nu are elementul corespunzător."""
    def one(kind, i):
        j = twin(src, dst, kind, i)
        if j is None:
            raise Missing(f"nu are {kind} pe locul ăsta")
        return j

    out = copy.deepcopy(kw)
    kind = kw.get("kind") if kw.get("kind") in LISTS else {"title_move": "title", "sfx_change": "sfx", "marker": "marker"}.get(what, "clip")
    if "cid" in out:
        out["cid"] = one("clip", out["cid"])
    if out.get("i") is not None and what != "sfx_put":
        out["i"] = one(kind, out["i"])
    if "items" in out:
        out["items"] = [(k, j) for k, i in out["items"] if (j := twin(src, dst, k, i))]
        if not out["items"]:
            raise Missing("nu are elementele alese")
    if "graphs" in out:
        rows = {}
        for i, g in out["graphs"].items():
            for n in (g or {}).get("nodes", []):          # keyframe-urile țin de filmarea lor
                n.pop("anim", None)
            rows[one("clip", i)] = g
        out["graphs"] = rows
    for k in ("t", "at", "start", "a", "b"):
        if isinstance(out.get(k), (int, float)):
            out[k] = round(when(src, dst, out[k]), 4)
    if what == "move":
        out["to"] = out["to"] if out["to"] < len(src.clips) / 2 else len(dst.clips) - (len(src.clips) - out["to"])
    return out
