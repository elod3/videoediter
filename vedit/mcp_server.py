"""Server MCP: expune toolkit-ul oricărui agent (Hermes Agent, Claude, etc.).

Rulează:  vedit-mcp   (stdio)
Reguli de design pentru tool-uri eficiente:
  * puține tool-uri, fiecare cu un scop clar și nume verb_obiect
  * output compact (text, nu JSON uriaș) — timeline-ul e rezumat în ~1 linie/clip
  * starea stă pe server (proiect pe disc), agentul trimite doar operații mici
  * erorile sunt mesaje clare pe care agentul le poate corecta singur
"""
from __future__ import annotations

import json
from functools import wraps

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

from . import guard, hooklib
from .project import Project, home

INSTRUCTIONS = """vedit: editor video pentru agenți. Înainte de ORICE motion graphics (motion_add, ae_script,
graphic_add, titluri animate, cifre, kinetic typography, reels cu animații) citește ghidul: motion_guide("principles")
(meseria: timing, curbe, coregrafie, compoziție, ce arată ieftin), apoi motion_guide("effectcraft") pentru blocurile
ae_* (EffectCraft, nivel After Effects) și motion_guide("reels") la reels verticale cu vorbitor. Pentru 3D, VFX și
orice ce cere tot Blenderul: motion_guide("blender"), apoi blender_scene / blender_look / motion_add bl_scene.
3D rapid, particule, modele .glb, plimbări prin clădiri: motion_guide("godot"). HTML liber: motion_guide("hyperframes"). Fiecare bloc se
verifică pe cadre cu motion_preview înainte de render. Înainte de grading, look sau thumbnail: motion_guide("color")
și color_check; înainte de sfx / muzică: motion_guide("sound") și, după sfx_auto, mix_check."""

mcp = FastMCP("vedit", instructions=INSTRUCTIONS)


def tool(fn):
    """Înregistrează tool-ul și transformă excepțiile în text util pentru agent.

    Fiecare apel trece prin gardă: bugetul de apeluri și lacătul pe proiect (vezi vedit/guard.py)."""
    @wraps(fn)
    def wrapper(*a, **kw):
        try:
            guard.spend("tool")
            proj = kw.get("project", a[0] if a else None)
            if proj is not None:
                guard.check_project(proj)
            out = fn(*a, **kw)
        except guard.GuardError as e:
            return f"REFUZAT (securitate): {e}"
        except Exception as e:  # agentul primește eroarea ca text și se poate corecta
            return f"EROARE: {type(e).__name__}: {e}"
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
    return mcp.tool()(wrapper)


# ---------------- proiect & asset-uri ----------------
@tool
def asset_add(project: str, path: str, asset_id: str = "") -> str:
    """Adaugă un fișier video/audio/muzică în proiect (creează proiectul dacă nu există). Returnează id-ul asset-ului."""
    path = guard.check_path(path, home() / project)
    return Project(project).add_asset(path, asset_id or None)


@tool
def asset_list(project: str) -> str:
    """Lista asset-urilor din proiect cu durată, rezoluție, fps, audio."""
    return guard.untrusted(Project(project).list_assets(), "lista de fișiere (numele vin de la utilizator)")


@tool
def asset_role(project: str, asset: str, role: str = "reference") -> str:
    """Rolul unui clip: 'reference' (referință de stil: nu intră în timeline, din ea se iau ritmul, culoarea,
    formatul), 'broll' (footage pentru pista V2) sau 'source' (material principal)."""
    return Project(project).set_role(asset, role)


# ---------------- analiză (ochi & urechi) ----------------
@tool
def media_analyze(project: str, asset: str, noise_db: float = -35, min_silence: float = 0.4) -> str:
    """Analiză rapidă fără AI: liniști, loudness (LUFS), tăieturi de scenă, cadre negre. Rezultat în cache."""
    return Project(project).analyze(asset, noise_db, min_silence)


@tool
def transcript_get(project: str, asset: str, start: float = 0, end: float = -1,
                   model: str = "small", language: str = "") -> str:
    """Transcriere cu id pe cuvânt. Format: `w12-w20 [3.40-6.10] text`. Folosește id-urile w la tăiere.
    Prima rulare transcrie (lent), apoi e din cache. Cere intervale (start/end) pe video lungi."""
    tr = Project(project).transcript(asset, model, language or None)
    text = tr.compact(start, None if end < 0 else end) or "(fără vorbire)"
    return guard.untrusted(text, f"transcriptul lui {asset} (ce se spune în video)")


@tool
def diarize(project: str, asset: str, num_speakers: int = 0, start: float = 0, end: float = -1) -> str:
    """Diarizare audio (pyannote): cine vorbește când, vorbitori A, B, C... După asta transcript_get arată
    `A: text` pe fiecare frază, iar auto_reframe urmărește vorbitorul cu granițe exacte.
    num_speakers=0 = detectare automată; pune numărul dacă îl știi (mai precis). Rezultat în cache."""
    p = Project(project)
    d = p.diarization(asset, num_speakers)
    out = d.summary(start, None if end < 0 else end)
    faces = p.speaker_faces(asset) if p.s.assets[asset].has_video else {}
    if faces:
        out += "\nfețe: " + ", ".join(f"{k}→cx={v['cx']:.2f} ({v['votes']})" for k, v in sorted(faces.items()))
        missing = sorted(set(d.speakers()) - set(faces))
        if missing:
            out += f"\nfără față găsită (off-screen / neclar): {', '.join(missing)}"
    return out


@tool
def frames_look(project: str, asset: str, start: float = 0, end: float = -1, cols: int = 4, rows: int = 3) -> str:
    """Generează UN contact sheet (grilă de cadre) pentru a vedea conținutul. Returnează calea imaginii
    și timestamp-ul fiecărei celule. Deschide imaginea cu vision doar când decizia depinde de imagine.
    asset poate fi și 'render:preview' / 'render:final' pentru a verifica rezultatul."""
    return Project(project).look(asset, start, None if end < 0 else end, cols, rows)


@tool
def visual_search(project: str, query: str, assets: str = "all", top: int = 8, every: float = 1.0) -> str:
    """Caută în filmările proiectului după ce SE VEDE (nu după ce se spune; pentru vorbe: transcriptul).
    query = descriere scurtă și concretă a imaginii, ÎN ENGLEZĂ (tradu cererea clientului): obiect + culoare +
    acțiune, ex. „hands pouring concrete”, „red car on a highway”, „company logo on a wall”. Întoarce intervale
    (asset, t0-t1 în timp sursă, cadrul cel mai bun) ordonate după potrivire; scorul e relativ la restul cadrelor.
    Prima căutare pe un asset îl indexează (un cadru la `every` s; ~4 min la o oră de filmare), apoi e instantă.
    Verifică rezultatul cu frames_look înainte să-l folosești (broll_add, add_clip)."""
    return Project(project).visual_search(query, assets, top, every)


# ---------------- ascultare: ce se aude (vedit/listen.py, skill sound-listen) ----------------
@tool
def audio_listen(project: str, asset: str = "", start: float = 0, end: float = -1, kind: str = "auto") -> str:
    """ASCULTĂ un sunet și îl descrie în text și cifre (tu nu auzi; asta e urechea ta). asset: id-ul unui asset
    din proiect, gol / „music” = muzica montajului (cu locurile unde vorbirea intră peste ea), sau un fișier din
    bibliotecă: „sfx:<cale>” / „music:<cale>” (exact cum le dă audio_search). start/end: intervalul (timp sursă).
    kind: auto | music | sfx | voice.
    MUZICĂ: tempo, măsură, downbeat-uri, tonalitate, gen / instrumente / stare, voce cântată, curba de energie
    (cifre 0-9), structura estimată (intro/vers/refren/drop/break/bridge/outro cu timpi), momentele (drop, build,
    pauze, vârful), tăieturile curate (granițe de secțiune și de frază). EFECT: ce este, vârful și atacul, lungimea
    audibilă, coada, spectrul și dacă se aude pe telefon. Prima ascultare a unui fișier durează (~10 s pe minut de
    muzică, ~3 s un efect); apoi e din cache."""
    from .listen import project_listen

    return project_listen(Project(project), asset, start, end, kind)


@tool
def audio_search(project: str, query: str = "", like: str = "", scope: str = "all", top: int = 8,
                 category: str = "") -> str:
    """Caută în biblioteca de efecte (sfx) și de muzică după SENS (CLAP), nu după nume: query = descriere scurtă
    ÎN ENGLEZĂ (sursa sunetului + acțiune + caracter), ex. „metal door slam”, „soft paper swipe”, „tense minimal
    music with a slow pulse”. Sau like = un sunet de la care pornești (id de asset, „sfx:<cale>”, „music:<cale>”):
    întoarce ce seamănă cu el. scope: all | sfx | music; category: o categorie sfx (whoosh, impact, ...).
    La muzică întoarce și momentul (@ m:ss) care se potrivește cel mai bine. Scorul e relativ: ascultă rezultatul
    cu audio_listen înainte să-l folosești (sfx_add / music_set)."""
    from .listen import project_search

    out = project_search(Project(project), query, like, scope, top, category)
    return guard.untrusted(out, "biblioteca de sunete (numele și licențele vin din fișierele descărcate)")


# ---------------- stil de referință & culoare ----------------
@tool
def reference_analyze(project: str, asset: str = "") -> str:
    """Profilul MĂSURAT al clipului de referință: ritmul tăieturilor (tăieturi/min, lungimea shot-urilor,
    hook-ul din primele 3 s), culoarea (luminozitate, contrast, saturație, temperatură), audio, format.
    Gol = referința marcată. Subtitrările și textul din referință le vezi cu frames_look(asset=<referința>)."""
    p = Project(project)
    aid = asset or next(iter(p.references()), "")
    if not aid:
        return "EROARE: nu există referință. Marchează una cu asset_role."
    return p.style_summary(aid)


@tool
def color_match(project: str, asset: str = "all", reference: str = "", strength: float = 0.8) -> str:
    """Color grading care preia culoarea referinței (transfer statistic în LAB, copt într-un LUT 3D).
    asset='all' = toate sursele video (camere diferite ajung la același look). strength 0..1:
    0.6-0.8 natural, 1.0 identic statistic. Se aplică la render; e reversibil (color_reset / undo)."""
    return Project(project).color_match(asset, reference or None, strength)


@tool
def color_grade(project: str, asset: str = "all", preset: str = "", exposure: float = -999,
                contrast: float = -999, saturation: float = -999, temperature: float = -999,
                tint: float = -999, teal_orange: float = -999, skin_hue: float = -999, skin_sat: float = -999,
                film: float = -999) -> str:
    """Grading manual, peste potrivirea cu referința (dacă există). Preseturi: cald, rece, contrast, desaturat,
    alb_negru, cinematic, luminos, editorial, film, film_cald. Reglaje: exposure (-20..20), contrast (0.5..1.6),
    saturation (0..2), temperature (+cald/-rece, ~-15..15), tint (+magenta/-verde), teal_orange (0..1).
    Doar pielea: skin_hue (grade, + spre galben, - spre roșu, -15..15; color_check îți dă cifra) și skin_sat
    (0.5..1.5); se mișcă și ce are aceeași nuanță (lemn, cărămidă). film (0..1): curbă de print cu umăr și talpă,
    culori saturate mai dense, lumini fără culoare; halo-ul roșu de peliculă e nodul halation (clip_nodes).
    -999 = neschimbat."""
    if skin_hue != -999 and not -15 <= skin_hue <= 15:
        raise ValueError("skin_hue între -15 și 15 grade")
    if skin_sat != -999 and not 0.5 <= skin_sat <= 1.5:
        raise ValueError("skin_sat între 0.5 și 1.5")
    if film != -999 and not 0 <= film <= 1:
        raise ValueError("film între 0 și 1")
    vals = dict(exposure=exposure, contrast=contrast, saturation=saturation, temperature=temperature,
                tint=tint, teal_orange=teal_orange, skin_hue=skin_hue, skin_sat=skin_sat, film=film)
    return Project(project).color_grade(asset, preset or None, **{k: (None if v == -999 else v) for k, v in vals.items()})


@tool
def color_input(project: str, asset: str = "all", profile: str = "", lut: str = "") -> str:
    """Material filmat în log (imagine plată, gri, fără contrast: camere Sony / Panasonic, iPhone în Apple Log)
    adus în Rec.709 ÎNAINTEA oricărui grading. profile: slog3 (S-Gamut3.Cine), slog3_sgamut3, vlog, applelog, sau
    none (scoate). lut = calea unui .cube din proiect (LUT-ul de conversie al producătorului), în loc de profil.
    Întreabă clientul în ce profil a filmat; nu ghici. După el: color_auto → color_grade → color_check."""
    if lut:
        lut = guard.check_path(lut, home() / project)
    return Project(project).color_input(asset, profile, lut)


@tool
def color_reset(project: str, asset: str = "all") -> str:
    """Scoate grading-ul (toate sursele sau una)."""
    return Project(project).color_reset(asset)


@tool
def style_compare(project: str, reference: str = "", render: str = "preview") -> str:
    """Compară montajul randat cu referința, pe cifre (ritm, hook, culoare, volum) și spune ce tool să folosești
    ca să te apropii. Rulează-l după render(preview=true) și iterează până nu mai are sfaturi importante."""
    return Project(project).style_compare(reference or None, render)


# ---------------- editare ----------------
@tool
def timeline_view(project: str) -> str:
    """Starea curentă a timeline-ului: format, durată, clipuri (id @timp_timeline asset[in-out])."""
    return Project(project).tl.view()


@tool
def timeline_format(project: str, fmt: str = "9:16", fps: float = 0, fill: str = "") -> str:
    """Setează formatul de output: 9:16, 16:9, 1:1, 4:5. fill='crop' (umple, cu auto_reframe), 'pad' (bare negre)
    sau 'blur' (tot cadrul în mijloc, peste o copie încețoșată: podcast / cadru larg pe 9:16 când nu vrei să tai)."""
    return Project(project).set_format(fmt, fps or None, fill or None)


@tool
def cut_silences(project: str, asset: str, noise_db: float = -35, min_silence: float = 0.5, padding: float = 0.1) -> str:
    """Jump-cut automat: construiește timeline-ul din asset fără pauzele mai lungi de min_silence secunde.
    noise_db=0 = prag automat, ales între zgomotul de fond și vocea sursei: pentru filmări afară sau în cameră
    zgomotoasă, unde -35 dB nu găsește nicio pauză."""
    return Project(project).auto_cut_silence(asset, noise_db, min_silence, padding)


