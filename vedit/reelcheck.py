"""Verificatorul de „slop” al unui montaj: regulile din skill-ul reels-pro, măsurate pe timeline (și, cu un render,
pe imagine). Fiecare problemă are gravitate (P0 = nu predai, P1 = refaci zona, P2 = cosmetic), timpul și reparația.
Fără LLM: reguli deterministe, ca agentul să se corecteze singur înainte să predea."""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise

from .timeline import Timeline

# blocurile „mari”: un singur element mare pe ecran (skill motion-design, §3)
BIG = {"stack_title", "kinetic", "headline", "chapter", "word_card", "stat", "quote", "day_counter", "map", "bars", "line_chart",
       "compare", "list", "steps", "logo_reveal", "scene_card", "extrude", "review", "progress"}


# un singur limbaj vizual pe clip: blocurile care fac același lucru, în stiluri diferite
FAMILY = {
    "cuvânt mare": {"stack_title", "ae_title_3d", "extrude", "ae_sweep_title", "title_card", "chapter"},
    "frază": {"kinetic", "ae_kinetic", "orbit_words", "headline", "quote"},
    "cifră": {"counter", "ae_counter", "stat", "day_counter"},
    "nume": {"lower_third", "ae_lower_third"},
}
NAME = FAMILY["nume"]
DECOR = {"particles", "light_rays", "ae_burst", "speed_lines"}
# începuturi care pun contextul înaintea ideii: omul a dat deja scroll până ajunge la ce contează
WEAK_OPEN = ("în momentul de față", "în ziua de azi", "în zilele noastre", "astăzi", "azi vreau", "bună", "salut",
             "hello", "hei ", "deci", "așa ", "ok ", "în primul rând", "mă numesc", "eu sunt", "numele meu",
             "vreau să vă", "o să vă", "hai să", "în acest video", "în clipul ăsta", "today", "so ", "hi ",
             "in this video", "i want to", "let me", "pe piață")
FRAGMENT = {"de", "al", "a", "ale", "cu", "la", "și", "pe", "în", "din", "ca", "of", "and", "to", "with", "the"}
STRONG = ("cel mai", "cea mai", "singur", "niciodată", "greșeal", "secret", "de ce", "nimeni", "toată lumea",
          "adevăr", "mit", "problema", "never", "mistake", "nobody", "why", "the only", "most")


@dataclass
class Issue:
    level: str          # P0 / P1 / P2
    at: float           # secunda de montaj (-1 = tot clipul)
    what: str
    fix: str

    def line(self) -> str:
        t = f"{self.at:6.2f}s" if self.at >= 0 else "  tot  "
        return f"{self.level} {t}  {self.what} → {self.fix}"


def _reel(tl: Timeline) -> bool:
    return tl.height > tl.width and tl.duration <= 95


EXTERNAL = {"pexels", "generated", "download", "stock"}   # material care nu e al clientului (originalitate)


def _rights(tl: Timeline, sources: dict, accounts: dict | None) -> list[Issue]:
    """Muzica față de tipul conturilor (skill music-rights): un cont business are voie doar cu licență comercială
    (Meta Sound Collection, TikTok Commercial Music Library sau o licență de sincronizare cumpărată)."""
    from .clients import COMMERCIAL_OK

    if not tl.music:
        return []
    info = sources.get(tl.music.asset, {})
    lic = (info.get("license") or "").lower()
    business = sorted(p for p, t in (accounts or {}).items() if t == "business")
    title = info.get("title") or tl.music.asset
    if business and not lic:
        return [Issue("P0", -1, f"muzica „{title}” fără licență cunoscută, pe conturi business ({', '.join(business)})",
                      "music_find (CC BY, intră cu credit) sau vedit-music import --license; altfel scoate muzica")]
    if business and not any(k in lic for k in COMMERCIAL_OK):
        return [Issue("P0", -1, f"licența muzicii („{lic}”) nu acoperă uz comercial pe {', '.join(business)}",
                      "piesă cu licență comercială sau muzica adăugată din aplicație, din biblioteca comercială")]
    if not lic:
        return [Issue("P1", -1, f"muzica „{title}” fără licență cunoscută",
                      "pe un cont business e interzis; pe creator poate fi mutată / revendicată: client_link + conturile")]
    return []


