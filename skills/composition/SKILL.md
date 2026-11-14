---
name: composition
description: Încadrarea și compoziția cadrului, ca la un operator de imagine, aplicate la reframe și la crop în vedit. Acoperă linia ochilor (o treime de sus pe orizontal, 40-50% pe vertical, unde jos stau subtitrările și interfața), aerul de deasupra capului pe mărimi de plan, spațiul de privire, mărimea feței pe telefon, mărimile de plan și când le schimbi, potrivirea încadrării între cadrele care se taie unul în altul, axa de 180° la două camere, fundalul și locul lăsat graficii. Verificarea se face cu `frame_check`. Citește-l ÎNAINTE de reframe / auto_reframe / zoom_animate / clip_keyframes / split_screen / background, când treci un 16:9 pe 9:16, când alegi cadrul unui thumbnail și când un cadru „arată ciudat”, „are prea mult tavan”, „omul e mic”, „e tăiat capul” sau „nu e loc de text”.
---

# Încadrare și compoziție

Încadrarea hotărăște la ce se uită omul înainte să audă un cuvânt. Într-un clip vorbit, ochii vorbitorului sunt
primul lucru căutat. Restul cadrului ori îi ajută, ori concurează cu ei.

Teoria e în `references/teorie.md`, măsurătorile în `references/masurat.md`, sursele în `references/surse.md`.

## 1. Linia ochilor

| format | ochii stau la | de ce |
|---|---|---|
| 16:9, 4:5, 1:1 | **~33% de sus** (între 28% și 40%) | regula treimilor: ochii pe linia de sus, la orice mărime de plan |
| 9:16 vorbit | **40-50% de sus** | treimea de jos e a subtitrărilor și a interfeței, deci fața urcă spre mijloc; la 23 de reels vorbite, mediana e 47% |
| 9:16, prim-plan strâns | 33-42% | fața umple cadrul; subtitrarea vine pe piept |

Când faci zoom, ochii rămân pe aceeași linie: mărești și **cobori centrul** (`reframe` cu `cy` mai mare), nu doar
`zoom`. Un punch-in care lasă ochii să urce spre margine arată ca o cameră scăpată.

`frame_check` dă P2 când ochii ies din 28-60% pe vertical (24-45% pe orizontal) și P1 când fața cade spre
subtitrări.

## 2. Aerul de deasupra capului

- Cu cât planul e mai strâns, cu atât mai puțin aer (Millerson). La plan mediu: 5-10% din înălțime deasupra
  creștetului. La prim-plan: aproape deloc. La prim-plan strâns creștetul poate ieși din cadru, dar ochii rămân
  pe linia lor.
- **Prea mult aer** (nasul în centrul cadrului) e greșeala clasică a filmării cu telefonul pe trepied. Se repară
  la `reframe`, mereu.
- **Creștetul tăiat la plan mediu** arată ca o încadrare ratată. Ori lași aer, ori strângi până la prim-plan.
- Nu tăia cadrul prin **încheieturi** (gât, coate, talie, genunchi): taie între ele (piept, mijlocul brațului).

## 3. Spațiul de privire și de mișcare

Omul care privește sau merge spre o parte are **mai mult loc în față** decât în spate. Lipit de marginea spre care
se uită, cadrul pare închis. La interviu filmat din lateral: omul pe treimea opusă direcției în care privește.
Vorbitul direct la cameră stă pe centru (17 din 23 de reels vorbite au fața în centru).

La 16:9 → 9:16: dacă omul privește spre stânga, crop-ul îl ține în dreapta lățimii rămase (`reframe` cu `cx`).
`auto_reframe` centrează fața; corectează de mână când omul stă din profil.

## 4. Mărimea feței pe telefon

- Pe vertical vorbit: fața de **20-25% din înălțime**; sub 12% nu se mai vede expresia. Reelurile vorbite cu
  peste 5.000 de like-uri: 25%; cele sub: 11%.
- Două persoane în plan larg, tot clipul = două fețe de 6-9%. Alternează: `auto_reframe(face_size=0.2)` pe cine
  vorbește, plan larg doar când contează ce fac amândoi.
- Pe thumbnail: fața ~28% din cadru (skill `color-theory` §8).

## 5. Mărimile de plan și schimbarea lor

| plan | ce se vede | spune |
|---|---|---|
| larg | omul întreg și locul | unde suntem, ce face |
| mediu | de la talie în sus | conversație, gesturi |
| prim-plan | fața și umerii | ce simte, ce e important |
| prim-plan strâns | ochii, gura, un detaliu | accentul: o dată, de două ori pe clip |

- Schimbarea de plan e un **accent**. Strângi pe ideea grea, lărgești când începe o idee nouă.
- Între două cadre din aceeași sursă: **cel puțin 20%** diferență de mărime, sau deloc (skill `edit-theory` §5).
- Împinsul lent (`zoom_animate` 1,0 → 1,06-1,12 pe 4-8 s) crește tensiunea fără tăietură. Peste 1,15 pe un clip
  scurt se simte ca o greșeală.
- Ordinea clasică a unei secvențe: larg (unde) → mediu (cine) → prim-plan (ce simte). Într-un reel se
  inversează des: prim-plan în hook, larg abia după.

## 6. Cadrele care se taie unul în altul

- **Linia ochilor la aceeași înălțime** de o parte și de alta a tăieturii. Dacă sare cu peste ~8% din înălțime,
  ochiul spectatorului trebuie să caute fața din nou (privirea e al patrulea criteriu al lui Murch). La
  multicam: potrivește `cy` între unghiuri.
- **Aerul de deasupra capului la fel** între camerele aceleiași conversații.
- **Axa de 180°**: două camere stau de aceeași parte a liniei dintre vorbitori. Altfel oamenii par că se uită în
  aceeași direcție, nu unul la altul. La `multicam_angle`, nu folosi unghiul de peste axă decât ca plan larg.
- La `split_screen`: fețele la aceeași mărime și ochii pe aceeași linie în cele două jumătăți.

## 7. Fundalul și locul graficii

- Nimic care „iese din cap”: stâlp, ramă, lampă, linie de orizont prin gât. Se repară cu `cx` mutat puțin sau
  cu `background(mode="blur")`.
- Subiectul se desparte de fundal prin lumină, claritate sau saturație (`color_check` o măsoară).
- **Lasă loc textului înainte să-l pui.** Dacă urmează un cuvânt uriaș în spatele omului, omul stă mai jos și
  mai mic (`background` cu persoana mutată). Dacă urmează un bloc lateral, omul stă pe treime, nu pe centru.
- Orizontul drept. Un cadru înclinat 1-2° pare neglijent (`clip_keyframes` cu `rotate`); înclinat 10°+ e o alegere.

## 8. Verificarea

`frame_check(project, at=<secunda>)` raportează pe cadrul montajului:
- unde sunt ochii și cât e fața din înălțime;
- prea mult aer deasupra, creștetul tăiat la plan mediu, fața sub interfața aplicației;
- omul lipit de marginea spre care privește (pe orizontal);
- fața acoperită de text sau grafică.

Rulează-l după `auto_reframe`, pe câte un cadru din fiecare unghi. La filmarea brută, `footage_check` spune ce
să schimbe clientul data viitoare (skill `shoot-guide`).

**Semnele unei încadrări „ieftine”**: nasul în centrul cadrului și jumătate de ecran de tavan; fața de 8% într-un
vertical; punch-in care urcă ochii spre margine; capul tăiat la plan mediu; ochii care sar în sus și în jos la
fiecare tăietură; subtitrarea pe bărbie; un stâlp care iese din cap.
