// @help: tipografie cinetică pe fraza spusă (3-9 cuvinte): fiecare cuvânt lovește pe secunda lui din transcript (times), cuvintele din emphasis uriașe, condensate, în accent, pe rândul lor; restul sans gros; stiva urcă după rândul nou ca o cameră care urmărește. Pe o frază-manifest rapidă, o dată pe clip
// @params: {"text": "str*", "times": "list", "emphasis": "list", "position": "top|center|head"}
// @dur: [1.5, 6]
// @hits: times
var words = String(P.text).split(/\s+/), n = words.length;
var em = []; for (var i = 0; i < (P.emphasis || []).length; i++) em.push(String(P.emphasis[i]).toLowerCase());
var times = (P.times || []).slice(0, n), span = Math.max(0.6, Math.min(DUR - OUT - 0.3, DUR * 0.65));
while (times.length < n) times.push(times.length ? Math.min(times[times.length - 1] + span / n, DUR - OUT - 0.2) : 0.05);
function isEm(w) { return em.indexOf(w.toLowerCase().replace(/[.,!?;:„”"]/g, "")) >= 0; }

// rândurile: cuvintele mici se strâng pe un rând cât încap; un cuvânt din emphasis stă singur, mare
var lines = [], cur = null, maxW = W * 0.86;
var stack = comp.layers.addNull(); stack.threeDLayer = true; tr(stack, "position").setValue([0, 0, 0]);
var layers = [];
for (var k = 0; k < n; k++) {
  var big = isEm(words[k]);
  var l = text(words[k], { font: big ? S.font_huge_ps : S.font_body_ps, size: (big ? 26 : 8.5) * U, z3d: true,
                           color: big ? S.accent : S.ink, caps: big });
  if (big) fit(l, maxW);
  var b = box(l);
  if (big || !cur || cur.w + b.w + 2.2 * U > maxW || cur.big) { cur = { items: [], w: 0, h: 0, big: big }; lines.push(cur); }
  cur.items.push({ l: l, w: b.w, h: b.h, t: times[k] }); cur.w += (cur.items.length > 1 ? 2.2 * U : 0) + b.w; cur.h = Math.max(cur.h, b.h);
  layers.push(l);
}
var lead = 1.2 * U, total = 0;
for (var m = 0; m < lines.length; m++) total += lines[m].h + (m ? lead : 0);
var pos = P.position || (FACE ? "head" : "center");
var cy = pos === "top" ? H * 0.12 + total / 2 : pos === "center" ? H * 0.45 : slot(total, "head");
var y = cy - total / 2;
for (var q = 0; q < lines.length; q++) {
  var L = lines[q], x = W / 2 - L.w / 2;
  L.y = y + L.h / 2;
  for (var j = 0; j < L.items.length; j++) {
    var it = L.items[j];
    tr(it.l, "position").setValue([x + it.w / 2, L.y, 0]);
    autoInk(it.l);
    it.l.parent = stack;
    x += it.w + 2.2 * U;
    // lovitura: din 135% și blur la 100%, rotit puțin alternativ; 0,22 s, curbă tăioasă
    var t = Math.max(0, it.t - 0.04), r = (q + j) % 2 ? 4 : -5;
    keys(tr(it.l, "scale"), [[t, [135, 135, 100]], [t + 0.22, [100, 100, 100]]], "snap");
    keys(tr(it.l, "opacity"), [[t, 0], [t + 0.08, 100]], "out");
    keys(tr(it.l, "rotation"), [[t, r], [t + 0.25, 0]], "snap");
    blurIn(it.l, t, 0.2, 2 * U);
  }
  y += L.h + lead;
}
// stiva urcă ușor când apare un rând nou (urmărește rândul curent), apoi stă
var follow = [];
for (var z = 0; z < lines.length; z++) {
  var off = Math.min(0, (cy - lines[z].y) * 0.35);
  follow.push([Math.max(0, lines[z].items[0].t - 0.02), [0, off, 0]]);
}
if (follow.length > 1) keys(tr(stack, "position"), follow, "out");
camera({ push: 160 });
exitAll();
