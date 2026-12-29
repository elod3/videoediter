// @help: explozie grafică pe o lovitură: raze care țâșnesc din centru și se trag după ele (trim paths), un inel care se lărgește și se subțiază, un flash scurt; în accent. Implicit deasupra capului. Sub un cuvânt-lovitură sau pe un „stop”, maxim o dată-de două ori pe clip; cu behind=true pornește din spatele capului
// @params: {"x": "num", "y": "num", "rays": "num", "size": "num", "tone": "accent|ink"}
// @dur: [0.6, 2]
// @hits: [["impact", 0.04, -2]]
// @behind_ok: true
var cx = (P.x != null ? P.x : FACE ? FACE.x + FACE.w / 2 : 0.5) * W;
var cy = (P.y != null ? P.y : FACE ? (BEHIND ? FACE.y + FACE.h * 0.2 : FACE.y - FACE.h * 0.35) : 0.4) * H;
var R = (P.size || (FACE ? Math.max(FACE.w * 1.2, 0.3) : 0.4)) * W / 2, col = P.tone === "ink" ? S.ink : S.accent;
var nR = Math.max(6, Math.min(24, Math.round(P.rays || 14)));
var t0 = 0.02, d = Math.min(0.55, DUR * 0.6);
var rays = comp.layers.addShape(); rays.name = "rays";
var g = rays.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group"), v = g.property("ADBE Vectors Group");
var sh = new Shape(); sh.vertices = [[0, -R * 0.35], [0, -R]]; sh.closed = false;
v.addProperty("ADBE Vector Shape - Group").property("ADBE Vector Shape").setValue(sh);
var st = v.addProperty("ADBE Vector Graphic - Stroke");
st.property("ADBE Vector Stroke Color").setValue(rgb(col)); st.property("ADBE Vector Stroke Width").setValue(1.1 * U);
st.property("ADBE Vector Stroke Line Cap").setValue(2);
var tp = v.addProperty("ADBE Vector Filter - Trim");
keys(tp.property("ADBE Vector Trim End"), [[t0, 0], [t0 + d * 0.55, 100]], "snap");
keys(tp.property("ADBE Vector Trim Start"), [[t0 + d * 0.25, 0], [t0 + d, 100]], "out");
var rp = v.addProperty("ADBE Vector Filter - Repeater");
rp.property("ADBE Vector Repeater Copies").setValue(nR);
var rt = rp.property("ADBE Vector Repeater Transform");   // în EffectCraft: ADBE Vector Rotation / Position
rt.property("ADBE Vector Rotation").setValue(360 / nR);
rt.property("ADBE Vector Position").setValue([0, 0]);
tr(rays, "position").setValue([cx, cy]);
var ring = ellipse(R * 0.9, col, { x: cx, y: cy, stroke: 1.6 * U });
keys(tr(ring, "scale"), [[t0, [30, 30]], [t0 + d, [150, 150]]], "out");
keys(tr(ring, "opacity"), [[t0 + d * 0.4, 100], [t0 + d, 0]], "in");
var flash = ellipse(R * 0.5, col, { x: cx, y: cy });
keys(tr(flash, "scale"), [[t0, [0, 0]], [t0 + 0.08, [100, 100]], [t0 + 0.25, [140, 140]]], "out");
keys(tr(flash, "opacity"), [[t0, 90], [t0 + 0.25, 0]], "out");
