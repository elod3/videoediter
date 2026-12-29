---
name: color-theory
description: Teoria culorii și a contrastului aplicată în vedit, ca la un colorist și un director de imagine. Acoperă valoarea (luminozitatea) ca prim contrast, cele 7 contraste ale lui Itten în video, lumina la filmare (key/fill, key/fundal), ordinea de grading (conversia din log → expunere → contrast → balans → look), tonul pielii pe vectorscop și secundara de piele, look-ul de peliculă (curba de print, halation), separarea culorilor, paleta în motion graphics (60/30/10, un accent), color script-ul pe tot clipul și contrastul în thumbnailuri (măsurat pe 132 de thumbnailuri de la 11 canale mari + studiile vidIQ și Hitfactor). Verificarea se face cu `color_check`. Citește-l ÎNAINTE de color_input / color_auto / color_grade / color_match, de alegerea unui look sau a culorilor de motion, de orice thumbnail, și când un cadru „arată plat / ieftin / spălat / prea saturat” sau pielea arată „bolnavă / portocalie”.
---

# Teoria culorii și a contrastului

Contrastul e diferența care îi spune ochiului unde să se uite. Fără el, totul are aceeași importanță, deci
nimic nu e important. Culoarea nu înseamnă „frumos”. Ea face trei lucruri: arată ce contează (ierarhie), spune
ce să simți (ton) și leagă clipul într-un tot (unitate).

Teoria pe larg e în `references/teorie.md`, datele despre thumbnailuri în `references/thumbnails-masurat.md`,
sursele în `references/surse.md`.

## 1. Întâi valoarea, apoi culoarea

Ochiul citește întâi **luminozitatea** (valoarea), abia apoi nuanța. Un cadru care nu funcționează alb-negru nu
e salvat de culoare. Testul: desaturează cadrul (sau mijește ochii). Trebuie să rămână clar:
- unde e subiectul (cel mai luminos sau cel mai întunecat loc, nu „undeva la mijloc”);
- textul: diferența de luminozitate față de fundal, nu de culoare. W3C cere **4,5:1** pentru text normal și
  **3:1** pentru text mare. Roșu pe verde de aceeași luminozitate e ilizibil pentru un daltonist și obositor
  pentru restul.

## 2. Cele 7 contraste (Itten, Bauhaus), în video

| contrastul | ce e | cum îl folosești | unealta în vedit |
|---|---|---|---|
| **clar-obscur** | lumină vs umbră | subiectul luminat, fundalul cu 1-2 trepte mai jos | `color_grade(contrast=)`, `background(mode="dim")` |
| **cald-rece** | portocaliu/roșu vs albastru/verde | pielea caldă pe fundal rece: cel mai folosit contrast din film | `color_grade(teal_orange=)`, `temperature` |
| **complementar** | culori opuse pe cerc | doi poli care se întăresc (portocaliu-albastru, roșu-verde) | accentul look-ului vs fundalul |
| **de saturație** | viu vs stins | un singur lucru viu într-o lume stinsă = importanța lui | `saturation`, accentul doar pe cuvântul-cheie |
| **de cantitate** | suprafața | o pată mică de culoare vie cântărește cât o suprafață mare stinsă | 60/30/10, §6 |
| **simultan** | o culoare arată altfel după vecinii ei | griul pare albastru lângă portocaliu; pielea pare roșie lângă un perete verde | verifici culoarea pe cadrul real, nu pe paletă |
| **de nuanță** | culori pure alăturate | energie, copilărie, haos (MrBeast) | look-urile hyper |

## 3. La filmare: lumina face contrastul

Gradingul doar întărește ce s-a filmat. Raportul de lumină (key/fill) se măsoară în trepte: fiecare treaptă
dublează lumina.

| key:fill | trepte | arată | pentru |
|---|---|---|---|
| 1:1 - 2:1 | 0-1 | plat, luminos, „high key” | corporate, clinici, tutoriale, comedie |
| 4:1 | 2 | volum, serios | interviu, coaching, premium (Iman) |
| 8:1 și peste | 3+ | dramatic, „low key”, noir | povești, momente grele, Veritasium |

**Key / fundal**: în filmul de ficțiune, fundalul stă de obicei cu 1-2 trepte sub fața luminată (Wandering DP).
Pentru un client care filmează singur, asta înseamnă: fereastra lateral (nu în spate), camera cu spatele la un
perete mai întunecat decât fața, lumina din cameră stinsă dacă e galbenă și fereastra albastră.

## 4. Gradingul: ordinea contează

Cum lucrează un colorist (Cullen Kelly, Netflix/HBO):
1. **Normalizarea**: toate camerele aduse în același spațiu, cu expunerea egalizată → `color_auto`
   (strength 0,5-0,8). Fără ea, restul pașilor se bat cap în cap.
