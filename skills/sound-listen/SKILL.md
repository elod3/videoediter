---
name: sound-listen
description: Urechea agentului în vedit. Tu nu auzi, așa că `audio_listen` îți spune în text și cifre ce e într-un fișier audio. La muzică afli tempo-ul, bătăile și downbeat-urile, tonalitatea, genul, instrumentele și starea, dacă are voce cântată, curba de energie, structura (intro, vers, refren, drop, break, outro) cu timpi, momentele (drop, build, pauze, vârf), tăieturile curate și unde intră vocea peste piesă. La un efect sonor afli ce este, vârful, atacul, lungimea, coada și dacă se aude pe telefon. `audio_search` caută în biblioteca de sfx și de muzică după sens (CLAP), de exemplu „metal door slam” sau „tense minimal music”, ori după un sunet asemănător. Folosește-l ÎNAINTE să alegi sau să tai muzica (music_set, music_fit, beat_montage), înainte de sfx_add cu un sunet pe care nu l-ai ascultat, când clientul cere „un sunet ca…” sau „muzică mai tensionată”, și când trebuie să știi unde e drop-ul sau unde se poate tăia piesa.
---

# Ascultarea sunetului

`audio_listen` și `audio_search` sunt singura ta cale de a „auzi”. Cifrele vin din modele și din DSP, nu dintr-o
ureche, așa că le folosești ca un editor care se uită la forma de undă și la metadate: ca să decidă unde taie și
ce alege, nu ca adevăr absolut. Sursele și licențele sunt în `references/research.md`.

## 1. Când asculți

- **Înainte de orice muzică pe un montaj:** `audio_listen(asset=<piesa>)`. Din rezultat iei tempo-ul, unde e
  drop-ul sau refrenul, unde se poate tăia și dacă are voce cântată. O piesă cu voce cântată se bate cu vocea
  vorbitorului, deci sub un talking head o vrei instrumentală, sau cu vocea doar pe pauze.
- **După music_set:** `audio_listen()` (gol = muzica montajului) îți arată și **vocea peste muzică**: unde intră
  vorbirea, ce moment al piesei cade SUB vorbire (un drop sub o frază = muzica se bate cu vocea; mută `src_in`
  sau pune drop-ul pe o pauză) și ferestrele fără vorbire, unde muzica poate urca.
- **Înainte de sfx_add cu un fișier din bibliotecă / al clientului:** `audio_listen(asset="sfx:<cale>")`.
  Vezi unde e vârful (îl pui pe cadru: `at` = momentul imaginii − vârful), cât durează și dacă se aude pe telefon.
- **Când cauți un sunet:** `audio_search(query="…")`, ÎN ENGLEZĂ, concret: sursa + acțiunea + caracterul
  („heavy metal door slam in a hallway”, „soft paper swipe”, „deep sub boom with long tail”, „tense minimal
  music with a slow pulse”). Pentru „încă unul ca ăsta”: `audio_search(like="sfx:<cale>")`.

## 2. Cum citești rezultatul (muzică)

```
MUZICĂ · 112.1 s · -11.6 LUFS integrat, LRA 7 LU · …
tempo 112.4 BPM, 4 bătăi pe măsură · 196 bătăi, 50 downbeat-uri · puls stabil 99% (beat_this)
energie (0-9, câte 3.5 s): 06777888888889998888899999999870
structură (estimată; grupul = secțiuni care seamănă):
  0.2s-17.5s intro [A] 8 măsuri, -17 LUFS
  …
momente: drop 17.5s (+6 dB); …
tăieturi curate: 8.8s (frază (4 măsuri)), 17.5s (începe drop), …
```

- **Tempo**: dacă scrie „(sau X la dublu)”, pulsul simțit poate fi cel dublu (6/8, half-time). La montaj pe
  beat alegi după ritmul tăieturilor, nu după cifră: la 65 BPM, 1 beat = 0,92 s (tăieturi calme), la 130, 0,46 s.
- **„puls stabil” sub 60%** = tempo care se schimbă sau mai multe piese lipite: ia bătăile din intervalul folosit
  (`start`/`end`), nu tempo-ul mediu.
