/* Biblioteca comună a blocurilor ae_* (EffectCraft, scripting ca în After Effects).
 *
 * vedit pune înainte de cod: P (parametrii blocului), W, H, FPS, DUR (secunde, exact cât blocul), FACE (fața în cadru,
 * {x, y, w, h} în 0..1, sau null), CAPS (centrul subtitrărilor, 0..1, sau null), BEHIND (blocul stă în spatele
 * persoanei), LUMA (luminozitatea cadrului pe 3 benzi orizontale, 0..1, sau null), S (stilul: culori #RRGGBB și
 * fonturi). Compoziția e `comp`, cu fundal transparent: tot ce desenezi
 * se pune peste video. După cod, vedit salvează proiectul și randează PNG-uri cu alfa.
 *
 * Unități: pixeli în cadrul final, secunde în bloc (0..DUR). Culorile se dau ca "#RRGGBB" (rgb() le convertește).
 * Scrie ES5 simplu (var, function); evită sintaxa nouă.
 */

var comp = app.project.items.addComp("vedit", W, H, 1, DUR, FPS);
comp.motionBlur = true;          // straturile cu .motionBlur = true primesc blur de mișcare (ca în AE)
var U = Math.min(W, H) / 100 * (H > W ? 1.2 : 1);   // 1U = 1% din latura mică (+20% pe vertical), ca în blocurile HTML
var VERTICAL = H > W;
var OUT = 0.4;                   // cât durează ieșirea standard (exitAll)
var TEMPO = S.tempo === "hyper" ? 0.55 : 1;   // look-ul hyper: toate duratele de mișcare ~ la jumătate

function rgb(hex) {
  hex = String(hex || "#ffffff").replace("#", "");
  if (hex.length === 3) hex = hex.charAt(0) + hex.charAt(0) + hex.charAt(1) + hex.charAt(1) + hex.charAt(2) + hex.charAt(2);
  return [parseInt(hex.substr(0, 2), 16) / 255, parseInt(hex.substr(2, 2), 16) / 255, parseInt(hex.substr(4, 2), 16) / 255];
}
var ACCENT = rgb(S.accent), INK = rgb(S.ink), DARK = rgb(S.dark);

function tr(layer, name) {      // proprietățile de transformare: tr(l, "position"), "scale", "opacity", "rotation", "anchor"
  var m = { position: "ADBE Position", scale: "ADBE Scale", opacity: "ADBE Opacity", rotation: "ADBE Rotate Z",
            anchor: "ADBE Anchor Point", rotx: "ADBE Rotate X", roty: "ADBE Rotate Y", orientation: "ADBE Orientation" };
  return layer.property("ADBE Transform Group").property(m[name] || name);
}

/* Curbele. AE nu are „expo out” ca nume: îl faci din influența tangentelor. Viteza 0, influența mare la capătul
   unde mișcarea se așază (până la 100), mică unde pornește. Tabelul din skill-ul motion-effectcraft explică de ce. */
var EASES = {
  out: [8, 92],      // pornește repede, se așază lung (implicitul pentru intrări)
  snap: [2, 98],     // și mai tăios: lovitura cuvântului
  inout: [70, 70],   // mișcări de cameră, treceri
  "in": [92, 8],     // ieșiri: pornește lent, pleacă repede
  soft: [33, 33]     // easy ease din AE
};

/* keys(prop, [[t, v], ...], ease): pune cheile și curba între ele. ease: out|snap|inout|in|soft|linear|hold */
function keys(prop, list, ease) {
  for (var i = 0; i < list.length; i++) prop.setValueAtTime(list[i][0], list[i][1]);
  ease = ease || "out";
  var n = prop.numKeys;
  for (var k = 1; k <= n; k++) {
    if (ease === "linear") { prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.LINEAR); continue; }
    if (ease === "hold") { prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.HOLD); continue; }
    var e = EASES[ease] || EASES.out;
    var dims = prop.value instanceof Array && !prop.isSpatial ? prop.value.length : 1;
    var outE = [], inE = [];
    for (var d = 0; d < dims; d++) { outE.push(new KeyframeEase(0, Math.max(0.1, e[0]))); inE.push(new KeyframeEase(0, Math.max(0.1, e[1]))); }
    prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.BEZIER);
    prop.setTemporalEaseAtKey(k, inE, outE);
  }
  return prop;
}

