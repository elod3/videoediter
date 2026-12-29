"""Poze citite și scrise prin Python: pe Windows, cv2.imread / imwrite nu deschid căi cu diacritice (C:\\Users\\Ștefan)."""
from __future__ import annotations

from pathlib import Path


def imread(path, flags: int = 1):
    import cv2
    import numpy as np

    try:
        raw = np.fromfile(str(path), np.uint8)
    except OSError:
        return None                     # ca în cv2: fără fișier, fără imagine
    return cv2.imdecode(raw, flags) if raw.size else None


def imwrite(path, img, params=()) -> bool:
    import cv2

    ok, raw = cv2.imencode(Path(path).suffix, img, list(params))
    if ok:
        raw.tofile(str(path))
    return ok
