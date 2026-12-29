---
name: motion-principles
description: Meseria de motion designer, aplicată în vedit (ambele motoare, HTML și EffectCraft): de ce se mișcă ceva, timing și durate pe tip de element, curbe (ease out / in / in-out, overshoot, influențe AE ↔ cubic-bezier), stagger și coregrafie, cele 12 principii ale animației aplicate la grafică, tipografie cinetică sincronă cu vocea, compoziție și zone sigure pe 9:16 / 16:9, ritm pe muzică, adâncime și cameră, culoare în mișcare, tranziții, sunet, ce face o animație să pară ieftină sau „făcută de AI”, plus lista de verificare pe cadre. Citește-l ÎNAINTE de orice motion graphics în vedit (motion_add, ae_script, graphic_add), când cineva cere „animații profesionale / ca de agenție / să arate scump”, sau când o animație „nu se simte bine” și trebuie spus de ce.
---

# Principiile mișcării

Motion graphics bune nu se văd ca „animații”. Spectatorul înțelege mai repede, se uită unde trebuie și ține
minte ideea. Orice regulă de mai jos servește asta. Când o regulă se bate cap în cap cu claritatea, câștigă
claritatea.

Referințele de breaslă din care vin principiile: Frank Thomas & Ollie Johnston, *The Illusion of Life* (1981,
cele 12 principii ale animației Disney); ghidurile de mișcare din Material Design (Google) și Human Interface
Guidelines (Apple); practica de motion design (School of Motion, studiourile de titluri). Cifrele de timing de
aici sunt **valori de lucru**, nu legi: verifici pe cadre și ajustezi.

## 1. De ce se mișcă? (întrebarea de la care pornește orice)

O mișcare are voie să existe doar dacă face una din astea:
1. **Atrage privirea** acolo unde e informația (cuvântul-cheie, cifra, produsul).
2. **Explică o relație**: de unde vine ceva, ce se transformă în ce, ce e înainte și ce e după.
3. **Dă ritm** vorbirii sau muzicii (lovitura pe cuvânt, tăietura pe beat).
4. **Dă caracter** brandului (o semnătură recognoscibilă, aceeași pe tot clipul).

Dacă nu poți spune care din patru, scoate mișcarea. „Să nu fie static” nu e un motiv: imaginea video se mișcă
deja.

## 2. Timing: cât durează

Valori de lucru la 30 fps, pe un ecran de telefon:

| element | intrare | stă pe ecran | ieșire |
|---|---|---|---|
| cuvânt uriaș (lovitură) | 0,25-0,4 s | 0,8-1,3 s (de 2 ori citit) | 0,15-0,25 s |
| titlu de 3-8 cuvinte | 0,5-0,8 s (cu stagger) | ~0,35 s/cuvânt + 0,7 s | 0,3-0,4 s |
| cifră care urcă | 0,8-1,4 s urcarea | 0,8 s după valoarea finală | 0,3 s |
| card / balon / notificare | 0,3-0,45 s (cu overshoot mic) | 1,6-2,4 s | 0,2-0,3 s |
| lower third | 0,4-0,6 s | 2-3 s | 0,3 s |
| linie / subliniere care se desenează | 0,3-0,6 s | — | odată cu textul |
| mișcare de cameră (push, pan) | toată scena, lent | — | — |
| tranziție între scene | 0,15-0,4 s (whip: 0,1-0,2 s) | — | — |

Reguli:
- **Ieșirile sunt mai scurte decât intrările** (~60-70%). Ochiul a citit deja; ieșirea doar face loc.
- **Distanța cere timp**: un element care traversează tot cadrul are nevoie de mai mult decât unul care se
  mută 40 px. Elementele mari se mișcă mai lent decât cele mici.
- **Ritmul general**: o schimbare vizuală la 1,8-3 s în reels; 4-8 s în video lung educațional. Peste asta,
  ochiul pleacă; sub asta, obosește.
