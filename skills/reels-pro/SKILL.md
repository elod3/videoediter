---
name: reels-pro
description: Montaj de reels / shorts cu motion graphics „de agenție” (stil Milad Aslani, Barsolmedia): cuvânt uriaș în spatele persoanei, tipografie în 3 registre, cuvinte care orbitează capul, carduri care plutesc, contor de calendar, balon de chat, tranziție cu pixeli, relight/fundal schimbat, sunet pe fiecare lovitură. Folosește-l când clientul cere „reel / short / TikTok cu animații”, „ca la X”, „text în spatele meu”, „text cinetic”, „să nu arate ca făcut de AI”, sau când un montaj iese plat, cu subtitrări și atât. Completează motion-design și motion-graphics; are prioritate la reels verticale cu un vorbitor.
---

# Reels pro

Diferența dintre un reel bun și „slop” nu e câte efecte are. E **o idee per scenă, un singur cuvânt uriaș, 3 registre
de tipografie, mișcare cu greutate (blur → clar, nu fade), sunet pe fiecare lovitură, liniște după lovitură**.
Referințele analizate stau în `references/` (citește `breakdown-DeC-xCeMrS6.md` înainte de primul reel din proiect).
Parametrii exacți ai blocurilor sunt în `motion_blocks`: verifică-i acolo; dacă un bloc lipsește, spune-o în
raport, nu inventa parametri. Fiecare bloc știe singur unde e fața și cât de luminos e cadrul de sub el: textul se
face închis pe fundal deschis, iar cuvintele și cardurile ocolesc fața.

## 0. Hook-ul și limbajul vizual (aici se pierd cei mai mulți oameni)
**Hook-ul:** în prima secundă se vede și se aude ideea, nu contextul și nici cine vorbește.
- Prima frază nu e „În momentul de față…”, „Salut, sunt…”, „Astăzi vreau să…”. Dacă vorbitorul începe așa, cauți
  fraza cu cifra, promisiunea sau contradicția (`reel_check` ți-o propune) și o pui în față: `hook_teaser(start,
  end)` sau tai începutul. La Alin: „…reduce consumul de energie al unei case cu 90%”, nu „pe piață sunt mai multe
  standarde”.
- Primul text mare intră la 0,0-0,3 s, pe cuvântul-lovitură al frazei din hook.
- **Banda cu numele (lower third) nu stă niciodată în hook.** O pui după hook (4-8 s), când omul a decis să rămână.
- `hook_variants` face 2-3 începuturi diferite pentru Trial Reels.

**Un singur limbaj vizual pe clip.** Ce face un montaj să pară „făcut de AI” e catalogul: fiecare lovitură în alt
stil (titlu 3D, apoi cupru extrudat, apoi stivă, apoi contor cu bară, apoi particule). Un editor bun alege:
- **un** stil de cuvânt mare (de ex. doar `ae_title_3d` SAU doar `stack_title`), repetat la fiecare lovitură;
- **un** stil de frază (`ae_kinetic` SAU `kinetic` SAU `headline`);
- cel mult un bloc special (cifra, un card), și cel mult un efect de atmosferă pe tot clipul;
- aceleași 2 fonturi și aceeași culoare de accent de la cap la coadă.
Ritmul vine din ce spune omul și din tăieturi, nu din câte efecte diferite încap. `reel_check` numără stilurile.

## 0b. Înainte să pui orice
1. `reel_plan` (după tăieturi): îți dă 3-6 cuvinte-lovitură din transcript, la ~2 s una de alta, cu blocul propus
   pentru fiecare, gata de dat la `motion_add`. E scheletul: citește `transcript_get` și schimbă ce nu e ideea
   frazei (rezultat, cifră, „stop”, „nimeni”, numele ofertei). Restul textului nu primește grafică.
   Ce pun editorii lui Iman pe ecran (OCR pe 6 clipuri, oct. 2026; `references/surse.md`):
   - cuvântul **după care vorbitorul face pauză** (de 2x mai des decât restul);
   - **fraze nominale scurte** („upfront capital”, „never disrespect momentum”) și **enumerări** („no resources,
     no connection, no money”);
   - la un substantiv repetat, **ce diferă**: „STONER / GAMER / GOSSIP friends”, nu „friends” de trei ori;
   - textul apare **odată cu primul cuvânt** din el sau la cel mult ~1 s după; stă ~3,5 s (de obicei 1,7-6,7 s);
   - **niciodată** mărcile de discurs („in my opinion”, „I always say”, „you know”), deși au pauză după ele.
   `reel_plan` le aplică pe toate; tu verifici sensul.
