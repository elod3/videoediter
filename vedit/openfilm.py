"""Montajul vedit ca film OpenFilm (github.com/openfilm/openfilm, protocolul 0.1): un folder cu film.html, pe care
editorul agenției îl deschide în OpenFilm Studio și îl finisează de mână (mută, scalează, rescrie textul unui bloc,
taie pe timeline, exportă spre Premiere / Resolve / Final Cut).

Ce intră, de sus în jos:
  - blocurile de motion HTML din față: PAGINI (fiecare bloc vedit e și o pagină de film: runtime/vedit.js expune
    window.film), deci textul și poziția lor se schimbă în Studio;
  - blocurile ae_* (EffectCraft) și subtitrările de creator: WebM VP9 cu alfa (browserul nu decodează ProRes);
  - V1: fiecare clip randat singur, cu încadrarea, culoarea, grafica ASS și ce stă în spatele persoanei;
  - muzica (assets/music/) și efectele sonore (assets/sfx/), fiecare clip de sunet al lui.
Subtitrările: WebVTT lângă fiecare clip V1 (SPEC §1 „Words”), deci Studio le arată ca subtitrări editabile.
Randarea finală rămâne a lui vedit; pachetul e pentru finisat de mână."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

CHECK = Path(__file__).resolve().parents[1] / "integrations" / "openfilm" / "check.mjs"


def _q(v) -> str:
    return html.escape(str(v), quote=True)


def _src(rel: str) -> str:
    """Calea ca adresă (SPEC: % # ? se escapează)."""
    return rel.replace("%", "%25").replace("#", "%23").replace("?", "%3F")


def _lanes(items: list, start=lambda x: x[0], end=lambda x: x[1]) -> list[list]:
    lanes: list[list] = []
    for it in sorted(items, key=start):
        for lane in lanes:
            if end(lane[-1]) <= start(it) + 1e-3:
                lane.append(it)
                break
        else:
            lanes.append([it])
    return lanes


def _webm(frames: str, fps: float, out: Path) -> None:
    from .ff import run

    run(["-y", "-framerate", f"{fps:g}", "-i", os.path.join(frames, "%05d.png"), "-c:v", "libvpx-vp9",
         "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30", "-row-mt", "1", "-auto-alt-ref", "0", str(out)],
        timeout=1800)


def _ms_down(t: float) -> float:
    """Secunde la milisecundă, în jos: un #t= care trece de lungimea fișierului e o eroare în OpenFilm."""
    import math

    return math.floor(t * 1000 + 1e-6) / 1000


def _ts(t: float) -> str:
    t = max(t, 0.0)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def _vtt(tl, c, s: float, path: Path) -> bool:
    """Subtitrările care cad pe clipul c (timp de montaj [s, s+dur)) în secundele fișierului lui."""
    cues = []
    for cap in tl.captions:
        a, b = max(cap.start, s), min(cap.end, s + c.duration)
        if b - a < 0.05:
            continue
        words = cap.text.split()
        body = " ".join(words)
        if cap.word_durs and len(cap.word_durs) == len(words):   # timpii cuvintelor, ca etichete <hh:mm:ss.mmm>
            t, parts = cap.start, []
            for w, d in zip(words, cap.word_durs):
                parts.append(f"<{_ts(t - s)}>{w}" if parts and s <= t < s + c.duration else w)
                t += d
            body = " ".join(parts)
        cues.append(f"{_ts(a - s)} --> {_ts(b - s)}\n{body}")
    if not cues:
        return False
    path.write_text("WEBVTT\n\nNOTE Each cue is one subtitle, as cut by hand in OpenFilm Studio.\n\n" +
                    "\n\n".join(cues) + "\n", encoding="utf-8")
    return True


def build(p, name: str = "openfilm") -> dict:
    """Filmul în renders/<name>/ (film.html, assets/, scenes/). Întoarce calea, pistele și ce nu trece."""
    from .motion.engine import page_for
    from .motion.engines import EXTERNAL
    from .render import motion_frames, motion_layers
    from .render import render as render_tl
    from .sfx import sfx_path

    tl = p.tl
    if not tl.clips:
        raise ValueError("timeline-ul e gol")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError("nume: doar litere, cifre, _ și -")
    out = p.dir / "renders" / name
    shutil.rmtree(out, ignore_errors=True)
    for d in ("assets/clips", "assets/music", "assets/sfx", "assets/motion", "scenes"):
        (out / d).mkdir(parents=True)
    W, H, fps = tl.width, tl.height, tl.fps
    lost: list[str] = []
    sections: list[list[str]] = []          # de sus în jos

    # blocurile din față: pagini (HTML) sau WebM cu alfa (ae_*, bl_*, gd_*, hf_*); cele din spatele persoanei intră în V1
    jobs: list = []
    motion_frames(tl, p.s.assets, W, H, jobs)
    owners = [mv for mv in tl.motion for _ in motion_layers(mv)]
    front = []
    for mv, j in zip(owners, jobs):
        if mv.behind:
            continue
        if j["block"].startswith(EXTERNAL):
            mov = out / "assets" / "motion" / f"{mv.id}_{mv.block}.webm"
            frames = next(str(d) for m2, d, layer in motion_frames(tl, p.s.assets, W, H) if m2.id == mv.id)
            _webm(frames, fps, mov)
            front.append((mv.start, mv.end, f'<video id="{_q(mv.id)}" src="{_src(mov.relative_to(out).as_posix())}" '
                                            f'at="{mv.start:.3f}" title="{_q(mv.block)}"></video>'))
            continue
        params = {k: v for k, v in j["params"].items() if k != "_blur"}
        page = page_for(j["block"], params, j["style"], W, H, j["duration"], j.get("images") or {})
        dst = out / "scenes" / mv.id
        shutil.copytree(page, dst)
        shutil.rmtree(page, ignore_errors=True)
        html_name = f"{mv.id}_{mv.block}.html"      # Studio numește clipul după fișier
        (dst / "index.html").rename(dst / html_name)
        front.append((mv.start, mv.end, f'<iframe id="{_q(mv.id)}" src="{_src(f"scenes/{mv.id}/{html_name}")}" '
                                        f'at="{mv.start:.3f}" title="{_q(mv.block)}"></iframe>'))
    for lane in _lanes(front):
        sections.append([x[2] for x in lane])
    if tl.motion_blur > 1:
        lost.append("motion blur-ul (în Studio: Export cu --blur / „motion blur”)")

    # subtitrările de creator (motorul motion): WebM cu alfa, pe pista lor
    if tl.captions and tl.caption_engine == "motion":
        from .render import caption_frames

        caps = []
        for i, (cap, frames) in enumerate(caption_frames(tl, W, H)):
            mov = out / "assets" / "motion" / f"captions_{i:03d}.webm"
            _webm(frames, fps, mov)
            caps.append((cap.start, cap.end, f'<video id="cap{i}" src="{_src(mov.relative_to(out).as_posix())}" '
                                             f'at="{cap.start:.3f}" muted></video>'))
        sections[:0] = [[x[2] for x in lane] for lane in _lanes(caps)]

    # V1: fiecare clip cu imaginea lui completă (și sunetul vocii)
    v1, has_vtt = [], False
    for k, (c, s) in enumerate(zip(tl.clips, tl.starts())):
        if c.transition and k:
            lost.append(f"tranziția {c.transition.type} de pe {c.id} (acum tăietură)")
        sub = p.clip_alone(c, s, motion=lambda m: m.behind, captions=False)
        rel = f"assets/clips/{k:02d}_{c.id}.mp4"
        render_tl(sub, p.s.assets, str(out / rel), preview=False)
        if tl.captions and _vtt(tl, c, s, out / rel.replace(".mp4", ".vtt")):
            has_vtt = True
        v1.append(f'<video id="{_q(c.id)}" src="{_src(rel)}" at="{s:.3f}"></video>')
    sections.append(v1)
    if tl.captions and tl.caption_engine != "motion":
        lost.append("aspectul subtitrărilor ASS (în Studio apar ca subtitrări simple, editabile; textul și timpii trec)")

    # muzica și efectele sonore
    if tl.music:
        mm = p.s.assets[tl.music.asset]
        rel = f"assets/music/{Path(mm.path).name}"
        shutil.copy(mm.path, out / rel)
        dur = _ms_down(min(tl.duration, max(mm.duration - tl.music.src_in, 0.1)))
        vol = 10 ** (tl.music.volume_db / 20)
        sections.append([f'<audio id="music" src="{_src(rel)}#t={tl.music.src_in:.3f},{tl.music.src_in + dur:.3f}" '
                         f'volume="{vol:.3f}"></audio>'])
        if tl.music.duck:
            lost.append("ducking-ul muzicii sub voce (muzica are doar volumul de bază)")
    if tl.sfx:
        items = []
        for i, sx in enumerate(sorted(tl.sfx, key=lambda q: q.at)):
            src = p.s.assets[sx.kind].path if sx.kind in p.s.assets else str(sfx_path(sx.kind, sx.at, sx.variant))
            rel = f"assets/sfx/{i:02d}_{Path(src).name}"
            shutil.copy(src, out / rel)
            info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   str(out / rel)], capture_output=True, text=True, check=False).stdout.strip()
            d = _ms_down(min(float(info or 1.0), sx.dur or 1e9))
            vol = min(10 ** (sx.volume_db / 20), 4.0)
            items.append((sx.at, sx.at + d, f'<audio id="sfx{i}" src="{_src(rel)}#t=0,{d:.3f}" at="{sx.at:.3f}" '
                                            f'volume="{vol:.3f}" title="{_q(sx.kind)}"></audio>'))
        sections += [[x[2] for x in lane] for lane in _lanes(items)]

    body = "\n".join("<section>\n  " + "\n  ".join(sec) + "\n</section>" for sec in sections if sec)
    film = (f'<!doctype html>\n<html>\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width={W}, height={H}">\n<title>{_q(p.dir.name)}</title>\n</head>\n'
            f'<body>\n{body}\n</body>\n</html>\n')
    (out / "film.html").write_text(film, encoding="utf-8")
    readme = [f"Montajul „{p.dir.name}” ca film OpenFilm ({W}x{H}, {tl.duration:.2f} s).", "",
              f"Deschide-l în OpenFilm Studio:  npx -y openfilm@latest open {out}", "",
              "Blocurile de text sunt pagini: în Studio le muți, le scalezi și le rescrii textul.",
              "V1 = clipurile randate (încadrare, culoare, ce stă în spatele persoanei)."]
    if has_vtt:
        readme.append("Subtitrările sunt fișierele .vtt de lângă clipuri: în Studio se editează ca subtitrări.")
    if lost:
        readme += ["", "Ce nu trece (de refăcut în Studio, dacă trebuie):"] + [f"- {q}" for q in lost]
    (out / "CITESTE.txt").write_text("\n".join(readme) + "\n", encoding="utf-8")
    problems = check(out / "film.html")
    return {"path": str(out), "film": str(out / "film.html"), "tracks": len([s for s in sections if s]),
            "pages": sum(1 for x in front if "<iframe" in x[2]), "subtitles": has_vtt, "lost": lost,
            "problems": problems}


def check(film: Path) -> list[str] | None:
    """Problemele din film.html după cititorul de referință OpenFilm (integrations/openfilm/film-doc.mjs).
    None dacă nu e Node pe mașină."""
    node = shutil.which("node")
    if not node or not CHECK.exists():
        return None
    r = subprocess.run([node, str(CHECK), str(film)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        return [f"cititorul OpenFilm a eșuat: {(r.stderr or r.stdout).strip()[-300:]}"]
    return json.loads(r.stdout)["problems"]
