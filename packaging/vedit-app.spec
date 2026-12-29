# PyInstaller: `pyinstaller packaging/vedit-app.spec` pe FIECARE sistem (nu se poate construi .app sau .exe de pe Linux).
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

datas = collect_data_files("vedit", excludes=["**/sonniss_catalog.json.gz"])
datas += collect_data_files("vedit", include_py_files=True, includes=["motion/bl/*.py"])      # le rulează Blender, nu vedit
datas += [(os.path.join(os.path.dirname(SPECPATH), "skills"), "skills")]      # le citește agentul
libs = []
for name in ("faster_whisper", "ctranslate2", "onnxruntime", "piper_tts", "piper", "certifi"):      # subtitrări, voiceover, fețe: merg la oricine, fără pip
    try:
        datas += collect_data_files(name)
        libs += collect_dynamic_libs(name)
    except Exception:  # noqa: BLE001 - piper / piper_tts: există doar unul dintre nume
        pass
a = Analysis(
    ["app_entry.py"], pathex=[os.path.dirname(SPECPATH)], datas=datas, binaries=libs,
    hiddenimports=["faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "certifi", "piper", "piper_tts", "piper_tts.config", *collect_submodules("vedit.app"), *collect_submodules("mcp.server"), "vedit.mcp_server", "vedit.api.runners", "vedit.api.llm_runner", "OpenGL.platform.egl", "OpenGL.platform.glx", "OpenGL.platform.win32", "OpenGL.platform.darwin",
                   "OpenGL.arrays.numpymodule", "OpenGL.arrays.ctypesarrays"],
    excludes=["torch", "pyarrow", "pandas", "IPython", "pytest", "tkinter", "matplotlib", "pyannote", "PySide6.QtWebEngineCore",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtPdf"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8", None, "OPTION")],   # Windows: fișierele de proiect sunt UTF-8, nu cp1252
          exclude_binaries=True, name="vedit", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="vedit")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="vedit.app", bundle_identifier="ro.vedit.app", version="0.2.1",
                 info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "12.0"})
