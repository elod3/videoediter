"""Overlay-uri reale de editor (footage, nu procedural): light leaks, film burn, granulație, praf și zgârieturi,
ramă de film, VHS, bokeh, lens flare.

    vedit-overlays fetch     # descarcă sursele fixate (overlay_sources.json, sha256), le pregătește
    vedit-overlays list

Sursa: Pexels (licență: gratuit, comercial, fără atribuire), clipuri alese cu ochiul. Fiecare se pregătește o dată:
fără sunet, cel mult MAX_SECONDS, latura scurtă cel mult 1440 px, h264. Granulația se pregătește „grain extract”
(imaginea minus varianta ei încețoșată, centrată pe gri 50%), ca la randare `grainmerge` să adauge doar bobul, fără să
întunece sau să spele cadrul. Restul se pun în `screen` (negrul nu schimbă nimic, lumina se adună), iar rama albă cu
zgârieturi în `multiply`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

SOURCES = Path(__file__).with_name("overlay_sources.json")
MAX_SECONDS = 15.0
KINDS = ("light_leak", "film_burn", "grain", "dust", "film_frame", "vhs", "bokeh", "flare")
# texturi fără direcție: pe un cadru de altă orientare se rotesc cu 90°, nu se taie și se măresc (un grain 16:9 tăiat
# pe 9:16 ieșea mărit de 3x, cu bobul întins). Flare-ul anamorfic și liniile VHS au direcție: nu se rotesc.
ROTATABLE = ("light_leak", "film_burn", "grain", "dust", "film_frame", "bokeh")
BLENDS = ("screen", "lighten", "addition", "multiply", "overlay", "softlight", "grainmerge")
HELP = {
    "light_leak": "pete de lumină colorată care trec peste cadru - tranziții calde, vlog, nostalgie",
    "film_burn": "arsură de peliculă (portocaliu-alb) - tranziție între scene, „amintire”",
    "grain": "granulație de film - tot clipul, discret (opacity 0.15-0.3): look de film, leagă surse diferite",
    "dust": "praf și zgârieturi de peliculă - look vintage, flashback",
    "film_frame": "ramă/perforații de film - arhivă, „pe vremuri”",
    "vhs": "linii și zgomot VHS - retro, „înregistrare veche”, glitch analog",
    "bokeh": "lumini neclare - atmosferă, sărbători, seară, intro",
    "flare": "lens flare anamorfic - dezvăluire, logo, titlu, cadru „de reclamă”",
}


def lib_dir() -> Path:
    env = os.environ.get("VEDIT_OVERLAY_DIR")
    if env:
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "vedit" / "overlays"


def index(root: Path | None = None) -> dict[str, list[dict]]:
    f = (root or lib_dir()) / "index.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _save(root: Path, idx: dict) -> None:
    tmp = root / "index.json.tmp"
    tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=1))
    tmp.replace(root / "index.json")


def pick(kind: str, at: float, variant: str | None = None) -> dict | None:
    """Intrarea din index (cu `path` absolut) pentru un overlay: varianta cerută, altfel una aleasă determinist după
    momentul din clip. None dacă biblioteca n-are tipul."""
    root = lib_dir()
    items = [x for x in index(root).get(kind) or [] if (root / x["file"]).exists()]
    if variant:
        items = [x for x in items if x["file"] == variant] or items
    if not items:
        return None
    i = int(hashlib.sha1(f"{kind}:{round(at, 2)}".encode()).hexdigest(), 16) % len(items)
    return {**items[i], "path": str(root / items[i]["file"])}


def _ff() -> str:
    from .ff import ffmpeg_bin
    return ffmpeg_bin()


def prepare(src: Path, kind: str, dst: Path, dur: float) -> float:
    """Clipul de overlay gata de folosit: fără sunet, cel mult MAX_SECONDS (din mijloc, unde se întâmplă ceva),
    latura scurtă ≤ 1440 px, h264. Granulația: grain extract (vezi docstring-ul modulului)."""
    t = min(dur, MAX_SECONDS)
    ss = max(0.0, (dur - t) / 2) if dur > MAX_SECONDS + 2 else 0.0
    scale = "scale='if(gt(iw,ih),-2,min(1440,iw))':'if(gt(iw,ih),min(1440,ih),-2)'"
    fc = f"[0:v]{scale},fps=30,format=yuv420p[o]"
    if kind == "grain":
        fc = (f"[0:v]{scale},fps=30,format=gbrp,split[a][b];[b]gblur=sigma=6[bb];"
              "[a][bb]blend=all_mode=grainextract,format=yuv420p[o]")
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp.mp4")
    subprocess.run([_ff(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{ss:.2f}", "-t", f"{t:.2f}", "-i",
                    str(src), "-an", "-filter_complex", fc, "-map", "[o]", "-c:v", "libx264",
                    "-preset", "medium", "-crf", "17", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(dst)
    return round(t, 2)


def fetch(root: Path | None = None, log=print) -> dict[str, int]:
    root = root or lib_dir()
    root.mkdir(parents=True, exist_ok=True)
    idx = index(root)
    spec = json.loads(SOURCES.read_text())
    have = {x["file"] for v in idx.values() for x in v}
    with tempfile.TemporaryDirectory(prefix="vedit_ov_", dir=root) as tmp:
        for k, f in enumerate(spec["files"]):
            rel = f"{f['kind']}/{spec['source']}-{Path(f['url']).stem}.mp4"
            if rel in have and (root / rel).exists():
                continue
            req = urllib.request.Request(f["url"], headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    data = r.read()
            except OSError as e:
                log(f"  {f['name']}: {e}")
                continue
            if hashlib.sha256(data).hexdigest() != f["sha256"]:
                log(f"  {f['name']}: fișierul de pe server s-a schimbat (sha256 diferit), îl sar")
                continue
            src = Path(tmp) / f"{k}.mp4"
            src.write_bytes(data)
            try:
                d = prepare(src, f["kind"], root / rel, f["dur"])
            except subprocess.CalledProcessError as e:
                log(f"  {f['name']}: ffmpeg a eșuat ({e.returncode})")
                continue
            src.unlink()
            vertical = f["h"] > f["w"]
            items = [x for x in idx.setdefault(f["kind"], []) if x["file"] != rel]
            items.append({"file": rel, "dur": d, "blend": f["blend"], "vertical": vertical, "name": f["name"],
                          "page": f["page"], "source": spec["source"], "license": spec["license"]})
            idx[f["kind"]] = sorted(items, key=lambda x: x["file"])
            _save(root, idx)
            log(f"  {f['kind']:<10} {f['name']}")
    # ce a ieșit din surse (ales mai prost la o revizie) sau lipsește de pe disc nu mai rămâne în index
    want = {f"{f['kind']}/{spec['source']}-{Path(f['url']).stem}.mp4" for f in spec["files"]}
    for k in list(idx):
        for x in idx[k]:
            if x["file"] not in want and (root / x["file"]).exists():
                (root / x["file"]).unlink()
        idx[k] = [x for x in idx[k] if x["file"] in want and (root / x["file"]).exists()]
    _save(root, idx)
    return {k: len(v) for k, v in idx.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vedit-overlays", description="Overlay-uri reale de editor.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    res = fetch() if a.cmd == "fetch" else {k: len(v) for k, v in index().items()}
    print(f"\nOverlay-uri ({lib_dir()}):")
    for k, n in sorted(res.items()):
        print(f"  {k:<11} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