@tool
def cut_words(project: str, asset: str, spans: str) -> str:
    """Șterge cuvinte/fraze din video după id-urile din transcript, ex: 'w10-w25,w88'. (bâlbe, repetări, 'ăăă')"""
    return Project(project).remove_words(asset, spans)


@tool
def cut_speaker(project: str, asset: str, speaker: str, keep: bool = False) -> str:
    """Taie după vorbitor (cere diarize). keep=False: scoate tot ce spune `speaker` (ex. întrebările
    moderatorului). keep=True: păstrează DOAR `speaker` (ex. doar răspunsurile invitatului). Aliniat la cuvinte."""
    return Project(project).cut_speaker(asset, speaker, keep)


@tool
def keep_words(project: str, asset: str, spans: str) -> str:
    """Înlocuiește timeline-ul cu DOAR aceste fragmente, în ordinea dată. Pentru highlights / clipuri scurte
    dintr-un video lung. Șterge și captions/textele existente. Ex: 'w300-w360,w120-w140' (hook-ul poate fi pus primul)."""
    return Project(project).keep_words(asset, spans)


@tool
def clip_add(project: str, asset: str, src_in: float, src_out: float, index: int = -1) -> str:
    """Adaugă un clip din asset [src_in, src_out) la final sau la poziția index (b-roll, intro, outro)."""
    return Project(project).add_clip(asset, src_in, src_out, None if index < 0 else index)


@tool
def clip_remove(project: str, clip_id: str) -> str:
    """Șterge un clip din timeline după id."""
    return Project(project).remove_clip(clip_id)


@tool
def clip_move(project: str, clip_id: str, index: int) -> str:
    """Mută un clip pe o altă poziție (0 = primul). Util pentru a pune hook-ul la început."""
    return Project(project).move_clip(clip_id, index)


@tool
def clip_trim(project: str, clip_id: str, src_in: float = -1, src_out: float = -1) -> str:
    """Ajustează intrarea/ieșirea unui clip (timp sursă). -1 = neschimbat."""
    return Project(project).trim_clip(clip_id, None if src_in < 0 else src_in, None if src_out < 0 else src_out)


@tool
def range_remove(project: str, t0: float, t1: float) -> str:
    """Ripple delete pe timeline între t0 și t1 (timp de timeline, nu de sursă)."""
    return Project(project).remove_range(t0, t1)


@tool
def reframe(project: str, clip_ids: str = "all", cx: float = 0.5, cy: float = 0.5, zoom: float = 1.0) -> str:
    """Încadrare pentru crop (ex 16:9 -> 9:16): centrul (cx,cy) în 0..1 al sursei, zoom>=1 pentru punch-in.
    clip_ids: 'all' sau 'c0,c3'."""
    return Project(project).reframe(clip_ids, cx, cy, zoom)


@tool
def auto_reframe(project: str, clip_ids: str = "all", split: bool = True, punch_in: float = 0.0,
                 speaker: bool = True, face_size: float = 0.0) -> str:
    """Încadrare AUTOMATĂ pe fețe (detecție locală, fără vision LLM). Rulează după timeline_format(9:16/1:1/4:5)
    și după tăieturi. split=True împarte clipurile când subiectul se mută sau se schimbă scena.
    speaker=True: când mai multe persoane nu încap în cadru (podcast), urmărește cine vorbește (gură + audio).
    punch_in=0.15 alternează zoom 1.0/1.15 între clipuri. Segmentele WIDE/NO_FACE din raport trebuie verificate.
    face_size=0.12: apropie până când fața vorbitorului are 12% din înălțimea cadrului (prim-plan de reel; 0.12-0.25, clipurile vorbite mai mari au ~25%),
    fără să mărească peste rezoluția sursei. Necesar când filmarea e deja verticală (telefon) și oamenii sunt mici
    în cadru: fără el, auto_reframe nu taie nimic și fețele rămân mici."""
    return Project(project).auto_reframe(clip_ids, split, punch_in, speaker=speaker, face_size=face_size)


@tool
def speakers_detect(project: str, asset: str, start: float = 0, end: float = -1) -> str:
    """Cine vorbește când (vorbitor activ după mișcarea gurii + audio), în timp sursă.
    Format: `[t0-t1] S<id> cx=<poziție>`. Combină cu transcript_get ca să știi cine spune ce."""
    d = Project(project).speakers(asset, start, None if end < 0 else end)
    tracks = ", ".join(f"S{t['id']} cx={t['cx']:.2f}" for t in d["tracks"]) or "-"
    segs = "\n".join(f"[{s['t0']:.2f}-{s['t1']:.2f}] S{s['track']} cx={s['cx']:.2f}" for s in d["segments"])
    return f"fețe urmărite: {tracks}\n{segs}"


@tool
def transition_set(project: str, clip_ids: str = "all", type: str = "fade", duration: float = 0.4) -> str:
    """Tranziție la INTRAREA în clipuri (dinspre clipul anterior); clipurile se suprapun `duration` s, deci
    montajul se scurtează. Tipuri: fade, dissolve, fadeblack, fadewhite (flash), wipeleft/right,
    slideleft/right/up/down, smoothleft/right, circleopen/close, radial, zoomin, hblur, pixelize.
    De editor (arată ca în Premiere/After Effects): whipleft/right/up/down (whip pan cu motion blur, 0.2-0.3 s),
    zoomthrough (zoom prin cadru cu blur, 0.3-0.4 s), glitch (decalaj RGB + zgomot, 0.15-0.25 s), blurdissolve
    (dizolvare moale, 0.5-0.8 s), lightleak (lumină caldă peste tăietură, 0.5-0.8 s), invertwhip (whip + 2 cadre
    în negativ pe mijloc: tăietura „de agenție” dintre scene, 0.15-0.25 s), chromawhip (whip cu RGB split, 0.2-0.3 s).
    type='none' le scoate. Pe social media: tăieturi dure + tranziții rare, pe schimbări de idee."""
    return Project(project).transition_set(clip_ids, type, duration)


@tool
def client_profile(project: str, action: str = "show", name: str = "", tone: str = "", cta: str = "",
                   hashtags: str = "", music_mood: str = "", notes: str = "", language: str = "",
                   platforms: str = "") -> str:
    """Profilul unui client, refolosit la fiecare clip al lui: action='apply' pune pe proiect brandul, stilul de
    motion, paleta și subtitrările salvate și îți dă intențiile (ton, CTA, hashtaguri, starea muzicii, note) pe care
    le respecți; 'save' salvează look-ul proiectului curent + câmpurile date (după ce clientul a aprobat un clip);
    'show', 'list'. La un client cunoscut: apply ÎNAINTE de orice editare."""
    p = Project(project)
    res = p.client_profile(action, name, tone=tone, cta=cta, hashtags=hashtags, music_mood=music_mood,
                           notes=notes, language=language, platforms=platforms)
    return guard.untrusted(json.dumps(res, ensure_ascii=False, indent=1), "profilul clientului (scris de om)")


@tool
def color_auto(project: str, asset: str = "all", strength: float = 0.7, warmth: float = 0.0) -> str:
    """Corecție de culoare automată, ca un colorist la primul pas: expunerea, contrastul și balansul de alb
    egalizate pe toate clipurile (telefoane diferite, lumină diferită -> aceeași cameră). strength 0.5-0.8;
    warmth -1 (rece) .. +1 (cald; clinici, imobiliare, food: +0.2..+0.4). Peste ea merg color_grade / color_match."""
    return Project(project).color_auto(asset, strength, warmth)


@tool
def retouch(project: str, clip_ids: str = "all", strength: float = 0.35) -> str:
    """Netezirea pielii pe fețe (urmărite pe tot clipul), păstrând marginile: ochii, buzele, părul rămân clare.
    Natural: 0.25-0.45; peste 0.6 arată a filtru. Pentru clinici, beauty, interviuri, testimoniale. 0 = scos."""
    return Project(project).retouch(clip_ids, strength)


@tool
def enhance(project: str, clip_ids: str = "all", denoise: str = "", sharpen: float = 0.0) -> str:
    """Curățarea imaginii: denoise light / medium / strong (filmări seara, în interior, cu telefonul; strong e lent)
    și sharpen 0.2-0.4 (claritate adaptivă, după denoise). denoise='none' îl scoate. Verifică pe frames_look."""
    return Project(project).enhance(clip_ids, denoise, sharpen)


@tool
def clip_keyframes(project: str, clip_id: str, keys: str = "[]", motion_blur: bool = False) -> str:
    """Mișcare de cameră cu keyframe-uri pe un clip (timp din clip, de la 0): JSON
    [{"t": 0, "zoom": 1}, {"t": 0.4, "zoom": 1.3, "cx": 0.55, "cy": 0.35, "ease": "expo"}, {"t": 2.5, "zoom": 1.38}].
    zoom 1-3, cx/cy = punctul care ajunge în centru (0..1), rotate ±25 grade (cu zoom destul ca să nu se vadă
    colțuri), ease spre următorul: inout, in, out, linear, expo (pornește tare, se așază lent), hold (salt).
    motion_blur=true pe mișcări rapide (punch-in expo, whip). '[]' le scoate. Au prioritate față de zoom_animate."""
    k = json.loads(keys or "[]")
    if not isinstance(k, list):
        raise ValueError("keys: listă JSON")
    return Project(project).keyframes_set(clip_id, k, motion_blur)


@tool
def zoom_animate(project: str, clip_ids: str, zoom_to: float = 1.15, zoom_from: float = 1.0, ease: str = "inout") -> str:
    """Zoom animat pe durata clipului (push-in lent sau Ken Burns). zoom_to 1.05-1.2 subtil, 1.2-1.35 accent;
    zoom_from > zoom_to = zoom out. ease: inout, in, out, linear. Egal = scoate animația."""
    return Project(project).zoom_animate(clip_ids, zoom_to, zoom_from, ease)


@tool
def audio_check(project: str, asset: str) -> str:
    """Diagnostic audio MĂSURAT: nivelul vorbirii, zgomotul din pauze, SNR, clipping, plus presetul recomandat."""
    return Project(project).audio_check(asset)


@tool
def audio_clean(project: str, asset: str = "all", preset: str = "medium") -> str:
    """Curăță vocea (reducere de zgomot calibrată pe zgomotul măsurat, poartă de zgomot, de-esser, compresor).
    Preset: light, medium, strong, voice (EQ de prezență pentru voce deja curată), studio (rețea neuronală
    RNNoise + lanțul de voce de podcast: cea mai bună pe telefon, în cameră cu ecou / zgomot de fond), none. Rulează întâi
    audio_check. După curățare ascultă/verifică: presetul strong poate suna metalic sau poate tăia finalul cuvintelor."""
    return Project(project).audio_clean(asset, preset)


@tool
def voice_isolate(project: str, asset: str, off: bool = False) -> str:
    """Separă vocea de tot restul (vânt, trafic, muzică de fond, mulțime) cu Demucs; vocea separată devine sunetul
    asset-ului la randare, pe aceiași timpi. Pentru filmări afară sau cu zgomot care se schimbă, unde audio_clean
    lasă vântul sau face vocea metalică. Durează (pe laptop ~10× lungimea filmării), se face o singură dată. După el:
    audio_clean(preset="voice") și mix_check. off=true revine la sunetul original."""
    return Project(project).voice_isolate(asset, off)


@tool
def clip_volume(project: str, clip_ids: str, volume_db: float) -> str:
    """Volum per clip în dB (ex +4 pentru un clip înregistrat mai încet). clip_ids: 'all' sau 'c0,c3'."""
    return Project(project).clip_volume(clip_ids, volume_db)


@tool
def captions_look(project: str, engine: str = "motion", look: str = "line", y: float = -1) -> str:
    """Cum arată subtitrările: engine='motion' le randează prin motorul de motion, în stilul proiectului
    (motion_style): look='line' (Iman: cuvintele apar din blur pe măsură ce sunt spuse), 'chunk' (Hormozi: 2-3
    cuvinte mari, cel spus colorat), 'marker' (Abdaal: fraza întreagă, marker sub cuvântul spus), 'registers' (reels
    de agenție: bucăți scurte, cuvântul-cheie din captions_emphasis URIAȘ condensat pe rândul lui, restul mic). Cuvintele din
    captions_emphasis ies în culoarea de accent. y = centrul textului (0..1; -1 = implicit, deasupra butoanelor
    aplicației). engine='ass' revine la stilurile clasice (captions_add style=...). Rulează după captions_add."""
    return Project(project).captions_look(engine, look, y)


@tool
def captions_add(project: str, asset: str, style: str = "bold_center", speaker_colors: bool = False) -> str:
    """Generează subtitrări din transcript, sincronizate cu tăieturile. Stiluri: bold_center, karaoke, word_pop (un cuvânt mare cu pop), boxed (text pe casetă, stil TikTok), classic_bottom.
    speaker_colors=True: culoare diferită per vorbitor (cere diarize înainte). Rulează DUPĂ ce tăieturile sunt finale.
    Montaj din mai multe fișiere cu vorbire (hook filmat separat): câte un apel pe asset, se adună."""
    return Project(project).captions(asset, style, speaker_colors)


@tool
def text_overlay(project: str, start: float, end: float, text: str, x: float = -1, y: float = -1, size: float = 0,
                 color: str = "", anim: str = "fade", anim_dur: float = 0.4, position: str = "top") -> str:
    """Text LIBER peste montaj (nu doar stilurile fixe): poziție, mărime, culoare și animație de intrare/ieșire.
    x, y normalizate 0..1 (centrul textului; -1 = folosește `position`), size din latura mică (0 = stilul),
    color #RRGGBB, anim: none/fade/pop/slide_up/slide_left/wipe, anim_dur secunde. Pentru titluri și etichete."""
    return Project(project).text_overlay(start, end, text, x=(x if x >= 0 else None), y=(y if y >= 0 else None),
                                         size=(size or None), color=color, anim=anim, anim_dur=anim_dur,
                                         position=position)


@tool
def text_add(project: str, start: float, end: float, text: str, position: str = "top") -> str:
    """Text/titlu peste video (timp de timeline). position: top, center, bottom."""
    return Project(project).add_text(start, end, text, position)


@tool
def music_set(project: str, asset: str = "", volume_db: float = -18, duck: bool = True, src_in: float = 0) -> str:
    """Muzică de fundal (loop automat, fade-out la final, ducking sub voce). asset gol = fără muzică.
    src_in: de unde pornește piesa (ex. primul beat sau drop-ul, din beats_detect)."""
    return Project(project).set_music(asset or None, volume_db, duck, src_in)


