# Iman Gadzhi: ce face editul lui, măsurat

Sursa: capturi de cadre (1080p, 10 cadre/s pe momentele cu motion) din trei videoclipuri de pe canalul lui, din trei
ere, plus două „masterclass”-uri ale editorilor care îi copiază stilul (transcrieri). Octombrie 2026. Cifrele de timp
sunt măsurate pe cadre; ce ține de sunet vine din tutoriale, nu din măsurare.

În vedit: look-urile `iman_white` (2022), `iman_neon` și `iman_cobalt` (2023), `iman_paper` (2026); rețetele
`ae_phrase` (secvența de text), `ae_canvas` (lumea cu cameră), `ae_title_3d` (cuvântul uriaș).

## Cele trei ere

| era | exemplu | look | motion |
|---|---|---|---|
| 2022 „curat” | Dopamine Detox | cameră albă, luminoasă; carduri albe pe tot ecranul | puțin și sec: textul apare, nu „zboară” |
| 2023 „motion graphics” | 7 Principles For Teenagers | studio negru cu neon roșu + albastru | scene ilustrate pe tot ecranul, un motiv care revine, camera care nu stă |
| 2026 „vlog de film” | What Building a Multi-Billion-Dollar Empire… | negru strivit, tungsten cald + oraș rece | aproape nimic în corp; capitole pe hârtie, flash alb, etichete de nume mici |

## 2022: Dopamine Detox (`iman_white`)

- **Card alb de frază**: fundal alb pe tot ecranul, Montserrat Bold MAJUSCULE, mic (~3% din înălțime), centrat,
  1-2 rânduri. Fiecare cuvânt intră gri deschis (~25% opacitate) și se înnegrește în ~0,3 s, exact pe voce.
  După ultimul cuvânt, ~1,2 s nemișcat, apoi tăietură dură înapoi pe vorbitor.
- **Cuvinte peste vorbitor** („ENERGY ⚡ / KNOWLEDGE 🧠”): albe, Montserrat ExtraBold, stânga-mijloc. Literele apar
  pe sărite (ordine aleatoare) în ~0,5 s, emoji-ul la finalul cuvântului; ies tot pe sărite, în ~0,3 s.
- **Cuvântul uriaș** („IS FOCUS”): tăietură pe punch-in strâns; cuvintele apar SEC (fără animație), câte unul pe
  voce, pe toată lățimea cadrului. Se revine pe cadrul larg cu textul încă pe ecran, apoi textul cade în jos cu
  motion blur în ~0,3 s.
- Multe punch-in-uri (cadru larg ↔ strâns la fiecare 2-4 s), capturi de telefon / YouTube ca dovadă.

## 2023: 7 Principles (`iman_neon`, `iman_cobalt`)

- **Culoarea vine din set**: lumina colorată din spatele lui (albastru cobalt, roșu) e paleta tot clipului, regula
  60/30/10: închis 60%, deschis 30%, accent viu 10%.
- **Două fonturi**: un sans curat pentru tot + un font „special” (serif italic / script) doar pentru cuvântul-cheie,
  colorat și cu glow. Forme: dreptunghiuri cu colțuri rotunjite (raza 30-70 px), uneori cu margine luminoasă.
- **Motivul care revine**: busola cu inelul 1-7 e cuprinsul clipului. Prima apariție: busola se micșorează
  (100% → 70% în ~0,6 s), inelul se desenează, cifrele se rotesc cu motion blur mare (~1 s, cu frânare). La
  fiecare principiu nou, inelul se rotește până ajunge cifra sus, iar un segment albastru se deschide cu titlul
  („PAWN BEFORE KING”); în tot timpul ăsta camera împinge încet (100% → 130% în ~2 s).