- **Liniște după lovitură**: 0,6-1,0 s în care textul nu se mai mișcă (cel mult un push-in lent).

## 3. Curbele (easing)

Nimic fizic nu pornește și nu se oprește instant. Curba spune *cum* și e jumătate din „feel”.

| curbă | când | CSS / GSAP | AE / EffectCraft (`keys(..., ease)`) |
|---|---|---|---|
| **ease out** (pornește repede, se așază lung) | intrări, orice ajunge pe ecran | `cubic-bezier(.16,1,.3,1)` / `expo.out` | `out` (influență 8 / 92) |
| ease out tăios | lovitura cuvântului, scale scurt | `cubic-bezier(.05,1,.2,1)` | `snap` (2 / 98) |
| **ease in** (pornește lent, pleacă repede) | ieșiri, lucruri care pleacă din cadru | `cubic-bezier(.7,0,.84,0)` / `expo.in` | `in` (92 / 8) |
| **ease in-out** | ceva care se mută dintr-un loc în altul pe ecran; camere | `cubic-bezier(.65,0,.35,1)` | `inout` (70 / 70) |
| overshoot (depășește și revine) | obiecte „fizice”: carduri, baloane, iconițe, sigilii | `back.out(1.4)` / `cubic-bezier(.34,1.56,.64,1)` | chei: 0 → 104-108% → 100% (`pop()`) |
| liniar | doar mișcări continue: rotire, scroll, contor de timp, particule | `linear` | `linear` |

- **Text mare: zero overshoot.** Literele care sar arată a template de PowerPoint.
- **O singură familie de curbe pe tot clipul.** Expo out peste tot + back.out doar la obiecte = coerent.
- Când ceva „pare moale”: curba de intrare e prea simetrică (influențe egale) sau durata prea lungă. Când pare
  „smucit”: durata prea scurtă pentru distanță sau lipsește motion blur-ul.

## 4. Coregrafie: ordinea și stagger-ul

- **Containerul înainte de conținut**: panoul se deschide, apoi textul intră în el; nu invers.
- **De la mare la mic**: titlul, apoi subtitlul, apoi detaliile (0,1-0,2 s între niveluri).
- **Stagger** (decalaj): litere 0,02-0,05 s; cuvinte 0,06-0,12 s; rânduri 0,1-0,2 s; carduri 0,1-0,15 s.
  Suma unui stagger lung nu depășește ~0,6 s, altfel ultimele elemente vin prea târziu.
- **O singură mișcare principală pe scenă.** Celelalte elemente se așază discret (fade + 10-20 px), ca să nu
  concureze cu ea.
- **Direcția are sens**: lucrurile vin dinspre locul cu care au legătură (cardul iese din vorbitor, săgeata
  vine din cifra la care se referă). În cultura noastră, ce urmează vine din dreapta, ce a fost pleacă în stânga.
- **Ieșirile în ordine inversă sau toate deodată**, mai repede decât intrările.

## 5. Cele 12 principii, traduse în grafică

| principiu | în motion graphics |
|---|---|
| squash & stretch | doar la obiecte cu „corp” (un sigiliu care aterizează, o bulă): 5-10%, niciodată la text |
| anticipation | un cadru-două de mișcare inversă sau un whip înainte de lovitură; whoosh-ul de sunet cu 0,1-0,2 s înainte |
| staging | o singură idee pe ecran; spațiu gol în jurul ei; fața vorbitorului nu e acoperită |
| straight ahead / pose to pose | pose to pose: cheile la poziții clare, curbele fac restul |
| follow through & overlapping action | stagger-ul; o linie care se mai întinde puțin după ce textul s-a oprit; o umbră care întârzie |
| slow in & slow out | curbele de mai sus |
| arcs | mișcările lungi pe arc, nu pe linie dreaptă (cardul care zboară, camera care se rotește) |
| secondary action | detaliul care întărește lovitura: o linie, un burst, o lumină care trece; mai mic și mai târziu |
| timing | tabelul din §2; ritmul vocii |
| exaggeration | scala de la 130-140% la 100% pe lovitură; nu mai mult decât suportă tonul brandului |
| solid drawing | în grafică: adâncime coerentă (umbre, perspectivă, același unghi de lumină) |
| appeal | forme simple, tipografie bună, o culoare de accent; nimic „de efect” fără idee |

