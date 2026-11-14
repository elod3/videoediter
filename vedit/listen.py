"""Motorul de ascultare: agentul (care nu aude) află ce e într-un fișier audio, în text și cifre de montaj.

Ce scoate, pentru o piesă, un efect sonor sau o voce (skill `sound-listen`, surse și licențe în
`skills/sound-listen/references/research.md`):
- muzică: tempo, bătăi și downbeat-uri (Beat This!, CPJKU, MIT), structura pe măsuri (intro / vers / refren /
  drop / break / bridge / outro, estimate din auto-similaritate + energie), momentele (drop, build, pauze),
  curba de tărie (EBU R128, prin ffmpeg), tonalitatea (profilurile Krumhansl-Kessler), etichete de instrumente /
  gen / stare (AST pe AudioSet, BSD-3) plus starea după CLAP, vocea cântată în timp, punctele de tăiere curată;
- efecte sonore: ce sunt (AST + vocabularul vedit prin CLAP), vârful și atacul, lungimea audibilă, coada,
  benzile de frecvență și dacă se aude pe telefon;
- căutare după sens în biblioteca de sfx și de muzică: CLAP (LAION larger_clap_general, Apache-2.0), text → audio
  sau audio → audio.

Totul pe CPU, prin onnxruntime (fără torch). Modelele se descarcă o dată, cu sha256 fixat, în
VEDIT_HOME/.models/listen/<model>/ (sau VEDIT_LISTEN_MODELS = un director cu aceleași subdirectoare).
Analizele se țin în VEDIT_HOME/.listen/<hash fișier>.json, deci același fișier nu se analizează de două ori.

  vedit-listen describe <fișier>       descrierea unui fișier
  vedit-listen index                   indexul CLAP al bibliotecii (sfx + muzică)
  vedit-listen search "metal door slam" [--scope sfx|music|all]
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

ANALYSIS_VERSION = 2      # schimbă-l când se schimbă analiza: rezultatele vechi din cache se refac
INDEX_VERSION = 1         # la fel pentru indexul CLAP al bibliotecii

HF = "https://huggingface.co"
CLAP_REV = "Xenova/larger_clap_general/resolve/d78c3994912c441f0151a5cc44d86f6b7bf4c861"
AST_REV = "Xenova/ast-finetuned-audioset-10-10-0.4593/resolve/249a1fbf0286b40e7f1ed687a8ae396997bf7dc6"
BEAT_REV = "musetric/beat-this-onnx/resolve/25308706dda545c0d5950065bb0604ad71bcf1f5"
MODELS = {  # model: {nume local: (url, sha256)}; mărimi: clap 207 MB, ast 91 MB, beat_this 191 MB
    "clap": {
        "audio.onnx": (f"{CLAP_REV}/onnx/audio_model_quantized.onnx",
                       "320b831d0043d36aa8cfad0f36b64b7c597fa9ff01a5a9b505e37632923cf9ac"),
        "text.onnx": (f"{CLAP_REV}/onnx/text_model_quantized.onnx",
                      "045614ce697750cf8876cb965ebfad3ef2d0ae7900dda897d7569f7be86521cd"),
        "tokenizer.json": (f"{CLAP_REV}/tokenizer.json",
                           "dc239041d98de27ffc3975473a1a23e3db4c937b23c138c38bbc66588bd247e5"),
    },
    "ast": {
        "model.onnx": (f"{AST_REV}/onnx/model_quantized.onnx",
                       "807d244b58a30eaa89f0a721fb841619c696857aabe4eac93769bd0b61497f61"),
        "config.json": (f"{AST_REV}/config.json", "49d0dce922da23685787c73a874d9b1ffa97297f8cc4dc0a4e8bef219725e44d"),
    },
    "beat_this": {
        "beat_this.onnx": (f"{BEAT_REV}/beat_this.onnx",
                           "1337dc6c21257ed6b803418efc320df42b5d8eb296ef16648ef60457cd4b9e55"),
        "mel-filterbank.bin": (f"{BEAT_REV}/mel-filterbank.bin",
                               "1ee975d96f44ccf2c3bfe37825c1c1f0b089f5703c7a12a84b1f0a3bce004533"),
    },
}


class ListenError(RuntimeError):
    pass


# ============================================================== modele: descărcare, sesiuni
def _home() -> Path:
    from .project import home

    return home()


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def model_dir(name: str, download: bool = True) -> Path:
    """Directorul cu fișierele modelului; le descarcă (o dată, sha256 verificat) dacă lipsesc."""
    files = MODELS[name]
    env = os.environ.get("VEDIT_LISTEN_MODELS")
    d = (Path(env).expanduser() if env else _home() / ".models" / "listen") / name
    missing = [n for n in files if not (d / n).exists()]
    if not missing:
        return d
    if env or not download or os.environ.get("VEDIT_LISTEN_OFFLINE"):
        raise ListenError(f"modelul {name}: lipsesc {', '.join(missing)} în {d}")
    d.mkdir(parents=True, exist_ok=True)
    for n in missing:
        url, sha = files[n]
        tmp = d / f".{n}.part"
        try:
            urllib.request.urlretrieve(f"{HF}/{url}", tmp)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise ListenError(f"nu pot descărca modelul {name} ({e}); pune fișierele în {d}") from e
        if _sha(tmp) != sha:  # fișierul fixat s-a schimbat sau descărcarea e coruptă: nu-l folosim
            tmp.unlink(missing_ok=True)
            raise ListenError(f"modelul {name}/{n}: sha256 diferit de cel fixat; nu-l folosesc")
        tmp.replace(d / n)
    return d


def available(name: str) -> bool:
    try:
        model_dir(name, download=False)
        return True
    except ListenError:
        return False


_SESS: dict[str, object] = {}


def _session(key: str, path: Path):
    if key not in _SESS:
        try:
            import onnxruntime as ort
        except ImportError as e:
            raise ListenError("lipsește onnxruntime (pip install -e '.[reframe]')") from e
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        threads = int(os.environ.get("VEDIT_LISTEN_THREADS", "0") or 0)
        if threads:
            opts.intra_op_num_threads = threads
        _SESS[key] = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
    return _SESS[key]


# ============================================================== audio
def load(path: str, sr: int, start: float = 0.0, duration: float | None = None) -> np.ndarray:
    """Mono la `sr`, ca media canalelor (nu rematricea lui ffmpeg -ac 1, care e cu √2 mai tare)."""
    from .ff import ffmpeg_bin

    args = [ffmpeg_bin(), "-hide_banner", "-nostdin", "-loglevel", "error"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    if duration:
        args += ["-t", f"{duration:.3f}"]
    args += ["-i", str(path), "-map", "0:a:0", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"]
    r = subprocess.run(args, capture_output=True, check=False)
    if r.returncode != 0:
        raise ListenError(f"nu pot decoda audio din {Path(path).name}: {r.stderr.decode(errors='replace')[-200:]}")
    x = np.frombuffer(r.stdout, np.float32)
    return x[: len(x) // 2 * 2].reshape(-1, 2).mean(1)


def _frames(y: np.ndarray, n_fft: int, hop: int, center: bool = True) -> np.ndarray:
    if center:
        y = np.pad(y, (n_fft // 2, n_fft // 2), mode="reflect" if len(y) > n_fft // 2 else "constant")
    if len(y) < n_fft:
        y = np.pad(y, (0, n_fft - len(y)))
    n = 1 + (len(y) - n_fft) // hop
    st = y.strides[0]
    return np.lib.stride_tricks.as_strided(y, (n, n_fft), (hop * st, st), writeable=False)


def _power(y: np.ndarray, n_fft: int, hop: int, window: np.ndarray, center: bool = True,
           chunk: int = 2048) -> np.ndarray:
    fr = _frames(y.astype(np.float32), n_fft, hop, center)
    out = np.empty((len(fr), n_fft // 2 + 1), np.float32)
    for i in range(0, len(fr), chunk):  # pe bucăți: o piesă de 4 min nu ține tot STFT-ul complex în RAM
        out[i:i + chunk] = np.abs(np.fft.rfft(fr[i:i + chunk] * window, axis=1)) ** 2
    return out


def _hann(n: int) -> np.ndarray:  # periodic (ca torch.hann_window / transformers window_function)
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)).astype(np.float32)


# ---------------------------------------------------------- CLAP: spectrograma (ClapFeatureExtractor, fără fusion)
CLAP_SR, CLAP_LEN = 48000, 480000


def _mel_slaney(n_freq: int, n_mels: int, fmin: float, fmax: float, sr: int) -> np.ndarray:
    """Banca de filtre mel Slaney cu normalizare Slaney (librosa / transformers.mel_filter_bank)."""
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel, logstep = min_log_hz / f_sp, math.log(6.4) / 27.0

    def hz2mel(f):
        f = np.asarray(f, float)
        return np.where(f >= min_log_hz, min_log_mel + np.log(np.maximum(f, 1e-9) / min_log_hz) / logstep, f / f_sp)

    def mel2hz(m):
        m = np.asarray(m, float)
        return np.where(m >= min_log_mel, min_log_hz * np.exp(logstep * (m - min_log_mel)), f_sp * m)

    fft_f = np.linspace(0, sr // 2, n_freq)
    pts = mel2hz(np.linspace(hz2mel(fmin), hz2mel(fmax), n_mels + 2))
    diff = np.diff(pts)
    slopes = pts[None, :] - fft_f[:, None]
    down, up = -slopes[:, :-2] / diff[:-1], slopes[:, 2:] / diff[1:]
    fb = np.maximum(0, np.minimum(down, up))
    fb *= 2.0 / (pts[2:n_mels + 2] - pts[:n_mels])
    return fb.astype(np.float32)          # n_freq x n_mels


_CLAP_FB = None


def clap_features(chunk: np.ndarray) -> np.ndarray:
    """Un clip de 10 s la 48 kHz (repeatpad dacă e mai scurt) → [1, 1001, 64] log-mel în dB."""
    global _CLAP_FB
    if _CLAP_FB is None:
        _CLAP_FB = _mel_slaney(513, 64, 50, 14000, CLAP_SR)
    x = chunk[:CLAP_LEN]
    if 0 < len(x) < CLAP_LEN:
        x = np.tile(x, CLAP_LEN // len(x))
    x = np.pad(x, (0, CLAP_LEN - len(x)))
    mel = _power(x, 1024, 480, _hann(1024)) @ _CLAP_FB
    return (10 * np.log10(np.maximum(mel, 1e-10)))[None].astype(np.float32)


def clap_windows(y48: np.ndarray, hop_s: float = 10.0, max_windows: int = 0) -> tuple[list[float], list[np.ndarray]]:
    """Ferestre de 10 s (începuturile în secunde). Sub 10 s: o singură fereastră (repetată până la 10 s)."""
    n = len(y48)
    if n <= CLAP_LEN:
        return [0.0], [y48]
    hop = int(hop_s * CLAP_SR)
    starts = list(range(0, n - CLAP_LEN + 1, hop))
    if n - starts[-1] - CLAP_LEN > CLAP_SR * 2:   # coada de peste 2 s are fereastra ei, aliniată la final
        starts.append(n - CLAP_LEN)
    if max_windows and len(starts) > max_windows:
        idx = np.linspace(0, len(starts) - 1, max_windows).round().astype(int)
        starts = [starts[i] for i in idx]
    return [s / CLAP_SR for s in starts], [y48[s:s + CLAP_LEN] for s in starts]


def _norm(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)


def clap_audio(chunks: list[np.ndarray]) -> np.ndarray:
    s = _session("clap_audio", model_dir("clap") / "audio.onnx")
    out = [s.run(None, {"input_features": clap_features(c)[None]})[0] for c in chunks]
    return _norm(np.concatenate(out)).astype(np.float32)


def _clap_tok():
    if "clap_tok" not in _SESS:
        try:
            from tokenizers import Tokenizer
        except ImportError as e:
            raise ListenError("lipsește pachetul tokenizers (pip install -e '.[reframe]')") from e
        tok = Tokenizer.from_file(str(model_dir("clap") / "tokenizer.json"))
        tok.enable_truncation(77)
        _SESS["clap_tok"] = tok
    return _SESS["clap_tok"]


_TEXT_CACHE: dict[str, np.ndarray] = {}


def clap_text(texts: list[str]) -> np.ndarray:
    """Vectorii textelor. Câte unul pe rând: graful exportat nu are attention_mask, deci completarea ar conta."""
    tok = _clap_tok()
    s = _session("clap_text", model_dir("clap") / "text.onnx")
    out = []
    for t in texts:
        k = t.strip().lower()
        if k not in _TEXT_CACHE:
            ids = np.array([tok.encode(k).ids], np.int64)
            _TEXT_CACHE[k] = _norm(s.run(None, {"input_ids": ids})[0])[0]
        out.append(_TEXT_CACHE[k])
    return np.stack(out).astype(np.float32)


# ---------------------------------------------------------- AST (AudioSet, 527 etichete): fbank Kaldi
AST_SR, AST_FRAMES = 16000, 1024
AST_MAX = 30          # ~0,85 s pe fereastră pe un i5 cu Iris Xe
AST_MEAN, AST_STD = -4.2677393, 4.5689974
_AST_FB = None


def _mel_kaldi(n_fft: int = 512, n_mels: int = 128, sr: int = AST_SR, lo: float = 20.0, hi: float = 8000.0):
    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f, float) / 700.0)

    pts = np.linspace(mel(lo), mel(hi), n_mels + 2)
    fft_mel = mel(np.arange(n_fft // 2 + 1) * sr / n_fft)
    fb = np.zeros((n_fft // 2 + 1, n_mels))
    for i in range(n_mels):
        l, c, r = pts[i], pts[i + 1], pts[i + 2]
        fb[:, i] = np.maximum(0, np.minimum((fft_mel - l) / (c - l), (r - fft_mel) / (r - c)))
    fb[-1] = 0  # Kaldi nu folosește bin-ul Nyquist
    return fb.astype(np.float32)


def ast_features(y16: np.ndarray) -> np.ndarray:
    """Fbank Kaldi (25 ms / 10 ms, hanning, preemfază 0,97, fără DC, 128 mel, log), 1024 cadre, normalizat."""
    global _AST_FB
    if _AST_FB is None:
        _AST_FB = _mel_kaldi()
    y = y16.astype(np.float32)
    if len(y) < 400:
        y = np.pad(y, (0, 400 - len(y)))
    fr = np.array(_frames(y, 400, 160, center=False), np.float32)
    fr -= fr.mean(1, keepdims=True)
    fr[:, 1:] -= 0.97 * fr[:, :-1].copy()
    fr[:, 0] *= 1 - 0.97
    fr *= np.hanning(400).astype(np.float32)
    spec = np.abs(np.fft.rfft(fr, n=512, axis=1)) ** 2
    fbank = np.log(np.maximum(spec @ _AST_FB, np.finfo(np.float32).eps))
    out = np.zeros((AST_FRAMES, 128), np.float32)  # completarea e 0 (ca ASTFeatureExtractor), înainte de normalizare
    n = min(AST_FRAMES, len(fbank))
    out[:n] = fbank[:n]
    return ((out - AST_MEAN) / (AST_STD * 2))[None].astype(np.float32)


def ast_labels() -> list[str]:
    if "ast_labels" not in _SESS:
        cfg = json.loads((model_dir("ast") / "config.json").read_text())
        _SESS["ast_labels"] = [cfg["id2label"][str(i)] for i in range(len(cfg["id2label"]))]
    return _SESS["ast_labels"]


def ast_probs(chunks16: list[np.ndarray]) -> np.ndarray:
    s = _session("ast", model_dir("ast") / "model.onnx")
    out = [s.run(None, {"input_values": ast_features(c)})[0][0] for c in chunks16]
    return (1 / (1 + np.exp(-np.stack(out)))).astype(np.float32)   # sigmoid: etichete independente (multi-label)


# indicii din ontologia AudioSet (ordinea din config): grupurile folosite în rezumat
SPEECH_IX = [0, 1, 2, 3, 4, 5, 7]
SING_IX = [27, 28, 32, 33, 34, 35, 36, 254, 255]
MUSIC_IX = 137
INSTR = range(138, 216)
GENRE = range(216, 276)
MOOD = range(276, 283)
GENERIC = {137, 138, 139, 152, 161, 164, 184, 185, 189, 195, 254, 264, 265, 266, 267, 500, 504, 506, 507, 508, 511}


# ---------------------------------------------------------- Beat This! (bătăi + downbeat-uri)
BT_SR, BT_HOP, BT_FPS, BT_CHUNK, BT_BORDER = 22050, 441, 50.0, 1500, 6


def beat_this_logmel(y22: np.ndarray) -> np.ndarray:
    """STFT 1024 / hop 441, Hann periodic, centrat cu reflect, |X|/√1024, mel-ul torchaudio, log1p(1000·x)."""
    if "bt_fb" not in _SESS:
        raw = np.fromfile(model_dir("beat_this") / "mel-filterbank.bin", np.float32)
        _SESS["bt_fb"] = raw.reshape(513, 128)
    mag = np.sqrt(_power(y22, 1024, BT_HOP, _hann(1024))) / math.sqrt(1024)
    return np.log1p(1000 * (mag @ _SESS["bt_fb"])).astype(np.float32)


def beat_this(y22: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Logit-urile pe cadre (50 fps), cu ferestrele de 1500 cadre și marginile de 6 ale referinței (keep_first)."""
    s = _session("beat_this", model_dir("beat_this") / "beat_this.onnx")
    spect = beat_this_logmel(y22)
    n = len(spect)
    step = BT_CHUNK - 2 * BT_BORDER
    starts = list(range(-BT_BORDER, n - BT_BORDER, step))
    if n > step:
        starts[-1] = n - (BT_CHUNK - BT_BORDER)
    beat = np.full(n, -1000.0, np.float32)
    down = np.full(n, -1000.0, np.float32)
    for st in reversed(starts):  # invers: ferestrele de la început le suprascriu pe cele de după (keep_first)
        lo, hi = max(st, 0), min(st + BT_CHUNK, n)
        win = np.zeros((BT_CHUNK, 128), np.float32)
        win[lo - st: hi - st] = spect[lo:hi]
        b, d = s.run(None, {"spect": win[None]})
        a, z = st + BT_BORDER, min(st + BT_CHUNK - BT_BORDER, n)
        if z > max(a, 0):
            beat[max(a, 0):z] = b[0][BT_BORDER + max(a, 0) - a: BT_BORDER + z - a]
            down[max(a, 0):z] = d[0][BT_BORDER + max(a, 0) - a: BT_BORDER + z - a]
    return beat, down