- **Energie**: cifrele merg în timp, de la stânga la dreapta. Un salt de la 3-4 la 8-9 e intrarea mare (drop /
  refren); un șir de 9 e vârful (aici pui payoff-ul clipului); o vale în mijloc e un break (aici încape o frază
  importantă sau un moment de liniște).
- **Structura** e estimată din energie + asemănare (grupul A, B, C = părți care seamănă), nu dintr-un model antrenat
  pe refrene. Granițele (timpii) sunt bune; eticheta e o presupunere. Două secțiuni cu aceeași literă = repetiție
  (refrenul care revine).
- **Tăieturi curate**: granița de secțiune e cea mai sigură (acolo se schimbă oricum muzica), apoi începutul de
  frază (câte 4 măsuri). Pe o tăietură în muzică tai PE downbeat, nu pe o bătaie oarecare.
- **music_fit / src_in**: ca piesa să pornească pe ceva, `src_in` = un downbeat din listă (sau începutul unei
  secțiuni). Ca drop-ul să cadă pe un moment din montaj la `T`: `src_in = drop − T`.
- **Tonalitate**: contează doar când lipești două piese sau pui un sunet tonal (ding, braam) peste muzică: aceeași
  tonalitate sau relativa ei sună împreună; la încredere „mică” nu te baza pe ea.

## 3. Cum citești rezultatul (efect sonor)

```
EFECT SONOR · 0.7 s · …
seamănă cu (CLAP): whoosh 100%, …   AudioSet: Whoosh, swoosh, swish 53%, …
formă: umflare · vârf la 0.230 s · atac 175 ms · audibil 0.61 s · coadă 0.47 s · vârf -9.0 dBFS
spectru: … · slab pe telefon (mult bas) (8% peste 300 Hz) · doar bas
```

- **Vârful** e momentul care trebuie să cadă pe imagine (tăietura, impactul, apariția textului): `sfx_add(at =
  t_imagine − vârf)`. Un whoosh cu vârful la 0,23 s pus fix pe tăietură se aude după ea.
- **Atacul** sub 15 ms = lovitură (maschează ~100 ms din vorba de după: nu pe începutul unui cuvânt, vezi
  sound-theory §3). „Urcare” = riser: vârful e la final, deci se termină pe moment.
- **Audibil / coada**: cât ocupă efectul în mix; două efecte cu cozi lungi suprapuse = noroi.
- **Telefon**: „NU se aude pe telefon” sau „doar bas” = pe difuzorul unui telefon nu rămâne nimic. Pune peste el
  un strat cu atac (click, crack) sau alege alt sunet (`audio_search(like=…)` + „with a bright attack”).
- Rândul „în biblioteca vedit seamănă cu: impact (4 din 5 vecini)” e mai sigur decât eticheta CLAP (66% față de 41%
  pe biblioteca noastră, `references/research.md` §4).
- Eticheta CLAP e relativă la vocabularul vedit (whoosh, impact, riser, pop, click…); AudioSet dă eticheta largă.
  Când nu se potrivesc între ele, sunetul e ambiguu: ascultă-l pe montaj (`render` cu preview) înainte să-l păstrezi.

## 4. Căutarea (audio_search)

- Scorul e cosinusul CLAP. Contează ordinea, nu cifra: primul rezultat e cel mai apropiat, iar [%] spune cât de
  aproape sunt următoarele. Peste ~0,3 e de obicei o potrivire bună, sub ~0,15 nu e nimic relevant.
- La muzică primești și momentul (`@ 1:12`) care seamănă cel mai bine cu cererea: de acolo pornești `src_in`.
- Verifică ÎNTOTDEAUNA rezultatul ales cu `audio_listen` (vârf, telefon) și licența din rând (music-rights).
- Biblioteca se indexează singură la prima căutare (câteva minute); după ce adaugi sunete noi:
  `vedit-listen index` (doar fișierele noi).

## 5. Ce NU știe

- Nu înțelege versurile (pentru asta: `transcript_get` pe pistă) și nu știe dacă o piesă e „bună”.
- Structura și starea sunt estimări; pe muzică fără tobe (ambient, orchestral liber) bătăile și măsurile sunt
  slabe (puls stabil mic).
- Vorbirea dintr-un fișier cu muzică se vede doar pe ferestre de 10 s; pentru vorbirea de pe montaj folosește
  `audio_listen()` pe muzica montajului (ia cuvintele din transcriere, la milisecundă).
