"""Biblioteca de efecte sonore reale (CC0), în locul celor sintetizate.

    vedit-sfx fetch           # descarcă sursele din sfx_sources.json, verifică sha256, pregătește fișierele
    vedit-sfx import <folder> # adaugă un pachet al tău (Sonniss, cumpărat, înregistrat), clasat după numele fișierelor
    vedit-sfx list            # ce e în bibliotecă
    vedit-sfx search / get / pack   # catalogul Sonniss GDC, luat la cerere (vezi sfxcatalog.py)

Fiecare sunet e pregătit o dată (48 kHz stereo, liniștea tăiată, aceeași tărie: LOUD_DB, vârful sub -1 dBFS) și tăiat după rolul lui,
ca să cadă la fel ca efectul sintetizat pe care îl înlocuiește: whoosh-ul are vârful în același loc, riser-ul se
termină exact pe moment, impactul pornește imediat. La randare se alege o variantă după momentul din clip,
deterministă: același montaj sună la fel, dar două whoosh-uri la rând nu sunt identice.
Fără bibliotecă (sau fără un tip în ea), vedit folosește sunetele sintetizate din sfx.py.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .mixcheck import PHONE_MIN

SOURCES = Path(__file__).with_name("sfx_sources.json")
AUDIO_EXT = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aif", ".aiff")

# cum se taie fiecare tip: (secunde înainte de vârf, secunde după vârf) sau ("onset", lungime maximă)
SHAPE = {
    "whoosh": ("peak", 0.38, 0.32), "swipe": ("peak", 0.14, 0.13), "riser": ("peak", 1.5, 0.1),
    "buildup": ("peak", 6.0, 0.2), "reverse": ("peak", 2.0, 0.05),
    "impact": ("onset", 1.6), "bass_drop": ("onset", 2.2), "pop": ("onset", 0.35), "click": ("onset", 0.25),
    "ding": ("onset", 1.2), "camera": ("onset", 0.9), "glitch": ("onset", 0.6), "error": ("onset", 0.8),
    # tipurile din pachetul de editor (sfxcatalog): lovituri, foley, oameni, paturi
    "transition": ("peak", 0.8, 1.2), "braam": ("onset", 4.0), "thud": ("onset", 0.8), "punch": ("onset", 0.7),
    "tape_stop": ("onset", 1.6), "scratch": ("onset", 1.0), "typing": ("onset", 4.0), "cash": ("onset", 1.6),
    "paper": ("onset", 1.6), "tick": ("onset", 4.0), "heartbeat": ("onset", 4.0), "applause": ("onset", 6.0),
    "laugh": ("onset", 4.0), "cartoon": ("onset", 1.5), "shimmer": ("onset", 2.5),
    "crowd": ("bed", 25.0), "drone": ("bed", 25.0), "room_tone": ("bed", 25.0), "ambience": ("bed", 25.0),
}
HIT_LATE = 0.12   # la efectele „onset” (impact, pop, ding...), vârful mai târziu de atât față de început = desincronizat
LOUD_DB = -16.0   # RMS-ul celei mai tari ferestre de 100 ms, la fel pentru toate: tipul își pune singur nivelul la mix
# cuvinte din numele fișierelor, pentru `import` (pachete străine)
KEYWORDS = [
    ("riser", ["riser", "rise", "uplifter"]), ("buildup", ["buildup", "build-up", "build_up", "tension"]),
    ("reverse", ["reverse", "rev_", "suck"]), ("bass_drop", ["sub drop", "subdrop", "bass drop", "boom", "thump"]),
    ("impact", ["impact", "hit", "punch", "slam", "bang"]), ("swipe", ["swipe", "swish", "flick"]),
    ("whoosh", ["whoosh", "swoosh", "woosh", "pass", "transition"]), ("pop", ["pop", "bubble", "pluck"]),
    ("click", ["click", "tap", "button", "ui", "select", "tick", "toggle"]), ("ding", ["ding", "chime", "bell", "success", "notification"]),
    ("camera", ["shutter", "camera", "flash"]), ("glitch", ["glitch", "stutter", "digital"]), ("error", ["error", "wrong", "fail"]),
]


def lib_dir() -> Path:
    env = os.environ.get("VEDIT_SFX_DIR")
    if env:
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "vedit" / "sfx"


def index(root: Path | None = None) -> dict[str, list[dict]]:
    f = (root or lib_dir()) / "index.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _save_index(root: Path, idx: dict) -> None:
    tmp = root / "index.json.tmp"
    tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=1))
    tmp.replace(root / "index.json")


def pick(kind: str, at: float) -> Path | None:
    """Varianta pentru un efect la momentul `at`; None dacă biblioteca n-are tipul ăsta. Dintre surse, doar cele
    de calitatea cea mai bună care au tipul (Sonniss înaintea pachetelor CC0 de joc)."""
    root = lib_dir()
    items = index(root).get(kind) or []
    items = [x for x in items if (root / x["file"]).exists()]
    if not items:
        return None
    # întâi ce se aude pe telefon (peste ~300 Hz; un whoosh doar de bas nu există acolo, vezi mixcheck), apoi
    # sursa cea mai bună dintre ele
    items = [x for x in items if x.get("phone", 1.0) >= PHONE_MIN] or items
    best = max(x.get("q", 1) for x in items)
    items = [x for x in items if x.get("q", 1) == best]
    i = int(hashlib.sha1(f"{kind}:{round(at, 2)}".encode()).hexdigest(), 16) % len(items)
    return root / items[i]["file"]


def audit(root: Path | None = None) -> dict[str, int]:
    """Biblioteca existentă adusă la regulile noi: efectele „onset” cu lovitura târzie se taie pe lovitură, iar
    fiecare intrare primește `peak` și `phone` (pentru `pick`). Întoarce câte fișiere s-au tăiat, pe tip."""
    from .sfx import SR, write_wav

    root = root or lib_dir()
    idx = index(root)
    fixed: dict[str, int] = {}
    for kind, items in idx.items():
        for it in items:
            f = root / it["file"]
            if not f.exists():
                continue
            if SHAPE.get(kind, ("",))[0] == "onset":
                x = _decode(f)
                p = _peak(x)
                if p > HIT_LATE * SR:
                    x = x[max(0, p - int(0.03 * SR)):]
                    n = int(SR * 0.004)
                    x[:n] *= __import__("numpy").linspace(0, 1, n)[:, None]
                    write_wav(f, x)
                    it["dur"] = round(len(x) / SR, 3)
                    fixed[kind] = fixed.get(kind, 0) + 1
            it.update(_measure(f))
    _save_index(root, idx)
    return fixed


def kinds_available() -> dict[str, int]:
    return {k: len(v) for k, v in index().items() if v}


# ---------------- pregătirea unui fișier ----------------
def _ffmpeg() -> str:
    from .ff import ffmpeg_bin
    return ffmpeg_bin()


def _decode(path: Path):
    import numpy as np

    raw = subprocess.run([_ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "2",
                          "-ar", "48000", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def _peak(x) -> int:
    """Eșantionul cu cea mai mare energie (fereastră de 20 ms)."""
    import numpy as np

    from .sfx import SR

    win = int(SR * 0.02)
    return int(np.sqrt(np.convolve((x ** 2).mean(1), np.ones(win) / win, mode="same")).argmax())


def _measure(path: Path) -> dict:
    """Vârful și partea din energie care se aude pe un telefon (vezi mixcheck), pentru index și `pick`."""
    from .mixcheck import analyze_sfx

    i = analyze_sfx(_decode(path))
    return {"peak": i.peak, "phone": round(i.phone, 3)}


def prepare(src: Path, kind: str, dst: Path) -> float:
    """Taie și normalizează un sunet după rolul lui. Întoarce durata finală."""
    import numpy as np

    from .sfx import SR, write_wav

    x = _decode(src)
    if len(x) < 64:
        raise ValueError("sunet gol")
    env = np.abs(x).max(1)
    thr = max(env.max() * 10 ** (-45 / 20), 1e-5)
    on = int(np.argmax(env > thr))
    off = len(env) - int(np.argmax(env[::-1] > thr))
    x, env = x[on:off], env[on:off]
    shape = SHAPE[kind]
    if shape[0] == "bed":  # pat (ambianță, room tone): se păstrează cum e, doar tăiat la lungime
        x = x[: int(shape[1] * SR)]
    elif shape[0] == "peak":  # vârful energiei (fereastră de 20 ms) cade la `pre` secunde de la început
        win = int(SR * 0.02)
        rms = np.sqrt(np.convolve((x ** 2).mean(1), np.ones(win) / win, mode="same"))
        p = int(rms.argmax())
        pre, post = int(shape[1] * SR), int(shape[2] * SR)
        a, b = max(0, p - pre), min(len(x), p + post)
        x = x[a:b]
        if p - a < pre:  # sunetul începe mai târziu decât vrem: liniște înainte, ca vârful să stea pe loc
            x = np.vstack([np.zeros((pre - (p - a), 2), np.float32), x])
    else:
        # lovitura trebuie să fie la început (efectul se pune pe cadrul loviturii): un „impact” cu un sweep de 1 s
        # înainte lovea cu o secundă după imagine. Tot ce e înainte de lovitură se taie.
        p = _peak(x)
        if p > HIT_LATE * SR:
            x = x[max(0, p - int(0.03 * SR)):]
        x = x[: int(shape[1] * SR)]
    fade_in, fade_out = int(SR * 0.004), int(SR * min(0.06, len(x) / SR / 4))
    if fade_in:
        x[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    if fade_out:
        x[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    # după cât de tare se aude (cea mai tare fereastră de 100 ms), nu după vârf: la vârf egal, un boom de trailer
    # ieșea cu 17 dB peste fâșâitul unei haine. Vârful rămâne sub -1 dBFS.
    win = max(1, min(len(x), int(SR * 0.1)))
    loud = float(np.sqrt(np.convolve((x ** 2).mean(1), np.ones(win) / win, mode="valid").max())) or 1e-6
    peak = float(np.abs(x).max()) or 1.0
    x = x * min(10 ** (LOUD_DB / 20) / loud, 10 ** (-1 / 20) / peak)
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_wav(dst, x)
    return round(len(x) / SR, 3)


def rel_path(kind: str, source: str, name: str) -> str:
    safe = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-")[:60] or "sfx"
    return f"{kind}/{source}-{safe}.wav"


def _add(root: Path, idx: dict, src: Path, kind: str, name: str, source: str, license_: str, q: int = 1) -> bool:
    rel = rel_path(kind, source, name)
    try:
        dur = prepare(src, kind, root / rel)
    except (ValueError, subprocess.CalledProcessError) as e:
        print(f"  sar peste {name}: {e}", file=sys.stderr)
        return False
    items = [x for x in idx.setdefault(kind, []) if x["file"] != rel]
    items.append({"file": rel, "dur": dur, "source": source, "license": license_, "name": name, "q": q,
                  **_measure(root / rel)})
    idx[kind] = sorted(items, key=lambda x: x["file"])
    return True


def _get(url: str, timeout: float = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "vedit-sfx/1 (+https://github.com/elod3)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class _Remote(io.RawIOBase):
    """Fișier de pe HTTP citit pe bucăți (Range): din arhivele mari (Sonniss, GBs) luăm doar sunetele alese."""

    def __init__(self, url: str, headers: dict[str, str]):
        self.url, self.headers, self.pos = url, headers, 0
        with self._range(0, 15) as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def _range(self, a: int, b: int):
        import time

        for k in range(6):  # CDN-ul dă uneori 200 (tot fișierul) în loc de 206: închidem și mai încercăm
            req = urllib.request.Request(self.url, headers={**self.headers, "Range": f"bytes={a}-{b}"})
            r = urllib.request.urlopen(req, timeout=60)
            if r.status == 206:
                return r
            r.close()
            time.sleep(1 + k)
        raise OSError(f"{self.url}: serverul nu dă bucăți (Range)")

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, off: int, whence: int = 0) -> int:
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def readinto(self, b) -> int:
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        with self._range(self.pos, self.pos + n - 1) as r:
            d = r.read()
        b[:len(d)] = d
        self.pos += len(d)
        return len(d)


def fetch(root: Path | None = None, only: str | None = None, log=print) -> dict[str, int]:
    """Descarcă sursele fixate (cu sha256) și le pune în bibliotecă."""
    root = root or lib_dir()
    root.mkdir(parents=True, exist_ok=True)
    idx = index(root)
    spec = json.loads(SOURCES.read_text())
    with tempfile.TemporaryDirectory(prefix="vedit_sfx_") as tmp:
        tmp = Path(tmp)
        for s in spec["sources"]:
            if only and s["name"] != only:
                continue
            log(f"{s['name']} ({s['license']})")
            n, q = 0, s.get("quality", 1)
            if "files" in s:
                for f in s["files"]:
                    data = _get(f["url"])
                    if hashlib.sha256(data).hexdigest() != f["sha256"]:
                        log(f"  {f['name']}: fișierul de pe server s-a schimbat (sha256 diferit), îl sar")
                        continue
                    p = tmp / (f["name"] + Path(f["url"]).suffix)
                    p.write_bytes(data)
                    n += _add(root, idx, p, f["kind"], f["name"], s["name"], s["license"], q)
            if "zip" in s:
                data = _get(s["zip"]["url"], 300)
                if hashlib.sha256(data).hexdigest() != s["zip"]["sha256"]:
                    log("  arhiva s-a schimbat (sha256 diferit), o sar")
                    continue
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for info in z.infolist():
                        nm = Path(info.filename).name
                        if not nm.lower().endswith(AUDIO_EXT) or ".." in info.filename:
                            continue
                        stem = Path(nm).stem.lower()
                        kind = next((k for k, words in s["rules"].items() if any(stem.startswith(w) for w in words)), None)
                        if not kind:
                            continue
                        p = tmp / nm
                        p.write_bytes(z.read(info))
                        n += _add(root, idx, p, kind, Path(nm).stem, s["name"], s["license"], q)
            for url, members in _by_archive(s.get("members", [])).items():
                try:
                    z = zipfile.ZipFile(io.BufferedReader(_Remote(url, s.get("headers", {})), buffer_size=1 << 16))
                except (OSError, zipfile.BadZipFile) as e:
                    log(f"  {Path(url).name}: {e}")
                    continue
                with z:
                    for f in members:
                        data = z.read(f["path"])
                        if hashlib.sha256(data).hexdigest() != f["sha256"]:
                            log(f"  {f['name']}: fișierul din arhivă s-a schimbat (sha256 diferit), îl sar")
                            continue
                        p = tmp / (re.sub(r"[^A-Za-z0-9_-]+", "-", f["name"]) + Path(f["path"]).suffix)
                        p.write_bytes(data)
                        n += _add(root, idx, p, f["kind"], f["name"], s["name"], s["license"], q)
            log(f"  {n} sunete")
    _save_index(root, idx)
    return {k: len(v) for k, v in idx.items()}


def _by_archive(members: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for f in members:
        out.setdefault(f["zip"], []).append(f)
    return out


def classify(name: str) -> str | None:
    low = name.lower().replace("_", " ")
    for kind, words in KEYWORDS:
        if any(w in low for w in words):
            return kind
    return None


def import_dir(folder: Path, license_: str, root: Path | None = None, log=print) -> dict[str, int]:
    root = root or lib_dir()
    root.mkdir(parents=True, exist_ok=True)
    idx = index(root)
    added, skipped = 0, []
    src_name = re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")[:24] or "import"
    for p in sorted(Path(folder).rglob("*")):
        if not p.is_file() or p.suffix.lower() not in AUDIO_EXT:
            continue
        kind = classify(str(p.relative_to(folder)))
        if not kind:
            skipped.append(p.name)
            continue
        added += _add(root, idx, p, kind, p.stem, src_name, license_)
    _save_index(root, idx)
    log(f"{added} sunete adăugate" + (f"; {len(skipped)} fără tip recunoscut (ex. {', '.join(skipped[:3])})" if skipped else ""))
    return {k: len(v) for k, v in idx.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vedit-sfx", description="Biblioteca de efecte sonore reale.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--only")
    i = sub.add_parser("import")
    i.add_argument("folder")
    i.add_argument("--license", required=True, help="ex. „CC0”, „Sonniss GDC royalty-free”, „cumpărat de la X”")
    sub.add_parser("list")
    sub.add_parser("audit", help="taie loviturile târzii și măsoară ce se aude pe telefon (biblioteca existentă)")
    se = sub.add_parser("search", help="caută în catalogul Sonniss GDC (~7500 de sunete de studio)")
    se.add_argument("query", nargs="*")
    se.add_argument("--kind")
    se.add_argument("-n", type=int, default=25)
    g = sub.add_parser("get", help="descarcă din catalog doar fișierele cu id-urile date")
    g.add_argument("ids", nargs="+")
    g.add_argument("--kind")
    pk = sub.add_parser("pack", help="pachetul de editor: cele mai bune fișiere din catalog pe fiecare tip")
    pk.add_argument("--per-kind", type=int, default=12)
    pk.add_argument("--kinds", help="ex. whoosh,paper,cash (implicit toate)")
    sub.add_parser("catalog", help="(mentenanță) recitește cuprinsul arhivelor Sonniss și rescrie catalogul")
    a = ap.parse_args(argv)
    if a.cmd in ("search", "get", "pack", "catalog"):
        from . import sfxcatalog as sc

        if a.cmd == "search":
            for f in sc.search(" ".join(a.query), a.kind, a.n):
                print(f"{f['id']}  {(f['kind'] or '?'):<10} ~{f['est']:>5.1f}s  {f['p'][:120]}")
            return 0
        if a.cmd == "get":
            for fid in a.ids:
                sc.fetch_file(sc.by_id(fid), a.kind)
        elif a.cmd == "pack":
            res = sc.pack(a.per_kind, a.kinds.split(",") if a.kinds else None)
            print("adăugate: " + ", ".join(f"{k} {n}" for k, n in res.items()))
        else:
            print(f"{sc.build(sc.load()['archives'])} fișiere în catalog")
            return 0
        res = {k: len(v) for k, v in index().items()}
    elif a.cmd == "fetch":
        res = fetch(only=a.only)
    elif a.cmd == "import":
        res = import_dir(Path(a.folder).expanduser(), a.license)
    elif a.cmd == "audit":
        fixed = audit()
        print("tăiate pe lovitură: " + (", ".join(f"{k} {n}" for k, n in sorted(fixed.items())) or "niciunul"))
        res = {k: f"{len(v)} ({sum(x.get('phone', 1) >= PHONE_MIN for x in v)} se aud pe telefon)"
               for k, v in index().items()}
    else:
        res = {k: len(v) for k, v in index().items()}
    print(f"\nBiblioteca ({lib_dir()}):")
    for k, n in sorted(res.items()):
        print(f"  {k:<10} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
