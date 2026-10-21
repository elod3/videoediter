# API: biblioteca `_lib.jsx` + modelul de obiecte After Effects în EffectCraft

Sursa: `vedit/motion/ae/_lib.jsx` (citește-o când ai dubii; e scurtă). Totul e ES5: `var`, `function`.

## Datele de la vedit

| nume | ce e |
|---|---|
| `W`, `H`, `FPS`, `DUR` | cadrul final (px), cadre/s, durata blocului (s; compoziția are exact atât) |
| `U` | 1% din latura mică, ×1,2 pe vertical (aceeași unitate ca blocurile HTML): 10 × U ≈ titlu mediu |
| `VERTICAL` | `H > W` |
| `P` | parametrii (la `ae_script`: `values`) |
| `FACE` | `{x, y, w, h}` 0..1 (fața de sub bloc) sau `null` |
| `CAPS` | centrul subtitrărilor (0..1) dacă sunt subtitrări în timpul blocului, altfel `null` |
| `LUMA` | `[sus, mijloc, jos]` 0..1, cât de luminos e cadrul pe benzi; `null` fără scenă |
| `BEHIND` | blocul e pus în spatele persoanei (`behind=true`) |
| `S` | `accent`, `accent2`, `ink`, `dark`, `bg2`, `muted` (#RRGGBB); `font_huge_ps`, `font_display_ps`, `font_body_ps`, `font_script_ps`, `font_special_ps`; `tempo` (chill/hyper), `posterize` (0 sau cadre/s), `grain` |
| `IMAGES` | `{cheie: "nume.png"}`: pozele din `images` (la `ae_script`: `image`, `card1`-`card3`, `logo`), copiate lângă proiect; `image("card1", {w: 600})` le pune în comp |
| `comp` | compoziția „vedit”: W×H, DUR, FPS, fundal transparent, `motionBlur = true` |

## Funcțiile bibliotecii

| funcție | ce face | note |
|---|---|---|
| `rgb("#RRGGBB")` | → `[r, g, b]` 0..1 | AE vrea culori 0..1 |
| `tr(l, nume)` | proprietatea de transformare: `position`, `scale`, `opacity`, `rotation`, `anchor`, `rotx`, `roty`, `orientation` | |
| `keys(prop, [[t, v], ...], ease)` | pune cheile + curba între toate | ease: `out` (implicit), `snap`, `inout`, `in`, `soft`, `linear`, `hold` |
| `text(str, o)` | strat de text centrat pe (o.x, o.y), ancora în centru | o: `font`, `size`, `color`, `tracking`, `leading`, `align`, `caps`, `z3d` |
| `fit(l, maxW)` | micșorează fontul până încape în lățime | fontSize, nu scale: rămâne clar |
| `center(l)` | ancora în centrul conținutului | după ce schimbi textul |
| `box(l)` | cutia în cadru `{x0, y0, x1, y1, w, h}` | fără animații |
| `autoInk(l)` | text alb pe bandă luminoasă → închis | după așezare |
| `free()` | golurile libere pe verticală `[{a, b}]` | fără față (decât cu BEHIND), subtitrări, zona UI |
| `slot(h, prefer)` | centrul Y pentru un element de înălțime h | `top`, `bottom`, `center`, `head`, `low` |
| `headBase(wordH)` | Y-ul bazei unui cuvânt pus în spatele capului (capul acoperă ~30%) | cu `BEHIND` |
| `animator(l, nume)` | un Text Animator nou | → `{props, sel, adv}` |
| `reveal(l, o)` | literele/cuvintele intră pe rând | o: `at`, `dur`, `by` (`chars`/`words`), `y`, `z`, `rot`, `scale`, `blur`, `random`, `seed`, `ease` |
| `blurIn(l, at, dur, px)` | Gaussian Blur px → 0 | |
| `fx(l, efect, {param: valoare})` | adaugă un efect | nume afișat, id sau matchName; parametri după nume sau index |
| `rect(w, h, culoare, o)` | dreptunghi (shape) | o: `x`, `y`, `radius`; `.rectSize`, `.fill` |
| `ellipse(d, culoare, o)` | cerc plin sau contur (`o.stroke`) | contur: `.trim` (Trim Paths) |
| `wipeLine(x, y, w, h, culoare, at, dur, from)` | bară care se desenează | from: `left`, `right`, centru |
| `pop(l, at, o)` | 0 → 104% → 100% + opacitate | obiecte „fizice”, nu text mare |
| `image(cheie, o)` | poza din `images` ca strat (centrată, lățime `o.w` sau înălțime `o.h`) | `null` dacă nu e dată |
| `camera(o)` | cameră care împinge pe Z | o: `push` (px), `from`, `to`, `ease` |
| `exitAll(o)` | ieșirea standard în ultimele `OUT` (0,4) s | o: `except`, `noBlur`, `dur` |
| `phrase(str, o)` | fraza cu `*cuvinte speciale*` (fontul special, accent, glow), rânduri rupte la `maxW`, câte un strat pe cuvânt | o: `x`, `y`, `size`, `maxW`, `scale`, `z3d`; → `{words, w, h, lines}` |
| `phraseIn(ph, at, o)` | cuvintele intră pe rând (de jos, din blur, pornesc galbene), la `S.posterize` cadre/s | o: `times` (pe voce), `stagger`, `dur`, `fill` |
| `glow(l, r, i)` | glow discret pe culorile stratului | |
| `posterizeText(l, fps)` | animația stratului la `fps` cadre/s (Iman: 15) | implicit `S.posterize` |
| `TEMPO` | 1 (chill) sau 0,55 (hyper): înmulțește duratele mișcărilor | din look |

## Curbele (influența tangentelor)

AE nu are „expo out” ca preset. Curba vine din `KeyframeEase(viteză, influență)` la fiecare capăt. Cu viteza 0:
influență mică la capăt = mișcarea pleacă/ajunge brusc; influență mare = se întinde lent.

| `keys(..., ease)` | influența (ieșire din cheie, intrare în cheie) | echivalent CSS aproximativ | când |
|---|---|---|---|
| `out` | 8, 92 | `cubic-bezier(.16, 1, .3, 1)` (expo out) | intrări, aterizări (implicit) |
| `snap` | 2, 98 | mai tăios decât expo out | lovitura unui cuvânt, scale-uri scurte |
| `inout` | 70, 70 | `cubic-bezier(.65, 0, .35, 1)` | camere, treceri dintr-o poziție în alta |
| `in` | 92, 8 | `cubic-bezier(.7, 0, .84, 0)` | ieșiri |
| `soft` | 33, 33 | Easy Ease din AE | mișcări mici, calme |
| `linear` | — | `linear` | rotații continue, scroll, ceasuri |
| `hold` | — | `steps` | schimbări instant (text care se schimbă pe beat) |

Valorile sunt alegeri de stil, nu măsurători: dacă o mișcare pare moale, coboară prima influență; dacă pare
că „frânează” prea brusc, coboară a doua.

## Modelul de obiecte (ce folosești des)

```
comp.layers.addText(str) / addShape() / addSolid([r,g,b], nume, w, h, 1) / addNull() /
          addCamera(nume, [x, y]) / addLight(nume, [x, y]) / precompose([indici], nume, true)
comp.layer(i), comp.numLayers
layer.property("ADBE Transform Group").property("ADBE Position" | "ADBE Scale" | "ADBE Opacity" |
          "ADBE Rotate Z" | "ADBE Rotate X" | "ADBE Rotate Y" | "ADBE Anchor Point" | "ADBE Orientation")
layer.property("Source Text").value → TextDocument: text, font, fontSize, fillColor, applyFill, tracking,
          leading, autoLeading, justification (ParagraphJustification.CENTER_JUSTIFY...)
layer.property("ADBE Text Properties").property("ADBE Text Animators").addProperty("ADBE Text Animator")
  animator.property("ADBE Text Animator Properties").addProperty("ADBE Text Opacity" | "ADBE Text Position 3D"
          | "ADBE Text Scale 3D" | "ADBE Text Rotation" | "ADBE Text Fill Color" | "ADBE Text Tracking Amount"
          | "ADBE Text Blur")
  animator.property("ADBE Text Selectors").addProperty("ADBE Text Selector")
  selector.property("ADBE Text Percent Start" | "ADBE Text Percent End" | "ADBE Text Percent Offset")
  selector.property("advanced").property("units" | "basedOn" | "shape" | "smoothness" | "easeHigh" |
          "easeLow" | "randomize" | "randomSeed")          ← nume EffectCraft
layer.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group")
  group.property("ADBE Vectors Group").addProperty("ADBE Vector Shape - Rect" | "ADBE Vector Shape - Ellipse"
          | "ADBE Vector Shape - Group" | "ADBE Vector Graphic - Fill" | "ADBE Vector Graphic - Stroke"
          | "ADBE Vector Filter - Trim" | "ADBE Vector Filter - Repeater")
  repeater.property("ADBE Vector Repeater Transform").property("ADBE Vector Rotation" | "ADBE Vector Position"
          | "ADBE Vector Scale" | "startOpacity" | "endOpacity")   ← nume EffectCraft
layer.property("ADBE Effect Parade").addProperty(efect)
prop.setValue(v), setValueAtTime(t, v), numKeys, valueAtTime(t, false), expression = "...",
     setInterpolationTypeAtKey(k, KeyframeInterpolationType.BEZIER | LINEAR | HOLD),
     setTemporalEaseAtKey(k, [KeyframeEase(viteză, influență)...], [...])
layer.threeDLayer, motionBlur, parent, trackMatteType (TrackMatteType.ALPHA | ALPHA_INVERTED | LUMA...),
     adjustmentLayer, moveToBeginning(), moveToEnd(), moveAfter(l), moveBefore(l),
     sourceRectAtTime(t, false) → {left, top, width, height}
new Shape(): vertices [[x, y]...], inTangents, outTangents, closed
```

Pentru o proprietate pe care nu o știi: rulează în `ae_script` o bucată care listează copiii
(`for (var i = 1; i <= p.numProperties; i++) writeLn(p.property(i).matchName + " | " + p.property(i).name)`)
și citește eroarea/ieșirea, sau cere-i lui Előd să deschidă `block.ecproj` în EffectCraft.

## Din linia de comandă (pentru depanare)

```
effectcraft-cli script fișier.jsx --empty            # rulează un script (fără fereastră)
effectcraft-cli exec effect.list --params '{"filter":"glow"}' --empty --json
effectcraft-cli exec text.fonts --params '{"query":"League"}' --empty --json
effectcraft-cli render-frame --project p.ecproj --comp vedit --time 1.0 --out f.png --transparent
```
Cu fonturile lui vedit: `EFFECTCRAFT_FONT_DIRS=vedit/motion/fonts:vedit/fonts`.
