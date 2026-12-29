---
name: edit-theory
description: Teoria montajului aplicată în vedit, ca la un monteur de film. Acoperă de ce tai (emoție, poveste, ritm, înaintea continuității), unde cade o tăietură care nu se vede (pe mișcare, pe sunet, pe clipit), tăietura ascultată pe sunet (nu în mijlocul unui cuvânt, cu aer la capete), J-cut și L-cut prin B-roll, regula celor 30° / 20% pentru jump cut și punch-in, lungimea cadrelor (variată și legată de conținut, nu de metronom), cadrele-flash, tăietura dublă și finalul. Verificarea se face cu `cut_check`. Citește-l ÎNAINTE de cut_silences / cut_words / keep_words / clip_trim / auto_pacing / beat_montage, când alegi unde intră un B-roll, și când un montaj „sare”, „e sacadat”, „e plictisitor”, „e grăbit” sau „taie cuvintele”.
---

# Teoria montajului

O tăietură bună nu se vede. Omul rămâne în poveste și nu observă că s-a schimbat cadrul. Una proastă îl scoate
din ea: aude o silabă ruptă, vede un cap care sare 5 cm sau simte că ritmul bate ca un ceas.

Teoria pe larg e în `references/teorie.md`, măsurătorile în `references/masurat.md`, sursele în `references/surse.md`.

## 1. De ce tai: ordinea lui Murch

Walter Murch (*In the Blink of an Eye*) pune șase criterii, în ordinea asta: **emoția**, **povestea**, **ritmul**,
apoi privirea, planul 2D și spațiul 3D. Primele trei cântăresc mai mult decât ultimele trei la un loc. Dacă trebuie
să sacrifici ceva, sacrifici de jos în sus: o tăietură cu o mică greșeală de continuitate, dar care păstrează
emoția, e mai bună decât una „corectă” care o rupe.

În vedit asta înseamnă:
- nu tăia o pauză doar pentru că e pauză. Pauza de după o idee grea **este** ideea (`cut_silences` scoate tot ce e
  liniște; pune înapoi 0,3-0,5 s după frazele care trebuie să aterizeze);
- nu tăia o bâlbă dacă odată cu ea pleacă și zâmbetul sau privirea care o face umană;
- întreabă-te la fiecare tăietură: ce simte omul în cadrul ăsta și ce vreau să simtă în următorul?

## 2. Tăietura care nu se vede

Un sfert din tăieturile dintre două unghiuri ale aceleiași scene trec neobservate, iar când tăietura cade pe
începutul unei mișcări, o treime (Smith & Henderson, 2008). Fără sunet, efectul aproape dispare, iar mișcarea
contează mai ales **după** tăietură (Smith & Martin-Portugues, 2017). De aici regulile meseriei:

| unde tai | de ce merge | în vedit |
|---|---|---|
| **pe mișcare** (mâna pornește, capul se întoarce) | ochiul urmărește mișcarea, nu marginea cadrului | pune tăietura la 2-4 cadre după ce a pornit gestul; B-roll-ul începe cu mișcare, nu cu un cadru fix |
| **pe sunet** (un cuvânt accentuat, un impact, o bătaie) | sunetul continuu „lipește” cele două imagini | tăietura pe consoana tare sau pe downbeat (`beats_detect`); un `sfx_add` scurt pe tăieturile grele |
| **cu sunetul peste tăietură** (J / L) | urechea a trecut deja în scena nouă | §4 |
| **pe clipit** | omul clipește când a terminat un gând (Murch) | ieși din cadru la clipitul de la finalul frazei, nu înaintea lui |

## 3. Tăietura se ascultă

Timpii din transcript nu sunt de încredere la margini: Whisper lungește cuvintele peste pauze și pune finalul
consoanelor prea devreme. De aceea `cut_check` ascultă sunetul sursei la fiecare margine de clip.

- **Nu tăia în sunet.** Dacă vocea e tare cu 50 ms înainte și cu 50 ms după margine, ai tăiat un cuvânt.
- **Aer la capete.** Intră cu 0,08-0,15 s înaintea primului sunet și ieși la 0,1-0,2 s după ultimul. Două fraze
  lipite cu sub 60 ms de aer între ele sună ca un om care nu respiră.
- **Finalul.** Ultimul clip are nevoie de 0,2-0,4 s după ultimul sunet. Altfel pare tăiat cu foarfeca.
- **Liniștea de la margini.** Peste 0,6 s de liniște după o tăietură sau 0,9 s înaintea ei e aer mort, dacă
  nu e o reacție sau o pauză voită.
- **Un clip despărțit în două** (aceeași sursă, fără gol, pentru un punch-in) nu e tăietură de sunet: sunetul curge.

Padding-ul implicit de 0,1 s din `cut_words` / `cut_silences` există pentru asta. Nu-l scădea ca să „strângi”.

`keep_words` face asta singur: pune marginile fiecărui fragment în liniștea din jurul lui (ascultată pe sursă), cu
aer la capete, fără să intre în cuvântul vecin, iar ultimul fragment primește 0,3 s la final. Când omul vorbește
legat și nu există pauză în 0,3 s, rămâne pe timpii din transcript: acolo `cut_check` îți arată tăietura în sunet
și alegi tu alt cuvânt de capăt (sfârșit de propoziție) sau acoperi cu B-roll.

