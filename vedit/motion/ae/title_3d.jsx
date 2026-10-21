// @help: titlu 3D: cuvântul uriaș intră literă cu literă din adânc (rotit, din blur, cu motion blur real), camera împinge lent, o linie în accent se desenează sub el; rândurile mici (top / bottom) intră din blur. Cu behind=true capul îl acoperă ~30%. Pe cuvântul-cheie al frazei, o dată la 6-10 s
// @params: {"word": "str*", "top": "str", "bottom": "str", "tone": "ink|accent", "position": "top|center|bottom|head", "line": "bool", "order": "left|random|center"}
// @dur: [1.4, 4.5]
// @hits: [["whoosh", 0.0, -4], ["impact", 0.45, 0]]
// @behind_ok: true

var push = 220;                                    // cât împinge camera (px pe Z): cuvântul crește ~10%
var word = text(P.word, { font: S.font_huge_ps, size: (VERTICAL ? 30 : 24) * U, z3d: true,
                          color: P.tone === "accent" ? S.accent : S.ink, tracking: 10 });
fit(word, W * 0.84 / (1 + push / 2400));           // loc pentru creșterea din cameră, fără să iasă din cadru
var wb = box(word), topL = null, botL = null;
if (P.top) topL = fit(text(P.top, { font: S.font_body_ps, size: 4.4 * U, z3d: true, color: S.ink }), W * 0.8);
if (P.bottom) botL = fit(text(P.bottom, { font: S.font_body_ps, size: 4 * U, z3d: true, color: S.ink }), W * 0.8);
var gap = 1.4 * U, th = topL ? box(topL).h + gap : 0, bh = botL ? box(botL).h + gap : 0;

// unde stă: în spatele capului (baza pe frunte), deasupra capului, sau unde cere position
var pos = P.position || (FACE ? (BEHIND ? "behind" : "head") : "center"), cy;
if (pos === "behind") cy = headBase(wb.h) - wb.h / 2;
else if (pos === "top") cy = H * (VERTICAL ? 0.2 : 0.25) + th;
else if (pos === "bottom") cy = H * (VERTICAL ? 0.62 : 0.72) - bh;
else if (pos === "center") cy = H * 0.45;
else cy = slot(wb.h + th + bh, "head") + (th - bh) / 2;
tr(word, "position").setValue([W / 2, cy, 0]);
if (topL) tr(topL, "position").setValue([W / 2, cy - wb.h / 2 - gap - box(topL).h / 2, 0]);
if (botL) tr(botL, "position").setValue([W / 2, cy + wb.h / 2 + gap + box(botL).h / 2, 0]);

autoInk(word); if (topL) autoInk(topL); if (botL) autoInk(botL);

// literele: din adânc și de jos, rotite, cu blur; offset-ul selectorului le aduce pe rând
var a = reveal(word, { at: 0.05, dur: 0.55, y: 9 * U, z: -600, rot: -18, blur: 2.2 * U, ease: "snap",
                       random: P.order === "random" });
if (P.order === "center") a.adv.property("shape").setValue(4);
if (topL) reveal(topL, { at: 0, dur: 0.45, by: "words", y: 2 * U });
if (botL) reveal(botL, { at: 0.35, dur: 0.45, by: "words", y: 2 * U });

if (P.line !== false) {
  var ln = wipeLine(W / 2, cy + wb.h / 2 + (botL ? bh + gap : gap * 1.2), wb.w * 0.92, 1.1 * U, S.accent, 0.5, 0.45, "left");
  ln.threeDLayer = true;
}
camera({ push: push });
exitAll();
