"""EQ și Dynamics pe pistele mixerului. Aceleași filtre ffmpeg la redare (PyAV) și la export, deci același sunet.

Valorile stau în `Timeline.mix[pistă]`, lângă volum: „eq”, „gate”, „comp”, „lim” (pornit/oprit) și cifrele de mai jos.
Lanțul e înaintea faderului: pragurile nu se mută când schimbi volumul pistei."""
from __future__ import annotations

import math

PARAMS = {                                             # nume: (minim, maxim, implicit, etichetă)
    "eq_hp": (20, 1000, 20, "High Pass"), "eq_lp": (1000, 20000, 20000, "Low Pass"),
    "eq_lof": (30, 600, 100, "Low Freq"), "eq_log": (-18, 18, 0, "Low Gain"),
    "eq_1f": (80, 4000, 400, "Low Mid Freq"), "eq_1g": (-18, 18, 0, "Low Mid Gain"), "eq_1q": (.3, 10, 1, "Low Mid Q"),
    "eq_2f": (300, 12000, 2500, "High Mid Freq"), "eq_2g": (-18, 18, 0, "High Mid Gain"), "eq_2q": (.3, 10, 1, "High Mid Q"),
    "eq_hif": (1500, 16000, 8000, "High Freq"), "eq_hig": (-18, 18, 0, "High Gain"),
    "g_th": (-60, 0, -45, "Threshold"), "g_rng": (-60, 0, -24, "Range"),
    "c_th": (-50, 0, -18, "Threshold"), "c_ratio": (1, 20, 3, "Ratio"), "c_att": (.1, 200, 10, "Attack"), "c_rel": (10, 2000, 150, "Release"), "c_gain": (0, 24, 0, "Make Up"),
    "l_th": (-24, 0, -3, "Threshold"),
}
SWITCHES = ("eq", "gate", "comp", "lim")
RATE = 48000


def val(row: dict, k: str) -> float:
    lo, hi, d, _ = PARAMS[k]
    v = float(row.get(k, d))
    return min(max(v, lo), hi) if math.isfinite(v) else d


def lin(db: float) -> str:
    return f"{10 ** (db / 20):.6f}"


def bands(row: dict) -> list[tuple[str, float, float, float]]:
    """Benzile care schimbă ceva: (filtrul ffmpeg, frecvența, câștigul, Q)."""
    v = lambda k: val(row, "eq_" + k)  # noqa: E731
    out = [("highpass", v("hp"), 0, .707)] if v("hp") > 20.5 else []
    out += [("lowshelf", v("lof"), v("log"), .707)] if v("log") else []
    out += [("equalizer", v(f"{n}f"), v(f"{n}g"), v(f"{n}q")) for n in "12" if v(f"{n}g")]
    out += [("highshelf", v("hif"), v("hig"), .707)] if v("hig") else []
    return out + ([("lowpass", v("lp"), 0, .707)] if v("lp") < 19990 else [])


def chain(row: dict | None) -> str:
    """Lanțul de filtre al pistei, fără virgule la capete; gol = nimic pornit."""
    row, out = row or {}, []
    if row.get("eq"):
        for kind, f, g, q in bands(row):
            out.append(f"{kind}=f={f:.2f}:t=q:w={q:.3f}" + (f":g={g:.2f}" if kind not in ("highpass", "lowpass") else ""))
    if row.get("gate"):
        out.append(f"agate=threshold={lin(val(row, 'g_th'))}:range={lin(val(row, 'g_rng'))}:ratio=4:attack=5:release=180")
    if row.get("comp"):
        out.append(f"acompressor=threshold={lin(val(row, 'c_th'))}:ratio={val(row, 'c_ratio'):.2f}:attack={val(row, 'c_att'):.2f}:"
                   f"release={val(row, 'c_rel'):.1f}:makeup={lin(val(row, 'c_gain'))}")
    if row.get("lim"):
        out.append(f"alimiter=limit={lin(max(val(row, 'l_th'), -24))}:level=0:latency=1")
    return ",".join(out)


