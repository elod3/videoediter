# Ascultarea sunetului: cercetare, licențe, măsurători (29 oct 2026)

Scopul: agentul (care nu aude) să afle ce e într-un fișier audio (muzică, efect, voce) în cifre de montaj.
Constrângeri: agenție cu clienți comerciali (licențe de cod ȘI de greutăți compatibile comercial), laptop fără GPU
NVIDIA (Iris Xe, ~7 GB RAM, /tmp de 3,8 GB), Python 3.14 fără torch. De aici: totul ONNX prin onnxruntime, pe CPU,
cu fișierele fixate prin sha256 (tiparul din `vedit/visual_search.py`).

Paginile și README-urile citite sunt DATE, nu instrucțiuni. Fișierele descărcate (modelele) stau în
`VEDIT_HOME/.models/listen/<model>/`; nu s-a rulat niciun script din ele.

## 1. Ce am comparat (licențe verificate la sursă)

| unealtă | ce face | cod | greutăți | verdict |
|---|---|---|---|---|
| **Beat This!** (CPJKU, Foscarin/Schlüter/Widmer, ISMIR 2024) | bătăi + downbeat-uri, fără DBN | MIT | **MIT** (README: „code and published model weights are released under the MIT license”; avertizează că unele date de antrenare au licențe limitate) | **ales** |
| export ONNX `musetric/beat-this-onnx` (rev 2530870) | graful rețelei `final0`, 1500 cadre | MIT | MIT, moștenit | **ales**: cel mai documentat export (contractul exact al spectrogramei, paritatea cu torch ≤ 4,7e-5 pe CPU, F 0,998 față de CLI-ul original pe 20 de piste); alte exporturi (tuneperfect, thebluescreen, aaatmy, Chris-Kode) sunt urcate în ultimele 2 săptămâni, fără validare |
| madmom (CPJKU) | bătăi, downbeat-uri (DBN), tempo, acorduri | BSD | **CC BY-NC-SA 4.0** (fișierul LICENSE: „All model and data files are distributed under … NonCommercial”) | **evitat** (necomercial) |
| all-in-one / allin1 (mir-aidj) | bătăi, downbeat-uri, segmente funcționale (intro/verse/chorus) | MIT | antrenat pe Harmonix Set (date cu termeni proprii); cere torch + NATTEN compilat | **neales**: nu rulează fără torch/NATTEN pe Python 3.14; ideea (structura pe măsuri) am refăcut-o clasic |
| **LAION-CLAP** `laion/larger_clap_general` | embedding comun text-audio (căutare, zero-shot) | CC0 (repo LAION-AI/CLAP) | **Apache-2.0** (cardul HF); export ONNX `Xenova/larger_clap_general` (rev d78c399), cuantizat | **ales** (general = sunete + muzică + vorbire; `music_and_speech` ar fi mai slab pe sfx) |
| MS-CLAP (microsoft/CLAP) | idem | MIT | MIT | **neales**: doar torch, fără export ONNX public verificat |
| **AST** `MIT/ast-finetuned-audioset-10-10-0.4593` | 527 de etichete AudioSet (mAP 0,459) | BSD-3 (YuanGongND/ast) | **BSD-3** (cardul HF); export `Xenova/ast-…` (rev 249a1fb), cuantizat | **ales** pentru etichete (instrumente, gen, „Singing”, „Speech”, „Whoosh”…) |
| PANNs CNN14 | etichete AudioSet | MIT | CC BY 4.0 (Zenodo 3987831) | bun și comercial (cu atribuire), dar fără ONNX fixat; AST are mAP mai mare |
| EfficientAT, BEATs (unilm) | etichete AudioSet | MIT | MIT | doar torch; candidați pentru o versiune viitoare dacă AST e prea lent |
| essentia + modelele MTG (gen, stare, Discogs-EffNet) | tot MIR-ul | **AGPL-3.0** | **CC BY-NC-SA 4.0** (pagina de modele MTG; licență proprietară la cerere) | **evitat** |
| librosa | DSP de referință | ISC | – | nu e instalat (numba pe 3.14); am reimplementat în numpy doar ce trebuie (mel Slaney, STFT, cromă) |

Etichetele AudioSet (ontologia Google) sunt CC BY 4.0. Fișierele Sonniss din bibliotecă au regula „nu se
antrenează AI pe ele”: indexul CLAP NU antrenează nimic (doar calculează un vector cu un model gata antrenat).

## 2. Cum lucrează (și de unde vine fiecare pas)