2. Împarte clipul în **scene de 1,8-3 s** (o idee fiecare). Fiecare scenă are: un cuvânt uriaș SAU un obiect-card,
   nu amândouă la același volum.
3. `motion_style(style="reel", palette="auto")` pentru reels cu vorbitor (League Gothic condensat pentru cuvântul
   uriaș + Kaushan Script de mână + Montserrat). Pentru
   brand serios păstrezi `iman` / `arhitect`, dar aplici aceleași reguli de mai jos.
4. O culoare de accent per scenă, luată din cadru (haina, fundalul, brandul); restul alb/negru. Maxim un accent
   pe cadru.

Pentru loviturile care trebuie să arate ca din After Effects (cuvântul care vine din adânc cu camera, fraza
cinetică pe voce, cifra cu bară, burst pe „stop”) folosește rețetele EffectCraft: `ae_title_3d`, `ae_kinetic`,
`ae_counter`, `ae_burst`, `ae_sweep_title` (skill **motion-effectcraft**). Aceleași reguli de reel se aplică.

Blocurile cu text (headline, stat, kinetic, quote, grafice, cta, review...) **fără `position`** se mută singure de pe
față și de pe banda subtitrărilor. Dai `position` doar când vrei exact acolo. Cuvântul uriaș din spate
(`stack_title`, `extrude`) fără `position` își pune singur baza astfel încât capul să acopere ~30% din litere.
`sfx_auto` ține whoosh-urile la cel puțin 3,5 s unul de altul; un bloc rămas fără sunet primește un pop discret.

## 1. Cele 3 registre (obligatoriu la orice text mare)
| registru | rol | proporție | exemplu |
|---|---|---|---|
| `word` | UN cuvânt condensat ultra-bold, MAJUSCULE sau Titlu | 10-16% din înălțimea cadrului | SELL, GYMS, EXIST |
| `accent` | script / brush, în accent, peste sau sub cuvânt | ~40% din mărimea lui `word` | „California”, „Day” |
| `top` / `bottom` | sans mic, 4-7 cuvinte, încadrează | ~25% din `word` | „Nobody cares what you” |
Raport mic : mare : accent ≈ 1 : 4 : 1,7. Contrast de mărime ȘI greutate ȘI stil. Un singur cuvânt uriaș pe
scenă. Fără al doilea titlu mare, fără 4 fonturi.

## 2. Rețete (timpii sunt în timp de montaj; „t” = momentul în care se rostește cuvântul-lovitură)

### A. Cuvânt uriaș în spatele persoanei („Scripts”, „sell”, „GYMS”)
Când: hook (primele 2 s), dezvăluire a ideii, o dată sau de două ori pe clip, pe cadru cu persoana la bust, cap
liber în mijloc.
```
motion_add(block="stack_title", start=t-0.15, end=t+1.4,
  params={"top":"Nobody cares what you","word":"sell","accent":"","reveal":"blur","tone":"accent"},
  behind=true)
# fără `position`, baza cuvântului cade singură pe fruntea vorbitorului (capul acoperă partea de jos);
# `accent` (scrisul de mână) stă ÎN FAȚA persoanei și ocolește fața; font="heavy" = sans gros, nu condensat
sfx_add("impact", t, -10)         # lovitura
sfx_add("whoosh", t-0.15, -14)    # cu 4-5 cadre înainte
```
- Intrare: cuvântul uriaș vine din blur 30 px → 0 în **0,3 s**, ease expo-out, fără bounce; `top` 0,1 s mai devreme,
  cuvânt cu cuvânt (0,1 s/cuvânt). Stă **0,8-1,3 s**, apoi iese în 0,2 s (blur + scale ↑ 1.05).