def _peaks(logits: np.ndarray, kernel: int = 7) -> np.ndarray:
    """Postprocesarea `minimal` din beat_this: maxime locale (±3 cadre) cu logit > 0, vecinii lipiți uniți."""
    if not len(logits):
        return np.array([])
    pad = np.pad(logits, kernel // 2, constant_values=-np.inf)
    mx = np.lib.stride_tricks.sliding_window_view(pad, kernel).max(1)
    idx = np.flatnonzero((logits == mx) & (logits > 0))
    out, grp = [], []
    for i in idx:
        if grp and i - grp[-1] > 1:
            out.append(np.mean(grp))
            grp = []
        grp.append(i)
    if grp:
        out.append(np.mean(grp))
    return np.array(out) / BT_FPS


def track_beats(y22: np.ndarray) -> dict:
    """Bătăile, downbeat-urile (lipite de cea mai apropiată bătaie), tempo-ul și măsura."""
    bl, dl = beat_this(y22)
    beats = _peaks(bl)
    downs = _peaks(dl)
    if len(beats) and len(downs):
        downs = np.unique(beats[np.abs(beats[None, :] - downs[:, None]).argmin(1)])
        if len(beats) > 3 and len(downs) > 1:  # două downbeat-uri la mai puțin de 1,5 bătăi: rămâne cel de-al doilea
            ibi = float(np.median(np.diff(beats)))
            keep = np.r_[np.diff(downs) >= 1.5 * ibi, True]
            downs = downs[keep]
    return _rhythm(beats, downs, method="beat_this")


def _rhythm(beats: np.ndarray, downs: np.ndarray, method: str) -> dict:
    bpm, meter, stab = 0.0, 0, 0.0
    if len(beats) > 3:
        ibi = np.diff(beats)
        med = float(np.median(ibi))
        bpm = 60.0 / med
        stab = float(np.mean(np.abs(ibi - med) < 0.08 * med))   # partea intervalelor la ±8% de mediană
        if len(beats) > 16:  # tempo fin: panta pe porțiunea stabilă
            ok = np.abs(ibi - med) < 0.08 * med
            if ok.sum() > 8:
                bpm = 60.0 / float(np.mean(ibi[ok]))
    if len(downs) > 2 and len(beats):
        pos = np.searchsorted(beats, downs - 1e-6)
        per = np.diff(pos)
        per = per[(per >= 2) & (per <= 7)]
        if len(per):
            meter = int(np.bincount(per).argmax())
    return {"method": method, "bpm": round(bpm, 2), "meter": meter, "stability": round(stab, 2),
            "beats": [round(float(b), 3) for b in beats], "downbeats": [round(float(d), 3) for d in downs]}


def fallback_beats(path: str, start: float, duration: float | None) -> dict:
    from . import beats as bmod

    b = bmod.detect(path, start, duration)
    return _rhythm(np.array(b.beats) - start, np.array(b.downbeats) - start, method="numpy (fără Beat This!)")


# ---------------------------------------------------------- tărie (EBU R128 prin ffmpeg), spectru, tonalitate
def loudness(path: str, start: float = 0.0, duration: float | None = None) -> dict:
    """Momentary (400 ms) la 0,1 s, short-term (3 s), integrat și LRA, din filtrul ebur128 al lui ffmpeg."""
    from .ff import ffmpeg_bin

    args = [ffmpeg_bin(), "-hide_banner", "-nostdin", "-loglevel", "error"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    if duration:
        args += ["-t", f"{duration:.3f}"]
    args += ["-i", str(path), "-map", "0:a:0", "-af", "ebur128=metadata=1,ametadata=print:file=-", "-f", "null", "-"]
    r = subprocess.run(args, capture_output=True, text=True, check=False)
    m, s, integ, lra = [], [], -70.0, 0.0
    for line in r.stdout.splitlines():
        if line.startswith("lavfi.r128.M="):
            m.append(float(line[13:]))
        elif line.startswith("lavfi.r128.S="):
            s.append(float(line[13:]))
        elif line.startswith("lavfi.r128.I="):
            integ = float(line[13:])
        elif line.startswith("lavfi.r128.LRA="):
            lra = float(line[15:])
    return {"step": 0.1, "M": np.clip(np.array(m), -70, 10).round(1).tolist(),
            "S": np.clip(np.array(s), -70, 10).round(1).tolist(), "I": round(integ, 1), "LRA": round(lra, 1)}


BANDS = [("sub", 20, 60), ("bas", 60, 250), ("medii", 250, 2000), ("prezență", 2000, 5000), ("înalte", 5000, 10000),
         ("aer", 10000, 20000)]


def spectrum(y: np.ndarray, sr: int) -> dict:
    """Partea din energie pe benzi, centroidul, frecvența sub care stă 85% din energie și partea de peste 300 Hz
    (ce ajunge pe difuzorul unui telefon)."""
    if len(y) < 256:
        return {"bands": {b[0]: 0.0 for b in BANDS}, "centroid": 0, "rolloff": 0, "phone": 0.0}
    p = _power(y, 4096 if len(y) >= 4096 else 256, 1024 if len(y) >= 4096 else 64,
               _hann(4096 if len(y) >= 4096 else 256)).sum(0)
    f = np.linspace(0, sr / 2, len(p))
    tot = float(p[f >= 20].sum()) or 1e-12
    bands = {n: round(float(p[(f >= lo) & (f < hi)].sum()) / tot, 3) for n, lo, hi in BANDS}
    cum = np.cumsum(p) / max(p.sum(), 1e-12)
    return {"bands": bands, "centroid": int(float((p * f).sum() / max(p.sum(), 1e-12))),
            "rolloff": int(f[min(int(np.searchsorted(cum, 0.85)), len(f) - 1)]),
            "phone": round(float(p[f >= 300].sum()) / tot, 3)}


NOTES = ["Do", "Do#", "Re", "Mi♭", "Mi", "Fa", "Fa#", "Sol", "La♭", "La", "Si♭", "Si"]
NOTES_EN = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# profilurile Krumhansl-Kessler (1982): cât de „potrivită” e fiecare treaptă într-o tonalitate
KK_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def chroma(y22: np.ndarray, sr: int = 22050, hop: int = 2048) -> np.ndarray:
    """Cromagrama (12 x cadre) din STFT 8192, 55 Hz - 2 kHz, magnitudine comprimată; cadre de ~93 ms."""
    n_fft = 8192
    p = np.sqrt(_power(y22, n_fft, hop, _hann(n_fft)))
    f = np.fft.rfftfreq(n_fft, 1 / sr)
    ok = (f >= 55) & (f <= 2000)
    pc = (np.round(12 * np.log2(f[ok] / 261.6256)) % 12).astype(int)
    m = np.zeros((12, ok.sum()), np.float32)
    m[pc, np.arange(ok.sum())] = 1
    c = m @ np.log1p(10 * p[:, ok]).T
    return c / np.maximum(c.max(0, keepdims=True), 1e-9)


def key_estimate(ch: np.ndarray) -> dict:
    prof = ch.mean(1)
    if prof.max() <= 0:
        return {}
    scores = []
    for k in range(12):
        for mode, tpl in (("major", KK_MAJ), ("minor", KK_MIN)):
            scores.append((float(np.corrcoef(prof, np.roll(tpl, k))[0, 1]), k, mode))
    scores.sort(reverse=True)
    r, k, mode = scores[0]
    gap = r - scores[1][0]
    # relativa (La minor / Do major) e aproape mereu a doua: încrederea se judecă față de prima tonalitate ne-relativă
    rel = (k + (3 if mode == "minor" else 9)) % 12
    other = next(s for s in scores[1:] if not (s[1] == rel and s[2] != mode))
    conf = "mare" if r > 0.75 and r - other[0] > 0.12 else "medie" if r > 0.6 else "mică"
    return {"key": f"{NOTES[k]} {mode}", "key_en": f"{NOTES_EN[k]}{'m' if mode == 'minor' else ''}", "r": round(r, 2),
            "gap": round(gap, 3), "confidence": conf}


# ============================================================== structura muzicală
def _bar_bounds(downs: list[float], beats: list[float], dur: float, meter: int) -> list[float]:
    """Începuturile măsurilor; fără downbeat-uri: câte 4 bătăi; fără bătăi: câte 2 s."""
    if len(downs) >= 4:
        b = list(downs)
    elif len(beats) >= 8:
        b = list(beats[:: meter or 4])
    else:
        b = list(np.arange(0, dur, 2.0))
    if b and b[0] > 0.5:
        b = [0.0] + b
    return [x for x in b if x < dur - 0.25] + [dur]


def _bar_features(y22: np.ndarray, sr: int, bounds: list[float], ch: np.ndarray, ch_hop: int,
                  mom: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pe fiecare măsură: timbrul (MFCC 1-12 din log-mel), armonia (cromă medie), tăria (LUFS momentary)."""
    n_fft, hop = 2048, 1024
    p = _power(y22, n_fft, hop, _hann(n_fft))
    fb = _mel_slaney(n_fft // 2 + 1, 40, 30, 10000, sr)
    lm = np.log10(p @ fb + 1e-8)
    k = np.arange(40)
    dct = np.cos(np.pi / 40 * (k[None, :] + 0.5) * np.arange(13)[:, None])
    mf = lm @ dct.T                                               # cadre x 13
    tim, har, loud = [], [], []
    for a, b in zip(bounds[:-1], bounds[1:]):
        i0, i1 = int(a * sr / hop), max(int(a * sr / hop) + 1, int(b * sr / hop))
        tim.append(mf[i0:i1, 1:].mean(0) if i1 <= len(mf) and i0 < len(mf) else np.zeros(12))
        j0, j1 = int(a * sr / ch_hop), max(int(a * sr / ch_hop) + 1, int(b * sr / ch_hop))
        har.append(ch[:, j0:j1].mean(1) if j0 < ch.shape[1] else np.zeros(12))
        m0, m1 = int(a * 10), max(int(a * 10) + 1, int(b * 10))
        seg = mom[min(m0, max(len(mom) - 1, 0)):m1]
        loud.append(_bar_lufs(seg) if len(seg) else -70.0)
    return np.nan_to_num(np.array(tim)), np.nan_to_num(np.array(har)), np.array(loud)


def _novelty(feat: np.ndarray, half: int = 4) -> np.ndarray:
    """Nouitatea Foote (2000): nucleu tablă de șah cu fereastră gaussiană pe matricea de auto-similaritate."""
    n = len(feat)
    if n < 2 * half + 1:
        return np.zeros(n)
    f = _norm(feat - feat.mean(0))
    S = f @ f.T
    g = np.exp(-0.5 * (np.linspace(-1.5, 1.5, 2 * half)) ** 2)
    K = np.outer(g, g) * np.sign(np.outer(np.r_[-np.ones(half), np.ones(half)], np.r_[-np.ones(half), np.ones(half)]))
    Sp = np.pad(S, half, mode="edge")
    nov = np.array([(Sp[i:i + 2 * half, i:i + 2 * half] * K).sum() for i in range(n)])
    return np.maximum(nov, 0) / (np.abs(K).sum() or 1)


def structure(bounds: list[float], tim: np.ndarray, har: np.ndarray, loud: np.ndarray, min_bars: int = 4) -> list[dict]:
    """Granițele de secțiune pe măsuri: nouitatea Foote pe două scări (4 și 8 măsuri) peste timbru + armonie +
    tărie, plus salturile de tărie. Secțiunile vecine din același grup și cu aceeași tărie se unesc."""
    nb = len(loud)
    if nb < 2 * min_bars:
        return [{"t0": round(bounds[0], 2), "t1": round(bounds[-1], 2), "bars": nb, "label": "piesă", "group": "A",
                 "lufs": round(float(np.max(loud)) if nb else -70.0, 1)}]
    z = lambda a: (a - a.mean(0)) / (a.std(0) + 1e-6)  # noqa: E731
    feat = np.hstack([z(tim), 1.5 * z(har), 2.0 * z(loud[:, None])])
    nov = _novelty(feat, half=4) + (_novelty(feat, half=8) if nb >= 24 else 0)
    jump = np.zeros(nb)
    for i in range(2, nb - 1):  # saltul de tărie dintre cele 2 măsuri de dinainte și cele 2 de după
        jump[i] = abs(np.mean(loud[i:i + 2]) - np.mean(loud[i - 2:i]))
    score = nov / (nov.max() + 1e-9) + np.clip((jump - 2) / 6.0, 0, 1)
    thr = float(np.mean(score) + 1.0 * np.std(score))
    cand = [i for i in range(min_bars, nb - min_bars + 1)
            if score[i] >= thr and score[i] == score[max(0, i - 2): i + 3].max()]
    # cele mai puternice întâi; preferință pentru multiplii de 4 măsuri (frazele)
    cand.sort(key=lambda i: -(score[i] + 0.1 * (i % 4 == 0)))
    cuts: list[int] = []
    for i in cand:
        if all(abs(i - c) >= min_bars for c in cuts):
            cuts.append(i)
    edges = [0, *sorted(cuts), nb]
    secs = _sections(edges, bounds, feat, loud)
    # unirea: aceeași grupă și diferență de tărie sub 2,5 dB
    merged = [edges[0]]
    for k in range(1, len(edges) - 1):
        if not (secs[k - 1]["group"] == secs[k]["group"] and abs(secs[k - 1]["lufs"] - secs[k]["lufs"]) < 2.5):
            merged.append(edges[k])
    merged.append(nb)
    if merged != edges:
        secs = _sections(merged, bounds, feat, loud)
    _label(secs)
    for s in secs:
        s.pop("_v", None)
    return secs


def _bar_lufs(lu: np.ndarray) -> float:
    lu = lu[np.isfinite(lu)]
    return round(float(10 * np.log10(np.mean(10 ** (lu / 10)) + 1e-12)), 1) if len(lu) else -70.0


def _sections(edges: list[int], bounds: list[float], feat: np.ndarray, loud: np.ndarray) -> list[dict]:
    """Secțiunile dintre granițe, cu grupul: secțiuni al căror profil mediu (z-scor față de piesă) se corelează."""
    secs = []
    for a, b in zip(edges[:-1], edges[1:]):
        secs.append({"t0": round(bounds[a], 2), "t1": round(bounds[b], 2), "bars": b - a,
                     "lufs": _bar_lufs(loud[a:b]), "_v": feat[a:b].mean(0)})
    reps: list[np.ndarray] = []
    for s in secs:
        v = s["_v"] - 0  # profil față de media piesei (feat e deja centrat)
        sims = [float(np.corrcoef(v, r)[0, 1]) for r in reps]
        if sims and max(sims) > 0.6:
            s["_g"] = int(np.argmax(sims))
        else:
            reps.append(v)
            s["_g"] = len(reps) - 1
        s["group"] = "ABCDEFGHIJ"[min(s["_g"], 9)]
    return secs


def _label(secs: list[dict]) -> None:
    """Rolul estimat din energie, poziție și repetiție (ca la un editor care ascultă: intro liniștit, refrenul =
    partea tare care revine, drop = intrare bruscă după o parte mai slabă, break = scădere la mijloc)."""
    lu = np.array([s["lufs"] for s in secs])
    groups = [s.pop("_g") for s in secs]
    med, hi = float(np.median(lu)), float(np.percentile(lu, 70))
    count = np.bincount(groups)
    n = len(secs)
    for i, s in enumerate(secs):
        prev = lu[i - 1] if i else lu[i]
        if i == 0 and n > 1 and (lu[i] < med - 1.5 or s["bars"] <= 8):
            s["label"] = "intro"
        elif i == n - 1 and n > 1 and (lu[i] < med - 1.5 or lu[i] < prev - 2.5 or s["bars"] <= 4):
            s["label"] = "outro"
        elif i and lu[i] >= hi - 0.5 and lu[i] - prev >= (5 if i >= 2 else 8):  # după intro: doar un salt mare
            s["label"] = "drop"
        elif lu[i] >= hi - 0.5 and n > 2:
            s["label"] = "refren" if count[groups[i]] > 1 else "vârf"
        elif 0 < i < n - 1 and lu[i] <= med - 3.5:
            s["label"] = "break"
        elif count[groups[i]] == 1 and 0.45 < i / n < 0.9 and n >= 5:
            s["label"] = "bridge"
        else:
            s["label"] = "vers"


def moments(secs: list[dict], loud: dict, bounds: list[float], bar_loud: np.ndarray) -> list[dict]:
    """Drop-uri (salt de tărie pe o graniță), build-uri (urcare de ≥4 dB pe ≥4 măsuri), pauze (liniști ≥0,3 s)."""
    out = []
    for a, b in zip(secs[:-1], secs[1:]):
        d = b["lufs"] - a["lufs"]
        if d >= 4:
            out.append({"t": b["t0"], "kind": "drop" if d >= 6 else "intrare", "db": round(d, 1)})
        elif d <= -5:
            out.append({"t": b["t0"], "kind": "cădere", "db": round(d, 1)})
    # build: măsurile dinaintea unui drop/intrări care urcă în tărie
    for m in [m for m in out if m["kind"] in ("drop", "intrare")]:
        j = int(np.argmin(np.abs(np.array(bounds) - m["t"])))
        k = j
        while k > 1 and bar_loud[k - 1] >= bar_loud[k - 2] - 0.5 and j - k < 16:
            k -= 1
        if j - k >= 4 and bar_loud[j - 1] - bar_loud[k] >= 4:
            out.append({"t": round(bounds[k], 2), "t1": m["t"], "kind": "build",
                        "db": round(float(bar_loud[j - 1] - bar_loud[k]), 1)})
    M = np.array(loud["M"])
    if len(M):
        floor = max(-50.0, loud["I"] - 20) if loud["I"] > -70 else -50.0
        quiet = M < floor
        i = 0
        while i < len(quiet):
            if quiet[i]:
                j = i
                while j < len(quiet) and quiet[j]:
                    j += 1
                if j - i >= 3 and 0 < i and j < len(quiet):
                    out.append({"t": round(i * 0.1, 2), "t1": round(j * 0.1, 2), "kind": "pauză", "db": round(floor, 0)})
                i = j
            else:
                i += 1
        S = np.array(loud["S"])
        if len(S) > 30:
            k = int(np.argmax(S[30:])) + 30   # short-term e valid după 3 s
            out.append({"t": round(max(k * 0.1 - 1.5, 0), 2), "kind": "vârf de energie", "db": round(float(S[k]), 1)})
    return sorted(out, key=lambda m: m["t"])


def cut_points(secs: list[dict], downs: list[float], meter: int, dur: float, loud: dict) -> list[dict]:
    """Unde se poate tăia curat: granițele de secțiune (cel mai bine), începuturile de frază (câte 4 măsuri de la
    începutul secțiunii), finalul natural al piesei."""
    out = [{"t": s["t0"], "why": f"începe {s['label']}", "score": 3} for s in secs[1:]]
    for s in secs:
        ds = [d for d in downs if s["t0"] + 0.1 < d < s["t1"] - 0.1]
        for k in range(4, len(ds), 4):
            out.append({"t": round(ds[k - 1] if k - 1 < len(ds) else ds[-1], 2), "why": "frază (4 măsuri)", "score": 2})
    M = np.array(loud["M"])
    if len(M) > 20:
        end = len(M) - 1 - int(np.argmax(M[::-1] > max(loud["I"] - 25, -60)))
        out.append({"t": round(end * 0.1, 2), "why": "finalul real al sunetului", "score": 2})
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: (-c["score"], c["t"])):
        k = round(c["t"], 1)
        if k not in seen and 0 < c["t"] < dur:
            seen.add(k)
            uniq.append(c)
    return sorted(uniq, key=lambda c: c["t"])


# ============================================================== analiza unui fișier
def file_key(path: str) -> str:
    """Hash-ul conținutului (până la 64 MB întregi; peste, mărimea + 4 bucăți de câte 1 MB)."""
    p = Path(path)
    size = p.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with open(p, "rb") as f:
        if size <= 64 << 20:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        else:
            for off in (0, size // 3, 2 * size // 3, size - (1 << 20)):
                f.seek(off)
                h.update(f.read(1 << 20))
    return h.hexdigest()[:24]


def cache_dir() -> Path:
    d = _home() / ".listen"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _duration(path: str) -> float:
    from .probe import probe

    return float(probe(path).duration)


SFX_VOCAB = {  # vocabularul vedit (sfx.py / biblioteca) → descrierea pentru CLAP
    "whoosh": "a whoosh, air swooshing past", "swipe": "a quick swipe swish", "riser": "a rising riser build-up sound effect",
    "impact": "a heavy cinematic impact hit", "bass_drop": "a deep sub bass drop boom", "pop": "a short bubble pop",
    "click": "a small user interface click", "ding": "a bright notification ding bell", "glitch": "a digital glitch stutter",
    "camera": "a camera shutter click", "error": "an error buzzer beep", "reverse": "a reversed cymbal swell",
    "braam": "a deep cinematic braam brass blast", "buildup": "a tension build-up swell", "punch": "a punch hit",
    "scratch": "a vinyl record scratch", "tape_stop": "a tape stop slowing down", "thud": "a dull low thud",
    "transition": "a transition sweep sound effect",
    "typing": "keyboard typing", "door": "a door slam", "cash": "a cash register cha-ching", "ambience": "room tone ambience",
}
MOOD_VOCAB = {
    "tensionat": "tense suspenseful music", "calm": "calm relaxing peaceful music", "vesel": "happy cheerful upbeat music",
    "trist": "sad melancholic music", "epic": "epic cinematic orchestral music", "energic": "energetic driving music",
    "întunecat": "dark mysterious ominous music", "romantic": "romantic tender music", "agresiv": "aggressive heavy music",
    "inspirațional": "inspirational uplifting motivational music", "minimal": "minimal sparse ambient music",
    "jucăuș": "playful quirky funny music", "lofi": "lo-fi chill hip hop beat", "corporate": "corporate background music",
    "groove": "funky groovy music", "nostalgic": "nostalgic dreamy music",
}


def _zero_shot(vec: np.ndarray, vocab: dict[str, str], top: int = 3, prefix: str = "") -> list[tuple[str, float]]:
    keys = list(vocab)
    t = clap_text([prefix + vocab[k] for k in keys])
    sims = t @ vec
    p = np.exp((sims - sims.max()) * 100)   # temperatura CLAP (logit_scale ≈ 100 după antrenare)
    p /= p.sum()
    order = np.argsort(-p)[:top]
    return [(keys[i], round(float(p[i]), 2)) for i in order]


def analyze(path: str, kind: str = "auto", start: float = 0.0, end: float | None = None, use_cache: bool = True,
            progress=None) -> dict:
    """Analiza completă (cache pe conținutul fișierului). kind: auto | music | sfx | voice."""
    path = str(path)
    full = _duration(path)
    t0 = max(0.0, float(start))
    t1 = min(full, float(end)) if end and end > 0 else full
    if t1 - t0 < 0.02:
        raise ListenError("interval gol")
    key = f"{file_key(path)}.{t0:.2f}-{t1:.2f}.{kind}.v{ANALYSIS_VERSION}"
    f = cache_dir() / f"{key}.json"
    if use_cache and f.exists():
        try:
            return json.loads(f.read_text())
        except ValueError:
            pass
    tick = time.monotonic()
    dur = t1 - t0
    info: dict = {"file": Path(path).name, "start": round(t0, 2), "end": round(t1, 2), "duration": round(dur, 2),
                  "models": []}
    y16 = load(path, AST_SR, t0, dur)
    info["loudness"] = loudness(path, t0, dur)

    # 1. ce se aude (AST pe ferestre de 10 s; la sub 10 s, o fereastră)
    tags = None
    if _models_ok("ast"):
        win = AST_SR * 10
        starts = list(range(0, max(1, len(y16) - win + 1), win)) if len(y16) > win else [0]
        if len(y16) > win and len(y16) - starts[-1] - win > AST_SR * 3:
            starts.append(len(y16) - win)
        if len(starts) > AST_MAX:   # fișiere lungi: cel mult AST_MAX ferestre, întinse pe toată durata
            starts = [starts[i] for i in np.linspace(0, len(starts) - 1, AST_MAX).round().astype(int)]
        probs = ast_probs([y16[s:s + win] for s in starts])
        labels = ast_labels()
        tags = {"times": [round(s / AST_SR, 1) for s in starts], "win": round(min(dur, 10.0), 1)}
        mean = probs.mean(0)
        tags["top"] = [(labels[i], round(float(mean[i]), 3)) for i in np.argsort(-mean)[:12]]
        tags["music"] = round(float(probs[:, MUSIC_IX].mean()), 3)
        tags["speech"] = [round(float(x), 2) for x in probs[:, SPEECH_IX].max(1)]
        tags["singing"] = [round(float(x), 2) for x in probs[:, SING_IX].max(1)]
        pick = lambda rng, n, lo: [(labels[i], round(float(mean[i]), 2)) for i in sorted(rng, key=lambda i: -mean[i])  # noqa: E731
                                   if i not in GENERIC and mean[i] >= lo][:n]
        tags["instruments"] = pick(INSTR, 6, 0.05)
        tags["genres"] = pick(GENRE, 4, 0.04)
        tags["moods"] = pick(MOOD, 3, 0.04)
        tags["sounds"] = [(labels[i], round(float(mean[i]), 2)) for i in np.argsort(-mean)
                          if i not in GENERIC and not (137 <= i <= 282) and mean[i] >= 0.05][:6]
        info["tags"] = tags
        info["models"].append("AST")
    if kind == "auto":
        kind = _guess_kind(dur, tags, y16)
    info["kind"] = kind
    if progress:
        progress(f"tip: {kind}")

    # 2. CLAP: vectorul fișierului (căutare / comparare) + starea și tipul de efect, zero-shot
    if _models_ok("clap"):
        y48 = load(path, CLAP_SR, t0, dur)
        times, chunks = clap_windows(y48, 10.0, max_windows=24)
        vecs = clap_audio(chunks)
        vec = _norm(vecs.mean(0))
        info["clap"] = {"times": times, "vec": np.asarray(vec, np.float16).tolist()}
        info["models"].append("CLAP")
        if kind == "music":
            info["mood_clap"] = _zero_shot(vec, MOOD_VOCAB, 4, "this is ")
        elif kind == "sfx":
            info["sfx_clap"] = _zero_shot(vec, SFX_VOCAB, 3, "this is the sound of ")
        del y48

    spec = spectrum(y16, AST_SR) if kind != "music" else None
    if kind == "sfx":
        y48 = load(path, 48000, t0, dur)
        info["sfx"] = sfx_shape(y48, 48000)
        info["spectrum"] = spectrum(y48, 48000)
    elif kind == "music":
        y22 = load(path, BT_SR, t0, dur)
        info.update(music_analysis(path, y22, info["loudness"], t0, dur))
        info["spectrum"] = spectrum(y22, BT_SR)
        info["models"].append("Beat This!" if info["rhythm"]["method"] == "beat_this" else "numpy")
    else:
        info["spectrum"] = spec
    info["elapsed"] = round(time.monotonic() - tick, 1)
    tmp = f.with_name("." + f.name)
    tmp.write_text(json.dumps(info, ensure_ascii=False))
    os.replace(tmp, f)
    return info


def _models_ok(name: str) -> bool:
    """Modelul se folosește dacă e pe disc sau se poate descărca (VEDIT_LISTEN_OFFLINE=1 oprește descărcarea)."""
    try:
        model_dir(name)
        return True
    except ListenError:
        return False


def _guess_kind(dur: float, tags: dict | None, y16: np.ndarray) -> str:
    if tags:
        speech = float(np.mean(tags["speech"]))
        if tags["music"] >= 0.35 and dur >= 8:
            return "music" if speech < 0.6 or tags["music"] > speech else "voice"
        if speech >= 0.5 and dur >= 3:
            return "voice"
    return "sfx" if dur < 8 else "music"


def sfx_shape(y: np.ndarray, sr: int) -> dict:
    """Anvelopa unui efect: vârful, atacul (−20 dB → vârf), durata audibilă (−20 dB), coada (vârf → −40 dB), forma."""
    if len(y) < 64:
        return {"peak": 0.0, "attack_ms": 0, "audible": 0.0, "tail": 0.0, "shape": "gol", "peak_db": -90.0}
    win = max(1, int(sr * 0.01))
    rms = np.sqrt(np.convolve(y.astype(np.float64) ** 2, np.ones(win) / win, mode="same"))
    p = int(rms.argmax())
    ref = rms[p] + 1e-12
    db = 20 * np.log10(rms / ref + 1e-12)
    above20 = np.flatnonzero(db > -20)
    first = int(above20[0]) if len(above20) else 0
    last = int(above20[-1]) if len(above20) else p
    after40 = np.flatnonzero(db[p:] > -40)
    tail_end = p + (int(after40[-1]) if len(after40) else 0)
    attack = (p - first) / sr
    rel_peak = p / max(len(y), 1)
    if attack < 0.015:
        shape = "lovitură (atac instant)"
    elif rel_peak > 0.7:
        shape = "urcare (vârful la final, ca un riser)"
    elif attack > 0.15:
        shape = "umflare (crește lent spre vârf)"
    else:
        shape = "atac rapid"
    return {"peak": round(p / sr, 3), "attack_ms": int(round(attack * 1000)), "audible": round((last - first) / sr, 3),
            "start": round(first / sr, 3), "tail": round((tail_end - p) / sr, 3), "shape": shape,
            "peak_db": round(float(20 * np.log10(np.abs(y).max() + 1e-12)), 1)}


def music_analysis(path: str, y22: np.ndarray, loud: dict, t0: float, dur: float) -> dict:
    if _models_ok("beat_this"):
        rh = track_beats(y22)
    else:
        rh = fallback_beats(path, t0, dur)
    ch_hop = 2048
    ch = chroma(y22, BT_SR, ch_hop)
    out = {"rhythm": rh, "key": key_estimate(ch)}
    bounds = _bar_bounds(rh["downbeats"], rh["beats"], dur, rh["meter"])
    tim, har, bl = _bar_features(y22, BT_SR, bounds, ch, ch_hop, np.array(loud["M"]))
    secs = structure(bounds, tim, har, bl)
    out["sections"] = secs
    out["moments"] = moments(secs, loud, bounds, bl)
    out["cuts"] = cut_points(secs, rh["downbeats"], rh["meter"], dur, loud)
    return out


# ============================================================== textul pentru agent
def _fmt_t(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}" if t >= 60 else f"{t:.1f}s"


def energy_strip(loud: dict, n: int = 32) -> tuple[str, float]:
    """Curba de tărie ca n cifre 0-9 (short-term LUFS, din 3 s în 3 s la o piesă de ~1:40), plus pasul în secunde."""
    S = np.array(loud["S"] if len(loud["S"]) > 30 else loud["M"])
    if not len(S):
        return "", 0.0
    n = max(1, min(n, len(S)))
    parts = np.array_split(S, n)
    v = np.array([float(p.mean()) for p in parts])
    lo, hi = max(v.min(), v.max() - 30), v.max()
    digits = np.clip(np.round((v - lo) / max(hi - lo, 1e-6) * 9), 0, 9).astype(int)
    return "".join(map(str, digits)), round(len(S) * loud["step"] / n, 1)


def describe(info: dict, words: list[tuple[float, float]] | None = None, offset: float = 0.0) -> str:
    """Rezumatul compact pe care îl citește agentul. `words`: intervalele de vorbire în timpul fișierului;
    `offset`: se adaugă la toți timpii (când fișierul e o bucată dintr-unul mai lung)."""
    k = info["kind"]
    o = info["start"] + offset
    L = []
    head = {"music": "MUZICĂ", "sfx": "EFECT SONOR", "voice": "VOCE"}.get(k, k.upper())
    lu = info["loudness"]
    lv = (f"{lu['I']:.1f} LUFS integrat, LRA {lu['LRA']:.0f} LU" if lu["I"] > -70 else
          "prea scurt / prea încet pentru LUFS")
    L.append(f"{head} · {info['duration']:.1f} s · {lv}"
             f" · analizat în {info.get('elapsed', 0):.0f} s ({', '.join(info.get('models') or ['DSP'])})")
    tags = info.get("tags")
    if k == "music":
        rh = info["rhythm"]
        meter = f", {rh['meter']} bătăi pe măsură" if rh["meter"] else ""
        alt = ""   # ambiguitatea de octavă: pulsul simțit poate fi dublu / jumătate (6/8, half-time)
        if rh["bpm"] and (rh["bpm"] < 80 or rh["meter"] == 2):
            alt = f" (sau {rh['bpm'] * 2:.0f} la dublu)"
        elif rh["bpm"] > 150:
            alt = f" (sau {rh['bpm'] / 2:.0f} la jumătate)"
        L.append(f"tempo {rh['bpm']:.1f} BPM{alt}{meter} · {len(rh['beats'])} bătăi, {len(rh['downbeats'])} "
                 f"downbeat-uri · puls stabil {rh['stability']:.0%} ({rh['method']})")
        if rh["stability"] < 0.6 and len(rh["beats"]) > 16:
            L.append("atenție: pulsul nu e constant (tempo care se schimbă, rubato sau mai multe piese lipite): "
                     "ia bătăile din intervalul folosit, nu tempo-ul mediu")
        if info.get("key"):
            kk = info["key"]
            L.append(f"tonalitate {kk['key']} ({kk['key_en']}), încredere {kk['confidence']}")
        desc = []
        if tags:
            if tags["genres"]:
                desc.append("gen: " + ", ".join(f"{g} {p:.0%}" for g, p in tags["genres"]))
            if tags["instruments"]:
                desc.append("instrumente: " + ", ".join(f"{g} {p:.0%}" for g, p in tags["instruments"]))
            if tags["moods"]:
                desc.append("AudioSet: " + ", ".join(f"{g} {p:.0%}" for g, p in tags["moods"]))
        if info.get("mood_clap"):
            desc.append("stare (CLAP): " + ", ".join(f"{m} {p:.0%}" for m, p in info["mood_clap"]))
        L += desc
        if tags:
            sing = _spans(tags["times"], tags["singing"], tags["win"], 0.3)
            L.append("voce cântată: " + (", ".join(f"{_fmt_t(a + o)}-{_fmt_t(b + o)}" for a, b in sing) if sing else
                                         "nu (instrumental)"))
            sp = _spans(tags["times"], tags["speech"], tags["win"], 0.5)
            if sp:
                L.append("vorbire în fișier: " + ", ".join(f"{_fmt_t(a + o)}-{_fmt_t(b + o)}" for a, b in sp))
        strip, step = energy_strip(info["loudness"])
        L.append(f"energie (0-9, câte {step:g} s): {strip}")
        L.append("structură (estimată; grupul = secțiuni care seamănă):")
        for s in info["sections"]:
            L.append(f"  {_fmt_t(s['t0'] + o)}-{_fmt_t(s['t1'] + o)} {s['label']:<7} [{s['group']}] {s['bars']} măsuri, "
                     f"{s['lufs']:.0f} LUFS")
        mom = [m for m in info["moments"] if m["kind"] != "pauză"][:10]
        if mom:
            L.append("momente: " + "; ".join(
                f"{m['kind']} {_fmt_t(m['t'] + o)}" + (f"-{_fmt_t(m['t1'] + o)}" if "t1" in m else "") +
                (f" ({m['db']:+.0f} dB)" if m["kind"] not in ("vârf de energie",) else f" ({m['db']:.0f} LUFS)")
                for m in mom))
        pauses = [m for m in info["moments"] if m["kind"] == "pauză"]
        if pauses:
            L.append("pauze: " + ", ".join(f"{_fmt_t(m['t'] + o)}-{_fmt_t(m['t1'] + o)}" for m in pauses[:8]))
        cuts = info["cuts"]
        if cuts:
            L.append("tăieturi curate: " + ", ".join(f"{_fmt_t(c['t'] + o)} ({c['why']})" for c in cuts[:14]) +
                     (f" … +{len(cuts) - 14}" if len(cuts) > 14 else ""))
        db = rh["downbeats"]
        if db:
            L.append("downbeat-uri: " + ", ".join(f"{d + o:.2f}" for d in db[:16]) + (" …" if len(db) > 16 else ""))
        if words:
            L.append(_speech_over(info, words, o))
    elif k == "sfx":
        s = info["sfx"]
        what = []
        if info.get("sfx_clap"):
            what.append("seamănă cu (CLAP): " + ", ".join(f"{a} {p:.0%}" for a, p in info["sfx_clap"]))
        if tags and tags["top"]:
            what.append("AudioSet: " + ", ".join(f"{a} {p:.0%}" for a, p in tags["top"][:5]))
        L += what
        L.append(f"formă: {s['shape']} · vârf la {s['peak']:.3f} s · atac {s['attack_ms']} ms · audibil "
                 f"{s['audible']:.2f} s (de la {s['start']:.2f} s) · coadă {s['tail']:.2f} s (până la −40 dB) · "
                 f"vârf {s['peak_db']:.1f} dBFS")
        L.append(_spec_line(info["spectrum"]))
    else:
        if tags:
            L.append("se aude: " + ", ".join(f"{a} {p:.0%}" for a, p in tags["top"][:6]))
            if tags["music"] >= 0.2:
                L.append(f"muzică dedesubt: da ({tags['music']:.0%})")
            sp = _spans(tags["times"], tags["speech"], tags["win"], 0.5)
            if sp and len(sp) < 12:
                L.append("vorbire: " + ", ".join(f"{_fmt_t(a + o)}-{_fmt_t(b + o)}" for a, b in sp))
        if info.get("spectrum"):
            L.append(_spec_line(info["spectrum"]))
        strip, step = energy_strip(info["loudness"])
        L.append(f"energie (0-9, câte {step:g} s): {strip}")
    return "\n".join(L)


def _spec_line(sp: dict) -> str:
    b = sp["bands"]
    parts = ", ".join(f"{n} {v:.0%}" for n, v in b.items() if v >= 0.01)
    ph = sp["phone"]
    verdict = ("NU se aude pe telefon (aproape tot sub 300 Hz)" if ph < 0.05 else
               "slab pe telefon (mult bas)" if ph < 0.25 else "se aude pe telefon")
    low = b["sub"] + b["bas"]
    extra = " · doar bas" if low > 0.85 else ""
    return f"spectru: {parts} · centroid {sp['centroid']} Hz · 85% sub {sp['rolloff']} Hz · {verdict} ({ph:.0%} peste 300 Hz){extra}"


def _spans(times: list[float], vals: list[float], win: float, thr: float) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for t, v in zip(times, vals):
        if v < thr:
            continue
        if out and t <= out[-1][1] + 0.1:
            out[-1][1] = t + win
        else:
            out.append([t, t + win])
    return [(a, b) for a, b in out]


def speech_spans(words: list[tuple[float, float]], gap: float = 0.6) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(words):
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _speech_over(info: dict, words: list[tuple[float, float]], o: float) -> str:
    """Unde intră vocea peste muzică: momentele piesei care cad sub vorbire și ferestrele libere (timp din fișier)."""
    sp = speech_spans(words)
    lo, hi = info.get("_view") or (info["start"], info["end"])
    if not sp:
        return "vocea peste muzică: nu se vorbește peste piesă"
    under = lambda t: any(a - 0.15 <= t <= b + 0.15 for a, b in sp)  # noqa: E731
    hit = [m for m in info["moments"] if m["kind"] in ("drop", "intrare", "vârf de energie") and under(m["t"] + o)]
    free, last = [], lo
    for a, b in sp:
        if a - last >= 2.0:
            free.append((last, a))
        last = max(last, b)
    if hi - last >= 2.0:
        free.append((last, hi))
    line = (f"vocea peste muzică: {len(sp)} fraze, {sum(b - a for a, b in sp):.0f} s din {hi - lo:.0f} s; "
            f"prima intră la {_fmt_t(sp[0][0])}")
    if hit:
        line += "; SUB VORBIRE: " + ", ".join(f"{m['kind']} {_fmt_t(m['t'] + o)}" for m in hit)
    if free:
        line += "; fără vorbire (muzica poate urca): " + ", ".join(f"{_fmt_t(a)}-{_fmt_t(b)}" for a, b in free[:6])
    return line


# ============================================================== biblioteca: index CLAP și căutare
def _lib_dirs() -> dict[str, Path]:
    from . import musiclib, sfxlib

    return {"sfx": sfxlib.lib_dir(), "music": musiclib.lib_dir()}


AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".aiff", ".aif"}


def library_files() -> list[dict]:
    """Fișierele bibliotecii: sfx din index.json (cu categoria și licența), muzica din toate subdirectoarele."""
    dirs = _lib_dirs()
    out = []
    sx = dirs["sfx"] / "index.json"
    if sx.exists():
        for cat, items in json.loads(sx.read_text(encoding="utf-8")).items():
            for it in items if isinstance(items, list) else []:
                f = dirs["sfx"] / it.get("file", "")
                if f.is_file():
                    out.append({"id": f"sfx:{it['file']}", "scope": "sfx", "path": str(f), "cat": cat,
                                "name": it.get("name") or f.stem, "license": it.get("license", "")})
    md = dirs["music"]
    if md.is_dir():
        for f in sorted(md.rglob("*")):
            if f.is_file() and f.suffix.lower() in AUDIO_EXT and not any(p.startswith(".") for p in f.relative_to(md).parts):
                rel = f.relative_to(md).as_posix()
                out.append({"id": f"music:{rel}", "scope": "music", "path": str(f), "cat": f.parent.name,
                            "name": f.stem, "license": ""})
    return out


def resolve_library(ref: str) -> Path:
    """`sfx:<cale>` / `music:<cale>` → fișierul din bibliotecă; refuză orice cale care iese din bibliotecă."""
    scope, _, rel = ref.partition(":")
    dirs = _lib_dirs()
    if scope not in dirs or not rel:
        raise ValueError("referință de bibliotecă: sfx:<cale> sau music:<cale> (vezi audio_search)")
    base = dirs[scope].resolve()
    p = (base / rel).resolve()
    if base not in p.parents or not p.is_file():
        raise ValueError(f"nu există în biblioteca {scope}: {rel}")
    return p


def _index_path() -> Path:
    return cache_dir() / f"library.v{INDEX_VERSION}.npz"


def load_index() -> dict:
    f = _index_path()
    if not f.exists():
        return {"keys": [], "ids": [], "vec": np.zeros((0, 512), np.float16), "win_vec": np.zeros((0, 512), np.float16),
                "win_of": np.zeros(0, np.int32), "win_t": np.zeros(0, np.float32), "meta": []}
    z = np.load(f, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    return {"keys": list(z["keys"]), "ids": [m["id"] for m in meta], "vec": z["vec"], "win_vec": z["win_vec"],
            "win_of": z["win_of"], "win_t": z["win_t"], "meta": meta}


def index_library(progress=print, limit: int = 0) -> dict:
    """Vectorii CLAP pentru toată biblioteca (fișierele noi sau schimbate; restul rămân). Muzica: o fereastră la
    10 s (căutarea întoarce și momentul), sfx: o fereastră."""
    old = load_index()
    by_key = {k: i for i, k in enumerate(old["keys"])}
    files = library_files()
    keys, meta, vecs, wv, wo, wt = [], [], [], [], [], []
    made = 0
    tick = time.monotonic()
    for it in files:
        try:
            k = file_key(it["path"])
        except OSError:
            continue
        if k in by_key:
            i = by_key[k]
            v, sel = old["vec"][i], np.flatnonzero(old["win_of"] == i)
            win, wtimes = old["win_vec"][sel], old["win_t"][sel]
        else:
            if limit and made >= limit:
                continue
            y = load(it["path"], CLAP_SR)
            times, chunks = clap_windows(y, 10.0, max_windows=40)
            win = clap_audio(chunks)
            v = _norm(win.mean(0))
            wtimes = np.array(times, np.float32)
            made += 1
            if progress and made % 20 == 0:
                progress(f"  {made} fișiere noi indexate ({time.monotonic() - tick:.0f} s)")
        n = len(keys)
        keys.append(k)
        meta.append({x: it[x] for x in ("id", "scope", "cat", "name", "license")})
        vecs.append(np.asarray(v, np.float16))
        wv.append(np.asarray(win, np.float16))
        wo.append(np.full(len(win), n, np.int32))
        wt.append(np.asarray(wtimes, np.float32))
    f = _index_path()
    tmp = f.with_name("." + f.name)
    with open(tmp, "wb") as fh:
        np.savez(fh, keys=np.array(keys), meta=np.array(json.dumps(meta, ensure_ascii=False)),
                 vec=np.array(vecs, np.float16).reshape(-1, 512),
                 win_vec=(np.concatenate(wv) if wv else np.zeros((0, 512))).astype(np.float16),
                 win_of=np.concatenate(wo) if wo else np.zeros(0, np.int32),
                 win_t=np.concatenate(wt) if wt else np.zeros(0, np.float32))
    os.replace(tmp, f)
    return {"files": len(keys), "new": made, "seconds": round(time.monotonic() - tick, 1),
            "missing": max(0, len(files) - len(keys))}


def search(query: str = "", like: np.ndarray | None = None, scope: str = "all", top: int = 8,
           category: str = "") -> list[dict]:
    """Cele mai apropiate fișiere de un text (CLAP text) sau de un alt sunet (`like` = vectorul lui CLAP).
    La muzică se uită și pe ferestrele de 10 s, deci întoarce și momentul care seamănă cel mai bine."""
    ix = load_index()
    if not len(ix["keys"]):
        raise ListenError("biblioteca nu e indexată: rulează `vedit-listen index` (sau audio_search cu index=true)")
    q = like if like is not None else clap_text([query])[0]
    q = _norm(np.asarray(q, np.float32))
    whole = ix["vec"].astype(np.float32) @ q
    win = ix["win_vec"].astype(np.float32) @ q if len(ix["win_vec"]) else np.zeros(0)
    rows = []
    for i, m in enumerate(ix["meta"]):
        if scope != "all" and m["scope"] != scope:
            continue
        if category and m["cat"] != category:
            continue
        s, best_t = float(whole[i]), None
        sel = np.flatnonzero(ix["win_of"] == i)
        if m["scope"] == "music" and len(sel) > 1:
            j = sel[int(np.argmax(win[sel]))]
            if win[j] > s:
                s, best_t = float(win[j]), float(ix["win_t"][j])
        rows.append({**m, "score": round(s, 3), "at": best_t})
    rows.sort(key=lambda r: -r["score"])
    return rows[:top]


def neighbors_line(vec, key: str, k: int = 5) -> str:
    """Cei mai apropiați k vecini din biblioteca de sfx (fără fișierul însuși) și categoria lor majoritară, ponderată
    cu similaritatea. Pe biblioteca vedit, votul dă categoria corectă mai des decât zero-shot-ul (research.md §4)."""
    if not _index_path().exists():
        return ""
    ix = load_index()
    sel = [i for i, m in enumerate(ix["meta"]) if m["scope"] == "sfx" and ix["keys"][i] != key]
    if not sel:
        return ""
    sims = ix["vec"][sel].astype(np.float32) @ np.asarray(vec, np.float32)
    nn = np.argsort(-sims)[:k]
    votes: dict[str, float] = {}
    for j in nn:
        c = ix["meta"][sel[j]]["cat"]
        votes[c] = votes.get(c, 0.0) + float(sims[j])
    best = max(votes, key=votes.get)
    n_best = sum(ix["meta"][sel[j]]["cat"] == best for j in nn)
    near = ", ".join(f"{ix['meta'][sel[j]]['id']} {sims[j]:.2f}" for j in nn[:3])
    return f"în biblioteca vedit seamănă cu: {best} ({n_best} din {len(nn)} vecini) · cei mai apropiați: {near}"


def vector_of(path: str) -> np.ndarray:
    """Vectorul CLAP al unui fișier (din cache-ul analizei, dacă există)."""
    k = file_key(path)
    for f in cache_dir().glob(f"{k}.*.json"):
        try:
            d = json.loads(f.read_text())
            if d.get("clap") and d.get("start", 0) == 0:
                return np.asarray(d["clap"]["vec"], np.float32)
        except ValueError:
            continue
    y = load(path, CLAP_SR)
    _, chunks = clap_windows(y, 10.0, max_windows=24)
    return _norm(clap_audio(chunks).mean(0))


def format_hits(hits: list[dict], head: str) -> str:
    if not hits:
        return head + ": nimic"
    best = hits[0]["score"] or 1
    rows = [head + " (scor cosinus CLAP; [%] = față de primul):"]
    for h in hits:
        at = f" @ {_fmt_t(h['at'])}" if h.get("at") is not None else ""
        lic = f" · {h['license'][:40]}" if h.get("license") else ""
        rows.append(f"  {h['id']}{at} · {h['cat']} · {h['score']:.3f} [{h['score'] / best:.0%}]{lic}")
    return "\n".join(rows)


# ============================================================== verificarea bibliotecii de sfx (zero-shot CLAP)
TYPE_PROMPTS = {  # tipurile din vedit.sfx.SFX_HELP → 1-2 descrieri în engleză pentru CLAP
    "whoosh": ["a fast whoosh of air passing by", "a cinematic swoosh"],
    "pop": ["a short bubble pop", "a cartoon pop sound"],
    "click": ["a dry user interface click", "a mouse button click"],
    "impact": ["a heavy cinematic impact hit", "a deep low boom hit"],
    "riser": ["a rising riser sound effect that builds tension", "an upward pitch sweep riser"],
    "ding": ["a bright notification ding", "a small bell chime"],
    "swipe": ["a quick sharp swipe swish", "a short slide swish"],
    "bass_drop": ["a deep sub bass drop", "a falling bass boom"],
    "bleep": ["a censor bleep tone", "a 1 kHz beep"],
    "buildup": ["a long tension build-up that ends on a hit", "a growing suspense swell"],
    "reverse": ["a reversed cymbal swell", "a reverse sound sucking in"],
    "camera": ["a camera shutter click", "a photo camera snapshot"],
    "glitch": ["a digital glitch stutter", "glitchy electronic noise"],
    "error": ["an error buzzer sound", "a wrong answer buzz"],
    "transition": ["a video transition whoosh with a hit", "a cinematic transition sweep"],
    "braam": ["a deep cinematic trailer braam horn", "a huge brass trailer blast"],
    "thud": ["a dull low thud", "an object falling with a thump"],
    "punch": ["a punch hit", "a fist punch impact"],
    "tape_stop": ["a tape stop slowing down", "a record slowing to a stop"],
    "scratch": ["a vinyl record scratch", "a DJ scratch"],
    "typing": ["keyboard typing", "a typewriter typing"],
    "cash": ["a cash register cha-ching", "coins dropping"],
    "paper": ["paper rustling", "a page turning"],
    "tick": ["a clock ticking", "a ticking timer"],
    "heartbeat": ["a heartbeat", "a pounding heart"],
    "applause": ["applause from an audience", "people clapping"],
    "laugh": ["an audience laughing", "a laugh track"],
    "cartoon": ["a cartoon boing sound effect", "a funny cartoon squeak"],
    "shimmer": ["a magical shimmer sparkle", "a glittering chime"],
    "crowd": ["a crowd murmur walla", "a busy crowd of people talking"],
    "drone": ["a dark tension drone", "a low ominous drone pad"],
    "room_tone": ["quiet room tone", "the silence of an empty room"],
    "ambience": ["outdoor ambience", "city street ambience", "nature ambience with birds"],
}


def _type_scores(vecs: np.ndarray, types: list[str]) -> np.ndarray:
    """Probabilitatea fiecărui tip (softmax, temperatura 100) din cea mai bună descriere a lui; vecs: N x 512."""
    flat = [(t, q) for t in types for q in TYPE_PROMPTS.get(t, [t.replace("_", " ")])]
    tv = clap_text(["this is the sound of " + q for _, q in flat])
    sims = vecs @ tv.T
    per = np.full((len(vecs), len(types)), -1.0, np.float32)
    for j, (t, _) in enumerate(flat):
        k = types.index(t)
        per[:, k] = np.maximum(per[:, k], sims[:, j])
    e = np.exp((per - per.max(1, keepdims=True)) * 100)
    return e / e.sum(1, keepdims=True)


def verify_sfx(root: Path | None = None, top: int = 3, progress=print) -> list[dict]:
    """Sunetele bibliotecii al căror tip din index.json nu e printre primele `top` tipuri ale CLAP. Vectorii se iau
    din indexul CLAP (aceleași fișiere, după hash); ce lipsește se calculează acum."""
    from . import sfx as sfxmod
    from . import sfxlib

    root = Path(root or sfxlib.lib_dir())
    idx = sfxlib.index(root)
    types = list(sfxmod.SFX_HELP)
    lib = load_index()
    by_key = {k: i for i, k in enumerate(lib["keys"])}
    rows, vecs = [], []
    for kind, items in idx.items():
        for it in items if isinstance(items, list) else []:
            f = root / it.get("file", "")
            if not f.is_file():
                continue
            k = file_key(str(f))
            if k in by_key:
                v = lib["vec"][by_key[k]].astype(np.float32)
            else:
                _, chunks = clap_windows(load(str(f), CLAP_SR), 10.0, max_windows=4)
                v = _norm(clap_audio(chunks).mean(0))
            rows.append({"kind": kind, "file": it["file"], "source": it.get("source", ""), "name": it.get("name", "")})
            vecs.append(v)
            if progress and len(rows) % 100 == 0:
                progress(f"  {len(rows)} sunete")
    if not rows:
        return []
    P = _type_scores(np.stack(vecs), types)
    out = []
    for r, p in zip(rows, P):
        order = np.argsort(-p)
        best = [(types[i], round(float(p[i]), 3)) for i in order[:top]]
        if r["kind"] in types and r["kind"] not in [b[0] for b in best]:
            out.append({**r, "best": best, "own": round(float(p[types.index(r["kind"])]), 3)})
    return out


def apply_verify(suspects: list[dict], action: str, root: Path | None = None) -> dict:
    """--move: fișierul trece în directorul tipului câștigător; --drop: fișierul se șterge și intrarea iese.
    Doar intrările cu source == "sonniss" (restul rămân neatinse). Indexul se citește din nou chiar înainte de
    scriere (altă unealtă îl poate rescrie între timp) și se salvează atomic."""
    from . import sfxlib

    if action not in ("move", "drop"):
        raise ValueError("action: move | drop")
    root = Path(root or sfxlib.lib_dir())
    want = {s["file"]: s for s in suspects if s.get("source") == "sonniss"}
    idx = sfxlib.index(root)
    done = {"move": 0, "drop": 0, "skipped": len(suspects) - len(want)}
    for kind in list(idx):
        keep = []
        for it in idx[kind]:
            s = want.get(it.get("file"))
            if s is None or s["kind"] != kind:
                keep.append(it)
                continue
            src = root / it["file"]
            if action == "drop":
                src.unlink(missing_ok=True)
                done["drop"] += 1
                continue
            new_kind = s["best"][0][0]
            dst = root / new_kind / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.exists():
                os.replace(src, dst)
            idx.setdefault(new_kind, []).append({**it, "file": f"{new_kind}/{src.name}", "moved_from": kind})
            done["move"] += 1
        idx[kind] = keep
    idx = {k: v for k, v in idx.items() if v}
    sfxlib._save_index(root, idx)
    return done


def format_verify(suspects: list[dict], total: int | None = None, examples: int = 10) -> str:
    from collections import Counter

    if not suspects:
        return "toate sunetele au tipul din index printre primele 3 ale CLAP"
    c = Counter(s["kind"] for s in suspects)
    rows = [f"{len(suspects)} sunete suspecte" + (f" din {total}" if total else "") +
            " (tipul din index nu e în primele 3 ale CLAP)"]
    rows.append("pe tip: " + ", ".join(f"{k} {n}" for k, n in c.most_common()))
    for s in sorted(suspects, key=lambda s: s["own"])[:examples]:
        best = ", ".join(f"{t} {p:.0%}" for t, p in s["best"])
        rows.append(f"  {s['file']} [{s['source']}] e „{s['kind']}” ({s['own']:.1%}); CLAP: {best}")
    return "\n".join(rows)


# ============================================================== legătura cu proiectul (tool-urile MCP)
INDEX_STEP = 150      # fișiere noi indexate la un apel audio_search (~1-2 min)
FULL_MAX = 15 * 60   # fișierele până la 15 min se analizează întregi (și se taie la afișare); peste, doar intervalul


def _window(info: dict, a: float, b: float) -> dict:
    """Aceeași analiză, doar cu ce cade în [a, b) (timp din fișier). Curba și etichetele rămân pe tot fișierul."""
    if info["kind"] != "music" or (a <= info["start"] + 0.01 and b >= info["end"] - 0.01):
        return info
    out = dict(info)
    inside = lambda t: a <= t < b  # noqa: E731
    out["sections"] = [s for s in info["sections"] if s["t1"] > a and s["t0"] < b]
    out["moments"] = [m for m in info["moments"] if inside(m["t"])]
    out["cuts"] = [c for c in info["cuts"] if inside(c["t"])]
    rh = dict(info["rhythm"])
    rh["downbeats"] = [d for d in rh["downbeats"] if inside(d)]
    rh["beats"] = [x for x in rh["beats"] if inside(x)]
    out["rhythm"] = rh
    M, S, st = info["loudness"]["M"], info["loudness"]["S"], info["loudness"]["step"]
    i0, i1 = int(a / st), int(b / st)
    out["loudness"] = {**info["loudness"], "M": M[i0:i1], "S": S[i0:i1]}
    out["_view"] = (a, b)
    return out


def project_words(p) -> list[tuple[float, float]]:
    """(început, sfârșit) pe montaj pentru cuvintele care se aud, din transcrierile deja făcute (nu transcrie)."""
    out = []
    for c, s in zip(p.tl.clips, p.tl.starts()):
        if c.volume_db <= -90 or not (p.dir / "cache" / f"{c.asset}.transcript.json").exists():
            continue
        tr = p.transcript(c.asset)
        for w in tr.words:
            if c.src_in <= w.start < c.src_out:
                out.append((c.tl_at(s, w.start), c.tl_at(s, min(w.end, c.src_out))))
    n = p.tl.narration  # voice-over-ul (TTS sau înregistrat) e tot voce
    if n is not None and n.asset in p.s.assets:
        out.append((n.start, n.start + p.s.assets[n.asset].duration))
    return sorted(out)


def project_listen(p, asset: str = "", start: float = 0.0, end: float = -1.0, kind: str = "auto") -> str:
    """Ce se aude într-un asset al proiectului, în muzica montajului („music” / gol) sau într-un fișier din
    bibliotecă (`sfx:<cale>`, `music:<cale>`). Timpii sunt din fișier (timp sursă)."""
    if kind not in ("auto", "music", "sfx", "voice"):
        raise ValueError("kind: auto | music | sfx | voice")
    words, note = None, ""
    a = (asset or "").strip()
    if a in ("", "music", "@music"):
        mu = p.tl.music
        if mu is None:
            raise ValueError("montajul nu are muzică; dă asset=<id> sau sfx:/music:<cale> din bibliotecă")
        m = p._asset(mu.asset)
        path, label = m.path, f"muzica montajului ({mu.asset})"
        span = p.tl.duration
        words = [(x + mu.src_in, y + mu.src_in) for x, y in project_words(p)]
        note = (f"pe montaj: piesa pornește de la {mu.src_in:.2f} s, montajul folosește {mu.src_in:.1f}-"
                f"{mu.src_in + span:.1f} s din ea (timp montaj = timp piesă − {mu.src_in:.2f})")
        if start <= 0 and end < 0:
            start, end = mu.src_in, mu.src_in + span
        kind = "music" if kind == "auto" else kind
    elif ":" in a and a.split(":", 1)[0] in ("sfx", "music"):
        path, label = str(resolve_library(a)), a
    else:
        m = p._asset(a)
        if not m.has_audio:
            raise ValueError(f"{a} nu are sunet")
        path, label = m.path, a
    full = _duration(path)
    t1 = full if end is None or end < 0 else min(float(end), full)
    t0 = max(0.0, float(start))
    if t1 - t0 < 0.05:
        raise ValueError(f"interval gol (fișierul are {full:.1f} s)")
    if full <= FULL_MAX:
        info = _window(analyze(path, kind), t0, t1)
    else:
        info = analyze(path, kind, t0, min(t1, t0 + FULL_MAX))
    if words is not None and info["kind"] == "music":
        words = [(x, y) for x, y in words if t0 - 1 <= x <= t1 + 1]
    head = f"{label}" + (f" [{t0:.1f}-{t1:.1f} s]" if (t0 > 0 or t1 < full - 0.05) else "")
    text = describe(info, words if words is not None else None)
    if info["kind"] == "sfx" and info.get("clap"):
        note = neighbors_line(info["clap"]["vec"], file_key(path)) or note
    return "\n".join(x for x in (head, text, note) if x)


def project_search(p, query: str = "", like: str = "", scope: str = "all", top: int = 8, category: str = "") -> str:
    """Căutarea în bibliotecă după sens (text în engleză) sau după un sunet (`like` = asset / sfx: / music:)."""
    query = " ".join(str(query or "").split())
    if bool(query) == bool(like):
        raise ValueError("dă fie query (o descriere în ENGLEZĂ, ex. „metal door slam”), fie like=<asset sau sfx:/music:>")
    if query and not 2 <= len(query) <= 200:
        raise ValueError("query: o descriere scurtă, în engleză")
    if scope not in ("all", "sfx", "music"):
        raise ValueError("scope: all | sfx | music")
    made = ""
    have = set(load_index()["ids"])
    todo = [f for f in library_files() if f["id"] not in have]
    if todo:  # fișierele noi se indexează aici, câte INDEX_STEP pe apel (un apel MCP nu stă minute întregi)
        r = index_library(progress=None, limit=INDEX_STEP)
        left = len(library_files()) - r["files"]
        made = f" (index nou: {r['new']} fișiere în {r['seconds']:.0f} s" + (
            f"; mai sunt {left} neindexate: repetă căutarea sau rulează `vedit-listen index`)" if left > 0 else ")")
    vec = None
    if like:
        if ":" in like and like.split(":", 1)[0] in ("sfx", "music"):
            path = str(resolve_library(like))
        else:
            path = p._asset(like).path
        vec = vector_of(path)
    hits = search(query, vec, scope, max(1, min(int(top), 25)), category)
    if like:
        hits = [h for h in hits if h["id"] != like][:top]
    return format_hits(hits, f"audio_search „{query or like}”{made}")


# ============================================================== CLI
def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(prog="vedit-listen", description="ascultă fișiere audio (muzică, sfx, voce)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("describe", help="descrierea unui fișier")
    d.add_argument("file")
    d.add_argument("--kind", default="auto", choices=["auto", "music", "sfx", "voice"])
    d.add_argument("--start", type=float, default=0.0)
    d.add_argument("--end", type=float, default=0.0)
    d.add_argument("--json", action="store_true")
    d.add_argument("--no-cache", action="store_true")
    i = sub.add_parser("index", help="indexul CLAP al bibliotecii (sfx + muzică)")
    i.add_argument("--limit", type=int, default=0)
    s = sub.add_parser("search", help="caută în bibliotecă după text (engleză) sau după alt fișier")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--like", default="")
    s.add_argument("--scope", default="all", choices=["all", "sfx", "music"])
    s.add_argument("--top", type=int, default=8)
    sub.add_parser("models", help="descarcă modelele (o dată) și verifică sha256")
    v = sub.add_parser("verify-sfx", help="sunetele al căror tip din index nu e printre primele 3 ale CLAP")
    v.add_argument("--move", action="store_true", help="mută-le la tipul câștigător (doar source=sonniss)")
    v.add_argument("--drop", action="store_true", help="șterge-le din bibliotecă (doar source=sonniss)")
    v.add_argument("--all", action="store_true", help="arată toate exemplele, nu doar 10")
    a = ap.parse_args(argv)
    if a.cmd == "describe":
        info = analyze(a.file, a.kind, a.start, a.end or None, use_cache=not a.no_cache,
                       progress=lambda m: print(m, file=sys.stderr))
        if a.json:
            print(json.dumps({k: v for k, v in info.items() if k != "clap"}, ensure_ascii=False, indent=1))
        else:
            print(describe(info))
    elif a.cmd == "index":
        print(index_library(limit=a.limit))
    elif a.cmd == "search":
        like = vector_of(a.like) if a.like else None
        print(format_hits(search(a.query, like, a.scope, a.top), f"„{a.query or Path(a.like).name}”"))
    elif a.cmd == "verify-sfx":
        if a.move and a.drop:
            ap.error("--move sau --drop, nu amândouă")
        from . import sfxlib

        total = sum(len(v) for v in sfxlib.index().values())
        sus = verify_sfx(progress=lambda m: print(m, file=sys.stderr))
        print(format_verify(sus, total, examples=len(sus) if a.all else 10))
        if a.move or a.drop:
            print(apply_verify(sus, "move" if a.move else "drop"))
    elif a.cmd == "models":
        for n in MODELS:
            print(n, model_dir(n))


if __name__ == "__main__":
    main()
