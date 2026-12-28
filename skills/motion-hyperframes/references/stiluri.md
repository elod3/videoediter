# Stiluri de ilustrație din cod

Văzute în reel-urile alese de Előd (25 dec 2026): „17 Claude animation styles” (Oleg Bilozor), „9 Claude animation
styles” (Karam Mahaan). Coloana „cum” e planul nostru, nu codul lor; un stil e gata abia după ce l-ai văzut pe cadre.

| stil | motor | cum |
|---|---|---|
| planșă tehnică (blueprint) | hf_script | fond albastru, grilă, linii cu DrawSVG, cote care se scriu; **primul de încercat la arhitectură** |
| caiet / schiță | hf_script | SVG cu linie tremurată (2-3 variante schimbate la 8 cadre/s), Caveat, foaie cu linii |
| tablă albă | hf_script | linii DrawSVG în ordinea vorbirii, culoare hașurată după contur |
| decupaje de hârtie | hf_script | straturi SVG cu umbră proprie, paralaxă mică, textură de hârtie fotografiată |
| teatru de umbre | hf_script | siluete pe pergament luminat din spate, articulații rotite din pivot, tije |
| gravură japoneză | hf_script | 3 culori, hașuri groase, margine de tipar |
| benzi desenate | hf_script | panouri tăiate oblic, raster de puncte, contur gros |
| desen vechi (rubber hose) | hf_script | alb-negru, membre ca tuburi, granulație, 12 cadre/s |
| pixel art, pixel întunecat | hf_script | canvas la 1/6 din mărime, mărit cu `image-rendering: pixelated`, paletă de 16 culori |
| infografic plat cu lumină | hf_script | forme SVG, raze rotite, o singură sursă de lumină |
| hartă în relief | hf_script (three.js) | plan cu înălțimi, traseu care crește, etichete 2D |
| low-poly | gd_script | mesh-uri simple, umbrire pe fețe, lumină `sunset` |
| voxel | gd_script | MultiMesh de cuburi, colț de cameră izometric |
| low-poly neon | gd_script | materiale emisive, glow în `env` |
| scenă pixelată cu 3D (HD-2D) | gd_script | sprite-uri în scenă 3D, lumini calde, ploaie |
| origami | gd_script sau bl_script | fețe plate, pliuri cu unghi, hârtie colorată |
| diorama de carton, plastilină, pâslă | bl_script | cer material adevărat și DOF; 12 cadre/s pentru stop-motion |

## Din celelalte cinci reel-uri

- **Cuvinte îndoite pe un cerc în jurul persoanei**, un singur cuvânt colorat pe frază, blur pe intrare
  (reel „Claude edits are complete garbage”): avem `orbit_words`, plus `behind=true` pentru cele din spate.
- **Capturi și comentarii prinse de cameră**, nu lipite pe ecran: `track_point` + `image_card` cu `track`.
- **Lumină schimbată în toată camera** pe un cuvânt, cu trecere în diagonală (Shaan Johari): nu avem încă; cere fundal
  înlocuit pe masca persoanei.
- **Podcast ca piesă de motion** (F X J): fundal mutat între filmare, alb și negru; accent unic turcoaz; serif italic pe
  cuvântul-cheie; persoana decupată alb-negru. Se face cu `behind`, `scene_card`, `float_cards`.
- **Formatul „ce am filmat / ce a ieșit”** cu timeline-ul dedesubt: bun pentru reclama agenției, cu timeline-ul real
  al proiectului.
