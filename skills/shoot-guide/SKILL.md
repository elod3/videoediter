---
name: shoot-guide
description: Cum filmează clientul ca montajul să iasă bine, ca un director de imagine care îi lasă instrucțiuni pe o pagină. Acoperă sunetul (lavalieră, cameră cu ecou), lumina (fereastra în față, nu în spate), expunerea blocată pe față, rezoluția și fps-ul, HDR-ul de pe iPhone, încadrarea și fundalul. Folosește-l când primești PRIMA filmare de la un client (`footage_check` pe fiecare clip), când filmarea e slabă („se aude cu ecou”, „e întunecat”, „fața e arsă”) și când clientul întreabă „cum să filmez?”. Rezultatul e o pagină scurtă pentru client, cu ce să schimbe.
---

# Ghid de filmare pentru client

Montajul nu repară orice. Sunetul cu ecou, fața arsă sau fereastra în spate se pot doar atenua, nu face ca
lumea. Cel mai ieftin upgrade al unui client e o pagină de instrucțiuni și un microfon de 100 de lei.

## 1. Verifică filmarea primită

`footage_check(project, asset)` pe fiecare clip nou. Se uită la rezoluție, fps și HDR, la sunet (clipping,
zgomot și ecou, cât de tare e vocea), la lumina pe față (arsă, prea întunecată, fundalul mai luminos decât
fața) și la încadrare (capul tăiat, fața prea jos sau prea mică).

Pentru fiecare problemă, raportul spune și ce îi transmiți clientului. Ce poți repara în montaj:

| problema | în montaj | limita |
|---|---|---|
| zgomot, ecou | `audio_clean` (calibrat pe zgomotul măsurat) | ecoul mare rămâne; vocea poate suna „metalic” |
| sunet distorsionat (clipping) | aproape nimic | P0: cere refilmare dacă se poate |
| fața întunecată / fundal ars | `color_grade` (expunere), `background(mode="dim")` | zgomot în umbre; fereastra arsă rămâne albă |
| fața arsă | nimic: detaliul a dispărut | cere refilmare pentru clipurile importante |
| HDR (iPhone) | conversia la SDR se face singură | pielea poate ieși ștearsă: verifică cu `color_check` |
| cadru orizontal pentru reel | `reframe` | rezoluția scade la ~1/3 din lățime |

## 2. Pagina pentru client

Scrie-o scurt, cu „tu”, fără termeni tehnici. Pune doar ce a ieșit prost la el, plus regulile de bază. Șablonul:

**Sunetul (cel mai important)**
- Un microfon lavalieră prins de haină, la o palmă sub bărbie. Cu fir merge (~50-150 lei), wireless e mai
  comod. Sunetul contează mai mult decât orice setare de cameră.
- Filmează într-o cameră cu mobilă, covor sau perdele. O cameră goală face ecou.
- Fără muzică, televizor sau aer condiționat pornit în fundal.

**Lumina**
- Stai **cu fața spre fereastră** sau puțin lateral față de ea. Niciodată cu fereastra în spate: ieși silueta.
- Fără soare direct pe față. Lumina de zi indirectă e cea mai frumoasă și e gratis.
- Dacă fereastra e albastră (ziua), stinge becurile galbene. Lumina amestecată face pielea verzuie.
- O lampă mică, caldă, în fundal dă adâncime cadrului.

**Telefonul**
- Camera din spate, nu cea de selfie (e mult mai bună), la nivelul ochilor, pe un trepied.
- 4K la 30 fps. Mai mult fps doar dacă vrei slow motion.
- **iPhone: HDR Video oprit** (Setări → Cameră → Înregistrare video).
- Ține apăsat pe față până apare **„AE/AF Lock”**, apoi trage puțin în jos de soare. Așa luminozitatea nu mai
  „pompează” când te miști.
- Curăță lentila.

**Cadrul**
- De la piept în sus, ochii pe treimea de sus a cadrului.
- Un pic de spațiu între tine și perete (1-2 m): fundalul iese mai moale și cadrul are adâncime.
- Pentru reels, telefonul vertical. Pentru YouTube, orizontal. Dacă le vrei pe amândouă, orizontal cu loc
  în jurul capului.

**Ce să trimiți**
- Fișierele originale (AirDrop, Google Drive, WeTransfer), nu prin WhatsApp: WhatsApp le comprimă.
- Toate dublele. Alegem noi cea mai bună.

## 3. Cum o folosești

- La primul client: pagina de bază + ce a arătat `footage_check`.
- La filmările următoare: doar ce s-a stricat din nou, cu o captură de unde se vede (`frames_look`).
- Notează în `client_system` (`rules`) ce are la dispoziție clientul (ex. „are lavalieră Rode, filmează în
  birou cu geam în stânga”). Data viitoare știi la ce să te aștepți.

Sursele: `references/surse.md`.
