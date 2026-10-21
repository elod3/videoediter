// @help: fraza în stilul Iman, peste vorbitor: 1-2 rânduri, cuvânt cu cuvânt pe voce (times), literele urcă din blur și pornesc galbene; cuvântul *special* (între stele) în fontul special al look-ului, în accent, cu glow; o linie se desenează sub el. Spațiu 3D: camera pornește aproape și sus, apoi se retrage lin; în spatele frazei, o vignetă întunecată (shade) ca să se citească. Cu behind=true fraza stă în spatele capului. O dată la 8-15 s, pe ideea frazei; în tempo hyper intră de două ori mai repede
// @params: {"text": "str*", "times": "list", "position": "top|center|bottom|head", "shade": "bool", "line": "bool", "size": "s|m|l"}
// @dur: [1.4, 6]
// @hits: "times"
// @behind_ok: true

var size = ({ s: 6.5, m: 9, l: 12 })[P.size || "m"] * U;
var ph = phrase(P.text, { size: size, maxW: W * (VERTICAL ? 0.84 : 0.62), z3d: true });
var pos = P.position || (FACE ? (BEHIND ? "behind" : "head") : "center"), cy;
if (pos === "behind") cy = headBase(ph.h) - ph.h / 2;
else if (pos === "top") cy = H * (VERTICAL ? 0.2 : 0.24) + ph.h / 2;
else if (pos === "bottom") cy = H * (VERTICAL ? 0.62 : 0.7) - ph.h / 2;
else if (pos === "center") cy = H * 0.45;
else cy = slot(ph.h, "head");
// phrase() a pus fraza pe centrul cadrului; o mutăm pe rândul ales
for (var i = 0; i < ph.words.length; i++) {
  var p0 = tr(ph.words[i].l, "position").value;
  tr(ph.words[i].l, "position").setValue([p0[0], p0[1] - H / 2 + cy, 0]);
  autoInk(ph.words[i].l);
}

var bright = LUMA ? (LUMA[0] + LUMA[1] + LUMA[2]) / 3 > 0.55 : false;   // pe fundal deschis umbra e o pată gri
if (P.shade === true || (P.shade !== false && !bright)) {      // vigneta din spatele frazei: o elipsă neagră foarte moale, doar în jurul textului
  var sh = ellipse(Math.max(ph.w * 1.5, W * 0.7), "#000000", { x: W / 2, y: cy });
  tr(sh, "scale").setValue([100, Math.min(100, (ph.h * 2.6) / Math.max(ph.w * 1.5, W * 0.7) * 100)]);
  fx(sh, "ec.blur.gaussian", { 1: 9 * U });
  sh.motionBlur = false;
  sh.moveToEnd();
  keys(tr(sh, "opacity"), [[0, 0], [0.5 * TEMPO, 55]], "out");
}

var times = [];
for (var t = 0; t < ph.words.length; t++) times.push(P.times && P.times[t] != null ? Number(P.times[t]) : 0.05 + t * 0.14 * TEMPO);
phraseIn(ph, 0.05, { times: times });

if (P.line !== false) {
  var sp = null;
  for (var j = 0; j < ph.words.length; j++) if (ph.words[j].special) { sp = ph.words[j]; break; }
  if (sp) {
    var sb = tr(sp.l, "position").value, at = times[ph.words.indexOf ? j : j] + 0.3 * TEMPO;
    var ln = wipeLine(sb[0], sb[1] + sp.h * 0.62, sp.w * 1.05, 0.4 * U, S.accent, at, 0.45 * TEMPO, "left");
    ln.threeDLayer = true;
  }
}

// camera: aproape și sus la intrare, apoi se retrage și coboară lin (curba „inout”), ca în secvențele lui Iman
var cam = comp.layers.addCamera("cam", [W / 2, H / 2]);
try { cam.autoOrient = AutoOrientType.NO_AUTO_ORIENT; } catch (e) {}
cam.property("ADBE Camera Options Group").property("ADBE Camera Zoom").setValue(2400);
keys(tr(cam, "position"), [[0, [W / 2, H / 2 - 4 * U, -2400 * 0.86]], [DUR, [W / 2, H / 2 + 2 * U, -2400 * 1.04]]], "inout");
exitAll();