## 6. Tipografie cinetică (text care se mișcă pe voce)

- **Sincron cu vocea**: cuvântul apare când e rostit, nu înainte (spoilerul omoară lovitura) și nici cu peste
  0,1 s după. Timpii vin din transcript (`times`).
- **1-4 cuvinte pe „bătaie”**; o frază lungă se sparge în grupuri de sens, nu la număr fix de cuvinte.
- **Ierarhie în 3 registre**: cuvântul-cheie uriaș (condensat, accent), restul mic (sans), eventual un
  cuvânt de mână (script). Raport aproximativ 1 : 4 : 1,7. Mărimea arată importanța, nu designul.
- **Citire**: cel puțin ~0,35 s pe cuvânt + 0,7 s pentru tot grupul; un singur cuvânt uriaș 0,8-1,3 s.
- **Mărimi minime pe telefon** (cadru 1080×1920): text care trebuie citit ≥ ~42 px înălțime de literă mică
  (≈ 2,5% din înălțime); cuvânt uriaș 10-16% din înălțime.
- **Spațiere**: tracking larg (+40..+120) doar la majuscule mici (kickere, roluri); la titluri mari tracking 0
  sau ușor negativ; la condensate (League Gothic) +10..+20.
- Nu anima tot textul la fel: titlul intră din blur pe litere, subtitlul doar fade + 10 px.

## 7. Compoziție și zone sigure

**9:16 (Reels, TikTok, Shorts)**:
- Sus ~8-10%: bara de stare și numele contului. Fără text acolo.
- Jos ~18-20%: descrierea, butoanele, sunetul. Fără informație acolo. Pentru reclame, Meta cere mai mult loc
  jos (zona CTA); verifică ghidul curent înainte de o reclamă.
- Dreapta ~12-15%: butoanele de like/comentariu/share pe verticala de jos.
- Subtitrările stau pe la 65-70% din înălțime; motion graphics deasupra lor sau în golul de lângă față,
  niciodată peste ele.
- Fața: nimic peste ochi și gură. Cuvântul uriaș poate sta în spatele capului (behind) cu capul acoperind
  15-35% din litere.
- vedit face asta singur la blocurile fără `position` (DODGE + `slot()` în EffectCraft); dai `position` doar
  când ai un motiv.

**16:9**: title safe ~5-10% de la margini; lower third în treimea de jos, stânga; nimic important lângă
margini (crop-ul pentru vertical îl taie).

**Echilibru**: un element mare + mult spațiu gol > multe elemente mici. Aliniază la grilă (margini egale,
același x pentru elemente înrudite).

## 8. Ritm și muzică

- Tăieturile și loviturile mari pe beat (`beats_detect`); mișcările mici pot sta între beat-uri.
- Vârful mișcării (momentul în care cuvântul devine lizibil) cade pe beat, nu începutul ei: pornește
  animația cu durata intrării înainte.
- Pe vorbire fără muzică, ritmul îl dă vocea: lovitura pe silaba accentuată a cuvântului-cheie.
- Densitate: în primele 10 s ale unui reel, 4-6 lovituri; în corp, una la 4-6 s; la final, una (CTA sau
  concluzia). Maxim 5 elemente simultan pe ecran.

## 9. Adâncime, 3D, cameră

- **Paralaxă** = 2-3 planuri la adâncimi diferite + o cameră care se mișcă puțin. Push-in de 150-300 px pe
  durata scenei e suficient; mai mult amețește.