2. **Expunerea și contrastul** (raportul dintre umbre și lumini) → `color_grade(exposure, contrast)`.
3. **Balansul**, cu două priorități: pielea arată bine și culorile se separă. Nu „griul perfect neutru”.
4. **Look-ul**: căldură în lumini, răceală în umbre (separare pe axa cald-rece) → `teal_orange`, sau
   `color_match` cu o referință.
5. **Secundarele**: doar ce mai trebuie (o culoare care deranjează).

**Pielea.** Indiferent de etnie, pielea sănătoasă stă într-o bandă îngustă de nuanțe, pe „linia pielii” de pe
vectorscop. Spre roșu și prea saturată pare congestionată sau beată. Spre galben și stinsă pare bolnavă.
Excepția: o lumină colorată voită (neon), unde pielea preia culoarea luminii; nu o „corectezi” înapoi.

**Separarea culorilor.** Un cadru în care toate culorile sunt „ceva între galben și roșu” e plat. Regula lui
Kelly: masa de culoare de pe vectorscop să ocupe **cel puțin două cadrane** (de obicei cald + rece).
`color_check` îți spune câte cadrane ocupă.

**Nu supra-satura.** Cu cât saturezi mai mult, cu atât orice dezechilibru de balans se vede mai tare. Mai bine
separare (cald vs rece) decât saturație peste tot.

### Materialul log: întâi conversia

O filmare plată, gri, fără contrast (Sony S-Log3, Panasonic V-Log, iPhone în Apple Log) nu e „spălată”: e codată
logaritmic ca să păstreze luminile și umbrele. Nu o repari cu contrast și saturație. Pasul zero, înaintea
normalizării: `color_input(asset, profile="slog3" | "slog3_sgamut3" | "vlog" | "applelog")`, sau
`color_input(asset, lut="cale.cube")` cu LUT-ul de conversie al producătorului. Întreabă clientul în ce profil a
filmat; două profile greșite arată amândouă „aproape bine”. Conversia încorporată e neutră (gri mediu rămâne gri
mediu, luminile se rotunjesc), nu look-ul producătorului (s709, V709). HDR-ul de telefon (HLG, Dolby Vision) se
convertește singur, fără `color_input`.

### Secundara de piele

Când doar pielea e greșită (restul cadrului arată bine), nu muta tot cadrul cu `tint`: mută doar nuanțele de piele.
`color_check` îți dă cifra: `color_grade(skin_hue=-6)` rotește pielea cu 6° spre roșu, `skin_hue=+6` spre galben;
`skin_sat=0.85` o stinge când e portocalie. Mișcări mici: peste ±10° pielea începe să arate vopsită. Fereastra e
pe nuanță, nu pe formă, deci lemnul, cărămida, nisipul și un perete bej se mișcă odată cu pielea: verifică
`timeline_frame` după.

### Look-ul de peliculă

Ce face un print de film, pe componente (Kelly, „Digital Print Stock Design”): o curbă de contrast cu **talpă**
(umbrele se strâng lin, negrul nu e chiar negru) și **umăr** (luminile se rotunjesc, albul rămâne sub albul
ecranului), culorile saturate ies mai **dense** (mai închise, nu mai aprinse), iar luminile își pierd culoarea.
- `color_grade(preset="film")` sau `film=0.5..1` peste gradingul tău (`film_cald` pentru piele și interior);
- **halation**: lumina puternică trece prin emulsie, se întoarce din suportul peliculei și expune din spate
  stratul de roșu. Rezultatul e un halou roșu-portocaliu în jurul luminilor, vizibil pe partea întunecată a
  marginii. Nodul `halation` (`clip_nodes`: in → halation → out; `threshold`, `size`, `intensity`, `warmth`). Se
  vede pe ferestre, becuri, reflexii, contururi în contralumină. Pe un cadru fără lumini tari nu face nimic, și
  așa trebuie;
- granulația: overlay-ul real `grain` (`overlay_add`), nu zgomotul sintetic.
Look-ul de film vine **după** normalizare și balans, niciodată în locul lor. Și e un look pe tot clipul, nu pe un
cadru.

## 5. Ochiul minte

Adaptarea cromatică: după 30 de secunde pe un cadru cald, ochiul îl vede neutru. De aceea coloriștii lucrează
pe gri neutru (18%) și verifică pe scopuri. În vedit, „scopul” e `color_check`: nuanța pielii față de linia
pielii, cadranele, cât e ars sau strivit.

## 6. Paleta în motion graphics

- **60/30/10**: 60% culoarea dominantă (fundalul, de obicei închisă sau neutră), 30% secundara (textul, cardurile),
  10% accentul. Accentul e **informație**: cuvântul-cheie, cifra, linia. Dacă accentul e peste tot, nu mai
  e accent (contrastul de cantitate).
