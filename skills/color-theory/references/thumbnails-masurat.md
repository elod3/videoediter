# Contrastul în thumbnailuri: ce am măsurat (22 octombrie 2026)

## Metoda

- **Eșantion**: ultimele 12 thumbnailuri lungi (fila Videos) de la 11 canale mari, 132 în total: MrBeast, Alex
  Hormozi, Ali Abdaal, Mark Rober, Iman Gadzhi, Veritasium, MKBHD, Colin & Samir, Johnny Harris, Dan Koe, Matt
  D'Avella. Imaginile `maxresdefault` (1280×720) de pe i.ytimg.com.
- **Persoana**: decupată cu RVM ResNet50 (`segment.matte_image`), masca > 0,5 = subiect, < 0,1 = fundal.
- **Măsurătorile**:
  - contrastul RMS al luminanței (Rec. 709, sRGB liniarizat), la fel ca Hitfactor;
  - colorfulness Hasler-Süsstrunk;
  - luminozitatea medie (L* 0-100);
  - ΔL* subiect - fundal și ΔL* pe marginea siluetei (inel de 12 px);
  - saturația HSV pe subiect și pe fundal;
  - claritatea (media |Laplacian|) pe subiect și pe fundal;
  - nuanța dominantă (pixelii cu S > 0,35, sectoare de 30°);
  - cuvintele găsite de tesseract (aproximativ: ratează fonturile stilizate);
  - contrastul RMS după micșorarea la 360 px lățime.
- Scriptul și datele: `~/Projects/vedit-test/ref-thumbs` (`metrics.json`, planșele în `sheets/`).

## Pe canale (mediane)

| canal | contrast RMS | colorfulness | L* mediu | ΔL* subiect-fundal | claritate subiect / fundal | saturație subiect / fundal | sistemul vizual (din planșe) |
|---|---|---|---|---|---|---|---|
| MrBeast | 0,24 | 77 | 54 | −7 | 27 / 29 | 0,42 / 0,38 | hipersaturat, totul clar (și fundalul spune povestea), cer albastru vs piele, „DAY N” alb cu contur |
| Hormozi | 0,26 | 76 | 45 | −2 | 17 / 8 | 0,39 / 0,35 | text mare lowercase alb + un cuvânt galben; sau card de tweet cu cuvântul pe roșu |
| Mark Rober | 0,25 | 69 | 53 | −15 | 14 / 10 | 0,43 / 0,37 | portocaliu-albastru complementar, scena e conceptul, aproape fără text |
| Colin & Samir | 0,28 | 68 | 38 | +17 | 18 / 7 | 0,38 / 0,30 | negru + galben (cuvântul pe dreptunghi galben), fața luminată pe fundal închis |
| MKBHD | 0,27 | 67 | 61 | −21 | 12 / 9 | 0,53 / 0,34 | fundal albastru saturat, produsul erou, un singur accent roșu (săgeată, preț) |
| Johnny Harris | 0,25 | 58 | 33 | +13 | 21 / 11 | 0,45 / 0,47 | cald vs teal, roșu ca accent unic, privire intensă în cameră, hărți |
| Iman | 0,28 | 56 | 49 | +4 | 30 / 15 | 0,30 / 0,30 | carduri de interfață albe, cifra mare, uneori fundal întunecat |
| Veritasium | 0,20 | 45 | 18 | +17 | 22 / 24 | 0,41 / 0,24 | low key: fundal aproape negru, un singur accent saturat, serif alb |
| Ali Abdaal | 0,32 | 40 | 55 | 0 | 15 / 11 | 0,28 / 0,20 | cuvânt serif alb uriaș în spatele capului, accent roșu (subliniere, tăiere) |
| Matt D'Avella | 0,24 | 27 | 64 | −16 | 25 / 19 | 0,31 / 0,16 | bej, mult spațiu gol, text negru mic, calm |
| Dan Koe | 0,31 | 21 | 37 | +13 | 7 / 7 | 0,19 / 0,08 | alb-negru, fața dură, cuvântul-cheie pe dreptunghi alb |
| **toate** | 0,26 | 55 | 47 | −1 (|ΔL*| 16) | 20 / 11 | 0,37 / 0,30 | |

## Ce iese din cifre

1. **Separarea subiectului e aproape universală.** Dintre cele 119 thumbnailuri cu o persoană, 112 (94%) o
   separă de fundal prin cel puțin un mijloc:
   - luminozitate diferită, |ΔL*| > 10: 90 (76%);
   - subiectul mai clar decât fundalul, raport peste 1,3: 68 (57%);
   - subiectul mai saturat, cu peste 0,08: 56 (47%).
   Dintre ele, 74 (62%) folosesc două mijloace.
2. **Direcția nu contează, diferența da.** Subiectul e mai luminos decât fundalul la 56 din 119 și mai întunecat
   la 63. Mediana diferenței absolute e 16 L*. Fie fața luminată pe fundal închis (Veritasium, Dan Koe, Colin &
   Samir), fie subiectul pe fundal luminos (MKBHD, Matt D'Avella, Mark Rober).
3. **Fundalul e mai moale**: claritatea subiectului e în mediană de 1,5 ori cea a fundalului. Excepția e
   MrBeast: totul clar, pentru că fundalul e o parte din poveste.
4. **Pielea caldă pe albastru**: nuanța dominantă e portocaliul pielii (15°) la 76 din 132, apoi albastru / cyan
   (195-225°) la 32. E contrastul cald-rece al filmului, adus în thumbnail.
5. **Fața ~28% din cadru** (quartile 21% / 28% / 36%). vidIQ găsește aceeași „cam o treime”.
6. **Poziția**: 60 din 119 la mijloc, restul pe treimi (0,2 și 0,8 din lățime).
7. **Contrastul general variază mai mult între canale decât îl folosește vreunul ca regulă**: luminozitatea
   medie 18 (Veritasium) ... 64 (Matt D'Avella), colorfulness 21 (Dan Koe) ... 77 (MrBeast). Nu există o valoare
   „corectă”, există un sistem al canalului.
8. **Contrastul supraviețuiește micșorării**: la 360 px, contrastul RMS rămâne 97% din cel la 1280 px. Ce se
   pierde la mărimea de telefon e detaliul (textul mic, obiectele mici), nu contrastul.

## Ce spun studiile mari

| studiu | eșantion | rezultat |
|---|---|---|
| Hitfactor (2026), în cadrul aceluiași canal | 1,53 M clipuri, 16.681 canale, analiză pre-înregistrată, holdout | colorfulness: +1,2% vizualizări / +1 SD (IÎ 95% −0,4…+2,9), deci nimic; contrast: +1,9% (IÎ +0,5…+3,3), real dar neglijabil. „Make the thumbnail pop is not a lever” |
| vidIQ (iunie 2026), clipuri breakout | 500 de clipuri care au făcut de ≥18 ori media canalului, 30 de nișe | fața: 69% din toate → 75% în top 100 → 80% în top 50; contrastul mare: 56% → 50% → 46%; fără text 28%, 1-3 cuvinte 24%; expresie exagerată doar 5% |

## Limitele măsurătorii noastre

- 12 thumbnailuri pe canal, fără date de CTR: arată ce **fac** canalele mari, nu ce **cauzează** clickuri.
- Masca de persoană ratează uneori: tricou negru pe fundal negru, mai multe persoane, persoane mici.
- tesseract numără prost cuvintele pe fonturi stilizate; cifrele de text sunt orientative.