- Capul/umerii trebuie să acopere 15-35% din partea de jos a literelor. Dacă nu acoperă deloc, nu se vede
  efectul: micșorează persoana pe un fundal nou (`background(mode="studio", scale=0.75)`, vezi §3).
- Blocul din spate se oprește la tăietură: în clipul următor ar decupa alt cadru (`motion_add` te avertizează).
- Verifică ÎNTÂI `motion_preview` pe 3 momente: masca nu taie părul și mâinile care gesticulează. Dacă o taie,
  nu folosi `behind` pe secvența aia.

### B. Cuvinte pe arc în jurul capului („Stop buying videos instead”)
Când: o frază-manifest de 5-12 cuvinte spusă repede (hook, o „teză”). Cea mai bună pe un talking head apropiat.
```
motion_add(block="orbit_words", start=t0, end=t1,
  params={"text":"Stop buying videos instead","layout":"arc",
          "emphasis":["videos"],"times":[0.0,0.3,0.7,1.1,1.8]}, behind=true)   # times din transcript
# centrul și raza vin din față; x, y, radius doar dacă vrei alt punct. layout: around (continuă pe cerc),
# arc (centrat deasupra capului), tilt (cuvinte mari înclinate în zigzag, ocolesc fața), stack
```
- Un cuvânt = o apariție, **sincron cu vocea** (0,25-0,5 s între cuvinte); fraza se construiește pe cerc și
  cercul se rotește încet. Maxim 9 cuvinte; peste 6 devine greu de citit, taie fraza.
- `emphasis`: 1-2 cuvinte în accent, condensate și mai mari; restul alb (sau negru pe fundal deschis).
- Combinație bună: `orbit_words` + `zoom_animate(zoom_from=1.0, zoom_to=1.12)` lent pe același clip.

### C. Carduri care plutesc (dovadă, capturi, produs)
Când: se spune „am făcut X / am primit Y” și clientul are poze/capturi (nu inventa; fără poze nu pui carduri).
```
motion_add(block="float_cards", start=t, end=t+2.2,
  params={"layout":"around","labels":["12.500 lei"],"glow":true},
  images={"card1":"a3","card2":"a4","card3":"a5"})
sfx_add("whoosh", t, -12); sfx_add("pop", t+0.3, -14)
```
- 1-3 carduri. Intră cu whip + blur ~25 px → 0 în 0,3 s, overshoot mic (scală 1.04 → 1.0), apoi plutesc ±6 px
  încet. Rămân 1,6-2,4 s. Nu le pune peste față.
- Cardurile stau singure în coloana liberă de lângă față. Ca să le faci loc ca în referință, micșorează persoana pe
  un fundal nou: `background(clip_ids, mode="studio", value="#ECEAE6", scale=0.6, y=0.97, move=0.5)`.

### D. Contor de calendar („1 → 2 → 3 zile”)
```
motion_add(block="day_counter", start=t, end=t+1.8,
  params={"from":1,"to":3,"label":"Zile","title":"Prinde vizualizări","sub":""})
```
Doar când clipul spune o progresie în timp. Peste o tăietură (ascunde saltul). Pagina se răsfoiește în 3 cadre;
sunet: `click` la fiecare pagină.

### E. Balon de chat / card UI („This one tip will change your life”)
```
motion_add(block="bubble", start=t, end=t+1.6,
  params={"text":"Acest sfat","sub":"îți schimbă săptămâna","side":"left","tone":"accent"})
```
Pentru un sfat, o întrebare, o dovadă socială. Pop cu overshoot ~8%. Maxim 2 rânduri.