/* text(str, o): un strat de text centrat pe (o.x, o.y). o: font (numele PostScript: "LeagueGothic-Regular",
   "Montserrat-Black", "KaushanScript-Regular"...), size (px), color "#..", tracking, leading, align left|center|right,
   caps (true = majuscule), z3d (true = strat 3D). Ancora e mijlocul textului, deci scale/rotate pornesc din centru. */
function text(str, o) {
  o = o || {};
  var l = comp.layers.addText(o.caps ? String(str).toUpperCase() : String(str));
  var d = l.property("Source Text").value;
  d.font = o.font || S.font_display_ps;
  d.fontSize = o.size || 10 * U;
  d.fillColor = rgb(o.color || S.ink);
  d.applyFill = true;
  if (o.tracking != null) d.tracking = o.tracking;
  if (o.leading != null) { d.autoLeading = false; d.leading = o.leading; }
  d.justification = o.align === "left" ? ParagraphJustification.LEFT_JUSTIFY :
                    o.align === "right" ? ParagraphJustification.RIGHT_JUSTIFY : ParagraphJustification.CENTER_JUSTIFY;
  l.property("Source Text").setValue(d);
  if (o.z3d) l.threeDLayer = true;
  center(l);
  tr(l, "position").setValue(o.z3d ? [o.x == null ? W / 2 : o.x, o.y == null ? H / 2 : o.y, 0]
                                   : [o.x == null ? W / 2 : o.x, o.y == null ? H / 2 : o.y]);
  l.motionBlur = true;
  return l;
}

/* center(layer): ancora în mijlocul conținutului (sourceRectAtTime), ca rotirea și scala să pornească din centru */
function center(l) {
  var r = l.sourceRectAtTime(0, false);
  var a = [r.left + r.width / 2, r.top + r.height / 2];
  tr(l, "anchor").setValue(l.threeDLayer ? [a[0], a[1], 0] : a);
  return l;
}

/* autoInk(l): textul alb pus pe o bandă luminoasă a cadrului (LUMA > 0.62) devine închis, altfel nu se citește
   (alb pe fundal de studio deschis). Se cheamă DUPĂ ce stratul e așezat. Textul în accent rămâne în accent. */
function autoInk(l) {
  if (!LUMA) return l;
  var y = tr(l, "position").value[1] / H, b = LUMA[Math.min(2, Math.max(0, Math.floor(y * 3)))];
  var d = l.property("Source Text").value, c = d.fillColor;
  if (b > 0.62 && c[0] > 0.85 && c[1] > 0.85 && c[2] > 0.85) {
    d.fillColor = rgb(S.dark_ink || "#151515"); l.property("Source Text").setValue(d);
  }
  return l;
}

/* box(l): cutia stratului în cadru {x0, y0, x1, y1} (fără transformările animate; pentru așezare) */
function box(l) {
  var r = l.sourceRectAtTime(0, false), p = tr(l, "position").value, a = tr(l, "anchor").value, s = tr(l, "scale").value;
  var x0 = p[0] + (r.left - a[0]) * s[0] / 100, y0 = p[1] + (r.top - a[1]) * s[1] / 100;
  return { x0: x0, y0: y0, x1: x0 + r.width * s[0] / 100, y1: y0 + r.height * s[1] / 100, w: r.width * s[0] / 100, h: r.height * s[1] / 100 };
}

/* fit(l, maxW): micșorează textul până încape în lățime (fontSize, nu scale: rămâne clar) */
function fit(l, maxW) {
  var d = l.property("Source Text").value, guard = 40;
  while (guard-- > 0 && l.sourceRectAtTime(0, false).width > maxW) {
    d.fontSize = d.fontSize * 0.94; l.property("Source Text").setValue(d);
  }
  center(l);
  return l;
}

/* free(): golurile libere pe verticală (px), fără față și fără banda subtitrărilor: [{a, b}], de sus în jos.
   Pune textul într-un gol; nu peste față (decât în spatele ei, cu BEHIND) și nu peste subtitrări. Pe vertical,
   ultimele ~18% din cadru sunt ale aplicației (descrierea, butoanele din Reels / TikTok): nu se folosesc. */