## 4. J-cut și L-cut

În vedit sunetul unui clip nu se poate muta separat de imaginea lui. Split edit-ul se face cu **B-roll**:
- **L-cut**: omul continuă să vorbească, imaginea trece pe B-roll. B-roll-ul începe în mijlocul frazei, pe
  cuvântul despre care e imaginea.
- **J-cut**: B-roll-ul acoperă tăietura și sfârșitul lui lasă să se vadă omul abia după ce a început fraza nouă.
- **Acoperă tăieturile de sunet.** O tăietură între două fraze, ascunsă sub un B-roll care începe cu cel puțin
  0,3 s înainte și se termină cu cel puțin 0,3 s după ea, nu se mai vede deloc. `cut_check` raportează câte
  tăieturi sunt acoperite.
- **Nu pune marginea B-roll-ului la 2-5 cadre de o tăietură.** Ies două tăieturi una după alta și ochiul vede un
  flash. Ori exact pe tăietură, ori la peste 0,3 s de ea. `broll_add` mută singur pe tăietură marginea care cade
  la sub 0,2 s de ea.

Cât să preceadă sunetul imaginea: nu există o cifră de meserie verificată. Ghidurile dau 3-12 cadre; pornește
de la 6-8 și ascultă.

## 5. Jump cut și punch-in: totul sau nimic

Regula celor 30° (Murch; Hurbis-Cherrier, *Voice & Vision*): între două cadre ale aceluiași subiect, camera se
mută cu cel puțin 30° sau cadrul se schimbă clar ca mărime. Altfel tăietura „se vede”.

Într-un clip vorbit dintr-un singur unghi ai trei variante curate:
1. **același cadru** (jump cut asumat, stil vlog): merge dacă e peste tot la fel;
2. **punch-in de cel puțin 20%** (`reframe` cu zoom 1,2-1,3): se citește ca alt plan;
3. **B-roll peste tăietură**.

Ce nu merge: un cadru mărit cu 3-15% față de vecinul lui. Nu e nici același, nici altul; pare o greșeală
(`cut_check` îl dă ca „săritură pe jumătate”). Și punch-in-urile care alternează la fiecare frază obosesc:
un punch-in e un accent, deci cade pe ideea care îl merită, nu pe ritm.

## 6. Lungimea cadrelor

- **Variată, nu de metronom.** În filmele de după 1980, lungimile cadrelor vecine sunt corelate: vin în valuri,
  câteva scurte, apoi unul lung (Cutting, DeLong & Nothelfer, 2010, 150 de filme). La 31 de reels măsurate,
  variația lungimii (abaterea / media) are mediana 0,57. Cinci cadre la fel de lungi la rând se simt ca un ceas.
- **Lungimea urmează conținutul.** Ideea grea respiră, enumerarea se strânge. Un cadru cu mult de citit sau de
  văzut (plan larg, text, produs) are nevoie de mai mult timp decât un prim-plan.
- **Nu există „tăietura la 2 secunde”.** Pe 60 de reels din feed, numărul de tăieturi nu urmează like-urile, iar
  reelurile vorbite cu cele mai multe like-uri au cadre lungi (mediana 12 s). O treime n-au nicio tăietură în
  primele 21 s. Taie când se schimbă ideea, nu când trece timpul.
- **Sub 5 cadre nu se citește.** Un cadru de 2-4 cadre între două tăieturi clipește. Excepția: montajul pe beat,
  unde e voit (skill `beat-montage`).
- **Pe beat**: tipare 1-1-2 sau 2-1-1, nu 1-1-1-1.

## 7. Ordinea de lucru

1. tăieturile mari (ce rămâne din material), pe idei, nu pe secunde: `keep_words` / `cut_words`;
2. `cut_silences` și `clean_speech`, apoi pune înapoi pauzele care contau;
3. `cut_check` → repară tot ce e P1;
4. punch-in-uri și B-roll pe tăieturile rămase la vedere;
5. `cut_check` din nou înainte de render (B-roll-ul poate face tăieturi duble).

## 8. Verificarea

`cut_check(project)` raportează, fără randare:
- P1: clip care începe / se termină în mijlocul unui sunet (cu cuvântul de lângă), finalul tăiat, cadre-flash;
- P2: liniște la margini, vorbire lipită, săritură pe jumătate, tăietură dublă cu B-roll-ul, ritm de metronom;
- cifrele: cadrul median, primul cadru, variația lungimii, câte tăieturi sunt sub B-roll.

Când vocea e prea aproape de zgomotul de fond (filmare afară, vânt), sunetul nu se poate asculta și raportul o
spune. Atunci verifici cu urechea, pe `render(preview=true)`.

**Semnele unui montaj „ieftin”**: silabe rupte; fraze lipite fără respirație; punch-in la fiecare propoziție;
toate cadrele de aceeași lungime; B-roll care intră și iese pe lângă tăieturi; finalul tăiat pe ultimul cuvânt;
pauzele scoase toate, inclusiv cele care făceau fraza să conteze.
