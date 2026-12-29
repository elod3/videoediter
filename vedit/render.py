"""Compilează Timeline -> o singură comandă ffmpeg (filter_complex). Determinist, fără LLM.

Ordinea straturilor, de jos în sus: V1 (clipuri + grading + intro/outro) -> V2 (B-roll) -> logo -> subtitrări și titluri.
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextvars import ContextVar
from .imgio import imwrite

from .captions import fonts_dir, to_ass
from .ff import ffmpeg_bin, run
from .fxchain import compile_chain
from .probe import MediaInfo
from . import status, trackfx, xform
from .timeline import Clip, Crop, Timeline
from .motion.engines import EXTERNAL


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def crop_box(src_w: int, src_h: int, out_w: int, out_h: int, clip) -> tuple[int, int, int, int]:
    """Cea mai mare fereastră cu aspectul output-ului, centrată pe (cx,cy), împărțită la zoom.
    `clip` e orice obiect cu `.crop` (Clip, BRoll) sau direct un Crop."""
    crop = clip if isinstance(clip, Crop) else clip.crop
    ar = out_w / out_h
    if src_w / src_h > ar:
        ch, cw = src_h, src_h * ar
    else:
        cw, ch = src_w, src_w / ar
    z = max(crop.zoom, 1.0)
    cw, ch = _even(min(cw / z, src_w)), _even(min(ch / z, src_h))
    x = min(max(crop.cx * src_w - cw / 2, 0), src_w - cw)
    y = min(max(crop.cy * src_h - ch / 2, 0), src_h - ch)
    return cw, ch, int(x), int(y)


def _setpts(c: Clip) -> str:
    """Timpul imaginii unui clip: viteză constantă sau speed ramp lin (Clip.ramp: integrala lui 1/v, ca în timeline)."""
    r = c.ramp()
    if r:
        s0, s1, d = r
        k = s1 - s0
        if abs(k) < 1e-9:
            return f"setpts=(PTS-STARTPTS)/{s0:.6f},"
        return f"setpts='{d / k:.6f}*log(1+{k / (s0 * d):.6f}*(PTS-STARTPTS)*TB)/TB',"
    return f"setpts=(PTS-STARTPTS)/{c.speed:g}," if c.speed != 1 else "setpts=PTS-STARTPTS,"


def _atempo(speed: float) -> str:
    """atempo acceptă 0.5-2 per filtru: vitezele extreme se compun din mai multe."""
    parts, s = [], speed
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.6f}")
    return ",".join(parts) + ","


def _fx(c: Clip, W: int, H: int, fps: float = 30.0, media=None) -> str:
    """Efectele vizuale ale clipului, la dimensiunea output-ului (se aplică după încadrare)."""
    short = min(W, H)
    out = []
    for f in c.fx:
        if f == "bw":
            out.append("hue=s=0")
        elif f == "vintage":
            out.append("curves=preset=vintage,noise=alls=10:allf=t,vignette=PI/4.5")
        elif f == "vignette":
            out.append("vignette=PI/4.5")
        elif f == "blur":
            out.append(f"gblur=sigma={short * 0.012:.2f}")
        elif f == "sharpen":
            out.append("unsharp=5:5:0.9")
        elif f == "glitch":  # decalaj RGB + zgomot în rafale scurte
            px = max(2, round(short * 0.012))
            out.append(f"rgbashift=rh=-{px}:bh={px}:enable='lt(mod(t,0.6),0.12)',"
                       f"noise=alls=24:allf=t:enable='lt(mod(t,0.6),0.12)'")
        elif f == "shake":  # tremur de cameră: supradimensionare 6% + fereastră care oscilează
            sw, sh = _even(W * 1.06), _even(H * 1.06)
            dx, dy = (sw - W) / 2, (sh - H) / 2
            out.append(f"scale={sw}:{sh},crop={W}:{H}:x='{dx:.1f}+{dx * 0.8:.1f}*sin(t*23)':"
                       f"y='{dy:.1f}+{dy * 0.8:.1f}*sin(t*19+1)'")
        elif f == "flash":
            out.append("fade=t=in:st=0:d=0.25:color=white")
        elif f == "grain":
            out.append("noise=alls=9:allf=t")
        elif f == "mirror":
            out.append("hflip")
        elif f == "invert":
            out.append("negate")
    out += compile_chain(c, W, H)   # lanț de efecte parametrizate (listă albă), după efectele fixe
    from .nodes import compile_graph, serial

    kw = dict(fps=fps, src0=c.src_in, rate=c.speed, media=media, dur=c.duration + 1)      # ordinea din Resolve: Fusion, efecte, culoare
    return ("," + ",".join(out) if out else "") + compile_graph(c.fusion, f"f{c.id}_", W, H, **kw) \
        + (compile_graph(serial(c.ofx), f"o{c.id}_", W, H, **kw) if c.ofx else "") + compile_graph(c.nodes, f"n{c.id}_", W, H, **kw)


def _xf_on(x) -> bool:
    return bool(x) and not xform.neutral(*x.live())


def _xf_stage(c: Clip, k: int, W: int, H: int, fps: float, src: str, out: str) -> list[str]:
    """Transformarea din Inspector pe un clip V1: peste negru, făcut din același flux ca să aibă aceeași durată."""
    return [*xform.chain(*c.look.live(), f"xf{k}", W, H, fps, c.src_in, c.speed, src, f"xa{k}"),
            f"[xa{k}]split[xt{k}][xb{k}]", f"[xb{k}]format=yuv420p,lutyuv=y=16:u=128:v=128[xk{k}]",
            f"[xk{k}][xt{k}]overlay=format=auto:shortest=1,format=yuv420p,setsar=1[{out}]"]


def _db_expr(c: Clip) -> str:
    """Volumul clipului: fix, sau curba keyframe-urilor (dB, în timpul clipului)."""
    from .nodes import curve_expr

    if c.off:
        return "0"
    if not c.vol_anim:
        return "0" if c.volume_db <= -90 else f"{c.volume_db:g}dB"
    e = curve_expr([((r["t"] - c.src_in) / max(c.speed, 1e-6), r["v"], r.get("ease", "smooth")) for r in c.vol_anim])
    return f"'pow(10,({e})/20)':eval=frame"


def media_path(tl: Timeline, aid: str, m: MediaInfo) -> str:
    """Sursa folosită la randare: varianta stabilizată, dacă există."""
    p = tl.stabilized.get(aid)
    return os.path.abspath(p if p and os.path.exists(p) else m.path)


EASE = {
    "inout": "(1-cos(PI*{p}))/2",
    "in": "({p})*({p})",
    "out": "(1-(1-{p})*(1-{p}))",
    "linear": "{p}",
    "expo": "(1-pow(2,-10*{p}))",
    "hold": "0",
}


def _keys_expr(keys, field: str) -> str:
    """Expresie ffmpeg pe bucăți: între keyframe-ul i și i+1 valoarea urmează curba lui i (t = timpul din clip)."""
    ks = sorted(keys, key=lambda k: k.t)
    expr = f"{getattr(ks[-1], field):g}"
    for a, b in reversed(list(zip(ks, ks[1:]))):
        va, vb = getattr(a, field), getattr(b, field)
        span = max(b.t - a.t, 1e-3)
        p = f"min(max((t-{a.t:.4f})/{span:.4f},0),1)"
        seg = f"({va:g}+({vb:g}-{va:g})*{EASE[a.ease].format(p=p)})" if va != vb else f"{va:g}"
        expr = f"if(lt(t,{b.t:.4f}),{seg},{expr})"
    return f"if(lt(t,{ks[0].t:.4f}),{getattr(ks[0], field):g},{expr})"


def _keys_anim(c: Clip, W: int, H: int) -> str:
    z, fx, fy = _keys_expr(c.keys, "zoom"), _keys_expr(c.keys, "cx"), _keys_expr(c.keys, "cy")
    out = f",scale=w='ceil({W}*({z})/2)*2':h='ceil({H}*({z})/2)*2':eval=frame"
    if any(k.rotate for k in c.keys):  # rotim imaginea mărită, înainte de crop: zoom-ul acoperă colțurile
        out += f",rotate=a='({_keys_expr(c.keys, 'rotate')})*PI/180':ow=iw:oh=ih:c=black"
    out += (f",crop={W}:{H}:x='floor(clip(({fx})*{W}*({z})-{W}/2,0,{W}*(({z})-1)))'"
            f":y='floor(clip(({fy})*{H}*({z})-{H}/2,0,{H}*(({z})-1)))'")
    if c.motion_blur:
        out += ",tmix=frames=3:weights='1 2 1'"
    return out


def _zoom_anim(c: Clip, W: int, H: int) -> str:
    """Zoom animat: scalare pe fiecare cadru (netedă, sub-pixel) + crop fix la dimensiunea output-ului."""
    if c.keys:
        return _keys_anim(c, W, H)
    if not c.anim:
        return ""
    a = c.anim
    p = f"min(t/{max(c.body, 0.04):.4f},1)"
    z = f"({a.zoom_from:g}+({a.zoom_to:g}-{a.zoom_from:g})*({EASE[a.ease].format(p=p)}))"
    # crop își fixează iw/ih la primul cadru, deci centrul îl calculăm din aceeași formulă a zoom-ului
    if (a.cx_from, a.cy_from, a.cx_to, a.cy_to) == (0.5, 0.5, 0.5, 0.5):
        return (f",scale=w='ceil({W}*{z}/2)*2':h='ceil({H}*{z}/2)*2':eval=frame,"
                f"crop={W}:{H}:x='floor({W}*({z}-1)/2)':y='floor({H}*({z}-1)/2)'")
    # focus mobil: punctul (cx, cy) ajunge în centrul cadrului, fără să iasă crop-ul din imagine
    e = EASE[a.ease].format(p=p)
    fx = f"({a.cx_from:g}+({a.cx_to:g}-{a.cx_from:g})*({e}))"
    fy = f"({a.cy_from:g}+({a.cy_to:g}-{a.cy_from:g})*({e}))"
    return (f",scale=w='ceil({W}*{z}/2)*2':h='ceil({H}*{z}/2)*2':eval=frame,"
            f"crop={W}:{H}:x='floor(clip({fx}*{W}*{z}-{W}/2,0,{W}*({z}-1)))'"
            f":y='floor(clip({fy}*{H}*{z}-{H}/2,0,{H}*({z}-1)))'")


def _anim_expr(ks, field: str, fps: float, var: str = "t") -> str:
    """Expresie ffmpeg liniară pe bucăți pentru un câmp între keyframe-uri (capetele constante)."""
    e = f"{getattr(ks[-1], field):g}"
    for i in range(len(ks) - 1, 0, -1):
        a, b = ks[i - 1], ks[i]
        dt = max(b.t - a.t, 1e-3)
        fa, fb = getattr(a, field), getattr(b, field)
        lerp = f"({fa:g}+({fb:g}-{fa:g})*({var}-{a.t:g})/{dt:g})"
        e = f"if(lt({var},{b.t:g}),{lerp},{e})"
    return f"({e})"


def _animate_stage(c: Clip, k: int, W: int, H: int, fps: float, add_input) -> list[str]:
    """Compoziție liberă: scalează / rotește / poziționează / estompează clipul în timp, peste fundal negru.

    Amorse de la `Clip.animate` (vedit/edit_ops.clip_animate); interpolare liniară între keyframe-uri.
    """
    ks = sorted(c.animate, key=lambda kf: kf.t)
    sexpr, rexpr = _anim_expr(ks, "scale", fps), _anim_expr(ks, "rot", fps)
    xexpr, yexpr = _anim_expr(ks, "x", fps), _anim_expr(ks, "y", fps)
    oexpr = _anim_expr(ks, "opacity", fps, var=f"(N/{fps:g})")
    bi = add_input(f"color=c=black:s={W}x{H}:r={fps:g}", t=c.body + c.freeze, pre=["-f", "lavfi"])
    return [
        f"[{bi}:v]setsar=1,format=yuv420p[abg{k}]",
        f"[vraw{k}]format=rgba,scale=w='ceil({W}*{sexpr}/2)*2':h='ceil({H}*{sexpr}/2)*2':eval=frame,"
        f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black@0,"
        f"rotate=a='({rexpr}*PI/180)':c=none:ow=iw:oh=ih,"
        f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='clip(alpha(X,Y)*{oexpr},0,255)',format=rgba[alay{k}]",
        f"[abg{k}][alay{k}]overlay=x='{xexpr}*{W}-{W}/2':y='{yexpr}*{H}-{H}/2':format=auto[v{k}]",
    ]


def _audio_fx(tl: Timeline, asset: str) -> str:
    from .audiofx import AudioFx, chain

    fx = tl.audio_fx.get(asset)
    return f"{chain(AudioFx(**fx))}," if fx else ""


# Tranzițiile „de editor”: xfade-ul de bază + un efect doar pe fereastra tranziției (motion blur, blur, glitch).
PRO_TRANSITIONS = {
    "whipleft": "slideleft", "whipright": "slideright", "whipup": "slideup", "whipdown": "slidedown",
    "zoomthrough": "zoomin", "glitch": "fade", "blurdissolve": "fade", "lightleak": "fade",  # dissolve din ffmpeg e punctat
    "invertwhip": "slideleft", "chromawhip": "slideleft",
}


def _window_fx(kind: str, a: float, b: float, W: int, fps: float = 30.0) -> str:
    """Filtrul pus peste [a, b] (secunde de montaj) pentru o tranziție „de editor”. W = lățimea randării."""
    en = f"enable='between(t,{a:.3f},{b:.3f})'"
    k = W / 1080
    if kind == "invertwhip":  # whip + 2 cadre în negativ chiar pe mijlocul tăieturii (look-ul reels-urilor de agenție)
        mid, fr = (a + b) / 2, 1 / fps
        return (f"dblur=angle=0:radius={max(4, int(52 * k))}:{en},tmix=frames=3:weights='1 2 1':{en},"
                f"lutyuv=y=negval:u=negval:v=negval:enable='between(t,{mid - fr:.3f},{mid + fr * 0.99:.3f})'")
    if kind == "chromawhip":  # whip cu canalele de culoare despărțite (RGB split) pe toată fereastra
        sh = max(3, int(22 * k))
        return (f"dblur=angle=0:radius={max(4, int(40 * k))}:{en},rgbashift=rh={-sh}:bh={sh}:{en},"
                f"tmix=frames=3:weights='1 2 1':{en}")
    if kind.startswith("whip"):
        ang = 0 if kind in ("whipleft", "whipright") else 90
        return (f"dblur=angle={ang}:radius={max(4, int(46 * k))}:{en},"
                f"tmix=frames=3:weights='1 2 1':{en}")
    if kind == "zoomthrough":
        return f"gblur=sigma={max(2, 9 * k):.1f}:{en}"
    if kind == "blurdissolve":
        return f"gblur=sigma={max(2, 7 * k):.1f}:{en}"
    if kind == "glitch":
        sh = max(2, int(14 * k))
        return f"rgbashift=rh={-sh}:bh={sh}:gv={sh // 2}:{en},noise=alls=28:allf=t:{en}"
    return ""


def _beat_filter(bf, W: int, H: int, fps: float) -> str:
    """Un puls pe fiecare beat din [start, end]: PU = 1 chiar pe beat, scade la 0 în câteva cadre."""
    en = f"between(t,{bf.start:.3f},{bf.end:.3f})"
    if bf.kind == "flash":
        pu = f"max(0,1-mod(t-{bf.offset:.4f}+{bf.period:.4f}*100,{bf.period:.4f})/0.09)"
        return f"eq=brightness='{0.16 * bf.strength:.3f}*{pu}*{en}':eval=frame"
    if bf.kind == "rgb":  # 3 cadre de RGB split chiar pe beat
        sh = max(2, int(W / 1080 * 9 * bf.strength))
        win = f"lt(mod(t-{bf.offset:.4f}+{bf.period:.4f}*100,{bf.period:.4f}),{3 / fps:.4f})"
        return f"rgbashift=rh={-sh}:bh={sh}:enable='{en}*{win}'"
    # punch: zoom-in de ~5% care se stinge în 0.15 s, cu mărimea cadrului fixă (perspective, nu scale)
    tt = f"(in/{fps:g})"
    pu = f"max(0,1-mod({tt}-{bf.offset:.4f}+{bf.period:.4f}*100,{bf.period:.4f})/0.15)*between({tt},{bf.start:.3f},{bf.end:.3f})"
    z = f"({0.05 * bf.strength:.3f}*{pu})"
    dx, dy = f"({W / 2:.1f}*{z})", f"({H / 2:.1f}*{z})"
    return (f"perspective=x0='-{dx}':y0='-{dy}':x1='{W}+{dx}':y1='-{dy}':x2='-{dx}':y2='{H}+{dy}':x3='{W}+{dx}':"
            f"y3='{H}+{dy}':sense=destination:eval=frame:interpolation=linear")


def _join(tl: Timeline, W: int = 1080) -> list[str]:
    """Lipește clipurile: fără tranziție => concat (în grupuri), cu tranziție => xfade + acrossfade.

    Offset-ul xfade e începutul clipului pe timeline (Timeline.starts ține deja cont de suprapuneri).
    Ieșirea finală e mereu [vc][ac]."""
    starts = tl.starts()
    groups: list[list[int]] = [[0]]
    for k in range(1, len(tl.clips)):
        if tl.clips[k].transition:
            groups.append([k])
        else:
            groups[-1].append(k)
    single = len(groups) == 1
    out: list[str] = []
    labels = []
    for g, ks in enumerate(groups):
        gv, ga = ("vc", "ac") if single else (f"gv{g}", f"ga{g}")
        if len(ks) > 1:
            out.append("".join(f"[v{k}][a{k}]" for k in ks) + f"concat=n={len(ks)}:v=1:a=1[{gv}][{ga}]")
        elif single:
            out += [f"[v{ks[0]}]null[vc]", f"[a{ks[0]}]anull[ac]"]
        else:
            gv, ga = f"v{ks[0]}", f"a{ks[0]}"
        labels.append((gv, ga))
    v, a = labels[0]
    for g in range(1, len(groups)):
        tr = tl.clips[groups[g][0]].transition
        gv, ga = labels[g]
        nv, na = ("vc", "ac") if g == len(groups) - 1 else (f"xv{g}", f"xa{g}")
        base = PRO_TRANSITIONS.get(tr.type, tr.type)
        # squeeze: un cadru fix la capătul tranziției înseamnă 0/0 în ffmpeg, iar pe Windows ffmpeg cade cu totul
        dur = tr.duration + (.0001 if base.startswith("squeeze") else 0)
        out.append(f"[{v}][{gv}]xfade=transition={base}:duration={dur:.4f}:"
                   f"offset={starts[groups[g][0]]:.3f}[{nv}]")
        out.append(f"[{a}][{ga}]acrossfade=d={tr.duration:.3f}:c1=tri:c2=tri[{na}]")
        v, a = nv, na
    fx = []
    for k in range(1, len(tl.clips)):
        tr = tl.clips[k].transition
        if tr and tr.type in PRO_TRANSITIONS:
            f = _window_fx(tr.type, starts[k], starts[k] + tr.duration, W, tl.fps)
            if f:
                fx.append(f)
    if fx:  # efectele de fereastră, la final, pe imaginea lipită
        out = [x[:-4] + "[vc_raw]" if x.endswith("[vc]") else x for x in out]  # ultimul xfade scria [vc]
        out.append(f"[vc_raw]{','.join(fx)}[vc]")
    return out


# Asset-urile randării curente: _lut le citește ca să știe ce surse sunt HDR (setat de render / thumbnail / cadru).
ASSETS: ContextVar[dict] = ContextVar("vedit_assets", default={})
# preview: blocurile Blender se randează „draft” (jumătate de rezoluție, puține eșantioane, fără raytracing și motion
# blur), cu altă cheie de cache; finalul le randează întreg. VEDIT_BLENDER_DRAFT=0 îl oprește
DRAFT: ContextVar[bool] = ContextVar("vedit_draft", default=False)


def _moved(c: Clip) -> bool:
    b = c.bg
    return bool(b) and b.mode in ("color", "asset", "studio", "silhouette") and \
        (b.scale < 0.999 or abs(b.x - 0.5) > 1e-3 or abs(b.y - 1.0) > 1e-3)


def _music_lift(tl) -> str:
    """Muzica urcă LIFT_DB pe scenele pe tot ecranul (ae_canvas, blocuri full), cu rampe de 0,3 s: ca la Iman,
    unde muzica e sound design-ul scenelor grafice. Gol dacă nu sunt astfel de scene."""
    spans = [(m.start, m.end) for m in tl.motion if m.full or m.block == "ae_canvas" or m.params.get("full")]
    if not spans:
        return ""
    k = 10 ** (LIFT_DB / 20) - 1
    terms = "+".join(f"clip((t-{a:.3f})/0.3,0,1)*clip(({b:.3f}-t)/0.3,0,1)" for a, b in spans)
    return f"volume='1+{k:.4f}*min(1,{terms})':eval=frame,"


LIFT_DB = 4.0


def wide_subject(tl: Timeline, c: Clip, m: MediaInfo, W: int, H: int, pix: str = "") -> str:
    """Încadrarea persoanei micșorate FIXE (fără `move`), luată direct dintr-o fereastră mai mare din sursă.
    Micșorată ca imagine, fereastra verticală (9:16 dintr-un 16:9) și-ar arăta marginile în mijlocul cadrului:
    umerii și mâinile tăiate drept. Aici fereastra e cât tot cadrul final, deci persoana se termină doar unde se
    termină sursa (sau la marginea cadrului); ce iese din sursă e transparent. Gol când nu se aplică."""
    b = c.bg
    if tl.fill != "crop" or not _moved(c) or b.move > 0:
        return ""
    cw, ch, x, y = crop_box(m.width, m.height, tl.width, tl.height, c)
    s = b.scale
    ww, wh = _even(cw / s), _even(ch / s)
    # colțul ferestrei mari: cadrul vechi (cw x ch) ajunge, scalat cu s, cu baza-centru în (b.x, b.y)
    x0, y0 = round(x + cw * (0.5 - b.x / s)) // 2 * 2, round(y + ch * (1 - b.y / s)) // 2 * 2
    pl, pt = max(0, -x0), max(0, -y0)
    pw, ph = _even(max(m.width, x0 + ww) + pl), _even(max(m.height, y0 + wh) + pt)
    pad = f"pad={pw}:{ph}:{pl}:{pt}:color=black," if (pw, ph) != (m.width, m.height) else ""
    return (f"{pad}crop={ww}:{wh}:{x0 + pl}:{y0 + pt},{f'format={pix},' if pix else ''}scale={W}:{H}"
            + _zoom_anim(c, W, H))


def subject_xform(c: Clip, W: int, H: int, fps: float, wide: bool = False) -> tuple[str, str]:
    """Persoana micșorată / mutată peste fundal (Background.scale/x/y/move), într-un cadru de mărime FIXĂ (filtrele
    de după nu suportă cadre care își schimbă mărimea). Întoarce (filtrul, de aplicat pe imaginea cu alfa a
    persoanei; gol dacă nu se mută) și linia picioarelor ca expresie în t (pentru umbra de contact).
    Aceeași geometrie la imagine și la persoana pusă din nou peste blocurile din spatele ei."""
    b = c.bg
    if not _moved(c):
        return "", f"{H * (b.foot if b else 1.0):.1f}"
    if wide:  # persoana e deja pusă la locul ei de wide_subject; rămâne doar linia picioarelor
        return "", f"{b.y * H - H * (1 - b.foot) * b.scale:.1f}"

    def ease(var: str) -> str:  # 0 -> 1 în b.move secunde, ease out cubic; fără move, direct la țintă
        return f"(1-pow(1-min({var}/{b.move:.3f},1),3))" if b.move > 0 else "1"

    e = ease(f"(in/{fps:g})")       # perspective numără cadrele, nu are timp
    sc = f"(1+({b.scale:.4f}-1)*{e})"
    cx = f"({W / 2 + 2:.1f}+({b.x * W:.1f}-{W / 2:.1f})*{e})"   # +2: marginea transparentă din pad
    by = f"({H + 2:.1f}+({b.y * H:.1f}-{H:.1f})*{e})"
    x0, x1, y0 = f"({cx}-{W / 2:.1f}*{sc})", f"({cx}+{W / 2:.1f}*{sc})", f"({by}-{H:.1f}*{sc})"
    flt = (f"format=yuva420p,pad={W + 4}:{H + 4}:2:2:color=black@0,"
           f"perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{by}':x3='{x1}':y3='{by}'"
           f":sense=destination:eval=frame:interpolation=linear,crop={W}:{H}:2:2")
    et = ease("t")  # picioarele: linia de jos a persoanei, mutată și scalată odată cu ea
    return flt, (f"(({H:.1f}+({b.y * H:.1f}-{H:.1f})*{et})-{H * (1 - b.foot):.1f}*(1+({b.scale:.4f}-1)*{et}))")


def _leak_frames(d, W: int, H: int, fps: float, dur: float):
    """Light leak fără Chrome: două pete calde care trec peste cadru, PNG-uri RGBA."""
    import cv2
    import numpy as np

    n = max(2, round(dur * fps))
    if (d / f"{n - 1:05d}.png").exists():
        return d
    d.mkdir(parents=True, exist_ok=True)
    w, h = 320, max(2, round(320 * H / W))
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = x / w, y / h
    for k in range(n):
        t = k / (n - 1)
        a = np.exp(-(((x - 1.3 * t + .1) / .34) ** 2 + ((y - .35) / .6) ** 2))
        b = np.exp(-(((x - 1.1 + .9 * t) / .26) ** 2 + ((y - .8) / .45) ** 2)) * .7
        al = np.clip((a + b) * np.sin(np.pi * t), 0, 1) * .92
        img = np.dstack([40 + 90 * a, 120 + 110 * a, np.full_like(a, 255), al * 255])      # BGRA
        imwrite(str(d / f"{k:05d}.png"), cv2.resize(np.clip(img, 0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_CUBIC))
    return d


def studio_png(path: str, W: int, H: int, color: str) -> None:
    """Fundal de studio: lumină caldă din spatele persoanei (gradient radial deasupra centrului), podea puțin mai
    închisă, vignetă. Determinist, o poză pe clip (în workdir)."""
    import cv2
    import numpy as np

    c = np.array([int(color.lstrip("#")[i:i + 2], 16) for i in (4, 2, 0)], np.float32)  # BGR
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W * 0.5) / (W * 0.62)) ** 2 + ((y - H * 0.42) / (H * 0.5)) ** 2)
    light = np.clip(1.16 - 0.5 * d ** 1.6, 0.55, 1.16)             # centru luminat, margini în umbră
    floor = 1 - 0.1 * np.clip((y - H * 0.72) / (H * 0.28), 0, 1)    # podeaua, puțin mai închisă spre cameră
    img = c[None, None, :] * (light * floor)[..., None]
    if c.mean() > 150:  # pe fundal deschis lumina „arde” spre alb, ca un fundal de studio
        img = img + (255 - img) * np.clip(light - 1, 0, 1)[..., None] * 1.5
    imwrite(path, np.clip(img, 0, 255).astype(np.uint8))


def motion_frames(tl: Timeline, assets: dict[str, MediaInfo], W: int, H: int, jobs: list | None = None):
    """(bloc, folder cu cadre) pentru fiecare bloc de motion; randate o dată și ținute în cache.

    Cache-ul stă în VEDIT_HOME/.motion (cheia = bloc + parametri + stil + rezoluție + fps + durată + poze).
    Cu `jobs` (o listă), doar adună ce e de randat, pentru prerender_frames."""
    from pathlib import Path

    from .motion import DODGE, image_file, render_frames, resolve_style
    from .motion.engine import cache_key

    root = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".motion"
    brand_accent = tl.brand.highlight if getattr(tl.brand, "highlight", None) else None
    out = []
    for mv in tl.motion:
        style = resolve_style(mv.style or tl.motion_style, tl.motion_palette, brand_accent)
        imgs = {k: image_file(assets[a].path) for k, a in mv.images.items() if a in assets}
        dur = round(mv.end - mv.start, 3)
        base = dict(mv.params)
        if mv.track:
            base["_track"] = mv.track
        if mv.scene:
            base["_scene"] = mv.scene
        if mv.behind and mv.block.startswith(EXTERNAL):  # motoarele externe știu că stau în spatele persoanei
            base["_behind"] = True
        if mv.block in DODGE and not mv.behind and "position" not in mv.params and not mv.full \
                and not mv.params.get("full"):
            base["_dodge"] = True   # se mută singur de pe față și de pe subtitrări (runtime/vedit.js: dodgeFace)
        if any(c.start < mv.end and c.end > mv.start for c in tl.captions):  # unde stau subtitrările cât ține blocul
            base["_caps"] = tl.caption_y or (0.68 if H > W else 0.8)
        if tl.language and tl.language != "ro":
            base["_lang"] = tl.language   # 1,000,000 în engleză, 1.000.000 în română (V.num)
        if DRAFT.get() and mv.block.startswith(("bl_", "gd_")):
            base["_draft"] = True
        if tl.motion_blur > 1 and not mv.block.startswith(EXTERNAL):   # ele au blur-ul motorului lor
            base["_blur"] = tl.motion_blur   # intră în cheia de cache; engine.render_many face media pe obturator
        for layer in motion_layers(mv):
            params = {**base, "_layer": layer} if layer != "all" else base
            key = cache_key(mv.block, params, style, W, H, tl.fps, dur, imgs)
            if jobs is not None:
                jobs.append(dict(block=mv.block, params=params, style=style, width=W, height=H, fps=tl.fps,
                                 duration=dur, out_dir=root / key, images=imgs))
                continue
            d = render_frames(mv.block, params, style, W, H, tl.fps, dur, root / key, imgs)
            out.append((mv, str(d), layer))
    return out


def motion_layers(mv) -> tuple[str, ...]:
    """Straturile unui bloc: „all” (tot blocul, o dată) sau, la un bloc pus în spatele persoanei care are și
    elemente de prim-plan (ex. scrisul de mână din stack_title), „back” (sub persoană) + „front” (peste ea)."""
    from .motion import BLOCK_HELP

    if mv.behind and BLOCK_HELP.get(mv.block, {}).get("front"):
        return ("back", "front")
    return ("all",)


def caption_frames(tl: Timeline, W: int, H: int, jobs: list | None = None):
    """(subtitrare, folder cu cadre) pentru subtitrările randate prin vedit/motion (Timeline.caption_engine)."""
    from pathlib import Path

    from .motion import render_frames, resolve_style
    from .motion.engine import cache_key

    root = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".motion"
    style = resolve_style(tl.motion_style, tl.motion_palette,
                          tl.brand.highlight or (tl.emphasis_color if tl.emphasis_color else None))
    emph = set(tl.emphasis)
    out = []
    for cap in tl.captions:
        words = cap.text.split()
        durs = cap.word_durs if cap.word_durs and len(cap.word_durs) == len(words) else None
        total = max(cap.end - cap.start, 0.2)
        if durs is None:  # fără timpi pe cuvinte: împărțim egal
            durs = [total / max(len(words), 1)] * len(words)
        starts, t = [], 0.0
        for d in durs:
            starts.append(round(t, 3))
            t += d
        ends = [round(s + d, 3) for s, d in zip(starts, durs)]
        ids = cap.word_ids or []
        em = [i for i, wid in enumerate(ids) if wid in emph]
        params = {"words": words, "starts": starts, "ends": ends, "emph": em, "mode": tl.caption_look,
                  "y": tl.caption_y}
        dur = round(total, 3)
        key = cache_key("captions", params, style, W, H, tl.fps, dur, {})
        if jobs is not None:
            jobs.append(dict(block="captions", params=params, style=style, width=W, height=H, fps=tl.fps,
                             duration=dur, out_dir=root / key))
            continue
        out.append((cap, str(render_frames("captions", params, style, W, H, tl.fps, dur, root / key))))
    return out


def prerender_frames(tl: Timeline, assets: dict[str, MediaInfo]) -> None:
    """Toate cadrele din Chromium ale montajului (blocuri de motion + subtitrări de creator), randate deodată, în
    paralel (motion.render_many). Mereu la rezoluția timeline-ului: preview-ul le micșorează în ffmpeg, deci
    preview-ul și finalul folosesc același cache (după un preview, finalul nu mai randează nimic în Chromium)."""
    from .motion import render_many

    jobs: list = []
    if tl.motion:
        motion_frames(tl, assets, tl.width, tl.height, jobs)
    if tl.caption_engine == "motion" and tl.captions:
        caption_frames(tl, tl.width, tl.height, jobs)
    if jobs:
        render_many(jobs)


@functools.lru_cache(maxsize=1)
def placebo_ok() -> bool:
    """libplacebo (Vulkan) merge pe mașina asta? VEDIT_TONEMAP=mobius îl ocolește, =placebo îl cere."""
    want = os.environ.get("VEDIT_TONEMAP", "auto").lower()
    if want == "mobius":
        return False
    try:
        r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=c=gray:s=64x64:d=0.04", "-vf",
                            "libplacebo=colorspace=bt709:color_primaries=bt709:color_trc=bt709:format=yuv420p",
                            "-frames:v", "1", "-f", "null", "-"], capture_output=True, timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@functools.lru_cache(maxsize=256)
def has_dovi(path: str) -> bool:
    """Filmarea are metadate Dolby Vision (iPhone 12+ cu HDR: profil 8.4)? Doar pe ele trecem prin libplacebo:
    acolo metadatele spun cum arată imaginea în SDR. Un HLG generic (sau sintetic) rămâne pe zscale + mobius."""
    from .ff import ffprobe_bin
    fp = ffprobe_bin()
    if not fp:
        return False
    try:
        r = subprocess.run([fp, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream_side_data=side_data_type",
                            "-of", "csv=p=0", path], capture_output=True, text=True, timeout=30)
        return "dovi" in r.stdout.lower() or "dolby vision" in r.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return False


@functools.lru_cache(maxsize=512)
def untagged(path: str) -> bool:
    """Imaginea e YUV, dar fișierul nu spune matricea (capturi de ecran, exporturi web)? Montajul o tratează ca
    BT.709; fără etichetă, ffmpeg o citește ca BT.601 de îndată ce un filtru cere RGB (LUT, noduri): culorile sar."""
    try:
        r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", path], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    m = re.search(r"Video: .*?\b(yuvj?a?4\w+|nv\d+\w*|p0\d+\w*)(?:\(([^)]*)\))?", r.stderr.decode(errors="replace"))
    if not m:
        return False
    return not any(re.match(r"(bt|smpte|fcc|ycgco|ycocg|ictcp|gbr)", x.strip()) for x in (m.group(2) or "").split(","))


def tonemap(m: MediaInfo | None) -> str:
    """HDR (HLG de pe iPhone, PQ) -> SDR BT.709, înainte de orice altceva. Fără asta clipul iese spălat și gri.

    Cu libplacebo (Vulkan): BT.2390 + metadatele Dolby Vision ale iPhone-ului (profil 8.4). Pe filmările de
    telefon, mobius pe HLG scoate în evidență marginea albă pe care procesarea HDR a telefonului o lasă în jurul
    oamenilor (măsurat pe Vlad, 2 nov 2026: „par îngeri”); BT.2390 o lasă aproape invizibilă. Fără Vulkan, mobius."""
    if m is None or not m.hdr:
        # scale explicit, nu setparams: cu -ss/-t ffmpeg pune conversia automată la RGB ÎNAINTEA etichetei
        return "scale=in_color_matrix=bt709:out_color_matrix=bt709," if m is not None and m.has_video and untagged(m.path) else ""
    if has_dovi(m.path) and placebo_ok():
        return ("libplacebo=tonemapping=bt.2390:colorspace=bt709:color_primaries=bt709:color_trc=bt709:"
                "range=tv:format=yuv420p,")
    prim = "bt2020" if m.primaries in ("", "bt2020") else m.primaries
    return (f"zscale=tin={m.transfer}:pin={prim}:min=bt2020nc:t=linear:npl=203,format=gbrpf32le,"
            "zscale=p=bt709,tonemap=tonemap=mobius:param=0.8:desat=0,"
            "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")


def input_lut(tl: Timeline, asset: str) -> str:
    """LUT-ul de intrare al unui material log (color_input), înaintea oricărui grading."""
    p = tl.inputs.get(asset)
    if p and os.path.exists(p):
        return "lut3d=file='" + p.replace("\\", "/").replace(":", r"\:").replace("'", r"\'") + "':interp=tetrahedral,"
    return ""


def _lut(tl: Timeline, asset: str) -> str:
    m, inp = ASSETS.get().get(asset), input_lut(tl, asset)
    tm = tonemap(m) + inp
    grade = tl.grades.get(asset)
    if grade and os.path.exists(grade.lut):
        lut = grade.lut.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        tm += f"lut3d=file='{lut}':interp=tetrahedral,"
    elif not inp:
        return tm
    # LUT-ul lasă imaginea RGB; la o sursă fără etichetă ffmpeg s-ar întoarce în YUV cu BT.601
    back = m is not None and not m.hdr and m.has_video and untagged(m.path)
    return tm + ("scale=out_color_matrix=bt709:out_range=tv,format=yuv444p10le," if back else "")


def _frame(tl: Timeline, c: Clip, m: MediaInfo, W: int, H: int, pix: str = "") -> str:
    """Încadrarea (crop/pad) + zoom animat, fără culoare: aceeași pentru imagine și pentru masca persoanei.
    `pix` (imaginea: yuv420p) = formatul în care se mărește: după un LUT imaginea e RGB, iar mărirea în RGB la
    cadrul întreg costă mult; conversia vine după crop (exact și pe x impar), înainte de scale."""
    if tl.fill == "crop":
        # fereastra pe aspectul timeline-ului: preview-ul și finalul au exact aceeași încadrare
        cw, ch, x, y = crop_box(m.width, m.height, tl.width, tl.height, c)
        fit = f"crop={cw}:{ch}:{x}:{y},{f'format={pix},' if pix else ''}scale={W}:{H}"
    else:  # pad (și geometria lui „blur”: imaginea întreagă, centrată)
        fit = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
    return fit + _zoom_anim(c, W, H)


def fit_filter(tl: Timeline, c: Clip, m: MediaInfo, W: int, H: int, media=None) -> str:
    """Grading + încadrare (crop/pad) + zoom animat + efecte, pentru un clip cu o singură imagine.
    `m` e media unghiului afișat (c.angle sau c.asset)."""
    return _lut(tl, c.angle or c.asset) + _frame(tl, c, m, W, H, "yuv420p") + _fx(c, W, H, tl.fps, media)


def with_bookends(tl: Timeline, assets: dict[str, MediaInfo]) -> tuple[Timeline, float]:
    """Intro/outro din brand, lipite la randare ca clipuri V1 înainte/după montaj.

    Nu le punem în timeline-ul editabil: tăieturile, captions, B-roll-ul și beat-urile rămân în timpul
    montajului. Aici tot ce e pe timeline se decalează cu durata intro-ului. Returnează (timeline, decalaj)."""
    b = tl.brand
    if not (b.intro or b.outro):
        return tl, 0.0
    out = tl.model_copy(deep=True)
    off = 0.0
    if b.intro:
        m = assets[b.intro]
        off = round(b.intro_dur or m.duration, 3)
        if out.clips:
            out.clips[0].transition = None
        out.clips.insert(0, Clip(id="_intro", asset=b.intro, src_in=0, src_out=off))
        for x in [*out.captions, *out.texts]:
            x.start, x.end = x.start + off, x.end + off
        for x in [*out.broll, *out.overlays, *out.audio]:
            x.start += off
        for g in out.graphics:
            g.start, g.end = g.start + off, g.end + off
        for g in out.motion:
            g.start, g.end = g.start + off, g.end + off
        for s in out.sfx:
            s.at += off
        for bf in out.beat_fx:
            bf.start, bf.end, bf.offset = bf.start + off, bf.end + off, bf.offset + off
    if b.outro:
        m = assets[b.outro]
        out.clips.append(Clip(id="_outro", asset=b.outro, src_in=0, src_out=round(b.outro_dur or m.duration, 3)))
    return out, off


def _track_db(tl: Timeline, track: str, db: float) -> str:
    g = _fader(tl, track)
    return "0" if g is None else f"{db + g:g}dB"


def _adjustment(tl, b, k, dur, W, H, filters, vlabel, assets, add_input) -> str:
    """Adjustment Clip: bucata de montaj de dedesubt trece prin efectele, culoarea și transformarea lui."""
    from .nodes import compile_graph, serial

    def media(aid, offset):
        am = assets[aid]
        return f"{add_input(media_path(tl, aid, am), offset % max(am.duration, 0.04), dur + 0.2, pre=['-stream_loop', '-1'])}:v"

    kw = dict(fps=tl.fps, src0=b.src_in, rate=1.0, media=media, dur=dur + .2)
    fx = (compile_graph(serial(b.ofx), f"j{k}_", W, H, **kw) if b.ofx else "") + compile_graph(b.nodes, f"jn{k}_", W, H, **kw)
    if not fx and not _xf_on(b.look):
        return vlabel
    filters += [f"[{vlabel}]split[j0{k}][j1{k}]",
                f"[j1{k}]trim={b.start:.3f}:{b.start + dur:.3f},setpts=PTS-STARTPTS{fx},setsar=1,format=yuv420p[j2{k}]"]
    lab = f"j2{k}"
    if _xf_on(b.look):
        filters += xform.chain(*b.look.live(), f"jx{k}", W, H, tl.fps, b.src_in, 1.0, lab, f"j3{k}")
        lab = f"j3{k}"
    filters += [f"[{lab}]setpts=PTS-STARTPTS+{b.start:.3f}/TB[j4{k}]",
                f"[j0{k}][j4{k}]overlay=format=auto:eof_action=pass:enable='between(t,{b.start:.3f},{b.start + dur - 0.001:.3f})',format=yuv420p[jo{k}]"]
    return f"jo{k}"


def _track_fx(tl: Timeline, track: str, lab: str, filters: list[str]) -> str:
    """EQ și Dynamics pe o pistă întreagă, apoi faderul ei (vezi `_fader`)."""
    fx = trackfx.chain(tl.mix.get(track))
    if not fx:
        return lab
    g = tl.gain(track)
    filters.append(f"[{lab}]{fx},volume={'0' if g is None else f'{g:g}dB'}[{lab}fx]")
    return f"{lab}fx"


def _fader(tl: Timeline, track: str) -> float | None:
    """Volumul pistei de pus pe fiecare clip; 0 când pista are efecte (atunci faderul vine după ele)."""
    return 0.0 if trackfx.chain(tl.mix.get(track)) else tl.gain(track)


def _broll_free(tl, b, k, m, bi, dur, W, H, margin, filters, vlabel, assets, add_input) -> str:
    """Un clip V2 cu transformare, efecte sau mod de amestec: întâi un cadru întreg cu alfa, apoi se mișcă ca un clip V1."""
    from .nodes import compile_graph, serial

    if b.mode == "pip":                                # poziția din colț devine punctul de plecare al transformării
        w = _even(W * b.pip_scale)
        h = min(H, _even(w * m.height / max(m.width, 1)))
        x = {"tl": margin, "bl": margin, "left": margin, "center": (W - w) // 2}.get(b.pip_pos, W - w - margin)
        y = {"tl": margin, "tr": margin, "bl": H - h - margin, "br": H - h - margin}.get(b.pip_pos, (H - h) // 2)
        fit, place = f"scale={w}:{h}", f",pad={W}:{H}:{x}:{y}:color=black@0"
    else:
        cw, ch, cx, cy = crop_box(m.width, m.height, tl.width, tl.height, b)
        w, h, fit, place = W, H, f"crop={cw}:{ch}:{cx}:{cy},scale={W}:{H}", ""

    def media(aid, offset):
        am = assets[aid]
        return f"{add_input(media_path(tl, aid, am), offset % max(am.duration, 0.04), dur + 0.2, pre=['-stream_loop', '-1'])}:v"

    fx = compile_graph(serial(b.ofx), f"b{k}_", w, h, fps=tl.fps, src0=b.src_in, rate=1.0, media=media, dur=dur + .2) if b.ofx else ""
    if b.nodes:
        fx += compile_graph(b.nodes, f"bn{k}_", w, h, fps=tl.fps, src0=b.src_in, rate=1.0, media=media, dur=dur + .2)
    key = f",format=yuva420p,colorkey=0x{b.chroma.lstrip('#')}:0.32:0.08" if b.chroma else ""
    filters.append(f"[{bi}:v]setpts=PTS-STARTPTS,{_lut(tl, b.asset)}{fit},setsar=1,fps={tl.fps:g},format=yuv420p{fx}{key},format=yuva444p{place}[bq{k}]")
    lab = f"bq{k}"
    if _xf_on(b.look):
        filters.append(f"[bq{k}]split[bqa{k}][bqb{k}]")
        filters.append(f"[bqb{k}]alphaextract[bqm{k}]")
        filters += xform.chain(*b.look.live(), f"bx{k}", W, H, tl.fps, b.src_in, 1.0, f"bqa{k}", f"bxa{k}", matte=f"bqm{k}")
        lab = f"bxa{k}"
    en = f"enable='between(t,{b.start:.3f},{b.start + dur - 0.001:.3f})'"
    if b.blend == "normal":
        filters.append(f"[{lab}]setpts=PTS-STARTPTS+{b.start:.3f}/TB[b{k}]")
        filters.append(f"[{vlabel}][b{k}]overlay=format=auto:eof_action=pass:{en}[o{k}]")
        return f"o{k}"
    # amestec: rezultatul blend-ului se pune peste montaj prin alfa stratului
    filters += [f"[{lab}]setpts=PTS-STARTPTS+{b.start:.3f}/TB,split[bl{k}][bk{k}]", f"[bk{k}]alphaextract[ba{k}]",
                f"[{vlabel}]split[v0{k}][v1{k}]", f"[v1{k}]trim={b.start:.3f}:{b.start + dur:.3f},format=gbrp[v2{k}]", f"[bl{k}]format=gbrp[bg{k}]",
                f"[v2{k}][bg{k}]blend=all_mode={b.blend}:shortest=1[bz{k}]", f"[bz{k}][ba{k}]alphamerge=shortest=1,format=yuva444p[by{k}]",
                f"[v0{k}][by{k}]overlay=format=auto:eof_action=pass:{en}[o{k}]"]
    return f"o{k}"


def build_command(tl: Timeline, assets: dict[str, MediaInfo], out_path: str, *,
                  preview: bool = False, workdir: str | None = None, solo: dict[str, str] | None = None,
                  video_only: bool = False) -> tuple[list[str], str]:
    """`solo`: id clip -> imaginea lui deja randată (clip_cache); `video_only`: fără sunet, encoderul intermediar
    (pentru imaginea unui singur clip, vezi clip_cache)."""
    solo = solo or {}
    ASSETS.set(assets)  # pentru _lut: ce surse sunt HDR
    if not tl.clips:
        raise ValueError("timeline-ul e gol")
    # un clip mai scurt decât un cadru nu produce niciun cadru, iar concat l-ar aștepta la nesfârșit
    frame = 1.0 / max(tl.fps, 1.0)
    if any(c.duration < frame for c in tl.clips):
        tl = tl.model_copy(deep=True)
        tl.clips = [c for c in tl.clips if c.duration >= frame]
        if not tl.clips:
            raise ValueError("timeline-ul are doar clipuri mai scurte decât un cadru")
    main_dur = tl.duration
    tl = tl.seen()                                       # pistele stinse din capul timeline-ului
    if not tl.shown("V1"):
        tl = tl.model_copy(update={"clips": [c.model_copy(update={"off": True}) for c in tl.clips]})
    tl, off = with_bookends(tl, assets)
    workdir = workdir or tempfile.mkdtemp(prefix="vedit_")
    W, H = tl.width, tl.height
    if preview:  # 540p rapid
        f = 540 / min(W, H)
        W, H = _even(W * f), _even(H * f)

    args: list[str] = ["-y"]
    filters: list[str] = []
    n_in = 0

    def add_input(path: str, ss: float | None = None, t: float | None = None, pre: list[str] | None = None) -> int:
        nonlocal args, n_in
        args += (pre or []) + (["-ss", f"{ss:.3f}"] if ss is not None else []) + \
            (["-t", f"{t:.3f}"] if t is not None else []) + ["-i", path]
        n_in += 1
        return n_in - 1

    def precrop(c: Clip, vm) -> tuple[int, int, int, int] | None:
        """Fereastra clipului pe sursă, când din ea rămâne mult mai puțin (16:9 -> 9:16 păstrează ~32%). Tăiată
        prima, LUT-ul, retușul, claritatea și denoise lucrează doar pe pixelii care se văd: de ~3 ori mai repede."""
        if tl.fill != "crop" or not vm.width or not vm.height:
            return None
        cw, ch, x, y = crop_box(vm.width, vm.height, tl.width, tl.height, c)
        if cw * ch >= 0.8 * vm.width * vm.height:
            return None
        # pe yuv420p crop rotunjește x/y la par: tăiem pe margini pare, cu un pixel în plus unde trebuie, iar
        # fereastra exactă (x impar) rămâne pentru crop-ul de după LUT, ca înainte (imaginea nu se mută)
        x0, y0 = x // 2 * 2, y // 2 * 2
        w, h = min(_even(x + cw - x0 + 1) if x % 2 else cw, vm.width - x0), \
            min(_even(y + ch - y0 + 1) if y % 2 else ch, vm.height - y0)
        pc = (w, h, x0, y0, x - x0, y - y0)
        # garanția: pe fereastră, încadrarea dă exact aceeași bucată din sursă; altfel fără precrop
        return pc if crop_box(w, h, tl.width, tl.height, cropped(c, vm, pc)[0]) == (cw, ch, x - x0, y - y0) else None

    def cropped(c: Clip, vm, pc):
        """Clipul și sursa văzute după precrop: fereastra rămasă devine sursa, cu aceeași fereastră exactă."""
        if not pc:
            return c, vm
        w, h, _, _, dx, dy = pc
        cw, ch, _, _ = crop_box(vm.width, vm.height, tl.width, tl.height, c)
        # centrul pentru care crop_box pe fereastra (w, h) pune crop-ul exact la (dx, dy)
        crop = Crop(cx=(dx + cw / 2 + 0.25) / w, cy=(dy + ch / 2 + 0.25) / h)
        return c.model_copy(update={"crop": crop}), vm.model_copy(update={"width": w, "height": h})

    def hide(tag: str, c: Clip, aid: str, vm, vi: int, t_in: float, src_d: float, pc=None) -> str:
        """Sursa clipului cu zonele / fețele ascunse (Clip.privacy), la rezoluția sursei (sau a ferestrei `pc` din
        precrop). Întoarce eticheta."""
        pv = c.privacy
        has_pv = bool(pv and (pv.boxes or pv.faces))
        cut = f"crop={pc[0]}:{pc[1]}:{pc[2]}:{pc[3]}," if pc else ""
        if not has_pv and not c.retouch and not c.denoise and not c.sharpen:
            if not pc:
                return f"[{vi}:v]"
            filters.append(f"[{vi}:v]{cut[:-1]}[hs{tag}]")
            return f"[hs{tag}]"
        fw, fh = vm.width, vm.height          # cadrul întreg: de el depind tăriile (blur, netezire)
        sw, sh = (pc[0], pc[1]) if pc else (fw, fh)
        ox, oy = (pc[2], pc[3]) if pc else (0, 0)
        mfit = f"scale={fw}:{fh},{cut[:-1]}" if pc else f"scale={sw}:{sh}"  # măștile: aceeași fereastră
        cur = f"hs{tag}"
        filters.append(f"[{vi}:v]setpts=PTS-STARTPTS,{cut}format=yuv420p[{cur}]")
        if c.denoise:  # întâi zgomotul (altfel netezirea și claritatea îl amplifică)
            dn = {"light": "hqdn3d=2:1.5:3:2.5", "medium": "hqdn3d=4:3:6:4.5",
                  "strong": "nlmeans=s=3.5:p=7:r=11"}[c.denoise]
            filters.append(f"[{cur}]{dn}[dn{tag}]")
            cur = f"dn{tag}"
        if c.retouch > 0:  # piele: netezire care păstrează marginile, doar pe fețe, dozată de masca înmulțită
            if aid not in tl.skin_masks or not os.path.exists(tl.skin_masks[aid]):
                raise ValueError(f"lipsește masca fețelor pentru {aid}: rulează retouch pe {c.id}")
            mi = add_input(os.path.abspath(tl.skin_masks[aid]), t_in, src_d)
            sig = max(2.0, min(fw, fh) * 0.008)
            filters.append(f"[{cur}]split[rk{tag}][rb{tag}]")
            sr = f"sigmaR={0.06 + 0.08 * c.retouch:.3f}"
            if fw * fh > 1280 * 720:  # la jumătate de rezoluție bilateral e mult mai ieftin, iar pe piele nu se vede diferența
                filters.append(f"[rb{tag}]scale={sw // 4 * 2}:{sh // 4 * 2}:flags=area,bilateral=sigmaS={sig / 2:.1f}:{sr},"
                               f"scale={sw}:{sh}:flags=bicubic[rbb{tag}]")
            else:
                filters.append(f"[rb{tag}]bilateral=sigmaS={sig:.1f}:{sr}[rbb{tag}]")
            # masca pielii e mică și moale (320x180): o tăiem la rezoluția ei, nu după ce o mărim la cadrul întreg
            skin = (f"crop=iw*{sw / fw:.6f}:ih*{sh / fh:.6f}:iw*{ox / fw:.6f}:ih*{oy / fh:.6f},scale={sw}:{sh}"
                    if pc else mfit)
            filters.append(f"[{mi}:v]setpts=PTS-STARTPTS,{skin},format=gray,"
                           f"lut=y='val*{min(max(c.retouch, 0), 1) * 0.85:.3f}'[rm{tag}]")
            filters.append(f"[rbb{tag}][rm{tag}]alphamerge[ra{tag}]")
            filters.append(f"[rk{tag}][ra{tag}]overlay=format=auto[rf{tag}]")
            cur = f"rf{tag}"
        if c.sharpen > 0:
            filters.append(f"[{cur}]cas=strength={min(max(c.sharpen, 0), 1) * 0.7:.3f}[sp{tag}]")
            cur = f"sp{tag}"
        if not has_pv:
            return f"[{cur}]"
        if pv.style == "pixel":
            def hid(w, h):
                return f"scale={max(2, w // 16)}:{max(2, h // 16)}:flags=area,scale={w}:{h}:flags=neighbor"
        else:
            def hid(w, h):
                return f"gblur=sigma={max(6.0, min(w, h) * 0.12 if w < sw else min(fw, fh) * 0.03):.1f}"
        if pv.faces:
            if aid not in tl.face_masks or not os.path.exists(tl.face_masks[aid]):
                raise ValueError(f"lipsește masca fețelor pentru {aid}: rulează blur_faces pe {c.id}")
            mi = add_input(os.path.abspath(tl.face_masks[aid]), t_in, src_d)
            filters.append(f"[{cur}]split[hk{tag}][hb{tag}]")
            filters.append(f"[hb{tag}]{hid(sw, sh)}[hbb{tag}]")
            filters.append(f"[{mi}:v]setpts=PTS-STARTPTS,{mfit},format=gray[hm{tag}]")
            filters.append(f"[hbb{tag}][hm{tag}]alphamerge[ha{tag}]")
            filters.append(f"[hk{tag}][ha{tag}]overlay=format=auto[hf{tag}]")
            cur = f"hf{tag}"
        for j, b in enumerate(pv.boxes):
            # zona e dată pe cadrul întreg; după precrop rămâne doar partea ei din fereastră
            x0, y0 = max(b.x * fw - ox, 0), max(b.y * fh - oy, 0)
            x1, y1 = min((b.x + b.w) * fw - ox, sw), min((b.y + b.h) * fh - oy, sh)
            if x1 - x0 < 2 or y1 - y0 < 2:
                continue
            w, h = max(2, int(x1 - x0) // 2 * 2), max(2, int(y1 - y0) // 2 * 2)
            x, y = min(int(x0), sw - w), min(int(y0), sh - h)
            filters.append(f"[{cur}]split[hx{tag}_{j}][hy{tag}_{j}]")
            filters.append(f"[hy{tag}_{j}]crop={w}:{h}:{x}:{y},{hid(w, h)}[hz{tag}_{j}]")
            filters.append(f"[hx{tag}_{j}][hz{tag}_{j}]overlay={x}:{y}[hb{tag}_{j}]")
            cur = f"hb{tag}_{j}"
        return f"[{cur}]"

    for k, c in enumerate(tl.clips):
        m = assets[c.asset]
        d, src_d = c.duration, c.src_out - c.src_in

        def media(aid: str, offset: float, c=c) -> str:
            """Nodul „media”: alt fișier din proiect ca intrare (în buclă), cât durează clipul."""
            if aid not in assets or not assets[aid].has_video:
                raise ValueError(f"nodul media de pe {c.id}: {aid} nu e un fișier video din proiect")
            am = assets[aid]
            return f"{add_input(media_path(tl, aid, am), offset % max(am.duration, 0.04), c.body + 0.2, pre=['-stream_loop', '-1'])}:v"

        speed = _setpts(c)
        hold = f",tpad=stop_mode=clone:stop_duration={c.freeze:.3f}" if c.freeze > 0 else ""
        moved = _xf_on(c.look) and c.id not in solo
        vout = f"vxf{k}" if moved else f"v{k}"          # înaintea transformării din Inspector, dacă are
        vfin = f"vraw{k}" if c.animate else vout
        tail = f"setsar=1,fps={tl.fps:g}{hold},format=yuv420p,settb=AVTB[{vfin}]"
        vi = None
        if c.id in solo:  # imaginea clipului e deja randată (cache pe clip): doar o citim
            ii = add_input(solo[c.id])
            filters.append(f"[{ii}:v]setpts=PTS-STARTPTS{f',scale={W}:{H}' if preview else ''},setsar=1,"
                           f"fps={tl.fps:g},format=yuv420p,settb=AVTB[v{k}]")
        elif c.split:  # două unghiuri în același cadru: sus/jos sau stânga/dreapta
            sp = c.split
            pw, ph = (W, _even(H / 2)) if sp.mode == "stack" else (_even(W / 2), H)
            lw, lh = (tl.width, tl.height / 2) if sp.mode == "stack" else (tl.width / 2, tl.height)
            panes = []
            for j, (aid, crop) in enumerate(zip(sp.angles, sp.crops)):
                am = assets[aid]
                idx = add_input(media_path(tl, aid, am), tl.angle_time(c, aid, c.src_in), src_d)
                cw, ch, x, y = crop_box(am.width, am.height, round(lw), round(lh), crop)
                filters.append(f"[{idx}:v]{speed}{_lut(tl, aid)}crop={cw}:{ch}:{x}:{y},scale={pw}:{ph},setsar=1[sp{k}_{j}]")
                panes.append(f"[sp{k}_{j}]")
            stack = "vstack" if sp.mode == "stack" else "hstack"
            filters.append(f"{''.join(panes)}{stack}=inputs=2,scale={W}:{H}{_fx(c, W, H, tl.fps, media)},{tail}")
        else:
            aid = c.angle or c.asset
            vm = assets[aid]
            t_in = tl.angle_time(c, aid, c.src_in)
            vi = add_input(media_path(tl, aid, vm), t_in, src_d)
            wide = wide_subject(tl, c, vm, W, H)
            pc = None if wide else precrop(c, vm)
            src = hide(str(k), c, aid, vm, vi, t_in, src_d, pc)
            fc, fvm = cropped(c, vm, pc)
            mcut = f"crop={pc[0]}:{pc[1]}:{pc[2]}:{pc[3]}," if pc else ""
            if c.bg:  # persoana decupată (masca din segment.py) peste fundalul ales
                if aid not in tl.mattes or not os.path.exists(tl.mattes[aid]):
                    raise ValueError(f"lipsește masca persoanei pentru {aid}: rulează background pe {c.id}")
                mi = add_input(os.path.abspath(tl.mattes[aid]), t_in, src_d)
                frame = wide or _frame(tl, fc, fvm, W, H)
                fgf = wide_subject(tl, c, vm, W, H, "yuv420p") or _frame(tl, fc, fvm, W, H, "yuv420p")
                filters.append(f"{src}{speed}{_lut(tl, aid)}{fgf},setsar=1,fps={tl.fps:g},format=yuv420p[fg{k}]")
                filters.append(f"[{mi}:v]{speed}scale={vm.width}:{vm.height},{mcut}{frame},fps={tl.fps:g},format=gray[mk{k}]")
                if c.bg.mode in ("blur", "bw", "dim"):
                    look = {"blur": f"gblur=sigma={min(W, H) * 0.03:.1f}",
                            "bw": "hue=s=0,eq=contrast=1.08",
                            "dim": f"eq=brightness=-0.16:saturation=0.55,gblur=sigma={min(W, H) * 0.008:.1f}"}
                    filters.append(f"[fg{k}]split[fgs{k}][bgs{k}]")
                    filters.append(f"[bgs{k}]{look[c.bg.mode]}[bg{k}]")
                    fg = f"fgs{k}"
                elif c.bg.mode in ("color", "silhouette"):
                    col = c.bg.value or ("#FFFFFF" if c.bg.mode == "silhouette" else "#101010")
                    ci = add_input(f"color=c=0x{col.lstrip('#')}:s={W}x{H}:r={tl.fps:g}", t=c.body,
                                   pre=["-f", "lavfi"])
                    filters.append(f"[{ci}:v]setsar=1,format=yuv420p[bg{k}]")
                    fg = f"fg{k}"
                    if c.bg.mode == "silhouette":  # persoana devine o formă neagră plină
                        filters.append(f"[fg{k}]lutrgb=r=0:g=0:b=0[fgk{k}]")
                        fg = f"fgk{k}"
                elif c.bg.mode == "studio":
                    png = os.path.join(workdir, f"studio_{k}.png")
                    studio_png(png, W, H, c.bg.value or "#E9E7E3")
                    si = add_input(png, pre=["-loop", "1", "-framerate", f"{tl.fps:g}"], t=c.body)
                    filters.append(f"[{si}:v]setsar=1,format=yuv420p[bg{k}]")
                    fg = f"fg{k}"
                else:
                    bm = assets[c.bg.value]
                    bi = add_input(media_path(tl, c.bg.value, bm), 0.0, c.body, pre=["-stream_loop", "-1"])
                    bw, bh, bx, by = crop_box(bm.width, bm.height, tl.width, tl.height, Crop())
                    filters.append(f"[{bi}:v]setpts=PTS-STARTPTS,{_lut(tl, c.bg.value)}crop={bw}:{bh}:{bx}:{by},"
                                   f"scale={W}:{H},setsar=1,fps={tl.fps:g},format=yuv420p[bg{k}]")
                    fg = f"fg{k}"
                filters.append(f"[{fg}][mk{k}]alphamerge[fa{k}]")
                b = c.bg
                xf, foot = subject_xform(c, W, H, tl.fps, bool(wide))
                if b.mode in ("studio", "color") or xf:
                    filters.append(f"[fa{k}]{xf or 'null'},split[fpz{k}][fs{k}]")
                    if b.mode in ("studio", "color"):
                        # umbra de contact: silueta turtită la 7% din înălțime, încețoșată, cu linia picioarelor
                        # (rândul foot din cadru = rândul foot*0.07 din bandă) chiar sub picioare
                        band = max(2, int(H * 0.07) // 2 * 2)
                        filters.append(f"[fs{k}]alphaextract,scale={W}:{band},gblur=sigma={min(W, H) * 0.02:.1f},"
                                       f"lut=y='val*0.55',split[sm{k}][sk{k}]")
                        filters.append(f"[sk{k}]lut=y=0,format=yuv420p[sb{k}]")
                        filters.append(f"[sb{k}][sm{k}]alphamerge[sh{k}]")
                        filters.append(f"[bg{k}][sh{k}]overlay=x=0:y='{foot}*(1-{band / H:.4f})+{H * 0.008:.1f}'"
                                       f":format=auto:shortest=1[bgs{k}]")
                        base = f"bgs{k}"
                    else:
                        filters.append(f"[fs{k}]nullsink")
                        base = f"bg{k}"
                    filters.append(f"[{base}][fpz{k}]overlay=format=auto:shortest=1{_fx(c, W, H, tl.fps, media)},{tail}")
                else:
                    filters.append(f"[bg{k}][fa{k}]overlay=format=auto:shortest=1{_fx(c, W, H, tl.fps, media)},{tail}")
            elif tl.fill == "blur":  # clipul întreg în mijloc, peste o copie a lui mărită și încețoșată
                filters.append(f"{src}{speed}{_lut(tl, aid)}split[bfa{k}][bfb{k}]")
                filters.append(f"[bfa{k}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                               f"gblur=sigma={min(W, H) * 0.04:.1f},eq=brightness=-0.06[bfg{k}]")
                filters.append(f"[bfb{k}]scale={W}:{H}:force_original_aspect_ratio=decrease[bff{k}]")
                filters.append(f"[bfg{k}][bff{k}]overlay=(W-w)/2:(H-h)/2{_zoom_anim(c, W, H)}{_fx(c, W, H, tl.fps, media)},{tail}")
            else:
                filters.append(f"{src}{speed}{fit_filter(tl, fc, fvm, W, H, media)},{tail}")
        if c.animate:  # compoziție liberă: clipul devine un strat care se mișcă peste fundal negru
            filters += [f.replace(f"[v{k}]", f"[{vout}]") for f in _animate_stage(c, k, W, H, tl.fps, add_input)]
        if moved:
            filters += _xf_stage(c, k, W, H, tl.fps, vout, f"v{k}")
        if c.off:                                      # clip dezactivat: negru, cu aceeași durată
            filters = [f[:-len(f"[v{k}]")] + f"[von{k}]" if f.endswith(f"[v{k}]") else f for f in filters]
            filters.append(f"[von{k}]lutyuv=y=16:u=128:v=128[v{k}]")
        # sunetul vine mereu din c.asset (sursa de timp); cu alt unghi, e o intrare separată
        if m.has_audio:
            voice = tl.voice.get(c.asset)
            if voice and os.path.exists(voice):  # vocea separată (voice_isolate): același timp ca sursa
                ai = f"{add_input(os.path.abspath(voice), c.src_in, src_d)}:a"
            else:
                ai = f"{vi}:a" if vi is not None and not c.angle else \
                    f"{add_input(media_path(tl, c.asset, m), c.src_in, src_d)}:a"
            # la ramp sunetul merge cu viteza medie (aceeași durată); rampele stau de obicei pe muzică, cu clipul mut
            avg = (c.src_out - c.src_in) / c.body if c.ramp() else c.speed
            tempo = _atempo(avg) if abs(avg - 1) > 1e-6 else ""
            pad = f"apad=pad_dur={c.freeze:.3f}," if c.freeze > 0 else ""
        else:
            ai = f"{add_input('anullsrc=r=48000:cl=stereo', t=d, pre=['-f', 'lavfi'])}:a"
            tempo = pad = ""
        fade = min(0.01, d / 4)
        f_in, f_out = min(max(c.fade_in, fade), d), min(max(c.fade_out, fade), d)
        g, vol = _fader(tl, "A1"), _db_expr(c)
        if g is None:
            vol = "0"
        elif g:
            vol += f",volume={g:g}dB"
        if c.pan:                                      # balans: canalul opus se stinge
            vol += f",pan=stereo|c0={min(1, 1 - c.pan):.3f}*c0|c1={min(1, 1 + c.pan):.3f}*c1"
        filters.append(
            f"[{ai}]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS,"
            f"{_audio_fx(tl, c.asset)}{tempo}{pad}atrim=0:{d:.3f},volume={vol},"
            f"afade=t=in:d={f_in:.3f},afade=t=out:st={max(d - f_out, 0):.3f}:d={f_out:.3f}[a{k}]"
        )
    filters += _join(tl, W)

    vlabel = "vc"
    for j, bf in enumerate(tl.beat_fx):  # pulsuri pe beat, pe imaginea lipită (sub grafice și text)
        filters.append(f"[{vlabel}]{_beat_filter(bf, W, H, tl.fps)}[vbf{j}]")
        vlabel = f"vbf{j}"
    leaks = [(k, c.transition) for k, c in enumerate(tl.clips) if c.transition and c.transition.type == "lightleak"]
    if leaks:  # light leak: pete de lumină randate în Chromium (bloc intern), peste fereastra tranziției
        from pathlib import Path as _P

        from .motion import render_frames
        from .motion.engine import MotionError, cache_key, chrome_bin

        root = _P(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".motion"
        starts_ = tl.starts()
        for j, (k, tr) in enumerate(leaks):
            dur = round(max(0.6, tr.duration * 2.4), 3)
            t0 = max(0.0, starts_[k] + tr.duration / 2 - dur / 2)
            key = cache_key("light_leak", {}, {}, W, H, tl.fps, dur, {})
            try:
                chrome_bin()
                d = render_frames("light_leak", {}, {}, W, H, tl.fps, dur, root / key)
            except MotionError:                          # calculator fără Chrome: aceeași lumină caldă, desenată aici
                d = _leak_frames(root / f"{key}_np", W, H, tl.fps, dur)
            li = add_input(os.path.join(str(d), "%05d.png"), pre=["-framerate", f"{tl.fps:g}", "-start_number", "0"])
            filters.append(f"[{li}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB[lk{j}]")
            filters.append(f"[{vlabel}][lk{j}]overlay=format=auto:eof_action=pass:"
                           f"enable='between(t,{t0:.3f},{t0 + dur - 0.001:.3f})'[vlk{j}]")
            vlabel = f"vlk{j}"
    # ---- pistele V2, V3... (B-roll): overlay la timpul lui, de jos în sus; sunetul rămâne cel de pe V1
    low = tl.under()                                     # titluri care au un clip deasupra lor
    hidden = {x.id for rows in low.values() for x in rows}

    def low_titles(n):
        nonlocal vlabel
        with open(os.path.join(workdir, f"titles_{n}.ass"), "w", encoding="utf-8") as fh:
            fh.write(to_ass(tl.model_copy(update={"captions": [], "texts": low[n]})))
        filters.append(f"[{vlabel}]ass=filename=titles_{n}.ass:fontsdir={fonts_dir(tl, workdir)}[vt{n}]")
        vlabel = f"vt{n}"

    done_low: set[int] = set()
    for k, b in enumerate(tl.stack()):
        for n in sorted(q for q in low if q < b.track and q not in done_low):
            low_titles(n)
            done_low.add(n)
        if b.start >= off + main_dur - 0.04:
            continue
        if b.adjust:
            vlabel = _adjustment(tl, b, k, min(b.duration, off + main_dur - b.start), W, H, filters, vlabel, assets, add_input)
            continue
        m = assets[b.asset]
        dur = min(b.duration, off + main_dur - b.start)
        bi = add_input(media_path(tl, b.asset, m), b.src_in, dur)
        margin = _even(min(W, H) * 0.04)
        if (_xf_on(b.look) or b.ofx or b.nodes or b.blend != "normal") and not b.frame:
            vlabel = _broll_free(tl, b, k, m, bi, dur, W, H, margin, filters, vlabel, assets, add_input)
            continue
        if b.frame:  # fereastră cu ramă (colțuri rotunde / telefon / laptop), umbră și alunecare la intrare
            from . import layouts

            g = layouts.geometry(b.frame, W, H, b.pip_scale, m.width / max(m.height, 1))
            fa = layouts.assets(b.frame, g)
            pos = b.pip_pos if b.mode == "pip" else "center"
            if b.frame in ("phone", "laptop") and pos in ("tl", "tr", "bl", "br") and b.pip_pos == "tr":
                pos = "center"
            X0 = {"center": (W - g["w"]) // 2, "left": margin * 2, "right": W - g["w"] - margin * 2,
                  "tl": margin, "bl": margin, "tr": W - g["w"] - margin, "br": W - g["w"] - margin}[pos]
            Y0 = {"tl": margin, "tr": margin, "bl": H - g["h"] - margin, "br": H - g["h"] - margin}.get(pos, (H - g["h"]) // 2)
            slide = f"pow(1-min(max((t-{b.start:.3f})/0.55,0),1),3)*{_even(H * 0.12)}"  # intră de jos, se așază lent
            en = f"enable='between(t,{b.start:.3f},{b.start + dur - 0.001:.3f})'"
            pad = fa["pad"]
            si = add_input(str(fa["shadow"]), t=dur, pre=["-loop", "1"])
            filters.append(f"[{si}:v]format=rgba,setpts=PTS-STARTPTS+{b.start:.3f}/TB[bsh{k}]")
            filters.append(f"[{vlabel}][bsh{k}]overlay=x={X0 - pad}:y='{Y0 - pad}+{slide}':eof_action=pass:{en}[bs{k}]")
            cw, ch, cx, cy = crop_box(m.width, m.height, g["sw"], g["sh"], b)
            mi = add_input(str(fa["mask"]), t=dur, pre=["-loop", "1"])
            filters.append(f"[{bi}:v]{_lut(tl, b.asset)}crop={cw}:{ch}:{cx}:{cy},scale={g['sw']}:{g['sh']},setsar=1,"
                           f"fps={tl.fps:g},format=yuva420p[bv{k}]")
            filters.append(f"[{mi}:v]format=gray,scale={g['sw']}:{g['sh']}[bm{k}]")
            filters.append(f"[bv{k}][bm{k}]alphamerge,setpts=PTS-STARTPTS+{b.start:.3f}/TB[b{k}]")
            filters.append(f"[bs{k}][b{k}]overlay=x={X0 + g['sx']}:y='{Y0 + g['sy']}+{slide}':eof_action=pass:{en}[bo{k}]")
            vlabel = f"bo{k}"
            if fa["frame"] is not None:
                fi = add_input(str(fa["frame"]), t=dur, pre=["-loop", "1"])
                filters.append(f"[{fi}:v]format=rgba,setpts=PTS-STARTPTS+{b.start:.3f}/TB[bf{k}]")
                filters.append(f"[{vlabel}][bf{k}]overlay=x={X0}:y='{Y0}+{slide}':eof_action=pass:{en}[o{k}]")
                vlabel = f"o{k}"
            continue
        if b.mode == "pip":
            pw = _even(W * b.pip_scale)
            fit = f"scale={pw}:-2"
            x = margin if b.pip_pos in ("tl", "bl") else f"W-w-{margin}"
            y = margin if b.pip_pos in ("tl", "tr") else f"H-h-{margin}"
        else:
            cw, ch, cx, cy = crop_box(m.width, m.height, tl.width, tl.height, b)
            fit = f"crop={cw}:{ch}:{cx}:{cy},scale={W}:{H}"
            x = y = 0
        # green screen: fundalul devine transparent, deci se vede montajul de pe V1
        key = f",format=yuva420p,colorkey=0x{b.chroma.lstrip('#')}:0.32:0.08" if b.chroma else ",format=yuv420p"
        filters.append(f"[{bi}:v]{_lut(tl, b.asset)}{fit},setsar=1,fps={tl.fps:g}{key},"
                       f"setpts=PTS-STARTPTS+{b.start:.3f}/TB[b{k}]")
        filters.append(f"[{vlabel}][b{k}]overlay=x={x}:y={y}:eof_action=pass:"
                       f"enable='between(t,{b.start:.3f},{b.start + dur - 0.001:.3f})'[o{k}]")
        vlabel = f"o{k}"

    # ---- overlay-uri de editor (overlaylib): footage real amestecat peste V1 + V2, sub logo, grafice și subtitrări.
    # `blend` vrea două fluxuri cât tot montajul: overlay-ul e umplut înainte și după cu culoarea neutră a modului
    # (negru pentru screen, alb pentru multiply, gri 50% pentru grainmerge/overlay/softlight), deci nu schimbă nimic
    # în afara ferestrei lui; `enable` oprește oricum calculul acolo.
    if tl.overlays:
        from . import overlaylib

        total = tl.output_duration + off  # cu margine: tpad mai lung decât montajul, blend se oprește la cel mai scurt
        for k, ov in enumerate(sorted(tl.overlays, key=lambda o: o.start)):
            if ov.start >= off + main_dur - 0.04:
                continue
            it = overlaylib.pick(ov.kind, ov.start, ov.variant)
            if it is None:
                raise FileNotFoundError(f"overlay „{ov.kind}” lipsește din bibliotecă: rulează `vedit-overlays fetch`")
            dur = min(ov.duration, off + main_dur - ov.start)
            mode = ov.blend or it.get("blend", "screen")
            pad = {"multiply": "white", "darken": "white"}.get(mode, "0x808080" if mode in
                                                                 ("grainmerge", "overlay", "softlight") else "black")
            sp = max(0.25, min(ov.speed, 4.0))
            oi = add_input(it["path"], pre=["-stream_loop", "-1"], t=dur * sp + 0.5)
            turn = "transpose=1," if ov.kind in overlaylib.ROTATABLE and bool(it.get("vertical")) != (H > W) else ""
            filters.append(
                f"[{oi}:v]{turn}setpts=(PTS-STARTPTS)/{sp:.4f},fps={tl.fps:g},"
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=gbrp,"
                f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
                f"tpad=start_duration={ov.start:.3f}:stop_mode=add:stop_duration={max(0.0, total - ov.start - dur) + 1:.3f}"
                f":color={pad}[ovs{k}]")
            filters.append(f"[{vlabel}]format=gbrp[ovb{k}]")
            filters.append(f"[ovb{k}][ovs{k}]blend=all_mode={mode}:all_opacity={min(max(ov.opacity, 0), 1):.3f}:"
                           f"shortest=1:enable='between(t,{ov.start:.3f},{ov.start + dur:.3f})',"
                           f"format=yuv420p[vov{k}]")
            vlabel = f"vov{k}"

    # ---- logo (brand): peste V1 + V2, sub subtitrări/titluri; doar pe montaj, nu peste intro/outro
    logo = tl.brand.logo
    if logo:
        if not os.path.exists(logo.path):
            raise FileNotFoundError("logo-ul brandului lipsește de pe disc; reîncarcă-l cu brand_logo")
        li = add_input(os.path.abspath(logo.path))
        margin = _even(min(W, H) * logo.margin)
        x = margin if logo.position in ("tl", "bl") else f"W-w-{margin}"
        y = margin if logo.position in ("tl", "tr") else f"H-h-{margin}"
        filters.append(f"[{li}:v]scale={_even(W * logo.scale)}:-2,format=rgba,"
                       f"colorchannelmixer=aa={min(max(logo.opacity, 0), 1):.3f}[logo]")
        filters.append(f"[{vlabel}][logo]overlay=x={x}:y={y}:format=auto:"
                       f"enable='between(t,{off:.3f},{off + main_dur:.3f})'[vl]")
        vlabel = "vl"

    # Straturile din spatele persoanei (blocuri de motion și grafice cu behind) se pun direct peste imagine, apoi
    # persoana decupată (masca din segment.py) se pune DIN NOU peste ele: textul pare în spatele ei.
    prerender_frames(tl, assets)
    FW, FH = tl.width, tl.height  # cadrele din Chromium: mereu la rezoluția timeline-ului (cache comun)
    shrink = f",scale={W}:{H}" if (W, H) != (FW, FH) else ""
    mframes = list(motion_frames(tl, assets, FW, FH)) if tl.motion else []

    def motion_layer(items):
        nonlocal vlabel
        for k, (mv, frames, _layer) in items:  # cadre PNG cu alfa (randate o dată, în cache)
            mi = add_input(os.path.join(frames, "%05d.png"), pre=["-framerate", f"{tl.fps:g}", "-start_number", "0"])
            filters.append(f"[{mi}:v]format=rgba{shrink},setpts=PTS-STARTPTS+{mv.start:.3f}/TB[mo{k}]")
            filters.append(f"[{vlabel}][mo{k}]overlay=format=auto:eof_action=pass:"
                           f"enable='between(t,{mv.start:.3f},{mv.end - 0.001:.3f})'[vm{k}]")
            vlabel = f"vm{k}"

    def graphics_layer(name, gs):
        nonlocal vlabel
        from .graphics import graphics_ass

        with open(os.path.join(workdir, f"graphics_{name}.ass"), "w", encoding="utf-8") as fh:
            fh.write(graphics_ass(tl.model_copy(update={"graphics": gs}), W, H))
        filters.append(f"[{vlabel}]ass=filename=graphics_{name}.ass:fontsdir={fonts_dir(tl, workdir)}[vg_{name}]")
        vlabel = f"vg_{name}"

    behind_m = [(k, x) for k, x in enumerate(mframes) if x[0].behind and x[2] != "front"]
    behind_g = [g for g in tl.graphics if g.behind]
    motion_layer(behind_m)
    if behind_g:
        graphics_layer("behind", behind_g)
    spans = [(x[0].start, x[0].end) for _, x in behind_m] + [(g.start, g.end) for g in behind_g]
    if spans:  # persoana decupată din nou, peste ce e în spatele ei
        starts = tl.starts()
        for k, (c, s) in enumerate(zip(tl.clips, starts)):
            aid = c.angle or c.asset
            if c.split or aid not in tl.mattes or not any(a < s + c.duration and b > s for a, b in spans):
                continue
            vm = assets[aid]
            t_in = tl.angle_time(c, aid, c.src_in)
            src_d = c.src_out - c.src_in
            wide = wide_subject(tl, c, vm, W, H)
            pc = None if wide else precrop(c, vm)
            mi = add_input(os.path.abspath(tl.mattes[aid]), t_in, src_d)
            speed = _setpts(c)
            fc, fvm = cropped(c, vm, pc)
            frame = wide or _frame(tl, fc, fvm, W, H)
            mcut = f"crop={pc[0]}:{pc[1]}:{pc[2]}:{pc[3]}," if pc else ""
            sil = ",lutrgb=r=0:g=0:b=0" if c.bg and c.bg.mode == "silhouette" else ""
            if c.id in solo and not (c.fx or c.nodes or c.bg or c.fusion or c.ofx or _xf_on(c.look)):
                # imaginea clipului din cache e exact persoana de aici (retușată, cu LUT, încadrată): n-o refacem
                pi = add_input(solo[c.id])
                filters.append(f"[{pi}:v]setpts=PTS-STARTPTS{f',scale={W}:{H}' if preview else ''},setsar=1,"
                               f"fps={tl.fps:g},format=yuv420p{sil}[pf{k}]")
            else:
                pi = add_input(media_path(tl, aid, vm), t_in, src_d)
                psrc = hide(f"p{k}", c, aid, vm, pi, t_in, src_d, pc)
                pff = wide_subject(tl, c, vm, W, H, "yuv420p") or _frame(tl, fc, fvm, W, H, "yuv420p")
                filters.append(f"{psrc}{speed}{_lut(tl, aid)}{pff},setsar=1,"
                               f"fps={tl.fps:g},format=yuv420p{sil}[pf{k}]")
            filters.append(f"[{mi}:v]{speed}scale={vm.width}:{vm.height},{mcut}{frame},fps={tl.fps:g},format=gray[pm{k}]")
            xf, _ = subject_xform(c, W, H, tl.fps, bool(wide))  # aceeași mutare ca în imagine
            filters.append(f"[pf{k}][pm{k}]alphamerge{',' + xf if xf else ''},setpts=PTS+{s:.3f}/TB[pa{k}]")
            # doar cât se vede ceva în spate și NU în ferestrele de tranziție (acolo imaginea e amestecul a două
            # clipuri care se mișcă; persoana pusă fix peste el ar apărea dublată)
            lo = s + (c.transition.duration if c.transition else 0.0)
            nxt = tl.clips[k + 1] if k + 1 < len(tl.clips) else None
            hi = s + c.duration - (nxt.transition.duration if nxt is not None and nxt.transition else 0.0)
            on = "+".join(f"between(t,{max(a, lo):.3f},{min(b, hi) - 0.001:.3f})"
                          for a, b in spans if a < hi and b > lo)
            if not on:
                continue
            filters.append(f"[{vlabel}][pa{k}]overlay=format=auto:eof_action=pass:enable='{on}'[pv{k}]")
            vlabel = f"pv{k}"

    front_g = [g for g in tl.graphics if not g.behind]
    if front_g:  # motion graphics (libass): peste imagine și logo, sub subtitrări
        graphics_layer("front", front_g)
    motion_layer([(k, x) for k, x in enumerate(mframes) if not x[0].behind or x[2] == "front"])

    motion_caps = tl.caption_engine == "motion" and bool(tl.captions)
    if motion_caps:  # subtitrări prin motorul de motion: o frază = un set de cadre (cache pe frază)
        for k, (cap, frames) in enumerate(caption_frames(tl, FW, FH)):
            ci = add_input(os.path.join(frames, "%05d.png"), pre=["-framerate", f"{tl.fps:g}", "-start_number", "0"])
            filters.append(f"[{ci}:v]format=rgba{shrink},setpts=PTS-STARTPTS+{cap.start:.3f}/TB[cp{k}]")
            filters.append(f"[{vlabel}][cp{k}]overlay=format=auto:eof_action=pass:"
                           f"enable='between(t,{cap.start:.3f},{cap.end - 0.001:.3f})'[vcp{k}]")
            vlabel = f"vcp{k}"
    ass_tl = tl.model_copy(update={"captions": [] if motion_caps else tl.captions, "texts": [x for x in tl.texts if x.id not in hidden]}) if motion_caps or hidden else tl
    if ass_tl.captions or ass_tl.texts:
        with open(os.path.join(workdir, "captions.ass"), "w", encoding="utf-8") as fh:
            fh.write(to_ass(ass_tl))
        filters.append(f"[{vlabel}]ass=filename=captions.ass:fontsdir={fonts_dir(tl, workdir)}[vs]")
        vlabel = "vs"

    alabel = _track_fx(tl, "A1", "ac", filters)
    for n in sorted({x.track for x in tl.audio if not x.off}):   # pistele libere: intră în „voce”, ca sunetul desprins de pe V1 să coboare muzica
        labels = []
        for k, x in enumerate(x for x in tl.audio if x.track == n and not x.off):
            d = min(x.duration, off + main_dur - x.start)
            if d < .02 or not assets[x.asset].has_audio:
                continue
            voice = tl.voice.get(x.asset)
            path = os.path.abspath(voice) if voice and os.path.exists(voice) else media_path(tl, x.asset, assets[x.asset])
            g, vol = _fader(tl, f"A{n}"), _db_expr(x)
            vol = "0" if g is None else f"{vol},volume={g:g}dB" if g else vol
            if x.pan:
                vol += f",pan=stereo|c0={min(1, 1 - x.pan):.3f}*c0|c1={min(1, 1 + x.pan):.3f}*c1"
            f_in, f_out = (min(max(f, min(.01, d / 4)), d) for f in (x.fade_in, x.fade_out))
            filters.append(f"[{add_input(path, x.src_in, d * x.speed + .1)}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS,"
                           f"{_audio_fx(tl, x.asset)}{_atempo(x.speed) if abs(x.speed - 1) > 1e-6 else ''}atrim=0:{d:.3f},volume={vol},"
                           f"afade=t=in:d={f_in:.3f},afade=t=out:st={max(d - f_out, 0):.3f}:d={f_out:.3f},adelay={int(round(max(x.start, 0) * 1000))}:all=1[fa{n}_{k}]")
            labels.append(f"[fa{n}_{k}]")
        if labels:
            lab = labels[0][1:-1]
            if len(labels) > 1:
                lab = f"fa{n}"
                filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0[{lab}]")
            filters.append(f"[{alabel}][{_track_fx(tl, f'A{n}', lab, filters)}]amix=inputs=2:duration=first:normalize=0[af{n}]")
            alabel = f"af{n}"
    nar = tl.narration
    if nar and nar.start < main_dur:  # voice-over-ul intră în „voce”, deci muzica se coboară și sub el
        nm = assets[nar.asset]
        ni = add_input(os.path.abspath(nm.path))
        delay = int(round((nar.start + off) * 1000))
        filters.append(f"[{ni}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       f"atrim=0:{max(main_dur - nar.start, 0.05):.3f},volume={_track_db(tl, 'A3', nar.volume_db)},"
                       f"adelay={delay}:all=1[nar]")
        filters.append(f"[{alabel}][{_track_fx(tl, 'A3', 'nar', filters)}]amix=inputs=2:duration=first:normalize=0[acn]")
        alabel = "acn"
    if tl.music:  # muzica acoperă doar montajul; intro/outro au sunetul lor
        mm = assets[tl.music.asset]
        mi = add_input(os.path.abspath(mm.path), tl.music.src_in, pre=["-stream_loop", "-1"])
        delay = f",adelay={int(off * 1000)}:all=1" if off else ""
        filters.append(
            f"[{mi}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"atrim=0:{main_dur:.3f},volume={_track_db(tl, 'A2', tl.music.volume_db)},{_music_lift(tl)}"
            f"afade=t=out:st={max(main_dur - (0.25 if tl.music.ends_naturally else 1.5), 0):.3f}"
            f":d={0.25 if tl.music.ends_naturally else 1.5}{delay}[mus]"
        )
        mus = _track_fx(tl, "A2", "mus", filters)
        if tl.music.duck:
            filters.append(f"[{alabel}]asplit=2[voice][sc]")
            filters.append(f"[{mus}][sc]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[duck]")
            filters.append("[voice][duck]amix=inputs=2:duration=first:normalize=0[am]")
        else:
            filters.append(f"[{alabel}][{mus}]amix=inputs=2:duration=first:normalize=0[am]")
        alabel = "am"
    sfx = [s for s in sorted(tl.sfx, key=lambda s: s.at) if s.at < off + main_dur]
    if sfx:  # efecte sonore peste mixaj (după ducking: nu coboară muzica)
        from .sfx import sfx_path

        labels = []
        for k, s in enumerate(sfx):
            src = os.path.abspath(assets[s.kind].path) if s.kind in assets else str(sfx_path(s.kind, s.at, s.variant))
            si = add_input(src)
            cut = f"atrim=0:{s.dur:.3f},afade=t=out:st={max(s.dur - 0.01, 0):.3f}:d=0.01," if s.dur else ""
            filters.append(f"[{si}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,{cut}"
                           f"volume={_track_db(tl, 'FX', s.volume_db)},adelay={int(round(max(s.at, 0) * 1000))}:all=1[fx{k}]")
            labels.append(f"[fx{k}]")
        if trackfx.chain(tl.mix.get("FX")):               # efectele întâi împreună, ca o pistă, apoi prin EQ și Dynamics
            filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0[fxs]")
            labels = [f"[{_track_fx(tl, 'FX', 'fxs', filters)}]"]
        filters.append(f"[{alabel}]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:normalize=0[asfx]")
        alabel = "asfx"
    silent = not (tl.music and tl.gain("A2") is not None) and not (sfx and tl.gain("FX") is not None) \
        and not (nar and tl.gain("A3") is not None) and not any(
        not x.off and x.volume_db > -90 and tl.gain(f"A{x.track}") is not None for x in tl.audio) and all(
        tl.gain("A1") is None or c.off or (c.volume_db <= -90 and not c.vol_anim) or not assets[c.asset].has_audio for c in tl.clips)
    if video_only:
        filters.append(f"[{alabel}]anullsink")
    elif silent:  # loudnorm pe liniște totală dă NaN și encoderul AAC refuză fișierul
        filters.append(f"[{alabel}]anull[aout]")
    else:
        g = tl.gain("BUS") if tl.mix.get("BUS") else 0.0    # faderul Main stă după normalizare, altfel ea l-ar anula
        bus = ",volume=0" if g is None else f",volume={g:g}dB,alimiter=limit=0.891:level=0" if g else ""
        pre = trackfx.chain(tl.mix.get("BUS"))
        filters.append(f"[{alabel}]{pre + ',' if pre else ''}loudnorm=I={tl.loudness_lufs:g}:TP=-1.5:LRA=11,aresample=48000{bus}[aout]")

    if tl.visualizer:  # unda sunetului final, peste imagine (audiogram)
        vz = tl.visualizer
        vh = _even(H * vz.height)
        col = "0x" + vz.color.lstrip("#")
        filters[-1] = filters[-1].replace("[aout]", "[aout0]")
        filters.append("[aout0]asplit[aout][aviz]")
        # desenat la jumătate de rezoluție și mărit: linii mai groase, vizibile pe telefon
        hw, hh = _even(W / 2), _even(vh / 2)
        if vz.style == "bars":
            draw = (f"showfreqs=s={hw}x{hh}:mode=bar:ascale=sqrt:fscale=log:win_size=2048:colors={col},"
                    f"crop={hw}:{hh}:0:0,scale={W}:{vh}:flags=neighbor")
        else:
            draw = (f"showwaves=s={hw}x{hh}:mode={'cline' if vz.style == 'wave' else 'line'}:rate={tl.fps:g}"
                    f":scale=sqrt:draw=full:colors={col},scale={W}:{vh}")
        y = {"top": f"{_even(H * 0.06)}", "center": f"{(H - vh) // 2}", "bottom": f"{H - vh - _even(H * 0.08)}"}
        # doar desenul primește volum normalizat: unda se vede și la voce încetă; sunetul final rămâne neatins.
        # Fundalul undei e deja transparent; un colorkey aici face ffmpeg 6.1 să umple memoria (GB-uri).
        filters.append(f"[aviz]aformat=channel_layouts=mono,dynaudnorm=f=100:g=9,{draw},fps={tl.fps:g},format=rgba[viz]")
        filters.append(f"[{vlabel}][viz]overlay=0:{y[vz.position]}:shortest=1:format=auto[vzout]")
        vlabel = "vzout"

    enc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30"] if preview else encoder_args()
    if video_only:
        enc = INTERMEDIATE
    pix = ["-pix_fmt", "yuv420p"]
    if enc and enc[0] == "@vaapi":  # VAAPI: cadrele se urcă pe GPU la final, encoderul lucrează acolo
        args = ["-y", "-vaapi_device", os.environ.get("VEDIT_VAAPI_DEVICE", "/dev/dri/renderD128"), *args[1:]]
        filters.append(f"[{vlabel}]format=nv12,hwupload[venc]")
        vlabel, enc, pix = "venc", enc[1:], []
    args += ["-filter_complex", ";".join(filters), "-map", f"[{vlabel}]"]
    if video_only:
        return args + enc + [*pix, "-t", f"{tl.duration:.3f}", os.path.abspath(out_path)], workdir
    args += ["-map", "[aout]"]
    args += enc
    args += [*pix, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
             "-t", f"{tl.duration:.3f}", os.path.abspath(out_path)]
    return args, workdir


# Imaginea unui clip ținută în cache între randări: practic fără pierderi (crf 10), rapid de scris și de citit.
INTERMEDIATE = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "10"]
# Ce face scumpă imaginea unui clip; clipurile fără ele se citesc direct din sursă (cache-ul n-ar câștiga nimic).
_SOLO_FIELDS = ("captions", "texts", "music", "narration", "visualizer", "broll", "audio", "graphics", "motion", "sfx",
                "beat_fx", "chapters", "brand")


def _heavy(tl: Timeline, c: Clip, assets: dict[str, MediaInfo]) -> bool:
    aid = c.angle or c.asset
    pv = c.privacy
    return bool(c.retouch or c.denoise or c.sharpen or (pv and (pv.boxes or pv.faces)) or c.bg or c.nodes or c.fusion or c.ofx or _xf_on(c.look)
                or c.split or tl.grades.get(aid) or tl.inputs.get(aid) or (aid in assets and assets[aid].hdr))


def _solo_timeline(tl: Timeline, c: Clip) -> Timeline:
    """Timeline-ul cu un singur clip, fără nimic peste el: exact imaginea [v{k}] din montajul întreg."""
    upd = {f: Timeline.model_fields[f].get_default(call_default_factory=True) for f in _SOLO_FIELDS}
    return tl.model_copy(update={**upd, "clips": [c.model_copy(update={"transition": None})]})


def clip_cache(tl: Timeline, assets: dict[str, MediaInfo]) -> dict[str, str]:
    """Smart render: imaginea fiecărui clip scump (retuș, LUT, denoise, fundal, HDR...) se randează o dată, separat
    și în paralel cu celelalte clipuri, și se ține în VEDIT_HOME/.clips. Montajul o citește de acolo, deci când se
    schimbă doar ce e peste imagine (subtitrări, motion, muzică, sfx, B-roll) partea scumpă nu se mai reface.
    Cheia = comanda ffmpeg a clipului + fișierele ei (cale, mărime, mtime). VEDIT_CLIP_CACHE=0 îl oprește."""
    if os.environ.get("VEDIT_CLIP_CACHE", "1") == "0":
        return {}
    import hashlib
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    root = Path(os.environ.get("VEDIT_HOME", "./vedit_projects")).resolve() / ".clips"
    frame = 1.0 / max(tl.fps, 1.0)
    todo, out = [], {}
    for c in tl.clips:
        if c.duration < frame or not _heavy(tl, c, assets):
            continue
        wd = tempfile.mkdtemp(prefix="vedit_clip_")
        args, _ = build_command(_solo_timeline(tl, c), assets, os.path.join(wd, "out.mp4"), workdir=wd,
                                video_only=True)
        h = hashlib.sha1(json.dumps([a.replace(wd, "<wd>") for a in args[:-1]]).encode())
        fc = args[args.index("-filter_complex") + 1]
        files = [a for i, a in enumerate(args[:-1]) if i and args[i - 1] == "-i"]
        files += [f.replace(r"\'", "'") for f in re.findall(r"file='((?:[^'\\]|\\.)*)'", fc)]  # LUT-uri
        for f in files:
            if os.path.isfile(f):
                st = os.stat(f)
                h.update(f"{f}|{st.st_size}|{st.st_mtime_ns}".encode())
        dst = root / f"{h.hexdigest()[:20]}.mp4"
        out[c.id] = str(dst)
        if dst.exists():
            os.utime(dst)
            shutil.rmtree(wd, ignore_errors=True)
        else:
            todo.append((args, wd, dst))

    def make(job):
        args, wd, dst = job
        try:
            run(args, cwd=wd, timeout=max(300.0, float(args[args.index("-t") + 1]) * 40))
            dst.parent.mkdir(parents=True, exist_ok=True)
            # /tmp e adesea alt disc (tmpfs) decât VEDIT_HOME: os.replace direct dă EXDEV. Copia merge lângă
            # destinație, iar redenumirea finală rămâne atomică (alt proces nu vede un mp4 pe jumătate)
            part = dst.with_name(f".{dst.name}.{os.getpid()}.{threading.get_ident()}.part")
            shutil.move(os.path.join(wd, "out.mp4"), part)
            os.replace(part, dst)
        finally:
            shutil.rmtree(wd, ignore_errors=True)

    if todo:
        # câteva clipuri deodată: un singur ffmpeg nu umple procesorul (lanțul de filtre al unui clip e serial)
        # libplacebo merge pe placa video: două odată se blochează reciproc (4K HDR: 11 s pe rând, 27 s câte două, minute câte trei)
        gpu = any("libplacebo" in str(x) for args, *_ in todo for x in args)
        with ThreadPoolExecutor(1 if gpu else max(1, min(len(todo), (os.cpu_count() or 2) // 4))) as pool:
            list(pool.map(make, todo))
        _prune(root)
    return out


def _prune(root) -> None:
    """Cache-ul de clipuri rămâne sub VEDIT_CLIP_CACHE_GB (implicit 4): pleacă întâi cele nefolosite de mult."""
    limit = float(os.environ.get("VEDIT_CLIP_CACHE_GB", 4)) * 1e9
    files = sorted(root.glob("*.mp4"), key=lambda f: f.stat().st_mtime)
    total = sum(f.stat().st_size for f in files)
    for f in files:
        if total <= limit:
            break
        total -= f.stat().st_size
        f.unlink(missing_ok=True)


# Encodere hardware, cu calitate apropiată de libx264 crf 19. VEDIT_ENCODER: auto (implicit: cel mai rapid care chiar
# merge pe mașina asta, altfel libx264), libx264 (compresia cea mai bună, de ~3 ori mai lent), videotoolbox (Mac),
# qsv / vaapi (Intel, AMD), nvenc (NVIDIA).
HW_ENCODERS = {
    "videotoolbox": ["-c:v", "h264_videotoolbox", "-q:v", "62", "-profile:v", "high", "-allow_sw", "1"],
    "nvenc": ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0", "-profile:v", "high"],
    "qsv": ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "21", "-look_ahead", "1", "-profile:v", "high"],
    # „@vaapi” = marcaj pentru build_command: adaugă -vaapi_device și urcarea pe GPU (format=nv12,hwupload)
    "vaapi": ["@vaapi", "-c:v", "h264_vaapi", "-rc_mode", "CQP", "-qp", "21", "-profile:v", "high"],
}
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-profile:v", "high"]
_hw_ok: dict[str, bool] = {}


def _hw_works(name: str) -> bool:
    """Un encoder poate apărea în listă fără să meargă (fără driver / GPU): îl încercăm o dată, pe 10 cadre."""
    if name not in _hw_ok:
        import subprocess

        from .ff import ffmpeg_bin

        enc = HW_ENCODERS[name]
        if enc[0] == "@vaapi":
            dev = os.environ.get("VEDIT_VAAPI_DEVICE", "/dev/dri/renderD128")
            cmd = [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-vaapi_device", dev, "-f", "lavfi", "-i",
                   "testsrc2=s=320x240:d=0.4", "-vf", "format=nv12,hwupload", *enc[1:], "-f", "null", "-"]
        else:
            cmd = [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                   "testsrc2=s=320x240:d=0.4", "-pix_fmt", "yuv420p", *enc, "-f", "null", "-"]
        try:
            _hw_ok[name] = subprocess.run(cmd, capture_output=True, timeout=30).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _hw_ok[name] = False
    return _hw_ok[name]


def encoder_args() -> list[str]:
    choice = os.environ.get("VEDIT_ENCODER", "auto").lower()
    if choice in HW_ENCODERS:
        if _hw_works(choice):
            return HW_ENCODERS[choice]
        return X264  # cerut, dar nu merge aici: calitatea rămâne, doar viteza scade
    if choice == "auto":
        import sys

        order = ["videotoolbox"] if sys.platform == "darwin" else ["nvenc", "qsv", "vaapi"]
        for name in order:
            if _hw_works(name):
                return HW_ENCODERS[name]
    return X264


def render(tl: Timeline, assets: dict[str, MediaInfo], out_path: str, preview: bool = False) -> str:
    ASSETS.set(assets)
    DRAFT.set(preview and os.environ.get("VEDIT_BLENDER_DRAFT", "1") != "0")
    solo = clip_cache(tl, assets)
    args, workdir = build_command(tl, assets, out_path, preview=preview, solo=solo)
    # plafon generos: de ~40x durata (surse 4K, multe straturi), minim 5 min; VEDIT_RENDER_TIMEOUT îl suprascrie
    limit = float(os.environ.get("VEDIT_RENDER_TIMEOUT", 0)) or max(300.0, tl.output_duration * 40)
    prog = status.progress_file()  # cât a scris ffmpeg, pentru indicatorul din notch (tahoe)
    if prog:
        status.update(phase="render", done=None, total=tl.output_duration)
        args = ["-progress", prog, "-stats_period", "1", *args]
    try:
        run(args, cwd=workdir, timeout=limit)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)       # titlurile și pozele ajutătoare; altfel /tmp crește la fiecare randare
    return os.path.abspath(out_path)


def still_video(out_path: str, duration: float, width: int, height: int, image: str | None = None,
                color: str = "#101820", fps: float = 30) -> str:
    """Un fundal fix cât `duration`: poza dată (umple cadrul, cu crop) sau o culoare. Pentru audiogram."""
    size = f"{_even(width)}x{_even(height)}"
    if not image:
        src = ["-f", "lavfi", "-i", f"color=c=0x{color.lstrip('#')}:s={size}:r={fps:g}"]
    elif image.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp")):
        src = ["-loop", "1", "-framerate", f"{fps:g}", "-i", os.path.abspath(image)]
    else:  # poză deja convertită în clip fix sau un clip scurt: îl repetăm
        src = ["-stream_loop", "-1", "-i", os.path.abspath(image)]
    vf = f"scale={size.replace('x', ':')}:force_original_aspect_ratio=increase,crop={size.replace('x', ':')},setsar=1"
    run(["-y", *src, "-t", f"{duration:.3f}", "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast",
         "-tune", "stillimage", "-crf", "20", "-pix_fmt", "yuv420p", os.path.abspath(out_path)],
        timeout=max(120.0, duration * 2))
    return os.path.abspath(out_path)


def cut_audio(src: str, start: float, end: float, out_path: str) -> str:
    """Fragmentul [start, end) dintr-un fișier cu sunet, ca WAV 48 kHz (fără reencodare cu pierderi)."""
    run(["-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", os.path.abspath(src), "-vn",
         "-ar", "48000", "-c:a", "pcm_s16le", os.path.abspath(out_path)], timeout=300)
    return os.path.abspath(out_path)
