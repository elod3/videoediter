# Măsurat (14 nov 2026)

## Fața în 23 de reels vorbite (din cele 60 din feed)
YuNet pe 6 cadre din fiecare reel; intră reelurile cu fața găsită în cel puțin 3 cadre și mai mare de 6% din
înălțime. Linia ochilor = media celor doi ochi (reperele YuNet). Limite: 23 de clipuri, feed personalizat.

| ce | rezultat |
|---|---|
| linia ochilor, de sus | mediana 47%, jumătate între 40% și 63% |
| la reels cu ≥ 5.000 de like-uri (n = 6) | mediana 42% (39-57%) |
| la reels sub 5.000 (n = 17) | mediana 49% (44-64%) |
| fața pe orizontală | mediana 50%; 17 din 23 între 40% și 60% |
| înălțimea feței, din cadru | mediana 21%, jumătate între 12% și 31% |

Praguri puse în `framecheck.py`: ochii între 28% și 60% pe vertical (în afara lor P2; peste 72% P1), 24-45% pe
orizontal; fața sub 12% din înălțime pe un vertical = P2.

## Proiectele noastre, cu `frame_check`
| cadru | ce a găsit |
|---|---|
| alin_7486 (telefon, afară) | fața 33-37%, ochii la 35-36%: în regulă |
| alin_vlad3 (doi oameni, plan larg) | fața 9-11% din înălțime: nu se vede expresia |
| iman_r3 | ochii la 23-24% de sus: fața lipită de marginea de sus, cu eticheta de text deasupra ei |
