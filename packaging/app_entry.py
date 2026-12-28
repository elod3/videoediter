import os
import sys

if __name__ == "__main__":
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        # PyInstaller pune bibliotecile lui în față; ffmpeg-ul sistemului s-ar lega de ele și ar cădea
        old = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if old:
            os.environ["LD_LIBRARY_PATH"] = old
    if "--selftest" in sys.argv:      # rulat de CI pe fiecare sistem: pornește, randează un clip, iese cu 0
        os.environ["VEDIT_APP_MUTE"] = "1"
        from vedit.app.selftest import run

        sys.exit(run())
    from vedit.app.main import main

    main()
