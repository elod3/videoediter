---
name: sound-theory
description: Teoria sunetului aplicată în vedit, ca la un sound designer de film. Acoperă trei familii de sunet și limita de straturi (Murch), ierarhia cu vocea în centru, mascarea în frecvență și în timp, sincronizarea sunet-imagine (Chion), benzile de frecvență și ce se aude pe telefon, construcția unui efect din straturi, muzica folosită ca sound design, contrastul în sunet (liniște → lovitură, subțire → plin, aproape → departe), țintele de loudness pe platformă și verificarea cu `mix_check`. Citește-l ÎNAINTE de orice decizie de sunet (sfx_auto, sfx_add, music_set, music_fit), când un clip „sună ieftin / a template / obositor”, când vocea nu se înțelege peste muzică sau efecte, sau când cineva cere „sound design ca la agenție / ca Iman”.
---

# Teoria sunetului

Imaginea arată, sunetul face ca ce vezi să se simtă real. Michel Chion îi spune „valoare adăugată”: sunetul
schimbă felul în care e percepută imaginea, iar spectatorul crede că a văzut ce de fapt a auzit. Un editor
amator pune sunete *pe* imagine. Un profesionist decide ce *trebuie să simtă* omul și abia apoi alege sunetul
potrivit, sau liniștea.

Sursele și cifrele sunt în `references/surse.md`, teoria pe larg în `references/teorie.md`.
Ca să afli ce e într-un sunet (vârful unui efect, drop-ul, tempo-ul, dacă se aude pe telefon) sau să cauți
unul după sens: skill-ul `sound-listen` (`audio_listen`, `audio_search`).

## 1. Trei familii, nu „sunete”

Walter Murch (Apocalypse Now, The Godfather) împarte tot ce se aude pe o axă:

| familia | exemplu | cum îl procesează creierul |
|---|---|---|
| **codat** (violet) | vocea, cuvintele | trebuie „decodat”: limbaj |
| **la mijloc** (verde/galben) | efecte: pași, ușă, whoosh, impact | jumătate informație, jumătate senzație |
| **întrupat** (roșu) | muzica, atmosfera tonală | se simte direct, fără cod |

**Legea celor două straturi și jumătate.** Din aceeași familie, omul urmărește clar cel mult ~2,5 straturi
deodată. Al treilea strat de același fel nu mai e perceput ca element separat: se topește într-un grup. Dacă
sunetele sunt împărțite pe toată axa, limita urcă la ~5 straturi pe orice fereastră de ~5 s: o voce, o
muzică, efecte „lingvistice” (pași), efecte „muzicale” (o atmosferă tonală) și efecte la mijloc.

În vedit asta înseamnă:
- Peste voce, cel mult **un** efect la un moment dat. Două efecte care se suprapun peste voce înseamnă deja trei
  straturi codate și semicodate: se aude zgomot.
- Trei pop-uri în aceeași secundă nu se aud ca „pop, pop, pop”. Se aud ca o singură „ploaie de pop-uri”, iar
  dacă asta nu e intenția, unul e de ajuns.
- Muzica plus atmosfera plus efectele încap ușor (familii diferite). Două muzici deodată (o melodie peste
  muzica de fundal) se fac doar cu grijă.

## 2. Vocea e centrul

Tot mixul se negociază cu vocea. Ea poartă informația, iar dacă nu se înțelege, restul nu mai contează.
- Urechea e cea mai sensibilă între **2 și 5 kHz** (rezonanța canalului urechii, ISO 226). Acolo stau
  consoanele, deci inteligibilitatea. Ce acoperă banda asta concurează direct cu vocea.
- Vocea are greutate (100-250 Hz), corp (250 Hz-1 kHz), prezență (2-5 kHz), sibilanță (5-8 kHz) și aer
  (10 kHz+). „Noroiul” se adună pe 200-500 Hz când voce + muzică + efecte au toate energie acolo.
- Muzica sub voce, mediana cât vorbește omul, măsurată pe clipurile lui Iman: −18 dB (2023), −22…−24 (2024,
  motion graphics), −26…−33 (2025, cinematic), −39 (2026, vlog). Pentru un reel cu motion graphics:
  **−20…−24 dB** sub voce, cu ducking. Pe scenele fără voce, muzica urcă (`render._music_lift`, +4 dB).

## 3. Mascarea: de ce un sunet îl „șterge” pe altul