def _originality(tl: Timeline, sources: dict) -> list[Issue]:
    """Material luat de altundeva fără aport propriu = „neoriginal” pe Instagram (30 apr 2026: contul iese din
    recomandări) și „inauthentic content” pe YouTube. Bordura, watermarkul sau subtitrările nu îl fac original."""
    dur = tl.duration
    if dur <= 0:
        return []
    ext = sum(c.duration for c in tl.clips if sources.get(c.asset, {}).get("source") in EXTERNAL)
    ext += sum(b.end - b.start for b in tl.broll if sources.get(b.asset, {}).get("source") in EXTERNAL)
    share = min(ext / dur, 1.0)
    if share < 0.6:
        return []
    own_voice = tl.narration is not None or any(
        sources.get(c.asset, {}).get("source") not in EXTERNAL and c.volume_db > -90 for c in tl.clips)
    own_text = bool(tl.motion or tl.graphics or tl.texts)
    if own_voice or own_text:
        return []
    return [Issue("P1", -1, f"{share:.0%} din clip e material din afară, fără voce sau text propriu",
                  "adaugă o idee: voce, text care explică ce nu se vede, grafică cu informație nouă")]


def _sharpness(tl: Timeline, sources: dict) -> list[Issue]:
    """Claritatea reală a imaginii, nu cea de pe etichetă. Ty Gibson pt Rise Up (nov 2026): podcast YouTube luat la
    1080p / 0,8 Mbps, decupat vertical (~600 px lățime) și mărit la 1080x1920 = „HD” pe hârtie, terci pe Instagram,
    care recomprimă tot (și mai tare la clipurile cu puține vizualizări). Același episod exista în 4K / 13 Mbps."""
    out, seen = [], set()
    for c in tl.clips:
        info = sources.get(c.asset, {})
        W, H = info.get("width") or 0, info.get("height") or 0
        if not W or not H or c.asset in seen:
            continue
        seen.add(c.asset)
        k = (max if tl.fill == "crop" else min)(tl.width / W, tl.height / H) * max(c.crop.zoom, 1.0)
        if k > 1.15:
            px = round(tl.width / k)
            out.append(Issue("P1" if k > 1.5 else "P2", -1,
                             f"{c.asset}: imaginea e mărită {k:.1f}x (în cadru intră doar ~{px} px din sursă pe {tl.width})",
                             "sursă la rezoluție mai mare (YouTube: yt-dlp -f 'bv*[height>=2160]+ba/bv*+ba'; filmare 4K) "
                             "sau zoom mai mic; pe Instagram mărirea se vede de 2 ori"))
        br, fps = info.get("bitrate") or 0, info.get("fps") or 25
        bpp = br / (W * H * fps) if br else 1
        if bpp < 0.04:
            out.append(Issue("P1", -1, f"{c.asset}: sursa e prea comprimată ({br / 1e6:.1f} Mbps la {W}x{H})",
                             "ia o variantă cu bitrate mai mare (yt-dlp -F: cea mai mare rezoluție / bitrate); "
                             "unsharp pe o sursă așa scoate artefactele în față"))
    return out


