"""Catalogul Sonniss GDC: ~7500 de sunete de studio (2015-2026, 78 de arhive, ~257 GB), din care se ia doar ce trebuie.

    vedit-sfx search "paper page turn"        # caută în catalog (și în biblioteca locală)
    vedit-sfx get <id> [--kind paper]          # descarcă doar fișierul ăla (HTTP Range), îl taie pe lovituri, îl pune în bibliotecă
    vedit-sfx pack [--per-kind 12]             # pachetul de editor: cele mai bune fișiere pentru fiecare tip
    vedit-sfx catalog                          # (pentru mentenanță) recitește cuprinsul arhivelor de la Sonniss

În repo stă doar cuprinsul (`sonniss_catalog.json.gz`: căi, mărimi), nu sunetele: licența Sonniss interzice
redistribuirea, așa că fiecare instalare își descarcă singură fișierele de la Sonniss. Integritatea o verifică
zipfile prin CRC-32-ul din arhivă. Licența: royalty-free, comercial, fără atribuire, doar pentru producție media;
interzis la antrenarea de modele AI (indexarea cu un model gata antrenat nu e antrenare).

Bundle-urile GDC sunt mostre din sute de biblioteci profesionale (câteva fișiere din fiecare), deci catalogul e lat,
nu adânc. Un fișier ține deseori mai multe lovituri la rând („x5”, „Sequence”): `split_hits` le desparte, fiecare
devine o variantă. Paturile (ambianță, room tone, drone) se iau ca o bucată de ~25 s, fără restul fișierului.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

CATALOG = Path(__file__).with_name("sonniss_catalog.json.gz")
LICENSE = ("Sonniss GDC Game Audio Bundle: royalty-free, comercial, fără atribuire; nu se redistribuie fișierele, "
           "nu se antrenează AI pe ele")
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 "
                         "Safari/537.36", "Referer": "https://gdc.sonniss.com/"}
BYTES_PER_S = 288_000      # wav 48 kHz / 24 bit / stereo: durata estimată din mărime, înainte de descărcare
BED_SECONDS = 25.0         # cât se ia dintr-un pat (ambianță, room tone, drone, mulțime)
BEDS = {"ambience", "room_tone", "drone", "crowd"}

# (tip, cuvinte dintre care măcar unul apare în cale, cuvinte care exclud). Primul care se potrivește câștigă;
# de-asta tipurile înguste (tape_stop, braam) stau înaintea celor largi (impact, whoosh, ambience).
RULES: list[tuple[str, list[str], list[str]]] = [
    ("tape_stop", ["tape stop", "tapestop", "power down", "powerdown", "tape slow"], []),
    ("scratch", ["record scratch", "vinyl scratch", "dj scratch", "turntable"], []),
    ("braam", ["braam", "dsgnbram", "horn hit", "brass hit", "brams"], []),
    ("riser", ["riser", "dsgnrise", "uplifter", "rising", "upsweep", "sweep up", "riser "], ["sunrise"]),
    ("buildup", ["build up", "buildup", "tension build", "crescendo"], []),
    ("reverse", ["reverse", "reversed", "suck back", "trailer reverses"], ["reverb", " t1 ", " t3 ", "drive"]),
    ("bass_drop", ["sub drop", "subdrop", "bass drop", "sub boom", "dsgnbass", "low boom", "dsgnboom",
                   "trailer boom", "downer"], []),
    ("transition", ["transition", "stinger", "dsgnstngr"], ["ambience"]),
    ("whoosh", ["whoosh", "whsh", "swoosh", "woosh", "fly by", "flyby", "whooshes"], []),
    ("swipe", ["swipe", "swish", "swsh", "flick"], ["golf"]),
    ("impact", ["impact", "cinematic hit", "trailer hit", "epic hit", "slam", "dsgnimpt", "hits "], ["bullet"]),
    ("thud", ["thud", "thump", "body fall", "bodyfall"], []),
    ("punch", ["punch", "fist", "body hit"], ["paper", "hole", "card"]),
    ("glitch", ["glitch", "stutter", "data corrupt", "bitcrush", "malfunction", "digital noise", "defect"], []),
    ("error", ["error", "denied", "wrong", "fail", "negative"], []),
    ("cash", ["cash register", "coin", "money", "cashier", "banknote", "bank note", "scratch card"], []),
    ("typing", ["typing", "keyboard", "typewriter", "comtype", "keystroke"], ["piano", "synth", "midi"]),
    ("camera", ["shutter", "camera click", "polaroid", "camera"], ["flashlight", "camera move"]),
    ("ding", ["ding", "chime", "success", "notification", "uialert", "positive", "ping", "bell"],
     ["church", "door", "bicycle", "boxing", "police"]),
    ("click", ["click", "uiclick", "button", "toggle", "select", "tap ", "uimisc", "uidata"],
     ["clock", "lighter", "gun", "tongue", "pen "]),
    ("pop", ["pop", "bubble", "pluck", "blip"], ["popcorn", "bottle", "fire"]),
    ("paper", ["paper", "cardboard", "page turn", "book", "envelope", "newspaper"], []),
    ("tick", ["clock", "clocktick", "ticking", "tick tock", "stopwatch", "timer"], []),
    ("heartbeat", ["heartbeat", "heart beat", "heart-beat"], []),
    ("applause", ["applause", "clapping", "ovation", "cheer"], []),
    ("laugh", ["laugh", "giggle", "chuckle"], ["hyena", "evil", "witch"]),
    ("crowd", ["crowd", "walla", "crwd", "audience"], []),
    ("cartoon", ["cartoon", "boing", "blooper", "toon", "slide whistle", "squeak", "kawaii"], []),
    ("shimmer", ["shimmer", "sparkle", "magic", "twinkle", "glitter", "fairy", "magshim"], ["dark magic"]),
    ("room_tone", ["room tone", "roomtone", "quiet room", "ambroom", "office ambience", "modern office"], []),
    ("drone", ["drone", "dsgndron", "tension", "suspense", "dsgnerie", "atmosphere"],
     ["quadcopter", "uav", "drone flying", "geodrone"]),
    ("ambience", ["ambience", "ambiance", "ambient", "atmos", "birdsong", "forest", "rain", "street", "nature",
                  "amburbn", "ambpubl", "ambforst"], []),
]
# ce nu-și are locul în montajul unui client (jocuri, mașini, arme, monștri) sau nu se poate folosi (ambisonic)
AVOID = ["weapon", "gun", "rifle", "pistol", "bullet", "tank", "zombie", "monster", "creature", "dinosaur", "gore",
         "blood", "horror", "sword", "medieval", "military", "artillery", "rally", "wrc", "porsche", "engine",
         "motorcycle", "ambisonic", "police", "dragon", "orc", "goblin", "spell", "explosion", "grenade", "vehcar",
         "vehmoto", "vehfarm", "aerojet", "anml", "crea", "torture", "death", "scream", "haunt", "sinister",
         "witch", "demon", "skill ", "enemy", "rpg", "fantasy"]
# bibliotecile făcute pentru editori / UI / trailer: urcă în clasament
EDITOR = ["user interface", " ui", "interface", "infographic", "transition", "whoosh", "impact", "trailer",
          "cinematic", "cartoon", "paper", "coin", "typewriter", "office", "room tone", "crowd", "walla", "applause",
          "essential", "foley", "glitch", "pop", "click", "motion graphic", "logo"]


@lru_cache(maxsize=1)
def load() -> dict:
    """Catalogul cu `id` (10 hex, stabil: din arhivă + cale), `lib` și `kind` pe fiecare fișier."""
    raw = json.loads(gzip.decompress(CATALOG.read_bytes()))
    for f in raw["files"]:
        f["zip"] = raw["archives"][f["z"]]
        f["id"] = hashlib.sha1(f"{f['zip']}|{f['p']}".encode()).hexdigest()[:10]
        f["lib"] = f["p"].split("/")[0] if "/" in f["p"] else ""
        f["kind"] = classify(f["p"])
        f["est"] = round(f["s"] / BYTES_PER_S, 1)
    return raw


def _norm(s: str) -> str:
    return re.sub(r"[_\-\.,()'/]+", " ", s.lower()) + " "


@lru_cache(maxsize=4096)
def _word(w: str) -> re.Pattern:
    """Cuvântul la începutul unui cuvânt din cale: „ping” nu mai prinde „dropping”, nici „ding” pe „loading”."""
    return re.compile(r"(?<![a-z0-9])" + re.escape(w.strip()))


def _has(low: str, words: list[str]) -> bool:
    return any(_word(w).search(low) for w in words)


def classify(path: str) -> str | None:
    low = " " + _norm(path)
    for kind, inc, exc in RULES:
        if _has(low, inc) and not _has(low, exc):
            return kind
    return None


def avoided(path: str) -> bool:
    return _has(" " + _norm(path), AVOID)


def score(f: dict, kind: str | None = None) -> float:
    """Cât de potrivit e un fișier pentru montaj (și pentru tipul cerut): numele fișierului contează mai mult decât
    numele bibliotecii, bibliotecile de editor/UI/trailer urcă, fișierele uriașe coboară (one-shot-urile scurte
    sunt cele care se folosesc)."""
    k = kind or f["kind"]
    if not k or avoided(f["p"]):
        return -1.0
    name, lib = _norm(f["p"].rsplit("/", 1)[-1]), " " + _norm(f["lib"])
    inc = next((r[1] for r in RULES if r[0] == k), [])
    s = 3.0 * _has(" " + name, inc) + 1.0 * _has(lib, inc)
    s += 2.0 * _has(lib, EDITOR)
    if k in BEDS:
        s += 1.0 if f["est"] >= 15 else 0.0
    else:
        s += 1.0 if f["est"] <= 4 else 0.0 if f["est"] <= 12 else -2.0
    return s


def search(query: str, kind: str | None = None, n: int = 20, include_avoided: bool = False) -> list[dict]:
    """Fișierele din catalog care au toate cuvintele din `query` în cale (bibliotecă + nume), cele mai potrivite
    pentru montaj întâi."""
    words = [w for w in _norm(query).split() if w]
    out = []
    for f in load()["files"]:
        low = _norm(f["p"])
        if words and not all(w in low for w in words):
            continue
        if kind and f["kind"] != kind:
            continue
        if not include_avoided and avoided(f["p"]):
            continue
        out.append((score(f, kind) + 0.5 * sum(low.count(w) for w in words), f))
    out.sort(key=lambda t: (-t[0], t[1]["est"]))
    return [f for _, f in out[:n]]


def by_id(fid: str) -> dict:
    for f in load()["files"]:
        if f["id"] == fid:
            return f
    raise KeyError(f"nu există în catalog: {fid}")


# ---------------- descărcare și pregătire ----------------
def split_hits(x, sr: int = 48000, gap: float = 0.25, thr_db: float = -38.0, max_hits: int = 8):
    """Bucățile despărțite de liniște (cel puțin `gap` s sub `thr_db` față de vârf): un fișier „x5” devine 5 sunete.
    Un singur sunet (sau unul cu coadă lungă) rămâne întreg."""
    import numpy as np

    win = max(1, int(sr * 0.01))
    env = np.sqrt(np.convolve((x ** 2).mean(1), np.ones(win) / win, mode="same"))
    on = env > env.max() * 10 ** (thr_db / 20)
    idx = np.flatnonzero(on)
    if not len(idx):
        return []
    parts, a, last = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - last > gap * sr:
            parts.append((a, last))
            a = i
        last = i
    parts.append((a, last))
    pad = int(0.02 * sr)
    parts = [(max(0, p - pad), min(len(x), q + int(0.15 * sr))) for p, q in parts if q - p > 0.04 * sr]
    if len(parts) <= 1:
        return [x]
    # cele mai tari întâi (o secvență are de obicei și variații slabe, de umplutură)
    parts.sort(key=lambda pq: -float(env[pq[0]:pq[1]].max()))
    return [x[p:q] for p, q in sorted(parts[:max_hits])]


def _bed(x, sr: int = 48000):
    """O bucată de BED_SECONDS din partea cea mai „stabilă” (fără vârfurile care ar sări peste voce), cu fade."""
    import numpy as np

    n = int(BED_SECONDS * sr)
    if len(x) <= n:
        y = x.copy()
    else:
        hop = sr
        win = max(1, int(sr * 0.1))
        env = np.sqrt(np.convolve((x ** 2).mean(1), np.ones(win) / win, mode="same"))
        best, a0 = None, 0
        for a in range(0, len(x) - n, hop):
            seg = env[a:a + n]
            v = float(seg.max() / (np.median(seg) + 1e-9))   # cât de mult sare peste nivelul lui obișnuit
            if best is None or v < best:
                best, a0 = v, a
        y = x[a0:a0 + n].copy()
    f = int(sr * 0.5)
    y[:f] *= np.linspace(0, 1, f)[:, None]
    y[-f:] *= np.linspace(1, 0, f)[:, None]
    return y


def fetch_file(f: dict, kind: str | None = None, root: Path | None = None, log=print) -> list[str]:
    """Descarcă un fișier din catalog (doar el, prin Range), îl desparte pe lovituri și pune fiecare bucată în
    bibliotecă sub `kind`. Întoarce căile relative adăugate."""
    from . import sfxlib
    from .sfx import write_wav

    kind = kind or f["kind"]
    if kind not in sfxlib.SHAPE:
        raise ValueError(f"tip necunoscut pentru bibliotecă: {kind}")
    root = root or sfxlib.lib_dir()
    root.mkdir(parents=True, exist_ok=True)
    idx = sfxlib.index(root)
    added: list[str] = []
    with tempfile.TemporaryDirectory(prefix="vedit_sonniss_", dir=root) as tmp:
        tmp = Path(tmp)
        z = zipfile.ZipFile(io.BufferedReader(sfxlib._Remote(f["zip"], HEADERS), buffer_size=1 << 16))
        with z, z.open(f["p"]) as src:
            if kind in BEDS:  # din paturi lungi se citește doar începutul (o ambianță de 400 MB nu se descarcă)
                data = src.read(int((BED_SECONDS * 3) * BYTES_PER_S * 2))
            else:
                data = src.read()       # zipfile verifică CRC-32 la final: un fișier schimbat pe server ridică eroare
        raw = tmp / ("src" + Path(f["p"]).suffix.lower())
        raw.write_bytes(data)
        x = sfxlib._decode(raw)
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(f["p"]).stem)[:48]
        pieces = [_bed(x)] if kind in BEDS else split_hits(x)
        for k, piece in enumerate(pieces):
            p = tmp / f"{k}.wav"
            write_wav(p, piece)
            name = f"{f['id']}-{stem}-{k + 1}" if len(pieces) > 1 else f"{f['id']}-{stem}"
            if sfxlib._add(root, idx, p, kind, name, "sonniss", LICENSE, q=2):
                rel = sfxlib.rel_path(kind, "sonniss", name)
                for it in idx[kind]:
                    if it["file"] == rel:
                        it.update({"catalog": f["id"], "lib": f["lib"], "orig": f["p"].rsplit("/", 1)[-1]})
                added.append(rel)
    sfxlib._save_index(root, idx)
    log(f"  {f['id']} {f['p'].rsplit('/', 1)[-1][:70]} → {kind} ({len(added)})")
    return added


def pack(per_kind: int = 12, kinds: list[str] | None = None, root: Path | None = None, log=print) -> dict[str, int]:
    """Pachetul de editor: pentru fiecare tip, cele mai potrivite `per_kind` fișiere din catalog (cel mult 2 din
    aceeași bibliotecă, ca variantele să nu sune la fel). Ce e deja în bibliotecă nu se mai descarcă."""
    from . import sfxlib

    root = root or sfxlib.lib_dir()
    have = {it.get("catalog") for items in sfxlib.index(root).values() for it in items}
    files = load()["files"]
    res: dict[str, int] = {}
    for kind in kinds or [r[0] for r in RULES]:
        cand = sorted((f for f in files if f["kind"] == kind and score(f) >= 2), key=lambda f: (-score(f), f["est"]))
        per_lib: dict[str, int] = {}
        chosen = []
        for f in cand:
            if per_lib.get(f["lib"], 0) >= 2:
                continue
            per_lib[f["lib"]] = per_lib.get(f["lib"], 0) + 1
            chosen.append(f)
            if len(chosen) >= per_kind:
                break
        log(f"{kind}: {len(chosen)} fișiere")
        n = 0
        for f in chosen:
            if f["id"] in have:
                continue
            try:
                n += len(fetch_file(f, kind, root, log))
            except (OSError, zipfile.BadZipFile, ValueError, KeyError) as e:
                log(f"  {f['id']}: {e}")
            except Exception as e:  # noqa: BLE001 - un fișier stricat nu oprește pachetul
                log(f"  {f['id']}: {type(e).__name__}: {e}")
        res[kind] = n
    return res


def build(archives: list[str], out: Path = CATALOG, log=print) -> int:
    """Recitește cuprinsul arhivelor (doar directorul central al fiecărui zip, câțiva MB) și rescrie catalogul."""
    from . import sfxlib

    files, zips = [], []
    for u in archives:
        try:
            z = zipfile.ZipFile(io.BufferedReader(sfxlib._Remote(u, HEADERS), buffer_size=1 << 16))
        except (OSError, zipfile.BadZipFile) as e:
            log(f"  {u}: {e}")
            continue
        zips.append(u)
        for i in z.infolist():
            p = i.filename
            if i.is_dir() or "__MACOSX" in p or not p.lower().endswith((".wav", ".aif", ".aiff", ".flac")) \
                    or i.file_size < 2000:
                continue
            files.append({"z": len(zips) - 1, "p": p, "s": i.file_size, "c": i.compress_size})
        log(f"  {Path(u).name}: {sum(1 for f in files if f['z'] == len(zips) - 1)}")
    import datetime as _dt

    data = {"source": "sonniss-gdc", "listed": _dt.date.today().isoformat(), "archives": zips, "files": files}
    out.write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), 9))
    load.cache_clear()
    return len(files)
