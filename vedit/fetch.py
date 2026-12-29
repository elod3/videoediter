"""Descărcarea modelelor: reia de unde a rămas când se întrerupe netul."""
from __future__ import annotations

import os
import time
import urllib.error
import urllib.request


def fetch(url: str, dst, tries: int = 5, progress=None) -> None:
    part = f"{dst}.dl"
    for k in range(tries):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        req = urllib.request.Request(url, headers={"User-Agent": "vedit"} | ({"Range": f"bytes={have}-"} if have else {}))
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (URL-uri fixe)
                more = r.status == 206
                want = int(r.headers.get("Content-Length") or 0) + (have if more else 0)
                with open(part, "ab" if more else "wb") as f:
                    while b := r.read(1 << 18):
                        f.write(b)
                        if progress:
                            progress(f.tell(), want)
            if want and os.path.getsize(part) < want:
                raise OSError("descărcarea s-a întrerupt")
            os.replace(part, dst)
            return
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 416:
                os.unlink(part)
            if k == tries - 1:
                raise
            time.sleep(1 + k)