var SAFE_BOTTOM = VERTICAL ? 0.82 : 0.95;
function free() {
  var bad = [];
  if (FACE && !BEHIND) bad.push([(FACE.y - 0.03) * H, (FACE.y + FACE.h + 0.03) * H]);
  if (CAPS) bad.push([(CAPS - 0.07) * H, (CAPS + 0.07) * H]);
  bad.sort(function (p, q) { return p[0] - q[0]; });
  var out = [], y = 0.05 * H;
  for (var i = 0; i < bad.length; i++) { if (bad[i][0] - y > 0.06 * H) out.push({ a: y, b: bad[i][0] }); y = Math.max(y, bad[i][1]); }
  if (SAFE_BOTTOM * H - y > 0.06 * H) out.push({ a: y, b: SAFE_BOTTOM * H });
  return out;
}

/* slot(h, prefer): centrul pe verticală (px) pentru un element înalt de h px: în golul liber cel mai potrivit.
   prefer: "top" | "bottom" | "center" (aproape de mijloc) | "head" (deasupra capului, cât mai aproape de el) |
   "low" (cât mai jos, dar deasupra subtitrărilor: locul unui lower third pe vertical) */
function slot(h, prefer) {
  var z = free();
  if (!z.length) return H * 0.3;
  var ok = [];
  for (var i = 0; i < z.length; i++) if (z[i].b - z[i].a >= h) ok.push(z[i]);
  if (!ok.length) { ok = z.slice(0); ok.sort(function (p, q) { return (q.b - q.a) - (p.b - p.a); }); return (ok[0].a + ok[0].b) / 2; }
  if (prefer === "bottom") { var lz = ok[ok.length - 1]; return lz.b - h / 2; }
  if (prefer === "low") {
    var lim = CAPS ? (CAPS - 0.07) * H : SAFE_BOTTOM * H, best = null;
    for (var q = 0; q < ok.length; q++) if (ok[q].b <= lim + 1 && (!best || ok[q].b > best.b)) best = ok[q];
    if (best) return best.b - h / 2 - 0.01 * H;
    return ok[ok.length - 1].b - h / 2;
  }
  if (prefer === "head" && FACE) {
    for (var j = ok.length - 1; j >= 0; j--) if (ok[j].b <= FACE.y * H + 1) return ok[j].b - h / 2 - 0.01 * H;
  }
  if (prefer === "center") {
    ok.sort(function (p, q) { return Math.abs((p.a + p.b) / 2 - H / 2) - Math.abs((q.a + q.b) / 2 - H / 2); });
    return Math.min(Math.max(H / 2, ok[0].a + h / 2), ok[0].b - h / 2);
  }
  return ok[0].a + h / 2;   // top: primul gol de sus
}

/* headBase(wordH): unde cade baza unui cuvânt uriaș pus în spatele capului (px), ca în blocurile HTML:
   capul acoperă ~30% din litere, niciodată mai jos de mijlocul feței */
function headBase(wordH) {
  if (!FACE) return H * 0.42;
  return Math.min((FACE.y - 0.25 * FACE.h) * H + 0.3 * wordH, (FACE.y + 0.42 * FACE.h) * H);
}

/* animator(l, name): un Text Animator nou, cu selector; întoarce {props, sel, adv}.
   props.addProperty("ADBE Text Opacity" | "ADBE Text Position 3D" | "ADBE Text Scale 3D" | "ADBE Text Rotation" |
   "ADBE Text Fill Color" | "ADBE Text Tracking Amount" | "ADBE Text Blur"...). adv (grupul „advanced” al
   selectorului, nume EffectCraft): units (1 % / 2 index), basedOn (1 caractere, 3 cuvinte), shape (1 pătrat,
   2 rampă sus, 3 rampă jos, 4 triunghi, 5 rotund, 6 neted), smoothness, easeHigh, easeLow, randomize, randomSeed. */
function animator(l, name) {
  var an = l.property("ADBE Text Properties").property("ADBE Text Animators").addProperty("ADBE Text Animator");
  if (name) an.name = name;
  var sel = an.property("ADBE Text Selectors").addProperty("ADBE Text Selector");
  return { props: an.property("ADBE Text Animator Properties"), sel: sel, adv: sel.property("advanced") };
}

/* reveal(l, o): literele (sau cuvintele) intră pe rând. o: at (s), dur (s), by "chars"|"words", y (px de jos),
   z (px din adânc, la straturi 3D), rot (grade), scale (%), blur (px), random (true = ordine aleatoare), ease.
   Implicit: din blur și de jos, 0,7 s, ca semnătura stilului „premium”. */
