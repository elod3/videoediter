/* Runtime-ul comun al blocurilor de motion.
 *
 * Fiecare bloc definește `function build(V)` și pune animațiile pe V.tl (o cronologie GSAP OPRITĂ).
 * Randatorul (vedit/motion/engine.py) cheamă window.__vedit.seek(t) pentru fiecare cadru și face captura.
 * Parametrii vin din JSON (#vedit-data) și se pun în pagină DOAR ca text (V.text), niciodată ca HTML.
 */
(function () {
  "use strict";
  window.__vedit = { ready: false, seek: function () { return false; } };
  // Math.random repornește dintr-o sămânță a lui t la fiecare cadru (ca în protocolul OpenFilm): ScrambleText și
  // orice bloc cu „aleator” desenează la fel cadrul t, chiar dacă bucățile de randare pornesc din mijloc
  var _rs = 1;
  var seed = function (t) { _rs = (Math.round(t * 1000) * 2654435761) >>> 0 || 1; };
  Math.random = function () {
    _rs = (_rs + 0x6D2B79F5) >>> 0;
    var x = _rs;
    x = Math.imul(x ^ (x >>> 15), x | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
  try {
    var D = JSON.parse(document.getElementById("vedit-data").textContent);
    var P = D.params || {}, S = D.style || {}, W = D.width, H = D.height, DUR = D.duration;
    // protocolul OpenFilm (github.com/openfilm/openfilm, SPEC.md §2): blocul e și o pagină de film, deschisă în
    // OpenFilm Studio de pachetul `openfilm_export` (vedit/openfilm.py). frame(t) = același seek ca la randare.
    var filmReady;
    window.film = {
      duration: DUR,
      ready: new Promise(function (r) { filmReady = r; }),
      frame: function (t) { window.__vedit.seek(t); }
    };
    // 1u = 1% din latura mică; pe vertical +20%, ca textul să se citească pe telefon (acolo cadrul e îngust)
    var u = Math.min(W, H) / 100 * (H > W ? 1.2 : 1);
    var root = document.documentElement.style;
    var c = S.colors || {};
    var vars = {
      "--W": W + "px", "--H": H + "px", "--u": u + "px",
      "--font-display": S.font_display || "Montserrat", "--font-body": S.font_body || "Montserrat",
      "--font-accent": S.font_accent || S.font_display || "Montserrat",
      "--fvs": S.fvs || "normal",
      // tipografia în 3 registre (stack_title, orbit_words): cuvântul uriaș condensat + scrisul de mână
      "--font-huge": S.font_huge || "League Gothic", "--font-script": S.font_script || "Kaushan Script",
      "--w-display": S.weight_display || 800, "--w-body": S.weight_body || 500,
      "--stretch-display": (S.stretch_display || 100) + "%", "--stretch-body": (S.stretch_body || 100) + "%",
      "--case": S.text_case || "none", "--track": (S.tracking || 0) + "em",
      "--lh-display": S.line_height || 1.02,
      "--ink": c.ink || "#ffffff", "--muted": c.muted || "rgba(255,255,255,.7)",
      // textul pus direct pe filmare (nu pe panou): la stilurile cu panouri deschise rămâne alb
      "--ink-free": c.ink_free || c.ink || "#ffffff", "--muted-free": c.muted_free || c.muted || "rgba(255,255,255,.75)",
      "--accent": c.accent || "#f5c542", "--panel": c.panel || "rgba(14,16,20,.86)",
      "--bg": c.bg || "#0b0d10", "--bg2": c.bg2 || "#16191f", "--line": c.line || "rgba(255,255,255,.12)",
      "--radius": (S.radius == null ? 2.2 : S.radius) * u + "px", "--shadow": S.shadow == null ? 0.35 : S.shadow,
      "--grain": S.grain || 0
    };
    for (var k in vars) root.setProperty(k, vars[k]);

    if (S.panels === false) document.getElementById("stage").classList.add("nopanel");
    // blocul în spatele persoanei se randează în două treceri: „back” fără elementele .fg, „front” doar cu ele
    if (P._layer === "back" || P._layer === "front") document.documentElement.classList.add("layer-" + P._layer);
    gsap.registerPlugin(SplitText, ScrambleTextPlugin, DrawSVGPlugin, CustomEase);
    // curbele vin din stil; implicit un „expo out” moale: pornește repede, se așază lent
    CustomEase.create("vIn", S.ease_in || "0.16,1,0.3,1");
    CustomEase.create("vOut", S.ease_out || "0.7,0,0.84,0");
    CustomEase.create("vPop", S.ease_pop || "0.34,1.56,0.64,1");

    // lazy: false: GSAP amână prima desenare a unui tween până la următorul tick; la un seek direct (o bucată de
    // randare pornită din mijloc) captura ar prinde literele încă neaplicate. Fără amânare, cadrul t e mereu același.
    gsap.defaults({ lazy: false });
    // un easing cu overshoot (vPop urcă la 1.56) duce blur(6px)→blur(0px) pe sub zero: blur(-0.3px) e CSS invalid,
    // browserul îl ignoră și rămâne valoarea VECHE (neclar la un seek direct, clar după cadrul dinainte). Orice blur
    // negativ devine 0, în toate tween-urile (și în stilurile cu easing propriu).
    var noNegBlur = function (v) { return String(v).replace(/blur\(\s*-[\d.e-]+px\s*\)/g, "blur(0px)"); };
    var guard = function (vars) {
      if (vars && typeof vars === "object" && vars.filter != null) {
        var mods = vars.modifiers || {}, own = mods.filter;
        mods.filter = own ? function (v, t) { return noNegBlur(own(v, t)); } : noNegBlur;
        vars.modifiers = mods;
      }
    };
    [gsap.core.Timeline.prototype, gsap].forEach(function (o) {
      ["to", "fromTo", "from"].forEach(function (m) {
        var orig = o[m];
        o[m] = function () { guard(arguments[m === "fromTo" ? 2 : 1]); return orig.apply(this, arguments); };
      });
    });
    var tl = gsap.timeline({ paused: true, defaults: { ease: "vIn", duration: S.dur_in || 0.7, lazy: false } });
    var outDur = S.dur_out == null ? 0.45 : S.dur_out;

    var scene = P._scene || {};
    var V = {
      P: P, S: S, W: W, H: H, DUR: DUR, u: u, tl: tl, vertical: H > W,
      // ce e sub bloc (Motion.scene): fața [x, y, w, h] în cadru (0..1) sau null, luminozitatea pe 3 benzi
      face: scene.face && scene.face.length === 4 ? { x: scene.face[0], y: scene.face[1], w: scene.face[2], h: scene.face[3] } : null,
      luma: scene.luma || null,
      luma12: scene.luma12 || null,
      // textul liber pus pe zona dintr-o bandă deschisă devine închis (altfel alb pe alb nu se citește)
      autoInk: function (e, yFrac, over) {
        if (!V.luma) return;
        var L = V.luma12 && V.luma12.length ? V.luma12 : V.luma, n = L.length;
        var b = L[Math.min(n - 1, Math.max(0, Math.floor((yFrac == null ? .5 : yFrac) * n)))];
        if (b > (over == null ? 0.62 : over)) e.classList.add("on-light");
      },
      // unde cade baza cuvântului uriaș pus în spatele capului (px): capul (creștetul e cam la un sfert din fața
      // detectată deasupra ei) acoperă ~30% din înălțimea literelor; niciodată mai jos de mijlocul feței
      headBase: function (wordH) {
        var f = V.face;
        return Math.min((f.y - 0.25 * f.h) * H + 0.3 * wordH, (f.y + 0.42 * f.h) * H);
      },
      outAt: Math.max(0.3, DUR - outDur), outDur: outDur, noExit: false,
      blur: (S.blur_in == null ? 1.2 : S.blur_in) * u, stagger: S.stagger == null ? 0.06 : S.stagger,
      img: function (key) { return D.images && D.images[key] ? D.images[key] : null; },
      el: function (tag, cls, parent) {
        var e = document.createElement(tag || "div");
        if (cls) e.className = cls;
        (parent || document.getElementById("stage")).appendChild(e);
        return e;
      },
      text: function (e, s) { e.textContent = s == null ? "" : String(s); return e; },
      // cuvintele, fiecare într-un <span>; cele din `marks` primesc subliniere / marker animat
      words: function (e, s, marks, kind) {
        marks = (marks || []).map(function (m) { return String(m).toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""); });
        var out = [];
        String(s || "").split(/\s+/).filter(Boolean).forEach(function (w, i, arr) {
          var span = document.createElement("span");
          span.style.display = "inline-block";
          span.style.whiteSpace = "pre";
          var clean = w.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
          var marked = marks.indexOf(clean) >= 0;
          var inner = document.createElement("span");
          inner.textContent = w;
          if (marked) {
            span.className = kind === "line" ? "hl-line" : kind === "color" ? "hl" : "hl-mark";
            span.style.position = "relative"; span.style.zIndex = 0;
            if (kind !== "color") { var m = document.createElement("span"); m.className = "mark"; span.appendChild(m); }
          }
          span.appendChild(inner);
          e.appendChild(span);
          if (i < arr.length - 1) e.appendChild(document.createTextNode(" "));
          out.push({ el: span, word: inner, marked: marked, mark: span.querySelector(".mark") });
        });
        return out;
      },
      // apariția standard: blur -> clar, de jos, cu fade (semnătura stilurilor „premium”)
      reveal: function (targets, at, opts) {
        opts = opts || {};
        tl.fromTo(targets,
          { opacity: 0, y: opts.y == null ? 2.2 * u : opts.y, filter: "blur(" + (opts.blur == null ? V.blur : opts.blur) + "px)",
            scale: opts.scale || 1 },
          { opacity: 1, y: 0, filter: "blur(0px)", scale: 1, duration: opts.duration || S.dur_in || 0.7,
            stagger: opts.stagger == null ? V.stagger : opts.stagger, ease: opts.ease || "vIn" }, at || 0);
      },
      marks: function (items, at) {
        items.filter(function (w) { return w.mark; }).forEach(function (w, i) {
          tl.fromTo(w.mark, { scaleX: 0 }, { scaleX: 1, duration: 0.5, ease: "vIn" }, (at || 0.4) + i * 0.12);
        });
      },
      // poziția obiectului urmărit la timpul t (0..1 în cadru); null fără urmărire
      track: function (t) {
        var p = P._track || [];
        if (!p.length) return null;
        if (t <= p[0][0]) return { x: p[0][1], y: p[0][2] };
        for (var i = 0; i < p.length - 1; i++) {
          if (t <= p[i + 1][0]) {
            var u = (t - p[i][0]) / Math.max(p[i + 1][0] - p[i][0], 1e-6);
            return { x: p[i][1] + (p[i + 1][1] - p[i][1]) * u, y: p[i][2] + (p[i + 1][2] - p[i][2]) * u };
          }
        }
        return { x: p[p.length - 1][1], y: p[p.length - 1][2] };
      },
      onTrack: null,
      // potrivește textul în cutie: micșorează până încape (fără tăieturi pe margini)
      // cifrele în limba clipului: 12.500,5 (română, implicit) sau 12,500.5 (engleză și restul, P._lang)
      num: function (x, dec) {
        var en = P._lang && P._lang !== "ro";
        var s = Number(x).toFixed(dec || 0).split(".");
        s[0] = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, en ? "," : ".");
        return s.join(en ? "." : ",");
      },
      fit: function (e, maxW, maxH, minPx) {
        var fs = parseFloat(getComputedStyle(e).fontSize);
        var guard = 60;
        while (guard-- > 0 && fs > (minPx || 10) && (e.scrollWidth > maxW + 1 || (maxH && e.scrollHeight > maxH + 1))) {
          fs *= 0.95; e.style.fontSize = fs + "px";
        }
        return fs;
      }
    };
    window.V = V;

    // Blocul fără `position` dată de agent, așezat (chiar înainte de ieșire), nu stă peste față și nici peste
    // subtitrări (P._caps = centrul lor): conținutul lui se mută în cel mai apropiat gol liber pe verticală; dacă nu
    // încape nicăieri, se micșorează în golul cel mai mare (cel mult la 80%). Fundalurile pe tot cadrul rămân pe loc.
    function dodgeFace() {
      var stage = document.getElementById("stage");
      tl.seek(Math.max(0, V.outAt - 0.02), false);
      var move = [], box = null;
      Array.prototype.slice.call(stage.children).forEach(function (e) {
        var r = e.getBoundingClientRect();
        if (r.width * r.height <= 0.8 * W * H) move.push(e);  // fundalurile pe tot cadrul rămân pe loc
      });
      move.forEach(function (m) {  // cutia a tot ce se vede din elementele mutate (copiii pot ieși din părinte)
        [m].concat(Array.prototype.slice.call(m.querySelectorAll("*"))).forEach(function (e) {
          var r = e.getBoundingClientRect();
          if (r.width < 1 || r.height < 1 || parseFloat(getComputedStyle(e).opacity) < 0.05) return;
          box = box ? { x0: Math.min(box.x0, r.left), y0: Math.min(box.y0, r.top), x1: Math.max(box.x1, r.right),
                        y1: Math.max(box.y1, r.bottom) } : { x0: r.left, y0: r.top, x1: r.right, y1: r.bottom };
        });
      });
      tl.seek(0, false);
      if (!box || !move.length) return;
      // benzile interzise pe verticală: fața (doar dacă blocul o atinge pe orizontală) și subtitrările
      var pad = 0.025 * H, f = V.face || { x: 0, y: -1, w: 0, h: 0 }, bad = [];  // fără față: doar subtitrările
      var fx0 = f.x * W, fx1 = (f.x + f.w) * W, fy0 = f.y * H - pad, fy1 = (f.y + f.h) * H + pad;
      var ox = Math.max(0, Math.min(box.x1, fx1) - Math.max(box.x0, fx0));
      var oy = Math.max(0, Math.min(box.y1, fy1) - Math.max(box.y0, fy0));
      if (V.face && ox * oy >= 0.08 * (fx1 - fx0) * (fy1 - fy0)) bad.push([fy0, fy1]);  // sub 8% = atinge doar marginea
      if (P._caps && box.y0 < (P._caps + 0.06) * H && box.y1 > (P._caps - 0.06) * H)
        bad.push([(P._caps - 0.07) * H, (P._caps + 0.07) * H]);
      if (!bad.length) return;
      if (V.face && ox > 0) bad.push([fy0, fy1]);  // mutat, nu trebuie să ajungă nici pe față
      if (P._caps) bad.push([(P._caps - 0.07) * H, (P._caps + 0.07) * H]);
      bad.sort(function (p, q) { return p[0] - q[0]; });
      var zones = [], y = 0.04 * H;  // golurile dintre benzile interzise
      bad.forEach(function (r) { if (r[0] - y > 0.06 * H) zones.push({ a: y, b: r[0] }); y = Math.max(y, r[1]); });
      if (0.96 * H - y > 0.06 * H) zones.push({ a: y, b: 0.96 * H });
      if (!zones.length) return;
      var bh = box.y1 - box.y0, z, s = 1;
      var at = function (q, sc) { return Math.min(Math.max(box.y0, q.a), q.b - bh * sc); };  // cel mai aproape de loc
      var fits = zones.filter(function (q) { return q.b - q.a >= bh; });
      if (fits.length) {
        fits.sort(function (p, q) { return Math.abs(at(p, 1) - box.y0) - Math.abs(at(q, 1) - box.y0); });
        z = fits[0];
      } else {
        zones.sort(function (p, q) { return (q.b - q.a) - (p.b - p.a); });
        z = zones[0];
        s = Math.max(0.8, (z.b - z.a) / bh);  // mai mic de atât textul mic nu se mai citește pe telefon
      }
      // dacă nici așa nu încape, depășește spre marginea cadrului, nu spre față
      var top = Math.max(0.03 * H, at(z, s));
      var wrap = document.createElement("div");
      wrap.id = "dodge";
      wrap.style.cssText = "position:absolute;inset:0;transform-origin:" + ((box.x0 + box.x1) / 2) + "px " + box.y0 +
        "px;transform:translateY(" + (top - box.y0) + "px) scale(" + s + ")";
      stage.appendChild(wrap);
      move.forEach(function (e) { wrap.appendChild(e); });
    }

    var go = function () {
      try {
        if (typeof window.build !== "function") throw new Error("blocul nu are build(V)");
        // build poate fi asincron (scenele 3D își încarcă personajul): restul așteaptă promisiunea
        var built = window.build(V);
        if (built && typeof built.then === "function") {
          built.then(finish, function (e) { window.__vedit_error = String(e && e.stack || e); filmReady(); });
          return;
        }
        finish();
      } catch (e) { window.__vedit_error = String(e && e.stack || e); filmReady(); }
    };
    var finish = function () {
      try {
        // accentul care se schimbă în timpul blocului (roșu -> albastru pe „înainte / după”): tot ce folosește
        // var(--accent) trece lin în noua culoare, într-o treime de secundă, la P.accent_at
        if (P.accent_to) {
          var at0 = P.accent_at == null ? DUR * 0.5 : Math.min(Math.max(P.accent_at, 0), DUR);
          tl.fromTo(document.documentElement, { "--accent": getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() },
                    { "--accent": P.accent_to, duration: 0.35, ease: "power2.inOut" }, at0);
        }
        if (P._dodge && (V.face || P._caps) && !(P._track || []).length) dodgeFace();
        // styles without panels: a block's text sits straight on the footage, so where the footage under it is
        // light (sky, plywood, a white wall) its white ink would vanish. Measured per panel, like V.autoInk.
        if (S.panels === false && V.luma) {
          Array.prototype.forEach.call(document.querySelectorAll("#stage .panel"), function (e) {
            if (e.classList.contains("on-light")) return;
            var r = e.getBoundingClientRect();
            // big display text: dark ink wins from mid-grey up (white on luma 0.5 is ~3:1, dark ~6:1)
            if (r.height > 0) V.autoInk(e, (r.top + r.height / 2) / H, 0.5);
          });
        }
        if (!V.noExit) {
          // fromTo, nu to: un `to` își ia startul din ce era pe ecran la prima desenare, care depinde de ordinea cadrelor
          tl.fromTo("#stage", { opacity: 1, filter: "blur(0px)", y: 0 },
            { opacity: 0, filter: "blur(" + (0.8 * u) + "px)", y: -1.2 * u, duration: outDur, ease: "vOut", immediateRender: false },
            V.outAt);
        }
        tl.set({}, {}, DUR); // cronologia ține exact cât blocul
        // fromTo pictează startul imediat la construire: mai multe tween-uri pe același obiect (o săritură repetată)
        // lasă la t=0 startul ULTIMULUI. Un drum până la capăt și înapoi (fără callback-uri) le așază pe toate.
        tl.progress(1, true).progress(0, true);
        var path = P._track || [];
        var stage = document.getElementById("stage");
        window.__vedit.seek = function (t) {
          seed(t);  // același t = aceeași imagine, oricare ar fi ordinea cadrelor (efectele cu Math.random)
          var tt = Math.min(Math.max(t, 0), DUR);
          tl.seek(tt, false);
          if (V.onFrame) V.onFrame(tt);   // scenele 3D: personajul și camera la timpul t (mixer.setTime)
          // tween-urile care desenează din onUpdate (cifre, descifrări, lame): la un seek înapoi, înaintea startului
          // lor, GSAP nu le mai cheamă și textul rămâne cel de mai târziu; le desenăm explicit la starea lui t
          tl.getChildren(true, true, false).forEach(function (tw) {
            var cb = tw.vars && tw.vars.onUpdate;
            if (cb && tt < tw.startTime() + (tw.parent && tw.parent !== tl ? tw.parent.startTime() : 0)) {
              tw.progress(0, true); cb.call(tw);
            }
          });
          if (path.length) {  // blocul urmărește obiectul: totul se mută cu cât s-a mutat obiectul de la început
            var p = V.track(t);
            if (V.onTrack) V.onTrack(p); else gsap.set(stage, { x: (p.x - path[0][1]) * W, y: (p.y - path[0][2]) * H });
          }
          return true;
        };
        window.__vedit.ready = true;
        filmReady();
      } catch (e) { window.__vedit_error = String(e && e.stack || e); filmReady(); }
    };
    // fonturile se încarcă leneș (abia când sunt folosite): blocul și-ar măsura textul cu fontul de rezervă.
    // Le cerem pe toate ale stilului înainte de build, ca V.fit și măsurătorile să vadă fontul real.
    var want = [[S.font_display, S.weight_display], [S.font_body, S.weight_body], [S.font_accent, 400],
                [S.font_huge || "League Gothic", 400], [S.font_script || "Kaushan Script", 400], ["Montserrat", 900],
                ["Montserrat", 600]];
    var loads = document.fonts ? want.filter(function (f) { return f[0]; }).map(function (f) {
      return document.fonts.load((f[1] || 400) + " 40px \"" + f[0] + "\"").catch(function () {});
    }) : [];
    Promise.all(loads).then(function () { return document.fonts ? document.fonts.ready : null; }).then(go);
  } catch (e) { window.__vedit_error = String(e && e.stack || e); }
})();
