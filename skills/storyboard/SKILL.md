---
name: storyboard
description: Storyboard înainte de randare, ca opțiune. Omul vede pe o pagină, cadru cu cadru, cam ce o să iasă (imaginea reală din montaj, timpul, ce se spune, textul de pe ecran, efectele) și îl aprobă sau cere schimbări înainte să se randeze ceva. Folosește-l când omul zice „storyboard”, „arată-mi întâi”, „vreau să văd înainte”, „ce o să iasă?”, „schiță”, sau când GUSTUL-MEU.md spune că vrea storyboard înainte.
---

# Storyboard

Opțional. Nu-l face din oficiu: doar când îl cere omul sau când `GUSTUL-MEU.md` zice că îl vrea.
Când un montaj e lung sau scump (Blender, multe blocuri de motion), poți să-l propui într-o frază.

Ideea: timeline-ul e declarativ, deci montajul există înainte de randare. `timeline_frame` îți dă
cadrul exact al montajului la o secundă, fără render întreg. Storyboardul e o pagină cu aceste
cadre, nu o schiță inventată.

## Când în workflow

În `video-editor-core`, după pasul 3 (Plan) și după prima trecere prin pasul 4 (tăieturi, format,
reframe, subtitrări, blocurile de motion puse), **înainte de orice `render`**.

Dacă omul vrea storyboard chiar înainte de tăieturi (doar ideea), fă varianta scurtă: planul ca
tabel plus cadre din sursă cu `frames_look`, cu mențiunea că nu sunt cadrele finale.

## Cum îl faci

1. **Alege momentele.** Câte un cadru pe fiecare „bătaie” a clipului, nu la intervale egale:
   hook-ul (0–2 s), fiecare schimbare de idee, fiecare bloc de motion / B-roll / tranziție, finalul.
   6–12 cadre pentru un reel, 12–20 pentru un clip lung.
2. **Ia cadrele.** Pentru fiecare moment, `timeline_frame(at)`. Scrie mereu în `renders/frame.png`,
   deci copiază-l imediat în `<proiect>/storyboard/NN.png` (cp din Bash) înainte de următorul.
   Uită-te la câteva cu vision: dacă un cadru arată greșit (text peste față, încadrare tăiată),
   repară montajul acum; storyboardul e și o verificare.
3. **Scrie pagina** `<proiect>/storyboard/index.html`: un singur fișier, fără nimic de pe internet,
   cu căi relative la PNG-uri. Pentru fiecare cadru:
   - numărul și intervalul de timp (`0:00–0:02`);
   - cadrul (vertical sau orizontal, cum e montajul);
   - **ce se aude**: fraza spusă (din transcript), muzica, efectul sonor;
   - **text pe ecran**: subtitrarea și titlurile, exact cum apar;
   - **ce se întâmplă**: tăietura, zoomul, B-roll-ul, blocul de motion, tranziția, într-un rând.
   Sus: formatul, durata totală, platforma și 2–3 rânduri cu ideea clipului. Jos: întrebarea
   „Ce schimbăm?”.
   Aspect: ca o planșă de storyboard de agenție, nu ca un dashboard. Fundal deschis, cadrele mari,
   textul mic și sobru dedesubt, grilă de 3–4 pe rând (2 pe telefon). Fără gradienturi, fără
   carduri cu umbre, fără emoji.
4. **Deschide-i-o:** `open <proiect>/storyboard/index.html` pe Mac, `xdg-open` pe Linux. În chat,
   în 3–4 rânduri: ce o să vadă și că poate cere schimbări pe număr de cadru („la 4 vreau alt text”).

## După

- Schimbările cerute se fac pe timeline, apoi refaci doar cadrele atinse și pagina.
- Abia după „da” / „merge” treci la `render` (întâi preview, dacă așa scrie în gust).
- Dacă o schimbare ține de gust, nu doar de clipul ăsta, scrie-o în `GUSTUL-MEU.md` la „Note din
  montaje”.
- Diferențe față de final: mișcarea (zoom, animații), sunetul și ritmul exact nu se văd într-un
  storyboard. Spune-i asta o dată, prima oară.