function reveal(l, o) {
  o = o || {};
  var a = animator(l, "reveal");
  a.props.addProperty("ADBE Text Opacity").setValue(0);
  if (o.y !== 0) a.props.addProperty("ADBE Text Position 3D").setValue([0, o.y == null ? 3 * U : o.y, o.z || 0]);
  if (o.rot) a.props.addProperty("ADBE Text Rotation").setValue(o.rot);
  if (o.scale != null) a.props.addProperty("ADBE Text Scale 3D").setValue([o.scale, o.scale, 100]);
  if (o.blur !== 0) {
    var b = a.props.addProperty("ADBE Text Blur");
    if (b) b.setValue([o.blur || 1.6 * U, o.blur || 1.6 * U]);
  }
  if (o.fill) a.props.addProperty("ADBE Text Fill Color").setValue(rgb(o.fill));   // literele pornesc în altă culoare
  if (o.by === "words") a.adv.property("basedOn").setValue(3);
  a.adv.property("shape").setValue(2);       // rampă: fiecare literă își face tranziția netedă, nu pe rând sec
  if (o.random) { a.adv.property("randomize").setValue(1); a.adv.property("randomSeed").setValue(o.seed || 7); }
  var at = o.at || 0, d = o.dur || 0.7;
  // rampa trece prin tot textul: la -100 toate literele sunt după rampă (ascunse), la 100 toate înainte (gata).
  // De la 0, primele litere se vedeau deja pe jumătate înainte de intrare.
  keys(a.sel.property("ADBE Text Percent Offset"), [[at, -100], [at + d, 100]], o.ease || "out");
  return a;
}

/* blurIn(l, at, dur, px): efectul Gaussian Blur de la px la 0 (intrare din blur a unui strat întreg) */
function blurIn(l, at, dur, px) {
  var fx = l.property("ADBE Effect Parade").addProperty("ADBE Gaussian Blur 2");
  keys(fx.property(1), [[at, px == null ? 2.5 * U : px], [at + (dur || 0.5), 0]], "out");
  return fx;
}

/* fx(l, matchName, values): un efect cu parametri {nume sau index: valoare}; list_effects în CLI dă numele */
function fx(l, matchName, values) {
  var e = l.property("ADBE Effect Parade").addProperty(matchName);
  for (var k in values) if (values.hasOwnProperty(k)) {
    var p = isNaN(k) ? e.property(k) : e.property(Number(k));
    if (p) p.setValue(values[k]);
  }
  return e;
}

/* rect(w, h, color, o): un dreptunghi (shape layer) centrat pe (o.x, o.y); o.radius colțuri rotunjite.
   Întoarce stratul; .rectSize și .fill sunt proprietățile de animat. */
function rect(w, h, color, o) {
  o = o || {};
  var l = comp.layers.addShape();
  var g = l.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group");
  var c = g.property("ADBE Vectors Group");
  var r = c.addProperty("ADBE Vector Shape - Rect");
  r.property("ADBE Vector Rect Size").setValue([w, h]);
  if (o.radius) r.property("ADBE Vector Rect Roundness").setValue(o.radius);
  var f = c.addProperty("ADBE Vector Graphic - Fill");
  f.property("ADBE Vector Fill Color").setValue(rgb(color || S.accent));
  tr(l, "position").setValue([o.x == null ? W / 2 : o.x, o.y == null ? H / 2 : o.y]);
  l.rectSize = r.property("ADBE Vector Rect Size");
  l.fill = f.property("ADBE Vector Fill Color");
  l.motionBlur = true;
  return l;
}

/* ellipse(d, color, o): un cerc plin (sau doar contur cu o.stroke = grosimea), centrat pe (o.x, o.y) */
function ellipse(d, color, o) {
  o = o || {};
  var l = comp.layers.addShape();
  var g = l.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group");
  var c = g.property("ADBE Vectors Group");
  c.addProperty("ADBE Vector Shape - Ellipse").property("ADBE Vector Ellipse Size").setValue([d, d]);
  if (o.stroke) {
    var s = c.addProperty("ADBE Vector Graphic - Stroke");
    s.property("ADBE Vector Stroke Color").setValue(rgb(color || S.accent));
    s.property("ADBE Vector Stroke Width").setValue(o.stroke);
    l.trim = c.addProperty("ADBE Vector Filter - Trim");
  } else {
    c.addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(rgb(color || S.accent));
  }
  tr(l, "position").setValue([o.x == null ? W / 2 : o.x, o.y == null ? H / 2 : o.y]);
  l.motionBlur = true;
  return l;
}

