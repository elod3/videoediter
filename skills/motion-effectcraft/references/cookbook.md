# Cookbook EffectCraft: bucăți de cod verificate

Fiecare bloc ```js de aici e rulat de `tests/test_effectcraft.py::test_cookbook_snippets_run` în EffectCraft-ul
instalat, cu biblioteca `_lib.jsx` încărcată (deci `comp`, `W`, `H`, `U`, `DUR`, `P`, `FACE`, `S`, `text()`,
`keys()`, `tr()` există). Dacă un bloc de aici nu mai merge după o versiune nouă de EffectCraft, testul pică:
nu copia de aici cod pe care testul nu l-a trecut.

Toate se lipesc în `ae_script` (`motion_add(block="ae_script", params={"code": "..."})`), de obicei combinate
câte 2-3. Valorile `P.*` vin din `params.values`.

## 1. Text

### 1.1 Cuvânt care intră literă cu literă din blur (semnătura „premium”)
```js
var w = text("STANDARD", { font: S.font_huge_ps, size: 26 * U });
reveal(w, { at: 0.1, dur: 0.6, y: 4 * U, blur: 1.6 * U });
```

### 1.2 Litere din adânc, rotite, cu cameră (3D real)
```js
var w = text("PASIV", { font: S.font_huge_ps, size: 28 * U, z3d: true });
reveal(w, { at: 0, dur: 0.55, y: 9 * U, z: -600, rot: -18, ease: "snap" });
camera({ push: 220 });
```

### 1.3 Litere în ordine aleatoare (efect de „decodare”)
```js
var w = text("ALGORITM", { font: S.font_display_ps, size: 10 * U });
reveal(w, { at: 0, dur: 0.8, y: 0, blur: 0, random: true, seed: 3 });
```

### 1.4 Cuvânt cu cuvânt (frază pe un rând)
```js
var f = text("Nimeni nu îți spune asta", { font: S.font_body_ps, size: 6 * U });
fit(f, W * 0.86);
reveal(f, { at: 0, dur: 0.9, by: "words", y: 2 * U });
```

### 1.5 Un cuvânt din frază în accent (selector pe index)
```js
var l = text("cel mai strict standard", { font: S.font_body_ps, size: 6 * U });
var a = animator(l, "accent");
a.props.addProperty("ADBE Text Fill Color").setValue(rgb(S.accent));
a.adv.property("units").setValue(2);       // 2 = index (caractere), 1 = procente
a.sel.property("ADBE Text Percent Start").setValue(8);    // „strict” = caracterele 8..14
a.sel.property("ADBE Text Percent End").setValue(14);
```
Atenție: cu `units` = index, Start/End sunt numere de caractere (de la 0), nu procente.

### 1.6 Tracking care se strânge (intrare de brand, „luxury”)
```js
var b = text("INHABIT", { font: S.font_display_ps, size: 12 * U, color: S.accent });
var t = animator(b, "track").props.addProperty("ADBE Text Tracking Amount");
keys(t, [[0, 260], [1.0, 0]], "out");
```

### 1.7 Cifră care urcă (Source Text cu expresie)
```js
var n = text("0", { font: S.font_huge_ps, size: 30 * U, color: S.accent });
n.motionBlur = false;    // textul se schimbă la fiecare cadru: cu motion blur ar dubla cifrele
n.property("Source Text").expression = "Math.round(easeOut(time, 0.1, 1.2, 0, 90)) + '%'";
```
`easeOut`, `ease`, `linear`, `wiggle`, `loopOut`, `valueAtTime` există doar în **expresii**, nu în codul
scriptului.

### 1.8 Text care tremură discret (wiggle pe rotație)
```js
var s = text("STOP", { font: S.font_huge_ps, size: 30 * U, color: S.accent });
tr(s, "rotation").expression = "wiggle(6, 2)";
```

### 1.9 Text în doi pași: setText la un moment dat (schimbare de cuvânt pe beat)
```js
var c = text("ÎNAINTE", { font: S.font_huge_ps, size: 26 * U });
var st = c.property("Source Text");
var d2 = st.value; d2.text = "DUPĂ";
st.setValueAtTime(0, st.value);
st.setValueAtTime(1.0, d2);
```

## 2. Forme (shape layers)

### 2.1 Linie care se desenează (Trim Paths)
```js
var l = comp.layers.addShape();
var v = l.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");
var sh = new Shape(); sh.vertices = [[-300, 0], [300, 0]]; sh.closed = false;
v.addProperty("ADBE Vector Shape - Group").property("ADBE Vector Shape").setValue(sh);
var st = v.addProperty("ADBE Vector Graphic - Stroke");
st.property("ADBE Vector Stroke Color").setValue(rgb(S.accent));
st.property("ADBE Vector Stroke Width").setValue(1.2 * U);
st.property("ADBE Vector Stroke Line Cap").setValue(2);    // 2 = rotund
var tp = v.addProperty("ADBE Vector Filter - Trim");
keys(tp.property("ADBE Vector Trim End"), [[0.2, 0], [0.8, 100]], "out");
tr(l, "position").setValue([W / 2, H * 0.6]);
```

### 2.2 Cerc care se încercuiește (contur desenat în jurul unui obiect)
```js
var c = ellipse(40 * U, S.accent, { x: W / 2, y: H * 0.4, stroke: 1 * U });
keys(c.trim.property("ADBE Vector Trim End"), [[0, 0], [0.6, 100]], "out");
```

### 2.3 Raze în cerc (Repeater): ATENȚIE la nume
```js
var r = comp.layers.addShape();
var v = r.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");
var sh = new Shape(); sh.vertices = [[0, -60], [0, -160]]; sh.closed = false;
v.addProperty("ADBE Vector Shape - Group").property("ADBE Vector Shape").setValue(sh);
v.addProperty("ADBE Vector Graphic - Stroke").property("ADBE Vector Stroke Width").setValue(10);
var rp = v.addProperty("ADBE Vector Filter - Repeater");
rp.property("ADBE Vector Repeater Copies").setValue(12);
var rt = rp.property("ADBE Vector Repeater Transform");
rt.property("ADBE Vector Rotation").setValue(30);     // în AE: „ADBE Vector Repeater Rotation”
rt.property("ADBE Vector Position").setValue([0, 0]); // implicit (100, 0): copiile ar fugi în dreapta
tr(r, "position").setValue([W / 2, H / 2]);
```

### 2.4 Panou cu colțuri rotunjite care se deschide din stânga
```js
var p = rect(60 * U, 12 * U, S.dark, { x: W / 2, y: H * 0.7, radius: 2 * U });
tr(p, "anchor").setValue([-30 * U, 0]);
tr(p, "position").setValue([W / 2 - 30 * U, H * 0.7]);
keys(tr(p, "scale"), [[0, [0, 100]], [0.4, [100, 100]]], "snap");
```

## 3. 3D, cameră, lumini

### 3.1 Cameră care împinge (dolly lent) peste straturi 3D
```js
var a = text("UNU", { size: 12 * U, z3d: true, y: H * 0.35 });
var b = text("DOI", { size: 12 * U, z3d: true, y: H * 0.55 });
tr(b, "position").setValue([W / 2, H * 0.55, 400]);   // mai departe: se mișcă mai încet (paralaxă)
camera({ push: 300 });
```

### 3.2 Strat care se rotește în 3D ca o carte de joc
```js
var c = rect(50 * U, 30 * U, S.accent, { x: W / 2, y: H / 2, radius: 2 * U });
c.threeDLayer = true;
keys(tr(c, "roty"), [[0, -90], [0.6, 0]], "snap");
```

### 3.3 Lumină punctiformă (straturile 3D trebuie să accepte lumini)
```js
var w = text("LUMINĂ", { size: 14 * U, z3d: true });
var L = comp.layers.addLight("key", [W / 2, H / 2]);
tr(L, "position").setValue([W * 0.2, H * 0.3, -600]);
```

## 4. Efecte

### 4.1 Glow discret (doar pe UN element pe scenă)
```js
var g = text("90%", { font: S.font_huge_ps, size: 30 * U, color: S.accent });
fx(g, "Glow", { "Glow Threshold": 50, "Glow Radius": 40, "Glow Intensity": 0.8 });
```

### 4.2 Lumină care trece peste un cuvânt colorat (CC Light Sweep)
```js
var b = text("Inhabit", { font: S.font_display_ps, size: 14 * U, color: S.accent });
var r = b.sourceRectAtTime(0, false), my = r.top + r.height / 2;
var sw = fx(b, "CC Light Sweep", { "Width": 170, "Sweep Intensity": 55, "Direction": -25, "Shape": 2 });
keys(sw.property("Center"), [[0.3, [r.left - 300, my]], [1.2, [r.left + r.width + 300, my]]], "inout");
```
Centrul e în coordonatele stratului (pixeli), nu 0..1. Pe text alb nu se vede (alb peste alb).

### 4.3 Dezvăluire cu mască moale (Linear Wipe)
```js
var t = text("DEZVĂLUIT", { font: S.font_huge_ps, size: 22 * U });
var lw = fx(t, "Linear Wipe", { "Wipe Angle": 270, "Feather": 160 });
keys(lw.property("Transition Completion"), [[0, 100], [0.7, 0]], "out");
```

### 4.4 Distorsiune turbulentă care se liniștește (text „lichid”)
```js
var t = text("HAOS", { font: S.font_huge_ps, size: 28 * U });
var td = fx(t, "Turbulent Displace", { "Amount": 60, "Size": 80 });
keys(td.property("Amount"), [[0, 80], [0.8, 0]], "out");
```

### 4.5 Umbră de contact sub un card (Drop Shadow)
```js
var c = rect(50 * U, 30 * U, "#FFFFFF", { x: W / 2, y: H / 2, radius: 2 * U });
fx(c, "Drop Shadow", { "Opacity": 45, "Distance": 2 * U, "Softness": 4 * U, "Direction": 180 });
```

### 4.6 Trenă de mișcare (Echo) pe un obiect care zboară
```js
var o = ellipse(8 * U, S.accent, { x: W * 0.1, y: H / 2 });
keys(tr(o, "position"), [[0, [W * 0.1, H / 2]], [0.6, [W * 0.9, H / 2]]], "snap");
fx(o, "Echo", { "Number Of Echoes": 6, "Starting Intensity": 0.8, "Decay": 0.6 });
```

### 4.7 Particule (CC Particle World), un moment de „magie”, rar
```js
var s = comp.layers.addSolid([0, 0, 0], "part", W, H, 1);
fx(s, "CC Particle World", {});
```

### 4.8 Explozie în bucăți (Shatter) pe un cuvânt la ieșire
```js
var t = text("GATA", { font: S.font_huge_ps, size: 26 * U });
fx(t, "Shatter", {});
```

### 4.9 Grain discret peste tot (look de film, la final de compoziție)
```js
var adj = comp.layers.addSolid([0.5, 0.5, 0.5], "grain", W, H, 1);
adj.adjustmentLayer = true;
fx(adj, "Add Grain", {});
```

## 5. Structură

### 5.1 Null părinte: mută / scalează un grup întreg
```js
var n = comp.layers.addNull();
var a = text("A", { y: H * 0.4 }), b = text("B", { y: H * 0.5 });
a.parent = n; b.parent = n;
keys(tr(n, "position"), [[0, [0, 60]], [0.5, [0, 0]]], "out");
```
Copiii unui null păstrează poziția vizuală când primesc părintele; null-ul pornește din [0, 0]
în coordonatele lui (ancora e în colț): animează-l relativ.

### 5.2 Track matte: text care apare din spatele unei linii (fereastră)
```js
var t = text("DIN SPATE", { font: S.font_huge_ps, size: 20 * U, y: H * 0.4 });
var m = rect(W, 20 * U, "#FFFFFF", { x: W / 2, y: H * 0.4 });
t.moveAfter(m);
t.trackMatteType = TrackMatteType.ALPHA;
keys(tr(t, "position"), [[0, [W / 2, H * 0.4 + 22 * U]], [0.5, [W / 2, H * 0.4]]], "snap");
```

### 5.3 Ordinea straturilor
```js
var jos = rect(W * 0.8, 10 * U, S.dark, { y: H / 2 });
var sus = text("PESTE", { y: H / 2 });
jos.moveToEnd();          // ultimul creat stă deasupra (ca în AE); moveToBeginning / moveAfter / moveBefore
```

### 5.4 Precomp (un grup de straturi devine un singur strat)
```js
var a = text("X", { y: H * 0.4 }), b = text("Y", { y: H * 0.5 });
var pc = comp.layers.precompose([1, 2], "grup", true);
```
