---
name: motion-effectcraft
description: Motion graphics de nivel After Effects în vedit, prin EffectCraft (clona open-source de AE): blocurile ae_* (rețete gata: title_3d, kinetic, counter, burst, sweep_title, lower_third) și ae_script (cod JSX scris de agent în modelul de obiecte AE: text animators pe literă, 3D cu cameră și lumini, motion blur real, shape layers cu trim paths și repeater, expresii, 307 efecte). Folosește-l ORI DE CÂTE ORI pui motion graphics într-un video vedit, când cineva zice „After Effects”, „AE”, „EffectCraft”, „animație de titlu”, „kinetic typography”, „3D”, „cameră”, „glow”, „light sweep”, „trim paths”, „particule”, „shatter”, sau când un bloc HTML nu ajunge (prea plat, prea „web”). Citește-l înainte de motion_add cu ae_*.
---

# Motion graphics cu EffectCraft

vedit are **două motoare** de motion. Amândouă randează PNG-uri cu alfa, intră în același cache, stau peste
video (sau în spatele persoanei cu `behind=true`), ocolesc fața și subtitrările, primesc sunete din `sfx_auto`.

| motor | blocuri | când |
|---|---|---|
| HTML + GSAP (Chromium) | `stack_title`, `orbit_words`, `headline`, `stat`, `bubble`, `float_cards`, `review`... | UI-uri (carduri, baloane, notificări, recenzii), grafice de date, tot ce are deja bloc bun; e mai rapid |
| **EffectCraft** (clona AE) | `ae_title_3d`, `ae_kinetic`, `ae_counter`, `ae_burst`, `ae_sweep_title`, `ae_lower_third`, **`ae_script`** | tot ce cere un motion designer adevărat: litere animate pe rând cu selectori, 3D cu cameră, motion blur real, trim paths, repeater, expresii (wiggle, loopOut), efecte (Glow, Light Sweep, Turbulent Displace, Shatter, Particle World, Echo...) |

Regula: **începe cu o rețetă `ae_*`**; scrie `ae_script` când ideea scenei nu încape în nicio rețetă. Nu
rescrie în `ae_script` ce face deja un bloc HTML bun.

Principiile de mișcare (timing, curbe, ierarhie, ritm, ce arată ieftin) sunt în skill-ul **motion-principles**.
Regulile de reel (un cuvânt uriaș pe scenă, 3 registre, sunet pe lovitură) sunt în **reels-pro**. Acest skill
spune CUM le faci în EffectCraft.

## 1. Rețetele (blocuri gata)

`motion_blocks` le listează cu parametrii exacți. Pe scurt:

| bloc | ce face | parametri-cheie |
|---|---|---|
| `ae_title_3d` | cuvântul uriaș intră literă cu literă din adânc, rotit, cu blur și motion blur; camera împinge; linie în accent | `word`*, `top`, `bottom`, `tone`, `order` left/random/center, `position`, `line` |
| `ae_kinetic` | fraza spusă, cuvânt cu cuvânt pe `times`; `emphasis` uriaș în accent pe rândul lui; stiva urcă după rândul nou | `text`*, `times`, `emphasis`, `position` |
| `ae_counter` | cifra urcă la valoarea reală (separatoare RO), prefix/sufix mai mici, bară la procente, „bate” la final | `value`*, `from`, `prefix`, `suffix`, `decimals`, `label`, `bar` |
| `ae_burst` | raze cu trim paths + inel + flash pe o lovitură | `x`, `y`, `rays`, `size`, `tone` |
| `ae_sweep_title` | cuvânt de brand: tracking care se strânge, mască moale, lumină care trece, glow discret | `word`*, `sub`, `tone` |
| `ae_lower_third` | bară în accent, panou care se deschide, nume pe litere, rol din blur | `name`*, `role`, `position` |
| `ae_phrase` | fraza în stilul Iman: cuvânt cu cuvânt pe voce, litere din blur care pornesc galbene, cuvântul *special* (între stele) în fontul special cu glow + linie; camera se retrage; vignetă în spate | `text`* (cu `*cuvânt*`), `times`, `position`, `shade`, `size` s/m/l |
| `ae_ticker` | „trenul de text” (Iman 2024): o linie fină pe toată lățimea, frazele alunecă pe ea din stânga și se împing una pe alta afară; *îngroșat* + subțire; aproape fără sunet | `phrases`* (1-5), `times`, `y`, `caps` |
| `ae_canvas` | lumea pe canvas (`look: "glass"` = carduri de sticlă cu numărul deasupra, ca în „7 Steps To UnFu*k”): 2-6 stații (poză `card1..card6` + frază, sau doar fraza) într-un spațiu 3D; camera zboară fără să se oprească, cu motion blur; pe tot ecranul | `stops`* (fraze cu `*cuvânt*`), `times` (sosirea pe fiecare stație), `path` right/down/zoomout/mixed, `bg` |

