"""Tracker: urmărește ce e în fereastra nodului și mută fereastra odată cu el (poziție, mărime, rotație)."""
from __future__ import annotations

import math

import cv2
import numpy as np

from .. import grade

FEAT = dict(maxCorners=220, qualityLevel=.006, minDistance=4, blockSize=5)
LK = dict(winSize=(21, 21), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, .01))


def _points(gray, p, W, H):
    m = (grade.window(W, H, {**p, "w_soft": 0}) > .5).astype(np.uint8) * 255
    return cv2.goodFeaturesToTrack(gray, mask=m, **FEAT)


def step(a, b, pts):
    """Mișcarea dintre două cadre gri: (matricea 2×3, punctele rămase în al doilea). Mișcarea e a majorității punctelor."""
    if pts is None or len(pts) < 6:
        return None, None
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None, **LK)
    back, ok2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **LK)
    good = (ok[:, 0] == 1) & (ok2[:, 0] == 1) & (np.linalg.norm(back - pts, axis=2)[:, 0] < 1)      # dus-întors în același loc
    if good.sum() < 6:
        return None, None
    M, inl = cv2.estimateAffinePartial2D(pts[good], q[good], method=cv2.RANSAC, ransacReprojThreshold=1.5)
    if M is None or inl.sum() < max(6, good.sum() * .35):
        return None, None
    return M, q[good][inl[:, 0] == 1]


def follow(frames, p: dict, use=("pan", "tilt", "zoom", "rotate")):
    """`frames`: (timpul, imaginea RGB uint8), în ordinea urmăririi. Dă pe rând (timpul, {parametru: valoare});
    se oprește când pierde obiectul."""
    p, prev, pts = {k: v for k, v in p.items() if k.startswith("w_")}, None, None
    cur = {k: float(grade.val(p, k)) for k in ("w_x", "w_y", "w_w", "w_h", "w_rot")}
    for t, img in frames:
        H, W = img.shape[:2]
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        if prev is not None:
            M, pts = step(prev, g, pts)
            if M is None:
                return
            x, y = M @ (cur["w_x"] * W, cur["w_y"] * H, 1)
            s, a = math.hypot(M[0, 0], M[1, 0]), math.degrees(math.atan2(M[1, 0], M[0, 0]))
            if "pan" in use:
                cur["w_x"] = float(x / W)
            if "tilt" in use:
                cur["w_y"] = float(y / H)
            if "zoom" in use:
                cur["w_w"], cur["w_h"] = cur["w_w"] * s, cur["w_h"] * s
            if "rotate" in use:
                cur["w_rot"] += a
            if not (-.5 < cur["w_x"] < 1.5 and -.5 < cur["w_y"] < 1.5):
                return
        if pts is None or len(pts) < 60:
            new = _points(g, {**p, **cur}, W, H)
            pts = new if new is not None and (pts is None or len(new) > len(pts)) else pts
        prev = g
        yield t, dict(cur)


def rows(track: list[tuple[float, dict]], use, old: dict | None = None) -> dict[str, list[dict]]:
    """Keyframe-urile din urmărire. Cele vechi rămân în afara bucății urmărite."""
    names = [k for w, ks in (("pan", ["w_x"]), ("tilt", ["w_y"]), ("zoom", ["w_w", "w_h"]), ("rotate", ["w_rot"])) if w in use for k in ks]
    track = sorted(track, key=lambda r: r[0])
    a, b = track[0][0], track[-1][0]
    keep = {k: [r for r in (old or {}).get(k, []) if not a - 1e-3 <= r["t"] <= b + 1e-3] for k in names}
    room = max(890 - max(map(len, keep.values()), default=0), 2)
    every = max(1, math.ceil(len(track) / room))
    pick = track[::every] + ([track[-1]] if (len(track) - 1) % every else [])
    out = {}
    for k in names:
        s = grade.PARAMS[k]
        rs = [{"t": round(t, 3), "v": round(min(max(v[k], s["min"]), s["max"]), 5), "ease": "linear"} for t, v in pick]
        out[k] = sorted([*keep[k], *{r["t"]: r for r in rs}.values()], key=lambda r: r["t"])
    return out