### F. Comic burst / linii de viteză (momentul „stai, ce?”)
```
motion_add(block="speed_lines", start=t, end=t+0.8, params={"tone":"light"}, behind=true)
motion_add(block="stack_title", start=t, end=t+0.8, params={"word":"STOP","tone":"dark"}, behind=true)
```
Max o dată pe clip. Cu `clip_fx(effects="flash")` pe intrare.

### F2. Cuvânt-obiect 3D (tema clipului)
```
motion_add(block="extrude", start=t, end=t+2.4, params={"word":"PASIV","material":"copper"}, behind=true)
motion_add(block="light_rays", start=t-0.3, end=t+2.8, params={"tone":"warm","intensity":0.2}, behind=true)
```
O dată pe clip, pe cuvântul care e TEMA lui. Literele se ridică din podea cu reflexie; `material` din
lumea clientului (cupru pentru arhitectură caldă, crom pentru tech / auto, `accent` = culoarea brandului).
`lay="floor"`: cuvântul culcat pe podea, jos în cadru. `stack_title` cu `reveal="glow"` e varianta plată, cu lamă
de lumină. Pe „înainte… după” în aceeași frază: `accent_to="#2F6BFF", accent_at=<secunda lui „după” în bloc>`.

### F3. Răspuns la comentariu (hook de conversație)
```
motion_add(block="comment_reply", start=0, end=2.6, params={"user":"ana.popescu","text":"Cât costă o casă pasivă?"})
```
Doar dacă există comentariul (clientul ți-l dă). Stă cât vorbitorul începe răspunsul, apoi iese.

### G. Tranziție cu pixeli peste tăietură (schimbare de idee)
```
motion_add(block="pixel_wipe", start=cut-0.25, end=cut+0.25, params={"color":"#E4202F"})
sfx_add("glitch", cut-0.1, -12)
```
Alternativ `transition_set(clip_ids, type="invertwhip", duration=0.2)` (whip + 2 cadre în negativ: tăietura dintre
scene din referințe), `chromawhip` (whip cu RGB split), `glitch`, `whipleft`, `zoomthrough`.
Una la 3-5 tăieturi, nu la toate.

### G2. Scena veche devine card (pivot între idei)
```
scene_card(clip_id="c4", corner="tr", hold=1.0)   # ultimul cadru real al scenei de dinainte, strâns într-un card
```
Pe tăietura dintre două idei, când a doua o continuă pe prima („și asta te duce la...”). Tăietura de sub card
rămâne dură (fără `transition_set` pe clip). Cardul e element mare: nimic alt mare cât stă (0,8-1,2 s).

### G3. Cuvinte care zboară pe lângă cameră
`orbit_words` cu `layout="fly"`: cuvintele vin din adânc, se așază, apoi trec pe lângă cameră cu blur. Pe o frază
rapidă de 3-5 cuvinte, cu persoana mică sau în cadru larg. Max o dată pe clip.

### H. Scena de dezvăluire (hook + payoff)
1. Hook (0-2 s): rețeta A sau B.
2. Dovadă (2-5 s): rețeta C sau `stat` (cifră reală).
3. Pivot: rețeta G.
4. Final (ultimele 2-3 s): `cta` cu acțiune reală. Un end card cu logo (`logo_reveal`) doar dacă clientul îl cere.

## 3. Look: grade, fundal, vignetă (ce se schimbă între „raw” și „editat”)
- Fundal plat/murdar → `background(clip_ids, mode="studio", value="#ECEAE6")`: studio luminat (gradient
  radial, vignetă, umbră de contact sub picioare/scaun). Pe culoare: `value="#5E6B3A"` (oliv), `"#7A1E22"`
  (vișiniu). `mode="dim"` = reflector pe persoană; `mode="asset"` = o poză reală a clientului;
  `mode="silhouette"` = persoana neagră plină pe alb (momentul grafic, max o dată).
- Persoana micșorată și mutată: `scale` 0.5-0.8, `x` (centrul), `y` (unde îi stau picioarele), `move` (în câte
  secunde alunecă acolo, cu ease). Merge doar pe color / asset / studio / silhouette.
