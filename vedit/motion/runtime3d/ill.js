/* Scenele ilustrate (blocurile ill_*): un om care face ceva, într-o lume 3D monocromă, ca la editorii lui Iman.
 *
 * Personajul: manechinul fără față din Universal Animation Library (Quaternius, CC0), 43 de animații (ual.glb).
 * Totul e funcție de t (protocolul OpenFilm / regula motorului): animațiile personajului nu curg în timp real,
 * ci primesc la fiecare cadru timpul exact (play() = segmente [t0, t1) cu clipul lor; tranziție de 0,25 s între ele),
 * iar pozițiile și camera sunt obiecte mișcate de V.tl (GSAP), citite în onFrame.
 *
 * Culoarea (skill color-theory): lumea e o singură nuanță în trei valori (podea, decor, cer), omul e cel mai
 * luminos lucru din cadru, iar UN singur obiect (ținta, cifra) e în accentul cald. Textul e HTML, cu fonturile stilului.
 */
(function () {
  "use strict";

  function hex(c) { return new THREE.Color(c); }
  function rnd(seed) {  // pseudo-aleator stabil (decorul e același la fiecare randare)
    var s = seed >>> 0 || 1;
    return function () { s = (s + 0x6D2B79F5) >>> 0; var x = Math.imul(s ^ (s >>> 15), s | 1);
      x ^= x + Math.imul(x ^ (x >>> 7), x | 61); return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
  }

  var ILL = {
    load: function () {
      return new Promise(function (ok, bad) {
        new THREE.GLTFLoader().load("ual.glb", ok, undefined, function (e) { bad(new Error("ual.glb: " + (e && e.message || e))); });
      });
    },

    /* lumea: renderer peste tot cadrul, o nuanță (hue din accent sau P.hue), ceață, lumină de film (key + rim) */
    world: function (V, opts) {
      opts = opts || {};
      var css = getComputedStyle(document.documentElement);
      var accent = (css.getPropertyValue("--accent").trim() || "#F5C542");
      var base = hex(opts.hue || V.P.hue || "#3D5AFE");
      var hsl = {}; base.getHSL(hsl);
      var tone = function (l, s) { return new THREE.Color().setHSL(hsl.h, Math.min(1, (s == null ? hsl.s : s)), l); };
      var canvas = document.createElement("canvas");
      canvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%";
      document.getElementById("stage").appendChild(canvas);
      var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: false, preserveDrawingBuffer: true });
      renderer.setPixelRatio(1);
      renderer.setSize(V.W, V.H, false);
      renderer.outputEncoding = THREE.sRGBEncoding;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 0.9;
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      var scene = new THREE.Scene();
      // trei valori ale aceleiași nuanțe: cer închis, podea medie, decor între ele; omul e cel mai luminos (color-theory)
      var sky = tone(0.10, 0.6), floor = tone(0.20, 0.55), mid = tone(0.30, 0.55), light = tone(0.80, 0.25);
      scene.background = sky;
      scene.fog = new THREE.Fog(sky, opts.fogNear || 9, opts.fogFar || 26);
      var camera = new THREE.PerspectiveCamera(opts.fov || (V.vertical ? 42 : 30), V.W / V.H, 0.1, 200);
      scene.add(new THREE.HemisphereLight(tone(0.75, 0.4), tone(0.08, 0.6), 0.55));
      var key = new THREE.DirectionalLight(0xffffff, 1.35);
      key.position.set(-4, 9, 6); key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);
      var sc = key.shadow.camera; sc.left = -14; sc.right = 14; sc.top = 14; sc.bottom = -14; sc.far = 40;
      key.shadow.bias = -0.0005;
      scene.add(key);
      var rim = new THREE.DirectionalLight(tone(0.8, 0.6), 0.9);  // contur din spate: omul se desparte de fundal
      rim.position.set(3, 4, -8); scene.add(rim);
      var ground = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.MeshStandardMaterial({ color: floor, roughness: 0.95 }));
      ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
      var w = {
        V: V, THREE: THREE, scene: scene, camera: camera, renderer: renderer, key: key,
        colors: { sky: sky, floor: floor, mid: mid, light: light, accent: hex(accent), accentCss: accent, tone: tone },
        cam: { x: 0, y: 1.6, z: 8, tx: 0, ty: 1.1, tz: 0 },   // mișcate de GSAP; citite la fiecare cadru
        people: [], labels: [], tickers: [],
        mat: function (c, rough) { return new THREE.MeshStandardMaterial({ color: c, roughness: rough == null ? 0.8 : rough }); },
        /* obiectul cald: culoarea exactă a accentului, neatinsă de lumină și de tone mapping (se citește de departe) */
        hot: function (m) { m.material = new THREE.MeshBasicMaterial({ color: w.colors.accent, toneMapped: false }); return m; },
        box: function (wd, ht, dp, color, x, y, z) {
          var m = new THREE.Mesh(new THREE.BoxGeometry(wd, ht, dp), w.mat(color));
          m.position.set(x || 0, (y || 0) + ht / 2, z || 0); m.castShadow = m.receiveShadow = true; scene.add(m); return m;
        },
        /* orizontul: blocuri de clădiri în nuanța lumii, mai închise în depărtare (adâncime fără detalii care distrag) */
        skyline: function (seed, zFrom, zTo, xSpan, clear) {
          var r = rnd(seed || 7);
          for (var i = 0; i < 46; i++) {
            var hgt = 2 + r() * 9, wd = 1 + r() * 2.5, z = zFrom - r() * (zFrom - zTo);
            var c = tone(0.13 + 0.08 * r(), 0.55);
            var x = (r() - 0.5) * (xSpan || 60);
            if (Math.abs(x) < (clear || 0) + wd / 2) x += (x < 0 ? -1 : 1) * ((clear || 0) + wd);  // culoarul scenei rămâne liber
            var b = w.box(wd, hgt, wd, c, x, 0, z);
            b.castShadow = false;
          }
        },
        /* un om: manechinul cu culoarea lui și segmentele de animație programate pe timp */
        person: function (gltf, opts2) {
          opts2 = opts2 || {};
          var root = THREE.SkeletonUtils.clone(gltf.scene);
          var col = opts2.color ? hex(opts2.color) : light;
          root.traverse(function (o) {
            if (o.isMesh) { o.castShadow = true; o.material = new THREE.MeshStandardMaterial({ color: col, roughness: 0.55 }); }
          });
          root.scale.setScalar(opts2.scale || 1);
          scene.add(root);
          var mixer = new THREE.AnimationMixer(root);
          var clips = {};
          gltf.animations.forEach(function (a) { clips[a.name] = a; });
          var p = { root: root, mixer: mixer, segs: [], pos: { x: 0, y: 0, z: 0, ry: 0 },
            /* play(nume, t0, t1, {speed, from, hold}): clipul rulează în [t0, t1); hold = rămâne pe ultimul cadru */
            play: function (name, t0, t1, o) {
              if (!clips[name]) throw new Error("animație necunoscută: " + name);
              o = o || {};
              // o acțiune proprie pe segment: clipAction(clip) întoarce ACEEAȘI acțiune pentru același clip, iar două
              // segmente cu aceeași animație (o săritură repetată) și-ar suprascrie greutatea (manechinul cade în T)
              var act = mixer.clipAction(clips[name].clone());
              act.play();
              p.segs.push({ act: act, t0: t0, t1: t1, speed: o.speed || 1, from: o.from || 0, hold: !!o.hold,
                            dur: clips[name].duration, loop: /_Loop$/.test(name) && !o.hold });
              return p;
            },
            at: function (t) {
              var fade = 0.25, total = 0;
              p.segs.forEach(function (s) {
                var w2 = 0;
                if (t >= s.t0 - fade && t < s.t1 + fade) {
                  w2 = Math.min(1, (t - (s.t0 - fade)) / fade, (s.t1 + fade - t) / fade);
                  if (s === p.segs[0] && t < s.t0) w2 = 1;          // înaintea primului: stă în prima poză
                }
                if (s === p.segs[p.segs.length - 1] && t >= s.t1) w2 = 1;  // după ultimul: rămâne în ultima poză
                var lt = Math.max(0, Math.min(t, s.t1) - s.t0) * s.speed + s.from;
                s.act.time = s.loop ? lt % s.dur : Math.min(lt, s.dur - 1e-3);
                s.act.setEffectiveWeight(w2);
                total += w2;
              });
              if (total > 0) p.segs.forEach(function (s) { s.act.setEffectiveWeight(s.act.getEffectiveWeight() / total); });
              mixer.update(0);
              root.position.set(p.pos.x, p.pos.y, p.pos.z);
              root.rotation.y = p.pos.ry;
            }
          };
          w.people.push(p);
          return p;
        },
        /* o etichetă HTML lipită de un punct din scenă (textul are fonturile și culorile stilului) */
        label: function (text, x, y, z, cls) {
          var el = V.el("div", "display ill-label " + (cls || ""));
          V.text(el, text);
          var l = { el: el, p: new THREE.Vector3(x, y, z) };
          w.labels.push(l);
          return el;
        },
        frame: function (t) {
          w.people.forEach(function (p) { p.at(t); });
          w.tickers.forEach(function (f) { f(t); });
          (w.before || []).forEach(function (f) { f(t); });   // după om și cameră, înainte de desen (parallax)
          var c = w.cam;
          var cm = w.camera;
          cm.position.set(c.x, c.y, c.z);
          cm.lookAt(c.tx, c.ty, c.tz);
          cm.updateMatrixWorld();
          renderer.render(scene, cm);
          w.labels.forEach(function (l) {
            var v = l.p.clone().project(w.camera);
            // eticheta nu iese din cadru: când obiectul e pe margine, textul se oprește la marginea sigură
            var half = (l.el.offsetWidth || 0) / 2, m = V.W * 0.05;
            l.el.style.left = Math.min(Math.max((v.x + 1) / 2 * V.W, m + half), V.W - m - half) + "px";
            l.el.style.top = ((1 - v.y) / 2 * V.H) + "px";
          });
        }
      };
      V.onFrame = w.frame;
      window.ILL_last = w;   // pentru depanare
      return w;
    }
  };
  /* ILL.flat(V, opts): aceeași lume, desenată PLAT (2D): cameră ortografică din profil, fără perspectivă, umbrire
     „cel” în două tonuri (partea luminată / partea din umbră, fără degradeuri), fără ceață, fundal din forme plate.
     Mișcarea omului rămâne cea reală (aceleași animații). Stil: plat, dar ancorat în realitate (proporții de om,
     nu Corporate Memphis); o nuanță + obiectul cald. */
  ILL.flat = function (V, opts) {
    opts = opts || {};
    var w = ILL.world(V, opts);
    var C = w.colors;
    var r = w.renderer, sc = w.scene;
    r.toneMapping = THREE.NoToneMapping;
    r.shadowMap.enabled = false;
    sc.fog = null;
    // lumina: o direcție din stânga-sus + ambient; MeshToon cu 2 trepte = partea luminată și umbra, tăiate curat
    sc.children.slice().forEach(function (o) { if (o.isLight) sc.remove(o); });
    sc.add(new THREE.AmbientLight(0xffffff, 0.42));
    var sun = new THREE.DirectionalLight(0xffffff, 0.62); sun.position.set(-3, 5, 6); sc.add(sun);
    var steps = new Uint8Array([120, 255]);   // umbra la ~jumătate: cele două tonuri se văd (nu alb pur)
    var grad = new THREE.DataTexture(steps, 2, 1, THREE.RedFormat);
    grad.minFilter = grad.magFilter = THREE.NearestFilter; grad.needsUpdate = true;
    w.toon = function (c) { return new THREE.MeshToonMaterial({ color: c, gradientMap: grad }); };
    w.mat = function (c) { return w.toon(c); };
    // podeaua: banda plată de jos (nu un plan în perspectivă)
    sc.children.forEach(function (o) { if (o.isMesh && o.geometry && o.geometry.type === "PlaneGeometry") o.visible = false; });
    // camera ortografică: „înălțimea” cadrului în metri (span); urmărită prin w.cam.x / y ca la 3D
    var span = opts.span || (V.vertical ? 6.2 : 4.2);
    var cam = new THREE.OrthographicCamera(-span * V.W / V.H / 2, span * V.W / V.H / 2, span / 2, -span / 2, 0.1, 100);
    w.camera = cam;
    w.cam = { x: 0, y: span * 0.32, z: 20, tx: 0, ty: span * 0.32, tz: 0 };
    w.span = span;
    // omul: culoarea luminoasă în două tonuri
    var person = w.person;
    w.person = function (gltf, o2) {
      var p = person(gltf, o2);
      p.root.traverse(function (m) { if (m.isMesh) { m.material = w.toon(o2 && o2.color ? new THREE.Color(o2.color) : C.light); m.castShadow = false; } });
      return p;
    };
    w.hot = function (m) { m.material = new THREE.MeshBasicMaterial({ color: C.accent }); return m; };
    w.box = function (wd, ht, dp, color, x, y, z) {
      var m = new THREE.Mesh(new THREE.BoxGeometry(wd, ht, dp), w.toon(color));
      m.position.set(x || 0, (y || 0) + ht / 2, z || 0); sc.add(m); return m;
    };
    /* un plan plat de decor (parallax): dreptunghiuri cu colțuri rotunjite, în nuanța lumii, la adâncimea z
       (cu cât mai departe, cu atât mai închis și mai lent: factor = cât urmărește camera) */
    w.layers = [];
    w.backdrop = function (seed, z, tone, factor, count, hMin, hMax, gapX) {
      var g = new THREE.Group(); g.position.z = z;
      var rr = (function (s) { return function () { s = (s * 1103515245 + 12345) >>> 0; return s / 4294967296; }; })(seed || 3);
      var x = -30;
      for (var i = 0; i < (count || 40); i++) {
        var wd = 0.8 + rr() * 1.8, ht = (hMin || 1) + rr() * ((hMax || 4) - (hMin || 1));
        var shape = new THREE.Shape(), rad = Math.min(0.18, wd * 0.2);
        shape.moveTo(0, 0); shape.lineTo(0, ht - rad); shape.quadraticCurveTo(0, ht, rad, ht);
        shape.lineTo(wd - rad, ht); shape.quadraticCurveTo(wd, ht, wd, ht - rad); shape.lineTo(wd, 0);
        var m = new THREE.Mesh(new THREE.ShapeGeometry(shape), new THREE.MeshBasicMaterial({ color: tone }));
        m.position.set(x, 0, 0); g.add(m);
        x += wd + (gapX || 0.15) + rr() * 0.4;
      }
      sc.add(g);
      w.layers.push({ g: g, f: factor || 0.5 });
      return g;
    };
    /* primul plan: forme joase, întunecate, care trec PRIN FAȚA scenei mai repede decât camera (adâncime) */
    w.foreground = function (seed, tone, factor) {
      var g = w.backdrop(seed, 3, tone || C.tone(0.08, 0.6), factor == null ? -0.6 : factor, 30, 0.2, 0.7, 1.6);
      return g;
    };
    w.ground = function (y, tone) {
      var m = new THREE.Mesh(new THREE.PlaneGeometry(400, 40), new THREE.MeshBasicMaterial({ color: tone || C.floor }));
      m.position.set(0, (y || 0) - 20, 1); sc.add(m); return m;
    };
    // planurile îndepărtate merg mai încet; calculate DUPĂ ce omul și camera sunt la t (altfel ar folosi camera
    // cadrului anterior și imaginea ar depinde de ordinea cadrelor)
    w.before = [function () { w.layers.forEach(function (l) { l.g.position.x = w.cam.x * (1 - l.f); }); }];
    return w;
  };
  window.ILL = ILL;
})();
