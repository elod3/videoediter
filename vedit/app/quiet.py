"""Pe Windows, programele ajutătoare nu deschid ferestre de consolă."""
import sys


def quiet_windows():
    """Pe Windows, fiecare ffmpeg pornit dintr-o aplicație cu fereastră ar deschide o consolă neagră."""
    if sys.platform != "win32":
        return
    import subprocess

    base = subprocess.Popen.__init__

    def init(self, *a, **k):
        k["creationflags"] = k.get("creationflags", 0) | 0x08000000      # CREATE_NO_WINDOW
        base(self, *a, **k)

    subprocess.Popen.__init__ = init
