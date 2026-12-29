// @help: lumea pe canvas (Iman 2023-2026): 2-6 „stații” (o poză din images card1..card6 cu fraza ei, sau doar fraza) așezate într-un spațiu 3D mare; o cameră zboară de la una la alta fără să se oprească (viteza maximă pe drum, o împingere lentă pe fiecare stație), cu motion blur real. Cuvântul *special* (între stele) în fontul special al look-ului, în accent, cu glow; o linie se desenează sub frază. Pe tot ecranul, cu fundalul look-ului. Pentru o poveste în 2-6 bătăi („când vii din *nimic*” → „din *greutăți*” → „ai *foame*”), o listă, un drum de la X la Y
// @params: {"stops": "list*", "times": "list", "path": "right|down|zoomout|mixed", "bg": "look|none", "line": "bool", "look": "text|glass"}
// @images: ["card1", "card2", "card3", "card4", "card5", "card6"]
// @dur: [2.5, 16]
// @hits: "stops"

var stops = P.stops, n = stops.length;
var T = stopTimes(n, P.times);                     // când ajunge camera la fiecare stație (secunde din bloc)
var path = P.path || "mixed";
var D0 = 2400;                                     // distanța camerei: la ea, un strat de la z = 0 apare la 100%
var bgc = rgb(S.dark), light = 0.3 * bgc[0] + 0.59 * bgc[1] + 0.11 * bgc[2] > 0.5;   // fundal de hârtie: umbre fine

// fundalul: culoarea look-ului, puțin mai deschis în centru (lumina din set), 2D, sub tot
if (P.bg !== "none") {
  var bg = comp.layers.addSolid(rgb(S.dark), "fundal", W, H, 1);
  fx(bg, "ec.generate.gradientramp", { 1: [W / 2, H * 0.42], 2: rgb(S.bg2).concat([1]), 3: [W * 1.05, H * 1.1],
                                       4: rgb(S.dark).concat([1]), 5: 2 });
  if (S.grain) fx(bg, "ec.noise.noise", { 1: 4, 2: false });
  bg.moveToEnd();
}

// unde stă fiecare stație în lume (x, y, z). Toate rămân la scara 1 (un strat mărit de 2-3 ori, cu motion blur, nu
// mai încape în memorie la 1080x1920): „zoom out” = stația nouă e mai aproape de cameră, iar camera se retrage, așa
// că stația veche apare de ZK ori mai mică, sus-stânga
var ZK = 2.6;
var cw = VERTICAL ? W * 0.78 : W * 0.5, X = [], Y = [], Z = [], x = W / 2, y = H * (VERTICAL ? 0.42 : 0.5), z = 0;
for (var i = 0; i < n; i++) {
  var dir = path === "mixed" ? ["right", "zoomout", "right", "down", "right", "zoomout"][i % 6] : path;
  if (i > 0) {
    if (dir === "right") x += W * 1.25;
    else if (dir === "down") y += H * 1.1;
    else { z -= D0 * (ZK - 1); x += W * 0.3 * ZK; y += H * 0.3 * ZK; }
  }
  X.push(x); Y.push(y); Z.push(z);
}

