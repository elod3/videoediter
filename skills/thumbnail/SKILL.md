---
name: thumbnail
description: Thumbnailuri și coperte care se văd în feed - alegerea cadrului, textul, stilul (cadru sau persoană decupată), formatele YouTube / copertă verticală / feed și verificarea la mărimea de telefon. Folosește la „fă un thumbnail”, „copertă”, „cover”, „poza de la video”, „să atragă click”, sau înainte de orice postare pe YouTube.
---

# Thumbnail

Un thumbnail se judecă la mărimea la care îl vede omul: ~360 px lățime pe YouTube (telefon), ~200 px o
copertă în grila de profil. La mărimea asta trebuie să se vadă trei lucruri: o față (sau produsul), o emoție
sau o stare, maxim 4 cuvinte.

## Pașii

1. `thumbnail_variants(title="...", count=4, formats="youtube" | "cover" | "feed", styles="frame,sticker")`
   - `formats` gol = după formatul proiectului; pentru YouTube cere explicit `youtube`, chiar dacă clipul e vertical.
   - `times="3.2,14.8"` dacă știi momentele bune (reacția, rezultatul, produsul în mână).
2. Uită-te la `renders/thumbs/sheet.png` (`frames_look` sau vision). Pentru fiecare variantă:
   - fața e mare, clară, cu ochii deschiși și o expresie care se potrivește cu titlul?
   - titlul se citește la mărimea din planșă? nu stă peste față? nu e tăiat?
   - e diferită de restul feed-ului clientului (alt cadru, altă culoare dominantă)?
3. Alege 1-2 și spune de ce, în două propoziții. Dacă niciuna nu trece, refă cu alte `times` sau alt titlu.
4. Fișierul ales merge în `post_prepare(cover=...)` (YouTube) sau dă `cover_at` cu secunda lui (Reels/TikTok).

## Textul de pe thumbnail

- 2-4 cuvinte, care COMPLETEAZĂ titlul video-ului, nu-l repetă. Titlu: „Plăcuțe de frână: când le schimbi”;
  thumbnail: „PREA TÂRZIU?” sau „3 SEMNE”.
- O cifră concretă bate un adjectiv („-40% consum”, nu „ECONOMIE URIAȘĂ”).
- Fără clickbait pe care clipul nu-l livrează: dacă thumbnailul promite, clipul arată în primele 10 secunde.
- Fără săgeți roșii, cercuri și fețe „șocate” trase cu forța: sunt semnul thumbnailurilor ieftine. Folosește
  o expresie reală din clip.

## Stiluri

- `frame`: cadrul real + titlul în zona liberă (departe de față). Bun când fundalul spune ceva
  (atelierul, șantierul, terenul).
- `sticker`: persoana decupată, cu contur alb, peste fundalul încețoșat; titlul trece prin spatele ei
  sau vine în față când persoana umple cadrul. Bun pentru o față expresivă, la bust.

## Formate

| format | mărime | unde | zona sigură pentru text |
|---|---|---|---|
| `youtube` | 1280×720 | thumbnail YouTube (urcat cu `cover=`) | evită colțul dreapta-jos (durata) |
| `cover` | 1080×1920 | coperta Reels / TikTok / Shorts | 20%-64% din înălțime (butoanele aplicației + grila 3:4) |
| `feed` | 1080×1350 | postare 4:5 în feed-ul Instagram | 15%-82% |

## Ce fac thumbnail-urile care merg (canalele mari, oct 2026)

Măsurat pe ultimele 8 thumbnail-uri de la MrBeast, Alex Hormozi, Ali Abdaal, Mark Rober și Iman Gadzhi:

| tipar | cine | cum îl faci în vedit |
|---|---|---|
| fața mare (30-45% din cadru), expresie puternică sau privire în cameră, decupată curat, cu lumină pe margini | toți | `thumbnail` cu poza cea mai expresivă (`frames_look`), decupajul RVM |
| **0-4 cuvinte**, niciodată propoziție; un singur cuvânt colorat | Hormozi: litere mici albe, un cuvânt galben, jos-stânga | textul = ideea titlului spusă altfel, nu repetată |
| cuvânt sau cifră uriașă **în spatele capului** (capul acoperă o parte) | Ali Abdaal „DELUSIONAL”, „$1,000”; Iman „$1,000,000” | stilul `sticker` cu titlul în fundal, persoana peste |
| cuvânt tăiat cu roșu („~~LAZY~~”) | Ali Abdaal | contradicția titlului |
| drumul / transformarea: „1 → 3”, „$0/săpt → $2,500/săpt”, „DAY 1 / DAY 21” cu baterii, BEFORE / AFTER | Iman, MrBeast | două stări, aceeași persoană, săgeată |
| card de interfață fals: tweet, iMessage, notificare cu o frază-cârlig | Hormozi „We're going bankrupt”, Abdaal „What do you charge?” | un singur card, text scurt, real (fără citate inventate) |
| conceptul e imaginea, aproape fără text | MrBeast, Mark Rober | scena pusă în scenă la filmare, nu în editare |

Ce nu apare deloc: săgeți și cercuri roșii peste tot, mai mult de două culori de text, contur gros pe toate
literele, emoji, gradient mov. La toți, fundalul e simplu sau încețoșat ca fața să fie primul lucru văzut.

## Contrastul (skill `color-theory`, §8)

Contrastul general și „colorfulness” nu aduc vizualizări (Hitfactor, 1,53 M clipuri, în cadrul aceluiași canal).
Contează contrastul **local**: 94% din thumbnailurile canalelor mari cu o persoană o despart de fundal prin
luminozitate (|ΔL*| > 10), claritate (fundal mai moale) sau saturație. Verifică varianta aleasă cu
`color_check(project, path="renders/thumbs/<fișier>.png")`: raportul spune dacă subiectul se desparte și dacă pielea
e pe linia ei. Datele complete: `color-theory/references/thumbnails-masurat.md`.