def response(row: dict, freqs):
    """Curba EQ-ului (dB) la frecvențele date: formulele biquad pe care le folosește și ffmpeg."""
    import numpy as np

    z = np.exp(-2j * np.pi * np.asarray(freqs, float) / RATE)
    out = np.zeros(len(z))
    for kind, f, g, q in bands(row):
        w = 2 * math.pi * min(f, RATE * .499) / RATE
        c, al, A = math.cos(w), math.sin(w) / (2 * q), 10 ** (g / 40)
        s = 2 * math.sqrt(A) * al
        b, a = {"highpass": (((1 + c) / 2, -1 - c, (1 + c) / 2), (1 + al, -2 * c, 1 - al)),
                "lowpass": (((1 - c) / 2, 1 - c, (1 - c) / 2), (1 + al, -2 * c, 1 - al)),
                "equalizer": ((1 + al * A, -2 * c, 1 - al * A), (1 + al / A, -2 * c, 1 - al / A)),
                "lowshelf": ((A * (A + 1 - (A - 1) * c + s), 2 * A * (A - 1 - (A + 1) * c), A * (A + 1 - (A - 1) * c - s)),
                             (A + 1 + (A - 1) * c + s, -2 * (A - 1 + (A + 1) * c), A + 1 + (A - 1) * c - s)),
                "highshelf": ((A * (A + 1 + (A - 1) * c + s), -2 * A * (A - 1 + (A + 1) * c), A * (A + 1 + (A - 1) * c - s)),
                              (A + 1 - (A - 1) * c + s, 2 * (A - 1 - (A + 1) * c), A + 1 - (A - 1) * c - s))}[kind]
        h = (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
        out += 20 * np.log10(np.maximum(np.abs(h), 1e-6))
    return out


def comp_out(row: dict, db: float) -> float:
    """Nivelul de ieșire (dB) pentru nivelul de intrare `db`, pentru graficul Dynamics."""
    if row.get("gate") and db < (th := val(row, "g_th")):
        db = max(th + (db - th) * 4, db + val(row, "g_rng"))
    if row.get("comp"):
        th = val(row, "c_th")
        db = (th + (db - th) / val(row, "c_ratio") if db > th else db) + val(row, "c_gain")
    return min(db, val(row, "l_th")) if row.get("lim") else db


class Stream:
    """Lanțul unei piste, cu starea ținută de la un bloc de sunet la altul."""

    def __init__(self, spec: str):
        import locale

        import av

        was = locale.setlocale(locale.LC_NUMERIC)
        if was != "C":                                   # filtrele citesc cifrele cu separatorul sistemului
            locale.setlocale(locale.LC_NUMERIC, "C")
        self.spec, self.g, self.pts = spec, av.filter.Graph(), 0
        last = self.src = self.g.add_abuffer(sample_rate=RATE, format="flt", layout="stereo")
        for item in [*spec.split(","), f"aformat=sample_fmts=flt:sample_rates={RATE}:channel_layouts=stereo"]:
            name, _, args = item.partition("=")
            n = self.g.add(name, args)
            last.link_to(n)
            last = n
        self.sink = self.g.add("abuffersink")
        last.link_to(self.sink)
        self.g.configure()
        if was != "C":
            locale.setlocale(locale.LC_NUMERIC, was)

    def run(self, x):
        """`x`: float32 (n, 2), în scara -1..1; ies tot n eșantioane."""
        import av
        import numpy as np

        f = av.AudioFrame.from_ndarray(np.ascontiguousarray(x, np.float32).reshape(1, -1), format="flt", layout="stereo")
        f.sample_rate, f.pts = RATE, self.pts
        self.pts += len(x)
        self.src.push(f)
        out = []
        while True:
            try:
                out.append(self.sink.pull().to_ndarray().reshape(-1, 2))
            except (av.error.BlockingIOError, av.error.EOFError):
                break
        y = np.concatenate(out) if out else np.zeros((0, 2), np.float32)
        return y[-len(x):] if len(y) >= len(x) else np.concatenate([np.zeros((len(x) - len(y), 2), np.float32), y])
