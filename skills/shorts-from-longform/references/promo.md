# Reclamele din sursă (promo_find)

Cercetare + măsurătoare, 28 oct 2026, făcută după testul pe The Trading Geek („Scalping vs Day Trading vs Swing
Trading”, 14:44): `highlights_find` propunea ca momente bune 3 bucăți care erau reclame la produsele lui.

## Ce spun sursele

- **SponsorBlock** (baza comunitară de segmente din YouTube) împarte ce nu e conținut în: `sponsor` (plătit),
  `selfpromo` (neplătit: cursul, merch-ul, aplicația lui), `interaction` („abonează-te”, „lasă un comentariu”),
  plus intro / outro / preview / filler / hook. Am preluat categoriile și interogarea prin prefixul de hash
  (primele 4 caractere din SHA-256 al id-ului: serverul nu află ce video cauți) din clientul lor din yt-dlp
  (`yt_dlp/postprocessor/sponsorblock.py`).
- Licența bazei lor e **CC BY-NC-SA 4.0** (necomercial). vedit e unealta unei agenții, deci SponsorBlock e
  **oprit implicit** (`VEDIT_SPONSORBLOCK=1` îl pornește, pe răspunderea celui care îl folosește).
- Modelele ML antrenate pe aceeași bază (Xenova/sponsorblock-ml, NeuralBlock) moștenesc licența și sunt grele
  pentru laptop; nu au cifre de acuratețe publicate. Am ales semnale explicite în transcript.
- Acoperirea SponsorBlock nu ajunge: videoul de test (canal mediu, video recent) avea **0 segmente** în bază.

## Cum detectăm (vedit/promo.py)

1. Fiecare frază primește puncte: semnal puternic 3 (link în descriere / mai jos, cod, „% off”, „sponsored”,
   bilet, „sign up”, www / .com), interacțiune 2 (subscribe, comment below), mediu 1 fiecare („I'm hosting”,
   „we built”, bootcamp, summit, „my course”), numele produsului 1,5.
2. Numele produsului = nume propriu prezent în ≥ 2 fraze cu semnal (sau după www), dar nu subiectul videoului
   (apare în ≤ 8% din fraze: „Market” într-un video de trading nu e un brand).
3. Frazele cu ≥ 2 puncte la cel mult 45 s una de alta = același pitch (pitch-urile măsurate: 40-65 s).
   Începutul se mută pe deschiderea pitch-ului („if you want…”, „listen up”, „that's why we built”).
4. **Mențiunile** produsului în afara blocurilor (plasare strecurată în conținut) se caută și scrise altfel de
   Whisper: Levenshtein ≤ 2 sau scheletul de consoane la distanța 1 („edge flow” ≈ „AdFlow”: dgflw / dflw).
   Nu se scot din highlights, dar pierd 1,5 puncte și primesc motivul scris.

## Măsurătoarea

| video | adevărul (ascultat) | promo_find |
|---|---|---|
| The Trading Geek, 14:44 | bootcamp 233,1-297,9 s; produsul 815,5-878,7 s; produsul pomenit ~9:00-10:50 | 232,8-297,9 s; 815,5-878,7 s; 4 mențiuni (540, 570, 623, 651 s) |
| Alin Ionescu / AGERPRES, 37,5 min, ro | nicio reclamă | nimic |
| Iman Gadzhi, 7 × 4 min | autopromovare în 3 | 3 blocuri, toate reale (plan anual -40%, masterclass, link spre alt video) |

Zero alarme false pe ~70 de minute de vorbire. Ce rateaza: mențiunea unui produs sub alt nume decât cel din
pitch („review everything with flow AI”), pitch-urile fără niciun semnal explicit. Pe acelea le prinzi citind.