- **O lume de o singură culoare** (Iman 2024): tot clipul într-o nuanță dominantă (roșu sau albastru), plus un
  singur obiect cald. Unitatea vine din constrângere.
- **Culoarea vine din material**: din setul filmat (lumina din spate, tricoul, produsul) sau din brand. Nu
  dintr-o paletă „virală” lipită peste un cadru care nu are nimic din ea.
- **Textul**: alb pe zone întunecate, închis pe zone luminoase (`autoInk`), iar pe fundal amestecat o umbră moale
  sau un panou. Diferența de luminozitate, nu de culoare.

## 7. Color script: culoarea pe tot clipul

Pixar desenează pentru fiecare film un „color script”: o bandă de culori, scenă cu scenă, care arată arcul
emoțional înainte să existe vreun cadru. Lou Romano: „ca o partitură”. Pentru un reel de 30-60 s:
- **setup**: paleta de bază;
- **problema / tensiunea**: mai rece, mai întunecat sau mai desaturat;
- **payoff**: accentul apare plin, lumina se deschide.
O schimbare de paletă **marchează o schimbare în poveste**. Schimbarea fără motiv e zgomot.

## 8. Thumbnailuri: ce contează de fapt

Datele (detalii în `references/thumbnails-masurat.md`):
- **Contrastul general și „colorfulness” nu aduc vizualizări.** Hitfactor a comparat thumbnailurile aceluiași
  canal între ele, pe 1,53 milioane de clipuri: +1,9% vizualizări la +1 deviație standard de contrast și un
  efect nesemnificativ pentru colorfulness. „Make it pop” nu e o pârghie.
- **Fața crește cu performanța**, contrastul nu (vidIQ, 500 de clipuri breakout): fața apare la 69% din toate,
  75% din top 100 și 80% din top 50. Contrastul mare rămâne în jur de 50%.
- **Ce fac canalele mari** (măsurătoarea noastră, 132 de thumbnailuri, 11 canale):
  - **separă subiectul de fundal**: 94% din cele cu o persoană folosesc cel puțin un mijloc: luminozitate
    diferită (76%), subiectul mai clar decât fundalul (57%) sau mai saturat (47%); 62% folosesc două;
  - fața ocupă **~28%** din cadru (jumătate dintre ele între 21% și 36%);
  - perechea dominantă e **pielea caldă pe albastru / cyan**;
  - subiectul stă la mijloc (50%) sau pe o treime;
  - contrastul general variază enorm între canale: Veritasium are luminozitatea medie 18, Matt D'Avella 64,
    Dan Koe colorfulness 21, MrBeast 77. Fiecare are **un sistem** pe care îl repetă: Veritasium e întunecat,
    cu un accent și serif alb; Dan Koe e alb-negru, cu cuvântul pe fundal alb; MKBHD are fundal albastru și
    un accent roșu; Colin & Samir, negru cu galben.
- Concluzia: **contrastul local** (subiect vs fundal, text vs fundal) contează, cel global nu. Thumbnailul
  trebuie să iasă în evidență **față de feed** (contrastul simultan la scară mare). Un thumbnail calm și luminos
  (Matt D'Avella) iese în evidență într-un feed țipător la fel de bine ca unul saturat.
- vidIQ recomandă să eviți roșul, albul și negrul YouTube ca dominantă: thumbnailul se pierde în interfață.

## 9. Psihologia culorilor: cu grijă

Asocierile (roșu = urgență, albastru = încredere) sunt **culturale și de context**, nu legi. Nu promite unui
client „+X% conversii cu roșu”. Ce e sigur: contrastul de valoare pentru lizibilitate, pielea pe linia ei și un
singur accent pentru ierarhie.

## 10. Verificarea

1. `color_check(project, at=<secunda>)` pe 2-3 cadre (fața, o grafică, un B-roll), sau
   `color_check(project, path=<thumbnail.png>)`. Raportează:
   - nuanța pielii față de linia pielii (grade) și saturația ei;
   - câte cadrane ocupă culoarea (separarea);
   - cât e ars (alb pur) sau strivit (negru pur);
   - separarea subiectului de fundal (luminozitate, claritate, saturație);
   - luminozitatea medie.
2. Testul alb-negru: desaturează cadrul (`frames_look` pe un render `alb_negru`). Se vede subiectul?
3. Thumbnailul la 360 px lățime, lângă alte thumbnailuri din nișă: iese în evidență?

**Semnele unei culori „ieftine”**: material log „reparat” cu contrast și saturație în loc de conversie; totul saturat egal; teal-orange împins până pielea devine portocalie;
negrul ridicat și cețos fără motiv; trei accente în același cadru; paleta de motion care nu are nimic din
cadrul filmat; text colorat fără contrast de luminozitate; fiecare scenă cu alt look.
