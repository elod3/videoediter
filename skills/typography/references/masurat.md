# Măsurat (14 nov 2026)

## Textul din 60 de reels din feed
Tesseract pe 6 cadre din fiecare reel (270×480), cutia fiecărui cuvânt recunoscut cu încredere ≥ 55. Limite:
OCR-ul ratează fonturile decorative și textul pe fundal agitat; feed personalizat; like-uri, nu vizionări.

| ce | rezultat |
|---|---|
| reels cu text recunoscut | 58 din 60 |
| înălțimea cuvântului, din înălțimea cadrului | mediana 2,9%, jumătate între 2,5% și 4,4% |
| la reels cu ≥ 5.000 de like-uri (n = 20) | mediana 3,3% (2,8-6,1%) |
| la reels sub 5.000 (n = 38) | mediana 2,9% (2,5-3,5%) |
| unde stă textul (marginea de sus a cuvântului) | treimea de sus 34, mijloc 19, jos 5 |
| cuvinte pe ecran deodată | mediana 2,1 (0,8-3,7) |
| reels cu cel puțin 3 cuvinte pe ecran la 1,5 s | 24 din 60 |

Diferența dintre grupuri e mică și eșantionul la fel: reperul e „nimeni nu coboară sub 2,5%”, nu „textul mare
aduce like-uri”.

## Proiectele noastre, cu `frame_check`
| cadru | ce a găsit |
|---|---|
| alin_7486 la 12 s | subtitrarea ajunge la 82% din înălțime: sub descrierea aplicației |
| alin_vlad3 la 1 s | „din lemn” (script verde pe lemn deschis): contrast 1,4:1; un rând de 2,0% |
| alin_vlad3 la 20 s | fața 11% din înălțime; subtitrarea albă pe pulover deschis: 2,9:1 |
| iman_r3 la 2,9 s | eticheta de sus la 6% din înălțime (sub bara aplicației), 1,8% înaltă |
| alin_7486 la 3,5 s (cartonaș galben) | două rânduri, contrast 4,5:1 și 3,6:1: în regulă |

## Cum măsoară `frame_check` textul
Randează același cadru de două ori (cu și fără blocuri, grafice, subtitrări, texte) și ia diferența: nu are
nevoie de OCR, deci prinde și scriptul, și textul pe fundal agitat. Capcane rezolvate la prima rulare: zgomotul de
compresie dădea „rânduri” peste tot (pragul urcă acum cu mediana diferenței); vigneta unui cartonaș pe tot
ecranul era luată drept litere (se iau doar pixelii care se abat mult de la culoarea panoului); diacriticele și
umbrele ieșeau ca rânduri de 0,8% (se lipesc de rândul lor).