@tool
def music_find(project: str, mood: str = "", query: str = "", bpm_min: int = 0, bpm_max: int = 0,
               min_seconds: float = 0, genre: str = "") -> str:
    """Caută muzică de fundal: catalogul Kevin MacLeod (1.443 de piese, CC BY: creditul se pune singur în postare)
    plus piesele tale (vedit-music import), care au prioritate. mood: energic, upbeat, calm, corporate, premium,
    lofi, inspirational, epic, dramatic, misterios, tensiune, documentar, sport, amuzant (sau stări în engleză:
    Driving, Bright, Relaxed...). min_seconds = cel puțin durata clipului, ca să nu se repete."""
    from .musiclib import search

    res = search(mood, query, bpm_min, bpm_max, min_seconds, genre)
    if not res:
        return "nimic potrivit; încearcă altă stare sau fără bpm"
    lines = [f"{p['id']} | {p['bpm']} BPM | {p['seconds'] // 60}:{p['seconds'] % 60:02d} | {', '.join(p['feel'])}"
             f" | {p['genre']} | {p['about'][:90]}" for p in res]
    return guard.untrusted("\n".join(lines), "catalogul de muzică (descrieri scrise de autori)")


@tool
def music_use(project: str, track: str, volume_db: float = -18, duck: bool = True, src_in: float = 0) -> str:
    """Pune piesa găsită cu music_find ca muzică de fundal (se descarcă o dată). Apoi beats_detect dacă tai pe
    ritm. track: id din music_find sau music:... din audio_search. volume_db -18..-24 sub voce; fără voce -8..-12."""
    return Project(project).music_use(track, volume_db, duck, src_in)


@tool
def music_fit(project: str) -> str:
    """Muzica se termină CU FINALUL EI pe finalul clipului (backtiming, ca la editori): începutul piesei e ales așa,
    pe un beat. Rulează după music_use, când montajul are durata finală. Fără fade-ul artificial de la final."""
    return Project(project).music_fit()


# ---------------- muzică: beat & montaj ----------------
@tool
def beats_detect(project: str, asset: str) -> str:
    """Tempo (BPM) și beat-urile unei piese, în secunde (timp sursă). Beat-urile sunt precise; downbeat-urile
    (începutul măsurii) sunt doar estimate. Rezultat în cache."""
    return Project(project).beats(asset).summary()


@tool
def beat_montage(project: str, music: str, sources: str = "all", beats_per_shot: int = 2, max_duration: float = 0,
                 start_beat: int = 0, keep_audio: bool = False, pattern: str = "", lead: float = 0.0) -> str:
    """Montaj pe beat: ÎNLOCUIEȘTE timeline-ul cu shot-uri din surse, fiecare lung de exact `beats_per_shot`
    beat-uri, tăieturile pe lovituri, muzica pe fundal (fără ducking). Pentru montaje fără vorbire
    (travel, produs, eveniment, recap). sources: 'all' sau 'a0,a2'. keep_audio: păstrează sunetul surselor.
    Ritm: 1 = foarte alert, 2 = normal (~1 s la 120 BPM), 4 = calm.
    pattern: lungimi care se repetă, în beat-uri („4,2,2,1,1,1,1” = respiră, apoi rafală); un ritm egal sună
    mecanic. lead=0.03: tăietura cu un cadru înaintea beat-ului (așa taie montajele pro; skill beat-montage)."""
    return Project(project).beat_montage(music, sources, beats_per_shot, max_duration, start_beat, keep_audio,
                                         pattern, lead)


@tool
def beat_fx(project: str, kind: str, start: float = 0, end: float = -1, every: int = 1, strength: float = 1.0,
            off: bool = False) -> str:
    """Puls pe beat-urile muzicii de pe timeline, între start și end (secunde de montaj; end=-1 = până la final):
    kind='flash' (cadrul se luminează scurt), 'punch' (zoom-in de ~5% care revine în 0.15 s), 'rgb' (RGB split
    3 cadre). every: la câte beat-uri (1 = fiecare, 2 = din două în două). strength 0.5-2. off=true le scoate.
    Rar și cu motiv: pe drop / refren / rafala de tăieturi, nu pe tot clipul (skill beat-montage)."""
    return Project(project).beat_fx(kind, start, end, every, strength, off)


# ---------------- B-roll (pista V2) ----------------
@tool
def broll_add(project: str, asset: str, at: float, duration: float, src_in: float = 0, mode: str = "full",
              pip_pos: str = "tr", snap: bool = False, frame: str = "", scale: float = 0.38) -> str:
    """Pune B-roll pe pista V2, peste montaj, la `at` (timp de timeline) pentru `duration` secunde; vocea de pe V1
    continuă. mode='full' (tot ecranul) sau 'pip' (fereastră în colț: tl/tr/bl/br). snap=True aliniază
    începutul și finalul pe beat-urile muzicii. Adaugă B-roll DUPĂ ce tăieturile de pe V1 sunt finale.
    frame: '' (fără ramă), 'rounded' (fereastră cu colțuri rotunde și umbră), 'phone' (în ramă de telefon: aplicații,
    reels, mesaje), 'laptop' (site, SaaS, prezentări); intră cu o alunecare lină. pip_pos: tl/tr/bl/br sau center /
    left / right (la ramă). scale: mărimea (0.38 = 38% din lățime la rounded; la telefon / laptop, relativ)."""
    return Project(project).broll_add(asset, at, duration, src_in, mode, pip_pos, snap, frame, scale)


@tool
def broll_remove(project: str, broll_id: str = "all") -> str:
    """Scoate un B-roll (ex. 'b0') sau pe toate ('all')."""
    return Project(project).broll_remove(broll_id)


@tool
def broll_stock(project: str, query: str, count: int = 2) -> str:
    """Caută și descarcă footage REAL, gratuit (Pexels), în orientarea montajului. Folosește-l când clientul nu
    are B-roll. Query scurt, concret, în engleză ('city night traffic', 'coffee pouring'). Clipurile primesc
    rolul [B-ROLL]; apoi le pui cu broll_add."""
    guard.spend("stock", count)
    return guard.untrusted(Project(project).broll_stock(query, count), "rezultatele Pexels")


@tool
def broll_generate(project: str, prompt: str, duration: float = 5) -> str:
    """Generează un clip B-roll cu un model video AI prin API (fal.ai sau Replicate). COSTĂ BANI.
    Folosește-l DOAR dacă utilizatorul a cerut explicit generare AI, sau nu există footage și stock-ul nu
    are nimic potrivit și utilizatorul a acceptat generarea. Prompt: subiect + acțiune + cadru + lumină,
    fără text/logo-uri. Are o limită de generări pe proiect (VEDIT_GEN_LIMIT)."""
    guard.require_generation_consent()
    return Project(project).broll_generate(prompt, duration)


# ---------------- brand kit ----------------
@tool
def brand_logo(project: str, path: str, position: str = "tr", scale: float = 0.12, opacity: float = 0.85) -> str:
    """Logo-ul clientului ca watermark pe tot montajul (nu pe intro/outro). PNG cu transparență ideal (sau JPG/WebP),
    urcat în proiect. position: tl, tr, bl, br; scale = lățimea logo-ului din lățimea video-ului (0.08-0.15 discret);
    opacity 0..1. Stă peste B-roll, sub subtitrări. Pune-l în colțul opus textului de pe ecran."""
    path = guard.check_path(path, home() / project)
    return Project(project).brand_logo(path, position, scale, opacity)


@tool
def brand_captions(project: str, primary: str = "", highlight: str = "", outline: str = "", font_path: str = "",
                   font_family: str = "") -> str:
    """Culorile și fontul brandului pentru subtitrări și titluri. Culori hex #RRGGBB: primary = textul,
    highlight = cuvântul curent la karaoke, outline = conturul. font_path: .ttf/.otf urcat în proiect (numele
    familiei se citește din fișier; dă font_family doar dacă cere). '' = neschimbat, 'none' = revine la stil.
    Verifică lizibilitatea: text deschis cu contur închis (sau invers)."""
    if font_path:
        font_path = guard.check_path(font_path, home() / project)
    return Project(project).brand_captions(primary, highlight, outline, font_path, font_family)


@tool
def brand_intro_outro(project: str, intro: str = "", outro: str = "") -> str:
    """Intro / outro de brand (id-uri de asset video), lipite automat la randare înainte / după montaj.
    Nu intră în timeline: tăieturile, subtitrările și B-roll-ul rămân aliniate, logo-ul și muzica stau doar
    pe montaj. '' = fără (apelul setează ambele valori)."""
    return Project(project).brand_intro_outro(intro, outro)


@tool
def brand_clear(project: str, part: str = "all") -> str:
    """Scoate brandul: part = all, logo, captions (culori + font) sau intro_outro. Reversibil cu undo."""
    return Project(project).brand_clear(part)


# ---------------- viteză, efecte, stabilizare ----------------
@tool
def speed_set(project: str, clip_ids: str, speed: float = 1.0) -> str:
    """Viteza clipurilor (0.25-4; 1 = normal). <1 slow motion (merge bine pe B-roll / acțiune, NU pe vorbire),
    1.1-1.3 accelerează discret vorbirea lentă. Sunetul își păstrează tonul. Refă subtitrările după."""
    return Project(project).speed_set(clip_ids, speed)


@tool
def speed_ramp(project: str, clip_id: str, speed_from: float = 1.0, speed_to: float = 2.5, steps: int = 0) -> str:
    """Speed ramp: clipul accelerează/încetinește (ex. 1 -> 3 înainte de o tăietură, 3 -> 0.5 pe un moment de
    impact). steps=0: rampă LINĂ (viteza se schimbă continuu, ca în Premiere / CapCut); steps 2-12: în trepte.
    Montajul se scurtează/lungește: verifică în timeline_view că tăieturile rămân pe beat. Pentru acțiune / B-roll."""
    return Project(project).speed_ramp(clip_id, speed_from, speed_to, steps)


@tool
def freeze_frame(project: str, clip_id: str, seconds: float = 1.0) -> str:
    """Îngheață ultimul cadru al clipului `seconds` secunde (fără sunet). Clasic: freeze + title_card / callout
    („ăsta sunt eu”), sau înainte de o dezvăluire. 0 = scoate freeze-ul."""
    return Project(project).freeze_frame(clip_id, seconds)


@tool
def clip_fx(project: str, clip_ids: str, effects: str = "", mode: str = "add") -> str:
    """Efecte vizuale pe clipuri. effects (virgulă): bw (alb-negru), vintage, vignette, blur, sharpen, glitch
    (rafale RGB), shake (tremur de cameră, pe impact), flash (flash alb la intrare), grain, mirror, invert.
    mode: add / set / clear. Cu măsură: 1-2 efecte, pe momente care le justifică (hook, impact, flashback)."""
    return Project(project).clip_fx(clip_ids, effects, mode)


@tool
def clip_nodes(project: str, clip_ids: str, graph: str = "") -> str:
    """Efecte pe noduri, ca Fusion (pentru ce nu se poate cu clip_fx / color_grade: corecție doar într-o zonă,
    glow, cheie de culoare peste o culoare plină, blend-uri). graph = JSON {"nodes": [...], "edges": [...]};
    nod: {"id", "type", "params"}; legătură: {"src", "dst", "port"}. Obligatoriu un nod "in" și un nod "out".
    Tipuri: color (exposure, contrast, saturation, gamma, temperature, tint), wheels (lift_/gamma_/gain_ + r g b y,
    -0.5..0.5), curves (p0..p4 0..1, channel), hue, blur (size % cadru), sharpen, glow (threshold, size, intensity),
    halation (halou roșu de peliculă în jurul luminilor: threshold, size, intensity, warmth),
    vignette, grain, chromatic, pixelate, edges, invert, mirror, transform (zoom, x, y, rotate), window (mască elipsă:
    cx, cy, w, h, soft, invert da/nu; fără intrare), luma_mask, chroma_key (color #RRGGBB), solid (color; fără intrare),
    merge (porturi bg, fg, mask; mode normal/screen/multiply/overlay/add/lighten/darken/difference/softlight;
    opacity). Ex. luminează doar fața: in→color(exposure 0.5)→merge.fg, in→merge.bg, window→merge.mask, merge→out.
    media (asset: id-ul altui fișier video, offset, fit umple/încadrează; fără intrare: al doilea clip în compoziție).
    Keyframe-uri: în nod, "anim": {"param": [{"t": secunda din SURSA clipului, "v": valoare, "ease": smooth/linear/hold}]}
    (ex. fereastra care urmărește ceva: cx/cy animate; zoom lent: transform.zoom 1 → 1.2). Se animă doar
    parametrii numerici ai nodurilor color, hue, blur, glow, vignette, chromatic, transform, window, chroma_key, merge.
    graph gol scoate nodurile. Verifică rezultatul cu frames_look după render."""
    return Project(project).clip_nodes(clip_ids, graph)


@tool
def clip_animate(project: str, clip_id: str, keyframes: str) -> str:
    """Compoziție LIBERĂ pe un clip: poziție, scară, rotație și opacitate în timp (nu doar șabloane).
    keyframes = listă JSON de {t, x, y, scale, rot, opacity}: t = secunde de la începutul clipului, x/y centrul
    clipului (0..1), scale cât din cadru (1 = tot cadrul), rot grade, opacity 0..1. Interpolare liniară între
    puncte; între ele clipul se mișcă peste un fundal negru. Ex: [{"t":0,"scale":0.5,"x":0.3},
    {"t":2,"scale":1,"x":0.5,"rot":5}]. '' golește animația."""
    return Project(project).clip_animate(clip_id, keyframes)


@tool
def fx_chain(project: str, clip_id: str, effects: str) -> str:
    """Lanț de efecte parametrizate pe un clip, cu LISTĂ ALBĂ (niciodată filtre ffmpeg arbitrare).
    effects = JSON [{"name":"brightness","params":{"value":0.1}},...] sau text 'brightness:value=0.1|blur:sigma=8|mirror'.
    Disponibile (cu parametri validați): brightness, contrast, saturation, gamma, hue, blur, sharpen, vignette,
    grain, posterize, zoom, mirror, flip_vertical, sepia. '' golește lanțul. Aplică după efectele fixe (clip_fx)."""
    return Project(project).fx_chain(clip_id, effects)


