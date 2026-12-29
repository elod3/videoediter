# Ce face un short să circule (cercetare, 2 nov 2026)

Scopul: din orice filmare (interviu, vlog de șantier, podcast) un clip care trece de primele secunde și e trimis
mai departe. Separ ce spun platformele de ce spun vânzătorii de unelte.

## Ce spun platformele (primar sau aproape)
- **Instagram (Adam Mosseri, ian. 2025):** cele trei semnale cu cea mai mare greutate sunt timpul de vizionare,
  like-urile și trimiterile; în statistici se urmăresc *average watch time*, *likes per reach* și **sends per
  reach**. Trimiterea în DM e semnalul pentru oamenii care nu te urmăresc. (Citat preluat de Social Media Today:
  https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/)
- **Instagram, originalitate (Mosseri, 2022):** reposturile cu watermark de pe alte aplicații nu ajung în
  recomandări; montajul făcut în afara aplicației nu e penalizat; logo-ul propriu nu scade reach-ul.
  https://www.engadget.com/instagrams-algorithm-overhaul-will-reward-original-content-and-penalize-aggregators-130018977.html
  https://www.socialmediatoday.com/news/instagram-clarifies-including-your-own-logo-on-a-reel-is-ok/730852
- **YouTube Shorts:** metrica „viewed vs swiped away” (câți au rămas în loc să dea mai departe) există în Studio;
  pagina oficială n-am deschis-o, pragurile de 70-80% din ghiduri NU sunt oficiale.
- **TikTok:** n-am găsit ghid oficial cu cifre despre primele secunde; tot ce circulă (70-85% reținere la 3 s,
  „decizia în 0,9 s”) vine de la vânzători. Bucla automată e reală: clipul se reia singur, deci finalul care
  curge în început se vede ca a doua vizionare.
- **Documentul de producție MrBeast (scurs 2024, neconfirmat oficial):** cei mai mulți pleacă în primul minut;
  echipa pune „re-engagement” la intervale fixe; metricile urmărite sunt CTR, durata medie, procentul mediu.
  https://www.alexanderjarvis.com/memo-how-to-succeed-in-mrbeast-production/

## Ce spun studiile
- CHI 2026 (TikTok): conținutul video adaugă doar o parte *limitată* la predicția comportamentului de vizionare;
  contextul (cui îi e arătat) cântărește mult. Deci montajul nu garantează viralul, doar nu-l strică.
  https://dprg.cs.uiuc.edu/data/files/2026/TikTok-CHI2026.pdf
- J. Business Research 2025 (reclame TikTok): exprimarea colocvială, cadența, coloritul și proeminența vizuală
  corelează cu implicarea. https://www.sciencedirect.com/science/article/abs/pii/S0148296325004850
- Socialinsider 2024 (secundar): completare ~92% sub 15 s, ~84% la 16-30 s, ~68% la 31-60 s.

## Ce înseamnă pentru vedit (regulile aplicate în SKILL.md)
1. **Alege subiectul după „aș trimite asta cuiva?”**: un preț, o cifră care contrazice așteptarea, un sfat
   practic, o întrebare pe care o are oricine („nu ți-e frică de rozătoare?”). Definițiile și introducerile nu
   se trimit (vezi Alin AGERPRES: clipul începea cu „pe piață sunt mai multe standarde” și n-a mers).
2. **Prima secundă = întrebarea sau cifra**, cu text mare deja pe ecran din cadrul 0 (nu fade de la negru).
3. **20-40 s.** Fiecare fragment se taie pe pauză, dar cu cuvântul de la margine întreg (`captions_add` îl
   păstrează acum chiar dacă Whisper i-a lipit liniștea).
4. **Fețe aproape.** Pe telefon fața vorbitorului la ~20-25% din înălțime dacă poți, măcar 12%; filmarea deja
   verticală are nevoie de `auto_reframe(face_size=0.2)`. Măsurătorile: `reels-masurate.md`.
5. **Un singur stil de cifră** pe tot clipul (`reel_check` îl cere), pe fundal deschis cerneala devine închisă
   singură în stilurile fără panouri.
6. **Final care se leagă de început**: ultima frază scurtă și pozitivă („aș recomanda”) urmată de reluarea
   întrebării din primul cadru; nu CTA generic.
7. **Fără watermark străin**, muzica cu licență și creditul în descriere.

## Măsurat pe Vlad (2 nov 2026)
Clipul vechi: 90 s, două persoane în plan larg tot timpul, subtitrare pe piept. Cel nou: 38 s, 16 fragmente,
fețele de la ~6% la ~12-13% din cadru, 4 cifre (25.000 €, 3 zile, 6 tone, 0,6 mm), QA fără probleme, -14 LUFS.
Cifrele de reținere reale vin abia după postare (`perf_record`).
