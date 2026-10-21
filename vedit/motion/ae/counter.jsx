// @help: cifră care urcă până la valoarea reală (value), cu prefix / sufix mai mici, o bară în accent care se umple odată cu ea (la procente) și o etichetă dedesubt; la final cifra „bate” o dată. Doar cifre reale, spuse în clip
// @params: {"value": "num*", "from": "num", "prefix": "str", "suffix": "str", "decimals": "num", "label": "str", "bar": "bool", "position": "top|center|head"}
// @dur: [1.6, 5]
// @hits: [["whoosh", 0.0, -5], ["ding", 1.25, -2]]
var to = Number(P.value), from = Number(P.from || 0), dec = Math.max(0, Math.min(3, Math.round(P.decimals || 0)));
var t1 = Math.min(1.25, DUR - OUT - 0.25), size = (VERTICAL ? 30 : 24) * U;
function fmt(v) {   // 12.500 / 3,5: separatoarele românești
  var s = Math.abs(v).toFixed(dec).split("."), i = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return (v < 0 ? "-" : "") + i + (s[1] ? "," + s[1] : "");
}
var num = text(fmt(to), { font: S.font_huge_ps, size: size, color: S.ink, align: "right" });
num.motionBlur = false;                       // textul se schimbă la fiecare cadru: cu blur de mișcare ar dubla cifrele
var nb = box(num);
var pre = P.prefix ? text(P.prefix, { font: S.font_huge_ps, size: size * 0.5, color: S.accent }) : null;
var suf = P.suffix ? text(P.suffix, { font: S.font_huge_ps, size: size * 0.5, color: S.accent }) : null;
var lab = P.label ? fit(text(P.label, { font: S.font_body_ps, size: 4.4 * U, color: S.ink }), W * 0.8) : null;
var pw = pre ? box(pre).w + U : 0, sw = suf ? box(suf).w + U : 0, lh = lab ? box(lab).h + 3 * U : 0;
var showBar = P.bar !== false && (P.suffix === "%" || P.bar === true), barH = showBar ? 4 * U : 0;
var pos = P.position || (FACE ? "head" : "center");
var cy = pos === "top" ? H * 0.2 : pos === "center" ? H * 0.42 : slot(nb.h + lh + barH, "head") - (lh + barH) / 2;
var total = pw + nb.w + sw, x0 = W / 2 - total / 2, right = x0 + pw + nb.w;
// cifrele aliniate la dreapta pe `right`: cresc spre stânga, sufixul stă pe loc
tr(num, "anchor").setValue([0, num.sourceRectAtTime(0, false).top + nb.h / 2]);
tr(num, "position").setValue([right, cy]);
if (pre) tr(pre, "position").setValue([x0 + pw / 2 - U / 2, cy - nb.h * 0.18]);
if (suf) tr(suf, "position").setValue([right + sw / 2 + U / 2, cy - nb.h * 0.18]);
num.property("Source Text").expression =
  "var v = easeOut(time, 0.12, " + t1 + ", " + from + ", " + to + ");" +
  "var s = Math.abs(v).toFixed(" + dec + ").split('.'); var i = s[0].replace(/\\B(?=(\\d{3})+(?!\\d))/g, '.');" +
  "(v < 0 ? '-' : '') + i + (s[1] ? ',' + s[1] : '')";
autoInk(num);
keys(tr(num, "opacity"), [[0, 0], [0.12, 100]], "out");
blurIn(num, 0, 0.3, 2 * U);
if (pre) { keys(tr(pre, "opacity"), [[0.05, 0], [0.25, 100]], "out"); autoInk(pre); }
if (suf) { keys(tr(suf, "opacity"), [[0.05, 0], [0.25, 100]], "out"); }
// lovitura de la final: cifra se umflă o dată
keys(tr(num, "scale"), [[t1, [100, 100]], [t1 + 0.09, [107, 107]], [t1 + 0.3, [100, 100]]], "out");
var by = cy + nb.h / 2 + 2.2 * U;
if (showBar) {
  var track = rect(total, 1.4 * U, S.ink, { x: W / 2, y: by }); keys(tr(track, "opacity"), [[0, 0], [0.2, 22]], "out");
  var bar = wipeLine(W / 2, by, total, 1.4 * U, S.accent, 0.12, t1 - 0.12, "left");
  var frac = Math.max(0, Math.min(1, to / 100));
  tr(bar, "scale").setValueAtKey(2, [100 * frac, 100]);
}
if (lab) { tr(lab, "position").setValue([W / 2, by + barH / 2 + 1.8 * U + box(lab).h / 2]); autoInk(lab); reveal(lab, { at: 0.3, dur: 0.5, by: "words", y: 2 * U }); }
exitAll();