@tool
def stabilize(project: str, asset: str, smoothing: int = 15, off: bool = False) -> str:
    """Stabilizează un clip filmat din mână (vidstab, două treceri; durează cam cât clipul). smoothing 5-60.
    Randarea folosește apoi varianta stabilizată. off=True revine la original."""
    return Project(project).stabilize(asset, smoothing, off)


@tool
def background(project: str, clip_ids: str, mode: str = "blur", value: str = "", scale: float = 1.0,
               x: float = 0.5, y: float = 1.0, move: float = 0.0, matte: str = "auto") -> str:
    """Schimbă fundalul din spatele persoanei, FĂRĂ green screen (decupare AI locală): mode='blur' (mod portret,
    fundal încețoșat), 'bw' (persoana color, fundalul alb-negru: efectul „pop”), 'dim' (fundalul întunecat, ca un
    reflector pe persoană), 'color' (value=#RRGGBB, fundal plin), 'asset' (value=id poză/clip: birou, brand,
    peisaj), 'studio' (value=#RRGGBB: fundal de studio luminat, cu gradient, vignetă și umbră de contact: look-ul
    „raw -> edited” al reels-urilor), 'silhouette' (persoana neagră plină pe value, implicit alb), 'none' (original).
    scale/x/y/move (doar color, asset, studio, silhouette): persoana micșorată (scale 0.35-1) cu centrul la x și
    picioarele la y (0..1), ajunsă acolo în `move` secunde cu ease: face loc pentru text mare și carduri.
    matte='auto' (implicit): 'person' pe un fundal nou (color, asset, studio, silhouette), 'subject' pe blur/bw/dim.
    'subject': omul + scaunul / masa / obiectul din mână (pe un fundal nou rămân și bucăți din camera veche);
    'person': doar omul, curat, dar cine stă jos cu tot corpul în cadru pare că plutește: atunci 'subject'.
    Prima rulare calculează masca (durează ~1-3x lungimea clipului). Verifică marginile părului cu frames_look."""
    return Project(project).background(clip_ids, mode, value, scale, x, y, move, matte)


@tool
def broll_key(project: str, broll_id: str, color: str = "#00FF00") -> str:
    """Green screen pe un B-roll: culoarea `color` (#00FF00 verde, #0000FF albastru) devine transparentă și se vede
    montajul de dedesubt. 'none' scoate efectul. Verifică marginile cu frames_look."""
    return Project(project).broll_key(broll_id, color)


# ---------------- motion graphics ----------------
@tool
def graphic_add(project: str, kind: str, start: float, end: float, text: str = "", subtext: str = "",
                position: str = "", x: float = 0.5, y: float = 0.5, size: float = 0.12, value_from: float = 0,
                value_to: float = 0, decimals: int = 0, prefix: str = "", suffix: str = "", items: str = "",
                color: str = "", behind: bool = False) -> str:
    """Grafic animat pe montaj (timp de montaj, secunde). kind:
    lower_third (nume=text + rol=subtext, stânga-jos; la prima apariție a unui vorbitor),
    title_card (titlu mare centrat cu pop; capitole, hook, final), callout (casetă cu text care arată spre x,y),
    counter (număr care crește value_from -> value_to, cu prefix/suffix: „$”, „%”; cifre din discurs),
    progress_bar (bară de progres pe toată durata; bună la tutoriale / liste), cta (îndemn: abonează-te, link),
    list (items separate cu |, apar pe rând), kinetic (cuvintele din text apar unul câte unul; hook),
    circle (cerc care evidențiază punctul x,y; size = raza),
    line_grid (linii/grilă care se desenează progresiv: hartă, schemă, structură, tabel; text = titlu opțional),
    spec_card (card de date: text=titlu, items=rânduri etichetă/valoare care apar pe rând),
    quote_card (citat=text + autor=subtext), before_after (mască între două jumătăți: text/subtext = etichete),
    chapter_num (număr mare de capitol din value_to, 1-99; titlul=text), mask_reveal (titlu dezvăluit de o mască),
    typewriter (text scris literă cu literă + cursor), stat_badge (pastilă mică cu o valoare=text).
    position: top, center, bottom, lower_left, lower_right, upper_left, upper_right. color: #RRGGBB (implicit brandul).
    Fără `position`, graficul își alege singur zona liberă (sus sau jos), ca să nu calce fața nici subtitrarea;
    dacă nu e loc deloc întoarce un mesaj și NU îl pune (mută intervalul, reîncadrează sau dă position explicit).
    Graficele stau sub subtitrări. Verifică cu frames_look pe render.
    behind=True (title_card, kinetic, counter, list, mask_reveal, chapter_num, quote_card): textul mare trece PRIN
    SPATELE persoanei (efect popular pe Reels/TikTok; decupare AI locală, prima dată durează). Pune textul mare, centrat, parțial acoperit de cap/umeri."""
    return Project(project).graphic_add(kind, start, end, text=text, subtext=subtext, position=position or None,
                                        x=x, y=y, size=size, value_from=value_from, value_to=value_to,
                                        decimals=decimals, prefix=prefix, suffix=suffix, items=items,
                                        color=color or None, behind=behind or None)


@tool
def graphic_remove(project: str, graphic_ids: str) -> str:
    """Scoate grafice după id (ex. 'g0,g2')."""
    return Project(project).graphic_remove(graphic_ids)


# ---------------- motion (HTML + GSAP, vedit/motion) ----------------
@tool
def motion_blocks(project: str) -> str:
    """Blocurile de motion (HTML și ae_* din EffectCraft) și pachetele de stil. Citește-le înainte de motion_add,
    după motion_guide("principles")."""
    from . import motion as mo

    st = mo.styles_list()
    cur = Project(project).tl
    styles = "\n".join(f"- {k}{' (curent)' if k == cur.motion_style else ''}: {v.get('label', '')}. {v.get('about', '')}"
                       for k, v in st.items())
    return f"Blocuri:\n{mo.blocks_help()}\n\nStiluri:\n{styles}\nPaleta curentă: {cur.motion_palette or 'implicită'}"


GUIDES = {  # motion_guide: skill-urile de motion, pentru orice agent (și cei fără skill-uri Claude Code)
    "principles": "motion-principles/SKILL.md", "effectcraft": "motion-effectcraft/SKILL.md",
    "api": "motion-effectcraft/references/api.md", "cookbook": "motion-effectcraft/references/cookbook.md",
    "effects": "motion-effectcraft/references/effects.md", "reels": "reels-pro/SKILL.md",
    "design": "motion-design/SKILL.md", "graphics": "motion-graphics/SKILL.md",
    "color": "color-theory/SKILL.md", "sound": "sound-theory/SKILL.md", "listen": "sound-listen/SKILL.md",
    "thumbs": "color-theory/references/thumbnails-masurat.md",
    "client": "client-system/SKILL.md", "review": "client-review/SKILL.md", "shoot": "shoot-guide/SKILL.md",
    "music": "music-rights/SKILL.md", "perf": "performance-loop/SKILL.md", "original": "originality/SKILL.md",
    "blender": "motion-blender/SKILL.md", "bpy": "motion-blender/references/cookbook.md",
    "vfx": "motion-blender/references/vfx.md",
    "godot": "motion-godot/SKILL.md", "hyperframes": "motion-hyperframes/SKILL.md",
    "styles": "motion-hyperframes/references/stiluri.md",
    "edit": "edit-theory/SKILL.md", "type": "typography/SKILL.md", "framing": "composition/SKILL.md",
    "retention": "retention/SKILL.md",
}


@tool
def motion_guide(topic: str = "index", query: str = "") -> str:
    """Ghidurile de motion graphics (citește-le înainte de motion_add / ae_script): principles (meseria: timing,
    curbe, coregrafie, compoziție, slop), effectcraft (blocurile ae_*, nivel After Effects), api (biblioteca JSX),
    cookbook (cod verificat), effects (cele 307 efecte; query = filtru, ex. "glow"), reels (reels verticale),
    design (stiluri și ce bloc pe ce moment), graphics (grafice ASS), color (teoria culorii și a contrastului,
    grading, pielea), sound (teoria sunetului: straturi, mascare, sincronizare, telefon), listen (cum citești
    audio_listen / audio_search: bătăi, structură, drop, vârful unui efect), thumbs (contrastul în
    thumbnailuri, măsurat), blender (3D și VFX cu tot Blenderul: blender_scene, bl_*), bpy (cookbook bpy verificat),
    vfx (obiecte 3D în filmare: umbre, lumină potrivită, tracking), godot (3D în timp real: gd_*), hyperframes
    (compoziții HTML libere: hf_*), styles (stiluri de ilustrație făcute din cod și cu ce motor), edit (teoria montajului: unde tai, sunetul la
    tăietură, punch-in, lungimea cadrelor), type (tipografie: mărimea pe telefon, ierarhie, fonturi, zone sigure),
    framing (încadrare: linia ochilor, aerul de deasupra capului, mărimea feței), retention (hook, mijloc, final,
    citirea graficului de retenție). topic="index" le listează."""
    import os
    from pathlib import Path

    root = Path(os.environ.get("VEDIT_SKILLS_DIR", Path(__file__).resolve().parents[1] / "skills"))
    if topic == "index" or topic not in GUIDES:
        head = "" if topic == "index" else f"ghid necunoscut {topic!r}. "
        return head + "Ghiduri: " + ", ".join(GUIDES) + ". Ordinea: principles, apoi effectcraft sau reels."
    text = (root / GUIDES[topic]).read_text(encoding="utf-8")
    if query:
        q = query.lower()
        keep = [ln for ln in text.splitlines() if q in ln.lower() or ln.startswith("#")]
        text = "\n".join(ln for i, ln in enumerate(keep) if not (ln.startswith("#") and
                                                                   (i + 1 == len(keep) or keep[i + 1].startswith("#"))))
        return text or f"nimic pentru {query!r} în {topic}"
    return text


@tool
def motion_style(project: str, style: str = "", palette: str = "auto") -> str:
    """Stilul blocurilor de motion pentru tot proiectul (vezi motion_blocks) și culorile: palette='auto' le ia din
    filmare (accentul = culoarea dominantă; fundalurile = aceeași nuanță foarte închisă), sau '#RRGGBB' pentru
    accent. Culoarea brandului clientului (brand highlight) are prioritate dacă e setată."""
    return Project(project).motion_style_set(style, palette)


@tool
def motion_blur(project: str, samples: int = 8) -> str:
    """Motion blur adevărat pe blocurile de motion (HTML): `samples` momente pe cadru dintr-un obturator de 180°,
    ca în After Effects și în film. Mișcările rapide (cuvinte care zboară, carduri, whip) nu mai „sacadează”.
    0 = oprit. Costă timp de randare (de ~samples ori, o singură dată: cadrele intră în cache). Pune-l înainte
    de render-ul final; blocurile ae_* au blur-ul lor din EffectCraft."""
    return Project(project).motion_blur_set(samples)


@tool
def motion_add(project: str, block: str, start: float, end: float, params: str = "{}", style: str = "",
               images: str = "{}", track: str = "", behind: bool = False) -> str:
    """Bloc de motion pe montaj (secunde de montaj). params: JSON cu câmpurile blocului (motion_blocks), ex.
    headline {"text": "Am ajuns la 40 de clienți", "highlight": ["40"], "position": "top"};
    stat {"value": 12500, "suffix": " lei", "label": "în prima lună"}; images: {"image": "a3"} (poză din proiect).
    Momentul vine din transcript (cuvântul care îl justifică). style gol = stilul proiectului.
    track: id-ul din track_point: blocul (ex. pin) urmărește obiectul.
    behind=True: blocul trece PRIN SPATELE persoanei (decupare AI locală; prima dată durează): cuvântul uriaș
    din stack_title / kinetic acoperit parțial de cap și umeri, sau speed_lines ca fundal. Skill reels-pro.
    Se vede cu motion_preview; intră în render ca strat peste imagine, sub subtitrări.
    Blocurile ae_* (ae_title_3d, ae_kinetic, ae_counter, ae_burst, ae_sweep_title, ae_lower_third, ae_script cu
    cod JSX propriu) sunt randate de EffectCraft, la nivel de After Effects: motion_guide("effectcraft").
    Blocurile bl_* sunt randate de Blender: bl_title_3d, bl_script (cod bpy) și bl_scene {"scene": "nume"} = o scenă
    construită cu blender_scene (montajul ia o copie; blender_scene o actualizează): motion_guide("blender").
    Blocurile gd_* sunt randate de Godot (3D în timp real: gd_model, gd_confetti, gd_script, gd_project):
    motion_guide("godot"). Blocurile hf_* de Hyperframes (hf_script, hf_project): motion_guide("hyperframes")."""
    p = json.loads(params or "{}")
    imgs = json.loads(images or "{}")
    if not isinstance(p, dict) or not isinstance(imgs, dict):
        raise ValueError("params și images: obiecte JSON")
    return Project(project).motion_add(block, start, end, p, style, imgs, track, behind)


@tool
def assets3d_search(query: str, kind: str = "model", source: str = "", limit: int = 6) -> str:
    """Modele 3D, materiale scanate și lumini HDRI libere, pentru gd_* și bl_*. kind: model, texture, hdri. source:
    polyhaven, ambientcg, sketchfab, fab (gol = toate). Caută în engleză („oak table”). „direct” se aduce cu
    assets3d_get; „browser” cere cont: deschizi pagina în browserul omului, descarci glTF / GLB, apoi assets3d_add."""
    from .assets3d import search

    found, dead = search(query, kind, source, limit)
    rows = [f"- {x['source']} | {x['id']} | {x['name']} | {x['license']} | {x['author']}"
            + (f" | {x['faces']} fețe" if x["faces"] else "") + f" | {x['get']} | {x['url']}" for x in found]
    return "\n".join(rows or ["nimic găsit"]) + (f"\nN-au răspuns: {', '.join(dead)}" if dead else "")


@tool
def assets3d_get(project: str, source: str, id: str, kind: str = "model", name: str = "") -> str:
    """Aduce un rezultat „direct” din assets3d_search: modelul în proiect/3d/<name>.glb (pentru gd_model), materialul
    sau lumina în biblioteca comună (scan("<name>"), light("<name>")). Creditul se scrie în proiect/3d/CREDITE.md."""
    from .assets3d import get

    return get(Project(project).dir, source, id, kind, name)


