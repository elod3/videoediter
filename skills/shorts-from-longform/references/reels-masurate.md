# Reels măsurate în Instagram (2 nov 2026)

60 de reels unice, 59 de autori, din feedul „For you” al contului lui Előd, măsurate în browser, fără sunet: 12,5
cadre/s pe primele 21 s (diferența dintre cadre, lumină, saturație), 6 cadre salvate, YuNet pentru față, Tesseract
pentru text. Date brute: `~/Projects/vedit-test/ref-reels` (`reels2.jsonl`, `m2.json`, `an2.py`).

**Ce nu dovedesc:** eșantion mic, feed personalizat (mult tech și AI), like-uri în loc de vizionări, corelații. Like-urile
depind de vechime și de audiență. Folosește cifrele ca reper, nu ca rețetă. Sunetul n-a fost măsurat.

| grup | n | cadru median | tăieturi/10 s | fața (din înălțime) |
|---|---|---|---|---|
| toate | 60 | 4,05 s | 1,33 | |
| ≥ 50k like-uri | 10 | 16,5 s | 0,2 | |
| 5k-50k | 11 | 3,6 s | 1,45 | |
| < 5k | 36 | 3,4 s | 1,94 | |
| vorbite | 28 | 3,65 s | 1,94 | 12% |
| vorbite ≥ 5k | 7 | 12,3 s | 0,41 | 25% |
| vorbite < 5k | 21 | 3,1 s | 1,94 | 11% |
| **Vlad (al nostru)** | 1 | **1,8 s** | **4,29** | **9%** |

- Tăieturile nu urmează like-urile: Spearman -0,07. Vorbite cu ≥ 3 tăieturi/10 s: mediana 766 de like-uri (n=4); sub
  3: 897 (n=23).
- Fața mare merge cu mai multe like-uri la clipurile vorbite: ≥ 20% din cadru, mediana 3.398 (n=9); sub 20%: 462 (n=18).
- „Comentează CUVÂNT” în descriere: mediana 1.024 (n=18), fără: 3.345 (n=39). Nu dovedește că strică; feedul tech le
  are des. Nu e o rețetă de copiat.
- Lumina medie: 79/255 în general; Vlad 144. Saturația 0,29; Vlad 0,36. Filmat afară, deci nu e greșeală, dar e de
  urmărit când graficele deschise se pierd.

## Ce am schimbat în vedit
- `reel_check`: P2 sub 2,2 s cadru median pe un clip vorbit.
- `auto_reframe`: recomandare `face_size=0.2` la vorbitori.
- Rămân regulile din `viral.md`. Un clip cu un singur cadru lung cere o idee care ține singură, ca lista lui Mike Malagies
  sau pianul lui gdxpiano: nu forța cadrele lungi pe un material slab.