- **Motion blur** pe tot ce se mișcă repede (în EffectCraft e real; în HTML e simulat cu blur pe intrare).
- 3D are sens când arată spațiu (un cuvânt care vine din adânc, un card care se întoarce); nu roti text
  doar pentru că se poate.
- Lumina și umbrele vin din aceeași direcție pe tot clipul.

## 10. Culoare în mișcare

- O culoare de accent pe scenă (din filmare sau brand), restul alb/negru/neutru. Accentul marchează
  cuvântul-cheie, linia, cifra: informație, nu decor.
- Contrast: text alb pe zone întunecate, închis pe zone luminoase (vedit face autoInk); dacă fundalul e
  amestecat, o umbră moale sau un panou semi-opac, nu un contur gros.
- Schimbarea accentului în timpul unei scene (`accent_to`) doar când textul o cere („înainte / după”).
- Glow numai pe un element pe scenă și în culoarea accentului.
- Teoria (contrastele lui Itten, 60/30/10, color script pe tot clipul, pielea pe vectorscop): skill `color-theory`.

## 11. Tranziții

| tranziție | când | durată |
|---|---|---|
| tăietură seacă | implicit; schimbare de idee clară | 0 |
| whip / swipe (cu blur) | energie, schimbare de subiect în același ton | 0,1-0,2 s |
| match cut (formă sau mișcare continuă) | legătură vizuală între două scene | 0 |
| mască / wipe pe un element grafic | intrare în capitol, schimbare de secțiune | 0,3-0,5 s |
| scena veche devine card (`scene_card`) | „și asta duce la...” | 0,8-1,2 s |
| zoom through / pixeli / glitch | o dată-de două ori pe clip, pe pivot | 0,2-0,5 s |
| fade la negru | final, trecere de timp | 0,4-0,8 s |
Aceeași tranziție la fiecare tăietură = slop. Una „specială” la 3-5 tăieturi; restul tăieturi seci.

## 12. Sunet

Fiecare lovitură vizuală are sunetul ei; mișcările mici nu. Whoosh cu 0,1-0,2 s înainte de intrare, impact
pe momentul în care cuvântul devine lizibil, pop pe carduri, click pe pagini/liste, ding pe cifra finală. Nu
același sunet de 3 ori la rând; nu sunet pe fiecare cuvânt. `sfx_auto` aplică asta; tu ajustezi. De ce (straturile lui
Murch, mascarea, synchresis, ce se aude pe telefon): skill `sound-theory`; verificarea: `mix_check`.

## 13. Ce face o animație să pară ieftină (motion slop)

1. Același fade-in-up pe tot.
2. Easing liniar sau `ease` implicit; overshoot pe text.
3. Totul intră deodată, fără ordine.
4. Durate egale peste tot (0,5 s la toate), indiferent de mărime și distanță.
5. Text peste față, peste subtitrări sau în zona UI a aplicației.
6. Două cuvinte uriașe sau 4 fonturi pe același cadru.
7. Efecte fără idee: glow pe tot, particule ca decor, raze de lumină pe tot clipul, shatter „pentru că se
   poate”.
8. Gradient violet-albastru, neon, glassmorphism.
9. Mișcare fără motion blur la viteze mari (stroboscop) sau blur peste tot (ceață). Pe blocurile HTML:
   `motion_blur(project, 8)` înainte de render-ul final (obturator de 180°, ca în After Effects și în film; 8
   momente pe cadru, 16 = ca AE). Blocurile `ae_*` au blur-ul lor din EffectCraft.
10. Elemente care se taie sec la finalul blocului (fără ieșire).
11. Tranziția „de pachet” (cub, pagină, stea) la fiecare tăietură.
12. Animație care începe înainte de cuvânt (spoiler) sau mult după (decalaj).
13. Cifre, recenzii sau capturi inventate (nu e animație, dar ucide tot).