Exemple:
```
motion_add(block="ae_title_3d", start=16.85, end=19.3, params={"word":"nZEB","top":"legislația din România"}, behind=true)
motion_add(block="ae_kinetic", start=21.5, end=24.4, params={"text":"dar nu atinge standardul","emphasis":["standardul"],"times":[0.1,0.4,1.5,1.9]})
motion_add(block="ae_counter", start=11.7, end=14.1, params={"value":90,"suffix":"%","label":"mai puțină energie pe an"})
```
`times` = secunde din bloc (din `transcript_get`: momentul cuvântului minus startul blocului).
```
motion_add(block="ae_phrase", start=16.6, end=18.95, params={"text":"dar nu atinge *standardul*","times":[0.23,0.51,1.09,1.47]})
motion_add(block="ae_canvas", start=9.0, end=14.3, params={"stops":["standardul *passive house*","la noi, legislația *nZEB*"],
           "times":[0, 3.37], "path":"zoomout"}, images={"card1":"a4", "card2":"a5"})   # pozele sunt opționale
```

**Look-ul decide tot restul** (`motion_style_set(style=...)`): culorile, fontul de titlu, fontul special
(`S.font_special_ps`), al doilea accent (`S.accent2`), tempo-ul (`TEMPO`: 1 în chill, 0,55 în hyper: toate rețetele
își scurtează mișcările) și textul „la 15 cadre” (`S.posterize`). În `ae_script` folosești `phrase()` /
`phraseIn()` / `glow()` / `posterizeText()` (vezi `references/api.md`).

## 2. `ae_script`: cod propriu

```
motion_add(block="ae_script", start=t, end=t+2.5,
  params={"code": "<JSX>", "values": {"word": "PASIV"}})     # values ajung în cod ca P.word
```

Codul rulează DUPĂ biblioteca `vedit/motion/ae/_lib.jsx` (citește `references/api.md`). Ai deja:

- **date**: `W`, `H`, `FPS`, `DUR` (exact cât blocul), `U` (1% din latura mică, +20% pe vertical),
  `VERTICAL`, `P` (values), `FACE` ({x,y,w,h} 0..1 sau null), `CAPS` (centrul subtitrărilor sau null),
  `LUMA` (luminozitatea pe 3 benzi), `BEHIND`, `S` (culori `accent`/`ink`/`dark`, fonturi `font_huge_ps`,
  `font_display_ps`, `font_body_ps`, `font_script_ps`), `comp` (compoziția, fundal transparent).
- **unelte**: `text`, `fit`, `center`, `box`, `autoInk`, `reveal`, `animator`, `keys` (cu curbe),
  `tr`, `fx`, `blurIn`, `rect`, `ellipse`, `wipeLine`, `pop`, `camera`, `exitAll`, `free`, `slot`,
  `headBase`, `rgb`.
- tot modelul de obiecte After Effects: `comp.layers.addText/addShape/addSolid/addNull/addCamera/addLight`,
  `layer.property("ADBE ...")`, `setValueAtTime`, `KeyframeEase`, `expression`, `trackMatteType`,
  `precompose`, `Shape`, `TextDocument`...

Scheletul oricărui `ae_script`:
```js
// 1. elementele (text, forme), mărite cât trebuie, apoi fit() la lățime
var w = fit(text(P.word, { font: S.font_huge_ps, size: 28 * U, z3d: true }), W * 0.84);
// 2. locul: slot() alege golul liber (nu pe față, nu pe subtitrări, nu în zona UI de jos)
tr(w, "position").setValue([W / 2, slot(box(w).h, "head"), 0]);
autoInk(w);                      // text închis pe fundal luminos
// 3. mișcarea: intrare cu curba "out"/"snap", o singură idee
reveal(w, { at: 0.05, dur: 0.55, y: 8 * U, z: -500, rot: -15, ease: "snap" });
// 4. (opțional) camera și ieșirea standard
camera({ push: 200 });
exitAll();
```

## 3. Lucrul, pas cu pas

1. **Ideea scenei într-o propoziție** (ce se vede la lovitură). Fără ea, nu scrie cod.
2. Alege rețeta sau scrie codul. Pornește de la `references/cookbook.md`: fiecare bucată de acolo e
   verificată automat pe EffectCraft-ul instalat.
3. `motion_add(...)`. O eroare în cod vine cu rândul exact din codul tău și textul lui. Repar-o și adaugă din
   nou; nu ghici.