// stațiile: poza (dacă e) și fraza sub ea; fără poză, fraza mare, singură
for (var s = 0; s < n; s++) {
  var img = image("card" + (s + 1), { w: cw, z3d: true, x: X[s], y: Y[s] });
  if (img && light) fx(img, "ec.perspective.dropshadow", { 2: 28, 3: 180, 4: 1.2 * U, 5: 3 * U });
  var ph, py = Y[s];
  if (img) {
    var ih = img.sourceRectAtTime(0, false).height * tr(img, "scale").value[1] / 100;
    tr(img, "position").setValue([X[s], Y[s] - ih * 0.18, Z[s]]);
    py = Y[s] - ih * 0.18 + ih / 2 + 7 * U;
    ph = phrase(stops[s], { x: X[s], y: py, z: Z[s], size: 6.2 * U, maxW: cw * 1.05 });
    keys(tr(img, "opacity"), [[Math.max(0, T[s] - 0.5 * TEMPO), 0], [T[s], 100]], "out");
  } else {
    ph = phrase(stops[s], { x: X[s], y: py, z: Z[s], size: (VERTICAL ? 10 : 8) * U, maxW: cw * 1.1 });
  }
  if (P.look === "glass" && !img) {         // Iman 2024: card de sticlă mată, numărul deasupra
    var pad = 4 * U, gw = ph.w + pad * 2, gh = ph.h + pad * 2;
    var card = rect(gw, gh, S.ink, { x: X[s], y: py, radius: 2.4 * U });
    card.threeDLayer = true;
    tr(card, "position").setValue([X[s], py, Z[s] + 1]);
    tr(card, "opacity").setValue(14);
    var edge = rect(gw, gh, S.ink, { x: X[s], y: py, radius: 2.4 * U });
    edge.threeDLayer = true;
    tr(edge, "position").setValue([X[s], py, Z[s] + 1]);
    edge.property("ADBE Root Vectors Group").property(1).property("ADBE Vectors Group").property(2).enabled = false;
    var st = edge.property("ADBE Root Vectors Group").property(1).property("ADBE Vectors Group").addProperty("ADBE Vector Graphic - Stroke");
    st.property("ADBE Vector Stroke Color").setValue(rgb(S.ink));
    st.property("ADBE Vector Stroke Width").setValue(0.25 * U);
    tr(edge, "opacity").setValue(45);
    card.moveToEnd(); edge.moveToEnd();
    if (bg) bg.moveToEnd();
    var num = text(String(s + 1), { font: S.font_display_ps, size: 5 * U, z3d: true, x: X[s], y: py - gh / 2 - 4 * U });
    tr(num, "position").setValue([X[s], py - gh / 2 - 4 * U, Z[s]]);
    reveal(num, { at: s === 0 ? 0.05 : T[s] - 0.2 * TEMPO, dur: 0.5 * TEMPO, y: 2 * U });
    keys(tr(card, "opacity"), [[Math.max(0, (s === 0 ? 0 : T[s]) - 0.5 * TEMPO), 0], [s === 0 ? 0.3 : T[s], 14]], "out");
  }
  phraseIn(ph, s === 0 ? 0.1 : T[s] - 0.15 * TEMPO);
  if (P.line !== false) {
    var ln = wipeLine(X[s], py + ph.h / 2 + 1.6 * U, ph.w * 0.9, 0.45 * U, S.accent,
                      (s === 0 ? 0.1 : T[s]) + 0.35 * TEMPO, 0.5 * TEMPO, "left");
    ln.threeDLayer = true;
    var lp = tr(ln, "position").value;
    tr(ln, "position").setValue([lp[0], lp[1], Z[s]]);
    ln.motionBlur = true;
  }
}

// camera: un singur nod; drumul între stații cu viteza maximă la mijloc, pe stație o împingere lentă (nu stă)
var cam = comp.layers.addCamera("cam", [W / 2, H / 2]);
try { cam.autoOrient = AutoOrientType.NO_AUTO_ORIENT; } catch (e) {}
cam.property("ADBE Camera Options Group").property("ADBE Camera Zoom").setValue(D0);
var A = [], B = [], R = [];
for (var c = 0; c < n; c++) {
  var hold = (c + 1 < n ? T[c + 1] - travel(T, c + 1) : DUR) - T[c];
  A.push([X[c], Y[c], Z[c] - D0]);
  B.push([X[c] + W * 0.03, Y[c], Z[c] - D0 * (1 - Math.min(0.08, 0.025 * hold))]);   // ~2,5% pe secundă
  R.push(travel(T, c));
}
tr(cam, "position").expression =
  "var T=" + JSON.stringify(T) + ",R=" + JSON.stringify(R) + ",A=" + JSON.stringify(A) + ",B=" + JSON.stringify(B) +
  ",E=" + (DUR) + ";\n" +
  "function mix(a,b,s){return [a[0]+(b[0]-a[0])*s,a[1]+(b[1]-a[1])*s,a[2]+(b[2]-a[2])*s];}\n" +
  "function io(s){return s<0.5?4*s*s*s:1-Math.pow(-2*s+2,3)/2;}\n" +
  "var i=0; while(i+1<T.length && time>=T[i+1]-R[i+1]) i++;\n" +
  "var end=(i+1<T.length)?T[i+1]-R[i+1]:E;\n" +
  "if(i>0 && time<T[i]){ mix(B[i-1],A[i],io((time-(T[i]-R[i]))/R[i])); }\n" +
  "else { mix(A[i],B[i],Math.max(0,Math.min(1,(time-T[i])/Math.max(0.01,end-T[i])))); }";

exitAll({ noBlur: true });

function stopTimes(count, given) {      // aceeași formulă ca motion.hits (sunetele cad pe drumurile camerei)
  var out = [];
  for (var q = 0; q < count; q++) {
    if (given && given[q] != null) out.push(Number(given[q]));
    else out.push(q === 0 ? 0 : q * (DUR - 1.5) / Math.max(count - 1, 1));
  }
  return out;
}
function travel(times, q) {             // cât zboară camera spre stația q: ~1 s (0,55 s în hyper), mai puțin între stații dese
  return q === 0 ? 0 : Math.min(1.0 * TEMPO, (times[q] - times[q - 1]) * 0.6);
}