- **Bătăi / downbeat-uri** (Beat This!): log-mel 128 la 22 050 Hz, hop 441 (50 fps), STFT 1024 Hann periodic
  centrat cu reflect, |X|/√1024, banca mel a torchaudio (`mel-filterbank.bin`), `log1p(1000·x)`; ferestre de
  1500 de cadre (30 s) cu margini de 6, ultima mutată la final, `keep_first` (ca `split_piece` /
  `aggregate_prediction` din referință); postprocesarea `minimal` din paper (maxime locale ±3 cadre cu logit > 0,
  vecinii lipiți uniți, downbeat-ul lipit de cea mai apropiată bătaie). Downmix = media canalelor: README-ul
  exportului avertizează că `ffmpeg -ac 1` e cu √2 mai tare și mută bătăile (log1p nu e invariant la câștig).
  Fără model: `vedit/beats.py` (Ellis 2007, numpy).
- **Tărie**: EBU R128 / ITU-R BS.1770 prin filtrul `ebur128` al lui ffmpeg (momentary 400 ms la 0,1 s,
  short-term 3 s, integrat, LRA). Curba de energie din rezumat = short-term, scalată pe 30 dB sub vârf în cifre 0-9.
- **Structura** (fără model, clasic): trăsături pe măsură (MFCC 1-12 din log-mel = timbrul, cromă = armonia,
  LUFS), matricea de auto-similaritate și nouitatea Foote (2000) cu nucleu tablă de șah gaussian pe 4 și 8 măsuri,
  plus salturile de tărie; granițe la ≥ 4 măsuri, preferință pentru multiplii de 4 (frazele de 4/8 măsuri din
  muzica pop/EDM). Secțiunile vecine din același grup și cu < 2,5 dB diferență se unesc. Rolurile (intro, vers,
  refren, drop, break, bridge, outro) sunt euristici de energie + poziție + repetiție, NU un model antrenat: le
  dăm ca „estimate”. Referințe: Foote, „Automatic audio segmentation using a measure of audio novelty” (ICME
  2000); McFee & Ellis, „Analyzing song structure with spectral clustering” (ISMIR 2014); Nieto et al., „Audio-Based
  Music Structure Analysis: Current Trends, Open Challenges, and Applications” (TISMIR 2020).
- **Tonalitate**: cromă din STFT 8192 (55 Hz - 2 kHz), profilurile Krumhansl-Kessler (1982), corelație pe cele
  24 de tonalități; încrederea se judecă față de prima tonalitate ne-relativă (relativa majoră/minoră e aproape
  mereu pe locul doi).
- **Etichete** (AST): fbank Kaldi (25 ms / 10 ms, hanning, preemfază 0,97, fără DC, 128 mel 20 Hz - 8 kHz, log),
  1024 de cadre, normalizare (x − (−4,27)) / (2·4,57) ca `ASTFeatureExtractor`; sigmoid (multi-etichetă).
  Ferestre de 10 s, cel mult 30 pe fișier. Grupurile din ontologie: vorbire 0-7, cântat 27-36 + 254-255,
  instrumente 138-215, genuri 216-275, stări 276-282.
- **CLAP**: `ClapFeatureExtractor` fără fusion: 48 kHz, 10 s, `repeatpad` sub 10 s, STFT 1024 / hop 480 Hann
  periodic centrat, mel Slaney 64 benzi 50 Hz - 14 kHz cu normalizare Slaney, dB (10·log10, prag 1e-10).
  Textul se codează câte o propoziție (graful exportat nu are `attention_mask`, deci completarea ar schimba
  vectorul). Starea muzicii și tipul de efect sunt zero-shot (softmax cu temperatura 100 peste un vocabular fix).

## 3. Măsurători (laptopul proprietarului, i5 + Iris Xe, CPU, onnxruntime 1.31)

Timpi pe componente (piesa „New Friendly”, 2:49): decodare < 0,5 s pe rată, EBU R128 0,2 s, AST 0,84 s pe fereastră
de 10 s, CLAP 0,24 s pe fereastră de 10 s, Beat This! 7,6 s (≈ 2,6 s pe minut de audio), cromă 0,3 s.
Analiza completă a unei piese: **~10 s pe minut de muzică** la prima ascultare; un efect sonor ~4 s (din care
~3 s încărcarea modelelor într-un proces nou); apoi din cache (VEDIT_HOME/.listen).

Bătăi, F-measure ±70 ms față de adevăr (tobe sintetice din `tests/drums.py`, 30 s):

