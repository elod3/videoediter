"""Modele 3D, materiale scanate și lumini HDRI libere, pentru blocurile gd_* și bl_*.

  polyhaven   modele, materiale, HDRI   CC0          căutare și descărcare directă
  ambientcg   materiale                 CC0          căutare și descărcare directă
  sketchfab   modele                    CC0, CC-BY   căutare directă; descărcarea cere cont: din browser, sau
                                                     direct cu VEDIT_SKETCHFAB_TOKEN
  fab         modele, materiale         vezi pagina  căutare directă (doar gratuite); descărcarea din browser

Ce vine din browser intră cu add(). Licențele NC / ND nu se iau: clipurile sunt pentru clienți. Modelele ajung în
`proiect/3d/<nume>.glb`, cu creditul în `proiect/3d/CREDITE.md`; materialele și luminile, în biblioteca comună
(~/.local/opt/vedit-scans), de unde le citesc scan("<nume>") și light("<nume>").
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import struct
import urllib.parse
import zipfile
from pathlib import Path

from .motion import engines as en
from .sources import SourceError, _req, download

SOURCES = ("polyhaven", "ambientcg", "sketchfab", "fab")
KINDS = ("model", "texture", "hdri")
PH = "https://api.polyhaven.com"
MAX_UNZIP = 1500 * 1024 * 1024


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]
    if not s:
        raise SourceError("nume: litere mici, cifre, _")
    return s


# ---------------------------------------------------------------- căutare
def _polyhaven(q: str, kind: str, n: int) -> list[dict]:
    t = {"model": "models", "texture": "textures", "hdri": "hdris"}[kind]
    words = q.lower().split()
    out = []
    for i, a in _req("GET", f"{PH}/assets?t={t}").items():
        hay = " ".join([i, a.get("name", ""), *a.get("tags", []), *a.get("categories", [])]).lower()
        score = sum(w in hay for w in words)
        if score:
            out.append((score, a.get("download_count", 0), {
                "source": "polyhaven", "id": i, "name": a.get("name", i), "license": "CC0",
                "author": ", ".join(a.get("authors", {})), "faces": a.get("polycount"), "get": "direct",
                "url": f"https://polyhaven.com/a/{i}"}))
    out.sort(key=lambda x: (-x[0], -x[1]))
    return [x[2] for x in out[:n]]


def _ambientcg(q: str, kind: str, n: int) -> list[dict]:
    if kind != "texture":
        return []
    r = _req("GET", "https://ambientcg.com/api/v2/full_json?" + urllib.parse.urlencode(
        {"q": q, "type": "Material", "limit": n, "sort": "Popular"}))
    return [{"source": "ambientcg", "id": a["assetId"], "name": a["assetId"], "license": "CC0", "author": "ambientCG",
             "faces": None, "get": "direct", "url": f"https://ambientcg.com/a/{a['assetId']}"}
            for a in r.get("foundAssets", [])]


def _sketchfab(q: str, kind: str, n: int) -> list[dict]:
    if kind != "model":
        return []
    out = []
    for lic, label in (("cc0", "CC0"), ("by", "CC-BY")):
        r = _req("GET", "https://api.sketchfab.com/v3/search?" + urllib.parse.urlencode(
            {"type": "models", "q": q, "downloadable": "true", "license": lic, "count": n, "sort_by": "-likeCount"}))
        out += [{"source": "sketchfab", "id": m["uid"], "name": m["name"], "license": label,
                 "author": m["user"]["displayName"], "faces": m.get("faceCount"),
                 "get": "direct" if os.environ.get("VEDIT_SKETCHFAB_TOKEN") else "browser", "url": m["viewerUrl"]}
                for m in r.get("results", [])]
    return out[:n * 2]


def _fab(q: str, kind: str, n: int) -> list[dict]:
    if kind == "hdri":
        return []
    r = _req("GET", "https://www.fab.com/i/listings/search?" + urllib.parse.urlencode({"q": q, "is_free": 1}))
    want = {"model": "3d-model", "texture": "material"}[kind]
    out = []
    for m in r.get("results", []):
        fmt = [f["assetFormatType"]["code"] for f in m.get("assetFormats", [])]
        if want not in str(m.get("listingType")) or (kind == "model" and not {"gltf", "glb"} & set(fmt)):
            continue
        out.append({"source": "fab", "id": m["uid"], "name": m["title"],
                    "license": ", ".join(sorted({x["name"] for x in m.get("licenses", [])})) or "vezi pagina",
                    "author": (m.get("user") or {}).get("sellerName", ""), "faces": None, "get": "browser",
                    "url": f"https://www.fab.com/listings/{m['uid']}"})
    return out[:n]


def search(query: str, kind: str = "model", source: str = "", limit: int = 6) -> tuple[list[dict], list[str]]:
    """(rezultate, surse care n-au răspuns). O sursă căzută nu oprește restul."""
    if kind not in KINDS:
        raise SourceError(f"kind: {', '.join(KINDS)}")
    if source and source not in SOURCES:
        raise SourceError(f"source: {', '.join(SOURCES)}")
    if not query.strip():
        raise SourceError("query gol (în engleză merge cel mai bine: „oak table”)")
    out, dead = [], []
    for name, f in zip(SOURCES, (_polyhaven, _ambientcg, _sketchfab, _fab)):
        if source and source != name:
            continue
        try:
            out += f(query, kind, max(1, min(limit, 20)))
        except (SourceError, KeyError, TypeError, ValueError) as e:
            dead.append(f"{name} ({str(e)[:80]})")
    return out, dead


# ---------------------------------------------------------------- .gltf + fișiere -> un singur .glb
def pack_glb(gltf: bytes, read) -> bytes:
    """`read(uri)` dă conținutul fișierelor de lângă .gltf (.bin, texturi)."""
    j = json.loads(gltf)
    blob = bytearray()

    def put(data: bytes) -> int:
        blob.extend(b"\0" * (-len(blob) % 4))
        at = len(blob)
        blob.extend(data)
        return at

    def load(uri: str) -> bytes:
        return base64.b64decode(uri.split(",", 1)[1]) if uri.startswith("data:") else read(urllib.parse.unquote(uri))

    base = [put(load(b["uri"])) for b in j.get("buffers", [])]
    views = j.setdefault("bufferViews", [])
    for v in views:
        v["byteOffset"] = v.get("byteOffset", 0) + base[v["buffer"]]
        v["buffer"] = 0
    for im in j.get("images", []):
        if "uri" in im:
            uri = im.pop("uri")
            data = load(uri)
            views.append({"buffer": 0, "byteOffset": put(data), "byteLength": len(data)})
            im |= {"bufferView": len(views) - 1,
                   "mimeType": "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"}
    blob.extend(b"\0" * (-len(blob) % 4))
    j["buffers"] = [{"byteLength": len(blob)}]
    head = json.dumps(j, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    return (struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(blob)) + struct.pack("<II", len(head), 0x4E4F534A)
            + head + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def check_glb(data: bytes) -> dict:
    """Structura unui .glb; SourceError dacă Godot nu l-ar putea citi."""
    if data[:4] != b"glTF" or len(data) < 20:
        raise SourceError("nu e un fișier .glb")
    j = json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])
    bad = [x for x in j.get("extensionsRequired", []) if x in ("EXT_meshopt_compression", "KHR_draco_mesh_compression")]
    if bad:
        raise SourceError(f"model comprimat pentru web ({', '.join(bad)}): ia varianta .gltf / .glb originală")
    return j


# ---------------------------------------------------------------- aducere
def _credit(project_dir: Path, name: str, title: str, author: str, lic: str, url: str) -> None:
    f = project_dir / "3d" / "CREDITE.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    old = f.read_text(encoding="utf-8") if f.exists() else "# Modele și materiale folosite\n\n"
    line = f"- `{name}`: {title}, {author or 'autor necunoscut'}, {lic}, {url}\n"
    if line not in old:
        f.write_text(old + line, encoding="utf-8")


def _fine(lic: str) -> str:
    if re.search(r"\bN[CD]\b|non-?commercial|no ?deriv|editorial", lic, re.I):
        raise SourceError(f"licența „{lic}” nu merge în clipuri pentru clienți (NC, ND sau editorial)")
    return lic


def _save_model(project_dir: Path, name: str, data: bytes) -> str:
    j = check_glb(data)
    out = project_dir / "3d" / f"{name}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return f'{out} ({len(data) / 1e6:.1f} MB, {len(j.get("materials", []))} materiale). gd_model {{"model": "{out}"}}'


def _extra(name: str, info: dict) -> None:
    f = en.scans_dir() / "extra.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    f.write_text(json.dumps(d | {name: info}, ensure_ascii=False, indent=1), encoding="utf-8")


def _taken(name: str) -> None:
    pins = json.loads((en.HERE / "gd" / "scans.json").read_text(encoding="utf-8"))
    if any(name in pins[k] for k in pins):
        raise SourceError(f"„{name}” e un material de bază al lui vedit; alege alt nume")


MAPS = (("nor", r"nor(mal)?[-_]?(gl|opengl)?(?!.*dx)"), ("rough", r"rough"), ("ao", r"ambient|occlusion|(^|[_-])ao"),
        ("metal", r"metal(lic|ness)([_-]|$)"), ("diff", r"diff|albedo|base_?color|(^|[_-])colou?r"))


def _maps_from(files: dict[str, bytes]) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for n, data in files.items():
        stem = Path(n).stem.lower()
        if Path(n).suffix.lower() in (".jpg", ".jpeg", ".png") and "normaldx" not in stem:
            k = next((k for k, rx in MAPS if re.search(rx, stem)), None)
            if k:
                out.setdefault(k, data)
    return out


def get(project_dir: Path, source: str, ident: str, kind: str = "model", name: str = "") -> str:
    """Aduce un rezultat din search() care are get=direct."""
    if not re.fullmatch(r"[A-Za-z0-9_\-]{2,80}", ident):
        raise SourceError("id: exact cel din assets3d_search")
    name = _slug(name or ident)
    tmp = project_dir / "3d" / ".tmp"

    def fetch(url: str) -> bytes:
        try:
            return download(url, tmp).read_bytes()
        finally:
            tmp.unlink(missing_ok=True)

    if source == "polyhaven":
        info, files = _req("GET", f"{PH}/info/{ident}"), _req("GET", f"{PH}/files/{ident}")
        who, page = ", ".join(info.get("authors", {})), f"https://polyhaven.com/a/{ident}"
        if kind == "model":
            g = files["gltf"].get("2k") or files["gltf"]["1k"]
            g = g["gltf"]
            res = _save_model(project_dir, name, pack_glb(fetch(g["url"]), lambda u: fetch(g["include"][u]["url"])))
        else:
            _taken(name)
            if kind == "hdri":
                (en.scans_dir()).mkdir(parents=True, exist_ok=True)
                (en.scans_dir() / f"{name}_hdr.hdr").write_bytes(fetch(files["hdri"]["2k"]["hdr"]["url"]))
                _extra(name, {"license": "CC0", "url": page})
                res = f'lumina „{name}”: light("{name}") sau gd_model cu light'
            else:
                u = {"diff": files["Diffuse"], "nor": files["nor_gl"], "rough": files.get("Rough"), "ao": files.get("AO"),
                     "metal": files.get("Metal")}
                en.pack_material({k: fetch(v["2k"]["jpg"]["url"]) for k, v in u.items() if v}, name, en.scans_dir())
                m = (info.get("dimensions") or [2000])[0] / 1000
                _extra(name, {"meters": round(m, 2), "license": "CC0", "url": page})
                res = f'materialul „{name}” ({m:g} m pe repetare): scan("{name}")'
        _credit(project_dir, name, info.get("name", ident), who, "CC0", page)
        return res
    if source == "ambientcg":
        if kind != "texture":
            raise SourceError("ambientcg: doar kind=texture")
        _taken(name)
        z = zipfile.ZipFile(io.BytesIO(fetch(f"https://ambientcg.com/get?file={ident}_2K-JPG.zip")))
        en.pack_material(_maps_from({n: z.read(n) for n in z.namelist() if n.lower().endswith(".jpg")}), name,
                         en.scans_dir())
        page = f"https://ambientcg.com/a/{ident}"
        _extra(name, {"meters": 2.0, "license": "CC0", "url": page})
        _credit(project_dir, name, ident, "ambientCG", "CC0", page)
        return f'materialul „{name}” (presupus 2 m pe repetare; altfel al treilea argument): scan("{name}")'
    if source == "sketchfab" and os.environ.get("VEDIT_SKETCHFAB_TOKEN"):
        h = {"Authorization": f"Token {os.environ['VEDIT_SKETCHFAB_TOKEN']}"}
        m = _req("GET", f"https://api.sketchfab.com/v3/models/{ident}")
        lic = _fine((m.get("license") or {}).get("label", "necunoscută"))
        d = _req("GET", f"https://api.sketchfab.com/v3/models/{ident}/download", h)
        if "glb" not in d:
            raise SourceError("modelul nu are .glb")
        res = _save_model(project_dir, name, fetch(d["glb"]["url"]))
        _credit(project_dir, name, m["name"], m["user"]["displayName"], lic, m["viewerUrl"])
        return res
    if source in ("sketchfab", "fab"):
        raise SourceError(f"{source} cere cont: deschide pagina în browser, descarcă .glb (sau .gltf), apoi assets3d_add "
                          "cu fișierul descărcat")
    raise SourceError(f"source: {', '.join(SOURCES)}")


def add(project_dir: Path, file: Path, name: str, title: str, author: str, lic: str, url: str) -> str:
    """Un fișier descărcat din browser (.glb, sau .zip cu .glb / .gltf / hărțile unui material)."""
    name, lic = _slug(name), _fine(lic)
    if not (title.strip() and lic.strip() and url.startswith("https://")):
        raise SourceError("title, license și url (pagina de unde e): obligatorii, pentru credit")
    if file.suffix.lower() == ".glb":
        res = _save_model(project_dir, name, file.read_bytes())
    elif file.suffix.lower() == ".zip":
        with zipfile.ZipFile(file) as z:        # se citește din arhivă, nu se dezarhivează pe disc
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIP:
                raise SourceError("arhiva e prea mare dezarhivată")
            names = z.namelist()
            glb = next((n for n in names if n.lower().endswith(".glb")), None)
            gltf = next((n for n in names if n.lower().endswith(".gltf")), None)
            if glb:
                res = _save_model(project_dir, name, z.read(glb))
            elif gltf:
                root = gltf.rsplit("/", 1)[0] + "/" if "/" in gltf else ""
                res = _save_model(project_dir, name, pack_glb(z.read(gltf), lambda u: z.read(root + u)))
            else:
                _taken(name)
                en.pack_material(_maps_from({n: z.read(n) for n in names
                                             if n.lower().endswith((".jpg", ".jpeg", ".png"))}), name, en.scans_dir())
                _extra(name, {"meters": 2.0, "license": lic, "url": url})
                res = f'materialul „{name}”: scan("{name}")'
    else:
        raise SourceError("fișier .glb sau .zip (la descărcare alege glTF / GLB, nu FBX sau USDZ)")
    _credit(project_dir, name, title, author, lic, url)
    return res
