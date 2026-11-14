---
name: shorts-from-longform
description: Extrage clipuri scurte virale (TikTok, Reels, YouTube Shorts, 15-60s) dintr-un video lung (podcast, stream, interviu, webinar). Folosește când clientul cere "fă-mi shorts", "clipuri din podcast", "highlights", "cele mai bune momente".
---

# Shorts din long-form

## 0. Scoate reclamele din calcul

Dintr-un video al altcuiva (creator, podcast, canal de YouTube), rulează întâi `promo_find(asset)`. Pitch-urile
(sponsor, cursul / bootcampul / aplicația lui, „abonează-te”) au cifre, „the best” și energie, deci ies sus la
scor, dar un short tăiat din ele e o reclamă gratuită la produsul lui. `highlights_find` le sare singur și scrie
la final ce a sărit; fragmentele care pomenesc produsul în conținut rămân, cu „pomenește produsul lui”: citește-le
și nu le alege dacă îl laudă. Surse și măsurătoare: `references/promo.md`.

## 1. Găsește candidații (doar din transcript)

**Pe video peste ~10 minute, începe cu `highlights_find(asset, n=8, min_len=20, max_len=60)`.** Îți dă fragmente
de fraze întregi, cu scor (hook, energie, ritm, pauze) și id-uri de cuvinte. Citește cu `transcript_get(start, end)`
DOAR zonele lor (plus ~20 s înainte, ca să verifici că se înțeleg singure) și aplică tabelul de mai jos.
Nu citi tot transcriptul unei ore: costă mult și nu alegi mai bine. Scorul automat e un filtru, nu decizia.

Altfel (video scurt sau candidați slabi), citește transcriptul pe bucăți de 300s. Notează candidați: fragmente de 15-60s care se înțeleg **fără context**.
Punctează fiecare 0-3 pe:

| Criteriu | Ce cauți |
|---|---|
| Hook | primele 3s: afirmație surprinzătoare, întrebare, cifră, conflict, "nimeni nu-ți spune că…" |
| Standalone | nu depinde de "cum ziceam mai devreme", nu are pronume fără referent |
| Payoff | se termină cu o concluzie / punchline / lecție clară |
| Emoție | umor, controversă, poveste personală, bani, greșeli |
| Densitate | fără divagații; cuvinte/secundă mare |

Păstrează top N (implicit 3) cu scor ≥ 10/15. Nu suprapune candidați.

**Podcast / interviu cu 2+ persoane:** rulează `diarize(asset)` ÎNAINTE să citești transcriptul — fiecare frază
apare atunci ca `A: ...` / `B: ...`, deci știi exact cine spune ce. (Fără pyannote / HF_TOKEN: `speakers_detect`
pe zona candidaților dă aceeași informație din imagine, mai puțin precis.) Un short bun are de obicei
un singur vorbitor principal sau un schimb scurt întrebare → răspuns; evită fragmentele cu 4+ schimbări de vorbitor.

## 1b. Ce circulă (citește `references/viral.md` o dată)

- Întrebarea de control pentru fiecare candidat: **„l-ar trimite cineva unui prieten?”** (trimiterile sunt
  semnalul principal pe Instagram pentru oamenii care nu urmăresc contul). Preț, cifră surprinzătoare, sfat
  practic, întrebarea pe care o are oricine: da. Definiții, prezentări, „bună ziua, sunt…”: nu.
- Durata: 20-40 s. Un short de 90 s dintr-un vlog de 2 minute e un rezumat, nu un short.
- Filmare deja verticală (telefon) cu oameni mici în cadru: `auto_reframe(face_size=0.2, punch_in=0.1)`; 0.12 doar dacă omul trebuie văzut cu ce face (`references/reels-masurate.md`).
- Finalul curge în început: ultima frază scurtă, apoi primul cadru are sens din nou (bucla e a doua vizionare).
- **Ultimul cuvânt nu se taie la milisecundă**: ultimul clip ține 0,3-0,4 s după cuvânt (până unde începe următorul
  sunet). Tăiat „la 50 ms după silabă” s-a auzit „aș rec…” pe telefon (Vlad, 2 nov). Verifică transcriind finalul randat.

## 2. Construiește fiecare short (același proiect, pe rând — transcriptul rămâne în cache)

Setează o singură dată `timeline_format("9:16")`. Apoi pentru fiecare short, pe rând:

1. `keep_words(asset, "wHOOK_a-wHOOK_b,wA-wB")` — **hook-ul poate fi mutat primul** chiar dacă în original vine la final
   (cold open). Apoi restul în ordine cronologică.
2. `cut_silences` NU se aplică după `keep_words` (ar reconstrui timeline-ul). Pentru ritm, folosește `cut_words` pe umpluturi.
3. Skill `vertical-reframe` → `captions_add(style="bold_center")` sau `karaoke`.
4. Titlu scurt (max 6 cuvinte) cu `text_add(0, 2.5, "...", "top")` doar dacă hook-ul vorbit e slab.
   (`keep_words` pornește de la zero: șterge captions și textele short-ului anterior.)
5. Durată țintă: 20-45s. Peste 60s → taie mai mult.
5b. **Teaser** (dacă punchline-ul e la final și hook-ul vorbit e slab): `hook_teaser(start, end, text="...")`
   pune 2-4 s din momentul cel mai tare la început, cu flash. Rulează-l DUPĂ captions și grafice.
6. `render(preview=false, name="short1")` → `qa_check(path=<cale>)`. Următorul: `short2`, etc.

## 3. Raport

Pentru fiecare short: titlu propus, scor, primul rând (hook), durată, cale fișier.