/* image(key, o): poza din `images` (IMAGES[key], copiată lângă proiect) ca strat, centrată pe (o.x, o.y), scalată
   să aibă lățimea o.w (px) sau înălțimea o.h; o.z3d. Întoarce stratul (sau null dacă blocul n-a primit poza). */
function image(key, o) {
  o = o || {};
  if (!IMAGES || !IMAGES[key]) return null;
  var item = app.project.importFile(new ImportOptions(new File(IMAGES[key])));
  var l = comp.layers.add(item);
  if (o.z3d) l.threeDLayer = true;
  var k = o.w ? o.w / item.width * 100 : o.h ? o.h / item.height * 100 : 100;
  tr(l, "scale").setValue(o.z3d ? [k, k, 100] : [k, k]);
  tr(l, "position").setValue(o.z3d ? [o.x == null ? W / 2 : o.x, o.y == null ? H / 2 : o.y, 0]
                                   : [o.x == null ? W / 2 : o.x, o.y == null ? H / 2 : o.y]);
  l.motionBlur = true;
  return l;
}

/* wipeLine(x, y, w, h, color, at, dur, from): o bară care se desenează (scala pe X de la 0), din stânga/dreapta/centru */
function wipeLine(x, y, w, h, color, at, dur, from) {
  var l = rect(w, h, color, { x: x, y: y });
  if (from === "left") { tr(l, "anchor").setValue([-w / 2, 0]); tr(l, "position").setValue([x - w / 2, y]); }
  if (from === "right") { tr(l, "anchor").setValue([w / 2, 0]); tr(l, "position").setValue([x + w / 2, y]); }
  keys(tr(l, "scale"), [[at, [0, 100]], [at + (dur || 0.5), [100, 100]]], "out");
  return l;
}

/* pop(l, at, o): intrare „fizică” pentru obiecte (carduri, baloane, cercuri): scală 0 -> 104% -> 100%, opacitate */
function pop(l, at, o) {
  o = o || {};
  var s = o.over || 104, d = o.dur || 0.45;
  keys(tr(l, "scale"), [[at, [0, 0]], [at + d * 0.65, [s, s]], [at + d, [100, 100]]], "out");
  keys(tr(l, "opacity"), [[at, 0], [at + d * 0.3, 100]], "out");
  return l;
}

/* exitAll(o): ieșirea standard a tuturor straturilor din comp, în ultimele OUT secunde: opacitate la 0 + blur.
   o.except = straturi care ies singure; o.noBlur. Fără ea, blocul se taie sec la final. */
function exitAll(o) {
  o = o || {};
  var t0 = Math.max(0.05, DUR - (o.dur || OUT));
  for (var i = 1; i <= comp.numLayers; i++) {
    var l = comp.layer(i);
    if (l.matchName === "ADBE Camera Layer" || l.matchName === "ADBE Light Layer") continue;
    if (o.except && o.except.indexOf(l) >= 0) continue;
    var op = tr(l, "opacity");
    keys(op, [[t0, op.numKeys ? op.valueAtTime(t0, false) : op.value], [DUR, 0]], "in");
    if (!o.noBlur) {
      var b = l.property("ADBE Effect Parade").addProperty("ADBE Gaussian Blur 2");
      keys(b.property(1), [[t0, 0], [DUR, 1.2 * U]], "in");
    }
  }
}

/* camera(o): cameră 3D care împinge lent (o.push px spre cadru) sau face un dolly; o.from / o.to poziții Z.
   Doar straturile cu threeDLayer = true o simt. */
function camera(o) {
  o = o || {};
  var cam = comp.layers.addCamera("cam", [W / 2, H / 2]);
  var z0 = o.from || -2400, z1 = o.to || (z0 + (o.push == null ? 260 : o.push));
  // zoom = distanța de start: straturile de la z = 0 apar la 100% la început (ca fără cameră), apoi cresc
  cam.property("ADBE Camera Options Group").property("ADBE Camera Zoom").setValue(-z0);
  keys(tr(cam, "position"), [[0, [W / 2, H / 2, z0]], [DUR, [W / 2, H / 2, z1]]], o.ease || "inout");
  return cam;
}

/* posterizeText(l, fps): animația stratului la `fps` cadre/s (Iman: textul „sacadat” la 15, restul fluid).
   Implicit S.posterize din look; 0 = nimic. */