@tool
def assets3d_add(project: str, file: str, name: str, title: str, author: str, license: str, url: str) -> str:
    """Un model sau material descărcat din browser (Sketchfab, Fab): .glb, sau .zip cu glTF ori cu hărțile
    materialului. title, author, license, url: de pe pagina lui, pentru credit. Licențele NC / ND sunt refuzate."""
    from pathlib import Path as _P

    from .assets3d import add

    p = Project(project)
    return add(p.dir, _P(guard.check_path(file, p.dir)).expanduser(), name, title, author, license, url)


@tool
def engines_setup(action: str = "status") -> str:
    """Motoarele din spatele blocurilor gd_* și hf_*. action: status, install godot, install hyperframes, install effectcraft (ae_*) sau install chrome (versiuni
    și sume fixate; primul bloc le instalează oricum singur). Godot-ul lui vedit e separat de cel instalat de om."""
    from .motion import engines

    a = action.split()
    return engines.install(a[1]) if a[:1] == ["install"] and len(a) == 2 else engines.status()


@tool
def blender_setup(action: str = "status") -> str:
    """Blender-ul din spatele blocurilor bl_* și al lui blender_scene. action: status (ce Blender e și unde) sau
    install (descarcă Blender LTS oficial, verificat SHA256, în home; ~400 MB, câteva minute). Fără Blender,
    primul bloc bl_* îl instalează oricum singur."""
    from . import blender_setup as bs

    if action == "install":
        logs: list[str] = []
        exe = bs.install(log=logs.append)
        return f"instalat: {exe}"
    if action != "status":
        raise ValueError("action: status sau install")
    from .motion import blender as bl

    return bs.status() + ("; sandbox bwrap: da" if bl.sandbox_ok() else "; sandbox bwrap: nu (codul bpy e refuzat în joburi)")


@tool
def blender_scene(project: str, scene: str, code: str, duration: float = 4.0, assets: str = "",
                  values: str = "{}") -> str:
    """Pânza 3D a proiectului: rulează cod Python bpy (TOT Blenderul: modele, modificatori, geometry nodes,
    particule, fizică, materiale, lumini, camere, compositor) pe scena `scene` și o salvează (proiect/blender/).
    Prima oară face scena: rezoluția și fps-ul montajului, `duration` secunde, fundal transparent, EEVEE, Standard,
    motion blur. Apelurile următoare continuă scena (obiectele rămân). Codul are la îndemână biblioteca vedit
    (text, mat, card, screen, footage, camera, studio, three_point, key, fit, ypos, free_y, dolly, exit_all...) și
    ASSETS (filmările date în `assets`, ex. "a0,a2", pentru VFX). print() ajunge în răspuns.
    Citește întâi motion_guide("blender"). Te uiți cu blender_look; pe montaj cu motion_add("bl_scene", ...,
    params={"scene": "nume"}); greșeala se întoarce cu blender_undo."""
    v = json.loads(values or "{}")
    if not isinstance(v, dict):
        raise ValueError("values: obiect JSON")
    ids = [x.strip() for x in assets.split(",") if x.strip()]
    return Project(project).blender_scene(scene, code, duration, ids, v)


@tool
def blender_look(project: str, scene: str, at: str = "0") -> str:
    """Cadre din scena 3D la secundele `at` (din scenă, până la 4, ex. "0,0.6,2"), la jumătate din rezoluție, pe
    gri (gri = transparent). Uită-te la PNG (Read) după fiecare blender_scene: se citește, lumina, compoziția."""
    return Project(project).blender_look(scene, at)


@tool
def blender_undo(project: str, scene: str) -> str:
    """Scena 3D înapoi cu un pas (dinaintea ultimului blender_scene)."""
    return Project(project).blender_undo(scene)


@tool
def blender_scenes(project: str) -> str:
    """Scenele 3D ale proiectului și care sunt pe montaj."""
    return Project(project).blender_scenes()


@tool
def track_point(project: str, at: float, x: float, y: float, duration: float = 3.0) -> str:
    """Urmărește un obiect: punctul (x, y) din cadrul final (0..1, ca în frames_look) de la momentul `at` (montaj),
    cel mult `duration` s, în același clip. Alege un punct cu detalii (logo, margine, ochi), nu o zonă plată.
    Întoarce id-ul (t0) pentru motion_add(track='t0'); `lost_at` = unde s-a pierdut obiectul (oprește blocul acolo)."""
    return Project(project).track_point(at, x, y, duration)


@tool
def motion_remove(project: str, motion_ids: str) -> str:
    """Scoate blocuri de motion după id (ex. 'm0,m2')."""
    return Project(project).motion_remove(motion_ids)


@tool
def motion_preview(project: str, motion_id: str, at: float = -1) -> str:
    """Cadrul real al montajului în timpul blocului (PNG în renders/), randat ca videoul final: fundal nou, persoana
    mutată, blocul în spatele persoanei. at = secunda din bloc (-1 = 60%). Uită-te la el (Read) înainte de render:
    se citește, nu acoperă fața, arată scump?"""
    return Project(project).motion_preview(motion_id, at)


@tool
def scene_card(project: str, clip_id: str, corner: str = "tr", hold: float = 1.4, size: float = 0.36,
               exit: bool = True) -> str:
    """Tranziția „scena veche devine card” (Aslani): ultimul cadru real al scenei de dinainte (cu text, fundal, tot)
    se strânge într-un card cu ramă albă și zboară în colțul `corner` (tl, tr, bl, br) peste clipul `clip_id`.
    hold = cât stă cardul (s); exit=false îl lasă pe ecran ca dovadă. Tăietura de sub el rămâne dură."""
    return Project(project).scene_card(clip_id, corner, hold, size, exit)


@tool
def timeline_frame(project: str, at: float) -> str:
    """Cadrul EXACT al montajului la secunda `at` (PNG în renders/frame.png), cu tot ce e pe el: fundal, blocuri,
    grafice, subtitrări, pulsuri. Mult mai rapid decât un render întreg: verifici un moment fără să randezi tot."""
    return Project(project).frame_at(at)


# ---------------- hook-uri de deschidere (vedit/hooklib) ----------------
@tool
def hooks_list(pentru: str = "") -> str:
    """Hook-uri de deschidere (primele 1,5-3 s): rețete gata din operații existente (tăieturi, text, grafic, sfx,
    tranziție, zoom, viteză). pentru filtrează: vorbire / b-roll / showreel. Alege un `id`, apoi hook_apply.
    Fiecare hook = un singur tratament la început; nu suprapune două."""
    hs = hooklib.hooks()
    if pentru:
        hs = [h for h in hs if h["pentru"] == pentru]
    if not hs:
        return f"niciun hook pentru {pentru!r}; încearcă vorbire / b-roll / showreel"
    rows = []
    for h in hs:
        pars = ", ".join(f"{p['nume']}{'' if p['obligatoriu'] else '?'}" for p in h["parametri"]) or "—"
        rows.append(f"{h['id']} [{h['pentru']}, {h['durata_s']:g}s] {h['nume']}: {h['descriere']}")
        rows.append(f"    parametri: {pars}")
    return "\n".join(rows)


@tool
def hook_apply(project: str, hook: str, at: float = 0.0, text: str = "", subtext: str = "", items: str = "",
               start: float = -1, end: float = -1, de_la: float = 0, la: float = 0, zoom: float = 0,
               value_to: float = 0, freeze: float = 0, subtitrari: bool = True) -> str:
    """Aplică un hook de deschidere (vezi hooks_list) pe montaj, la timpul `at` (implicit 0 = început).
    Parametri după hook: text, subtext, items ('a|b|c'), start/end (momentul tare la teaser_replica),
    de_la/la (countdown), zoom (detaliu_ansamblu), value_to (chapter_start), freeze (flash_best).
    Implicit subtitrarea e suspendată pe durata hook-ului, ca textul lui să nu se bată cu subtitrarea
    (subtitrari=False o lasă pe loc). Se aplică PESTE montajul existent; verifică pe preview cu frames_look
    și dă undo dacă nu-ți place."""
    o = {}
    if text:
        o["text"] = text
    if subtext:
        o["subtext"] = subtext
    if items:
        o["items"] = items
    if start >= 0:
        o["start"] = start
    if end >= 0:
        o["end"] = end
    if de_la:
        o["de_la"] = de_la
    if la:
        o["la"] = la
    if zoom:
        o["zoom"] = zoom
    if value_to:
        o["value_to"] = value_to
    if freeze:
        o["freeze"] = freeze
    return hooklib.apply_hook(project, hook, at, subtitrari=subtitrari, **o)


# ---------------- efecte sonore ----------------
@tool
def sfx_add(project: str, kind: str, at: float, volume_db: float = -8.0, variant: str = "", dur: float = 0.0) -> str:
    """Efect sonor la timpul `at` (montaj). kind: whoosh (tranziții, mișcări), pop (text/grafic apare),
    click (UI, listă), impact (titlu, dezvăluire), riser (tensiune înainte de drop / tăietură), ding (reușită,
    număr final), swipe (punch-in, schimbare rapidă), bass_drop (moment mare); din pachetul de editor: transition,
    braam, thud, punch, tape_stop, scratch, typing, cash, paper, tick, heartbeat, applause, laugh, cartoon, shimmer
    și paturile crowd / drone / room_tone / ambience (25 s, -24..-30 dB sub voce, dur= ca să-l tai) — sau id-ul unui
    asset audio urcat. variant = un sunet anume din sfx_search. Puține și intenționate; -8..-14 dB sub voce."""
    return Project(project).sfx_add(kind, at, volume_db, variant, dur)


@tool
def sfx_search(query: str = "", kind: str = "", n: int = 12) -> str:
    """Caută sunete după cuvinte (engleză: „paper page turn”, „coin”, „cinematic whoosh”) și/sau tip: întâi în
    biblioteca locală (gata de folosit cu sfx_add variant=<cale>), apoi în catalogul Sonniss GDC (~7500 de sunete de
    studio, se iau cu sfx_fetch id=<id>)."""
    from . import sfxcatalog, sfxlib

    n = max(1, min(int(n), 40))
    words = [w for w in query.lower().split() if w]
    local = []
    for k, items in sfxlib.index().items():
        if kind and k != kind:
            continue
        for it in items:
            hay = f"{it['file']} {it.get('name', '')} {it.get('lib', '')} {it.get('orig', '')}".lower()
            if all(w in hay for w in words):
                local.append(f"  {it['file']}  {it.get('dur', 0):.1f}s  {it.get('lib') or it.get('source', '')}")
    cat = sfxcatalog.search(query, kind or None, n)
    out = [f"În bibliotecă ({len(local)}):"] + (local[:n] or ["  nimic"])
    out.append(f"În catalogul Sonniss ({len(cat)} arătate):")
    out += [f"  {f['id']}  [{f['kind'] or '?'}]  ~{f['est']:.0f}s  {f['p'][:110]}" for f in cat] or ["  nimic"]
    return guard.untrusted("\n".join(out), "nume de fișiere din bibliotecă / catalog")


@tool
def sfx_fetch(ids: str, kind: str = "") -> str:
    """Descarcă din catalogul Sonniss sunetele cu id-urile date (ex. 'a1b2c3d4e5,f6...'), doar fișierele alea, și le
    pune în bibliotecă (tăiate pe lovituri, la tărie egală). kind = sub ce tip intră (implicit cel ghicit din nume).
    Întoarce căile de dat la sfx_add variant=."""
    from . import sfxcatalog

    out = []
    for fid in [x.strip() for x in ids.split(",") if x.strip()][:8]:
        guard.spend("stock")
        try:
            f = sfxcatalog.by_id(fid)
            got = sfxcatalog.fetch_file(f, kind or None, log=lambda *_: None)
            out.append(f"{fid}: " + (", ".join(got) or "nimic folosibil (liniște / prea scurt)"))
        except Exception as e:  # noqa: BLE001 - eroarea merge la agent ca text
            out.append(f"{fid}: eroare: {e}")
    return "\n".join(out)


@tool
def overlay_list() -> str:
    """Overlay-urile reale din bibliotecă (footage, nu procedural), pe tipuri, cu variantele și modul de amestec."""
    from . import overlaylib

    root = overlaylib.lib_dir()
    idx = overlaylib.index(root)
    out = []
    for k in overlaylib.KINDS:
        items = [x for x in idx.get(k) or [] if (root / x["file"]).exists()]  # cum alege și pick()
        out.append(f"{k} ({len(items)}): {overlaylib.HELP[k]}")
        out += [f"  {x['file']}  {x['dur']:.0f}s  {x['blend']}{'  vertical' if x.get('vertical') else ''}" for x in items]
    return "\n".join(out) if idx else "Biblioteca e goală: rulează `vedit-overlays fetch`."


@tool
def overlay_add(project: str, kind: str, start: float, duration: float, opacity: float = 0.8, blend: str = "",
                variant: str = "", speed: float = 1.0) -> str:
    """Overlay de editor peste montaj (sub grafice și subtitrări): light_leak / film_burn (tranziții calde, 0.6-1.5 s
    centrat pe tăietură), grain (tot clipul, opacity 0.15-0.3), dust / film_frame (vintage), vhs (retro), bokeh
    (atmosferă), flare (dezvăluire, titlu). blend implicit al fișierului (screen; grainmerge la grain; multiply la
    rama albă); speed<1 = mai lent. Rar și cu motiv: un look, nu decor pe fiecare tăietură."""
    return Project(project).overlay_add(kind, start, duration, opacity, blend, variant, speed)


@tool
def overlay_remove(project: str, overlay_ids: str = "all") -> str:
    """Scoate overlay-uri după id (ex. 'ov0,ov2') sau toate ('all')."""
    return Project(project).overlay_remove(overlay_ids)


@tool
def sfx_auto(project: str, transitions: bool = True, graphics: bool = True, punch_ins: bool = True,
             volume_db: float = -10.0) -> str:
    """Pune automat efecte sonore unde le-ar pune un editor: whoosh pe tranziții, impact/swipe/pop/ding pe grafice,
    swipe pe punch-in. Rulează-l DUPĂ tranziții și grafice; îl poți rula din nou (înlocuiește doar ce a pus el)."""
    return Project(project).sfx_auto(transitions, graphics, punch_ins, volume_db)


@tool
def sfx_remove(project: str, sfx_ids: str = "all") -> str:
    """Scoate efecte sonore după id (ex. 'x0,xa3') sau toate ('all')."""
    return Project(project).sfx_remove(sfx_ids)