**În frecvență.** Un sunet tare ascunde sunetele apropiate ca frecvență. Mascarea se întinde **în sus**: un
bass sau un impact jos acoperă mult mai ușor frecvențele înalte decât invers („upward spread of masking”). De
aceea un bass_drop pe o frază îi mănâncă consoanele, iar un click subțire nu deranjează vocea.

**În timp.** Un sunet brusc ascunde ce vine imediat **după** el, pe ~100 ms (forward masking), și puțin din ce
e imediat **înainte**, pe ~20 ms (backward masking). Regulile care decurg de aici:
- Impactul nu cade pe începutul cuvântului-cheie. Îl pui în pauza dinainte, ca vorba să înceapă la cel puțin
  ~0,15 s după atacul lui, sau îl lași pe cuvânt dar mult mai încet.
- Whoosh-ul cu vârful pe tăietură, nu peste prima silabă de după ea.
- `mix_check` semnalează efectele care cad în primele 120 ms ale unui cuvânt.

## 4. Sincronizarea face sunetul să „lipească”

Chion numește *synchresis* fuziunea instantanee dintre ce vezi și ce auzi când se întâmplă **exact** în același
timp. Un topor pe lemn, pus pe o bâtă de baseball, se citește ca o lovitură foarte puternică, nu ca o greșeală.
Asta e și puterea, și capcana:
- Sunetul **definește greutatea** mișcării. Același card care intră cu un pop pare ușor, cu un thump jos pare
  greu și important. Alege sunetul după cât de important vrei să pară elementul, nu după ce face.
- Un sunet sincron pe o mișcare mică o face ridicolă (mișcarea primește o greutate pe care n-o merită). De aceea
  mișcările mici nu au sunet (motion-principles §12).
- Sincron înseamnă pe cadru: lovitura pe cadrul în care elementul devine lizibil (impact), whoosh-ul cu
  0,1-0,2 s **înainte** (anticipă), ding-ul pe cifra finală.

## 5. Ce se aude pe telefon

Majoritatea oamenilor văd reelurile pe difuzorul telefonului: aproape nimic sub ~200-300 Hz (practică de mix;
de verificat pe telefonul tău). Consecințele:
- Un efect care are doar bass (sub_drop, thump fără atac) **nu există** pe telefon. Orice lovitură joasă are
  nevoie de un strat de atac (click, crack, 1-5 kHz) ca să fie auzită.
- Vocea se verifică și pe difuzor mic: dacă se înțelege acolo, se înțelege oriunde.
- `mix_check` măsoară ce parte din energia fiecărui efect stă peste 300 Hz și avertizează sub 15%.

## 6. Un efect bun e făcut din straturi

Sound designerii construiesc un sunet din 2-3 bucăți, fiecare cu rolul ei (Murch: un strat = o serie unitară,
fără goluri):
1. **atacul** (transient): primele 10-30 ms, dau sincronizarea și se aud pe telefon;
2. **corpul**: greutatea (thump, bass), 50-300 ms;
3. **coada**: reverb, sclipire, 0,3-1,5 s; spune cât de mare e spațiul.

Coada nu trece peste prima silabă a frazei următoare (v. §3). Trei straturi e maximul pe un singur eveniment.

## 7. Muzica e sound design

La Iman, muzica face aproape toată munca: efectele sunt rare și grele, iar pe scene muzica urcă. Pentru tine:
- **Arcul**: muzica urmează povestea (tensiune → eliberare), nu doar „stă sub”. Schimbă muzica sau intensitatea
  la întorsătura poveștii, nu la întâmplare.
- **Tăieturile pe frază muzicală**: tăietura importantă pe începutul unei măsuri (`music_fit`, beat-urile).
- **Finalul pe finalul piesei** (backtiming), nu fade la mijlocul frazei.
- **J-cut / L-cut**: sunetul scenei următoare începe înainte de imagine (J) sau cel al scenei vechi continuă
  peste imaginea nouă (L). Așa urechea duce ochiul și tăietura nu se simte.

## 8. Contrastul în sunet

Exact ca la culoare: dacă totul e la fel de tare, nimic nu e important. Contrastele pe care le controlezi:

| contrast | cum | exemplu în vedit |
|---|---|---|
| **dinamic**: liniște → lovitură | ~0,3-0,8 s de muzică scoasă înainte de payoff | `music_set` cu ducking + fără sfx înainte de reveal; apoi impact |
| **spectral**: subțire → plin | muzica filtrată (doar medii) care se deschide pe toată banda | scena pe tot ecranul cu `_music_lift` |
| **densitate**: rar → dens | sunete rare în setup, mai dese în payoff | `sfx_profile`, tempo chill vs hyper |
| **spațial**: departe → aproape | sunetul încet și cu reverb devine uscat și aproape | Randy Thom: același sunet auzit de departe, apoi la poartă |
| **diegetic ↔ non-diegetic** | sunetul real din cadru vs efectul pus | „păstrează sunetul real de frână” bate orice whoosh |

Randy Thom: când **înfometezi ochiul** (întuneric, cadru gol, ceva nevăzut), urechea și imaginația lucrează mai
mult. Un cadru liniștit cu un singur sunet clar e de multe ori mai puternic decât o grafică plus trei efecte.

## 9. Loudness: țintele

| unde | țintă | true peak |
|---|---|---|
| Reels / TikTok / Shorts / YouTube (vedit implicit) | −14 LUFS integrat | ≤ −1 dBTP (qa_check cere sub −0,5) |
| podcast / vorbire pe streaming (AES TD1008) | −18 LUFS vorbire, −16 muzică | ≤ −1 dBTP |
| Netflix (film, serial) | −27 LKFS ±2, măsurat pe dialog | ≤ −2 dBTP (limitator la −2,3) |

Netflix cere și un **LRA de dialog ≤ 10 LU**: vocea nu sare între șoaptă și strigăt. Pe un reel, ținta e și mai
strânsă: vocea uniformă (vedit normalizează pe clipuri; diferențe > 4 LUFS între surse se compensează cu
`clip_volume`). Vorbirea pare cu 2-3 dB mai tare decât muzica la aceeași valoare măsurată (AES TD1008).

## 10. Profilurile din vedit

| profil | când | ce face `sfx_auto` |
|---|---|---|
| implicit | reel obișnuit | whoosh pe tranziții, pop/impact pe grafice, swipe pe punch-in, whoosh-uri la ≥3,5 s |
| `tempo: chill` | Iman, documentar, premium | whoosh-uri la ≥4,5 s, pop/click cu −2 dB |
| `tempo: hyper` | energic, sport, hyper motion | whoosh-uri la ≥1,2 s, pop/click cu +1 dB |
| `sfx_profile: sparse` | `iman_*`, `film` | fără pop/click; thump pe ce se numără, un sunet la intrarea în scenă |

## 10b. Biblioteca (de unde vin sunetele)

- **Sonniss GDC** (2015-2026, ~7500 de fișiere de studio, ~1350 de biblioteci profesionale: Cinematic Sound Design,
  BluezoneCorp, Federico Soler, Rescopic, 344 Audio, CB Sound Design...): royalty-free, comercial, fără atribuire.
  Catalogul (doar numele) e în repo; sunetele se descarcă la cerere, unul câte unul. Calitatea 2 în `pick`: bat
  pachetele CC0.
- **CC0** (VideoEditingSFX, Kenney): rămân ca rezervă.
- Ce NU folosim: sunetele-meme (vine boom, bruh, „emotional damage”): sunt înregistrări cu drepturi, prinse de
  Content ID, și sună a template. Zapsplat gratuit (cere credit), Freesound CC-BY-NC (necomercial).
- Detalii, surse și ce am măsurat: `references/biblioteca.md`.

## 11. Verificarea

1. `mix_check(project)` după `sfx_auto` și după `music_set`. Raportează:
   - efectele care cad peste începutul unui cuvânt (mascare);
   - efectele fără energie peste 300 Hz (nu se aud pe telefon);
   - prea multe efecte suprapuse sau din aceeași familie (Murch);
   - densitatea față de tempo-ul look-ului;
   - nivelul muzicii față de recomandarea stilului.
2. Ascultă tot clipul **o dată fără imagine**: dacă vocea se înțelege și efectele nu obosesc, e bine.
3. Ascultă o dată **la volum mic**: ce dispare (efectele joase, vocea șoptită) n-o să existe pe telefon.
4. `qa_check`: loudness și true peak.

**Semnele unui sunet „ieftin”**: același whoosh la fiecare tăietură; pop pe fiecare cuvânt; bass_drop pe orice;
efecte peste consoanele vocii; muzica la același nivel tot clipul; nicio liniște; sunete care nu se potrivesc
cu greutatea mișcării (un riser lung pe un card mic).
