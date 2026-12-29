# Standardele de subtitrare (cercetare, 2 nov 2026)

Pentru fișierele SRT/VTT încărcate lângă video (YouTube, LinkedIn, Vimeo, TV), nu pentru textul ars pe reel.

## Netflix — sursa primară, cifrele pe care le aplică `vedit/subtitles.py`
- English (USA) Timed Text Style Guide: max **42 caractere pe rând**, max **2 rânduri**; viteză max
  **20 caractere/s** la adulți, **17** la copii; rând unic dacă încape; la două rânduri forma de piramidă
  (jos mai lung), fără unul-două cuvinte singure sus; ruperea după punctuație, înainte de conjuncții și
  prepoziții; nu se despart articolul de substantiv, prenumele de nume, verbul de pronume/auxiliar/negație.
  https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
- General Requirements: durata minimă **5/6 s** (20 de cadre la 24 fps), maximă **7 s**.
  https://backlothelp.netflix.com/hc/en-us/articles/215758617
- Subtitle Timing Guidelines: pauza minimă **2 cadre** la orice fps; intrarea care cade în 0,5 s după o
  tăietură se mută pe tăietură; ieșirea care cade în 0,5 s înainte de tăietură se prelungește până la ea,
  minus 2 cadre; subtitrarea poate trece peste tăietură doar dacă și vorbirea trece.
  https://backlothelp.netflix.com/hc/en-us/articles/360051554394-Timed-Text-Style-Guide-Subtitle-Timing-Guidelines

## BBC / Ofcom — doar ca verificare încrucișată
- 160–180 cuvinte/minut (~0,33–0,375 s pe cuvânt); peste 200 cuvinte/minut e greu pentru mulți
  (BBC R&D, „How fast should subtitles be?”, 2015). Ghidul BBC propriu (37 caractere, 68% din lățime) nu
  l-am putut deschide direct: cifrele vin din surse secundare, deci nu le aplicăm.

## Subtitrările arse pe reel (2-3 cuvinte)
- Nu există studiu controlat pe Reels/TikTok pentru mărimea bucăților; vânzătorii de unelte zic 2-5 cuvinte.
  Singurul studiu evaluat (NSF, spectatori surzi și hipoacuzici) arată preferință pentru rânduri de 6-12
  cuvinte față de un cuvânt, la conținut lung. https://par.nsf.gov/servlets/purl/10253921
- De aceea `check_onscreen` prinde doar ce e clar greșit: sub 0,2 s pe ecran, peste 84 de caractere
  deodată, peste 30 de caractere/s.

## Ce înseamnă în practică
Bucățile de pe reel, puse direct în SRT, pică regula: în proiectul Alin (interviu AGERPRES, 33 s) 36 de
probleme. Refăcute din cuvinte: 7 subtitrări, 0 probleme, 11–20 caractere/s.