- Interviu 16:9 pe vertical: persoana micșorată FIX (fără `move`) se ia dintr-o fereastră din sursă cât tot cadrul,
  deci umerii și mâinile ies din cadru pe margini, nu se termină drept în mijloc. `scale` 0.6-0.7, `y=1.0` lasă
  ~40% liber sus pentru cuvântul uriaș și titluri („aerisit”). Cu `move` > 0 rămâne vechiul decupaj.
- Contrast mai mare, negrii mai adânci, accent cald pe contur: `color_grade(asset, preset="cinematic",
  contrast=1.2, teal_orange=0.5)`.
- Vignetă + bloom: `clip_nodes` cu `vignette` și `glow(threshold 0.8, intensity 0.4)`, sau `clip_fx(effects="vignette")`.
  Pe alb, `studio` are deja gradientul și vigneta: nu mai adăuga una neagră.
- Subiectul rămâne ÎNTOTDEAUNA cel mai luminos element al cadrului după cuvântul uriaș.

## 4. Mișcare și ritm
- **Fără fade.** Intrările sunt blur → clar (20-30 px → 0, 6-10 cadre la 30 fps), scală 0,9 → 1,0 sau
  slide scurt de 40-80 px cu ease-out expo. Ieșirile sunt mai scurte (0,15-0,25 s) decât intrările.
- **Overshoot** doar pe obiecte „fizice” (carduri, baloane): 4-8%, revin în 0,25 s. Pe text mare: zero overshoot.
- **Anticipare:** un cadru-doi de mișcare invers sau un whip înainte de lovitură.
- **Motion blur** pe orice mișcare rapidă (`clip_keyframes(..., motion_blur=true)`).
- **Scenă nouă la 1,8-3 s.** Dacă vorbitorul are 5 s fără schimbare: punch-in `clip_keyframes` (zoom 1.0 → 1.18,
  0,25 s expo) sau tăiere pe alt cadru (`auto_pacing`, `zoom_on_words`). Nu schimba ceva doar „ca să se miște”.
- **Liniște după lovitură:** 0,6-1,0 s în care nu se mișcă textul; doar un push-in lent pe persoană.
- Densitate: intro (0-10 s) 4-6 elemente-lovitură, corp 1 la 4-6 s. Elemente simultane pe ecran: **max 5**
  (cuvânt + 1-2 rânduri + 1-2 carduri). Peste 5, scoate.
- Cuvântul stă pe ecran cât să fie citit de 2 ori: ~0,35 s/cuvânt + 0,7 s; pentru un singur cuvânt uriaș 0,8-1,3 s.

## 5. Sunet (fiecare lovitură are sunetul ei)
`sfx_auto()` pune acum sunetul exact pe lovitura fiecărui bloc (cuvântul uriaș devine lizibil, cardul aterizează,
pagina de calendar se rupe), nu la începutul blocului. Rulează-l după ce blocurile sunt finale, apoi ajustează.

| moment | sfx | când | dB |
|---|---|---|---|
| intrarea cuvântului uriaș | `impact` (+ `bass_drop` doar la hook) | exact pe primul cadru în care e lizibil | -9..-12 |
| înainte de lovitură | `whoosh` / `riser` | cu 0,12-0,3 s / 1 s înainte | -14 |
| cuvinte mici, carduri | `pop` / `click` | pe fiecare cuvânt/pagină, max 3 la rând | -16..-18 |
| tranziție cu pixeli | `glitch` | pe tăietură | -12 |
| cifră finală | `ding` | la sfârșitul `stat` | -14 |
- Regula: **un sunet = o mișcare**. Dacă `sfx_auto` pune sunete peste lucruri mici, scoate-le (`sfx_remove`).
- Muzică: duck pe voce. Sfx-urile stau sub voce (vezi dB din tabel). Tăcerea > 1,5 s în reel = pare înghețat.
- Fără același sunet de 3 ori consecutiv (variantele vin din bibliotecă, dar alternează tipul).
- Biblioteca: `vedit-sfx fetch` instalează sunetele Sonniss GDC (biblioteci profesionale: fâșâit de haină, pagină
  întoarsă, interfață, lovituri cinematice, booms de trailer) și le preferă celor CC0 de joc. Toate au aceeași tărie,
  deci dB-urile din tabel se aplică la fel pe orice variantă. Pe un vorbitor calm, `whoosh`/`swipe` organice (haină,
  hârtie) bat sunetele sintetice; `bass_drop` doar o dată, la hook sau la payoff.

