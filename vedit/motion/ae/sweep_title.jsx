// @help: cuvânt de brand care se dezvăluie elegant: literele se strâng din tracking larg, o mască moale îl descoperă de la stânga, apoi o lumină trece peste el (CC Light Sweep) și rămâne o strălucire discretă. Pe numele unui produs, al firmei sau al ideii centrale; nu pe orice cuvânt
// @params: {"word": "str*", "sub": "str", "tone": "accent|ink", "position": "top|center|head"}
// @dur: [1.6, 5]
// @hits: [["whoosh", 0.0, -6], ["pop", 0.75, -4]]
var col = P.tone === "ink" ? S.ink : S.accent;
var w = fit(text(P.word, { font: S.font_display_ps, size: (VERTICAL ? 16 : 13) * U, color: col, tracking: 60, z3d: true }), W * 0.86);
var sub = P.sub ? fit(text(P.sub, { font: S.font_body_ps, size: 4 * U, color: S.ink, tracking: 120 }), W * 0.8) : null;
var wb = box(w), sh = sub ? box(sub).h + 2.4 * U : 0;
var pos = P.position || (FACE ? "head" : "center");
var cy = pos === "top" ? H * 0.2 : pos === "center" ? H * 0.45 : slot(wb.h + sh, "head") - sh / 2;
tr(w, "position").setValue([W / 2, cy, 0]);
autoInk(w);
// tracking: de la larg la strâns (literele se adună), pe tot cuvântul
var a = animator(w, "track");
var ta = a.props.addProperty("ADBE Text Tracking Amount");
keys(ta, [[0, 220], [0.9, 0]], "out");
var lw = fx(w, "Linear Wipe", { "Wipe Angle": 270, "Feather": 160 });
keys(lw.property("Transition Completion"), [[0, 100], [0.7, 0]], "out");
var sw = fx(w, "CC Light Sweep", { "Width": 170, "Sweep Intensity": 55, "Direction": -25, "Shape": 2, "Edge Intensity": 30 });
var r = w.sourceRectAtTime(0, false);
var my = r.top + r.height / 2;      // centrul luminii pe mijlocul literelor (în coordonatele stratului de text)
keys(sw.property("Center"), [[0.6, [r.left - 300, my]], [1.5, [r.left + r.width + 300, my]]], "inout");
fx(w, "Glow", { "Glow Threshold": 55, "Glow Radius": 30, "Glow Intensity": 0.6 });
if (sub) {
  tr(sub, "position").setValue([W / 2, cy + wb.h / 2 + 2.4 * U + box(sub).h / 2]);
  autoInk(sub);
  reveal(sub, { at: 0.55, dur: 0.6, by: "words", y: 1.5 * U });
}
camera({ push: 120 });
exitAll();
