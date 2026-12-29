// @help: „trenul de text” (Iman 2024): o linie fină se desenează pe toată lățimea, iar 1-5 fraze scurte alunecă pe ea din stânga, una după alta; fraza nouă o împinge pe cea veche afară prin dreapta. *Cuvintele îngroșate* (între stele) în fontul de titlu, restul subțire. Peste B-roll sau un cadru liniștit, pe o enumerare spusă („munca pe care au pus-o / riscurile / disciplina”). Aproape fără sunet: merge pe muzică
// @params: {"phrases": "list*", "times": "list", "y": "num", "caps": "bool"}
// @dur: [2, 12]
// @hits: []

var Y = (P.y == null ? (VERTICAL ? 0.3 : 0.32) : P.y) * H;
var n = P.phrases.length;
var T = [];
for (var i = 0; i < n; i++) T.push(P.times && P.times[i] != null ? Number(P.times[i]) : 0.35 + i * (DUR - 0.9) / n);

// linia: de la stânga la dreapta, subțire, puțin transparentă
var ln = wipeLine(W / 2, Y + 3.2 * U, W * 1.02, 0.18 * U, S.ink, 0.05, 0.6 * TEMPO, "left");
tr(ln, "opacity").setValue(55);

var size = (VERTICAL ? 4.6 : 3.6) * U, slide = 0.55 * TEMPO;
for (var p = 0; p < n; p++) {
  // fraza: straturi separate pe cuvânt; *îngroșat* = fontul de titlu, restul fontul de corp, mai transparent
  var raw = String(P.phrases[p]).split(/\s+/), parts = [], x = 0, inB = false;
  for (var w = 0; w < raw.length; w++) {
    if (!raw[w]) continue;
    if (/^\*/.test(raw[w])) inB = true;
    var bold = inB;
    if (/\*[.,!?;:]*$/.test(raw[w])) inB = false;
    var l = text(raw[w].replace(/\*/g, ""), { font: bold ? S.font_display_ps : S.font_light_ps, size: size,
                                              color: S.ink, caps: P.caps !== false, align: "left" });
    if (!bold) tr(l, "opacity").setValue(72);
    var r = l.sourceRectAtTime(0, false);
    parts.push({ l: l, x: x, w: r.width });
    x += r.width + size * 0.32;
  }
  var total = x, left = VERTICAL ? W * 0.07 : W * 0.06;
  var tIn = T[p], tOut = p + 1 < n ? T[p + 1] : DUR + 1;
  for (var k = 0; k < parts.length; k++) {
    var px = parts[k].x + parts[k].w / 2;
    // intră din stânga (din afara cadrului) până la marginea din stânga; iese spre dreapta când vine următoarea
    var pos = tr(parts[k].l, "position");
    var a = [[tIn, [-total - W * 0.05 + px, Y]], [tIn + slide, [left + px, Y]]];
    if (tOut < DUR) a.push([tOut, [left + px, Y]], [tOut + slide, [W * 1.05 + px, Y]]);
    keys(pos, a, "inout");
    parts[k].l.motionBlur = true;
  }
}
exitAll({ except: [] });