def check(tl: Timeline, sources: dict | None = None, accounts: dict | None = None) -> list[Issue]:
    """Regulile care se văd din structura montajului (fără să randăm). sources = proveniența asset-urilor
    (Project._sources), accounts = tipul conturilor clientului (vedit/clients.py)."""
    from .motion import hits

    out: list[Issue] = []
    if sources is not None:
        out += _rights(tl, sources, accounts) + _originality(tl, sources) + _sharpness(tl, sources)
    dur = tl.duration
    reel = _reel(tl)
    starts = tl.starts()
    cuts = starts[1:]

    # tăieturi dese pe un clip vorbit: la 28 de clipuri vorbite măsurate, mediana cadrului e 3,7 s, iar frecvența
    # tăieturilor nu urmează like-urile (skills/shorts-from-longform/references/reels-masurate.md). Doar semnal, P2
    if reel and tl.captions and len(tl.clips) >= 6 and dur >= 15:
        shots = sorted(c.duration for c in tl.clips)
        mid = shots[len(shots) // 2]
        if mid < 2.2:
            out.append(Issue("P2", -1, f"cadre de {mid:.1f} s în mediană pe un clip vorbit (măsurat: 3,7 s)",
                             "lasă frazele întregi unde ideea o cere; taie doar unde se schimbă ideea"))

    # 0. intro de brand înaintea ideii: cei mai mulți pleacă în primele secunde (Instagram măsoară cine sare în
    #    primele 3 s, YouTube Shorts „viewed vs swiped”); logo-ul stă mic în colț sau în outro
    if reel and tl.brand.intro:
        out.append(Issue("P1", 0.0, f"intro de brand ({tl.brand.intro_dur:.1f} s) înaintea hook-ului",
                         "scoate intro-ul pe reels: brand_intro_outro(intro=''); logo mic sau outro"))

    # 0b. subtitrarea repetă textul unui bloc din față („FORWARD” sub „one foot forward”): două straturi cu
    #     aceleași cuvinte; editorii lui Iman ascund subtitrarea cât stă textul mare (skill reels-pro)
    for mv in tl.motion:
        if mv.behind:
            continue
        said = " ".join(str(mv.params.get(k, "")) for k in ("text", "word", "label", "title", "top"))
        items = mv.params.get("items")
        if isinstance(items, list):
            said += " " + " ".join(map(str, items))
        mine = {w for w in re.findall(r"\w+", said.lower()) if len(w) > 2}
        if not mine:
            continue
        dup = [c for c in tl.captions if c.start < mv.end - 0.1 and c.end > mv.start + 0.1
               and mine & {w for w in re.findall(r"\w+", c.text.lower()) if len(w) > 2}]
        if dup:
            out.append(Issue("P1", mv.start, f"subtitrarea repetă textul lui {mv.id} ({mv.block}): „{dup[0].text[:30]}”",
                             f"captions_suspend(start={mv.start:.2f}, end={mv.end:.2f}) cât stă blocul"))

    # 1. doar subtitrări: zero grafică pe un reel
    if reel and tl.captions and not tl.motion and not tl.graphics and not tl.broll and dur > 8:
        out.append(Issue("P0", -1, "reel doar cu subtitrări, fără nicio scenă grafică",
                         "3-6 cuvinte-lovitură din transcript ca stack_title / orbit_words (skill reels-pro)"))

    # 2. porțiuni statice: nicio schimbare (tăietură, bloc, grafic, B-roll, mișcare de cameră, puls)
    events = [0.0, dur, *cuts]
    events += [m.start for m in tl.motion] + [g.start for g in tl.graphics] + [t.start for t in tl.texts]
    events += [b.start for b in tl.broll] + [b.start + b.duration for b in tl.broll]
    moving: list[tuple[float, float]] = []
    for c, s in zip(tl.clips, starts):
        if c.keys or c.anim or (c.bg and c.bg.move > 0):
            moving.append((s, s + c.duration))
    moving += [(b.start, b.end) for b in tl.beat_fx]
    ev = sorted({round(x, 3) for x in events})
    limit = 6.0 if reel else 15.0
    for a, b in pairwise(ev):
        gap = b - a
        covered = sum(max(0.0, min(b, y) - max(a, x)) for x, y in moving)
        if gap - covered > limit:
            lvl = "P0" if gap - covered > limit * 1.7 else "P1"
            out.append(Issue(lvl, a, f"{gap:.1f} s fără nicio schimbare pe ecran",
                             "o tăietură / punch-in (zoom_on_words, auto_pacing) sau un bloc pe cuvântul de acolo"))

    # 3. hook-ul: o idee mare în prima secundă, nu numele vorbitorului și nici fraza de context
    if reel and dur > 6:
        early = [m for m in tl.motion if m.start < 2.5 and m.block not in NAME | DECOR] + \
            [g for g in tl.graphics if g.start < 2.5 and g.kind != "lower_third"]
        if not early and not any(t.start < 2.5 for t in tl.texts):
            out.append(Issue("P1", 0.0, "nicio idee pe ecran în primele 2.5 s (hook-ul)",
                             "cuvântul-lovitură al ideii ca stack_title / ae_title_3d cu behind=true, din prima secundă"))
        elif min(x.start for x in [*early, *[t for t in tl.texts if t.start < 2.5]]) > 1.0:
            out.append(Issue("P2", 0.0, "primul text mare vine după prima secundă",
                             "hook-ul pornește la 0.0-0.3 s: omul decide în prima secundă dacă rămâne"))
        names = [m for m in tl.motion if m.block in NAME and m.start < 3.0] + \
            [g for g in tl.graphics if g.kind == "lower_third" and g.start < 3.0]
        if names:
            out.append(Issue("P1", names[0].start, "numele vorbitorului în hook",
                             "mută banda cu numele după hook (4-8 s) sau la final; primele secunde sunt ideea"))
        opening = " ".join(c.text for c in tl.captions if c.start < 2.5).lower().strip(" .,…")
        if opening.startswith(WEAK_OPEN):
            best = strongest_line(tl)
            fix = (f"deschide cu „{best[2]}” ({best[0]:.1f}-{best[1]:.1f} s): hook_teaser(start={best[0]:.2f}, "
                   f"end={best[1]:.2f}) sau mută clipul la început" if best else
                   "taie începutul până la prima frază cu o cifră, o promisiune sau o contradicție")
            out.append(Issue("P1", 0.0, f"începe cu context: „{opening[:50]}”", fix))

    # 4. două elemente mari în același timp
    big = sorted([m for m in tl.motion if m.block in BIG], key=lambda m: m.start)
    for x, y in pairwise(big):
        if y.start < x.end - 0.15:
            out.append(Issue("P1", y.start, f"două elemente mari deodată ({x.id} {x.block} + {y.id} {y.block})",
                             f"un singur element mare pe ecran: scurtează {x.id} (end={y.start:.2f}) sau mută {y.id}"))

    # 5. un bloc în spatele persoanei care trece peste o tăietură
    for m in tl.motion:
        if m.behind:
            cross = [s for s in cuts if m.start + 0.05 < s < m.end - 0.05]
            if cross:
                out.append(Issue("P1", cross[0], f"{m.id} ({m.block}, în spate) trece peste tăietură",
                                 f"oprește-l la tăietură (end={cross[0]:.2f}) sau pune altul pe clipul următor"))

    # 6. repetiții: aceeași tranziție > 2 ori, același bloc de 3 ori la rând
    kinds: dict[str, int] = {}
    for c in tl.clips:
        if c.transition:
            kinds[c.transition.type] = kinds.get(c.transition.type, 0) + 1
    for k, n in kinds.items():
        if n > 2:
            out.append(Issue("P2", -1, f"tranziția {k} de {n} ori", "maxim 2 la fel; restul tăieturi dure"))
    seq = [m.block for m in sorted(tl.motion, key=lambda m: m.start)]
    for i in range(len(seq) - 2):
        if seq[i] == seq[i + 1] == seq[i + 2]:
            out.append(Issue("P2", sorted(tl.motion, key=lambda m: m.start)[i].start,
                             f"{seq[i]} de 3 ori la rând", "alternează: cuvânt uriaș / arc / card / balon"))
            break

    # 7. animații fără sunet: lovitura blocului fără niciun sfx aproape
    sfx_at = [x.at for x in tl.sfx]
    mute = []
    for m in tl.motion:
        hs = hits(m.block, m.params, m.start, m.end - m.start)
        if hs and not any(abs(a - h[1]) < 0.3 for a in sfx_at for h in hs):
            mute.append(m.id)
    if mute:
        out.append(Issue("P2" if len(mute) < 3 else "P1", -1, f"blocuri fără sunet: {', '.join(mute)}",
                         "sfx_auto(graphics=true) pune sunetul pe lovitura fiecărui bloc"))

    # 8. densitate prea mare: peste un element nou la 1.2 s, pe toată durata
    if tl.motion and dur > 10 and len(tl.motion) + len(tl.graphics) > dur / 1.2:
        out.append(Issue("P1", -1, f"{len(tl.motion) + len(tl.graphics)} elemente în {dur:.0f} s: zgomot",
                         "lasă 0.6-1 s de liniște după fiecare lovitură; scoate ce nu e cuvânt-lovitură"))

    # 9. fraze lungi pe ecran
    for m in tl.motion:
        if m.block == "orbit_words" and len(str(m.params.get("text", "")).split()) > 6:
            out.append(Issue("P2", m.start, f"{m.id}: frază de peste 6 cuvinte pe cerc", "taie fraza la ideea ei"))
    # 10. efectele „de atmosferă” și obiectul 3D se tocesc repede: o dată pe clip, nu ca decor permanent
    for blk, most, lvl, why in (("particles", 1, "P1", "luminile plutitoare de peste tot sunt clișeu de template"),
                                ("extrude", 1, "P1", "cuvântul-obiect e tema clipului; al doilea îl ieftinește pe primul"),
                                ("light_rays", 2, "P2", "razele țin de o scenă, nu de tot clipul")):
        ms = sorted([m for m in tl.motion if m.block == blk], key=lambda m: m.start)
        if len(ms) > most:
            out.append(Issue(lvl, ms[most].start, f"{blk} de {len(ms)} ori: {why}",
                             f"păstrează-l doar pe cel mai important (motion_remove {', '.join(m.id for m in ms[most:])})"))
    for m in tl.motion:
        if m.block in ("light_rays", "particles") and m.end - m.start > 0.6 * dur and dur > 10:
            out.append(Issue("P1", m.start, f"{m.id} ({m.block}) ține {m.end - m.start:.0f} s din {dur:.0f}",
                             "pune-l doar pe momentul care îl cere (2-6 s)"))
    # 11. un singur limbaj vizual: același tip de bloc în stiluri diferite arată ca un demo de template
    used = {m.block for m in tl.motion}
    for fam, blocks in FAMILY.items():
        mix = sorted(used & blocks)
        if len(mix) > (1 if fam == "cuvânt mare" else 2):
            out.append(Issue("P1", -1, f"{fam} în {len(mix)} stiluri ({', '.join(mix)})",
                             f"un singur stil de {fam} pe tot clipul, repetat: ritmul vine din conținut, nu din efecte"))
    styles = used - DECOR
    if reel and len(styles) > 6:
        out.append(Issue("P1", -1, f"{len(styles)} blocuri diferite în {dur:.0f} s: arată ca un catalog de efecte",
                         "2-4 blocuri, aceleași culori și fonturi, repetate; restul doar subtitrări și tăieturi"))
    deco = sorted([m for m in tl.motion if m.block in DECOR], key=lambda m: m.start)
    if reel and len(deco) > 1:
        out.append(Issue("P1", deco[1].start, f"decor de atmosferă de {len(deco)} ori ({', '.join(m.block for m in deco)})",
                         "particulele, razele și exploziile de lumină sunt semnul nr. 1 de AI: maxim unul, cu motiv"))
    order = {"P0": 0, "P1": 1, "P2": 2}
    return sorted(out, key=lambda x: (order[x.level], x.at))


def strongest_line(tl: Timeline, after: float = 2.5) -> tuple[float, float, str] | None:
    """Bucata din montaj (subtitrări consecutive, 1.5-5.5 s) cea mai bună de hook: cifră, procent, superlativ,
    contradicție, întrebare; mai bine dacă se termină la final de frază. (start, end, text) sau None."""
    import re

    caps = sorted(tl.captions, key=lambda c: c.start)
    best, score = None, 0.0
    for i, c0 in enumerate(caps):
        if c0.start < after:
            continue
        for j in range(i, len(caps)):
            a, b = c0.start, caps[j].end
            if b - a > 5.5:
                break
            text = " ".join(c.text for c in caps[i:j + 1]).strip()
            words, low = len(text.split()), text.lower()
            ends = bool(re.search(r"[.?!]$", caps[j].text.strip()))
            if b - a < 1.5 or not 3 <= words <= 14:
                if ends:
                    break
                continue
            sc = 3.0 * bool(re.search(r"\d", low)) + 2.0 * ("%" in low or "procent" in low) + \
                1.5 * sum(w in low for w in STRONG) + 1.0 * low.endswith("?") + \
                0.8 * bool(re.search(r"[.?!]$", text)) - 0.08 * abs(words - 8) - \
                2.0 * (low.split()[0] in FRAGMENT)       # „de energie anual...” e o bucată, nu o idee
            if sc > score:
                best, score = (a, b, text), sc
            if ends:
                break                                    # hook-ul nu trece peste finalul frazei
    return best if score >= 1.5 else None


def faces_covered(tl: Timeline, path: str) -> list[Issue]:
    """Pe render: unde blocul știa că e o față (Motion.scene), fața trebuie să se vadă în cadrul final."""
    try:
        from .faces import get_detector
        from .probe import probe
        from .style import grab_frame
    except ImportError:
        return []
    info = probe(path)
    det = get_detector()
    out = []
    for m in tl.motion:
        if m.behind or not m.scene.get("face") or m.block in ("pixel_wipe", "speed_lines", "light_rays", "particles"):
            continue
        t = m.start + min(0.9, (m.end - m.start) * 0.6)
        fr = grab_frame(path, t, info.width, info.height, width=480)
        if fr is None:
            continue
        if not det(fr[..., ::-1].copy()):
            out.append(Issue("P0", t, f"fața nu se mai vede sub {m.id} ({m.block})",
                             "mută blocul (position / layout) sau pune-l în spatele persoanei (behind=true)"))
    return out


def report(issues: list[Issue]) -> str:
    if not issues:
        return "verificare reel: nicio problemă găsită de reguli (uită-te totuși la 2-3 cadre cu timeline_frame)"
    n = {k: sum(1 for i in issues if i.level == k) for k in ("P0", "P1", "P2")}
    head = f"verificare reel: P0={n['P0']} P1={n['P1']} P2={n['P2']}" + \
        (": NU preda cu P0" if n["P0"] else "")
    return head + "\n" + "\n".join(i.line() for i in issues)