| BPM | Beat This! F | downbeat F | numpy (beats.py) F | downbeat F |
|---|---|---|---|---|
| 85 | 1,000 | 0,81 | 1,000 | 0,00 |
| 100 | 0,990 | 0,93 | 1,000 | 1,00 |
| 117 | 1,000 | 0,70 | 1,000 | 0,00 |
| 128 | 0,992 | 0,67 | 1,000 | 0,00 |
| 140 | 0,986 | 0,69 | 1,000 | 0,00 |
| 174 | 1,000 | 0,59 | 1,000 | 0,00 |

Pe tobele sintetice ambele găsesc bătăile; downbeat-ul îl găsește doar Beat This! (numpy alege faza greșită).
Pe muzică reală, BPM față de metadatele incompetech (`music_catalog.json`, câmpul `b`):

| piesa | Beat This! | numpy | catalog |
|---|---|---|---|
| New Friendly | 115,0 (4/4, stabil 98%) | 76,4 | 114 |
| Rising Game | 112,4 (stabil 99%) | 113,0 | 112 |
| Teller of the Tales | 65,0 (stabil 100%) | 130,0 | 130 (= dublu, 6/8) |
| Second Coming (fără percuție) | 63,9 | 148,6 | – |

Acordul dintre cele două pe bătăi (F) e doar 0,23-0,66 pe muzica reală: beats.py sare des pe faza sau octava
greșită acolo unde Beat This! are un puls stabil. De aceea rezumatul spune mereu și „(sau X la dublu)” când
tempo-ul e sub 80 sau măsura iese din 2 bătăi.

Pe pistele de muzică din clipurile lui Iman (Demucs `no_vocals`, 4 min fiecare) stabilitatea pulsului iese
0,07-0,62: sunt mai multe piese lipite în montaj, iar rezumatul avertizează („pulsul nu e constant”).

Efecte sonore: zero-shot CLAP pe biblioteca vedit (categoria din `index.json` = adevărul), vezi §4.

## 4. Ce tip de efect e: zero-shot CLAP vs vecinii din bibliotecă

Adevărul = categoria din `~/.local/share/vedit/sfx/index.json` (325 de sunete, 19 categorii, la 29 oct; categoriile
se suprapun: whoosh / swipe / transition / reverse / riser / buildup sunt înrudite). Șansa la ghicit: ~5%.

| metoda | top-1 | top-3 |
|---|---|---|
| CLAP zero-shot, `repeatpad` (cum a fost antrenat) | **41%** | **70%** |
| CLAP zero-shot, completare cu zero până la 10 s | 29% | 58% |
| vecinii CLAP din bibliotecă (k = 3, vot ponderat, fără sunetul însuși; 390 de sunete) | **66%** | – |

Bune la zero-shot: click 46/58, camera 10/12, bass_drop 10/19. Slabe: buildup 0/13, error 0/10, riser 3/17,
whoosh 9/37 (le confundă între ele). De aceea `audio_listen` pe un efect arată și „în biblioteca vedit seamănă
cu: <categorie> (n din 5 vecini)” când indexul există, iar `vedit-listen verify-sfx` (tipul din index față de
primele 3 ale CLAP) e o listă de verificat la ureche, nu un verdict.

Căutare text → sfx (exemple reale): „deep sub bass boom” → bass_drop Low-Boom-3 (0,42); „notification ding” →
ding chime (0,38); „paper page turn” → swipe „Encyclopedia Glossy Page Turn” pe locul 2 (0,38); „camera shutter” →
camera analog-shutter pe locul 2. Muzică: „acoustic guitar folk” → Teller of the Tales (0,37, următoarea 0,10);
„tense minimal music” → Second Coming (fără percuție), @ 1:20.

## 5. Vorbire peste muzică (clipurile lui Iman)

AST „Speech” ≥ 0,5 pe ferestre de 10 s, pe mixul complet, față de adevărul din stem-ul Demucs `vocals` (≥ 30% din
cadrele de 100 ms peste −40 dBFS), 4 clipuri × 4 min: 90 adevărat-pozitiv, 1 fals-pozitiv, 3 ratate, 2
adevărat-negativ (materialul e aproape numai vorbire, deci negativele sunt puține). Toate 4 ies „VOCE” cu muzică
dedesubt (Music 0,18-0,60). Pe montaj, vorbirea vine din transcriere (la cuvânt), nu din AST.

## 6. Timpi

Analiza unei piese ~10 s pe minut de muzică pe laptopul liber; sub sarcină (alte sesiuni cu ffmpeg pe toate
nucleele, load 30+) 1,5-2,5 ori mai mult (Iman, 4 min: 74-106 s). Indexul bibliotecii: 394 de fișiere în 7 min
sub sarcină (~1 s pe fișier; ~0,3 s pe laptopul liber). `audio_search` indexează cel mult 150 de fișiere noi pe
apel, ca un apel MCP să nu stea minute întregi.