# ---------------- corecturi de text ----------------
@tool
def transcript_fix(project: str, asset: str, fixes: str) -> str:
    """Corectează cuvinte transcrise greșit (nume proprii, branduri, termeni): 'w12=Mihai|w40=vedit' (id-urile din
    transcript_get). '-' șterge cuvântul (Whisper a rupt unul în două: 'w130=acesta|w131=-'). Subtitrările se refac
    automat. Folosește-l înainte de livrare pe orice nume greșit."""
    return Project(project).transcript_fix(asset, fixes)


@tool
def numbers_check(project: str, asset: str, apply: bool = False) -> str:
    """Verifică cifrele din transcript: fiecare e ascultată a doua oară cu modelul Whisper medium (cel small aude
    „172” unde s-a spus „72”). Arată diferențele cu fraza auzită; apply=true le corectează (subtitrările și
    graficele din transcript se refac). Rulează-l înainte de orice cifră pusă pe ecran: preț, procent, an, suprafață."""
    return guard.untrusted(Project(project).numbers_check(asset, apply), f"cifrele din transcriptul lui {asset}")


@tool
def captions_suspend(project: str, start: float, end: float) -> str:
    """Ascunde subtitrările în [start, end) (secunde de montaj) cât stă pe ecran un text mare care spune același
    lucru (kinetic, list, stat, headline, hook): două straturi cu aceleași cuvinte arată a șablon. Subtitrările de
    la margini se scurtează, nu dispar."""
    n = Project(project).captions_suspend(start, end)
    return f"{n} subtitrări ascunse sau scurtate în {start:.2f}-{end:.2f}s"


@tool
def captions_list(project: str) -> str:
    """Subtitrările din montaj cu index și timp: `3 [4.20-5.80] text`. Pentru captions_text."""
    return guard.untrusted(Project(project).captions_list(), "subtitrări (text din transcript)")


@tool
def captions_text(project: str, items: str) -> str:
    """Rescrie subtitrări după index: '0=Hello everyone|1=Today we talk about...'. Pentru TRADUCERE (clientul vrea
    subtitrări în engleză) sau reformulări scurte. Păstrează timpii; subtitrările rescrise nu mai au karaoke /
    evidențiere pe cuvânt. Pentru nume greșite folosește transcript_fix."""
    return Project(project).captions_text(items)


# ---------------- capitole ----------------
@tool
def chapters_set(project: str, chapters: str, title_cards: bool = False) -> str:
    """Capitole pentru YouTube: 'secunde=Titlu|secunde=Titlu' (timp de montaj, din transcript: unde se schimbă
    subiectul). Primul la 0, minim 3, fiecare ≥ 10 s. Întoarce textul gata de pus în descriere (cu decalajul
    intro-ului). title_cards=True pune și un titlu animat la începutul fiecărui capitol. '' le șterge."""
    return Project(project).chapters_set(chapters, title_cards)


# ---------------- cuvinte-cheie ----------------
@tool
def captions_emphasis(project: str, words: str = "auto", asset: str = "", color: str = "", scale: float = 1.25,
                      mode: str = "add") -> str:
    """Evidențiază cuvinte-cheie în subtitrări: altă culoare, mai mari, cu „pop” când sunt rostite (stil Hormozi).
    words: id-uri din transcript ('w12,w30') + asset, sau 'auto' (cifre și cuvinte importante, ~1 la 2 subtitrări).
    Rulează după captions_add; rămân și dacă refaci subtitrările. mode: add / set / clear. color #RRGGBB (implicit brand).
    Alege 1 cuvânt pe frază, cel care poartă sensul (cifră, rezultat, emoție), nu cuvinte de legătură."""
    return Project(project).captions_emphasis(words, asset, color, scale, mode)


@tool
def zoom_on_words(project: str, words: str, asset: str = "", zoom: float = 1.2, hold: float = 1.2) -> str:
    """Punch-in (tăietură în zoom) exact pe cuvintele date ('w12,w40'), ținut `hold` secunde. Accent pe ideile
    cheie; 2-4 pe minut, nu la fiecare frază. Merge bine împreună cu captions_emphasis pe același cuvânt."""
    return Project(project).zoom_on_words(words, asset, zoom, hold)


# ---------------- momente virale, teaser, ecran, audiogram ----------------
@tool
def highlights_find(project: str, asset: str, n: int = 5, min_len: float = 20.0, max_len: float = 60.0) -> str:
    """Cele mai bune momente pentru shorts dintr-un video lung, notate după hook (întrebare, cifră, „secret”,
    „greșeală”), energia vocii, ritm și pauze. Întoarce fragmente de fraze întregi cu id-uri de cuvinte: citește
    DOAR zona lor cu transcript_get(start, end), alege, apoi keep_words(asset, "w0-w1"). Economisește tokeni pe
    podcasturi lungi. Transcrie la primul apel."""
    p = Project(project)
    items = p.highlights(asset, n, min_len, max_len)
    ads = p.promo(asset)
    skipped = ("sărite, sunt reclame în sursă (promo_find): " + ", ".join(
        f"{int(b['start']) // 60}:{int(b['start']) % 60:02d}-{int(b['end']) // 60}:{int(b['end']) % 60:02d}"
        for b in ads)) if ads else ""
    if not items:
        return "niciun fragment potrivit (video prea scurt sau fără vorbire?)" + (f"\n{skipped}" if skipped else "")
    rows = []
    for k, h in enumerate(items, 1):
        m0, s0 = divmod(int(h["start"]), 60)
        rows.append(f"#{k} scor {h['score']:.1f} | {m0}:{s0:02d} ({h['end'] - h['start']:.0f}s) "
                    f"[{h['start']:.2f}-{h['end']:.2f}] w{h['w0']}-w{h['w1']} | {', '.join(h['why']) or '-'}\n"
                    f"   hook: {h['hook']}")
    out = guard.untrusted("\n".join(rows), f"transcriptul lui {asset} (începuturile fragmentelor)")
    return f"{out}\n{skipped}" if skipped else out


@tool
def promo_find(project: str, asset: str) -> str:
    """Reclamele din video-ul sursă: sponsorizări, autopromovare (cursul, bootcampul, aplicația lui), „abonează-te”.
    Rulează-l înainte să tai shorts dintr-un video al altcuiva: un fragment din pitch e o reclamă la produsul lui.
    highlights_find le sare singur. Detecție din transcript (semnale + numele produsului); cu VEDIT_SPONSORBLOCK=1
    și un video de YouTube (yt-dlp) se adaugă și SponsorBlock. Nu prinde mențiunile strecurate în conținut
    („îmi verific jurnalul cu aplicația X”): pe acelea le vezi citind."""
    ads, said = Project(project).promo(asset, with_mentions=True)
    if not ads:
        return "nicio reclamă găsită în transcript (verifică totuși dacă vorbitorul pomenește un produs al lui)"
    rows = [f"{b['start']:.2f}-{b['end']:.2f}s ({b['end'] - b['start']:.0f}s) {b['kind']}"
            + (f" w{b['w0']}-w{b['w1']}" if b["w0"] is not None else "") + f" | semnale: {', '.join(b['cues'])}"
            for b in ads]
    if said:
        rows.append("produsul pomenit în conținut (nu tăia shorts care îl laudă): " + ", ".join(
            f"{m['start']:.1f}s „{m['said']}” w{m['w0']}" for m in said))
    return guard.untrusted("\n".join(rows), f"semnalele de reclamă din transcriptul lui {asset}")


@tool
def hook_teaser(project: str, start: float, end: float, text: str = "", sfx: bool = True) -> str:
    """Pune cel mai tare moment [start, end) din montaj (2-5 s) și la ÎNCEPUT, ca teaser, apoi flash alb și
    clipul de la capăt. text opțional peste teaser („Stai să vezi ce urmează”). Rulează-l după tăieturi,
    subtitrări și grafice (se decalează automat)."""
    return Project(project).hook_teaser(start, end, text, sfx)


@tool
def screen_zoom(project: str, clip_ids: str = "all", max_zoom: float = 1.8, min_hold: float = 1.5) -> str:
    """Înregistrări de ecran (tutoriale, demo-uri de aplicații): zoom lin pe zona unde se mișcă cursorul, se dă
    click sau se tastează, apoi înapoi la ecranul întreg la scroll / pagină nouă / pauză. max_zoom 1.5-2.
    Verifică pe preview cu frames_look."""
    return Project(project).screen_zoom(clip_ids, max_zoom, min_hold)


@tool
def audiogram(project: str, audio: str, image: str = "", color: str = "#101820", style: str = "wave",
              fmt: str = "1:1", wave_color: str = "#FFFFFF", start: float = 0.0, end: float = 0.0,
              position: str = "bottom") -> str:
    """Podcast / înregistrare audio → video pentru social: fundal (poza `image` sau culoarea `color`), unda
    animată (style wave / bars / line; position top / center / bottom), format 1:1, 9:16 sau 16:9.
    start/end = doar un fragment din audio (secunde; ex. din highlights_find). Apoi captions_add pe asset-ul audio
    din răspuns (fragmentul are id nou) și un titlu."""
    return Project(project).audiogram(audio, image, color, style, fmt, wave_color, start, end, position)


# ---------------- cenzură, confidențialitate, dublaj ----------------
@tool
def censor_words(project: str, words: str = "", asset: str = "", mode: str = "bleep", lang: str = "") -> str:
    """Cenzură ca la TV: mută cuvintele și pune bip peste ele (mode='mute': doar liniște). words = id-uri
    'w12,w40' din transcript_get sau texte 'cuvânt,prefix*'; words='' = înjurăturile din lista încorporată
    (lang ro / en / hu, implicit toate). Subtitrările arată „f***”. Verifică lista în raport."""
    return Project(project).censor_words(words, asset, mode, lang)


@tool
def blur_faces(project: str, clip_ids: str = "all", keep_main: bool = False, style: str = "blur",
               off: bool = False) -> str:
    """Ascunde fețele urmărite pe clipuri (blur sau pixel): trecători, copii, oameni care nu și-au dat acordul.
    keep_main=True lasă vizibilă persoana principală (cea mai mare față). off=True scoate. Verifică pe preview
    cu frames_look: fețele din profil sau foarte mici pot scăpa (atunci blur_region)."""
    return Project(project).blur_faces(clip_ids, keep_main, style, off)


@tool
def blur_region(project: str, start: float, end: float, x: float, y: float, w: float, h: float,
                style: str = "blur") -> str:
    """Ascunde un dreptunghi fix pe [start, end) din montaj: număr de mașină, ecran cu date, adresă, logo străin.
    x, y, w, h = fracții 0..1 din cadrul SURSĂ (colțul stânga-sus și mărimea; vezi frames_look pe asset)."""
    return Project(project).blur_region(start, end, x, y, w, h, style)


@tool
def blur_clear(project: str, clip_ids: str = "all") -> str:
    """Scoate toate zonele ascunse și blur-ul pe fețe de pe clipurile date."""
    return Project(project).blur_clear(clip_ids)


@tool
def dub(project: str, segments: str, lang: str = "en", original_db: float = -100.0, speed: float = 1.0) -> str:
    """Dublaj cu voce AI locală (ro, en, hu, de, es, fr, it). segments: câte un rând 'start-end|text tradus', cu
    timpii de MONTAJ din captions_list (o replică pe rând, traducere scurtă cât originalul). Vocea originală e
    oprită (original_db=-100) sau lăsată încet sub dublaj (-24). Subtitrările existente se refac în limba nouă.
    Pas FINAL: după toate tăieturile."""
    return Project(project).dub(segments, lang, original_db, speed)


# ---------------- vorbire curată și ritm ----------------
@tool
def clean_speech(project: str, asset: str = "", fillers: bool = True, repeats: bool = True, lang: str = "") -> str:
    """Scoate automat „ăăă / hmm / um” și repetițiile (bâlbe, reluări: „eu eu”, „și asta și asta”) din montaj,
    tăind pe cuvinte. Rulează-l după cut_silences, pe clipuri cu vorbire. Păstrează ultima variantă a unei reluări.
    lang: ro / en / hu (implicit toate). Verifică în raport ce a scos; undo dacă a tăiat ceva bun."""
    return Project(project).clean_speech(asset, fillers, repeats, lang)


@tool
def auto_pacing(project: str, clip_ids: str = "all", max_static: float = 4.0, zoom: float = 1.2) -> str:
    """Ritm de social media: niciun cadru static peste `max_static` secunde. Împarte clipurile lungi pe final de
    cuvânt și alternează încadrarea normală cu un punch-in (jump cut). TikTok: 2.5-3.5 s; YouTube: 5-7 s.
    zoom sub 1.2 se citește ca o săritură, nu ca alt plan (cut_check: „săritură pe jumătate”). Datele noastre nu
    arată că mai multe tăieturi țin oamenii: folosește-l când clipul chiar stă pe loc, nu din reflex.
    Rulează-l după tăieturi și reframe, înainte de subtitrări."""
    return Project(project).auto_pacing(clip_ids, max_static, zoom)


# ---------------- rețete de stil ----------------
@tool
def style_recipe(project: str, name: str, asset: str = "") -> str:
    """Un look complet dintr-un apel, după ce tăieturile sunt gata: hormozi (subtitrări mari, cuvinte-cheie galbene,
    punch-in, sfx), mrbeast (un cuvânt pe ecran cu pop, punch-in des, culori vii, sfx), tiktok (text pe casetă),
    podcast (subtitrări clasice, culoare per vorbitor), cinematic (grade teal & orange, subtitrări discrete),
    editorial (paletă desaturată + un accent, ritm lent, tranziții dissolve, fără shake/glitch).
    Folosește-l când clientul cere un stil cunoscut; apoi ajustezi fin cu tool-urile obișnuite."""
    return Project(project).style_recipe(name, asset)


# ---------------- voice-over și faceless ----------------
@tool
def voiceover(project: str, script: str, lang: str = "ro", speed: float = 1.0, start: float = 0.0) -> str:
    """Voce generată local (gratuit) din text, pe pista A3: pentru clipuri FĂRĂ persoană pe ecran (faceless,
    explicații, liste, reclame cu produse) sau o narațiune peste montaj. lang: ro, en, hu, de, es, fr, it.
    Scrie scriptul ca pentru vorbit: fraze scurte, cifre în litere când contează pronunția. speed 0.8-1.3.
    Apoi: visuals_fill (imaginea) și captions_add(asset=<id voice-over>). Muzica se coboară singură sub voce."""
    return Project(project).voiceover(script, lang, speed, start)


