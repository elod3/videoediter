# Teoria sunetului, pe larg

## Benzile de frecvență și cum sună

| bandă | ce e acolo | prea mult | prea puțin |
|---|---|---|---|
| 20-60 Hz (sub) | se simte, nu se aude; sub-drop, cutremur | bubuit, consumă headroom, dispare pe telefon | n-are greutate pe căști |
| 60-250 Hz (bass) | greutatea vocii masculine, thump-ul, kick-ul | „bubuie”, maschează vocea (upward spread) | subțire, ieftin |
| 250-500 Hz | corpul vocii și al muzicii | **noroi**: totul sună înfundat, „de cutie” | gol |
| 500 Hz-2 kHz | corpul vocii, nazalitatea (500-1,2 kHz) | nazal, „de telefon” | departe |
| 2-5 kHz | **prezența, consoanele**: inteligibilitatea; urechea e cea mai sensibilă aici | strident, obositor | nu se înțelege |
| 5-10 kHz | sibilanța (s, ș, ț), claritatea | ascuțit, „sss” | înfundat |
| 10-20 kHz | aerul, sclipirea | sticlos | lipsit de viață |

Regula de mix: **tai mai mult decât ridici**. Ca vocea să se audă peste muzică, nu ridici vocea pe 3 kHz: tai muzica
pe 2-5 kHz cât vorbește omul (ducking pe bandă) sau o cobori întreagă.

## Mascarea în practică

| situație | ce se întâmplă | ce faci |
|---|---|---|
| bass_drop / impact pe o frază | bassul maschează în sus, se pierd consoanele | impactul în pauza dinainte; sau impact scurt, fără coadă joasă |
| impact exact pe primul cuvânt | forward masking ~100 ms: prima silabă dispare | vorba începe la ≥ 0,15 s după atacul impactului |
| whoosh lung peste o frază | zgomotul alb acoperă sibilanța și prezența | whoosh-ul se termină pe tăietură; vârful pe tăietură |
| muzică cu voce (versuri) sub vorbire | două straturi „codate”: creierul încearcă să le decodeze pe amândouă | muzică instrumentală sub vorbire; versurile doar în pauze |
| riser care urcă spre 5-10 kHz peste voce | concurează exact cu consoanele | riserul se termină înainte de frază sau stă în pauză |

## Rețete de efecte (2-3 straturi)

| eveniment | atac (10-30 ms) | corp (50-300 ms) | coadă |
|---|---|---|---|
| cifră / element numărat (Iman) | click scurt, 2-4 kHz | thump 50-120 Hz, frecvența coboară | aproape nimic |
| intrare în scenă pe tot ecranul | — | whoosh cu vârful pe tăietură | reverb scurt; apoi muzica urcă |
| titlu mare / reveal | crack sau snap | impact cu bass | coadă de reverb 0,8-1,5 s, în pauză |
| card / element mic | pop sau tick | — | — |
| tranziție whip | — | swipe / whoosh scurt, 0,15-0,25 s | — |
| final de video | — | ding sau acord | coada piesei (backtiming) |

## Sincronizare: unde cade sunetul

| ce | unde | de ce |
|---|---|---|
| impact | cadrul în care elementul devine lizibil (sfârșitul intrării) | synchresis: lovitura „lipește” de momentul în care vezi |
| whoosh | începe cu 0,1-0,2 s înainte de mișcare, vârful pe mișcarea cea mai rapidă / tăietură | anticipează; urechea pregătește ochiul |
| pop | primul cadru al apariției | elementul mic n-are anticipare |
| ding | cifra finală, după ce s-a oprit | răsplată |
| riser | se termină exact pe payoff, nu după | tensiune → eliberare |
| J-cut | sunetul scenei noi cu 0,2-1 s înainte de imagine | ochiul urmează urechea |
| L-cut | sunetul scenei vechi continuă 0,2-1 s peste imaginea nouă | reacția peste vorbă, continuitate |

## Dinamica: liniștea e un instrument

- **Liniștea dinainte** face lovitura mai mare decât orice limitator: 0,3-0,8 s fără muzică înainte de reveal.
- **Muzica scoasă pe o frază** (nu coborâtă) atrage atenția pe frază: „asta contează”.
- Un clip cu muzica la același nivel tot timpul nu are niciun moment important. Schimbă ceva (nivelul, banda,
  densitatea) la fiecare întorsătură a poveștii: setup, problemă, payoff.

## Loudness, pe scurt

- **LUFS integrat**: media percepută pe tot clipul (ITU-R BS.1770). Platformele aduc tot la ținta lor: un clip
  mixat mai tare e doar coborât, deci comprimarea agresivă nu câștigă nimic, doar pierde dinamica.
- **True peak**: vârful real după conversia la analog; peste −1 dBTP apare distorsiunea la codare (AAC/Opus).
- **LRA** (loudness range): cât variază tăria. Dialog ≤ 10 LU (Netflix); pe reel, mai strâns.
- **Dialog-gated**: măsurătoarea doar pe porțiunile cu voce (Netflix); vocea e cea care trebuie să fie constantă
  între titluri, nu exploziile.

## Exerciții pentru ureche

1. Ascultă un clip de-al lui Iman fără imagine. Numără de câte ori se schimbă ceva în sunet (nivel, bandă,
   densitate) pe minut. Apoi un clip al tău.
2. Pune un pop pe un card, apoi un thump pe același card. Uită-te la card, nu la timeline: care pare mai
   important? Așa simți synchresis-ul.
3. Mută un impact cu 0,1 s mai târziu peste primul cuvânt al unei fraze. Ascultă dacă se mai înțelege silaba.
4. Ascultă mixul pe difuzorul laptopului la volum mic: ce dispare?
