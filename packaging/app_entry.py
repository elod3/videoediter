import os
import sys

if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()      # altfel un proces ajutător al bibliotecilor ar deschide încă o fereastră vedit
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        # PyInstaller pune bibliotecile lui în față; ffmpeg-ul sistemului s-ar lega de ele și ar cădea
        old = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if old:
            os.environ["LD_LIBRARY_PATH"] = old
    if getattr(sys, "frozen", False):      # modelele de vorbire se descarcă prin https; pachetul nu vede certificatele sistemului
        import certifi

        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    if "--selftest" in sys.argv:      # rulat de CI pe fiecare sistem: pornește, randează un clip, iese cu 0
        os.environ["VEDIT_APP_MUTE"] = "1"
        from vedit.app.selftest import run

        sys.exit(run())
    if "--version" in sys.argv:       # updaterul: pornește versiunea nouă?
        import PySide6.QtWidgets  # noqa: F401

        import vedit.app.main

        if sys.stdout:
            print(vedit.__version__)
        sys.exit(0)
    if "--finish-update" in sys.argv:
        from pathlib import Path

        from vedit.app.update import finish

        i = sys.argv.index("--finish-update")
        sys.exit(finish(int(sys.argv[i + 1]), Path(sys.argv[i + 2])))
    if "--mcp" in sys.argv:           # aplicația împachetată e și serverul de unelte al agentului din panou
        from vedit.app.quiet import quiet_windows
        from vedit.mcp_server import main as mcp

        quiet_windows()
        sys.exit(mcp())
    from vedit.app.main import main

    main()