@tool
def narration_set(project: str, asset: str, start: float = 0.0, volume_db: float = 0.0) -> str:
    """Folosește o înregistrare audio urcată (vocea clientului, un episod de podcast audio) ca narațiune pe A3,
    peste imaginea de pe V1. asset='' o scoate. Apoi visuals_fill + captions_add(asset=...)."""
    return Project(project).narration_set(asset, start, volume_db)


@tool
def visuals_fill(project: str, assets: str, per: float = 3.0, until: float = 0.0, kenburns: bool = True,
                 at_words: str = "") -> str:
    """Construiește pista V1 din poze / clipuri (assets='a1,a2,a3'), câte `per` secunde fiecare, pe rând, până la
    finalul voice-over-ului (sau `until`). Sunetul lor e oprit; pozele primesc Ken Burns. ÎNLOCUIEȘTE clipurile
    existente. at_words='w0,w25,w40' (din transcript_get pe voice-over): fiecare asset începe pe cuvântul lui, deci
    imaginea se schimbă exact când vocea trece la subiectul următor; segmentele lungi se împart în cadre de ~per s."""
    return Project(project).visuals_fill(assets, per, until, kenburns, at_words)


# ---------------- multicam ----------------
@tool
def multicam_sync(project: str, angles: str, reference: str = "") -> str:
    """Sincronizează mai multe camere care au filmat același moment, după sunet (ms precizie). angles: 'a0,a1,a2';
    referința (implicit primul) dă sunetul și timpul montajului: taie pauzele / cuvintele pe ea, apoi schimbă
    camerele. Refuză dacă sunetul nu se potrivește."""
    return Project(project).multicam_sync(angles, reference)


@tool
def multicam_auto(project: str, mode: str = "speaker", mapping: str = "", wide: str = "", min_shot: float = 1.5,
                  every: float = 4.0, wide_every: float = 0.0) -> str:
    """Schimbă automat camera pe montaj. mode='speaker': fiecare vorbitor pe camera lui, mapping='S0=a1,S1=a2'
    (vorbitorii din diarize; vezi cine e pe ce cameră cu frames_look), wide='a0' la suprapuneri / reacții,
    wide_every=20 inserează un cadru larg periodic. mode='rotate': alternează camerele la ~`every` secunde, pe
    finaluri de cuvânt (monolog filmat din mai multe unghiuri). mode='mics': fiecare cameră apropiată are microfonul
    ei (podcast); se vede camera care aude mai tare, fără diarizare. mapping='a1,a2' (implicit toate minus wide).
    min_shot = cadrul minim (1.2-2.5 s)."""
    return Project(project).multicam_auto(mode, mapping, wide, min_shot, every, wide_every)


@tool
def multicam_angle(project: str, start: float, end: float, angle: str) -> str:
    """Manual: pe [start, end) din montaj se vede camera `angle` (sunetul rămâne cel al referinței)."""
    return Project(project).multicam_angle(start, end, angle)


@tool
def split_screen(project: str, start: float, end: float, angles: str = "", mode: str = "stack") -> str:
    """Două camere în același cadru pe [start, end): stack = sus/jos (podcast în 9:16, reacție + gameplay),
    side = stânga/dreapta (16:9). Fiecare panou se centrează pe fața din camera lui. angles='' scoate split-ul."""
    return Project(project).split_screen(start, end, angles, mode)


@tool
def brand_kit(project: str, action: str = "list", name: str = "implicit") -> str:
    """Brand kit salvat pe cont, refolosit între proiecte: action='list' (kit-urile salvate), 'save' (brandul
    proiectului devine kit-ul `name`), 'apply' (aplică kit-ul `name` în proiect). Kit-ul „implicit” se aplică
    singur pe proiectele noi create din site. La un client cu brand salvat, aplică-l înainte de randare."""
    p = Project(project)
    if action == "save":
        return p.brand_kit_save(name)
    if action == "apply":
        return p.brand_kit_apply(name)
    if action == "list":
        kits = p.brand_kit_list()
        return "\n".join(f"{k['name']}: {k['summary']}" for k in kits) or "niciun kit salvat"
    raise ValueError("action: list, save sau apply")


# ---------------- livrare ----------------
@tool
def captions_export(project: str, fmt: str = "srt", standard: str = "netflix") -> str:
    """Scrie subtitrările ca fișier separat (fmt: srt sau vtt) în renders/, sincronizat cu video-ul randat
    (include decalajul intro-ului). Pentru upload pe YouTube/LinkedIn sau când clientul le vrea editabile.
    standard='netflix' (implicit): refăcute din cuvinte după ghidul Netflix (42 caractere/rând, 2 rânduri,
    5/6-7 s, max 20 caractere/s, 2 cadre pauză, lipite de tăieturi); 'children' = 17 caractere/s; '' = exact
    bucățile de pe ecran (2-3 cuvinte, prea rapide pentru CC). Citește `issues`."""
    return json.dumps(Project(project).captions_export(fmt, standard), ensure_ascii=False)


@tool
def captions_check(project: str, standard: str = "netflix") -> str:
    """Verifică subtitrările: `onscreen` = flash-uri sub 0,2 s și ziduri de text în cele arse pe video;
    `issues_rebuilt` = ce rămâne după refacerea la standard (de obicei vorbire foarte rapidă)."""
    return json.dumps(Project(project).captions_check(standard), ensure_ascii=False)


@tool
def resolve_export(project: str, path: str = "") -> str:
    """Montajul ca FCPXML 1.9 pentru DaVinci Resolve (și Final Cut): V1 pe linia principală, B-roll-ul deasupra,
    muzica și vocea pe piste audio, fișierele originale legate prin cale absolută. În Resolve: File > Import >
    Timeline, cu „Automatically import source clips” bifat. Efectele, subtitrările și graficele nu trec (pentru ele:
    handoff_export). path gol = renders/<proiect>.fcpxml în proiect."""
    from pathlib import Path as _P

    from .resolve import to_fcpxml

    p = Project(project)
    if not p.tl.clips:
        return "EROARE: timeline-ul e gol."
    out = _P(guard.check_path(path, home() / project)) if path else p.dir / "renders" / f"{project}.fcpxml"
    out = out.expanduser()
    if out.is_dir() or out.suffix.lower() not in (".fcpxml", ".xml"):
        out = out / f"{project}.fcpxml" if out.is_dir() else out.with_suffix(".fcpxml")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_fcpxml(p.tl, p.s.assets, project), encoding="utf-8")
    return f"{out} ({len(p.tl.clips)} clipuri, {p.tl.duration:.2f}s). În Resolve: File > Import > Timeline."


@tool
def resolve_import(project: str, path: str) -> str:
    """Aplică în proiect un timeline exportat din DaVinci Resolve (File > Export > Timeline, format FCPXML 1.9; dacă
    s-a ales 1.10+, path poate fi folderul .fcpxmld). Din Resolve vin tăieturile, ordinea, viteza și B-roll-ul;
    încadrarea, efectele, subtitrările și graficele din vedit rămân pe clipurile din aceeași sursă. Se poate anula
    cu undo."""
    from pathlib import Path as _P

    from .resolve import MAX_XML, ImportError_, apply_fcpxml, parse_fcpxml

    f = _P(guard.check_path(path, home() / project)).expanduser()
    if f.is_dir():
        f = f / "Info.fcpxml"
    if not f.is_file():
        return f"EROARE: nu găsesc {f}"
    if f.stat().st_size > MAX_XML:
        return "EROARE: fișierul e prea mare pentru un timeline."
    p = Project(project)
    try:
        parsed = parse_fcpxml(f.read_bytes(), p.s.assets)
        with p.edit() as tl:
            note = apply_fcpxml(tl, parsed, p.s.assets)
    except ImportError_ as e:
        return f"EROARE: {e}"
    return f"{note}; acum {len(p.tl.clips)} clipuri, {p.tl.duration:.2f}s"


@tool
def handoff_export(project: str, name: str = "handoff") -> str:
    """Pachetul pentru un editor uman, ca să termine montajul de mână: FCP 7 XML (FilmCraft, Premiere, Resolve,
    Final Cut) cu V1 = clipurile (încadrate, colorate, cu ce stă în spatele vorbitorului), V2+ = blocurile de motion
    ca ProRes 4444 cu alfa, subtitrările ca pistă cu alfa + SRT, A1 vocea, A2 muzica, A3 efectele sonore; plus
    montaj.fcproj gata de deschis în FilmCraft dacă e instalat. Spune ce nu trece (tranziții speciale, ducking)."""
    return json.dumps(Project(project).handoff(name), ensure_ascii=False)


@tool
def openfilm_export(project: str, name: str = "openfilm") -> str:
    """Montajul ca film OpenFilm (renders/<name>/film.html), pentru finisat de mână în OpenFilm Studio (gratuit, MIT):
    blocurile de text sunt PAGINI editabile (le muți, le scalezi, le rescrii textul), V1 = clipurile randate,
    subtitrările = WebVTT editabile, muzica și efectele pe piste separate. Se deschide cu
    `npx -y openfilm@latest open <cale>`. Spune ce nu trece (ducking, aspectul subtitrărilor ASS, motion blur) și
    problemele găsite de cititorul OpenFilm (trebuie să fie zero)."""
    return json.dumps(Project(project).openfilm(name), ensure_ascii=False)


@tool
def export_preset(project: str, platform: str, fmt: str = "") -> str:
    """Livrare pe platformă: setează formatul, fps și loudness (-14 LUFS), randează final ca `<platform>.mp4`
    și rulează QA. platform: tiktok, reels, shorts (9:16), youtube, x (16:9), instagram_feed (4:5), linkedin (1:1).
    fmt suprascrie formatul (ex. '9:16' pe LinkedIn). Citește `warnings` (durată peste limită, reframe) și `qa`."""
    guard.spend("render")
    return Project(project).export_preset(platform, fmt)


@tool
def export_all(project: str, platforms: str = "reels,shorts,tiktok") -> str:
    """Livrare pe mai multe platforme dintr-un apel (ex. 'reels,shorts,tiktok' sau 'youtube,instagram_feed'):
    pentru fiecare, format + loudness + randare finală + QA. Citește avertismentele (reframe, durată)."""
    guard.spend("render", 2)
    return Project(project).export_all(platforms)


@tool
def hook_variants(project: str, moments: str, texts: str = "", preview: bool = True) -> str:
    """2-4 variante ale aceluiași clip cu începuturi diferite (teaser din alt moment, ex. '12.4-15.6,40-43.2'),
    randate separat (hook1, hook2...) pentru testare: Trial Reels pe Instagram, A/B. texts: 'text1|text2' peste
    teaser (opțional). Montajul principal rămâne neatins. preview=false pentru variantele de postat."""
    guard.spend("render", 2)
    return Project(project).hook_variants(moments, texts, preview)


@tool
def thumbnail_export(project: str, at: float = -1, title: str = "", style: str = "frame") -> str:
    """Thumbnail PNG la rezoluția output-ului (renders/thumbnail.png). at = timp de timeline; -1 = alege automat
    cel mai clar cadru, preferând cadre cu fețe. title: text mare (2-5 cuvinte) cu fontul și culorile brandului.
    style='sticker': persoana decupată cu contur alb peste fundal încețoșat (look de thumbnail YouTube, merge cel
    mai bine cu o față expresivă, la bust). Verifică rezultatul cu vision înainte de livrare."""
    return Project(project).thumbnail_export(at, title, style=style)


@tool
def thumbnail_variants(project: str, title: str = "", count: int = 4, formats: str = "", styles: str = "frame,sticker",
                       times: str = "") -> str:
    """Mai multe variante de copertă/thumbnail din cele mai bune cadre (fețe clare, momente diferite), pe formatele
    platformelor: youtube (1280x720), cover (1080x1920, coperta de Reel/TikTok/Short, cu zona sigură), feed
    (1080x1350). formats gol = după formatul timeline-ului. styles: frame, sticker. times: '3.2,14' forțează
    momentele. Scrie renders/thumbs/*.png + o planșă `sheet.png` cu toate, la mărimea reală din feed.
    Uită-te la planșă cu frames_look/vision, alege 1-2 și spune de ce."""
    return Project(project).thumbnail_variants(title, count, formats, styles, times)


# ---------------- publicare (pe conturile clientului legat de proiect) ----------------
def _vault():
    from .publish.vault import Vault
    return Vault()


@tool
def post_accounts(project: str) -> str:
    """Conturile pe care se poate posta din proiectul ăsta: doar ale clientului legat de el (fără tokenuri)."""
    v = _vault()
    client = v.client_for_project(project)
    if not client:
        return (f"Proiectul {project} nu e legat de niciun client. Spune-i omului să ruleze: "
                f"vedit-accounts link {project} <client>")
    accs = v.accounts(client)
    name = v.clients().get(client, {}).get("name", client)
    if not accs:
        return f"Clientul {name} n-are conturi conectate (omul: vedit-accounts connect {client} youtube|meta|tiktok)."
    return guard.untrusted(f"Client: {name}\n" + "\n".join(f"- {a['platform']}: {a['display']}" for a in accs.values()),
                           "numele conturilor clientului")


@tool
def post_prepare(project: str, platform: str, video: str, caption: str = "", title: str = "", hashtags: str = "",
                 privacy: str = "public", schedule_at: str = "", cover: str = "", cover_at: float = -1,
                 account: str = "", options: str = "") -> str:
    """Pregătește o postare (NU publică): platform youtube | instagram | facebook | tiktok; video = fișierul randat
    din proiect (ex. renders/reels.mp4). caption = descrierea (Instagram/Facebook/YouTube); title = titlul YouTube
    sau textul TikTok. hashtags: '#a #b' (Instagram: max 5). privacy: public, unlisted (YouTube), private,
    friends/followers (TikTok). schedule_at: ISO cu fus orar (doar YouTube și Facebook). cover: PNG din proiect
    (thumbnail YouTube); cover_at: secunda folosită drept copertă (Instagram/TikTok). options: JSON, ex.
    YouTube {"made_for_kids": false} (obligatoriu), TikTok {"is_aigc": false, "brand_organic": true}.
    Postarea merge doar pe contul clientului legat de proiect. Arată-i omului previzualizarea și așteaptă-i
    acordul; publicarea o cere el (post_publish sau `vedit-accounts publish`)."""
    from .probe import probe
    from .publish import service

    d = home() / project
    opts = json.loads(options) if options.strip() else {}
    if not isinstance(opts, dict):
        raise ValueError("options trebuie să fie un obiect JSON")
    vpath = (d / video).resolve()
    dur = probe(str(vpath)).duration if vpath.is_file() and d.resolve() in vpath.parents else None
    pkg, warnings = service.prepare(_vault(), project, d, platform=platform, video=video, title=title,
                                    caption=caption, hashtags=hashtags, privacy=privacy, schedule_at=schedule_at,
                                    cover=cover, cover_at=cover_at, account=account, options=opts, duration=dur,
                                    credits=Project(project).credits())
    out = service.preview(_vault(), pkg)
    if warnings:
        out += "\nAvertismente:\n" + "\n".join(f"- {w}" for w in warnings)
    return out + (f"\n\nGata de arătat omului. Publicare: post_publish(project, '{pkg.id}') doar după ce zice clar "
                  f"„publică”; sau el rulează: vedit-accounts publish {project} {pkg.id}")


