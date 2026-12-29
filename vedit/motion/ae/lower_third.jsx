// @help: nume + rol, modern: o bară în accent se trage, un panou închis se deschide din ea, numele intră literă cu literă, rolul cuvânt cu cuvânt din blur. Pe vertical stă deasupra subtitrărilor (sau sus), pe orizontal stânga-jos. Prima apariție a unui vorbitor, 2,5-4 s
// @params: {"name": "str*", "role": "str", "position": "top|bottom"}
// @dur: [2.2, 5]
// @hits: [["swipe", 0.0, -4], ["click", 0.45, -8]]
var nm = text(P.name, { font: S.font_display_ps, size: (VERTICAL ? 6 : 4.6) * U, color: "#FFFFFF", align: "left" });
var rl = P.role ? text(P.role, { font: S.font_body_ps, size: (VERTICAL ? 3.6 : 2.8) * U, color: S.accent, align: "left", tracking: 40 }) : null;
fit(nm, W * 0.78); if (rl) fit(rl, W * 0.78);
var nb = box(nm), rb = rl ? box(rl) : { w: 0, h: 0 };
var padX = 3 * U, padY = 2.2 * U, gap = rl ? 1 * U : 0;
var pw = Math.max(nb.w, rb.w) + padX * 2, ph = nb.h + gap + rb.h + padY * 2;
var x0 = VERTICAL ? W * 0.06 : W * 0.05;
var cy = P.position === "top" ? H * (VERTICAL ? 0.12 : 0.1) + ph / 2 :
         P.position === "bottom" ? H * (VERTICAL ? 0.62 : 0.84) - ph / 2 : slot(ph, VERTICAL ? "low" : "bottom");
var panel = rect(pw, ph, S.dark, { x: x0 + 1.2 * U + pw / 2, y: cy });
tr(panel, "anchor").setValue([-pw / 2, 0]); tr(panel, "position").setValue([x0 + 1.2 * U, cy]);
keys(tr(panel, "scale"), [[0.12, [0, 100]], [0.5, [100, 100]]], "snap");
keys(tr(panel, "opacity"), [[0.12, 0], [0.2, 92]], "out");
var bar = rect(1.2 * U, ph, S.accent, { x: x0 + 0.6 * U, y: cy });
keys(tr(bar, "scale"), [[0, [100, 0]], [0.22, [100, 100]]], "snap");
tr(nm, "anchor").setValue([0, nm.sourceRectAtTime(0, false).top + nb.h / 2]);
tr(nm, "position").setValue([x0 + 1.2 * U + padX, cy - ph / 2 + padY + nb.h / 2]);
reveal(nm, { at: 0.3, dur: 0.5, y: 2.5 * U, blur: 0.8 * U, ease: "snap" });
if (rl) {
  tr(rl, "anchor").setValue([0, rl.sourceRectAtTime(0, false).top + rb.h / 2]);
  tr(rl, "position").setValue([x0 + 1.2 * U + padX, cy - ph / 2 + padY + nb.h + gap + rb.h / 2]);
  reveal(rl, { at: 0.5, dur: 0.5, by: "words", y: 1.2 * U });
}
// ordinea straturilor: ultimul creat stă deasupra (ca în AE), deci textul trece înapoi peste panou
if (rl) rl.moveToBeginning();
nm.moveToBeginning();
exitAll();
