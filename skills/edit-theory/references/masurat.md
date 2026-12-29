# Măsurat (14 nov 2026)

## 60 de reels din feed (aceleași ca în shorts-from-longform/references/reels-masurate.md)
Diferența dintre cadre la 12,5 cadre/s, primele 21 s. Limite: feed personalizat, eșantion mic, like-uri în loc de
vizionări.

| ce | rezultat |
|---|---|
| lungimea unui cadru (244 de cadre) | mediana 2,0 s, jumătate între 1,2 și 3,1 s |
| cadre sub 0,5 s | 8% |
| cadre sub 1 s | 19% |
| cadre peste 6 s | 8% |
| reels fără nicio tăietură în 21 s | 18 din 60 |
| prima tăietură (la cele care au) | mediana 2,7 s; sub 1 s doar 4 din 42 |
| variația lungimii cadrelor (abatere / medie, 31 de reels cu ≥ 3 tăieturi) | mediana 0,57, sfertul de jos 0,40 |

Praguri puse în `cutcheck.py`: variație sub 0,25 = ritm plat (sub orice reel din sfertul de jos); 5 cadre la fel
de lungi (±12%) la rând = metronom.

## Proiectele noastre, cu `cut_check`
| proiect | ce a găsit |
|---|---|
| alin_7486 (giveaway) | un clip de 2 cadre la 6,48 s, rămas între două tăieturi |
| alin_reel1b (AGERPRES) | finalul la 70 ms după ultimul sunet (Előd a zis atunci „ultima silabă tăiată”) |
| alin_vlad3 (șantier, afară) | 4 tăieturi în sunet, 6 fraze lipite, două punch-in-uri de 9-10% |
| iman_r3 | variație 0,18: toate cadrele ~4 s |
| tg_clip | nimic |

Prima variantă a verificării folosea timpii cuvintelor din transcript și dădea 7-14 alarme false pe proiect
(Whisper lungește cuvintele peste pauze; clipurile despărțite pentru punch-in păreau tăiate în cuvânt). De aceea
verificarea ascultă anvelopa sunetului (RMS pe 20 ms, prag la 55% între zgomotul de fond și voce) și ignoră
îmbinările fără gol din aceeași sursă.

## Toate cele 21 de proiecte, cu `cut_check` (15 nov 2026)
Ce se repetă arată unde greșea motorul, nu montajul:

| problema | în câte locuri | cauza | ce s-a schimbat |
|---|---|---|---|
| finalul tăiat pe ultimul cuvânt | 13 proiecte din 21 | `keep_words` punea ieșirea la 0,12 s după timpul din transcript | ultimul fragment primește 0,3 s de liniște reală |
| tăietură în mijlocul unui sunet | 25 | marginile veneau din timpii Whisper ± 0,12 s | `keep_words` caută pauza reală din jurul fragmentului (`cutcheck.snap`) |
| fraze lipite fără respirație | 25 | aceeași | aceeași |
| același cadru mărit cu sub 15% | 18 | `auto_pacing` avea punch-in implicit 1,15 | implicit 1,2 |
| B-roll la câteva cadre de o tăietură | 5 | marginea pusă „cam pe acolo” | `broll_add` o mută pe tăietură |

Verificarea reparației, pe copii ale proiectelor refăcute cu `keep_words` din aceleași cuvinte (4 proiecte cu o
singură sursă; fragmentele reconstituite aproximativ, deci cifrele sunt orientative): final tăiat 4 → 1, tăieturi
în sunet 5 → 3, fraze lipite 6 → 1. Ce rămâne e vorbire legată, fără pauză în 0,3 s: acolo alegi alt cuvânt de capăt.
