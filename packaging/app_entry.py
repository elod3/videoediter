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
    if "--mcp" in sys.argv:           # aplicația împachetată e și serverul de unelte al agentului din panou
        from vedit.mcp_server import main as mcp

        sys.exit(mcp())
    from vedit.app.main import main

    main()