## 6. Slop tells în editare video (dacă faci oricare, refaci)
0. **Subtitrări care nu respiră:** pe un reel cu blocuri, `captions_look(look="registers")` (cuvântul din
   `captions_emphasis` uriaș, condensat, restul mic) leagă subtitrările de grafică.
1. **Subtitrări peste tot și atât.** Un reel cu doar subtitrări word-pop și zero scene = slop. Subtitrările sunt
   baza, nu montajul.
2. **Fade-in/fade-out pe tot textul** sau „typewriter” pe titluri. Intrările sunt blur → clar.
3. **Același efect la fiecare tăietură** (zoom alternant, aceeași tranziție, același whoosh).
4. **Zoom sacadat alternant** pe un vorbitor calm; zoom-ul de punch-in pe fiecare propoziție.
5. **Text mare fără motiv în ce se spune**; cuvinte uriașe care nu sunt cuvântul-lovitură.
6. **Două cuvinte uriașe sau 4 fonturi pe același cadru**; text mic ilizibil pe telefon (<2,5% din înălțime).
7. **Text peste față/gură**; text care acoperă subtitrările.
8. **Emoji, iconițe decorative, stickere** puse ca umplutură.
9. **Gradient violet-albastru neon, glassmorphism, „glow” pe tot** (look de template AI). Glow doar pe UN element
   per scenă, în culoarea accentului din cadru.
10. **Sunet pe tot / sunet deloc.** SFX pe fiecare cuvânt = obositor; zero SFX = „ieftin”.
11. **Tranziții de tip „stea”/cub/pagină** din pachete implicite.
12. **Mișcare fără ease** (liniară), sau cu overshoot pe tot (rubber). Ease-out expo e implicitul.
13. **Grade identic cu raw-ul** când fundalul e plat și murdar: nu există „look” fără grade și fundal curat.
14. **Cifre/dovezi/capturi inventate.** Fără ele, nu pui `stat`, `float_cards`, `day_counter`, `review`,
   `comment_reply`, `progress`.
17. **Particule și raze ca decor.** `particles` max o dată, `light_rays` max de două ori, fiecare doar pe momentul lui
   (`reel_check` le numără).
15. **Montaj fără pauze:** 0 secunde de liniște după lovitură; ochiul nu are unde să se odihnească.
16. **Copierea unui creator cadru cu cadru** (logo, panouri, text identic). Folosești tehnica, nu lucrarea.

## 7. Verificare înainte de predare
0. `reel_check` (și `reel_check(path=<render>)` după randare): regulile de mai sus măsurate automat. Repară până
   nu mai e niciun P0 / P1. `timeline_frame(at)` îți arată cadrul exact al oricărui moment, fără render întreg.
1. `motion_preview` pe fiecare bloc `behind` (cadrul real, cu fundalul nou): masca, lizibilitate, acoperire 15-35%.
2. `render(preview=true)` apoi `frames_look` la 3-4 momente-lovitură + 1 moment calm.
3. Numără: elemente simultane ≤ 5? Un singur cuvânt uriaș pe cadru? Fiecare lovitură are sunet?
4. Reel-ul se înțelege cu sunetul oprit? (textul poartă ideea) și cu textul ascuns? (vocea poartă ideea).
5. `qa_check`.

## Din referințele neanalizate adânc
Porsche GT3 (tăieturi pe beat, RGB split): skill `beat-montage`. Will Schafer (documentar cinematic): skill
`cinematic-story`.