4. **Uită-te**: `motion_preview(motion_id, at)` pe 3 momente (intrarea la ~0,2 s, lovitura, înainte de ieșire).
   Se citește pe telefon? Stă departe de față și de subtitrări? Mișcarea are o singură idee?
5. `sfx_auto()` după ce blocurile sunt finale; `reel_check`.
6. Randarea: prima dată blocul se randează în EffectCraft (~2-15 s pe bloc), apoi rămâne în cache.

## 4. Capcane verificate (EffectCraft ≠ After Effects în câteva locuri)

| capcană | ce faci |
|---|---|
| Selectorul de text: grupul „Advanced” se cheamă `advanced`, cu `units` (1 % / 2 index), `basedOn` (1 caractere / 3 cuvinte), `shape` (1 pătrat, 2 rampă sus, 3 rampă jos, 4 triunghi, 5 rotund, 6 neted), `smoothness`, `easeHigh`, `easeLow`, `randomize`, `randomSeed` | `animator(l).adv.property("shape").setValue(2)`; nu `ADBE Text Range Advanced` |
| Repeater: rotația și poziția copiilor sunt `ADBE Vector Rotation` / `ADBE Vector Position` în `ADBE Vector Repeater Transform`; poziția implicită (100, 0) împrăștie copiile | pune `[0, 0]` la poziție pentru raze în cerc |
| Text cu Source Text animat (contor, expresie) + motion blur = cifre dublate | `layer.motionBlur = false` pe stratul acela |
| Ultimul strat creat stă deasupra (ca în AE): un panou creat după text îl acoperă | creează fundalul întâi sau `text.moveToBeginning()` |
| Camera cu zoom implicit micșorează straturile de la z = 0 | `camera()` din bibliotecă pune zoom-ul = distanța, deci 100% la start |
| Cu `camera({push})` cuvântul crește: la `fit` cu 0.86 W iese din cadru | `fit(w, W * 0.84 / (1 + push / 2400))` |
| `easeOut`, `ease`, `linear`, `wiggle` nu există în script | doar în `layer.property(...).expression = "..."` |
| Punctele efectelor (Center la Light Sweep, Lens Flare...) sunt pixeli în spațiul stratului, nu 0..1 (deși `effect.list` arată [0.5, 0.5] ca implicit) | la text: `r = l.sourceRectAtTime(0,false)`, centrul `[r.left + r.width/2, r.top + r.height/2]` |
| CC Light Sweep pe text alb nu se vede | pe text colorat; intensitate 50-70, lățime 150-200, shape 2 |
| Fonturile: numele PostScript (`LeagueGothic-Regular`, `Montserrat-Black`, `KaushanScript-Regular`, `InstrumentSerif-Regular`, `Anton-Regular`) | folosește `S.font_*_ps`; un font necunoscut cade pe Inter fără eroare |
| Sandbox: fără `system.callSystem`, fără scriere de fișiere, citire doar din folderul proiectului | pozele vin prin `images` (copiate lângă proiect, `IMAGES.card1` = numele fișierului) |

## 5. Calitatea (ce separă „After Effects” de „template”)

- **O idee, o mișcare principală.** Restul elementelor se așază discret. Trei animații egale = zgomot.
- **Curbe**: intrările `out`/`snap` (pornesc repede, se așază lung), ieșirile `in` și mai scurte, camera
  `inout`. Liniar doar pentru mișcări continue (rotire, scroll). Tabelul de influențe e în `references/api.md`.
- **Offset (stagger)**: literele/cuvintele pe rând, 0,03-0,06 s între litere, 0,08-0,15 s între cuvinte;
  niciodată toate deodată.
- **Motion blur** pe tot ce se mișcă repede (`layer.motionBlur = true`; biblioteca îl pune la text și forme).
- **Adâncime**: 2-3 planuri pe Z cu camera care împinge 150-300 px dau paralaxă; mai mult = amețeală.
- **Glow, sweep, particule, shatter**: condiment, nu fel principal. Un efect de „wow” pe clip.
- **Ieșire**: `exitAll()` sau propria ieșire; un bloc care se taie sec la final arată neterminat.
- Respectă locul: `slot()` / `free()`; nimic în ultimele 18% ale cadrului vertical (UI-ul aplicației).

## 6. Referințe

- `references/api.md`: biblioteca `_lib.jsx` funcție cu funcție + modelul de obiecte AE esențial + curbele.
- `references/cookbook.md`: ~30 de bucăți de cod verificate (text, forme, 3D, efecte, structură).
- `references/effects.md`: toate cele 307 efecte cu parametrii (generat din CLI; `scripts/effects_ref.py`).
- În EffectCraft (aplicația): proiectul fiecărui bloc randat stă în cache-ul lui (`block.ecproj` +
  `block.jsx`), ca Előd să-l deschidă și să-l retușeze de mână.
