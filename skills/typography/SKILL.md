---
name: typography
description: Tipografia pe video, ca la un designer de titluri. Acoperă mărimea minimă care se citește pe telefon (din știința cititului, nu din gust), ierarhia în trei registre (uriaș, frază, etichetă), perechile de fonturi din pachetele de stil vedit și regula „un font cu rol, nu trei de decor”, majuscule și spațiere, lungimea rândului și ruperea lui, cât stă un text pe ecran ca să fie citit, contrastul textului cu imaginea de sub el și zonele acoperite de interfața aplicațiilor (Reels, TikTok, Shorts, reclame). Verificarea se face cu `frame_check`. Citește-l ÎNAINTE de captions_add / captions_look / text_add / text_overlay / motion_add cu text / thumbnail, când alegi un stil de motion pentru un client și când textul „nu se citește”, „e mic”, „e înghesuit”, „arată ieftin” sau „intră sub butoane”.
---

# Tipografie pe video

Textul de pe un video se citește în mișcare, pe un ecran de 15 cm, de cineva care n-a decis încă să rămână.
Are de trecut trei praguri: **se vede** (mărime, contrast), **se citește la timp** (câte cuvinte, cât stă) și
**spune ce contează** (ierarhie).

Teoria e în `references/teorie.md`, măsurătorile în `references/masurat.md`, sursele în `references/surse.md`.

## 1. Mărimea: de la ochi, nu de la gust

Citirea fluentă merge când înălțimea literei mici (x-înălțimea) e între 0,2° și 2° din câmpul vizual. Sub 0,2°
viteza de citire cade brusc (Legge & Bigelow, 2011). Un telefon ținut la 30 cm arată un clip vertical pe ~25°,
deci 0,2° înseamnă ~0,8% din înălțimea cadrului pentru litera mică și ~1,5% pentru rândul întreg.

| rolul textului | înălțimea rândului, din înălțimea cadrului | la 1080×1920 |
|---|---|---|
| nu se citește | sub 1,5% | sub ~29 px |
| etichetă (sursă, nume, dată) | 2-2,5% | 38-48 px |
| subtitrare, frază | 3-4,5% | 58-86 px |
| cuvânt-lovitură | 6-14% | 115-270 px |
| cuvânt uriaș în spatele omului | 15-30% | |

Reperul din feed: la 58 de reels cu text, rândul are mediana 2,9% din înălțime; sfertul de jos e 2,5%. La cele
cu peste 5.000 de like-uri mediana e 3,3%.

Pe 16:9 văzut pe telefon ținut orizontal sau pe laptop, aceleași procente rămân bune; pe televizor poți coborî.

## 2. Ierarhia: trei registre, nu cinci mărimi

Un cadru are cel mult trei niveluri de text și un singur lucru mare:
1. **uriaș**: un cuvânt sau o cifră (font condensat sau display: League Gothic, Anton, Bebas Neue);
2. **frază**: 2-6 cuvinte (fontul de corp al stilului: Montserrat, Inter Tight);
3. **etichetă**: mică, rară, de obicei majuscule spațiate sau un script (Caveat, Kaushan Script).

Între niveluri sare **clar**: raport de mărime de cel puțin 1,5×, de preferat 2-3×. Două texte aproape la fel de
mari se bat între ele. Contrastul se face cu o singură pârghie tare (mărime sau greutate sau font), nu cu toate
trei slabe.

## 3. Fonturile: unul cu rol

- Un clip are **un font de corp** și cel mult **un font de accent**. Pachetele de stil din vedit sunt deja perechi
  făcute: `font_display` / `font_body` / `font_accent` (+ `font_huge`, `font_script`). Alege un pachet
  (`motion_style`) și rămâi în el; nu amesteca blocuri din două stiluri.
- Perechea merge când fonturile **diferă mult**: sans geometric cu serif italic (Montserrat + Cormorant
  Garamond, `iman_*`), grotesc condensat cu serif (Barlow Condensed + Playfair, `iman_paper`), serif moale cu
  script (Fraunces + Caveat, `cadou`). Două sans-uri asemănătoare arată ca o greșeală.
- **Subtitrările** rămân în fontul de corp sau într-un sans lat și greu (Archivo Black la stilurile clasice).
  Scriptul și seriful italic nu sunt pentru subtitrări: la 3% din cadru, în mișcare, nu se citesc.
- Fontul clientului are prioritate (`brand_kit`, `brand_captions`), dacă trece testul mărimii la greutatea lui.
- Diacriticele: verifică „ș ț ă î â” în fontul ales înainte de primul render. Un „ț” căzut în alt font se vede.

## 4. Majuscule, spațiere, rând

