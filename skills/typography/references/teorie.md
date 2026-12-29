# Teoria, pe larg

## De unde vine pragul de mărime
Legge & Bigelow, „Does print size matter for reading?” (Journal of Vision, 2011) adună datele din știința
vederii și le compară cu ce au ales tipografii timp de cinci secole:
- intervalul fluent: x-înălțime între 0,2° și 2° (un factor de 10). La 40 cm: 1,4 mm (4 pt) până la 14 mm (40 pt);
- „critical print size” (cea mai mică literă citită la viteză maximă): ~0,2°, între 0,15° și 0,3° după om, font și
  metodă; Chung et al. 1998: 0,17° în medie. E de cel puțin două ori mai mare decât limita de acuitate (5 minute
  de arc), sub care citirea devine „chinuită și inutil de lentă”;
- peste interval, viteza scade lin, cam de la 2°;
- ce au ales tipografii: ziarele moderne au x-înălțimea 0,23° (0,20-0,26°), romanele 0,24°. Adică textul curent
  stă chiar deasupra pragului, nu la mijlocul intervalului.

Calculul pentru telefon: un clip 9:16 pe un ecran de ~6,1" are ~13,5 cm înălțime; la 30 cm asta e ~25°. Pragul de
0,2° = 0,8% din înălțime pentru x-înălțime. Rândul măsurat de `frame_check` (de la vârful majusculelor la coada
literelor) e de ~1,8-2× x-înălțimea, deci pragul devine ~1,5% din înălțimea cadrului. Textul în mișcare, citit
într-o secundă, are nevoie de rezervă: de aceea P2 până la 2,2% și recomandarea de 3% pentru orice trebuie citit.

Calculul presupune vedere normală și telefonul la 30 cm. Mulți îl țin mai departe sau au vederea mai slabă:
încă un motiv să nu lucrezi la prag.

## Spațierea și greutatea
Aceeași linie de cercetare (Legge și colegii) arată că spațierea mai largă ajută la mărimi mici, iar la cititorii
în vârstă ajută literele mai late și mai groase. De aici: etichetele mici se spațiază și se pun într-o greutate
medie sau groasă, nu „light”.

## Contrastul
WCAG 2.2, criteriul 1.4.3: raport de luminanță de cel puțin 4,5:1 pentru text și 3:1 pentru text mare (peste
~18 pt sau 14 pt bold). Raportul e (L1 + 0,05) / (L2 + 0,05), cu L = luminanța relativă pe sRGB liniarizat.
`frame_check` calculează exact asta, între literele unui rând și ce e imediat în jurul lor (sau restul panoului,
dacă textul stă pe un panou plin).

## Viteza de citire
Netflix (Timed Text Style Guide): 20 de caractere/s la adulți, 17 la copii; 42 de caractere pe rând, 2 rânduri;
minimum 5/6 s pe ecran. BBC: 160-180 de cuvinte pe minut. Sunt reguli pentru subtitrări citite în timp ce asculți;
textul care nu e rostit se citește mai încet.

## Ce NU știm
- Nu există un studiu controlat despre mărimea textului pe Reels / TikTok. Pragurile de aici vin din știința
  cititului și din ce am măsurat în feed, nu dintr-un test A/B.
- Zonele sigure oficiale: Meta le publică pentru reclame (pagina „About text overlays and the safe zone for
  Stories and Reels ads”, pe care n-am putut-o citi direct); pentru postările organice nu există o specificație.
