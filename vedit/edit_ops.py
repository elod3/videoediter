"""Operații de montaj avansate: viteză, freeze, efecte, motion graphics, efecte sonore, multicam, stabilizare.

Mixin pentru Project (aceleași reguli: orice mutație prin `self.edit()`, erori clare pe care agentul le poate corecta).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
from .imgio import imread, imwrite

import numpy as np
from pathlib import Path

from .timeline import EFFECTS, GRAPHICS, SFX_KINDS, Chapter, Clip, Crop, Graphic, Sfx, Split, Timeline


def _ids(spec: str) -> list[str]:
    return [x for x in re.split(r"[,\s]+", spec.strip()) if x]


def _new_id(prefix: str, used: set[str]) -> str:
    n = 0
    while f"{prefix}{n}" in used:
        n += 1
    return f"{prefix}{n}"


# tipuri al căror „center” implicit cade peste față -> se plasează automat în zona liberă
AUTO_POS_KINDS = frozenset({"title_card", "kinetic", "quote_card", "spec_card", "list", "counter",
                            "mask_reveal", "chapter_num", "line_grid", "typewriter"})
# tipuri cu panou (fundal închis) -> opacitatea se adaptează la luminozitatea zonei (contrast garantat)
PANEL_KINDS = frozenset({"quote_card", "spec_card", "stat_badge", "lower_third", "callout", "cta"})


def _in_range(tl: Timeline, t0: float, t1: float) -> list[Clip]:
    """Taie la t0 și t1, apoi întoarce clipurile aflate complet în [t0, t1) (timp de montaj)."""
    if t1 <= t0:
        raise ValueError("end trebuie să fie > start")
    tl.split_at(t0)
    tl.split_at(t1)
    # split_at nu lasă bucăți sub 2 cadre, deci o margine la mai puțin de 2 cadre de t0/t1 e chiar t0/t1
    tol = 2 / tl.fps + 1e-3
    return [c for c, s in zip(tl.clips, tl.starts()) if s >= t0 - tol and s + c.duration <= t1 + tol]


def _ranges_tag(track: dict) -> str:
    """Masca făcută doar pentru unele intervale (sursă lungă) are în nume intervalele, ca să nu fie refolosită
    la alt montaj."""
    import hashlib

    r = track.get("ranges")
    return "_" + hashlib.sha1(repr(r).encode()).hexdigest()[:8] if r else ""


def _parse_keyframes(v) -> list:
    """Keyframe-uri pentru clip_animate: listă Python sau text JSON de {t, x, y, scale, rot, opacity}."""
    from .timeline import Keyframe
    if isinstance(v, (list, tuple)):
        raw = list(v)
    elif isinstance(v, str) and v.strip().startswith("["):
        raw = json.loads(v)
    else:
        raise ValueError('keyframes: listă JSON de {t, x, y, scale, rot, opacity}, '
                         'ex. [{"t":0,"scale":0.6},{"t":2,"x":0.8,"scale":1}]')
    if not raw:
        raise ValueError("clip_animate are nevoie de cel puțin un keyframe")
    if len(raw) > 12:
        raise ValueError("maxim 12 keyframe-uri")
    out = []
    for i, k in enumerate(raw):
        if not isinstance(k, dict) or "t" not in k:
            raise ValueError(f"keyframe {i}: format {{t, x, y, scale, rot, opacity}} (t obligatoriu)")
        kf = Keyframe(**{f: k[f] for f in ("t", "x", "y", "scale", "rot", "opacity") if f in k})
        if kf.t < 0:
            raise ValueError(f"keyframe {i}: t trebuie să fie >= 0")
        if not (0 <= kf.x <= 1 and 0 <= kf.y <= 1):
            raise ValueError(f"keyframe {i}: x și y sunt normalizate (0..1)")
        if not 0.05 <= kf.scale <= 4:
            raise ValueError(f"keyframe {i}: scale între 0.05 și 4")
        if not -360 <= kf.rot <= 360:
            raise ValueError(f"keyframe {i}: rot între -360 și 360 de grade")
        if not 0 <= kf.opacity <= 1:
            raise ValueError(f"keyframe {i}: opacity între 0 și 1")
        out.append(kf)
    out.sort(key=lambda z: z.t)
    return out


def _parse_effects(v) -> list:
    """Efectele din fx_chain: listă Python / text JSON de {name, params} sau 'nume:param=val|nume'."""
    from .timeline import FxStep
    if isinstance(v, (list, tuple)):
        raw = list(v)
    elif isinstance(v, str) and v.strip().startswith("["):
        raw = json.loads(v)
    else:
        raw = [x.strip() for x in str(v).split("|") if x.strip()]
    if not raw:
        raise ValueError("fx_chain are nevoie de cel puțin un efect")
    if len(raw) > 12:
        raise ValueError("maxim 12 efecte în lanț")
    out = []
    for e in raw:
        if isinstance(e, dict):
            out.append(FxStep(name=str(e.get("name", "")).strip(), params=dict(e.get("params", {}))))
        elif isinstance(e, str):
            name, _, rest = e.partition(":")
            params: dict = {}
            for part in rest.split(","):
                if "=" in part:
                    k, val = part.split("=", 1)
                    val = val.strip()
                    try:
                        params[k.strip()] = float(val)
                    except ValueError:
                        params[k.strip()] = val
            out.append(FxStep(name=name.strip(), params=params))
        else:
            raise ValueError("efect: {name, params} sau 'nume:param=valoare'")
    return out


def demucs_bin() -> str | None:
    """Demucs: VEDIT_DEMUCS, PATH sau ~/.local/opt/demucs-venv (instalat separat: aduce PyTorch, nu intră în vedit)."""
    for c in (os.environ.get("VEDIT_DEMUCS"), shutil.which("demucs"),
              str(Path.home() / ".local/opt/demucs-venv/bin/demucs")):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def time_now() -> str:
    import time

    return time.strftime("%Y-%m-%d %H:%M")


class EditOps:
    # ------------------------------------------------------------------ viteză și freeze
    def speed_set(self, clip_ids: str, speed: float) -> str:
        """Viteză constantă (0.25-4). Sunetul își păstrează tonul; subtitrările trebuie refăcute după."""
        if not 0.25 <= speed <= 4:
            raise ValueError("speed între 0.25 (slow motion) și 4")
        ids = self._clip_ids(clip_ids)
        with self.edit() as tl:
            for c in tl.clips:
                if c.id in ids:
                    c.speed = round(speed, 4)
                    c.speed_to = c.ramp_span = None
        return f"{self._captions_note()}{self.tl.view()}"

    def speed_ramp(self, clip_id: str, speed_from: float = 1.0, speed_to: float = 2.5, steps: int = 0) -> str:
        """Speed ramp. steps=0 (implicit): rampă LINĂ, viteza se schimbă continuu în același clip (Clip.speed_to).
        steps 2-12: clipul împărțit în bucăți cu viteze care cresc/scad treptat (varianta veche, în trepte)."""
        if not (0.25 <= speed_from <= 4 and 0.25 <= speed_to <= 4):
            raise ValueError("vitezele între 0.25 și 4")
        if steps == 0:
            with self.edit() as tl:
                c = tl.clip(clip_id)
                c.speed, c.speed_to = round(speed_from, 4), round(speed_to, 4)
                c.ramp_span = [c.src_in, c.src_out]
                if c.body < 0.1:
                    raise ValueError("clipul ar ieși mai scurt de 0.1 s")
            c = self.tl.clip(clip_id)
            return (f"{clip_id}: rampă lină {speed_from:g}x → {speed_to:g}x, {c.src_out - c.src_in:.2f}s sursă → "
                    f"{c.body:.2f}s pe montaj\n{self._captions_note()}{self.tl.view()}")
        if not 2 <= steps <= 12:
            raise ValueError("steps între 2 și 12")
        with self.edit() as tl:
            c = tl.clip(clip_id)
            i = tl.clips.index(c)
            span = (c.src_out - c.src_in) / steps
            if span < 0.08:
                raise ValueError("clipul e prea scurt pentru atâtea trepte")
            used = {x.id for x in tl.clips}
            parts = []
            for k in range(steps):
                p = c.model_copy(deep=True)
                if k:
                    p.id = _new_id(f"{c.id}s", used)
                    used.add(p.id)
                    p.transition = None
                p.src_in = round(c.src_in + k * span, 3)
                p.src_out = round(c.src_out if k == steps - 1 else c.src_in + (k + 1) * span, 3)
                # ease-in-out între viteze: tranziția de ritm se simte naturală
                x = (k + 0.5) / steps
                e = x * x * (3 - 2 * x)
                p.speed = round(speed_from + (speed_to - speed_from) * e, 3)
                p.freeze = c.freeze if k == steps - 1 else 0.0
                p.anim = None
                parts.append(p)
            tl.clips[i:i + 1] = parts
        return f"{self._captions_note()}{self.tl.view()}"

    def freeze_frame(self, clip_id: str, seconds: float = 1.0) -> str:
        """Îngheață ultimul cadru al clipului `seconds` secunde (0 = scoate). Bun cu un title_card sau callout peste."""
        if not 0 <= seconds <= 6:
            raise ValueError("freeze între 0 și 6 secunde")
        with self.edit() as tl:
            tl.clip(clip_id).freeze = round(seconds, 3)
        return f"{self._captions_note()}{self.tl.view()}"

    def _captions_note(self) -> str:
        return "Durata s-a schimbat: subtitrările, graficele, B-roll-ul și efectele sonore s-au mutat odată cu " \
            "vorbirea; verifică-le în preview.\n" if self.tl.captions or self.tl.graphics else ""

    # ------------------------------------------------------------------ efecte vizuale
    def clip_fx(self, clip_ids: str, effects: str = "", mode: str = "add") -> str:
        """Efecte vizuale pe clipuri: add / set / clear. Lista: EFFECTS."""
        fx = _ids(effects)
        bad = [f for f in fx if f not in EFFECTS]
        if bad:
            raise ValueError(f"efecte necunoscute: {', '.join(bad)}; disponibile: {', '.join(EFFECTS)}")
        if mode not in ("add", "set", "clear"):
            raise ValueError("mode: add, set sau clear")
        ids = self._clip_ids(clip_ids)
        with self.edit() as tl:
            for c in tl.clips:
                if c.id not in ids:
                    continue
                if mode == "clear":
                    c.fx = [f for f in c.fx if f not in fx] if fx else []
                elif mode == "set":
                    c.fx = fx
                else:
                    c.fx = c.fx + [f for f in fx if f not in c.fx]
        return self.tl.view()

    def clip_nodes(self, clip_ids: str, graph: str = "") -> str:
        """Graful de noduri (JSON {nodes, edges}) pe clipuri; graph gol îl scoate. Vezi vedit/nodes.py."""
        import json

        from .nodes import CATALOG
        from .timeline import NodeGraph

        ids = _ids(clip_ids)
        g = None
        if graph.strip():
            try:
                g = NodeGraph.model_validate(json.loads(graph))
            except json.JSONDecodeError as e:
                raise ValueError(f"graph nu e JSON valid: {e}") from e
        with self.edit() as tl:
            found = {c.id for c in tl.clips}
            missing = [i for i in ids if i not in found]
            if missing:
                raise KeyError(f"clipuri inexistente: {', '.join(missing)}")
            for c in tl.clips:
                if c.id in ids:
                    c.nodes = g.model_copy(deep=True) if g else None
        if not g:
            return f"noduri scoase de pe {', '.join(ids)}"
        used = [n.type for n in g.nodes if n.type not in ("in", "out")]
        return f"{', '.join(ids)}: {len(used)} noduri ({', '.join(CATALOG[t]['label'] for t in used)})"

    def stabilize(self, aid: str, smoothing: int = 15, off: bool = False) -> str:
        """Stabilizare vidstab în două treceri; fișierul stabilizat se folosește la randare în locul sursei."""
        from .ff import FFError, has_filter, run

        m = self._asset(aid)
        if not m.has_video:
            raise ValueError(f"{aid} nu are video")
        if off:
            with self.edit() as tl:
                tl.stabilized.pop(aid, None)
            return f"{aid}: stabilizarea scoasă"
        if not 5 <= smoothing <= 60:
            raise ValueError("smoothing între 5 (ușor) și 60 (foarte lin)")
        cache = self.dir / "cache"
        out = cache / f"{aid}.stab{smoothing}.mp4"
        if not out.exists():
            src = os.path.abspath(m.path)
            tmp = cache / f".{out.name}"
            enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "copy"]
            r = 32 if smoothing < 30 else 64  # rx/ry: multipli de 16, maxim 64
            simple = f"deshake=rx={r}:ry={r}:edge=mirror,unsharp=5:5:0.6"      # o trecere, mai puțin lin, dar merge oriunde
            trf = f"{aid}.trf"
            # ascii întâi: ffmpeg-ul de Mac din pachet nu-și poate citi fișierul binar; cele vechi nu știu opțiunea
            for form in ("fileformat=ascii:", "") if has_filter("vidstabdetect") else ():
                try:
                    run(["-y", "-i", src, "-vf", f"vidstabdetect=shakiness=6:accuracy=12:{form}result={trf}", "-f", "null", "-"],
                        cwd=str(cache))
                    run(["-y", "-i", src, "-vf", f"vidstabtransform=input={trf}:smoothing={smoothing}:zoom=0:optzoom=1,unsharp=5:5:0.6",
                         *enc, str(tmp)], cwd=str(cache))
                    break
                except FFError:
                    continue
            else:
                run(["-y", "-i", src, "-vf", simple, *enc, str(tmp)], cwd=str(cache))
            tmp.replace(out)
        with self.edit() as tl:
            tl.stabilized[aid] = str(out.resolve())
        return f"{aid}: stabilizat (smoothing {smoothing}); marginile se decupează ușor (optzoom)"

    def voice_isolate(self, aid: str, off: bool = False) -> str:
        """Vocea separată de vânt, trafic, muzică de fond (Demucs htdemucs_ft): fișierul rezultat devine sunetul
        asset-ului la randare. Mai bun decât reducerea de zgomot când zgomotul nu e constant."""
        import subprocess
        import tempfile

        from . import analyze
        from .ff import run

        m = self._asset(aid)
        if not m.has_audio:
            raise ValueError(f"{aid} nu are sunet")
        if off:
            with self.edit() as tl:
                tl.voice.pop(aid, None)
            return f"{aid}: vocea separată scoasă, sunetul e din nou cel original"
        exe = demucs_bin()
        if exe is None:
            raise RuntimeError("Demucs nu e instalat: python -m venv ~/.local/opt/demucs-venv && "
                               "~/.local/opt/demucs-venv/bin/pip install demucs (sau VEDIT_DEMUCS=calea către demucs)")
        out = self.dir / "cache" / f"{aid}.voice.m4a"
        if not out.exists():
            with tempfile.TemporaryDirectory(prefix="vedit_voice_") as d:
                wav = os.path.join(d, "in.wav")
                run(["-y", "-i", os.path.abspath(m.path), "-vn", "-ac", "2", "-ar", "44100", wav], timeout=1800)
                r = subprocess.run([exe, "--two-stems=vocals", "-n", "htdemucs_ft", "-o", d, wav],
                                   capture_output=True, text=True, timeout=max(1800, int(m.duration * 30)))
                voc = Path(d) / "htdemucs_ft" / "in" / "vocals.wav"
                if r.returncode or not voc.exists():
                    raise RuntimeError("Demucs a eșuat: " + (r.stderr or r.stdout).strip()[-300:])
                tmp = out.with_name(f".{out.name}")
                # aceeași durată ca sursa (apad + tăiere), ca timpii din transcript să rămână buni
                run(["-y", "-i", str(voc), "-af", f"apad,atrim=0:{m.duration:.3f}", "-c:a", "aac", "-b:a", "256k",
                     "-f", "mp4", str(tmp)], timeout=1800)
                tmp.replace(out)
        sil = analyze.silences_auto(m.path, 0.3)
        with self.edit() as tl:
            tl.voice[aid] = str(out.resolve())
            tl.audio_fx.pop(aid, None)      # reducerea de zgomot era calibrată pe sunetul vechi
        note = ""
        if sil:  # nivelul tipic din pauze (mediana anvelopei: marginile pauzelor țin cozi de cuvinte)
            from .cutcheck import HOP, envelope

            def pauses(path: str) -> float:
                e = envelope(path)
                return float(np.median(np.concatenate([e[int(x / HOP):int(y / HOP)] for x, y in sil])))

            note = f"; zgomotul din pauze {pauses(m.path):.0f} → {pauses(str(out)):.0f} dBFS"
        return (f"{aid}: vocea separată e sunetul lui la randare{note}. Peste ea: audio_clean(preset=\"voice\") "
                "pentru EQ și compresor; ascultă un preview (consoanele pot ieși moi)")

    def _matte(self, aid: str, spans: list[tuple[float, float]], keep: str = "subject") -> str:
        """Masca persoanei pentru asset, doar pe intervalele `spans` din sursă (bucăți de 10 s refolosite; restul
        rămâne negru). keep: subject (omul + scaunul / obiectele lui) sau person (doar omul; cu RVM)."""
        from .segment import backend, matte_spans, matte_video

        m = self._asset(aid)
        # motorul în nume: o mască MODNet veche nu se refolosește când decupăm cu RVM (și invers)
        out = self.dir / "cache" / (f"{aid}.matte.mp4" if backend() == "modnet" else f"{aid}.matte-rvm-{keep}.mp4")
        if (self.s.meta.get(aid) or {}).get("source") == "image":  # poză: o mască, repetată cât clipul
            if not out.exists():
                matte_video(os.path.abspath(m.path), str(out), m.width, m.height, still=m.duration, keep=keep)
            return str(out.resolve())
        # fără rezervă: un trim care iese din bucățile calculate e completat la randare (ensure_mattes)
        matte_spans(os.path.abspath(m.path), str(out), m.width, m.height, m.duration, spans, keep=keep)
        return str(out.resolve())

    def _matte_spans(self, tl, clips) -> dict[str, list[tuple[float, float]]]:
        """Intervalele din sursă (pe asset-ul afișat) ale clipurilor date."""
        need: dict[str, list[tuple[float, float]]] = {}
        for c in clips:
            va = c.angle or c.asset
            need.setdefault(va, []).append((tl.angle_time(c, va, c.src_in), tl.angle_time(c, va, c.src_out)))
        return need

    def ensure_mattes(self) -> int:
        """Înainte de randare: măștile persoanei acoperă toate clipurile care le folosesc (un clip adăugat / mutat
        după `background` ar ieși altfel fără persoană). Calculează doar bucățile lipsă; întoarce câte asset-uri."""
        tl = self.tl
        if not tl.mattes:
            return 0
        behind = [(m.start, m.end) for m in tl.motion if m.behind] + [(g.start, g.end) for g in tl.graphics if g.behind]
        users = [c for c, s in zip(tl.clips, tl.starts()) if not c.split and (c.angle or c.asset) in tl.mattes and (
            c.bg or any(a < s + c.duration and b > s for a, b in behind))]
        n = 0
        for aid, spans in self._matte_spans(tl, users).items():
            keep = next((c.bg.matte for c in users if c.bg and (c.angle or c.asset) == aid), "subject")
            path = self._matte(aid, spans, keep)
            if os.path.abspath(tl.mattes[aid]) != path:
                with self.edit() as t:
                    t.mattes[aid] = path
            n += 1
        return n

    def background(self, clip_ids: str, mode: str = "blur", value: str = "", scale: float = 1.0, x: float = 0.5,
                   y: float = 1.0, move: float = 0.0, matte: str = "auto") -> str:
        """Fundalul din spatele persoanei, fără green screen: blur (portret), color (#RRGGBB), asset (poză / clip
        de fundal), none (original). Prima dată calculează masca persoanei, doar pe bucățile de sursă folosite
        (~3x durata lor pe un laptop; refolosită apoi)."""
        from .captions import norm_hex
        from .timeline import Background

        if mode not in ("blur", "color", "asset", "bw", "dim", "studio", "silhouette", "none"):
            raise ValueError("mode: blur, bw, dim, color, asset, studio, silhouette sau none")
        if matte not in ("auto", "subject", "person"):
            raise ValueError("matte: auto, subject (omul + scaunul / obiectele lui) sau person (doar omul)")
        if matte == "auto":
            # pe un fundal nou, scaunul și petele pe care le adaugă MODNet rămân ca bucăți din camera veche;
            # pe blur / bw / dim fundalul e chiar cadrul, deci acolo nu se văd și țin obiectele omului
            matte = "person" if mode in ("color", "asset", "studio", "silhouette") else "subject"
        if mode == "color":
            value = norm_hex(value or "#101010")
        if mode in ("studio", "silhouette") and value:
            value = norm_hex(value)
        moving = scale < 0.999 or abs(x - 0.5) > 1e-3 or abs(y - 1.0) > 1e-3
        if moving and mode not in ("color", "asset", "studio", "silhouette"):
            raise ValueError("scale/x/y (persoana mutată) merg doar pe un fundal nou: color, asset, studio sau "
                             "silhouette (la blur/bw/dim fundalul e chiar cadrul, s-ar vedea persoana de două ori)")
        if mode == "asset":
            bm = self._asset(value)
            if not bm.has_video:
                raise ValueError(f"{value} nu are imagine (fundalul e o poză sau un clip)")
        ids = self._clip_ids(clip_ids)
        clips = [c for c in self.tl.clips if c.id in ids]
        if any(c.split for c in clips):
            raise ValueError("fundalul nu merge pe clipuri split-screen")
        mattes = {}
        if mode != "none":
            # masca trebuie să acopere toate clipurile cu fundal (vechi și noi), doar pe bucățile lor din sursă
            need = self._matte_spans(self.tl, [c for c in self.tl.clips if c.id in ids or c.bg])
            for aid, spans in need.items():
                if not self._asset(aid).has_video:
                    raise ValueError(f"{aid} nu are imagine")
                mattes[aid] = self._matte(aid, spans, matte)
        feet = {c.id: self._foot_line(c, mattes) for c in clips} if mode != "none" else {}
        with self.edit() as tl:
            tl.mattes.update(mattes)
            for c in tl.clips:
                if c.id in ids:
                    c.bg = None if mode == "none" else Background(mode=mode, value=value, scale=scale, x=x, y=y,
                                                                         move=move, foot=feet.get(c.id, 1.0),
                                                                         matte=matte)
            self._refresh_scenes(tl)  # scena blocurilor, pe montajul cu fundalul nou (același pas de undo)
        note = f", persoana la {scale:.0%} în ({x:.2f}, {y:.2f})" + (f" în {move:g} s" if move else "") if moving else ""
        return (f"fundal {mode} pe {len(ids)} clipuri{note}; verifică marginile (păr, mâini) cu frames_look\n"
                f"{self.tl.view()}")

    def _foot_line(self, c, mattes: dict[str, str]) -> float:
        """Rândul (0..1 din cadrul final) unde se termină persoana: din masca de la mijlocul clipului, cu încadrarea
        clipului. Acolo cade umbra de contact pe fundalul de studio. 1.0 = la marginea de jos (sau necunoscut)."""
        from .render import crop_box
        from .style import grab_frame

        va = c.angle or c.asset
        path = mattes.get(va) or self.tl.mattes.get(va)
        if not path or not os.path.exists(path):
            return 1.0
        m = self._asset(va)
        t = self.tl.angle_time(c, va, (c.src_in + c.src_out) / 2)
        fr = grab_frame(path, t, m.width, m.height, width=240)
        if fr is None:
            return 1.0
        _cw, ch, _cx, cy = crop_box(m.width, m.height, self.tl.width, self.tl.height, c)
        k = fr.shape[1] / m.width
        rows = np.nonzero((fr[..., 0] > 128).sum(1) > max(2, fr.shape[1] * 0.01))[0]
        if not len(rows):
            return 1.0
        return round(min(max((rows[-1] / k - cy) / ch, 0.0), 1.0), 4)

    def broll_key(self, bid: str, color: str = "#00FF00") -> str:
        """Green screen pe un B-roll: fundalul de culoarea `color` devine transparent. color='none' scoate."""
        from .captions import norm_hex

        key = None if color.lower() == "none" else norm_hex(color)
        with self.edit() as tl:
            b = next((x for x in tl.broll if x.id == bid), None)
            if b is None:
                raise KeyError(f"B-roll inexistent: {bid}")
            b.chroma = key
        return self.tl.view()

    # ------------------------------------------------------------------ compoziție liberă (poziție / efecte / text)
    def clip_animate(self, clip_id: str, keyframes) -> str:
        """Compoziție liberă pe un clip: poziție (x, y), scară (scale), rotație (rot) și opacitate, în timp.

        keyframes = listă de {t, x, y, scale, rot, opacity}; t = secunde de la începutul clipului. Randarea
        interpolează liniar între puncte (capetele constante); între ele clipul se mișcă peste un fundal negru.
        """
        ks = [] if (keyframes is None or (isinstance(keyframes, str) and keyframes.strip() in ("", "[]"))) \
            else _parse_keyframes(keyframes)
        with self.edit() as tl:
            tl.clip(clip_id).animate = ks
        return f"{clip_id}: {len(ks)} keyframe-uri (poziție/scară/rotație/opacitate)\n{self.tl.view()}"

    def fx_chain(self, clip_id: str, effects) -> str:
        """Lanț de efecte parametrizate pe un clip, în ordine, din LISTĂ ALBĂ (vedit/fxchain.py).

        effects = listă de {name, params} sau text 'nume:param=val|nume'. Niciodată filtre ffmpeg arbitrare:
        doar efectele din listă, cu parametri validați (interval + tip).
        """
        from .fxchain import compile_step
        steps = _parse_effects(effects)
        for s in steps:  # validare: nume în listă albă + parametri în interval
            compile_step(s, self.tl.width, self.tl.height)
        with self.edit() as tl:
            tl.clip(clip_id).fx_chain = steps
        names = ", ".join(s.name for s in steps)
        return f"{clip_id}: lanț de efecte [{names}]\n{self.tl.view()}"

    def text_overlay(self, start: float, end: float, text: str, x: float | None = None, y: float | None = None,
                     size: float | None = None, color: str = "", anim: str = "fade", anim_dur: float = 0.4,
                     position: str = "top") -> str:
        """Text liber peste montaj (timp de montaj): poziție liberă (x, y normalizat) sau `position`,
        mărime (`size` din latura mică), culoare #RRGGBB și animație.

        anim: none / fade / pop / slide_up / slide_left / wipe. Cu x, y textul se centrează pe punctul dat.
        """
        from .timeline import TextOverlay
        if end <= start:
            raise ValueError("end trebuie să fie > start")
        if not text.strip():
            raise ValueError("text_overlay are nevoie de text")
        if len(text) > 120:
            raise ValueError("textul: maxim 120 de caractere")
        for n, v in (("x", x), ("y", y)):
            if v is not None and not 0 <= v <= 1:
                raise ValueError(f"{n} e normalizat: între 0 și 1")
        if size is not None and not 0.01 <= size <= 0.5:
            raise ValueError("size trebuie să fie între 0.01 și 0.5 din latura mică")
        if anim not in ("none", "fade", "pop", "slide_up", "slide_left", "wipe"):
            raise ValueError("anim: none, fade, pop, slide_up, slide_left sau wipe")
        if not 0 <= anim_dur <= 5:
            raise ValueError("anim_dur: între 0 și 5 secunde")
        with self.edit() as tl:
            tl.texts.append(TextOverlay(start=round(start, 3), end=round(end, 3), text=text, position=position,
                                        x=x, y=y, size=size, color=color or None, anim=anim, anim_dur=anim_dur))
        return f"text „{text[:30]}” @{start:.2f}-{end:.2f}s ({anim})\n{self.tl.view()}"

    # ------------------------------------------------------------------ motion graphics
    def graphic_add(self, kind: str, start: float, end: float, **fields) -> str:
        from . import compose
        from .graphics import graphic_box, validate

        if kind not in GRAPHICS:
            raise ValueError(f"grafic necunoscut; disponibile: {', '.join(GRAPHICS)}")
        dur = self.tl.duration
        if start >= dur:
            raise ValueError(f"start={start} e după finalul montajului ({dur:.2f}s)")
        s0, s1 = round(max(start, 0), 3), round(min(end, dur), 3)
        fields = {k: v for k, v in fields.items() if v not in (None, "")}
        if fields.get("behind") and kind not in ("title_card", "kinetic", "counter", "list",
                                                 "mask_reveal", "chapter_num", "quote_card"):
            raise ValueError("behind (text în spatele persoanei) merge la title_card, kinetic, counter, list, "
                             "mask_reveal, chapter_num și quote_card")
        if isinstance(fields.get("items"), str):
            fields["items"] = [x.strip() for x in fields["items"].split("|") if x.strip()]
        # plasare automată: fără poziție explicită, graficul alege zona liberă (nu peste față / subtitrare)
        note = ""
        g = Graphic(id=_new_id("g", {x.id for x in self.tl.graphics}), kind=kind, start=s0, end=s1, **fields)
        if ("position" not in fields and not fields.get("behind") and kind in AUTO_POS_KINDS
                and self._cropped_at(s0, s1)):
            boxes = self.output_face_boxes(s0, s1)
            if boxes:
                band = (compose.caption_band(self.tl.caption_style)
                        if any(cp.start < s1 and cp.end > s0 for cp in self.tl.captions) else None)
                gb = graphic_box(g, self.tl.width, self.tl.height)
                pos, why = compose.pick_zone(boxes, band, (gb[3] - gb[1]) if gb else None)
                if pos is None:
                    return (f"grafic {kind} NEadăugat: ar acoperi fața în intervalul {s0:.2f}-{s1:.2f}s ({why}). "
                            f"Mută intervalul, reîncadrează (reframe cx/cy) sau dă position explicit.")
                g.position = pos
                note = f" (plasat {pos}: {why})"
        if kind in PANEL_KINDS and "panel_alpha" not in fields:  # contrast garantat pe fundal luminos
            alpha = self._graphic_panel_alpha(s0, g.position)
            if alpha:
                g.panel_alpha = alpha
        validate(g)
        with self.edit() as tl:
            tl.graphics.append(g)
            if g.behind:
                self._mattes_under(tl, g.start, g.end)
        if g.behind:
            note = " (în spatele persoanei)"
        return f"{g.id} adăugat{note}\n{self.tl.view()}"

    def _mattes_under(self, tl, start: float, end: float) -> int:
        """Masca persoanei pentru clipurile de sub [start, end] (pentru ce trece prin spatele ei). Întoarce câte."""
        n = 0
        for c, s in zip(tl.clips, tl.starts()):
            va = c.angle or c.asset
            if not c.split and s < end and s + c.duration > start and self._asset(va).has_video:
                # doar bucățile clipului de aici; masca asset-ului le păstrează și pe cele calculate înainte
                tl.mattes[va] = self._matte(va, self._matte_spans(tl, [c])[va], c.bg.matte if c.bg else "subject")
                n += 1
        return n

    def beat_fx(self, kind: str, start: float = 0.0, end: float = -1.0, every: int = 1, strength: float = 1.0,
                off: bool = False) -> str:
        """Puls pe beat-urile muzicii de pe timeline (Timeline.music), între start și end (montaj).
        off=True scoate toate pulsurile din [start, end] (sau toate, fără interval)."""
        from .timeline import BeatFx

        tl = self.tl
        end = tl.duration if end < 0 else min(end, tl.duration)
        if off:
            with self.edit() as t2:
                t2.beat_fx = [b for b in t2.beat_fx if b.end <= start or b.start >= end]
            return f"pulsuri scoase\n{self.tl.view()}"
        if kind not in ("flash", "punch", "rgb"):
            raise ValueError("kind: flash (luminează), punch (zoom scurt) sau rgb (RGB split)")
        if not tl.music:
            raise ValueError("timeline-ul nu are muzică: pulsurile urmează beat-urile ei (music_set / beat_montage)")
        if not 1 <= every <= 8:
            raise ValueError("every: la câte beat-uri un puls (1-8)")
        if end - start < 0.3:
            raise ValueError("intervalul e prea scurt")
        bt = self.beats(tl.music.asset)
        if not bt.beats or bt.bpm <= 0:
            raise ValueError("nu găsesc beat-uri în muzică")
        period = 60.0 / bt.bpm * every
        on_tl = [b - tl.music.src_in for b in bt.beats if b - tl.music.src_in >= start - 1e-3]
        if not on_tl:
            raise ValueError("niciun beat în interval")
        overlap = [b.id for b in tl.beat_fx if b.kind == kind and b.start < end and b.end > start]
        if overlap:
            raise ValueError(f"există deja {kind} pe porțiunea asta ({', '.join(overlap)}); scoate-l cu off=true")
        with self.edit() as t2:
            bf = BeatFx(id=_new_id("p", {x.id for x in t2.beat_fx}), kind=kind, start=round(start, 3), end=round(end, 3),
                        period=round(period, 4), offset=round(on_tl[0], 4), strength=strength)
            t2.beat_fx.append(bf)
        n = int((end - on_tl[0]) / period) + 1
        return f"{bf.id}: {kind} pe ~{n} beat-uri ({bt.bpm:.1f} BPM, la fiecare {every})\n{self.tl.view()}"

    def _scene_at(self, t: float) -> dict:
        """Ce se vede la timpul t în cadrul final: fața cea mai mare și luminozitatea pe trei benzi orizontale.
        Blocurile de motion le primesc ca _scene: text închis pe fundal deschis, text care ocolește fața."""
        import cv2

        tl = self.tl
        if not tl.clips:
            return {}
        for c, s in zip(tl.clips, tl.starts()):
            if s <= t < s + c.duration or c is tl.clips[-1]:
                break
        from .ff import FFError

        try:
            jpg = self.clip_frame(c.id, min(max(t - s, 0.0), c.duration - 0.05), max_side=480)
        except (FFError, OSError, KeyError, ValueError):  # cadrul nu se poate randa: blocul merge și fără
            return {}
        im = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            return {}
        luma = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        b = c.bg
        if b and b.mode in ("color", "studio", "silhouette"):
            # fundal nou: lumina vine din culoarea lui (clip_frame arată încă cadrul original)
            col = b.value or {"silhouette": "#FFFFFF", "studio": "#E9E7E3"}.get(b.mode, "#101010")
            rgb = [int(col.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
            lv = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255.0
            luma = np.full_like(luma, lv)
        bands = [round(float(x.mean()), 3) for x in np.array_split(luma, 3, axis=0)]
        # 12 benzi pentru cerneala textului: pe 3 benzi, banda din mijloc a unui vertical amestecă cerul / fața
        # (deschise) cu un pulover închis de sub ele, iar textul pus pe pulover ieșea cu cerneală închisă
        fine = [round(float(x.mean()), 3) for x in np.array_split(luma, 12, axis=0)]
        out: dict = {"luma": bands, "luma12": fine, "tone": "light" if float(luma.mean()) > 0.58 else "dark"}
        try:
            from .faces import get_detector

            faces = get_detector()(im)
        except (ImportError, RuntimeError, cv2.error):  # fără model de fețe: blocul își alege singur locul
            faces = []
        if faces:
            f = max(faces, key=lambda x: x.area)
            fx, fy, fw, fh = f.x, f.y, f.w, f.h
            if b and b.mode in ("color", "asset", "studio", "silhouette") and (b.scale < 0.999 or b.x != 0.5 or b.y != 1):
                # persoana mutată: fața ajunge acolo unde o duce Background.scale/x/y (la finalul mișcării)
                fx, fy = b.x + (fx - 0.5) * b.scale, b.y - (1 - fy) * b.scale
                fw, fh = fw * b.scale, fh * b.scale
            out["face"] = [round(fx, 4), round(fy, 4), round(fw, 4), round(fh, 4)]
        return out

    def _refresh_scenes(self, tl) -> None:
        """După o schimbare de fundal / încadrare: blocurile de deasupra își recalculează scena (față, lumină)."""
        for mv in tl.motion:
            mv.scene = self._scene_at(mv.start + min(0.5, (mv.end - mv.start) / 2))

    def _cropped_at(self, t0: float, t1: float) -> bool:
        """True dacă vreun clip din interval e reîncadrat (crop), adică reframe-ul poate aduce fața mare.

        Doar atunci graficul fără poziție explicită se plasează singur; pe un cadru ne-decapat, alegerea
        autorului (centrat) rămâne neatinsă.
        """
        tl = self.tl
        if tl.fill != "crop":
            return False
        ar = tl.width / tl.height
        for c, s in zip(tl.clips, tl.starts()):
            if c.split or s + c.duration <= t0 or s >= t1:
                continue
            m = self._asset(c.angle or c.asset)
            if m.has_video and abs(m.width / max(m.height, 1) - ar) > 0.05:
                return True
        return False

    def _graphic_panel_alpha(self, t: float, pos: str) -> str | None:
        """Alpha-ul panoului (contrast) pentru zona graficului, după luminozitatea cadrului de sub el."""
        from . import compose

        tl = self.tl
        for c, s in zip(tl.clips, tl.starts()):
            if s <= t < s + c.duration:
                va = c.angle or c.asset
                m = self._asset(va)
                if not m.has_video:
                    return None
                ts = tl.angle_time(c, va, c.src_at(t - s))
                try:
                    lum = compose.zone_luma(m.path, ts, m.width, m.height, pos)
                except Exception:
                    return None
                return None if lum is None else compose.panel_alpha(lum)
        return None

    def graphic_remove(self, ids: str) -> str:
        want = set(_ids(ids))
        with self.edit() as tl:
            missing = want - {g.id for g in tl.graphics}
            if missing:
                raise KeyError(f"grafice inexistente: {', '.join(sorted(missing))}")
            tl.graphics = [g for g in tl.graphics if g.id not in want]
        return self.tl.view()

    # ------------------------------------------------------------------ motion (HTML + GSAP)
    def motion_add(self, block: str, start: float, end: float, params: dict | None = None, style: str = "",
                   images: dict | None = None, track: str = "", behind: bool = False) -> str:
        from . import motion as mo
        from .timeline import Motion

        dur = self.tl.duration
        if start >= dur:
            raise ValueError(f"start={start} e după finalul montajului ({dur:.2f}s)")
        start, end = round(max(start, 0), 3), round(min(end, dur), 3)
        params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        images = dict(images or {})
        for k, aid in images.items():
            m = self.s.assets.get(aid)
            if m is None:
                raise ValueError(f"images.{k}: nu există asset-ul {aid}")
            if mo.image_file(m.path) is None:
                raise ValueError(f"images.{k}: {aid} nu e o poză (png, jpg, webp)")
        for k, kind in mo.BLOCK_HELP.get(block, {}).get("params", {}).items():
            if kind.rstrip("*") == "path" and params.get(k):   # modele .glb și proiecte de pe disc: prin lacăt
                from . import guard

                params[k] = str(Path(guard.check_path(str(params[k]), self.dir)).expanduser().resolve())
        warnings = mo.validate(block, params, end - start, images)
        if block == "bl_scene":   # montajul ia o copie înghețată a scenei (blender.snapshot)
            from .motion import blender as bl

            params["rev"] = bl.snapshot(self.dir, str(params["scene"]))
        if style:
            mo.resolve_style(style)
        path: list[list[float]] = []
        if track:  # calea obiectului, mutată pe timpul blocului (blocul poate porni după începutul urmăririi)
            tr = self.tl.tracks.get(track)
            if tr is None:
                raise KeyError(f"urmărire inexistentă: {track} (rulează track_point)")
            off = start - tr["at"]
            path = [[round(t - off, 4), x, y] for t, x, y in tr["path"] if t - off >= -0.5]
            if not path:
                raise ValueError("blocul începe după ce se termină urmărirea")
        if behind and mo.BLOCK_HELP[block].get("full") and not mo.BLOCK_HELP[block].get("behind_ok"):
            raise ValueError(f"{block} acoperă tot cadrul; behind are sens la text și fundaluri (stack_title, "
                             "orbit_words, kinetic, headline, speed_lines...)")
        scene = self._scene_at(start + min(0.5, (end - start) / 2))
        with self.edit() as tl:
            mv = Motion(id=_new_id("m", {x.id for x in tl.motion}), block=block, start=start, end=end, params=params,
                        style=style, images=images, full=bool(mo.BLOCK_HELP[block].get("full")), track=path,
                        behind=behind, scene=scene)
            if behind and not self._mattes_under(tl, start, end):
                raise ValueError("behind: sub bloc nu e niciun clip cu imagine din care să decupez persoana")
            tl.motion.append(mv)
        if behind:
            warnings.append("în spatele persoanei: verifică marginile (păr, mâini) cu motion_preview")
            cuts = [s for s in self.tl.starts()[1:] if start + 0.05 < s < end - 0.05]
            if cuts:
                warnings.append(f"blocul trece peste tăietura de la {cuts[0]:.2f}s: în clipul următor decupez alt "
                                f"cadru (sau altă persoană); oprește-l la tăietură (end={cuts[0]:.2f})")
        note = ("\nAvertismente: " + "; ".join(warnings)) if warnings else ""
        return f"{mv.id} adăugat ({block}, {start:.2f}-{end:.2f}s{', în spate' if behind else ''}){note}\n{self.tl.view()}"

    # ------------------------------------------------------------------ Blender: scenele 3D ale proiectului
    def _bl_style(self) -> dict:
        from . import motion as mo

        tl = self.tl
        return mo.resolve_style(tl.motion_style, tl.motion_palette, getattr(tl.brand, "highlight", None) or None)

    def blender_scene(self, scene: str, code: str, duration: float = 4.0, assets: list[str] | None = None,
                      values: dict | None = None) -> str:
        """Cod bpy pe scena 3D `scene` (o face dacă lipsește, la rezoluția și fps-ul montajului). Blocurile bl_scene
        de pe montaj care o folosesc trec pe noua versiune."""
        from .motion import blender as bl

        if not 0.2 <= duration <= 60:
            raise ValueError("duration: 0.2-60 s (lungimea unei scene noi)")
        files = {}
        for aid in assets or []:
            m = self.s.assets.get(aid)
            if m is None:
                raise ValueError(f"assets: nu există {aid}")
            from .motion import image_file

            files[aid] = image_file(m.path) or m.path
        tl = self.tl
        r = bl.scene_exec(self.dir, scene, code, files, tl.width, tl.height, tl.fps, duration, self._bl_style(), values)
        moved = self._bl_refresh(scene)
        sc = r["scene"]
        obs = ", ".join(f"{o['name']}({o['type'].lower()}{', anim' if o['anim'] else ''})" for o in sc["objects"][:30])
        a, b = sc["frames"]
        lines = [f"scena {scene}: cadrele {a}-{b} ({(b - a + 1) / sc['fps']:.2f} s la {sc['fps']:g} fps), "
                 f"{sc['engine'].replace('BLENDER_', '').lower()}, {'transparentă' if sc['transparent'] else 'cu fundal'}, "
                 f"{sc['view']}, camera {sc['camera'] or 'LIPSĂ'}",
                 f"{sc['count']} obiecte: {obs}" + (" ..." if sc["count"] > 30 else "")]
        if moved:
            lines.append(f"pe montaj, actualizate: {', '.join(moved)}")
        if r["out"].strip():
            lines.append("print:\n" + r["out"].strip()[-3000:])
        return "\n".join(lines)

    def _bl_refresh(self, scene: str) -> list[str]:
        from .motion import blender as bl

        users = [m for m in self.tl.motion if m.block == "bl_scene" and m.params.get("scene") == scene]
        if not users:
            return []
        rev = bl.snapshot(self.dir, scene)
        with self.edit() as tl:
            for m in tl.motion:
                if m.block == "bl_scene" and m.params.get("scene") == scene:
                    m.params = {**m.params, "rev": rev}
        return [m.id for m in users]

    def blender_look(self, scene: str, at: str = "0") -> str:
        """Cadre din scenă (secunde din scenă, ex. „0,1.5,3”), pe gri, la jumătate din rezoluție: PNG în renders/."""
        import cv2

        from .motion import blender as bl

        times = [float(x) for x in str(at).split(",") if x.strip()][:4] or [0.0]
        tl = self.tl
        w, h = max(2, tl.width // 2), max(2, tl.height // 2)
        tiles = []
        for t in times:
            png = bl.scene_still(self.dir, scene, t, w, h, tl.fps, self._bl_style())
            im = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
            if im.shape[2] == 4:   # pe gri: se vede și ce e transparent
                a = im[..., 3:4].astype(np.float32) / 255
                im = (im[..., :3] * a + np.full_like(im[..., :3], 100) * (1 - a)).astype(np.uint8)
            tiles.append(im)
        gap = np.full((h, 8, 3), 20, np.uint8)
        row = [tiles[0]]
        for t in tiles[1:]:
            row += [gap, t]
        out = self.dir / "renders" / f"blender_{scene}.png"
        imwrite(str(out), np.hstack(row))
        return f"{out} (scena {scene} la {', '.join(f'{t:g}' for t in times)} s; gri = transparent)"

    def blender_undo(self, scene: str) -> str:
        from .motion import blender as bl

        bl.scene_undo(self.dir, scene)
        moved = self._bl_refresh(scene)
        return f"scena {scene}: înapoi la versiunea de dinainte" + (f"; actualizate {', '.join(moved)}" if moved else "")

    def blender_scenes(self) -> str:
        from .motion import blender as bl

        names = bl.scenes(self.dir)
        on = {m.params.get("scene"): m.id for m in self.tl.motion if m.block == "bl_scene"}
        return "\n".join(f"- {n}" + (f" (pe montaj: {on[n]})" if n in on else "") for n in names) or "nicio scenă"

    def motion_remove(self, ids: str) -> str:
        want = set(_ids(ids))
        with self.edit() as tl:
            missing = want - {g.id for g in tl.motion}
            if missing:
                raise KeyError(f"blocuri inexistente: {', '.join(sorted(missing))}")
            tl.motion = [g for g in tl.motion if g.id not in want]
        return self.tl.view()

    def motion_style_set(self, style: str = "", palette: str = "auto") -> dict:
        """Stilul implicit al blocurilor + culorile derivate din filmare (palette='auto') sau puse de mână."""
        from . import motion as mo
        from .style import grab_frame

        if style:
            mo.resolve_style(style)
        pal: dict[str, str] = {}
        if palette == "auto":
            tl = self.tl
            frames = []
            for i in range(8):
                if not tl.clips:
                    break
                t = tl.duration * (i + 0.5) / 8
                c, va, st = self._picture_at(t)
                m = self._asset(va)
                frames.append(grab_frame(m.path, st, m.width, m.height, width=160))
            if frames:
                pal = mo.palette_from_frames(frames)
        elif palette:
            m = re.fullmatch(r"#[0-9A-Fa-f]{6}", palette.strip())
            if not m:
                raise ValueError("palette: 'auto' sau o culoare #RRGGBB pentru accent")
            pal = {"accent": palette.strip().upper()}
        with self.edit() as tl:
            if style:
                tl.motion_style = style
            tl.motion_palette = pal
        return {"style": self.tl.motion_style, "palette": pal,
                "about": mo.styles_list()[self.tl.motion_style].get("about", "")}

    def motion_blur_set(self, samples: int = 8) -> str:
        """Motion blur pe blocurile de motion HTML (skill motion-principles): `samples` momente pe cadru dintr-un
        obturator de 180°. 0 = fără. Randarea blocurilor durează de ~`samples` ori mai mult (doar la prima randare)."""
        if samples not in (0, 1) and not 2 <= samples <= 16:
            raise ValueError("samples: 0 (fără) sau 2-16 (8 = ca OpenFilm, 16 = ca After Effects)")
        with self.edit() as tl:
            tl.motion_blur = 0 if samples <= 1 else samples
        return f"motion blur: {'oprit' if samples <= 1 else f'{samples} momente pe cadru, obturator 180°'}"

    def scene_card(self, clip_id: str, corner: str = "tr", hold: float = 1.4, size: float = 0.36,
                   exit: bool = True) -> str:
        """Tranziția „scena veche devine card”: ultimul cadru REAL al scenei de dinainte (randat cu tot ce era pe el)
        se strânge într-un card peste începutul clipului `clip_id` și zboară spre `corner`."""
        tl = self.tl
        idx = next((i for i, c in enumerate(tl.clips) if c.id == clip_id), None)
        if idx is None:
            raise KeyError(f"clip inexistent: {clip_id}")
        if idx == 0:
            raise ValueError("primul clip nu are o scenă înainte; alege clipul de după tăietură")
        if tl.clips[idx].transition:
            raise ValueError(f"{clip_id} are deja tranziția {tl.clips[idx].transition.type}; scoate-o (transition_set "
                             "type=none) ca să se vadă tăietura sub card")
        cut = tl.starts()[idx]
        png = self.frame_at(cut - 1.5 / tl.fps, f"scene_card_{clip_id}")
        # un asset nou de fiecare dată: montajul se poate fi schimbat de la ultimul card, iar un card mai vechi își
        # păstrează poza lui
        stamp = self.dir / "renders" / f"scene_card_{clip_id}_{len(self.s.assets)}.png"
        os.replace(png, stamp)
        aid = self.add_asset(str(stamp)).split(":")[0]
        hold = min(max(hold, 0.8), 4.0)
        return self.motion_add("scene_card", cut, cut + hold, {"corner": corner, "size": size, "exit": exit},
                               images={"image": aid})

    def reel_plan(self, max_hits: int = 6) -> str:
        """Planul reel-ului din transcript (vedit/reelplan.py): cuvintele-lovitură și blocul propus pentru fiecare."""
        from . import reelplan

        if not 1 <= max_hits <= 12:
            raise ValueError("max_hits: 1-12")
        trs = {}
        for c in self.tl.clips:
            if c.asset not in trs and self._asset(c.asset).has_audio:
                trs[c.asset] = self.transcript(c.asset)
        return reelplan.plan(self.tl, trs, max_hits)

    def reel_check(self, path: str | None = None) -> str:
        """Verificatorul de slop (vedit/reelcheck.py): reguli pe timeline și, cu un render, pe imagine.
        Cu un client legat: și muzica față de tipul conturilor lui (music-rights)."""
        from . import clients, reelcheck

        cs = clients.load(self.s.client) if self.s.client else None
        issues = reelcheck.check(self.tl, self._sources(), cs.accounts if cs else None)
        if self.tl.motion:
            try:
                issues += self.motion_issues()
            except Exception as e:  # noqa: BLE001  fără Chromium: verificarea pe pagini nu se poate face, restul da
                issues.append(reelcheck.Issue("P2", -1, f"blocurile nu au putut fi deschise pentru verificare ({e})",
                                              "motion_preview pe fiecare bloc"))
            issues.sort(key=lambda x: (x.level, x.at))
        if path:
            issues += reelcheck.faces_covered(self.tl, path)
            issues.sort(key=lambda x: (x.level, x.at))
        return reelcheck.report(issues)

    def _sources(self) -> dict[str, dict]:
        """Proveniența fiecărui asset folosit (meta + rol): stock / generat / descărcat / muzică cu licența ei."""
        out = {}
        for aid in self.s.assets:
            info = dict(self.s.meta.get(aid, {}))
            info["role"] = self.s.roles.get(aid, "")
            m = self.s.assets[aid]
            if m.has_video:
                info.update(width=m.width, height=m.height, fps=m.fps, bitrate=m.bitrate)
            out[aid] = info
        return out

    # ------------------------------------------------------------------ clienții agenției (vedit/clients.py)
    def client_link(self, client: str) -> str:
        from . import clients

        clients.check_id(client)
        cs = clients.load(client)
        self.s.client = client
        self.save()
        return f"proiectul e al clientului {client}\n{clients.view(cs)}"

    def _client(self) -> str:
        if not self.s.client:
            raise ValueError("proiectul nu e legat de un client: client_link(client='nume-client')")
        return self.s.client

    def client_system(self, action: str = "show", fields: dict | None = None) -> str:
        """show: sistemul clientului. save: îl ia din proiect (stil, paletă, subtitrări, brand) + `fields`.
        apply: îl pune pe proiect (începutul oricărui clip nou al clientului)."""
        from . import clients

        cid = self._client()
        cs = clients.load(cid)
        if action == "show":
            return clients.view(cs)
        if action == "save":
            tl = self.tl
            cs.motion_style, cs.caption_style = tl.motion_style, tl.caption_style
            cs.motion_palette = dict(tl.motion_palette)
            if tl.brand.is_set():
                self.brand_kit_save(cid)
                cs.brand_kit = cid
            for k, v in (fields or {}).items():
                if k not in clients.ClientSystem.model_fields or k == "updated":
                    raise ValueError(f"câmp necunoscut: {k} ({', '.join(clients.ClientSystem.model_fields)})")
                setattr(cs, k, v)
            cs = clients.ClientSystem.model_validate(cs.model_dump())
            clients.save(cid, cs)
            return f"sistemul lui {cid} salvat\n{clients.view(cs)}"
        if action == "apply":
            done = []
            if cs.brand_kit:
                try:
                    self.brand_kit_apply(cs.brand_kit)
                    done.append(f"kit {cs.brand_kit}")
                except ValueError as e:
                    done.append(f"kit {cs.brand_kit} lipsă ({e})")
            with self.edit() as tl:
                if cs.motion_style:
                    tl.motion_style = cs.motion_style
                    done.append(f"stil {cs.motion_style}")
                if cs.motion_palette:
                    tl.motion_palette = dict(cs.motion_palette)
                    done.append("paleta")
                if cs.caption_style:
                    tl.caption_style = cs.caption_style
                    done.append(f"subtitrări {cs.caption_style}")
            rest = [x for x in (cs.sound and f"sunet: {cs.sound}", cs.thumbs and f"thumbnail: {cs.thumbs}",
                                cs.rules and "reguli: " + "; ".join(cs.rules)) if x]
            return f"aplicat: {', '.join(done) or 'nimic de aplicat'}" + ("\nde respectat:\n" + "\n".join(rest) if rest else "")
        raise ValueError("action: show, save sau apply")

    def _latest_render(self) -> str | None:
        vids = sorted((self.dir / "renders").glob("*.mp4"), key=lambda f: f.stat().st_mtime)
        return vids[-1].name if vids else None

    def client_recipe(self, action: str = "list", name: str = "") -> str:
        """Rețetele clientului: un montaj aprobat salvat ca model (aspect + schelet, fără conținut).
        save: din proiectul curent. list / show. apply: pune aspectul pe proiect și întoarce scheletul de urmat."""
        from . import clients

        cid = self._client()
        d = clients.recipe_dir(cid)
        if action == "list":
            names = sorted(f.stem for f in d.glob("*.json"))
            return (f"rețetele lui {cid}: " + ", ".join(names)) if names else \
                f"{cid} nu are rețete; după ce clientul aprobă un clip: client_recipe(save, name)"
        f = d / f"{clients.recipe_name(name)}.json"
        if action == "save":
            tl = self.tl
            if not tl.clips:
                raise ValueError("timeline-ul e gol: salvezi rețeta din montajul aprobat")
            main = max({c.asset for c in tl.clips}, key=lambda a: sum(c.duration for c in tl.clips if c.asset == a))
            g = tl.grades.get(main)
            grade = {"preset": g.preset, "adjust": g.adjust, "auto": g.reference == "auto", "strength": g.strength} if g else None
            r = clients.recipe_from(tl, self._features(), grade)
            r.update(saved=time_now(), project=self.s.name)
            f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            return f"salvat pentru {cid}:\n" + clients.recipe_view(name, r)
        if not f.exists():
            raise ValueError(f"rețetă inexistentă: {name} (client_recipe list)")
        r = json.loads(f.read_text(encoding="utf-8"))
        if action == "show":
            return clients.recipe_view(name, r)
        if action != "apply":
            raise ValueError("action: list, save, show sau apply")
        lk = r["look"]
        with self.edit() as tl:
            for k in ("motion_style", "caption_style", "caption_engine", "caption_look", "caption_y", "emphasis_color",
                      "emphasis_scale", "motion_blur", "loudness_lufs"):
                if lk.get(k) is not None or k in ("caption_y", "emphasis_color"):
                    setattr(tl, k, lk.get(k))
            tl.motion_palette = dict(lk.get("motion_palette") or {})
            if tl.music and r.get("music"):
                tl.music.volume_db, tl.music.duck = r["music"]["volume_db"], r["music"]["duck"]
        done = [f"stil {lk['motion_style']}", f"subtitrări {lk['caption_style']}"]
        gr = r.get("grade") or {}
        if gr and self.tl.clips:
            if gr.get("auto"):
                self.color_auto("all", gr.get("strength", 0.7))
            if gr.get("preset") or gr.get("adjust"):
                self.color_grade("all", gr.get("preset"), **(gr.get("adjust") or {}))
            done.append("culoarea")
        w, h, _ = lk.get("format") or (self.tl.width, self.tl.height, 0)
        note = "" if (w, h) == (self.tl.width, self.tl.height) else \
            f"\nformatul rețetei e {w}x{h}, al proiectului {self.tl.width}x{self.tl.height}: timeline_format dacă trebuie"
        return (f"aplicat: {', '.join(done)}{note}\n" + clients.recipe_view(name, r) +
                "\nUrmează scheletul pe clipul nou: aceleași blocuri, în aceeași ordine, la aceleași părți din durată, "
                "pe cuvintele-lovitură ale clipului nou (reel_plan). Nu copia textele.")

    def review_notes(self, notes: str, new_round: bool = True) -> str:
        """Notițele clientului (cu timpi) → ce e pe montaj în fiecare punct: clipul, ce se aude, ce e pe ecran.
        new_round=True le înregistrează ca rundă nouă de revizie, legată de ultimul render."""
        from . import clients

        parsed = clients.parse_notes(notes)
        if not parsed:
            raise ValueError("nicio notiță (una pe rând, ex. „0:12 scoate pauza”)")
        tl, words = self.tl, self._spoken_words()
        for n in parsed:
            if n.at < 0:
                continue
            t1 = n.end if n.end is not None else n.at
            for c, s in zip(tl.clips, tl.starts()):
                if s <= n.at < s + c.duration:
                    n.clip = c.id
                    break
            n.heard = " ".join(w for t, w in words if n.at - 1.0 <= t <= t1 + 1.5)[:160]
            n.on_screen = [f"{g.id} {g.kind}" for g in tl.graphics if g.start <= t1 and g.end >= n.at] + \
                          [f"{m.id} {m.block}" for m in tl.motion if m.start <= t1 and m.end >= n.at]
        rounds = clients.load_rounds(self.dir)
        head = ""
        if new_round:
            r = clients.Round(n=len(rounds) + 1, date=time_now(), render=self._latest_render(), notes=parsed)
            rounds.append(r)
            clients.save_rounds(self.dir, rounds)
            incl = clients.load(self.s.client).rounds if self.s.client else 2
            head = f"runda {r.n} din {incl} incluse" + (f" (render {r.render})" if r.render else "")
            if r.n > incl:
                head += " · PESTE runde incluse: spune-i lui Előd înainte (se facturează)"
        rows = [head] if head else []
        for n in parsed:
            when = "general" if n.at < 0 else f"{n.at:.2f}" + (f"-{n.end:.2f}" if n.end else "") + "s"
            ctx = " · ".join(x for x in (n.clip and f"clip {n.clip}", n.heard and f"se aude „{n.heard}”",
                                          n.on_screen and "pe ecran " + ", ".join(n.on_screen)) if x)
            rows.append(f"- {when}: {n.text}" + (f"\n    [{ctx}]" if ctx else ""))
        return "\n".join(rows)

    def review_status(self) -> str:
        from . import clients

        rounds = clients.load_rounds(self.dir)
        if not rounds:
            return "nicio rundă de revizie"
        incl = clients.load(self.s.client).rounds if self.s.client else 2
        rows = [f"{len(rounds)} runde din {incl} incluse"]
        for r in rounds:
            rows.append(f"runda {r.n} ({r.date}, {r.render or 'fără render'}): {len(r.notes)} notițe")
        return "\n".join(rows)

    def _features(self) -> dict:
        """Ce se poate compara între postări: durata, ritmul, hook-ul, stilul, muzica."""
        tl = self.tl
        cuts = max(len(tl.clips) - 1, 0)
        first = sorted([(g.start, g.text or g.kind) for g in tl.graphics if g.start < 2.5] +
                       [(m.start, str(m.params.get("text") or m.block)) for m in tl.motion if m.start < 2.5])
        words = [w for t, w in self._spoken_words() if t < 3.0]
        music = self.s.meta.get(tl.music.asset, {}).get("title") if tl.music else None
        return {"duration": round(tl.duration, 1), "cuts_per_min": round(60 * cuts / max(tl.duration, 1), 1),
                "hook_text": first[0][1][:60] if first else "", "opening": " ".join(words)[:80],
                "blocks": sorted({m.block for m in tl.motion}), "style": tl.motion_style, "captions": tl.caption_style,
                "music": music, "format": f"{tl.width}x{tl.height}"}

    def perf_record(self, platform: str, metrics: dict, url: str = "", date: str = "") -> str:
        """Cifrele unei postări (din Insights / Studio / API, după 48-72 h) în jurnalul clientului, cu montajul."""
        from . import clients

        cid = self._client()
        if platform not in clients.METRICS:
            raise ValueError(f"platform: {', '.join(clients.METRICS)}")
        bad = [k for k in metrics if k not in clients.METRICS[platform]]
        if bad:
            raise ValueError(f"metrici necunoscute pe {platform}: {', '.join(bad)} "
                             f"(cunoscute: {', '.join(clients.METRICS[platform])})")
        m = {k: float(v) for k, v in metrics.items()}
        feats = self._features()
        row = {"project": self.s.name, "platform": platform, "date": date or time_now(), "url": url,
               "metrics": m, "rates": clients.rates(platform, m, feats["duration"]), "features": feats}
        clients.perf_add(cid, row)
        return f"înregistrat pe {cid}/{platform}: " + " · ".join(f"{k} {v:g}" for k, v in row["rates"].items())

    def retention_map(self, curve: str, platform: str = "", save: bool = True) -> str:
        """Graficul de retenție al postării pus peste montaj (skill retention): căderile și vârfurile, cu ce era pe
        ecran și ce se spunea. curve = „secunda:procent, ...” citit din Studio / Insights."""
        from . import retention

        tl = self.tl
        r = retention.read(retention.parse(curve), tl.duration)
        words = self._spoken_words()
        starts = tl.starts()

        def context(a: float, b: float) -> str:
            lo = max(a - 1.0, 0.0)                         # oamenii pleacă la ~1 s după ce i-a pierdut ceva
            said = " ".join(w.strip() for t, w in words if lo <= t <= b)[:90]
            on = [f"{m.block}" for m in tl.motion if m.start <= b and m.end >= lo] + \
                 [g.kind for g in tl.graphics if g.start <= b and g.end >= lo] + \
                 ["B-roll" for x in tl.broll if x.start <= b and x.end >= lo][:1]
            cuts = sum(1 for t in starts[1:] if lo <= t <= b)
            parts = [f"se spune: „{said}”" if said else "fără vorbire",
                     "pe ecran: " + (", ".join(dict.fromkeys(on)) if on else "doar cadrul"),
                     f"{cuts} tăieturi" if cuts else "nicio tăietură"]
            return "; ".join(parts)

        text = retention.report(r, context)
        if save:    # rămâne în proiect, lângă montaj: următoarea rundă pe același clip îl are în față
            (self.dir / "retention.json").write_text(json.dumps(
                {"date": time_now(), "platform": platform, "curve": curve, "read": r}, ensure_ascii=False, indent=1))
        return text

    def perf_report(self) -> str:
        from . import clients

        return clients.perf_report(self._client())

    def _face_light(self, aid: str, samples: int = 5) -> list[dict]:
        """Lumina pe față în `samples` cadre ale unui asset: media feței, partea ei luminată (percentila 90, key),
        restul cadrului (L*, 0-100), cât e arsă și cutia feței. Cache pe asset."""
        def measure() -> list[dict]:
            import cv2

            from . import colorcheck
            from .faces import get_detector
            from .ff import FFError, run

            m = self._asset(aid)
            det, out = get_detector(), []
            for k in range(samples):
                t = m.duration * (k + 0.5) / samples
                jpg = self.dir / "cache" / f"{aid}.light_{k}.jpg"
                try:
                    run(["-y", "-ss", f"{t:.3f}", "-i", m.path, "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "3",
                         str(jpg)], timeout=60)
                except FFError:
                    continue
                bgr = imread(str(jpg))
                if bgr is None:
                    continue
                faces = det(bgr)
                if not faces:
                    out.append({"t": round(t, 2), "face": None})
                    continue
                f = max(faces, key=lambda x: x.area)
                lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32) * 100 / 255
                H, W = lab.shape
                x0, y0 = max(int(f.x * W), 0), max(int(f.y * H), 0)
                x1, y1 = int((f.x + f.w) * W), int((f.y + f.h) * H)
                px = lab[y0:y1, x0:x1]
                bg = np.ones_like(lab, bool)
                bg[max(y0 - (y1 - y0), 0):, max(x0 - (x1 - x0), 0):min(x1 + (x1 - x0), W)] = False  # fără om
                out.append({"t": round(t, 2), "face": [f.x, f.y, f.w, f.h], "face_l": float(px.mean()),
                            "face_key": float(np.percentile(px, 90)), "frame_l": float(lab.mean()),
                            "bg_l": float(lab[bg].mean()) if bg.any() else float(px.mean()),
                            "clipped": colorcheck.read(bgr, None, [f]).face_clipped})
            return out

        return self._cache(aid, f"face_light_{samples}", measure)

    def _low_key(self, aid: str) -> bool:
        """Lumină întunecată VOITĂ (Iman, Veritasium, film): fața are partea luminată bine expusă (key ≥ 45 L*)
        și stă peste restul cadrului, care e mult mai jos. color_auto nu o „repară” spre gri mediu."""
        rows = [r for r in self._face_light(aid) if r.get("face")]
        if len(rows) < 2:
            return False
        import statistics

        key = statistics.median(r["face_key"] for r in rows)
        frame = statistics.median(r["frame_l"] for r in rows)
        return key >= 45 and frame <= 35 and key - frame >= 20

    def footage_check(self, aid: str, samples: int = 5) -> str:
        """Filmarea brută, ca la un director de imagine (skill shoot-guide): rezoluție, HDR, sunet (zgomot, ecou,
        clipping), lumina pe față (arsă, prea închisă, fereastra în spate), încadrarea. Pentru fiecare problemă:
        ce repară montajul și ce îi spui clientului să schimbe la filmarea următoare."""
        import statistics

        from .ff import FFError

        m = self._asset(aid)
        if not m.has_video:
            raise ValueError(f"{aid} nu are imagine")
        out: list[tuple[str, str, str]] = []   # (nivel, problema, ce îi spui clientului)
        short = min(m.width, m.height)
        if short < 1080:
            out.append(("P1", f"rezoluție mică ({m.width}x{m.height})", "filmează în 4K sau măcar 1080p, 30 fps"))
        if m.fps and m.fps < 23.9:
            out.append(("P1", f"{m.fps:.0f} fps", "30 fps (setarea de cameră, nu modul economic)"))
        if m.hdr:
            out.append(("P2", "HDR (iPhone / Dolby Vision): culorile se convertesc la SDR, pielea poate ieși ștearsă",
                        "oprește HDR Video din setările camerei pentru clipurile de social media"))
        if m.has_audio:
            try:
                a = self._audio_check(aid)
                if a.clipping_pct > 0.1:
                    out.append(("P0", f"sunet distorsionat (clipping {a.clipping_pct:.2f}%)",
                                "microfonul mai departe de gură sau nivelul mai jos; un lavalieră pe piept"))
                if a.snr_db < 20:
                    out.append(("P1", f"zgomot / cameră (SNR {a.snr_db:.0f} dB)",
                                "microfon lavalieră (de la ~80-150 lei) și o cameră cu mobilă/textile, nu goală"))
                if a.speech_db < -32:
                    out.append(("P2", f"vocea încet ({a.speech_db:.0f} dBFS)", "microfonul mai aproape de gură"))
            except (ValueError, FFError):
                pass
        rows = self._face_light(aid, samples)
        lit = [r for r in rows if r.get("face")]
        n = len(lit)
        # low-key intenționat (Iman, Veritasium): media feței 16-45 L*, dar partea luminată 35-75 și fața peste
        # restul cadrului. Subexpus = nici partea luminată nu are lumină și fața nu iese din cadru.
        dark = sum(r["face_key"] < 30 and r["face_l"] <= r["frame_l"] + 3 for r in lit)
        back = sum(r["bg_l"] - r["face_l"] > 12 for r in lit)
        clipped = sum(r["clipped"] > 0.08 for r in lit)
        high = sum(r["face"][1] < 0.02 for r in lit)
        low = sum(r["face"][1] + r["face"][3] / 2 > 0.62 for r in lit)
        sizes = [r["face"][2] * r["face"][3] for r in lit]
        if n == 0:
            out.append(("P2", "nicio față în cadrele verificate", "dacă e un vlog / talking head, fața în cadru"))
        else:
            half = n / 2
            if back >= half:
                out.append(("P1", "fundalul e mai luminos decât fața (fereastra / lumina în spate)",
                            "stai cu fața spre fereastră sau lateral față de ea, nu cu spatele"))
            if dark >= half:
                out.append(("P1", "fața prea întunecată", "mai multă lumină pe față: fereastra în față sau o lampă"))
            if clipped >= half:
                out.append(("P1", "fața arsă (alb fără detaliu)", "blochează expunerea pe față (ține apăsat pe față, "
                                                                 "AE/AF Lock) și trage puțin în jos luminozitatea"))
            if high >= half:
                out.append(("P2", "capul tăiat sus", "telefonul puțin mai departe sau mai jos; ochii pe treimea de sus"))
            if low >= half:
                out.append(("P2", "fața prea jos în cadru", "telefonul la nivelul ochilor, nu de jos"))
            if sizes and statistics.median(sizes) < 0.01:
                out.append(("P2", "fața foarte mică în cadru", "mai aproape de cameră (cadru de la piept în sus)"))
        if not out:
            return f"{aid}: filmare bună ({m.width}x{m.height}, {m.fps:.0f} fps, {n} cadre cu fața verificate)"
        out.sort()
        rows = [f"{aid}: {m.width}x{m.height}, {m.fps:.0f} fps, {n}/{len(rows) or samples} cadre cu față"]
        rows += [f"{lvl} {what} → clientului: {tip}" for lvl, what, tip in out]
        return "\n".join(rows)

    def clip_alone(self, c, s: float, motion=None, captions: bool = True):
        """Timeline-ul unui singur clip (pornit de la 0), cu tot ce cade peste el mutat în timpul lui: blocuri,
        grafice, subtitrări, texte, pulsuri, B-roll. Fără muzică, efecte sonore, intro/outro și fără tranziția
        lui. motion = filtru pe blocuri (implicit toate); captions=False le scoate. Folosit de frame_at (cadrul
        exact) și de handoff (clipurile de pe V1 ale pachetului pentru un editor)."""
        tl = self.tl
        a, b = s, s + c.duration
        sub = tl.model_copy(deep=True)
        sub.clips = [c.model_copy(update={"transition": None})]
        sub.music = sub.narration = None
        sub.sfx = []
        sub.brand = sub.brand.model_copy(update={"intro": None, "outro": None})

        def shift(items, has_end=True):  # ce cade peste clip, mutat la timpul clipului (începe la 0)
            out = []
            for x in items:
                end = x.end if has_end else x.start + x.duration
                if end <= a or x.start >= b:
                    continue
                y = x.model_copy()
                y.start = x.start - a          # blocurile care încep înainte rămân pe faza lor (start negativ)
                if has_end:
                    y.end = x.end - a
                out.append(y)
            return out

        sub.motion = shift([m for m in tl.motion if motion is None or motion(m)])
        sub.graphics = [g.model_copy(update={"start": max(g.start, 0.0)}) for g in shift(tl.graphics)]
        sub.captions = [x.model_copy(update={"start": max(x.start, 0.0)}) for x in shift(tl.captions)] \
            if captions else []
        sub.caption_holes = []  # subtitrările de aici sunt deja tăiate
        sub.texts = [x.model_copy(update={"start": max(x.start, 0.0)}) for x in shift(tl.texts)]
        sub.beat_fx = [x.model_copy(update={"offset": x.offset - a}) for x in shift(tl.beat_fx)]
        broll = []
        for x in shift(tl.broll, has_end=False):
            if x.start < 0:  # B-roll început înainte: intră de la mijloc
                x = x.model_copy(update={"src_in": x.src_in - x.start, "duration": x.duration + x.start, "start": 0.0})
            broll.append(x)
        sub.broll = broll
        sub.chapters = []
        return sub

    def frame_at(self, t: float, name: str = "frame", bare: bool = False) -> str:
        """Cadrul EXACT al montajului la timpul t (montaj), randat prin același render ca videoul final: fundal nou,
        persoana mutată, blocuri (și în spatele persoanei), grafice, subtitrări, pulsuri. Ca să fie rapid se randează
        doar clipul care conține t, cu tot ce cade peste el mutat în timp. PNG în renders/<name>.png."""
        import tempfile

        from .ff import run
        from .render import render as render_tl

        tl = self.tl
        if not tl.clips:
            raise ValueError("timeline-ul e gol")
        t = min(max(t, 0.0), tl.duration - 0.02)
        for c, s in zip(tl.clips, tl.starts()):
            if s <= t < s + c.duration or c is tl.clips[-1]:
                break
        a = s
        sub = self.clip_alone(c, s)
        if bare:  # doar imaginea: fără text, grafice, blocuri, subtitrări, logo (frame_check le scade din cadrul plin)
            sub.motion, sub.graphics, sub.captions, sub.texts = [], [], [], []
            sub.brand = sub.brand.model_copy(update={"logo": None})
            sub.visualizer = None
        with tempfile.TemporaryDirectory(prefix="vedit_frame_") as d:
            mp4 = os.path.join(d, "f.mp4")
            render_tl(sub, self.s.assets, mp4, preview=True)
            out = self.dir / "renders" / f"{name}.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.unlink(missing_ok=True)  # un cadru vechi cu același nume ar ascunde o extragere ratată
            # pe începutul cadrului: între ultimele două cadre (o tăietură care nu cade pe cadru) ffmpeg nu dă nimic
            ss = math.floor(max(t - a, 0) * tl.fps + 1e-6) / tl.fps
            run(["-y", "-ss", f"{ss:.4f}", "-i", mp4, "-frames:v", "1", "-update", "1", str(out)], timeout=60)
            if not out.exists():
                raise RuntimeError(f"cadrul de la {t:.2f}s nu s-a putut extrage")
        return str(out)

    def motion_preview(self, mid: str, at: float = -1) -> str:
        """Cadrul real al montajului la secunda `at` din bloc (implicit 60%), randat ca în videoul final: cu fundalul
        nou, persoana mutată, blocul în spatele persoanei. PNG în renders/motion_<id>.png (pentru ochii agentului)."""
        mv = next((x for x in self.tl.motion if x.id == mid), None)
        if mv is None:
            raise KeyError(f"bloc inexistent: {mid}")
        dur = mv.end - mv.start
        at = dur * 0.6 if at < 0 else min(max(at, 0), dur)
        return self.frame_at(mv.start + at, f"motion_{mid}")

    def motion_issues(self) -> list:
        """Blocurile de motion deschise ca în randare: text tăiat de cadru sau de casetă, fonturi lipsă, erori în
        pagină (motion.engine.inspect). Ca Issue-uri pentru reel_check."""
        from . import render
        from .motion.engine import inspect
        from .reelcheck import Issue

        from .motion.engines import EXTERNAL

        tl, jobs = self.tl, []
        render.motion_frames(tl, {k: v for k, v in self.s.assets.items()}, tl.width, tl.height, jobs)
        owners = [mv for mv in tl.motion for _ in render.motion_layers(mv)]
        out, done = [], set()
        W, H = (tl.width // 2, tl.height // 2) if max(tl.width, tl.height) > 1280 else (tl.width, tl.height)
        for mv, j in zip(owners, jobs):
            layer = j["params"].get("_layer", "all")
            if (mv.id, layer) in done or j["block"].startswith(EXTERNAL):
                continue
            done.add((mv.id, layer))   # ambele straturi: scrisul de mână din fața persoanei e doar pe „front”
            r = inspect(j["block"], j["params"], j["style"], W, H, j["duration"], j.get("images"))
            if r["error"]:
                out.append(Issue("P0", mv.start, f"{mv.id} ({mv.block}): pagina nu se desenează: {r['error'][:120]}",
                                 "verifică parametrii blocului (motion_preview)"))
            for fam in r["fonts"]:
                out.append(Issue("P0", mv.start, f"{mv.id} ({mv.block}): fontul „{fam}” nu s-a încărcat",
                                 "textul iese cu fontul de rezervă: alt stil sau fontul în vedit/fonts"))
            for why, text, ts in r["cut"][:3]:
                where = "marginea cadrului" if why == "edge" else "caseta lui"
                out.append(Issue("P1", mv.start + ts[0], f"{mv.id} ({mv.block}): textul „{text}” e tăiat de {where} "
                                 f"în {len(ts)} momente", "text mai scurt, size mai mic sau altă poziție"))
        return out

    def color_check(self, at: float = -1, path: str | None = None) -> str:
        """Citește un cadru ca pe scopurile unui colorist (skill color-theory): pielea față de linia ei, cadranele
        vectorscopului, ce e ars / strivit, subiectul față de fundal. `path` = o imagine din proiect (thumbnail);
        altfel cadrul montajului la `at` (implicit mijlocul)."""
        import cv2

        from . import colorcheck
        from .faces import get_detector
        from .segment import matte_image

        if not path:
            at = self.tl.duration / 2 if at < 0 else at
            path = self.frame_at(at, "colorcheck")
            where = f"cadrul de la {at:.2f}s"
        else:
            where = Path(path).name
        bgr = imread(path)
        if bgr is None:
            raise ValueError(f"nu e o imagine: {Path(path).name}")
        try:
            mask = matte_image(bgr)
        except Exception:  # noqa: BLE001  fără model de decupaj: citirea merge și fără subiect/fundal
            mask = None
        r = colorcheck.read(bgr, mask, get_detector()(bgr))
        return colorcheck.report(r, where)

    def frame_check(self, at: float = -1, platform: str = "organic") -> str:
        """Citește un cadru ca un operator și ca un tipograf (skill-urile composition și typography): linia ochilor,
        aerul de deasupra capului, mărimea feței, spațiul de privire, textul prea mic, contrastul textului, textul sub
        interfața aplicației sau peste față. at = secunda de montaj (-1 = primul cadru cu text sau mijlocul)."""
        import cv2

        from . import framecheck
        from .faces import get_detector

        if platform not in framecheck.UI:
            raise ValueError(f"platform: {', '.join(framecheck.UI)}")
        tl = self.tl
        if at < 0:
            marks = sorted([m.start + 0.6 * (m.end - m.start) for m in tl.motion] +
                           [g.start + 0.6 * (g.end - g.start) for g in tl.graphics] +
                           [x.start + 0.5 * (x.end - x.start) for x in tl.texts])
            at = marks[0] if marks else tl.duration / 2
        full = imread(self.frame_at(at, "framecheck"))
        clean = imread(self.frame_at(at, "framecheck_bare", bare=True))
        if full is None or clean is None:
            raise RuntimeError(f"cadrul de la {at:.2f}s nu s-a putut citi")
        r = framecheck.read(full, clean, get_detector()(clean), platform)
        return framecheck.report(r, f"cadrul de la {at:.2f}s")

    def _spoken_words(self) -> list[tuple[float, str]]:
        """(timp de montaj, cuvânt) pentru cuvintele care se aud, din transcrierile deja făcute (nu transcrie)."""
        out: list[tuple[float, str]] = []
        trs: dict[str, object] = {}
        for c, s in zip(self.tl.clips, self.tl.starts()):
            if c.volume_db <= -90 or not (self.dir / "cache" / f"{c.asset}.transcript.json").exists():
                continue
            if c.asset not in trs:
                trs[c.asset] = self.transcript(c.asset)
            for w in trs[c.asset].words:
                if c.src_in <= w.start < c.src_out:
                    out.append((round(c.tl_at(s, w.start), 3), w.text))
        return sorted(out)

    def _unmask(self, plan: list[tuple[str, float, float]], volume_db: float) -> list[tuple[str, float, float]]:
        """Un efect greu care lovește pe începutul unui cuvânt și e la mai puțin de MASK_DB sub voce îi ascunde prima
        silabă (mascare în timp, skill sound-theory §3): rămâne pe imagine, dar coboară sub prag."""
        from . import mixcheck
        from .sfx import sfx_path

        words = [t for t, _ in self._spoken_words()]
        voice = self._voice_db() if words else None
        if voice is None:
            return plan
        out = []
        for kind, at, extra in plan:
            if kind in mixcheck.MASKERS:
                i = mixcheck.analyze_sfx(mixcheck.decode(sfx_path(kind, at)))
                hit = at + i.peak
                level = i.loud + volume_db + extra
                if level > voice - mixcheck.MASK_DB and any(
                        hit - mixcheck.BACK_MASK <= t <= hit + mixcheck.FWD_MASK for t in words):
                    extra -= level - (voice - mixcheck.MASK_DB - 1)
            out.append((kind, at, round(extra, 1)))
        return out

    def _voice_db(self) -> float | None:
        """Nivelul vocii cât vorbește omul (dBFS RMS, cu volumul clipului), media pe clipurile cu sunet, ponderată
        cu durata. Din `audio_check` dacă s-a făcut, altfel din loudness (LUFS ≈ RMS-ul vorbirii)."""
        from . import analyze

        num = den = 0.0
        for c in self.tl.clips:
            m = self.s.assets.get(c.asset)
            if c.volume_db <= -90 or m is None or not m.has_audio:
                continue
            f = self.dir / "cache" / f"{c.asset}.audio_check.json"
            db = json.loads(f.read_text()).get("speech_db") if f.exists() else None
            if db is None:
                db = self._cache(c.asset, "loudness", lambda: analyze.loudness(m.path))["lufs"]
            num += (db + c.volume_db) * c.duration
            den += c.duration
        return num / den if den else None

    def mix_check(self) -> str:
        """Verifică mixul (skill sound-theory): efecte peste începutul cuvintelor (mascare), efecte care nu se aud
        pe telefon, prea multe straturi deodată, densitatea față de tempo, repetiții, nivelul muzicii."""
        from . import mixcheck
        from . import motion as mo
        from .sfx import sfx_path

        tl = self.tl
        cache: dict[str, mixcheck.SfxInfo] = {}

        def path_of(s) -> str:
            return str(self.s.assets[s.kind].path if s.kind in self.s.assets else sfx_path(s.kind, s.at, s.variant))

        def info(s) -> mixcheck.SfxInfo:
            p = path_of(s)
            if p not in cache:
                cache[p] = mixcheck.analyze_sfx(mixcheck.decode(p))
            i = cache[p]
            return mixcheck.SfxInfo(i.peak, min(i.dur, s.dur) if s.dur else i.dur, i.phone, i.loud)

        look = mo.styles_list().get(tl.motion_style, {})
        words = self._spoken_words()
        voice = self._voice_db()
        issues = mixcheck.check(tl.sfx, words, info, tempo=look.get("tempo", ""),
                                profile=look.get("sfx_profile", ""), music=tl.music, duration=tl.duration,
                                path_of=path_of, voice_db=voice)
        stats = {"efecte": len(tl.sfx), "cuvinte": len(words),
                 "muzică": f"{tl.music.volume_db:g} dB{' cu ducking' if tl.music.duck else ''}" if tl.music else "fără",
                 "tempo": look.get("tempo") or "normal"}
        if voice is not None:
            stats["vocea"] = f"{voice:.0f} dBFS"
        if not words:
            stats["atenție"] = "fără transcriere: mascarea pe cuvinte nu s-a verificat"
        return mixcheck.report(issues, stats)

    def cut_check(self) -> str:
        """Verifică tăieturile (skill edit-theory): tăietura în cuvânt, silaba ciupită, finalul tăiat, aerul mort,
        cuvintele lipite, cadrele-flash, tăietura dublă cu B-roll-ul, săritura pe jumătate, ritmul de metronom."""
        from . import cutcheck

        tl = self.tl
        trs = {}
        for c in tl.clips:
            if c.asset not in trs and (self.dir / "cache" / f"{c.asset}.transcript.json").exists():
                trs[c.asset] = self.transcript(c.asset)
        beat = bool(tl.beat_fx) or (tl.music is not None and not trs)
        envs = {}
        for a in ([] if beat else trs):
            f = self.dir / "cache" / f"{a}.cutenv.npy"
            if not f.exists() and self.s.assets[a].has_audio:
                np.save(f, cutcheck.envelope(self.s.assets[a].path))
            if f.exists():
                envs[a] = np.load(f)
        issues, stats = cutcheck.check(tl, trs, beat=beat, envs=envs)
        if beat:
            stats["mod"] = "pe muzică"
        return cutcheck.report(issues, stats)

    def sfx_add(self, kind: str, at: float, volume_db: float = -8.0, variant: str = "", dur: float = 0.0) -> str:
        from .sfx import BEDS
        from .sfxlib import index, lib_dir

        if kind not in SFX_KINDS:
            m = self.s.assets.get(kind)
            if m is None or not m.has_audio:
                raise ValueError(f"sfx necunoscut; presetări: {', '.join(SFX_KINDS)} sau id-ul unui asset audio")
        if not -40 <= volume_db <= 6:
            raise ValueError("volume_db între -40 și 6")
        if not 0 <= at < self.tl.duration:
            raise ValueError(f"at în afara montajului (0-{self.tl.duration:.2f}s)")
        if dur and not 0.05 <= dur <= 60:
            raise ValueError("dur între 0.05 și 60 s (0 = tot sunetul)")
        if variant:  # doar o cale din indexul bibliotecii, pentru tipul ăsta (din sfx_search)
            items = index().get(kind) or []
            if not any(x["file"] == variant for x in items) or not (lib_dir() / variant).is_file():
                raise ValueError(f"varianta „{variant}” nu e în bibliotecă la „{kind}”; caută cu sfx_search "
                                 "(și ia-o cu sfx_fetch dacă e doar în catalog)")
        elif kind in BEDS and not index().get(kind):
            raise ValueError(f"„{kind}” e un pat de sunet real, fără variantă sintetizată: ia-l întâi din catalog "
                             f"(sfx_search kind={kind}, apoi sfx_fetch)")
        with self.edit() as tl:
            s = Sfx(id=_new_id("x", {x.id for x in tl.sfx}), kind=kind, at=round(at, 3), volume_db=volume_db,
                    variant=variant or None, dur=round(dur, 3) if dur else None)
            tl.sfx.append(s)
        return f"{s.id} adăugat\n{self.tl.view()}"

    def overlay_add(self, kind: str, start: float, duration: float, opacity: float = 0.8, blend: str = "",
                    variant: str = "", speed: float = 1.0) -> str:
        from . import overlaylib
        from .timeline import Overlay

        if kind not in overlaylib.KINDS:
            raise ValueError(f"overlay necunoscut; tipuri: {', '.join(overlaylib.KINDS)}")
        if not overlaylib.index().get(kind):
            raise ValueError(f"biblioteca n-are „{kind}”: rulează `vedit-overlays fetch`")
        if blend and blend not in overlaylib.BLENDS:
            raise ValueError(f"blend: {', '.join(overlaylib.BLENDS)}")
        if variant and not any(x["file"] == variant for x in overlaylib.index()[kind]):
            raise ValueError(f"varianta „{variant}” nu e în bibliotecă (vezi overlay_list)")
        if not 0 <= start < self.tl.duration:
            raise ValueError(f"start în afara montajului (0-{self.tl.duration:.2f}s)")
        if not 0.1 <= duration <= 600 or not 0.05 <= opacity <= 1 or not 0.25 <= speed <= 4:
            raise ValueError("duration 0.1-600 s, opacity 0.05-1, speed 0.25-4")
        with self.edit() as tl:
            o = Overlay(id=_new_id("ov", {x.id for x in tl.overlays}), kind=kind, start=round(start, 3),
                        duration=round(min(duration, tl.duration - start), 3), opacity=round(opacity, 3),
                        blend=blend or None, variant=variant or None, speed=speed)
            tl.overlays.append(o)
        return f"{o.id} adăugat ({kind}, {o.start:.2f}-{o.end:.2f}s)\n{self.tl.view()}"

    def overlay_remove(self, ids: str) -> str:
        want = set(_ids(ids))
        with self.edit() as tl:
            if want == {"all"}:
                tl.overlays = []
            else:
                missing = want - {x.id for x in tl.overlays}
                if missing:
                    raise KeyError(f"overlay-uri inexistente: {', '.join(sorted(missing))}")
                tl.overlays = [x for x in tl.overlays if x.id not in want]
        return self.tl.view()

    def sfx_remove(self, ids: str) -> str:
        want = set(_ids(ids))
        with self.edit() as tl:
            if want == {"all"}:
                tl.sfx = []
            else:
                missing = want - {x.id for x in tl.sfx}
                if missing:
                    raise KeyError(f"sfx inexistente: {', '.join(sorted(missing))}")
                tl.sfx = [x for x in tl.sfx if x.id not in want]
        return self.tl.view()

    def sfx_auto(self, transitions: bool = True, graphics: bool = True, punch_ins: bool = True,
                 volume_db: float = -10.0) -> str:
        """Efecte sonore acolo unde un editor le-ar pune: whoosh pe tranziții, pop/impact pe grafice, swipe pe
        punch-in. Refacerea înlocuiește doar efectele puse automat (id `xa…`), nu pe cele puse de mână."""
        from .sfx import duration as sfx_dur

        tl = self.tl
        plan: list[tuple[str, float, float]] = []
        starts = tl.starts()
        cuts: set[float] = set()  # whoosh-urile tranzițiilor: nu cad la regula de densitate
        if transitions:
            for c, s in zip(tl.clips[1:], starts[1:]):
                if c.transition:  # vârful whoosh-ului pe mijlocul tranziției
                    at = s + c.transition.duration / 2 - sfx_dur("whoosh") / 2
                    plan.append(("whoosh", at, 0))
                    cuts.add(round(at, 3))
        if punch_ins:
            for a, b, s in zip(tl.clips, tl.clips[1:], starts[1:]):
                if not b.transition and a.asset == b.asset and abs(a.crop.zoom - b.crop.zoom) > 0.08:
                    plan.append(("swipe", s - 0.05, -4))
        if graphics:
            sound = {"title_card": "impact", "lower_third": "swipe", "callout": "pop", "cta": "pop", "list": "pop",
                     "kinetic": "pop", "circle": "pop", "counter": "ding"}
            for g in tl.graphics:
                kind = sound.get(g.kind)
                if not kind:
                    continue
                at = g.start + 0.7 * g.duration if g.kind == "counter" else g.start
                plan.append((kind, at, -3 if kind == "impact" else 0))
                if g.kind == "list":  # câte un pop pe fiecare rând care apare
                    step = 0.6 * g.duration / max(len(g.items), 1)
                    plan += [("pop", g.start + step * k, -2) for k in range(1, len(g.items))]
            from .motion import hits

            for mv in tl.motion:  # blocurile de motion: sunetul pe lovitura animației, nu pe începutul blocului
                plan += hits(mv.block, mv.params, mv.start, mv.end - mv.start)
        plan.sort(key=lambda x: x[1])
        dedup: list[tuple[str, float, float]] = []
        for k, at, extra in plan:  # două sunete la mai puțin de 0.12 s se calcă: rămâne cel mai puternic
            if dedup and at - dedup[-1][1] < 0.12:
                if extra > dedup[-1][2]:
                    dedup[-1] = (k, at, extra)
                continue
            dedup.append((k, at, extra))
        # densitatea (reels-pro §5): sunetele de dinainte de lovitură (whoosh/swipe) la cel puțin 3,5 s unul de altul;
        # cel de pe o tranziție rămâne mereu, iar loviturile (impact, pop, ding) rămân toate
        # tempo-ul look-ului (styles/*.json): chill = sunete rare și discrete, hyper = sunet pe aproape orice mișcare
        from . import motion as mo

        look = mo.styles_list().get(tl.motion_style, {})
        tempo = look.get("tempo", "")
        sparse = look.get("sfx_profile") == "sparse"
        if sparse:  # Iman: fără pop / click pe cuvinte; rămân loviturile joase, whoosh-urile de scenă, riserele
            dedup = [x for x in dedup if x[0] not in ("pop", "click")]
        gap = {"chill": 4.5, "hyper": 1.2}.get(tempo, 3.5)
        soft = {"chill": -2.0, "hyper": 1.0}.get(tempo, 0.0)
        dedup = [(k, at, extra + (soft if k in ("pop", "click", "swipe") else 0)) for k, at, extra in dedup]
        kept: list[tuple[str, float, float]] = []
        last_lead = -1e9
        for k, at, extra in dedup:
            if k in ("whoosh", "swipe") and round(at, 3) not in cuts and at - last_lead < gap:
                continue
            if k in ("whoosh", "swipe"):
                last_lead = at
            kept.append((k, at, extra))
        if graphics and not sparse:  # un bloc rămas fără sunet (titlurile au doar whoosh) primește un pop discret
            from .motion import hits

            for mv in tl.motion:
                hs = hits(mv.block, mv.params, mv.start, mv.end - mv.start)
                if hs and not any(abs(a - h[1]) < 0.3 for _, a, _ in kept for h in hs):
                    kept.append(("pop", hs[0][1] + 0.15, -4))
            kept.sort(key=lambda x: x[1])
        plan = sorted((k, round(max(at, 0), 3), extra) for k, at, extra in kept if at < tl.duration - 0.05)
        plan = self._unmask(plan, volume_db)
        with self.edit() as tl:
            tl.sfx = [x for x in tl.sfx if not x.id.startswith("xa")]
            used = {x.id for x in tl.sfx}
            for kind, at, extra in plan:
                sid = _new_id("xa", used)
                used.add(sid)
                tl.sfx.append(Sfx(id=sid, kind=kind, at=at, volume_db=volume_db + extra))
        counts = {}
        for kind, _, _ in plan:
            counts[kind] = counts.get(kind, 0) + 1
        summary = ", ".join(f"{n}× {k}" for k, n in counts.items()) or "nimic (nu există tranziții, punch-in sau grafice)"
        return f"sfx automat: {summary}\n{self.tl.view()}"

    # ------------------------------------------------------------------ corecturi de text
    def numbers_check(self, asset: str, apply: bool = False, model: str = "medium") -> str:
        """Cifrele din transcript, ascultate a doua oară cu un model mai mare. Unde cele două nu se potrivesc, arată
        ambele variante; apply=True corectează cuvintele la care numărul de cifre din fereastră e același."""
        from . import transcribe as T

        tr = self.transcript(asset)
        spans = T.number_spans(tr)
        if not spans:
            return "nicio cifră în transcript"
        heard = T.relisten(self._asset(asset).path, [(a, b) for a, b, _ in spans], model, tr.language or None)
        rows, fixes = [], []
        for (a, b, ws), again in zip(spans, heard):
            # doar cifrele care cad în jurul cuvintelor noastre (fereastra are margini de context)
            lo, hi = ws[0].start - 0.6, ws[-1].end + 0.6
            nums = [w for w in again if T.NUMBER.search(w.text) and lo <= w.start <= hi]
            ours, theirs = [T.digits(w.text) for w in ws], [T.digits(w.text) for w in nums]
            if ours == theirs:
                continue
            said = " ".join(w.text for w in again)[:90]
            if len(ours) == len(theirs):
                for w, n in zip(ws, nums):
                    if T.digits(w.text) != T.digits(n.text):
                        rows.append(f"w{w.i} [{w.start:.2f}s] „{w.text}” · {model} aude „{n.text}” (în: „{said}”)")
                        fixes.append(f"w{w.i}={n.text}")
            else:
                rows.append(f"w{ws[0].i}-w{ws[-1].i} [{a:.1f}-{b:.1f}s] „{' '.join(w.text for w in ws)}” · {model} aude "
                            f"„{said}”: alt număr de cifre, verifică de mână")
        if not rows:
            return f"{sum(len(ws) for _, _, ws in spans)} cifre verificate cu {model}: toate la fel"
        head = f"{len(rows)} diferențe la cifre (din {sum(len(ws) for _, _, ws in spans)}):"
        if apply and fixes:
            self.transcript_fix(asset, "|".join(fixes))
            head = f"{len(fixes)} cifre corectate după {model}; " + head
        elif fixes:
            head += f" corectează cu transcript_fix(\"{'|'.join(fixes)}\") sau numbers_check(apply=true)"
        return head + "\n" + "\n".join(rows)

    def transcript_fix(self, asset: str, fixes: str) -> str:
        """Corectează cuvinte transcrise greșit (nume, branduri): 'w12=Mihai|w40=vedit'. Subtitrările făcute din
        acest transcript se refac automat, cu același stil."""
        from .captions import build_captions

        tr = self.transcript(asset)
        by_id = {w.i: w for w in tr.words}
        changed = []
        drop: set[int] = set()
        # separatorul e „|”; acceptăm și virgula înaintea unui nou „wN=” (agenții o folosesc des)
        for part in [x for x in re.split(r"\||,(?=\s*w\d+\s*=)", fixes) if x.strip().strip(",")]:
            part = part.strip().rstrip(",")
            if "=" not in part:
                raise ValueError(f"corectură invalidă {part!r}: format 'w12=Text'")
            wid, text = part.split("=", 1)
            m = re.fullmatch(r"\s*w?(\d+)\s*", wid)
            text = " ".join(text.split())
            if not m or int(m[1]) not in by_id:
                raise ValueError(f"cuvânt inexistent: {wid.strip()}")
            w = by_id[int(m[1])]
            if text == "-":
                # a word Whisper split off or invented ("acest a" -> "acesta" + "-"): it goes, its time
                # goes to the word before it, so the timing of the rest does not move
                drop.add(w.i)
                changed.append(f"w{w.i}: {w.text} -> (șters)")
                continue
            if not text or len(text) > 40:
                raise ValueError("textul corectat: 1-40 caractere (sau '-' ca să ștergi cuvântul)")
            changed.append(f"w{w.i}: {w.text} -> {text}")
            w.text = text
        if drop:
            kept = []
            for w in tr.words:
                if w.i in drop:
                    if kept:
                        kept[-1].end = max(kept[-1].end, w.end)
                    continue
                kept.append(w)
            tr.words = kept
        self.set_transcript(asset, tr)
        rebuilt = any((c.word_ids or [""])[0].startswith(f"{asset}:") for c in self.tl.captions)
        if rebuilt:
            with self.edit() as tl:
                build_captions(tl, asset, self.transcript(asset), style=tl.caption_style)
        return "corectat: " + "; ".join(changed) + (" (subtitrările refăcute)" if rebuilt else "")

    def captions_list(self) -> str:
        return "\n".join(f"{k} [{c.start:.2f}-{c.end:.2f}] {c.text}" for k, c in enumerate(self.tl.captions)) \
            or "(fără subtitrări)"

    def captions_text(self, items: str) -> str:
        """Rescrie textul unor subtitrări după index: '0=Hello everyone|1=Today we talk'. Pentru traduceri și
        reformulări; acele subtitrări pierd sincronizarea pe cuvânt (karaoke / evidențiere)."""
        edits = {}
        for part in [x for x in items.split("|") if x.strip()]:
            if "=" not in part:
                raise ValueError(f"format 'index=text', nu {part!r}")
            k, text = part.split("=", 1)
            text = " ".join(text.split())
            if not k.strip().isdigit() or not text or len(text) > 120:
                raise ValueError(f"subtitrare invalidă: {part[:40]!r} (index + text de 1-120 caractere)")
            edits[int(k)] = text
        with self.edit() as tl:
            bad = [k for k in edits if k >= len(tl.captions)]
            if bad:
                raise ValueError(f"indexuri inexistente: {bad} (sunt {len(tl.captions)} subtitrări)")
            for k, text in edits.items():
                c = tl.captions[k]
                c.text, c.word_ids, c.word_durs = text, None, None
        return f"{len(edits)} subtitrări rescrise"

    # ------------------------------------------------------------------ vorbire curată și ritm
    FILLERS = {
        "ro": {"ăă", "ăăă", "ăăăă", "ââ", "îî", "îîî", "hmm", "hm", "mm", "mhm", "ăm", "ăăm", "eee", "ee", "aaa", "aa"},
        "en": {"um", "uh", "uhm", "umm", "uhh", "erm", "er", "ah", "hmm", "hm", "mm", "mhm"},
        "hu": {"öö", "ööö", "hát", "izé", "hmm", "hm", "mm", "ee", "eee"},
    }

    def clean_speech(self, asset: str = "", fillers: bool = True, repeats: bool = True, lang: str = "") -> str:
        """Scoate „ăăă / hmm / um” și repetițiile (bâlbe: „eu eu”, „și și asta și asta”) din montaj, pe cuvinte.
        Restul tăieturilor rămân; subtitrările și graficele se mută singure (ripple)."""
        import unicodedata

        tl = self.tl
        aid = asset or (tl.clips[0].asset if tl.clips else "")
        if not aid:
            raise ValueError("dă asset-ul (clipul cu vorbire)")
        words = self.transcript(aid).words
        if tl.clips:  # doar cuvintele care se aud încă în montaj
            kept = [(c.src_in, c.src_out) for c in tl.clips if c.asset == aid]
            words = [w for w in words if any(a <= (w.start + w.end) / 2 < b for a, b in kept)]

        def norm(t: str) -> str:
            # NFC: diacriticele rămân („ăm” e ezitare, „am” e verb); doar punctuația și spațiile pleacă
            t = unicodedata.normalize("NFC", t.lower())
            return "".join(ch for ch in t if ch.isalnum())

        filler_set = set().union(*self.FILLERS.values()) if not lang else self.FILLERS.get(lang, set())
        filler_norm = {norm(f) for f in filler_set}
        drop: set[int] = set()
        if fillers:
            drop |= {w.i for w in words if norm(w.text) and norm(w.text) in filler_norm}
        if repeats:  # repetiție imediată de 1-3 cuvinte: păstrăm ultima variantă (de obicei cea spusă bine)
            toks = [(w.i, norm(w.text)) for w in words if w.i not in drop and norm(w.text)]
            k = 0
            while k < len(toks):
                for n in (3, 2, 1):
                    a, b = toks[k:k + n], toks[k + n:k + 2 * n]
                    if len(b) == n and [t for _, t in a] == [t for _, t in b] and (n > 1 or len(a[0][1]) > 1):
                        drop |= {i for i, _ in a}
                        k += n - 1
                        break
                k += 1
        if not drop:
            return "nimic de curățat: fără „ăăă” sau repetiții în transcript"
        ids = sorted(drop)
        spans, start = [], ids[0]
        for prev, cur in zip(ids, ids[1:] + [None]):
            if cur != prev + 1:
                spans.append(f"w{start}" if start == prev else f"w{start}-w{prev}")
                start = cur
        before = tl.duration
        self.remove_words(aid, ",".join(spans))
        text = {w.i: w.text for w in words}
        sample = ", ".join(text[i] for i in ids[:12])
        return (f"curățat: {len(ids)} cuvinte ({sample}{'…' if len(ids) > 12 else ''}); "
                f"{before:.1f}s -> {self.tl.duration:.1f}s")

    def auto_pacing(self, clip_ids: str = "all", max_static: float = 4.0, zoom: float = 1.2) -> str:
        """Niciun cadru static mai lung de `max_static` secunde: împarte clipurile lungi pe final de cuvânt și
        alternează încadrarea normală cu un punch-in (jump cut), ca editorii de TikTok / YouTube."""
        if not 1.5 <= max_static <= 15:
            raise ValueError("max_static între 1.5 și 15 secunde")
        if not 1.05 <= zoom <= 1.5:
            raise ValueError("zoom între 1.05 și 1.5")
        ids = self._clip_ids(clip_ids)
        tl = self.tl
        ends: dict[str, list[float]] = {}
        for c in tl.clips:
            if c.asset not in ends and (self.dir / "cache" / f"{c.asset}.transcript.json").exists():
                ends[c.asset] = [w.end for w in self.transcript(c.asset).words]
        plan: dict[str, list[float]] = {}  # clip -> tăieturi, în timp sursă
        for c, st in zip(tl.clips, tl.starts()):
            # clipurile cu mișcare proprie (zoom animat, split-screen, viteză) nu sunt statice
            if c.id not in ids or c.split or c.anim or c.speed != 1 or c.body <= max_static * 1.3:
                continue
            pts, t = [], c.src_in + max_static
            while t < c.src_out - max_static * 0.5:
                # cel mai apropiat final de cuvânt, ca tăietura să nu cadă în mijlocul lui
                near = min((e for e in ends.get(c.asset, []) if c.src_in < e < c.src_out),
                           key=lambda e: abs(e - t), default=t)
                cut = near if abs(near - t) < max_static * 0.4 else t
                pts.append(round(cut, 3))
                t = cut + max_static
            if pts:
                plan[c.id] = pts
        if not plan:
            return "nimic de făcut: niciun clip static mai lung decât limita"
        with self.edit() as tl:
            used = {c.id for c in tl.clips}
            out = []
            for c in tl.clips:
                if c.id not in plan:
                    out.append(c)
                    continue
                edges = [c.src_in, *plan[c.id], c.src_out]
                for k, (a, b) in enumerate(zip(edges, edges[1:])):
                    p = c.model_copy(deep=True)
                    if k:
                        p.id = _new_id(f"{c.id}p", used)
                        used.add(p.id)
                        p.transition = None
                    p.src_in, p.src_out = a, b
                    p.freeze = c.freeze if k == len(edges) - 2 else 0.0
                    if k % 2:  # jump cut: încadrare mai strânsă pe bucățile impare
                        p.crop.zoom = round(min(c.crop.zoom * zoom, 2.0), 3)
                    out.append(p)
            tl.clips = out
        n = sum(len(v) for v in plan.values())
        return f"pacing: {n} tăieturi noi, punch-in x{zoom:g} alternativ\n{self.tl.view()}"

    # ------------------------------------------------------------------ cenzură
    PROFANITY = {
        "ro": ["pul*", "pizd*", "fut*", "futu*", "muie", "muist*", "căcat*", "cacat*", "curv*", "labagi*"],
        "en": ["fuck*", "motherfuck*", "shit*", "bullshit", "bitch*", "asshole*", "cunt*", "dick", "dickhead*"],
        "hu": ["bazd*", "kurv*", "fasz*", "picsa", "geci*", "szar*"],
    }

    def censor_words(self, words: str = "", asset: str = "", mode: str = "bleep", lang: str = "") -> str:
        """Cenzură ca la TV: cuvintele date (id-uri 'w12,w40' sau texte 'cuvânt,prefix*') sunt mutate și, cu
        mode='bleep', acoperite cu bip. words='' = lista de înjurături încorporată (ro/en/hu). În subtitrări
        apar ca „f***”. Imaginea nu se schimbă, durata rămâne aceeași."""
        from .captions import build_captions

        if mode not in ("bleep", "mute"):
            raise ValueError("mode: bleep sau mute")
        tl0 = self.tl
        asset = asset or next((c.asset for c in tl0.clips), "")
        if not asset:
            raise ValueError("timeline-ul e gol")
        tr = self.transcript(asset)
        spec = _ids(words.replace("|", ","))
        if not spec:
            langs = [lang] if lang else list(self.PROFANITY)
            if any(x not in self.PROFANITY for x in langs):
                raise ValueError(f"lang: {', '.join(self.PROFANITY)}")
            spec = [p for x in langs for p in self.PROFANITY[x]]
        ids = {int(x[1:]) for x in spec if re.fullmatch(r"w\d+", x)}
        pats = [x.lower() for x in spec if not re.fullmatch(r"w\d+", x)]

        def bad(text: str) -> bool:
            t = re.sub(r"[^\w-]", "", text.lower())
            return bool(t) and any(t.startswith(p[:-1]) if p.endswith("*") else t == p for p in pats)

        hit = [w for w in tr.words if w.i in ids or bad(w.text)]
        if not hit:
            return "nimic de cenzurat: niciun cuvânt nu se potrivește"
        with self.edit() as tl:
            spans = []
            for w in hit:
                for c, st in zip(tl.clips, tl.starts()):
                    if c.asset != asset or w.end <= c.src_in or w.start >= c.src_out:
                        continue
                    a = c.tl_at(st, max(w.start - 0.03, c.src_in))
                    b = c.tl_at(st, min(w.end + 0.03, c.src_out))
                    if b - a < 0.12:  # bipul trebuie să se audă, iar bucata să aibă măcar 2 cadre
                        a, b = max(st, (a + b) / 2 - 0.06), min(st + c.body, (a + b) / 2 + 0.06)
                    spans.append((round(a, 3), round(b, 3)))
            for a, b in spans:
                tl.split_at(a)
                tl.split_at(b)
            for c, st in zip(tl.clips, tl.starts()):
                if any(st >= a - 1e-3 and st + c.body <= b + 1e-3 for a, b in spans):
                    c.volume_db = -100.0
            if mode == "bleep":
                used = {x.id for x in tl.sfx}
                for a, b in spans:
                    x = Sfx(id=_new_id("xc", used), kind="bleep", at=a, dur=round(b - a, 3), volume_db=-14.0)
                    used.add(x.id)
                    tl.sfx.append(x)
            for w in hit:  # subtitrările arată „f***”; transcriptul rămâne așa (revenire: transcript_fix)
                core = re.sub(r"[^\w]", "", w.text)
                if len(core) > 1 and "*" not in core:
                    w.text = w.text.replace(core, core[0] + "*" * (len(core) - 1), 1)
            self.set_transcript(asset, tr)
            if any((c.word_ids or [""])[0].startswith(f"{asset}:") for c in tl.captions):
                build_captions(tl, asset, tr, style=tl.caption_style)
        return f"cenzurat {len(spans)} cuvinte ({mode}): " + ", ".join(f"w{w.i}" for w in hit[:30])

    # ------------------------------------------------------------------ retuș și curățarea imaginii
    def retouch(self, clip_ids: str = "all", strength: float = 0.4) -> str:
        """Netezirea pielii pe toate fețele (urmărite), păstrând ochii, conturul și firele de păr clare."""
        from .privacy import face_mask_video

        if not 0 <= strength <= 1:
            raise ValueError("strength între 0 (scos) și 1; natural: 0.25-0.45")
        ids = self._clip_ids(clip_ids)
        clips = [c for c in self.tl.clips if c.id in ids and not c.split]
        masks, empty = {}, []
        if strength > 0:
            for aid in {c.angle or c.asset for c in clips}:
                m = self._asset(aid)
                track = self.face_track(aid, fps=6.0)
                tag = _ranges_tag(track)
                out = self.dir / "cache" / f"{aid}.skin{tag}.mask.mp4"
                if not out.exists():
                    if face_mask_video(track["samples"], m.width, m.height, m.duration, str(out)) == 0:
                        empty.append(aid)
                masks[aid] = str(out.resolve())
        with self.edit() as tl:
            tl.skin_masks.update(masks)
            for c in tl.clips:
                if c.id in {x.id for x in clips}:
                    c.retouch = round(strength, 3)
        warn = f"\nATENȚIE: nicio față în {', '.join(empty)}" if empty else ""
        return f"retuș {strength:.0%} pe {len(clips)} clipuri{warn}"

    def enhance(self, clip_ids: str = "all", denoise: str = "", sharpen: float = 0.0) -> str:
        if denoise not in ("", "light", "medium", "strong", "none"):
            raise ValueError("denoise: light, medium, strong sau none")
        if not 0 <= sharpen <= 1:
            raise ValueError("sharpen între 0 și 1; natural: 0.2-0.4")
        ids = self._clip_ids(clip_ids)
        with self.edit() as tl:
            for c in tl.clips:
                if c.id in ids:
                    c.denoise = "" if denoise == "none" else denoise
                    c.sharpen = round(sharpen, 3)
        slow = " (strong e lent: ~2-4x durata clipului la randare)" if denoise == "strong" else ""
        return f"imagine: denoise={denoise or '-'} sharpen={sharpen:g} pe {len(ids)} clipuri{slow}"

    # ------------------------------------------------------------------ confidențialitate
    def blur_faces(self, clip_ids: str = "all", keep_main: bool = False, style: str = "blur", off: bool = False) -> str:
        """Ascunde fețele (blur / pixel), urmărite pe tot clipul: trecători, copii, oameni fără acord.
        keep_main=True: persoana principală (fața cea mai mare) rămâne vizibilă. off=True scoate blur-ul."""
        from .privacy import face_mask_video
        from .timeline import Privacy

        if style not in ("blur", "pixel"):
            raise ValueError("style: blur sau pixel")
        ids = self._clip_ids(clip_ids)
        clips = [c for c in self.tl.clips if c.id in ids]
        if any(c.split for c in clips) and not off:
            raise ValueError("blur-ul pe fețe nu merge pe clipuri split-screen")
        masks, hits = {}, {}
        if not off:
            for aid in {c.angle or c.asset for c in clips}:
                m = self._asset(aid)
                if not m.has_video:
                    raise ValueError(f"{aid} nu are imagine")
                track = self.face_track(aid, fps=4.0)
                out = self.dir / "cache" / f"{aid}.faces{'_keep' if keep_main else ''}{_ranges_tag(track)}.mask.mp4"
                if not out.exists():
                    hits[aid] = face_mask_video(track["samples"], m.width, m.height, m.duration, str(out),
                                                keep_largest=keep_main)
                masks[aid] = str(out.resolve())
        with self.edit() as tl:
            tl.face_masks.update(masks)
            for c in tl.clips:
                if c.id not in ids:
                    continue
                pv = c.privacy or Privacy()
                if off:
                    pv.faces = False
                else:
                    pv.faces, pv.style = True, style
                    tl.face_masks[c.angle or c.asset] = masks[c.angle or c.asset]
                c.privacy = pv if (pv.faces or pv.boxes) else None
        if off:
            return f"blur pe fețe scos de pe {len(clips)} clipuri"
        none = [a for a, n in hits.items() if n == 0]
        warn = f"\nATENȚIE: nicio față găsită în {', '.join(none)} (verifică cu frames_look)" if none else ""
        return f"fețe ascunse ({style}{', fără persoana principală' if keep_main else ''}) pe {len(clips)} clipuri. " \
               f"Verifică pe preview: fețele din profil sau foarte mici pot scăpa.{warn}"

    def blur_region(self, start: float, end: float, x: float, y: float, w: float, h: float,
                    style: str = "blur") -> str:
        """Ascunde un dreptunghi fix pe [start, end) din montaj: număr de mașină, ecran, adresă, logo.
        x, y, w, h normalizate 0..1 față de cadrul SURSĂ (vezi frames_look pe asset)."""
        from .timeline import Box, Privacy

        if style not in ("blur", "pixel"):
            raise ValueError("style: blur sau pixel")
        if not (0 <= x < 1 and 0 <= y < 1 and 0.01 <= w <= 1 and 0.01 <= h <= 1):
            raise ValueError("x, y în [0, 1); w, h în [0.01, 1] (fracții din cadrul sursă)")
        box = Box(x=round(x, 4), y=round(y, 4), w=round(min(w, 1 - x), 4), h=round(min(h, 1 - y), 4))
        with self.edit() as tl:
            clips = _in_range(tl, start, min(end, tl.duration))
            if not clips:
                raise ValueError("niciun clip în intervalul dat")
            for c in clips:
                if c.split:
                    raise ValueError("blur_region nu merge pe clipuri split-screen")
                pv = c.privacy or Privacy()
                pv.boxes.append(box.model_copy())
                pv.style = style
                c.privacy = pv
        return f"zonă ascunsă ({style}) pe {len(clips)} clipuri\n{self.tl.view()}"

    def blur_clear(self, clip_ids: str = "all") -> str:
        ids = self._clip_ids(clip_ids)
        with self.edit() as tl:
            for c in tl.clips:
                if c.id in ids:
                    c.privacy = None
        return self.tl.view()

    # ------------------------------------------------------------------ dublaj
    def dub(self, segments: str, lang: str = "en", original_db: float = -100.0, speed: float = 1.0) -> str:
        """Dublaj cu voce AI: segments = câte un rând 'start-end|text tradus' în timp de MONTAJ (din
        captions_list). Fiecare replică începe la start și e grăbită ușor dacă nu încape până la următoarea.
        Vocea originală e oprită (original_db=-100) sau lăsată încet (ex. -24). Pas FINAL: după tăieturi."""
        import hashlib
        import wave

        import numpy as np

        from .captions import build_captions
        from .timeline import Narration
        from .transcribe import Transcript, Word
        from .tts import SR_OUT, synth

        tl = self.tl
        if not tl.clips:
            raise ValueError("timeline-ul e gol")
        if not -100 <= original_db <= 0:
            raise ValueError("original_db între -100 (oprit) și 0")
        rows = []
        for line in [x for x in segments.splitlines() if x.strip()]:
            m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*\|\s*(.+?)\s*", line)
            if not m:
                raise ValueError(f"rând invalid {line[:60]!r}: format '12.3-15.8|textul tradus'")
            a, b, text = float(m[1]), float(m[2]), " ".join(m[3].split())
            if not 0 <= a < b <= tl.duration + 0.5 or len(text) > 600:
                raise ValueError(f"rând invalid {line[:60]!r}: timpii în 0-{tl.duration:.2f}s, textul sub 600 caractere")
            rows.append((a, b, text))
        if not rows:
            raise ValueError("niciun segment")
        rows.sort()
        if any(r[0] < p[1] - 0.05 for p, r in zip(rows, rows[1:])):
            raise ValueError("segmentele se suprapun")
        total = int((tl.duration + 1.0) * SR_OUT)
        mix = np.zeros(total, np.float32)
        words: list[tuple[float, float, str]] = []
        fast, long = [], []
        tmpdir = self.dir / "cache" / "dub"
        tmpdir.mkdir(parents=True, exist_ok=True)
        for k, (a, b, text) in enumerate(rows):
            room = (rows[k + 1][0] if k + 1 < len(rows) else tl.duration) - a  # poate intra în pauza de după
            sp = speed
            for _ in range(4):  # viteza vocii nu scurtează perfect proporțional: câteva ajustări
                key = hashlib.sha1(f"{lang}|{sp:.3f}|{text}".encode()).hexdigest()[:12]
                f = tmpdir / f"{key}.wav"
                ws = synth(text, lang, str(f), sp)
                spoken = ws[-1][1] + 0.05
                if spoken <= room or sp >= 1.5:
                    break
                sp = min(1.5, sp * spoken / max(room, 0.3) * 1.03)
            if sp > speed * 1.02:
                fast.append(f"{a:.1f}s x{sp / speed:.2f}")
            if spoken > room + 0.05:
                long.append(f"{a:.1f}s ({spoken:.1f}s în {room:.1f}s)")
            with wave.open(str(f)) as wf:
                y = np.frombuffer(wf.readframes(wf.getnframes()), "<i2").astype(np.float32) / 32768
            y = y[: int(max(room, spoken) * SR_OUT)]
            i = int(a * SR_OUT)
            n = min(len(y), total - i)
            mix[i:i + n] += y[:n]
            words += [(round(a + s, 3), round(a + e, 3), t) for s, e, t in ws if a + s < tl.duration]
        key = hashlib.sha1(f"{lang}|{speed}|{segments}".encode()).hexdigest()[:10]
        out = self.dir / "uploads" / f"dub_{lang}_{key}.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR_OUT)
            wf.writeframes((np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
        aid = _new_id(f"dub_{lang}", set(self.s.assets))
        self.add_asset(str(out), aid)
        tr = Transcript(words=[Word(i=i, start=s, end=e, text=t) for i, (s, e, t) in enumerate(words)])
        self.set_transcript(aid, tr)
        self.s.meta[aid] = {"source": "dub", "lang": lang}
        self.save()
        with self.edit() as tl:
            tl.narration = Narration(asset=aid, start=0.0, volume_db=0.0)
            for c in tl.clips:
                c.volume_db = original_db
            if tl.captions:
                tl.captions = []   # build_captions le păstrează pe ale altor asseturi: aici ar rămâne limba veche
                build_captions(tl, aid, tr, style=tl.caption_style)
        note = f"; grăbite ca să încapă: {', '.join(fast)}" if fast else ""
        if long:
            note += f". PREA LUNGI (se suprapun cu replica următoare), scurtează traducerea: {', '.join(long)}"
        return (f"dublaj {lang}: {len(rows)} replici pe A3 ({aid}), vocea originală "
                f"{'oprită' if original_db <= -90 else f'la {original_db:g} dB'}{note}. "
                f"Subtitrările {'refăcute în ' + lang if tl.captions else ': captions_add(asset=' + repr(aid) + ')'}. "
                "Nu mai tăia după dublaj (vocea nu urmează tăieturile); dacă tai, refă dub.")

    # ------------------------------------------------------------------ momente virale și hook
    def visual_search(self, query: str, assets: str = "all", top: int = 8, every: float = 1.0) -> str:
        """Momentele din filmările proiectului care ARATĂ ce cere query (CLIP, local). Indexul fiecărui asset se face
        o dată (un cadru la `every` s) și se ține în cache/<asset>.clip_<every>.npz."""
        import numpy as np

        from . import visual_search as vs

        query = " ".join(str(query).split())
        if not 2 <= len(query) <= 200:
            raise ValueError("query: o descriere scurtă a imaginii, în engleză (ex. „red car on a highway”)")
        every = min(max(float(every), 0.5), 10.0)
        ids = [a for a, m in self.s.assets.items() if m.has_video] if assets in ("", "all") else _ids(assets)
        indexes, made = {}, []
        for aid in ids:
            m = self._asset(aid)
            if not m.has_video:
                raise ValueError(f"{aid} nu are imagine")
            f = self.dir / "cache" / f"{aid}.clip_{every:g}.npz"
            ix = None
            if f.exists():
                z = np.load(f)
                if int(z["v"]) == vs.INDEX_VERSION:
                    ix = {"every": float(z["every"]), "times": z["times"].tolist(), "vec": z["vec"]}
            if ix is None:
                ix = vs.index_asset(m.path, m.duration, every)
                tmp = f.with_name("." + f.name)
                with open(tmp, "wb") as fh:
                    np.savez(fh, v=ix["v"], every=ix["every"], times=np.array(ix["times"]),
                             vec=np.asarray(ix["vec"], np.float16))
                os.replace(tmp, f)
                made.append(aid)
            indexes[aid] = ix
        if not indexes:
            return "niciun asset cu imagine în proiect"
        hits = vs.search(indexes, query, max(1, min(int(top), 20)))
        head = f"visual_search „{query}”" + (f" (index nou: {', '.join(made)})" if made else "")
        if not hits:
            return head + ": nimic peste media proiectului; descrie altfel (obiect + culoare + acțiune)"
        rows = [f"{h['asset']} {h['t0']:.1f}-{h['t1']:.1f}s (cel mai bun cadru {h['best']:.1f}s) scor {h['score']:.3f} "
                f"[{h['rel']:.0%}]" for h in hits]
        return "\n".join([head + " — scorul e relativ; verifică cu frames_look înainte de broll_add:", *rows])

    def highlights(self, asset: str, n: int = 5, min_len: float = 20.0, max_len: float = 60.0) -> list[dict]:
        """Cele mai bune `n` fragmente pentru shorts (vezi highlights.py), în timp sursă."""
        from .beats import load_mono
        from .highlights import energy, find

        if not 1 <= n <= 20 or not 5 <= min_len < max_len <= 180:
            raise ValueError("n între 1 și 20; 5 <= min_len < max_len <= 180 secunde")
        m = self._asset(aid := asset)
        if not m.has_audio:
            raise ValueError(f"{aid} nu are sunet")
        env = np.asarray(self._cache(aid, "energy_0.25", lambda: energy(load_mono(m.path, sr=8000), 8000).tolist()))
        from .promo import overlap

        ads, said = self.promo(aid, with_mentions=True)
        # cere mai mulți candidați, ca după ce scoatem reclamele să rămână tot `n`
        got = find(self.transcript(aid).words, env, 0.25, min(20, n + 2 * len(ads) + len(said)), min_len, max_len)
        got = [h for h in got if overlap(h["start"], h["end"], ads) <= 0.25]
        for h in got:   # produsul pomenit în fragment: rămâne (poate fi conținut bun), dar coboară și se vede de ce
            hit = [m["said"] for m in said if h["start"] <= m["start"] < h["end"]]
            if hit:
                h["score"] = round(h["score"] - 1.5, 2)
                h["why"].append(f"pomenește produsul lui ({hit[0]})")
        return sorted(got, key=lambda h: -h["score"])[:n]

    def promo(self, asset: str, with_mentions: bool = False):
        """Reclamele din sursă (sponsor, autopromovare, „abonează-te”), în timp sursă (vezi promo.py); cu
        with_mentions, și (blocuri, mențiunile produsului în conținut). Cu VEDIT_SPONSORBLOCK=1 și un video de
        YouTube descărcat cu yt-dlp se adaugă și segmentele SponsorBlock (baza lor e CC BY-NC-SA 4.0)."""
        import os

        from . import promo

        m = self._asset(asset)
        sb: list[dict] = []
        if os.environ.get("VEDIT_SPONSORBLOCK") == "1" and (vid := promo.youtube_id(m.path)):
            sb = self._cache(asset, "sponsorblock", lambda: promo.sponsorblock(vid))
        blocks, said = promo.analyze(self.transcript(asset).words, sb)
        return (blocks, said) if with_mentions else blocks

    def hook_teaser(self, start: float, end: float, text: str = "", sfx: bool = True) -> str:
        """Cel mai tare moment [start, end) din montaj e pus și la ÎNCEPUT, ca teaser (2-5 s), apoi flash și
        clipul de la capăt. Textul opțional apare peste teaser („Stai să vezi ce urmează”)."""
        from .captions import build_captions
        from .timeline import TextOverlay, Transition

        tl0 = self.tl
        if not 1.0 <= end - start <= 6.0:
            raise ValueError("teaser-ul: între 1 și 6 secunde")
        if start < 0 or end > tl0.duration + 1e-3:
            raise ValueError(f"interval în afara montajului (0-{tl0.duration:.2f}s)")
        if len(text) > 80:
            raise ValueError("textul: maxim 80 de caractere")
        pieces = []
        for c, s in zip(tl0.clips, tl0.starts()):
            a, b = max(start, s), min(end, s + c.body)
            if b - a < 0.1:
                continue
            p = c.model_copy(deep=True)
            p.src_in, p.src_out = c.src_at(a - s), c.src_at(b - s)
            p.freeze, p.transition, p.anim = 0.0, None, None
            pieces.append(p)
        if not pieces:
            raise ValueError("nimic de pus în teaser în intervalul dat")
        rebuild = None
        if tl0.captions and all(c.word_ids for c in tl0.captions):
            srcs = {w.split(":")[0] for c in tl0.captions for w in c.word_ids}
            rebuild = srcs.pop() if len(srcs) == 1 else None
        with self.edit() as tl:
            used = {c.id for c in tl.clips}
            for p in pieces:
                p.id = _new_id("t", used)
                used.add(p.id)
            first = tl.clips[0]
            first.transition = Transition(type="fadewhite", duration=0.25)
            tl.clips = [*pieces, *tl.clips]
            shift = tl.starts()[len(pieces)]      # cu cât a avansat montajul vechi (teaser minus flash)
            for x in [*tl.texts, *tl.graphics]:
                x.start, x.end = round(x.start + shift, 3), round(x.end + shift, 3)
            for b in tl.broll:
                b.start = round(b.start + shift, 3)
            for x in tl.sfx:
                x.at = round(x.at + shift, 3)
            for ch in tl.chapters[1:]:
                ch.start = round(ch.start + shift, 3)
            if rebuild:
                build_captions(tl, rebuild, self.transcript(rebuild), style=tl.caption_style)
            else:
                for c in tl.captions:
                    c.start, c.end = round(c.start + shift, 3), round(c.end + shift, 3)
            if text:
                tl.texts.insert(0, TextOverlay(start=0.0, end=round(shift, 3), text=text, position="top"))
            if sfx:
                tl.sfx.append(Sfx(id=_new_id("xh", {x.id for x in tl.sfx}), kind="whoosh",
                                  at=round(max(shift - 0.35, 0), 3), volume_db=-10.0))
        return f"teaser de {shift:.1f}s la început ({len(pieces)} bucăți), apoi flash\n{self.tl.view()}"

    # ------------------------------------------------------------------ înregistrări de ecran
    def screen_zoom(self, clip_ids: str = "all", max_zoom: float = 1.8, min_hold: float = 1.5) -> str:
        """Zoom automat pe zona unde se întâmplă ceva (cursor, click, tastare), ca în Screen Studio; revine la
        ecranul întreg la scroll, pagină nouă sau pauză. Pentru tutoriale și demo-uri de aplicații."""
        from .screen import activity, plan_zoom
        from .timeline import ZoomAnim

        if not 1.2 <= max_zoom <= 2.5:
            raise ValueError("max_zoom între 1.2 și 2.5")
        ids = self._clip_ids(clip_ids)
        tl0 = self.tl
        plans = {}
        for c in tl0.clips:
            if c.id in ids and not (c.split or c.angle) and c.asset not in plans:
                m = self._asset(c.asset)
                if not m.has_video:
                    continue
                act = self._cache(c.asset, "screen_activity", lambda m=m: activity(m.path, m.width, m.height))
                plans[c.asset] = plan_zoom(act, m.duration, max_zoom, min_hold)
        if not plans:
            raise ValueError("niciun clip potrivit (fără split-screen / alt unghi)")
        n_zoom = 0
        with self.edit() as tl:
            used = {c.id for c in tl.clips}
            out = []
            for c in tl.clips:
                plan = plans.get(c.asset) if c.id in ids and not (c.split or c.angle) else None
                segs = [(max(a, c.src_in), min(b, c.src_out), z, x, y) for a, b, z, x, y in plan or []
                        if min(b, c.src_out) - max(a, c.src_in) > 0.1]
                if not segs or all(s[2] == 1.0 for s in segs):
                    out.append(c)
                    continue
                prev, first = None, True
                for k, (a, b, z, x, y) in enumerate(segs):
                    parts = []
                    if prev and (prev[0], prev[1], prev[2]) != (z, x, y):   # tranziție lină din starea anterioară
                        t_end = min(a + 0.5, a + (b - a) / 2)
                        parts.append((a, t_end, ZoomAnim(zoom_from=prev[0], zoom_to=z, ease="inout",
                                                          cx_from=prev[1], cy_from=prev[2], cx_to=x, cy_to=y)))
                        a = t_end
                    if b - a > 0.08:
                        hold = None if z == 1.0 else ZoomAnim(zoom_from=z, zoom_to=z, cx_from=x, cy_from=y,
                                                               cx_to=x, cy_to=y)
                        parts.append((a, b, hold))
                    for pa, pb, anim in parts:
                        p = c.model_copy(deep=True)
                        if not first:  # prima bucată păstrează id-ul clipului
                            p.id = _new_id(f"{c.id}z", used)
                            used.add(p.id)
                        first = False
                        p.src_in, p.src_out, p.anim = round(pa, 3), round(pb, 3), anim
                        p.transition = c.transition if pa == c.src_in else None
                        p.freeze = c.freeze if pb >= c.src_out - 1e-6 else 0.0
                        out.append(p)
                    if z > 1:
                        n_zoom += 1
                    prev = (z, x, y)
            tl.clips = out
        return f"zoom automat: {n_zoom} zone urmărite (max x{max_zoom:g})\n{self.tl.view()}"

    # ------------------------------------------------------------------ audiogram
    def audiogram(self, audio: str, image: str = "", color: str = "#101820", style: str = "wave",
                  fmt: str = "1:1", wave_color: str = "#FFFFFF", start: float = 0.0, end: float = 0.0,
                  position: str = "bottom") -> str:
        """Podcast / înregistrare audio → video: fundal (poză sau culoare), unda animată, apoi subtitrări
        (captions_add pe asset-ul audio întors) și titlu. start/end: doar un fragment (timp din audio)."""
        from .captions import norm_hex
        from .render import cut_audio, still_video
        from .timeline import Narration, Visualizer
        from .transcribe import Transcript, Word

        if style not in ("bars", "wave", "line"):
            raise ValueError("style: bars, wave sau line")
        if position not in ("top", "center", "bottom"):
            raise ValueError("position: top, center sau bottom")
        m = self._asset(audio)
        if not m.has_audio:
            raise ValueError(f"{audio} nu are sunet")
        if end > 0:
            if not 0 <= start < end <= m.duration + 0.05 or end - start < 2:
                raise ValueError(f"fragment invalid: 0 <= start < end <= {m.duration:.1f}s, minim 2 s")
            frag = self.dir / "uploads" / f"{audio}_{start:.2f}-{end:.2f}.wav"
            frag.parent.mkdir(parents=True, exist_ok=True)
            if not frag.exists():
                cut_audio(m.path, start, end, str(frag))
            sub = next((k for k, x in self.s.meta.items() if x.get("fragment") == f"{audio}:{start:.2f}-{end:.2f}"),
                       None)
            if sub is None:
                sub = _new_id(f"{audio}f", set(self.s.assets))
                self.add_asset(str(frag), sub)
                self.s.meta[sub] = {"source": "fragment", "fragment": f"{audio}:{start:.2f}-{end:.2f}"}
                if (self.dir / "cache" / f"{audio}.transcript.json").exists():  # fără a doua transcriere
                    ws = [w for w in self.transcript(audio).words if w.start >= start - 0.05 and w.end <= end + 0.05]
                    self.set_transcript(sub, Transcript(words=[
                        Word(i=k, start=round(max(w.start - start, 0), 3), end=round(w.end - start, 3), text=w.text,
                             spk=w.spk) for k, w in enumerate(ws)]))
                self.save()
            audio, m = sub, self._asset(sub)
        if m.duration > 3 * 3600:
            raise ValueError("maxim 3 ore de audio")
        img = None
        if image:
            im = self._asset(image)
            if not im.has_video:
                raise ValueError(f"{image} nu e o imagine")
            img = im.path
        color, wave_color = norm_hex(color), norm_hex(wave_color)
        self.set_format(fmt)
        tl = self.tl
        bg = self.dir / "uploads" / f"audiogram_{audio}_{image or color.lstrip('#')}_{tl.width}x{tl.height}.mp4"
        bg.parent.mkdir(parents=True, exist_ok=True)
        if not bg.exists():
            still_video(str(bg), m.duration + 0.1, tl.width, tl.height, image=img, color=color, fps=tl.fps)
        bid = _new_id("bg", set(self.s.assets))
        self.add_asset(str(bg), bid)
        with self.edit() as tl:
            tl.clips = []
            tl.add_clip(bid, 0.0, m.duration)
            tl.clips[0].volume_db = -100.0
            tl.narration = Narration(asset=audio, start=0.0, volume_db=0.0)
            tl.visualizer = Visualizer(style=style, color=wave_color, position=position)
        return (f"audiogram {fmt}: sunetul {audio}, {m.duration:.1f}s, fundal {image or color}, undă {style}. Urmează: "
                f"captions_add(asset='{audio}'), un titlu (graphic_add title_card) și render.\n{self.tl.view()}")

    # ------------------------------------------------------------------ rețete de stil
    RECIPES = {
        "hormozi": "subtitrări mari, cuvinte-cheie galbene cu pop, punch-in pe ideile tari, efecte sonore",
        "mrbeast": "un cuvânt pe ecran cu pop, cuvinte-cheie mari, punch-in-uri dese, culori vii, efecte sonore",
        "tiktok": "text pe casetă (stilul nativ TikTok), fără efecte în plus",
        "podcast": "subtitrări clasice jos, culoare per vorbitor dacă există diarizare, fără efecte sonore",
        "cinematic": "subtitrări discrete, grade cinematic (teal & orange), fără efecte sonore",
        "editorial": "paletă desaturată + un singur accent, tipografie calmă, ritm lent, tranziții dissolve, "
                     "fără shake/glitch/muzică de hype",
    }

    def style_recipe(self, name: str, asset: str = "") -> str:
        """Un look complet dintr-un singur apel, peste montajul existent (tăieturile rămân): subtitrări, cuvinte-cheie,
        punch-in, culoare, efecte sonore. Rețete: hormozi, mrbeast, tiktok, podcast, cinematic, editorial."""
        if name not in self.RECIPES:
            raise ValueError(f"rețetă necunoscută; disponibile: {', '.join(self.RECIPES)}")
        tl = self.tl
        if not tl.clips:
            raise ValueError("timeline-ul e gol: fă întâi tăieturile")
        src = asset or (tl.narration.asset if tl.narration else tl.clips[0].asset)
        done = []
        style = {"hormozi": "bold_center", "mrbeast": "word_pop", "tiktok": "boxed", "podcast": "classic_bottom",
                 "cinematic": "classic_bottom", "editorial": "classic_bottom"}[name]
        speakers = name == "podcast" and any(w.spk for w in self.transcript(src).words)
        self.captions(src, style, speaker_colors=speakers)
        done.append(f"subtitrări {style}" + (" cu culoare per vorbitor" if speakers else ""))
        if name in ("hormozi", "mrbeast"):
            self.captions_emphasis("auto", scale=1.4 if name == "mrbeast" else 1.25, mode="set")
            keys = [k.split(":")[1] for k in self.tl.emphasis if k.startswith(f"{src}:")]
            top = keys[:: 2 if name == "hormozi" else 1][:6]
            if top and not tl.narration:  # punch-in doar pe imaginea vorbitorului, nu pe voice-over
                self.zoom_on_words(",".join(top), asset=src, zoom=1.18 if name == "hormozi" else 1.25, hold=1.0)
                done.append(f"punch-in pe {len(top)} cuvinte-cheie")
            done.append(f"{len(self.tl.emphasis)} cuvinte-cheie evidențiate")
        if name == "mrbeast":
            self.color_grade("all", preset="luminos")
            done.append("culori vii")
        if name == "cinematic":
            self.color_grade("all", preset="cinematic")
            done.append("grade cinematic")
        if name == "editorial":  # cald-rece, desaturat, tranziții blânde, fără zgomot vizual
            from .timeline import Transition
            self.color_grade("all", preset="editorial")
            done.append("paletă desaturată (editorial)")
            with self.edit() as t:
                for c in t.clips[1:]:
                    c.transition = Transition(type="dissolve", duration=0.5)
                for c in t.clips:
                    c.fx = [f for f in c.fx if f not in ("shake", "glitch")]
            done.append("tranziții dissolve, fără shake/glitch")
        if name in ("hormozi", "mrbeast"):
            self.sfx_auto()
            done.append(f"{len(self.tl.sfx)} efecte sonore")
        elif any(x.id.startswith("xa") for x in self.tl.sfx):
            self.sfx_remove(",".join(x.id for x in self.tl.sfx if x.id.startswith("xa")))
        return f"rețeta „{name}”: " + ", ".join(done) + f"\n{self.tl.view()}"

    # ------------------------------------------------------------------ voice-over și faceless
    def voiceover(self, script: str, lang: str = "ro", speed: float = 1.0, start: float = 0.0) -> str:
        """Textul devine voce (Piper, local) pe pista A3, cu transcript exact (subtitrări perfect sincronizate).
        Pentru clipuri fără persoană pe ecran: apoi visuals_fill cu pozele / clipurile, captions_add pe voice-over."""
        import hashlib

        from .timeline import Narration
        from .transcribe import Transcript, Word
        from .tts import synth

        script = " ".join(script.split())
        if not 3 <= len(script) <= 5000:
            raise ValueError("scriptul: între 3 și 5000 de caractere")
        key = hashlib.sha1(f"{lang}|{speed}|{script}".encode()).hexdigest()[:10]
        out = self.dir / "uploads" / f"voiceover_{key}.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        words = synth(script, lang, str(out), speed) if not out.exists() else None
        aid = next((k for k, m in self.s.meta.items() if m.get("source") == "voiceover" and m.get("key") == key), None)
        if aid is None:
            n = 0
            while f"vo{n}" in self.s.assets:
                n += 1
            aid = f"vo{n}"
            self.add_asset(str(out), aid)
            if words is None:  # fișierul exista, dar asset-ul nu: timpii se refac din sinteză
                out.unlink()
                words = synth(script, lang, str(out), speed)
            self.set_transcript(aid, Transcript(words=[Word(i=i, start=a, end=b, text=t)
                                                       for i, (a, b, t) in enumerate(words)]))
            self.s.meta[aid] = {"source": "voiceover", "key": key, "lang": lang, "text": script[:300]}
            self.save()
        with self.edit() as tl:
            tl.narration = Narration(asset=aid, start=round(max(start, 0.0), 3))
        dur = self._asset(aid).duration
        return (f"{aid}: voice-over {dur:.1f}s ({lang}) pe A3 de la {start:.2f}s. Imaginea (V1) trebuie să țină "
                f"până la {start + dur:.1f}s: visuals_fill. Subtitrări: captions_add(asset='{aid}').")

    def narration_set(self, asset: str, start: float = 0.0, volume_db: float = 0.0) -> str:
        """O înregistrare urcată (vocea clientului, un podcast audio) devine narațiunea de pe A3. asset='' o scoate."""
        from .timeline import Narration

        if not asset:
            with self.edit() as tl:
                tl.narration = None
            return "narațiunea scoasă"
        if not self._asset(asset).has_audio:
            raise ValueError(f"{asset} nu are sunet")
        with self.edit() as tl:
            tl.narration = Narration(asset=asset, start=round(max(start, 0.0), 3), volume_db=volume_db)
        return (f"{asset} e narațiunea (A3) de la {start:.2f}s, {self._asset(asset).duration:.1f}s. Subtitrări: "
                f"captions_add(asset='{asset}') (transcrierea se face la primul apel).")

    def visuals_fill(self, assets: str, per: float = 3.0, until: float = 0.0, kenburns: bool = True,
                     at_words: str = "") -> str:
        """Umple pista V1 cu imaginile date (poze / clipuri), câte `per` secunde fiecare, pe rând, până la `until`
        (implicit: finalul voice-over-ului). Sunetul lor e oprit (vorbește narațiunea); pozele primesc Ken Burns."""
        from .timeline import ZoomAnim

        ids = _ids(assets)
        if not ids:
            raise ValueError("dă cel puțin un asset cu imagine, ex. assets='a1,a2,a3'")
        for aid in ids:
            if not self._asset(aid).has_video:
                raise ValueError(f"{aid} nu are imagine")
        if not 1.0 <= per <= 15:
            raise ValueError("per între 1 și 15 secunde")
        tl = self.tl
        if until <= 0:
            if not tl.narration:
                raise ValueError("dă until (secunde) sau pune întâi un voice-over")
            until = tl.narration.start + self._asset(tl.narration.asset).duration + 0.3
        # at_words: fiecare asset începe pe cuvântul lui din voice-over (imaginea urmează ce se spune)
        plan: list[tuple[float, str]] = []
        if at_words:
            if not tl.narration:
                raise ValueError("at_words cere un voice-over (voiceover / narration_set)")
            marks = [w for w in _ids(at_words)]
            if len(marks) != len(ids):
                raise ValueError(f"at_words are {len(marks)} cuvinte, assets are {len(ids)}: câte unul pentru fiecare")
            times = {w.i: w.start for w in self.transcript(tl.narration.asset).words}
            for aid, mark in zip(ids, marks):
                m = re.fullmatch(r"w?(\d+)", mark)
                if not m or int(m[1]) not in times:
                    raise ValueError(f"cuvânt inexistent în voice-over: {mark}")
                plan.append((0.0 if not plan else tl.narration.start + times[int(m[1])], aid))
            if any(b[0] <= a[0] for a, b in zip(plan, plan[1:])):
                raise ValueError("at_words trebuie să fie în ordinea din voice-over")
        pos = {aid: 0.0 for aid in ids}
        with self.edit() as tl:
            tl.clips = []
            t, k = 0.0, 0
            while t < until - 0.05:
                if plan:  # asset-ul curent după timp; în interiorul unui segment lung, cadre de ~per secunde
                    aid = [a for s, a in plan if s <= t + 1e-3][-1]
                    nxt = next((s for s, _ in plan if s > t + 1e-3), until)
                    seg_end = min(nxt, until)
                    left = seg_end - t
                    d = left if left < per * 1.5 else per
                    m = self._asset(aid)
                    if pos[aid] + d > m.duration:
                        pos[aid] = 0.0
                    d = min(d, m.duration)
                    c = tl.add_clip(aid, pos[aid], pos[aid] + d)
                    c.volume_db = -100.0
                    if kenburns and (self.s.meta.get(aid) or {}).get("source") == "image":
                        c.anim = ZoomAnim(zoom_from=1.0, zoom_to=1.12) if k % 2 == 0 else \
                            ZoomAnim(zoom_from=1.12, zoom_to=1.0)
                    pos[aid] += d
                    t += d
                    k += 1
                    continue
                aid = ids[k % len(ids)]
                m = self._asset(aid)
                d = min(per, until - t)
                if pos[aid] + d > m.duration:  # clipul s-a terminat: o luăm de la capăt
                    pos[aid] = 0.0
                d = min(d, m.duration)
                c = tl.add_clip(aid, pos[aid], pos[aid] + d)
                c.volume_db = -100.0
                if kenburns and (self.s.meta.get(aid) or {}).get("source") == "image":
                    c.anim = ZoomAnim(zoom_from=1.0, zoom_to=1.12) if k % 2 == 0 else ZoomAnim(zoom_from=1.12, zoom_to=1.0)
                pos[aid] += d
                t += d
                k += 1
        return f"V1: {len(self.tl.clips)} cadre din {', '.join(ids)}, {self.tl.duration:.1f}s\n{self.tl.view()}"

    # ------------------------------------------------------------------ brand kit pe cont
    def _kits_dir(self) -> Path:
        """Kit-urile aparțin proprietarului proiectului (u12-nume -> u12): un client nu vede kit-urile altuia."""
        from .project import home

        m = re.match(r"^(u\d+)-", self.s.name)
        return home() / ".brand" / (m[1] if m else "default")

    def brand_kit_list(self) -> list[dict]:
        root = self._kits_dir()
        out = []
        for f in sorted(root.glob("*/kit.json")) if root.exists() else []:
            data = json.loads(f.read_text())
            out.append({"name": f.parent.name, "summary": data.get("summary", "")})
        return out

    def brand_kit_save(self, name: str = "implicit") -> str:
        """Salvează brandul proiectului (logo, culori, font, intro/outro) ca kit refolosibil în alte proiecte.
        Kit-ul „implicit” se aplică singur pe proiectele noi."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name):
            raise ValueError("numele kit-ului: litere, cifre, _ și - (maxim 40)")
        tl, b = self.tl, self.tl.brand
        if not b.is_set():
            raise ValueError("proiectul nu are brand de salvat (brand_logo / brand_captions / brand_intro_outro)")
        d = self._kits_dir() / name
        tmp = d.with_name(f".{name}.tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)

        def keep(path: str | None) -> str | None:
            if not path:
                return None
            shutil.copy2(path, tmp / Path(path).name)
            return Path(path).name

        data = {"primary": b.primary, "highlight": b.highlight, "outline": b.outline,
                "font_file": keep(b.font_file), "caption_font": tl.caption_font if b.font_file else None,
                "logo": ({**b.logo.model_dump(exclude={"path"}), "file": keep(b.logo.path)} if b.logo else None),
                "intro": keep(self._asset(b.intro).path) if b.intro else None,
                "outro": keep(self._asset(b.outro).path) if b.outro else None,
                "summary": tl.brand_view().removeprefix("brand: ")}
        (tmp / "kit.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
        shutil.rmtree(d, ignore_errors=True)
        tmp.replace(d)
        return f"kit „{name}” salvat: {data['summary']}"

    def brand_kit_apply(self, name: str = "implicit") -> str:
        """Aplică un kit salvat: copiază fișierele în proiect și setează brandul (înlocuiește brandul curent)."""
        from .timeline import Brand, Logo

        d = self._kits_dir() / name
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name) or not (d / "kit.json").exists():
            have = ", ".join(k["name"] for k in self.brand_kit_list()) or "niciunul"
            raise ValueError(f"kit inexistent: {name} (salvate: {have})")
        data = json.loads((d / "kit.json").read_text())
        brand = Brand(primary=data.get("primary"), highlight=data.get("highlight"), outline=data.get("outline"))
        if data.get("logo"):
            lg = data["logo"]
            dst = self._import_brand_file(str(d / lg["file"]), "", "logo", Path(lg["file"]).suffix.lower())
            brand.logo = Logo(path=str(dst), **{k: v for k, v in lg.items() if k != "file"})
        font = None
        if data.get("font_file"):
            f = d / data["font_file"]
            brand.font_file = str(self._import_brand_file(str(f), "fonts", f.stem[:40], f.suffix.lower()))
            font = data.get("caption_font")
        for key in ("intro", "outro"):
            if data.get(key):
                aid = f"{key}_{name}"[:30]
                if aid not in self.s.assets:
                    dst = self._import_brand_file(str(d / data[key]), "clips", key, Path(data[key]).suffix.lower())
                    self.add_asset(str(dst), aid)
                self.s.roles[aid] = "brand"
                setattr(brand, key, aid)
                setattr(brand, f"{key}_dur", round(self._asset(aid).duration, 3))
        self.save()
        with self.edit() as tl:
            tl.brand = brand
            if font:
                tl.caption_font = font
        return f"kit „{name}” aplicat\n{self.tl.brand_view()}"

    # ------------------------------------------------------------------ profilul clientului
    PROFILE_KEYS = ("tone", "cta", "hashtags", "music_mood", "notes", "language", "platforms")

    def client_profile(self, action: str = "show", name: str = "", **fields) -> dict | str:
        """Tot ce ține de un client, într-un singur loc: brand-ul (kit-ul cu același nume), stilul de motion, paleta,
        subtitrările și intențiile (ton, CTA, hashtaguri, starea muzicii, note). save = din proiectul curent + câmpuri;
        apply = pune totul pe proiect și întoarce intențiile pentru agent; show / list."""
        root = self._kits_dir()
        if action == "list":
            return [p.parent.name for p in sorted(root.glob("*/profile.json"))] if root.exists() else []
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name or ""):
            raise ValueError("numele profilului: litere, cifre, _ și - (de obicei id-ul clientului)")
        f = root / name / "profile.json"
        if action == "show":
            if not f.exists():
                raise ValueError(f"nu există profilul {name}")
            return json.loads(f.read_text())
        tl = self.tl
        if action == "save":
            prev = json.loads(f.read_text()) if f.exists() else {}
            look = {"motion_style": tl.motion_style, "motion_palette": tl.motion_palette,
                    "caption_style": tl.caption_style, "caption_engine": tl.caption_engine,
                    "caption_look": tl.caption_look, "caption_y": tl.caption_y,
                    "emphasis_color": tl.emphasis_color, "format": f"{tl.width}x{tl.height}"}
            intent = {**prev.get("intent", {}), **{k: v for k, v in fields.items() if k in self.PROFILE_KEYS and v}}
            if tl.brand.is_set():
                self.brand_kit_save(name)
            f.parent.mkdir(parents=True, exist_ok=True)
            data = {"name": name, "look": look, "intent": intent, "brand_kit": tl.brand.is_set() or prev.get("brand_kit", False)}
            f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
            return data
        if action == "apply":
            if not f.exists():
                raise ValueError(f"nu există profilul {name} (salvează-l cu action='save')")
            data = json.loads(f.read_text())
            if data.get("brand_kit") and (root / name / "kit.json").exists():
                self.brand_kit_apply(name)
            lk = data.get("look", {})
            with self.edit() as tl:
                for k in ("motion_style", "motion_palette", "caption_style", "caption_engine", "caption_look",
                          "caption_y", "emphasis_color"):
                    if k in lk:
                        setattr(tl, k, lk[k])
            return data
        raise ValueError("action: list, show, save sau apply")

    # ------------------------------------------------------------------ capitole
    def chapters_set(self, chapters: str, title_cards: bool = False) -> str:
        """Capitole: 'secunde=Titlu|secunde=Titlu' (timp de montaj). Reguli YouTube: primul la 0, minim 3,
        fiecare de cel puțin 10 s. title_cards=True pune și un title_card de 2 s la începutul fiecăruia (fără primul)."""
        items = []
        for part in [x for x in chapters.split("|") if x.strip()]:
            if "=" not in part:
                raise ValueError(f"capitol invalid {part!r}: format 'secunde=Titlu'")
            t, title = part.split("=", 1)
            title = " ".join(title.split())[:60]
            if not title:
                raise ValueError("capitol fără titlu")
            items.append(Chapter(start=round(float(t), 2), title=title))
        items.sort(key=lambda c: c.start)
        dur = self.tl.duration
        if items:
            if len(items) < 3:
                raise ValueError("YouTube cere minim 3 capitole")
            if items[0].start != 0:
                raise ValueError("primul capitol trebuie să înceapă la 0")
            bounds = [c.start for c in items] + [dur]
            short = [c.title for c, a, b in zip(items, bounds, bounds[1:]) if b - a < 10]
            if short:
                raise ValueError(f"capitole sub 10 s (YouTube le ignoră): {', '.join(short)}")
        with self.edit() as tl:
            tl.chapters = items
            tl.graphics = [g for g in tl.graphics if not g.id.startswith("gch")]
            if title_cards:
                for k, c in enumerate(items[1:], 1):
                    tl.graphics.append(Graphic(id=f"gch{k}", kind="title_card", start=c.start,
                                               end=min(c.start + 2.0, dur), text=c.title))
        return self.chapters_text() or "capitole șterse"

    def chapters_text(self) -> str:
        """Textul pentru descrierea YouTube (include decalajul intro-ului)."""
        off = self.tl.brand.intro_dur if self.tl.brand.intro else 0.0

        def stamp(t: float) -> str:
            t = int(t + 1e-6)
            return f"{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"

        # primul rămâne 0:00 (YouTube îl cere), intro-ul intră în el; restul se decalează cu intro-ul
        return "\n".join(f"{stamp(0 if k == 0 else c.start + off)} {c.title}" for k, c in enumerate(self.tl.chapters))

    # ------------------------------------------------------------------ cuvinte-cheie
    _STOP = set("""acest această aceste acestea pentru despre dintre fiindcă deoarece atunci foarte trebuie
        putem puteți poate lucru lucruri oameni because really actually something everything anything
        there their would could should about which through""".split())

    def _pick_keywords(self, tl: Timeline, share: float = 0.5) -> list[str]:
        """Cuvinte-cheie automat: cel mai bun cuvânt din fiecare subtitrare (cifre, apoi cuvinte lungi, fără
        cuvinte de legătură), păstrând doar `share` din subtitrări, pe cele cu scorul cel mai mare."""
        cands: list[tuple[float, int, str]] = []
        for k, c in enumerate(tl.captions):
            best, score = None, 0.0
            for j, (w, wid) in enumerate(zip(c.text.split(" "), c.word_ids or [])):
                bare = re.sub(r"[^\w%$€]", "", w.lower())
                if not bare or bare in self._STOP:
                    continue
                sc = 3.0 if re.search(r"\d", bare) else (1 + len(bare) / 10 if len(bare) >= 7 else 0)
                # nume proprii (majusculă în mijlocul frazei): rar poartă ideea, deci doar dacă nu e altceva
                if j and w[:1].isupper() and not w.isupper() and not re.search(r"\d", bare):
                    sc *= 0.3
                if sc > score:
                    best, score = wid, sc
            if best:
                cands.append((score, k, best))
        keep = max(1, round(len(tl.captions) * share)) if cands else 0
        chosen = sorted(sorted(cands, reverse=True)[:keep], key=lambda x: x[1])
        return [wid for _, _, wid in chosen]

    def captions_emphasis(self, words: str = "auto", asset: str = "", color: str = "", scale: float = 1.25,
                          mode: str = "add") -> str:
        """Evidențiază cuvinte-cheie în subtitrări (altă culoare, mai mari, pop când sunt rostite).
        words: id-uri din transcript ('w12,w30-w31') cu `asset`, sau 'auto' (cifre și cuvinte importante)."""
        from .captions import norm_hex

        tl = self.tl
        if not tl.captions:
            raise ValueError("nu există subtitrări: rulează întâi captions_add")
        if mode not in ("add", "set", "clear"):
            raise ValueError("mode: add, set sau clear")
        if not 1.0 <= scale <= 1.8:
            raise ValueError("scale între 1.0 și 1.8")
        if mode == "clear":
            keys: list[str] = []
        elif words.strip() == "auto":
            keys = self._pick_keywords(tl)
        else:
            aid = asset or tl.clips[0].asset
            keys = [f"{aid}:w{i}" for a, b in self._spans(words) for i in range(a, b + 1)]
            known = {w for c in tl.captions for w in (c.word_ids or [])}
            absent = [k for k in keys if k not in known]
            if absent:
                raise ValueError(f"cuvinte care nu apar în subtitrări (tăiate sau alt asset): {', '.join(absent[:8])}")
        with self.edit() as tl:
            tl.emphasis = keys if mode in ("set", "clear") else list(dict.fromkeys(tl.emphasis + keys))
            if color:
                tl.emphasis_color = None if color.lower() == "none" else norm_hex(color)
            tl.emphasis_scale = scale
        lookup = {w: t for c in tl.captions for w, t in zip(c.word_ids or [], c.text.split(" "))}
        shown = ", ".join(f"{k.split(':')[1]}={lookup.get(k, '?')}" for k in self.tl.emphasis[:20])
        return f"{len(self.tl.emphasis)} cuvinte evidențiate: {shown or '-'}"

    def zoom_on_words(self, words: str, asset: str = "", zoom: float = 1.2, hold: float = 1.2) -> str:
        """Punch-in (tăietură în zoom) pe cuvintele date, ținut `hold` secunde: accentul unui editor pe ideea-cheie."""
        if not 1.05 <= zoom <= 1.6:
            raise ValueError("zoom între 1.05 și 1.6")
        if not 0.4 <= hold <= 4:
            raise ValueError("hold între 0.4 și 4 secunde")
        tl = self.tl
        if not tl.clips:
            raise ValueError("timeline-ul e gol")
        aid = asset or tl.clips[0].asset
        tr = self.transcript(aid)
        at = {w.i: w.start for w in tr.words}
        times = []
        for a, _ in self._spans(words):
            if a not in at:
                raise ValueError(f"w{a} nu există în transcriptul lui {aid}")
            found = tl.source_to_timeline(aid, at[a])
            if not found:
                raise ValueError(f"w{a} a fost tăiat din montaj")
            times.append(found[0])
        with self.edit() as tl:
            for t in sorted(times):
                end = min(t + hold, tl.duration)
                for c in _in_range(tl, max(t - 0.03, 0), end):
                    c.crop.zoom = round(min(c.crop.zoom * zoom, 2.0), 3)
        return f"punch-in x{zoom:g} la {', '.join(f'{t:.2f}s' for t in sorted(times))}\n{self.tl.view()}"

    # ------------------------------------------------------------------ multicam
    def multicam_sync(self, angles: str, reference: str = "") -> str:
        """Sincronizează camerele după sunet. `angles`: asset-urile (ex. 'a0,a1,a2'); referința = primul."""
        from .multicam import find_offset

        ids = _ids(angles)
        ref = reference or ids[0]
        if ref not in ids:
            ids.insert(0, ref)
        if len(ids) < 2:
            raise ValueError("dă cel puțin două camere, ex. angles='a0,a1'")
        for aid in ids:
            m = self._asset(aid)
            if not (m.has_video and m.has_audio):
                raise ValueError(f"{aid} trebuie să aibă video și sunet (sincronizarea se face după sunet)")
        base = self.tl.sync.get(ref, 0.0)
        res, weak = {ref: base}, []
        lines = [f"{ref}: referință"]
        for aid in ids:
            if aid == ref:
                continue
            off, conf = find_offset(self._asset(ref).path, self._asset(aid).path)
            res[aid] = round(base + off, 4)
            lines.append(f"{aid}: {off:+.3f}s față de {ref} (încredere {conf:.2f})")
            if conf < 0.2:
                weak.append(aid)
        if weak:
            raise ValueError("sincronizare nesigură pentru " + ", ".join(weak) + ": sunetul nu seamănă destul "
                             "(camere fără microfon? alt moment?).\n" + "\n".join(lines))
        with self.edit() as tl:
            tl.sync.update(res)
        return "sincronizat:\n" + "\n".join(lines)

    def _check_angle(self, tl: Timeline, c: Clip, angle: str) -> None:
        if angle == c.asset:
            return
        m = self._asset(angle)
        if not m.has_video:
            raise ValueError(f"{angle} nu are video")
        a = tl.angle_time(c, angle, c.src_in)
        b = tl.angle_time(c, angle, c.src_out)
        if a < -0.05 or b > m.duration + 0.05:
            raise ValueError(f"{angle} nu acoperă momentul {c.id} ({a:.2f}-{b:.2f}s din {m.duration:.2f}s)")

    def _covered(self, tl: Timeline, angle: str) -> list[tuple[float, float]]:
        """Intervalele de montaj în care camera `angle` are imagine (a pornit mai târziu / s-a oprit mai devreme)."""
        dur = self._asset(angle).duration
        out = []
        for c, s in zip(tl.clips, tl.starts()):
            if c.asset not in tl.sync or angle not in tl.sync:
                continue
            shift = tl.angle_time(c, angle, 0.0)
            lo, hi = max(c.src_in, -shift + 0.02), min(c.src_out, dur - shift - 0.02)
            if hi > lo:
                out.append((c.tl_at(s, lo), c.tl_at(s, hi)))
        return out

    def _fit_coverage(self, tl: Timeline, ranges, fallback: str | None):
        """Taie din fiecare cadru partea pe care camera lui nu o acoperă; acolo pune `fallback` (wide) sau
        camera de referință (None). Bucățile sub 0.3 s rămân pe cadrul vecin."""
        out: list[tuple[float, float, str | None]] = []
        cover = {}
        for a, b, angle in ranges:
            if angle not in cover:
                cover[angle] = self._covered(tl, angle)
            t = a
            for lo, hi in sorted(cover[angle]):
                lo, hi = max(lo, a), min(hi, b)
                if hi - lo < 0.3:
                    continue
                if lo - t > 1e-3:
                    out.append((t, lo, fallback))
                out.append((lo, hi, angle))
                t = hi
            if b - t > 1e-3:
                out.append((t, b, fallback))
        merged: list[tuple[float, float, str | None]] = []
        for a, b, x in out:
            if merged and (merged[-1][2] == x or b - a < 0.3):
                merged[-1] = (merged[-1][0], b, merged[-1][2])
            else:
                merged.append((a, b, x))
        return merged

    def multicam_angle(self, start: float, end: float, angle: str) -> str:
        """Pe intervalul [start, end) din montaj se vede camera `angle` (sunetul rămâne cel principal)."""
        with self.edit() as tl:
            for c in _in_range(tl, start, end):
                self._check_angle(tl, c, angle)
                c.angle = None if angle == c.asset else angle
                c.split = None
        return self.tl.view()

    def _speaker_segments(self, tl: Timeline) -> list[tuple[float, float, str]]:
        segs: list[list] = []
        for c, s in zip(tl.clips, tl.starts()):
            f = self.dir / "cache" / f"{c.asset}.transcript.json"
            if not f.exists():
                continue
            words = [w for w in self.transcript(c.asset).words
                     if w.spk and w.end > c.src_in and w.start < c.src_out]
            for w in words:
                a = max(c.tl_at(s, max(w.start, c.src_in)), s)
                b = min(c.tl_at(s, min(w.end, c.src_out)), s + c.body)
                if segs and segs[-1][2] == w.spk and a - segs[-1][1] < 0.8:
                    segs[-1][1] = b
                else:
                    segs.append([a, b, w.spk])
        return [(a, b, spk) for a, b, spk in segs if b > a]

    def _mic_segments(self, tl: Timeline, cams: list[str], rate: int = 20) -> list[tuple[float, float, str]]:
        """Nivelul microfonului fiecărei camere, pe timpul montajului -> cine vorbește (vezi multicam.mic_segments)."""
        import numpy as np

        from .beats import load_mono
        from .multicam import level_db, mic_segments

        sr = 8000
        raw = {}
        for a in cams:
            m = self._asset(a)
            if not m.has_audio:
                raise ValueError(f"{a} nu are sunet: mode='mics' cere microfonul camerei")
            raw[a] = level_db(load_mono(m.path, sr=sr), sr, rate)
        n = int(tl.duration * rate)
        levels = {a: np.full(n, -100.0) for a in cams}
        starts = tl.starts()
        for k in range(n):
            t = (k + 0.5) / rate
            for c, s in zip(tl.clips, starts):
                if s <= t < s + c.body:
                    src = c.src_at(t - s)
                    for a in cams:
                        if c.asset in tl.sync and a in tl.sync:
                            i = int(tl.angle_time(c, a, src) * rate)
                            if 0 <= i < len(raw[a]):
                                levels[a][k] = raw[a][i]
                    break
        return mic_segments(levels, rate)

    def multicam_auto(self, mode: str = "speaker", mapping: str = "", wide: str = "", min_shot: float = 1.5,
                      every: float = 4.0, wide_every: float = 0.0) -> str:
        """Montaj multicam automat. mode='speaker': fiecare vorbitor pe camera lui (mapping 'S0=a1,S1=a2'),
        wide la suprapuneri. mode='rotate': schimbă camerele (din mapping sau toate cele sincronizate) la ~`every`
        secunde, pe finaluri de cuvânt. mode='mics': fiecare cameră cu microfonul ei; se vede camera al cărei
        microfon aude mai tare (fără diarizare; mapping='a1,a2' = camerele apropiate, implicit toate minus wide)."""
        from .multicam import plan_switches, rotate_switches

        tl = self.tl
        if not tl.clips:
            raise ValueError("timeline-ul e gol")
        if len(tl.sync) < 2:
            raise ValueError("rulează întâi multicam_sync cu toate camerele")
        if mode == "mics":
            pairs = {a: a for a in (_ids(mapping) or [a for a in tl.sync if a != wide])}
        else:
            pairs = dict(p.split("=", 1) for p in _ids(mapping)) if mapping else {}
        for a in [*pairs.values(), *([wide] if wide else [])]:
            if a not in tl.sync:
                raise ValueError(f"{a} nu e sincronizat (multicam_sync)")
        dur = tl.duration
        if mode == "speaker":
            segs = self._speaker_segments(tl)
            if not segs:
                raise ValueError("nu știu cine vorbește: rulează diarize (și transcrierea) pe sursa principală")
            speakers = sorted({s for _, _, s in segs})
            missing = [s for s in speakers if s not in pairs]
            if missing:
                raise ValueError(f"lipsește camera pentru {', '.join(missing)}: mapping ca 'S0=a1,S1=a2'. "
                                 f"Folosește speakers/frames_look ca să vezi cine e pe ce cameră.")
            ranges = plan_switches(segs, pairs, dur, wide or None, min_shot, wide_every)
        elif mode == "mics":
            if len(pairs) < 2:
                raise ValueError("mode='mics' cere cel puțin două camere apropiate, fiecare cu microfonul ei")
            segs = self._mic_segments(tl, list(pairs))
            if not segs:
                raise ValueError("nu se aude clar cine vorbește pe microfoane (sunet identic pe camere?); "
                                 "încearcă diarize + mode='speaker' sau mode='rotate'")
            ranges = plan_switches(segs, pairs, dur, wide or None, min_shot, wide_every)
        elif mode == "rotate":
            angles = list(dict.fromkeys(pairs.values())) or list(tl.sync)
            bounds = []
            for c, s in zip(tl.clips, tl.starts()):
                f = self.dir / "cache" / f"{c.asset}.transcript.json"
                if f.exists():
                    bounds += [c.tl_at(s, w.end) for w in self.transcript(c.asset).words
                               if c.src_in < w.end <= c.src_out]
            ranges = rotate_switches(dur, angles, every, bounds or None)
        else:
            raise ValueError("mode: speaker, mics sau rotate")
        ranges = self._fit_coverage(tl, ranges, wide or None)
        with self.edit() as tl:
            for a, b, angle in ranges:
                for c in _in_range(tl, a, b):
                    if c.asset not in tl.sync or (angle and angle != c.asset and angle not in tl.sync):
                        continue
                    if angle:
                        self._check_angle(tl, c, angle)
                    c.angle = None if not angle or angle == c.asset else angle
                    c.split = None
        shots = " ".join(f"{a:.1f}-{b:.1f}:{x}" for a, b, x in ranges)
        return f"multicam {mode}: {len(ranges)} cadre\n{shots}\nVerifică încadrarea (auto_reframe pe unghiuri).\n" \
               f"{self.tl.view()}"

    def split_screen(self, start: float, end: float, angles: str = "", mode: str = "stack") -> str:
        """Două camere în același cadru (stack = sus/jos pentru 9:16, side = stânga/dreapta). angles='' scoate."""
        ids = _ids(angles)
        if ids and len(ids) != 2:
            raise ValueError("split_screen cere exact două camere, ex. angles='a1,a2'")
        if mode not in ("stack", "side"):
            raise ValueError("mode: stack sau side")
        with self.edit() as tl:
            clips = _in_range(tl, start, end)
            if not ids:
                for c in clips:
                    c.split = None
            else:
                crops = [self._face_crop(aid) for aid in ids]
                for c in clips:
                    for aid in ids:
                        self._check_angle(tl, c, aid)
                    c.split = Split(angles=ids, mode=mode, crops=[x.model_copy() for x in crops])
                    c.angle = None
        return self.tl.view()

    def _face_crop(self, aid: str) -> Crop:
        """Centrul mediu al celei mai mari fețe din asset (pentru panourile de split-screen)."""
        try:
            track = self.face_track(aid)
        except Exception:  # fără detector => centru
            return Crop()
        pts = []
        for _, faces in track["samples"]:
            if faces:
                f = max(faces, key=lambda f: f["w"] * f["h"])
                pts.append((f["x"] + f["w"] / 2, f["y"] + f["h"] / 2))
        if not pts:
            return Crop()
        pts.sort()
        cx = pts[len(pts) // 2][0]
        cy = sorted(p[1] for p in pts)[len(pts) // 2]
        return Crop(cx=round(cx, 3), cy=round(min(max(cy + 0.08, 0), 1), 3))  # puțin loc deasupra capului


__all__ = ["EditOps"]