- **Majuscule** doar pe 1-4 cuvinte. O frază întreagă cu majuscule se citește mai greu: toate literele au
  aceeași înălțime și cuvântul își pierde forma.
- Majusculele mici (etichete) vor **spațiere între litere** de +5…+12%. Titlurile uriașe, din contră: -1…-3%.
- **Rândul**: pe vertical, cel mult ~18-22 de caractere pe rând la mărime de frază, cel mult 3 rânduri. La
  subtitrările de fișier (SRT) regulile sunt ale Netflix: 42 de caractere, 2 rânduri (`captions_export`).
- **Ruperea**: după sens, nu după lățime. Nu despărți articolul de substantiv, numele de prenume, cifra de
  unitate („25.000 €” stă pe un rând). Rândul de jos mai lung decât cel de sus.
- **Aliniere**: centrat pentru 1-3 rânduri scurte; la stânga pentru liste și tot ce are peste 3 rânduri.
- **Fără text întins** pe lățime (`scaleX`) și fără contur gros alb-negru pe un font subțire.

## 5. Timpul: cât stă textul

- Viteza de citire a subtitrărilor: cel mult **17-20 de caractere pe secundă** (Netflix); 160-180 de cuvinte pe
  minut la BBC. Un text care nu e rostit are nevoie de mai mult: omul îl citește singur.
- Reperul practic: **0,3 s pe cuvânt + 0,5 s**, minimum 0,8 s. Un cuvânt-lovitură: ~1 s. O frază de 5 cuvinte:
  2 s.
- La editorii lui Iman (69 de texte măsurate), textul stă pe ecran 3,5 s în mediană și apare la ~1 s după
  primul cuvânt rostit din el.
- Textul apare **odată cu** cuvântul rostit sau cu 2-3 cadre înainte, niciodată după ce s-a terminat de spus.
- `captions_check` prinde flash-urile (sub 0,2 s) și zidurile de text (peste 84 de caractere, peste 30 car/s).

## 6. Contrastul cu imaginea

Textul se desparte de fundal prin **luminozitate**, nu prin culoare (skill `color-theory` §1). WCAG cere 3:1
pentru text mare și 4,5:1 pentru text mic, calculat pe luminanță.
- Pe imagine amestecată: umbră moale lată (nu contur dur), un panou semitransparent sau fundalul întunecat
  local (`background mode="dim"`).
- Blocurile de motion aleg singure cerneala după lumina de sub ele (`autoInk`); la `text_overlay` și `text_add`
  alegi tu: alb pe zone închise, aproape negru pe zone deschise.
- Culoarea de accent pe **un** cuvânt din frază. Galben și verde-lime țin pe închis; pe cer sau perete alb pier.

## 7. Zonele sigure

Aplicațiile pun interfață peste clip. Pe vertical (1080×1920):

| | sus | jos | dreapta |
|---|---|---|---|
| organic (Reels, TikTok, Shorts) | ~8% (150 px) | ~20% (380 px): nume, descriere, sunet | coloana de butoane, ~14% lățime pe jumătatea de jos |
| reclame Meta (Reels) | 14% (270 px) | 35% (670 px) | 6% pe fiecare parte |

Cifrele pentru organic sunt din ghiduri secundare care se contrazic între ele cu ±50 px; pagina oficială Meta
n-am putut-o citi. De aceea: **tot ce trebuie citit stă între 10% și 78% din înălțime** și subtitrările la ~70%.
TikTok are jos mai mult text (descrierea pe mai multe rânduri): acolo urcă subtitrările la 62-66%.
Pe coperta din grilă (profilul Instagram) se vede doar pătratul sau 3:4 din centru: titlul copertei stă în centru.

## 8. Verificarea

`frame_check(project, at=<secunda>)` randează cadrul cu și fără stratul de text și raportează:
- rânduri sub 1,5% din înălțime (P1) și sub 2,2% (P2);
- contrastul fiecărui rând cu ce e sub el;
- text sub bara de sus, sub descriere sau sub coloana de butoane; `platform="ads"` pentru marginile de reclamă;
- text peste fața omului.

Rulează-l pe trei cadre: hook-ul, un cadru cu grafică și unul doar cu subtitrări. Apoi uită-te la
`timeline_frame` micșorat la lățimea unui telefon: dacă nu citești rândul dintr-o privire, nu-l citește nimeni.

**Semnele unei tipografii „ieftine”**: trei fonturi în același clip; totul cu majuscule; text mic, cuminte, în
colț; contur negru gros; script la subtitrări; două texte de aceeași mărime care se bat; rânduri rupte la
întâmplare („de” singur la capăt de rând); text sub butoanele aplicației; emoji în loc de ierarhie.