@tool
def post_list(project: str) -> str:
    """Pachetele de postare ale proiectului: pregătite, publicate (cu link) sau eșuate."""
    from .publish.package import Store
    from .publish.service import preview

    pk = Store(home() / project).all()
    return "\n\n".join(preview(_vault(), p) for p in pk) or "Niciun pachet de postare."


@tool
def post_publish(project: str, package: str) -> str:
    """Publică un pachet pregătit, pe contul clientului proiectului. Doar când omul a cerut explicit publicarea
    ACESTUI pachet, după ce a văzut previzualizarea. Merge doar în sesiunea locală a omului (VEDIT_ALLOW_PUBLISH=1);
    din site e refuzat. Un pachet deja publicat nu se mai publică."""
    from .publish import service

    log: list[str] = []
    res = service.publish(_vault(), project, home() / project, package, log=log.append)
    lines = [f"Publicat: {res.get('url') or res.get('id')}"]
    if res.get("warning"):
        lines.append("Atenție: " + res["warning"])
    if res.get("thumbnail", "").startswith("nepus"):
        lines.append("Thumbnail: " + res["thumbnail"])
    return "\n".join(lines)


@tool
def undo(project: str) -> str:
    """Anulează ultima modificare de timeline."""
    return Project(project).undo()


@tool
def redo(project: str) -> str:
    """Reface pasul anulat ultima dată (doar dacă între timp nu s-a mai editat nimic)."""
    return Project(project).redo()


# ---------------- output ----------------
@tool
def render(project: str, preview: bool = True, name: str = "") -> str:
    """Randează. preview=True: 540p rapid pentru verificare. preview=False: calitate finală (doar la sfârșit).
    name: numele fișierului (ex 'short1') când produci mai multe output-uri din același proiect."""
    guard.spend("render")
    return Project(project).render(preview, name or None)


@tool
def qa_check(project: str, path: str = "") -> str:
    """Verifică obiectiv un render: durată, rezoluție, loudness, cadre negre, liniști lungi. ok=true înainte de livrare."""
    if path:
        path = guard.check_path(path, home() / project)
    return Project(project).qa(path or None)


@tool
def color_check(project: str, at: float = -1, path: str = "") -> str:
    """Citește un cadru ca pe scopurile unui colorist (skill color-theory): nuanța pielii față de linia pielii,
    câte cadrane ale vectorscopului ocupă culoarea (separarea), ce e ars / strivit, cât se desparte subiectul de
    fundal (luminozitate, claritate, saturație), cu ce să corectezi. at = secunda de montaj (-1 = mijlocul);
    path = o imagine din proiect (ex. thumbnailul din renders/thumbs/)."""
    if path:
        path = guard.check_path(path, home() / project)
    return Project(project).color_check(at, path or None)


@tool
def mix_check(project: str) -> str:
    """Verifică mixul (skill sound-theory): efecte care cad pe începutul unui cuvânt (mascare), efecte fără energie
    peste 300 Hz (nu se aud pe telefon), prea multe straturi deodată, densitatea față de tempo-ul look-ului,
    același sunet de 3 ori la rând, muzica prea tare / fără ducking. Rulează după sfx_auto și music_set."""
    return Project(project).mix_check()


@tool
def frame_check(project: str, at: float = -1, platform: str = "organic") -> str:
    """Citește un cadru al montajului ca un operator și ca un tipograf (skill-urile composition și typography):
    linia ochilor, aerul de deasupra capului, mărimea feței, spațiul de privire, rânduri de text prea mici pentru
    telefon, contrastul textului cu ce e sub el, text sub interfața aplicației sau peste față. at = secunda de montaj
    (-1 = primul moment cu grafică). platform: organic / ads (marginile mai mari cerute la reclame). Rulează-l pe
    hook, pe un cadru cu grafică și pe unul cu subtitrări."""
    return Project(project).frame_check(at, platform)


@tool
def cut_check(project: str) -> str:
    """Verifică tăieturile (skill edit-theory), pe timeline, fără randare: clip care începe / se termină în mijlocul
    unui cuvânt, silabă ciupită, final tăiat pe ultimul cuvânt, liniște la marginea clipului, cuvinte lipite peste
    tăietură, cadre de câteva cadre, B-roll care cade la câteva cadre de o tăietură, același cadru mărit cu sub 15%,
    cadre de aceeași lungime la rând. Rulează după tăieturi și din nou înainte de render."""
    return guard.untrusted(Project(project).cut_check(), "raportul de tăieturi (conține cuvinte din transcript)")


@tool
def reel_plan(project: str, max_hits: int = 6) -> str:
    """Scheletul unui reel din transcript: cele mai puternice 3-6 cuvinte-lovitură (cifre, cuvinte cu sens, pauza de
    după, hook-ul), la ~2 s una de alta, fiecare cu blocul propus (stack_title în spate, orbit_words, day_counter),
    gata de dat la motion_add. E un punct de plecare: tu decizi ce rămâne. Rulează-l după tăieturi."""
    text = Project(project).reel_plan(max_hits)
    return guard.untrusted(text, "planul făcut din transcript (cuvintele spuse în video)")


@tool
def reel_check(project: str, path: str = "") -> str:
    """Verificatorul de slop: regulile reels-pro măsurate pe montaj (porțiuni statice, hook gol, două elemente mari
    deodată, bloc din spate peste tăietură, repetiții, animații fără sunet, prea dens, doar subtitrări) și, cu
    path = un render, fața acoperită de un bloc. P0 = nu predai; P1 = refaci zona; P2 = cosmetic. Rulează-l
    înainte de render-ul final și repară până nu mai e niciun P0 / P1."""
    if path:
        path = guard.check_path(path, home() / project)
    return Project(project).reel_check(path or None)


# ---------------- clienții agenției (vedit/clients.py) ----------------
def _no_lock(what: str) -> None:
    """Datele unui client (sistemul lui, cifrele) le schimbă doar agenția, nu un job din site: un job atinge
    doar proiectul lui, iar legătura proiect → client nu se schimbă din job."""
    if guard.project_lock():
        raise guard.GuardError(f"{what} nu e permis într-un job (lacăt pe proiect); se face din sesiunea agenției")


@tool
def client_link(project: str, client: str) -> str:
    """Leagă proiectul de un client al agenției (id: litere mici, cifre, -, ex. 'alin-ionescu'). De aici
    client_system, review_notes, perf_record și reel_check (muzica față de tipul conturilor) știu al cui e."""
    _no_lock("client_link")
    return Project(project).client_link(client)


@tool
def client_system(project: str, action: str = "show", fields: str = "{}") -> str:
    """Sistemul clientului: ce repetăm în fiecare clip ca să fie recunoscut (skill client-system).
    show = îl arată; apply = îl pune pe proiect (stil, paletă, subtitrări, kit de brand) la începutul oricărui
    clip nou; save = îl ia din proiectul curent + fields JSON: accounts {"instagram":"business",...},
    sound, thumbs, hooks [..], rules [..], rounds (runde de revizie incluse)."""
    if action == "save":
        _no_lock("client_system save")
    f = json.loads(fields or "{}")
    if not isinstance(f, dict):
        raise ValueError("fields: obiect JSON")
    return Project(project).client_system(action, f)


@tool
def client_recipe(project: str, action: str = "list", name: str = "") -> str:
    """Rețetele clientului: un clip APROBAT, salvat ca model pentru următoarele (skill client-system). Ține aspectul
    (stil, paletă, subtitrări, culoare, nivelul muzicii) și scheletul (ce bloc, la ce parte din durată, cât ține, cu
    ce setări și ce sunet), fără texte și fără filmări. save = din montajul curent, după aprobare; list; show;
    apply = pune aspectul pe proiectul nou și îți dă scheletul de urmat cu conținutul nou."""
    if action == "save":
        _no_lock("client_recipe save")
    return Project(project).client_recipe(action, name)


@tool
def review_notes(project: str, notes: str, new_round: bool = True) -> str:
    """Notițele clientului, una pe rând, cu timpul din versiunea pe care a văzut-o: „0:12 scoate pauza”,
    „0:20-0:24 textul e prea mic”, „mai multă muzică” (generală). Întoarce, pentru fiecare, clipul, ce se aude
    și ce e pe ecran acolo, ca să le aplici exact; new_round=True le numără ca rundă de revizie (skill client-review)."""
    return guard.untrusted(Project(project).review_notes(notes, new_round), "notițele clientului")


@tool
def review_status(project: str) -> str:
    """Rundele de revizie ale proiectului: câte, din câte incluse, la ce render."""
    return Project(project).review_status()


@tool
def perf_record(project: str, platform: str, metrics: str, url: str = "", date: str = "") -> str:
    """Cifrele unei postări (după 48-72 h) în jurnalul clientului, împreună cu montajul (durată, ritm, hook,
    stil, muzică). platform: instagram / facebook / tiktok / youtube; metrics JSON, ex. Instagram
    {"views": 12000, "reach": 9000, "shares": 140, "saved": 80, "ig_reels_avg_watch_time": 9800,
    "reels_skip_rate": 41} (watch time în ms, ca în API). Skill performance-loop."""
    _no_lock("perf_record")
    m = json.loads(metrics or "{}")
    if not isinstance(m, dict):
        raise ValueError("metrics: obiect JSON")
    return Project(project).perf_record(platform, m, url, date)


@tool
def retention_map(project: str, curve: str, platform: str = "") -> str:
    """Graficul de retenție al postării (YouTube Studio / Instagram Insights) pus peste montaj: câți mai sunt după
    hook, unde pleacă mai repede decât în restul clipului și unde revăd sau trimit, fiecare cu ce se spunea și ce
    era pe ecran atunci. curve = puncte „secunda:procent”, ex. "0:100, 1:82, 3:64, 8:51, 15:44, 30:31". Skill
    retention. Citește-l înainte de următorul clip al aceluiași client."""
    text = Project(project).retention_map(curve, platform)
    return guard.untrusted(text, "graficul de retenție pus peste montaj (conține cuvinte din transcript)")


@tool
def perf_report(project: str) -> str:
    """Postările clientului proiectului, comparate cu mediana lui (trimiteri, cât se vede, skip în primele 3 s),
    cu ce aveau în montaj. Din ele ies hook-urile și ritmul care merg pentru clientul ăsta."""
    return Project(project).perf_report()


@tool
def footage_check(project: str, asset: str, samples: int = 5) -> str:
    """Filmarea brută a clientului, ca la un director de imagine (skill shoot-guide): rezoluție, fps, HDR, sunet
    (clipping, zgomot, ecou), lumina pe față (arsă, întunecată, fereastra în spate), încadrarea. Fiecare problemă
    vine cu ce îi spui clientului să schimbe data viitoare. Rulează-l pe fiecare filmare nouă de la un client."""
    if not 1 <= samples <= 20:
        raise ValueError("samples: 1-20")
    return Project(project).footage_check(asset, samples)


# ---------------- mai mulți pași deodată ----------------
# batch nu ocolește nimic: fiecare pas trece prin @tool (buget, lacăt pe proiect), iar ce e interzis în joburi
# (publicarea) e interzis și aici, explicit, nu doar ascuns din listă
BATCH_DENY = {"batch", "post_publish", "_vault"}
BATCH_MAX = 30


@tool
def batch(project: str, steps: list[dict] | str, keep_going: bool = False) -> str:
    """Mai mulți pași de editare într-un singur apel: același rezultat ca apelurile pe rând, fără un tur al tău
    între ei (editul iese mult mai repede). steps = listă de {"tool": "cut_silences", "args": {...}}; proiectul
    se pune singur. Se oprește la prima eroare (keep_going=True continuă). Fiecare pas e un pas de undo separat și
    consumă bugetul ca un apel normal. Pune în batch pașii a căror ordine o știi deja (ex. curățare -> format ->
    subtitrări -> muzică); când un pas depinde de ce vezi în rezultatul altuia, cheamă-l separat.
    Răspunsul: o linie per pas + ieșirea completă a ultimului pas reușit."""
    if isinstance(steps, str):
        try:
            steps = json.loads(steps)
        except json.JSONDecodeError as e:
            raise ValueError(f"steps: JSON invalid ({e})") from None
    if not isinstance(steps, list) or not steps:
        raise ValueError('steps: o listă nevidă de {"tool": ..., "args": {...}}')
    if len(steps) > BATCH_MAX:
        raise ValueError(f"cel mult {BATCH_MAX} pași într-un batch")
    tools = {n: f for n, f in globals().items() if callable(f) and hasattr(f, "__wrapped__")
             and getattr(f, "__module__", "") == __name__}
    lines, last = [], ""
    for i, st in enumerate(steps, 1):
        name = st.get("tool") if isinstance(st, dict) else None
        args = st.get("args") or {} if isinstance(st, dict) else None
        if name in BATCH_DENY:
            out = f"REFUZAT: {name} nu se poate chema din batch"
        elif name not in tools:
            out = f"EROARE: tool necunoscut: {name!r}"
        elif not isinstance(args, dict):
            out = "EROARE: args trebuie să fie un obiect {nume: valoare}"
        else:
            args = {k: v for k, v in args.items() if k != "project"}  # mereu proiectul acestui batch
            out = tools[name](project=project, **args)
        failed = out.startswith(("EROARE", "REFUZAT"))
        first = out.strip().splitlines()[0] if out.strip() else "ok"
        lines.append(f"{i}. {name}: {first[:200]}")
        if failed:
            if not keep_going:
                lines.append(f"oprit la pasul {i}; pașii de dinainte au rămas aplicați (undo îi anulează pe rând)")
                break
        else:
            last = out
    return "\n".join(lines) + (f"\n--- ultimul pas reușit ---\n{last}" if last else "")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