### Catalogul de efecte (cel mai des motiv pentru „pare AI”)
Fiecare lovitură în alt stil (3D, apoi metal extrudat, apoi stivă, apoi particule) arată ca un demo de template.
Designerii buni fac un sistem: un stil de cuvânt mare, un stil de frază, un accent, două fonturi, repetate. Varietatea
vine din conținut (ce cuvânt, cât de mare, unde stă) și din timing, nu din alt efect. Particulele, razele de lumină și
exploziile de lumină: cel mult unul pe clip, cu motiv.

## 13b. Look-uri și tempo (biblioteca din `vedit/motion/styles`)

Un look = paleta + perechea de fonturi + tempo + profilul de sunet. Îl alegi o dată pe clip
(`motion_style_set(style=...)`) și nu-l amesteci. `motion_blocks` / `motion_style_set` arată descrierea fiecăruia.

| look | când | tempo |
|---|---|---|
| `iman_paper` | vlog de film, interviu calm, fundal deschis; capitole pe hârtie, roșu | chill |
| `iman_neon` | studio întunecat cu lumină colorată; sans + serif italic cu glow | chill |
| `iman_cobalt` | scene de poveste ilustrate monocrom (hărți, seif, glob) | chill |
| `iman_white` | educativ curat, carduri albe cuvânt cu cuvânt | chill |
| `film` | documentar cald, aproape fără animație | chill |
| `hyper` | energie: totul de două ori mai repede, sunet pe fiecare mișcare, galben acid | hyper |
| `cobalt_pink`, `forest_lime`, `red_pink`, `safety_orange` | combinații neobișnuite care opresc scroll-ul | hyper |
| `chocolate_ice`, `butter_navy` | neobișnuite, dar liniștite | chill |

**Chill ≠ lent peste tot.** La Iman, corpul clipului e aproape nemișcat (subtitrări mici, tăieturi pe respirație),
iar mișcarea apare doar la schimbarea de idee: atunci camera zboară, cu motion blur, și nu se oprește. Contrastul
dintre liniște și zbor e ce face chill-ul să nu fie plictisitor. **Hyper** înseamnă intrări de 0,2-0,35 s, sunet pe
fiecare mișcare (`sfx_auto` lasă whoosh-uri la 1,2 s în loc de 4,5) și cuvinte care schimbă culoarea pe beat, dar
tot un singur stil de text.

Fonturile din bibliotecă (toate OFL, cu ăâîșț și őű): Montserrat, Inter Tight (inclusiv Light Italic pentru
subtitrări mici), Bricolage Grotesque, Syne, Unbounded (display neobișnuit), League Gothic, Bebas Neue, Anton,
Barlow Condensed (ExtraBold Italic: titlu de capitol), Playfair Display și Cormorant Garamond italic (fontul special
pentru cuvântul-cheie), Instrument Serif, Kaushan Script, Great Vibes, Caveat, Archivo, DM Mono.

Ce face Iman, măsurat cadru cu cadru: `references/iman.md`.

## 14. Verificarea pe cadre (înainte de predare)

Pentru fiecare bloc, `motion_preview` (sau `timeline_frame`) la 3 momente: în mijlocul intrării, pe
lovitură, chiar înainte de ieșire. Întreabă:
1. Se citește pe un telefon ținut la 30 cm? (mărime, contrast)
2. Unde se uită ochiul primul? E locul corect?
3. Fața și subtitrările sunt libere? Zona UI e liberă?
4. Curba se simte (intrare rapidă, așezare lungă)? Ieșirea e mai scurtă?
5. O singură mișcare principală?
6. Ritmul: lovitura cade pe cuvânt / beat?
7. Ar putea fi pe clipul oricui (template)? Dacă da, leagă-l de ce spune clientul.
Apoi `reel_check` și un `render(preview=true)` văzut cap-coadă, cu sunet.
