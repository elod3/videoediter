# Biblioteca de sunete și pachetul de editor: cercetare (29 oct 2026)

## Problema
Biblioteca veche: 221 de sunete în 13 tipuri, majoritatea CC0 de joc (Kenney, VideoEditingSFX), plus 42 din Sonniss.
Lipseau tipurile pe care un editor le pune zilnic: foley care descrie ce se vede (bani, hârtie, tastatură, ceas),
paturile (room tone, ambianță) și loviturile de trailer (braam, transition).

## Ce am comparat (licența e criteriul întâi: e agenție, clipurile clienților sunt comerciale)

| sursă | mărime | licență | de ce da / nu |
|---|---|---|---|
| Sonniss GDC 2015-2026 | 78 de arhive, ~7500 de WAV, 257 GB | royalty-free, comercial, fără atribuire; fără redistribuire, fără antrenare AI | **da**: studio profesionist, liber comercial. Se descarcă la cerere prin HTTP Range (doar fișierul ales), deci fiecare instalare ia singură de la Sonniss |
| Freesound | ~730k (≈52% CC0) | per fișier: CC0 / CC-BY / CC-BY-NC | parțial: API cu cheie; originalele cer OAuth2. Calitate foarte inegală. De adăugat cu filtru `license:"Creative Commons 0"` + rating, dacă Előd face cheie |
| Pixabay SFX | mare | licența Pixabay (comercial, fără redistribuire separată) | mai ales MP3, fără API pentru audio, Cloudflare |
| Mixkit | mic, curatoriat | licența Mixkit (comercial) | fără API |
| ZapSplat | mare | gratuit doar cu credit | nu (credit pe fiecare postare a clientului) |
| BBC Sound Effects | 33k | RemArc: necomercial | nu |
| Meme SFX (vine boom etc.) | - | înregistrări cu drepturi | nu: Content ID, plus sună a template |

Surse: [Sonniss GDC](https://gdc.sonniss.com/), [arhiva anilor](https://sonniss.com/gameaudiogdc),
[licența GDC](https://sonniss.com/gdc-bundle-license/), [Freesound API](https://freesound.org/docs/api/resources_apiv2.html),
comparații de licențe: [sonilo.com](https://sonilo.com/blog/comparisons/best-free-sound-effects-sites-2026),
[assethoard](https://assethoard.com/blog/free-sound-effects-2026).

## Ce am măsurat în catalogul Sonniss
- 78 de arhive listate prin directorul central al fiecărui zip (câțiva MB per arhivă, nu 257 GB).
- 7492 de fișiere audio, 1346 de biblioteci. **Bundle-urile GDC sunt mostre**: 2-10 fișiere din fiecare bibliotecă,
  deci catalogul e lat, nu adânc. Multe fișiere țin mai multe lovituri la rând („x5”, „Sequence”), iar `split_hits`
  le desparte (testat: „Paper Handling and Turning Sequence” → 3 sunete).
- Mediana: 5,7 MB (~20 s la 48 kHz/24 bit), p90: 91 MB (ambianțe lungi, ambisonic). Din paturi se citesc doar
  primii ~75 s din fluxul deflate, nu tot fișierul (un room tone de 270 s: 21 s de lucru).
- Clasificarea după nume (reguli + categoriile UCS din nume, ex. `AMBRoom_`, `DSGNBram_`, `UIClick_`) e zgomotoasă la
  tipurile largi („reverse” prindea mașini cu marșarier). Ce am făcut: lista `AVOID` (arme, vehicule, monștri,
  horror, ambisonic), bibliotecile de editor/UI/trailer urcă în scor. Verificarea finală se face cu urechea
  agentului (CLAP din `vedit/listen.py`): un sunet care nu seamănă cu tipul lui iese din pachet.

## Overlay-urile vizuale (`vedit/overlaylib.py`)
- Light leak-ul vechi era desenat în Chromium (procedural). Regula „fără slop” a lui Előd: material real înaintea
  celui procedural.
- Sursa: Pexels (licență: gratuit, comercial, fără atribuire; nu se revinde neschimbat ca stock). 144 de candidați din
  10 căutări, aleși **cu ochiul** pe planșe de cadre: 38 rămași (light leak, film burn, grain, dust, ramă de film, VHS,
  bokeh, flare). Am scos cadrele pline și luminoase (spală imaginea în screen), artificiile, lumânările.
- Amestecul: `screen` pentru lumini pe negru (negrul nu schimbă nimic); granulația pregătită ca **grain extract**
  (imaginea minus varianta încețoșată, centrată pe 50% gri) și pusă cu **grainmerge**: adaugă bob fără să mute
  luminozitatea (testat: media cadrului se schimbă cu <4/255, diferența pixel cu pixel >2).
- De ce nu CC0 pe overlay-uri: n-am găsit pachete CC0 de light leak / film burn filmate (doar Pexels / Pixabay cu
  licențele lor, sau pachete cu credit obligatoriu ca Enchanted Media).

## Rămase
- Tranzițiile GL (gl-transitions, MIT; portate în expresii xfade de scriptituk/xfade-easing, MIT): merg pe ffmpeg
  normal, dar cer `-filter_complex_threads 1` (stare comună în expresie), adică tot montajul pe un fir. De făcut ca
  randare separată a ferestrei de tranziție, dacă le vrem.
- LUT-uri de film: **nu** importăm colecția HaldCLUT a lui Pat David (RawTherapee / G'MIC, „Kodak Portra”, „Fuji”...).
  Nici postarea lui ([patdavid.net](https://patdavid.net/2015/03/film-emulation-in-rawtherapee/)), nici RawPedia, nici
  G'MIC nu dau o licență pentru fișiere, iar repo-ul MIT care le redistribuie (YahiaAngelo/Film-Luts) scrie singur că
  nu e proprietarul lor. LUT-urile oficiale Fujifilm sunt CC BY-NC-SA (necomercial), iar spektrafilm are licență
  proprie. Look-urile de film rămân cele construite de vedit (`style.py` coace propriul LUT din parametri).
- Muzica: ACE-Step 1.5 (cod și greutăți MIT, muzica generată se poate folosi comercial, date de antrenare licențiate
  după autori) generează instrumental cu durată, BPM și tonalitate date: piesa cât clipul. Pe CPU: ~1-5 min/piesă
  (neverificat). Necesită instalare pe VPS.