- **Scene ilustrate pe tot ecranul**, monocrom albastru pe negru cu textură de linii (topografică), cu UN obiect
  cald (aurul din seif). Seiful: ușa se deschide în perspectivă 3D, apare „Tens of millions” cu o subliniere fină,
  apoi subtitlul mai mic. Globul: se rotește, zoom brusc cu motion blur (~0,2 s) pe Dagestan (roșu), o linie albă
  se desenează în buclă, „DAGESTAN” iese din blur cu un rând scris de mână deasupra. Fiecare scenă ~4-6 s.
- **Peste vorbitor**: bare de progres („Luck” vs „Timing”), linie de timp $0 → $1m cu arc, carduri 3D de sticlă,
  telefonul cu TikTok care explodează în particule.
- **Flashback**: alb-negru, subtitrare galbenă pixelată (VHS).

## 2026: vlogul (`iman_paper`)

- Look de film: negru strivit, piele caldă (tungsten), fundal rece (orașul noaptea), mult întuneric.
- **Subtitrări**: mici, italic subțire, crem, jos-centru; fără animație.
- **Card de capitol**: fundal alb (hârtie), video încadrat ~80% din lățime, titlu condensat italic roșu (#D9434A)
  peste marginea de sus a cadrului, „chapter one” mic în serif roșu deasupra. Intră printr-un flash alb
  supraexpus de ~0,1 s, stă ~4 s aproape nemișcat (video-ul din ramă curge), iese prin alt flash alb.
- **Etichetă de nume**: jos-stânga, mică: logo-ul pătrat apare, numele se scrie literă cu literă, rolul în
  majuscule mici gri dedesubt; ~0,5 s.
- Dovezi: capturi de articole din presă (Inc., Business Insider) pe tot ecranul, câte 2 s.
- Cadre alb-negru cu o singură culoare vie (galbenul brandului).

## Rețeta textului (din tutoriale, verificată pe cadre)

1. Literele intră pe rând (selector „ramp up”, pe index): de jos, din blur (~10 px), din opacitate 0, pornind
   galbene și așezându-se în culoarea lor; ~0,6-1 s pe cuvânt.
2. Cuvântul special: alt font (serif italic), portocaliu / accent, cu glow discret. Uneori o linie (trim path)
   se desenează sub el.
3. Animația textului e „la 15 cadre” (Posterize Time 15), restul clipului fluid: textul pare desenat, nu digital.
4. Cu persoana decupată: textul în spațiu 3D, o parte în spatele ei; între fundal și persoană un strat care
   blurează și întunecă fundalul, cu vignetă ovală.
5. Camera (un singur nod): pornește aproape și sus, se retrage și coboară lin (ease la ambele capete).

## Lumea pe canvas (scenele abstracte)

- Toate scenele (B-roll, imagini, text) sunt straturi 3D într-o singură lume mare; o cameră zboară de la una la alta
  (la dreapta, apoi zoom out, apoi iar la dreapta).
- **Camera nu se oprește niciodată**: următoarea mișcare pornește cât se termină cea dinainte, viteza maximă cade
  EXACT pe trecerea dintre scene. Editorii pun camera pe două null-uri (null stacking) ca să fie lină.
- Marginile imaginilor sunt topite în fundal (linear wipe cu feather), fiecare scenă are fraza ei + o linie.

## 2024: motion graphics-ul de vârf (`iman_neon`, `iman_cobalt`, `ae_canvas look=glass`, `ae_ticker`)

Măsurat pe „It's Boring, But Will Make Even Beginners Millionaires” și „7 Steps To UnFu*k Your Life”
(clipuri descărcate, primele 4 minute, 10 cadre/s pe momentele cu grafică):

- **O lume de o singură culoare** pe fiecare clip: totul roșu (stock filmat în roșu, labirint văzut de sus cu
  N/E/W, mâna cu triunghiuri numerotate, silueta la microfon, gema ilustrată) sau totul albastru (personaje 3D fără
  față, oraș, tunel, săgeți neon). Studioul are aceleași două culori în neon.
- **Cardurile de sticlă** (UnFu*k): card mat cu colțuri rotunde, numărul deasupra, pe o podea cu grilă și un oraș în
  fundal; camera stă pe cardul 1, alunecă la dreapta spre cardul 2, textul cardului se scrie cuvânt cu cuvânt,
  îngroșat amestecat cu subțire („CUT OUT THE / **BAD HABIT** / FRIENDS”).
- **Trenul de text** (It's Boring): peste un B-roll roșu se desenează o linie subțire pe toată lățimea; fraza
  („**THE HARD WORK** they put in”) alunecă din stânga pe linie, următoarea o împinge afară prin dreapta.
- **Mâna numerotată**: camera stă aproape pe un deget, triunghiul se desenează, cifra apare; panoramare rapidă la
  degetul următor; la final zoom out pe toată mâna cu cele 5 cifre.
- **Cifra mare care se scrie** („$1,000,000|”): typewriter cu cursor care clipește, alb italic gros, cu o etichetă
  roșie în formă de pastilă deasupra.
- Text jos-stânga peste vorbitor, alb gros („WHEN IT RAINS, IT POURS”), tranziții glitch scurte între idei.

## 2025: cinematic

„Disappear And Come Back Unrecognizable”: sală/garaj teal întunecat, montaje stock alb-negru în format de cinema,
punch-in-uri, aproape nicio grafică (un text scris de mână, auriu). „Laziest Way To Make Money Online”: spot pe
fundal negru, interfețe aurii (bară de căutare care se scrie singură), foaie de hârtie filmată de sus pe care o
mână reală desenează peste grafice tipărite.

## Sunetul (măsurat: vocea separată cu Demucs, spectrograma restului sub cadre)

| ce | 2024 (motion graphics) | 2025 (cinematic) |
|---|---|---|
| muzica sub voce (RMS, cât vorbește) | −22…−24 dB | −33 dB |
| efecte pe cuvintele care apar / typewriter / text care alunecă | **niciunul** | niciunul |
| cifră / element numărat care apare | **thump**: lovitură joasă, scurtă (~0,3 s), cu frecvența care coboară, exact pe cadrul apariției | — |
| intrarea într-o scenă pe tot ecranul | un singur sunet pe tăietură, apoi **muzica devine mai plină** | sunete reale din cadru (doza care se deschide) |

Muzica sub voce, pe ani (mediana RMS cât vorbește, primele 4 minute): 2023 „7 Principles” −18 dB, 2024 „5 Money
Principles” −22, „It's Boring” −22, „UnFu*k” −24, 2025 „Laziest Way” −26, „Disappear” −33, 2026 vlogul −39. Cu cât
editul e mai cinematic, cu atât muzica e mai jos. Pentru un reel cu motion graphics: −20…−24 dB sub voce.

Concluzia: la Iman, **muzica e sound design-ul**. Efectele sunt rare și grele (thump-uri pe ce se numără, unul la
intrarea în scenă), niciodată pop-uri pe fiecare cuvânt. În vedit: look-urile `iman_*` și `film` au
`sfx_profile: "sparse"` (sfx_auto nu mai pune pop / click), `ae_canvas` pune un thump la sosirea pe fiecare stație,
iar muzica urcă 4 dB pe scenele pe tot ecranul (`render._music_lift`).

## Cartonașul pe tot ecranul pe cuvântul-cheie (`word_card`, 6 nov 2026)
Din „cardul de frază” de mai sus (2022) și din cererea lui Előd pe reelul giveaway al lui Alin („acoperă și pe el
pentru o secundă, știi cum sunt alea virale, unde apar cuvinte-cheie”): tăietură SECĂ pe card (fără fade, ca la
Iman), cuvântul pe voce, ~0,5-2 s nemișcat cu un pop scurt la intrare, tăietură seacă înapoi pe vorbitor. Un impact
pe intrare (la Iman: un singur sunet pe tăietură). Rar: 3-6 pe reel, pe cuvintele care poartă oferta / cifra.
