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
          var c = w.cam;
          camera.position.set(c.x, c.y, c.z);
          camera.lookAt(c.tx, c.ty, c.tz);
          camera.updateMatrixWorld();
          renderer.render(scene, camera);
          w.labels.forEach(function (l) {
            var v = l.p.clone().project(camera);
            l.el.style.left = ((v.x + 1) / 2 * V.W) + "px";
            l.el.style.top = ((1 - v.y) / 2 * V.H) + "px";
          });
        }
      };
      V.onFrame = w.frame;
      window.ILL_last = w;   // pentru depanare
      return w;
    }
  };
  window.ILL = ILL;
})();
