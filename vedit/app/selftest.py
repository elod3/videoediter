"""Proba aplicației împachetate, pe orice sistem: `vedit --selftest` creează un proiect, îl colorează și îl randează."""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path


def run() -> int:
    from .main import Main, _quiet_windows, make_app

    _quiet_windows()
    with tempfile.TemporaryDirectory(prefix="vedit probă ", ignore_cleanup_errors=True) as d:   # spațiu + diacritice
        os.environ["VEDIT_HOME"] = d
        log = Path(os.environ.get("VEDIT_SELFTEST_LOG", Path(d) / "log.txt"))
        try:
            from ..ff import run as ff
            from ..project import Project

            src = Path(d) / "sursă.mp4"
            ff(["-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=2", "-f", "lavfi", "-i", "sine=d=2", "-shortest",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)])
            p = Project("proba")
            p.add_asset(str(src))
            p.add_clip("a0", 0, 1.5)
            app = make_app()
            w = Main()
            w.show()
            w.open("proba")
            end = time.time() + 60
            while w.lib.pending and time.time() < end:
                app.processEvents()
                time.sleep(0.01)
            w.go("Color")
            w.color.change({"sat": 70, "contrast": 1.2, "w_shape": "circle"}, True)
            end = time.time() + 2
            while time.time() < end:
                app.processEvents()
                time.sleep(0.01)
            gl = w.cv.view.gl_error or "OpenGL ok"
            assert w.color.base is not None and w.color.base.any(), "viewerul n-a primit niciun cadru"
            r = Project("proba").render(preview=True, name="proba")
            assert Path(r["path"]).stat().st_size > 1000
            w.close()
            log.write_text(f"OK {sys.platform} · {gl}\n", encoding="utf-8")
            return 0
        except Exception:  # noqa: BLE001 - motivul merge în jurnal: aplicația n-are consolă
            import traceback

            log.write_text(traceback.format_exc(), encoding="utf-8")
            return 1