function posterizeText(l, fps) {
  var f = fps == null ? S.posterize : fps;
  if (f > 0) fx(l, "ec.time.posterizetime", { 1: f });
  return l;
}

/* glow(l, radius, intensity): strălucirea discretă a cuvântului special (Glow pe culorile lui) */
function glow(l, radius, intensity) {
  return fx(l, "ec.stylize.glow", { 1: 2, 2: 45, 3: radius || 2.5 * U, 4: intensity == null ? 0.7 : intensity });
}

/* phrase(str, o): fraza cu cuvintele *speciale* marcate cu stele: restul în fontul de titlu al look-ului, cele marcate
   în fontul special (serif / script) în accent, cu glow. Rândurile se rup la o.maxW. Cuvintele sunt straturi
   separate (fiecare intră pe rând). o: x, y (centrul frazei), size, maxW, z3d, color, gap (între rânduri), scale.
   Întoarce {words: [{l, text, special, line}], w, h, lines}. */
function phrase(str, o) {
  o = o || {};
  var size = o.size || 7 * U, maxW = o.maxW || W * 0.86, k = o.scale || 1;
  var raw = String(str).split(/\s+/), words = [], inSp = false;
  for (var i = 0; i < raw.length; i++) {
    if (!raw[i]) continue;
    if (/^\*/.test(raw[i])) inSp = true;            // *cuvinte speciale* pot fi mai multe: „*passive house*”
    var sp = inSp;
    if (/\*[.,!?;:]*$/.test(raw[i])) inSp = false;
    var t = raw[i].replace(/\*/g, "");
    var l = text(t, { font: sp ? S.font_special_ps : (o.font || S.font_display_ps), size: sp ? size * 1.18 : size,
                      color: sp ? S.accent : (o.color || S.ink), z3d: o.z3d !== false, caps: o.caps });
    if (sp) glow(l, size * 0.22, 0.6);
    var r = l.sourceRectAtTime(0, false);
    words.push({ l: l, text: t, special: sp, w: r.width, h: r.height, line: 0 });
  }
  var space = size * 0.3, lines = [[]], lw = [0];
  for (var j = 0; j < words.length; j++) {
    var cur = lines.length - 1, add = (lines[cur].length ? space : 0) + words[j].w;
    if (lines[cur].length && lw[cur] + add > maxW) { lines.push([]); lw.push(0); cur++; add = words[j].w; }
    lines[cur].push(words[j]); lw[cur] += add; words[j].line = cur;
  }
  var lh = (o.gap || 1.12) * size, total = lh * lines.length, cx = o.x == null ? W / 2 : o.x, cy = o.y == null ? H / 2 : o.y;
  for (var a = 0; a < lines.length; a++) {
    var x = cx - lw[a] / 2 * k, y = cy - total / 2 * k + (a + 0.5) * lh * k;
    for (var b = 0; b < lines[a].length; b++) {
      var wd = lines[a][b];
      tr(wd.l, "position").setValue(wd.l.threeDLayer ? [x + wd.w / 2 * k, y, o.z || 0] : [x + wd.w / 2 * k, y]);
      if (k !== 1) tr(wd.l, "scale").setValue(wd.l.threeDLayer ? [k * 100, k * 100, 100] : [k * 100, k * 100]);
      x += (wd.w + space) * k;
    }
  }
  var maxLw = 0;
  for (var c = 0; c < lw.length; c++) maxLw = Math.max(maxLw, lw[c]);
  return { words: words, w: maxLw * k, h: total * k, lines: lines.length };
}

/* phraseIn(ph, at, o): cuvintele intră pe rând (Iman: de jos, din blur, literele pornesc galbene și se așază în
   culoarea lor; animația textului la S.posterize cadre/s). o.times: secunda fiecărui cuvânt (pe voce); altfel
   o.stagger. o.dur: cât durează un cuvânt. */
function phraseIn(ph, at, o) {
  o = o || {};
  var st = o.stagger == null ? 0.12 * TEMPO : o.stagger, d = o.dur || 0.6 * TEMPO;
  for (var i = 0; i < ph.words.length; i++) {
    var w = ph.words[i], t = o.times && o.times[i] != null ? o.times[i] : at + i * st;
    reveal(w.l, { at: t, dur: d, y: (o.y == null ? 2.4 : o.y) * U, blur: 1.4 * U,
                  fill: w.special ? null : (o.fill || "#FFD45A"), ease: "out" });
    posterizeText(w.l);
  }
}
