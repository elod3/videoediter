"""Pachetul de predare: montajul vedit ca proiect de editor (FCP 7 XML), ca un om să-l termine de mână în
FilmCraft (storytold/filmcraft, open-source), Premiere, DaVinci Resolve sau Final Cut.

Ce e editabil în pachet:
  V1  fiecare clip din montaj, randat cu tot ce ține de imaginea lui (încadrare, culoare, fundal, persoana mutată,
      blocurile din spatele persoanei, B-roll, grafice ASS); tăieturile rămân tăieturi
  V2+ blocurile de motion din față, fiecare ca ProRes 4444 cu alfa, pe piste care nu se suprapun
  Vn  subtitrările (motorul motion) ca ProRes 4444 cu alfa; plus montaj.srt pentru pista de captions a editorului
  A1  vocea (legată de V1), A2 muzica (fișierul original, cu punctul de start și volumul), A3 efectele sonore
Ce se pierde: tranzițiile speciale (devin tăieturi), ducking-ul muzicii (rămâne volumul de bază), intro/outro.
Dacă FilmCraft e instalat, pachetul primește și montaj.fcproj, gata de deschis.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape


def filmcraft_cli() -> str | None:
    env = os.environ.get("VEDIT_FILMCRAFT")
    if env:
        return env if os.access(env, os.X_OK) else None

    def ver(p: str) -> tuple:
        m = re.search(r"filmcraft-(\d+)\.(\d+)\.(\d+)", p)
        return tuple(int(x) for x in m.groups()) if m else (0,)

    found = sorted(glob.glob(os.path.expanduser("~/.local/opt/filmcraft-*/bin/filmcraft-cli")), key=ver)
    return found[-1] if found else shutil.which("filmcraft-cli")


class _Xml:
    """FCP 7 XML (xmeml v5): secvența, piste video/audio, fișierele definite o dată și apoi referite."""

    def __init__(self, fps: float, w: int, h: int):
        self.fps, self.w, self.h = fps, w, h
        tb = round(fps)
        self.rate = f"<rate><timebase>{tb}</timebase><ntsc>{'TRUE' if abs(fps - tb) > 0.01 else 'FALSE'}</ntsc></rate>"
        self.files: dict[str, str] = {}

    def f(self, t: float) -> int:
        return round(t * self.fps)

    def file(self, path: str, dur: float, video: bool, audio: bool) -> str:
        if path in self.files:
            return f'<file id="{self.files[path]}"/>'
        fid = f"file-{len(self.files) + 1}"
        self.files[path] = fid
        media = ""
        if video:
            media += (f"<video><samplecharacteristics><width>{self.w}</width><height>{self.h}</height>"
                      "</samplecharacteristics></video>")
        if audio:
            media += "<audio><channelcount>2</channelcount></audio>"
        url = "file://" + "/".join(escape(p) for p in Path(path).resolve().as_posix().split("/"))
        return (f'<file id="{fid}"><name>{escape(Path(path).name)}</name><pathurl>{url}</pathurl>{self.rate}'
                f"<duration>{self.f(dur)}</duration><media>{media}</media></file>")

    def clip(self, cid: str, name: str, path: str, file_dur: float, start: float, end: float, src_in: float,
             video: bool, audio: bool, gain_db: float | None = None, audio_track: int = 1) -> str:
        n0, n1 = self.f(start), self.f(end)
        i0 = self.f(src_in)
        level = ""
        if gain_db is not None:  # Audio Levels: câștig liniar (1 = 0 dB)
            level = ("<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effecttype>audiolevels"
                     "</effecttype><mediatype>audio</mediatype><parameter><parameterid>level</parameterid><name>Level"
                     f"</name><valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{10 ** (gain_db / 20):.5f}</value>"
                     "</parameter></effect></filter>")
        src = (f"<sourcetrack><mediatype>audio</mediatype><trackindex>{audio_track}</trackindex></sourcetrack>"
               if audio and not video else "")
        return (f'<clipitem id="{escape(cid)}"><name>{escape(name)}</name><duration>{self.f(file_dur)}</duration>'
                f"{self.rate}<start>{n0}</start><end>{n1}</end><in>{i0}</in><out>{i0 + n1 - n0}</out>"
                f"{self.file(path, file_dur, video, audio)}{src}{level}</clipitem>")

    def doc(self, name: str, dur: float, vtracks: list[list[str]], atracks: list[list[str]]) -> str:
        fmt = (f"<format><samplecharacteristics>{self.rate}<width>{self.w}</width><height>{self.h}</height>"
               "<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format>")
        v = "".join(f"<track>{''.join(t)}</track>" for t in vtracks)
        a = "".join(f"<track>{''.join(t)}</track>" for t in atracks)
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="5">'
                f'<sequence id="sequence-1"><name>{escape(name)}</name><duration>{self.f(dur)}</duration>{self.rate}'
                f"<media><video>{fmt}{v}</video><audio>{a}</audio></media></sequence></xmeml>\n")


def _lanes(items: list) -> list[list]:
    """Blocurile pe piste: fiecare pistă ține blocuri care nu se suprapun în timp."""
    lanes: list[list] = []
    for it in sorted(items, key=lambda x: x[0].start):
        for lane in lanes:
            if lane[-1][0].end <= it[0].start + 1e-6:
                lane.append(it)
                break
        else:
            lanes.append([it])
    return lanes


def _prores(frames: str, fps: float, out: Path, start_number: int = 0) -> None:
    from .ff import run

    run(["-y", "-framerate", f"{fps:g}", "-start_number", str(start_number), "-i", os.path.join(frames, "%05d.png"),
         "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", str(out)],
        timeout=1800)


def build(p, name: str = "handoff") -> dict:
    """Pachetul în renders/<name>/: montaj.xml (+ montaj.fcproj cu FilmCraft), media/, montaj.srt, CITESTE.txt."""
    from .render import caption_frames, motion_frames
    from .render import render as render_tl
    from .sfx import sfx_path

    tl = p.tl
    if not tl.clips:
        raise ValueError("timeline-ul e gol")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError("nume: doar litere, cifre, _ și -")
    out = p.dir / "renders" / name
    media = out / "media"
    shutil.rmtree(out, ignore_errors=True)
    media.mkdir(parents=True)
    W, H, fps = tl.width, tl.height, tl.fps
    x = _Xml(fps, W, H)
    lost: list[str] = []

    # V1 + A1: fiecare clip cu imaginea lui completă; blocurile din față și subtitrările rămân separate
    v1, a1, t = [], [], 0.0
    for k, (c, s) in enumerate(zip(tl.clips, tl.starts())):
        if c.transition and k:
            lost.append(f"tranziția {c.transition.type} de pe {c.id} (acum tăietură)")
        sub = p.clip_alone(c, s, motion=lambda m: m.behind, captions=False)
        path = media / f"{k:02d}_{c.id}.mp4"
        render_tl(sub, p.s.assets, str(path), preview=False)
        d = c.duration
        v1.append(x.clip(f"{c.id}-v", c.id, str(path), d, t, t + d, 0.0, video=True, audio=True))
        a1.append(x.clip(f"{c.id}-a", c.id, str(path), d, t, t + d, 0.0, video=False, audio=True))
        t += d
    total = t

    # V2+: blocurile din față, ProRes 4444 cu alfa
    front = [(mv, d) for mv, d, layer in motion_frames(tl, p.s.assets, W, H) if not mv.behind and layer == "all"]
    vtracks = [v1]
    for lane in _lanes(front):
        track = []
        for mv, frames in lane:
            mov = media / f"motion_{mv.id}_{mv.block}.mov"
            _prores(frames, fps, mov)
            track.append(x.clip(f"{mv.id}", f"{mv.block} {mv.id}", str(mov), mv.end - mv.start, mv.start, mv.end,
                                0.0, video=True, audio=False))
        vtracks.append(track)

    # subtitrările: pistă cu alfa (motorul motion) + SRT pentru pista de captions a editorului
    srt = p.captions_export("srt") if tl.captions else None
    if srt and srt.get("path"):
        shutil.copy(srt["path"], out / "montaj.srt")
    if tl.captions and tl.caption_engine == "motion":
        track = []
        for i, (cap, frames) in enumerate(caption_frames(tl, W, H)):
            mov = media / f"captions_{i:03d}.mov"
            _prores(frames, fps, mov)
            track.append(x.clip(f"cap{i}", f"subtitrare {i + 1}", str(mov), cap.end - cap.start, cap.start, cap.end,
                                0.0, video=True, audio=False))
        vtracks.append(track)
    elif tl.captions:
        lost.append("subtitrările ASS nu au pistă cu alfa: folosește montaj.srt în editor")

    # A2: muzica (fișierul original); A3: efectele sonore
    atracks = [a1]
    if tl.music:
        mm = p.s.assets[tl.music.asset]
        dur = min(total, max(mm.duration - tl.music.src_in, 0.1))
        atracks.append([x.clip("music", Path(mm.path).name, os.path.abspath(mm.path), mm.duration, 0.0, dur,
                               tl.music.src_in, video=False, audio=True, gain_db=tl.music.volume_db)])
        if tl.music.duck:
            lost.append("ducking-ul muzicii sub voce (în pachet muzica are doar volumul de bază)")
    if tl.sfx:
        track, last = [], -1.0
        for i, sx in enumerate(sorted(tl.sfx, key=lambda q: q.at)):
            src = os.path.abspath(p.s.assets[sx.kind].path) if sx.kind in p.s.assets else str(sfx_path(sx.kind, sx.at, sx.variant))
            local = media / f"sfx_{i:02d}_{Path(src).name}"
            shutil.copy(src, local)
            info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   str(local)], capture_output=True, text=True, check=False).stdout.strip()
            d = min(float(info or 1.0), sx.dur or 1e9)
            at = max(sx.at, last)       # pe o pistă clipurile nu se suprapun: un sfx peste altul îl împinge puțin
            track.append(x.clip(f"sfx{i}", sx.kind, str(local), float(info or d), at, at + d, 0.0, video=False,
                                audio=True, gain_db=sx.volume_db))
            last = at + d
        atracks.append(track)

    (out / "montaj.xml").write_text(x.doc(p.dir.name, total, vtracks, atracks), encoding="utf-8")
    fc = filmcraft_cli()
    fcproj = None
    if fc:
        r = subprocess.run([fc, "import", str(out / "montaj.xml"), "--save-as", str(out / "montaj.fcproj"),
                            "--compact"], capture_output=True, text=True, timeout=300, check=False)
        if r.returncode == 0 and (out / "montaj.fcproj").exists():
            fcproj = str(out / "montaj.fcproj")
        else:
            lost.append(f"FilmCraft nu a putut deschide XML-ul: {(r.stderr or r.stdout).strip()[-300:]}")
    readme = [f"Montajul „{p.dir.name}” pentru un editor uman ({W}x{H}, {fps:g} fps, {total:.2f} s).", "",
              "montaj.fcproj  se deschide direct în FilmCraft" if fcproj else "",
              "montaj.xml     Final Cut Pro 7 XML: FilmCraft, Premiere Pro, DaVinci Resolve, Final Cut",
              "montaj.srt     subtitrările, pentru pista de captions a editorului" if srt else "",
              "media/         clipurile V1 (cu încadrarea, culoarea și ce stă în spatele vorbitorului), blocurile de",
              "               motion și subtitrările ca ProRes 4444 cu alfa, efectele sonore", "",
              ("Piste: V1 clipurile · V2+ motion graphics · ultima pistă video: subtitrările · A1 vocea · A2 muzica · "
               "A3 efecte sonore.")]
    if lost:
        readme += ["", "Ce nu trece în pachet (de refăcut în editor, dacă trebuie):"] + [f"- {q}" for q in lost]
    (out / "CITESTE.txt").write_text("\n".join(r for r in readme if r is not None) + "\n", encoding="utf-8")
    run_check = subprocess.run(["du", "-sm", str(out)], capture_output=True, text=True, check=False).stdout.split()
    return {"path": str(out), "xml": str(out / "montaj.xml"), "fcproj": fcproj, "srt": bool(srt),
            "video_tracks": len(vtracks), "audio_tracks": len(atracks), "mb": int(run_check[0]) if run_check else None,
            "lost": lost}
