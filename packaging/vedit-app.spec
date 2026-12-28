# PyInstaller: `pyinstaller packaging/vedit-app.spec` pe FIECARE sistem (nu se poate construi .app sau .exe de pe Linux).
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files("vedit", excludes=["**/sonniss_catalog.json.gz"])
a = Analysis(
    ["app_entry.py"], pathex=[os.path.dirname(SPECPATH)], datas=datas,
    hiddenimports=[*collect_submodules("vedit.app"), "OpenGL.platform.egl", "OpenGL.platform.glx", "OpenGL.platform.win32", "OpenGL.platform.darwin",
                   "OpenGL.arrays.numpymodule", "OpenGL.arrays.ctypesarrays"],
    excludes=["torch", "tkinter", "matplotlib", "pyannote", "faster_whisper", "piper", "onnxruntime", "tokenizers", "ctranslate2", "PySide6.QtWebEngineCore",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtPdf"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8", None, "OPTION")],   # Windows: fișierele de proiect sunt UTF-8, nu cp1252
          exclude_binaries=True, name="vedit", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="vedit")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="vedit.app", bundle_identifier="ro.vedit.app",
                 info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "12.0"})
