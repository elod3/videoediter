"""Muchiile unui model .glb, pentru desenul tehnic din gd_reveal: doar unde se întâlnesc două fețe cu unghi între ele
sau unde se termină suprafața, nu diagonalele triunghiurilor. numpy: un model de 1,2 milioane de triunghiuri în câteva
secunde (în GDScript ar dura minute)."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

MOST = 60000        # panglici desenate: cele mai lungi muchii


def _read(j: dict, blob: bytes, i: int) -> np.ndarray:
    a = j["accessors"][i]
    v = j["bufferViews"][a["bufferView"]]
    kind = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    at, size = v.get("byteOffset", 0) + a.get("byteOffset", 0), np.dtype(kind).itemsize * n
    step = v.get("byteStride") or size
    raw = np.frombuffer(blob, np.uint8, step * (a["count"] - 1) + size, at)
    rows = np.lib.stride_tricks.as_strided(raw, (a["count"], size), (step, 1))
    return np.ascontiguousarray(rows).view(kind).reshape(a["count"], n)


def _local(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = r * np.array(node.get("scale", (1, 1, 1)))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def model_edges(path: Path, most: int = MOST) -> np.ndarray:
    """(n, 6) float32: capetele fiecărei muchii, în coordonatele scenei din fișier."""
    b = Path(path).read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    j, blob = json.loads(b[20:20 + n]), b[28 + n:]
    out: list[np.ndarray] = []

    def walk(i: int, up: np.ndarray) -> None:
        node = j["nodes"][i]
        m = up @ _local(node)
        for p in j["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            if p.get("mode", 4) == 4 and "bufferView" in j["accessors"][p["attributes"]["POSITION"]]:
                v = _read(j, blob, p["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3]
                f = _read(j, blob, p["indices"])[:, 0].astype(np.int64) if "indices" in p else np.arange(len(v))
                out.append(_sharp(v, f[:len(f) // 3 * 3].reshape(-1, 3)))
        for c in node.get("children", []):
            walk(c, m)

    for r in j["scenes"][j.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    e = np.concatenate(out) if out else np.zeros((0, 6))
    e = e[np.argsort(-np.linalg.norm(e[:, 3:] - e[:, :3], axis=1))[:most]]
    return e.astype("<f4")


def _sharp(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    _, first, same = np.unique(np.round(v, 3), axis=0, return_index=True, return_inverse=True)   # sudate la 1 mm
    v, f = v[first], same.reshape(-1)[f]
    nor = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    size = np.linalg.norm(nor, axis=1)
    f, nor = f[size > 1e-12], nor[size > 1e-12] / size[size > 1e-12, None]
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    nor = np.tile(nor, (3, 1))
    key = e[:, 0] * len(v) + e[:, 1]
    order = np.argsort(key, kind="stable")
    key, e, nor = key[order], e[order], nor[order]
    new = np.r_[True, key[1:] != key[:-1]] if len(key) else np.zeros(0, bool)
    start = np.flatnonzero(new)
    group = np.cumsum(new) - 1
    flat = np.abs((nor * nor[start][group]).sum(1)) > 0.94       # toate fețele de pe muchie sunt în același plan
    count = np.bincount(group, minlength=len(start))
    keep = (np.bincount(group, flat, minlength=len(start)) < count) | (count == 1)
    ends = e[start][keep]
    return np.concatenate([v[ends[:, 0]], v[ends[:, 1]]], axis=1)
