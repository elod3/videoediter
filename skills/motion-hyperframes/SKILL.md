---
name: motion-hyperframes
description: Compoziții HTML libere în vedit, randate de Hyperframes (blocurile hf_*), pentru ce nu există ca bloc gata făcut, cu GSAP și three.js, plus proiecte Hyperframes întregi. Folosește-l când cineva zice „Hyperframes”, „hyprframes”, „animație din cod”, „ilustrație animată”, „stil desen”, „planșă tehnică animată”, „decupaje de hârtie”, „pixel art”, sau când niciun bloc din motion_blocks nu se potrivește. Citește-l înainte de hf_script sau hf_project.
---

# HTML liber cu Hyperframes

Întâi caută un bloc existent (`motion_blocks`): e verificat și ocolește singur fața. `hf_script` e pentru o scenă
desenată anume: ilustrație, planșă, schemă, un stil care nu există.

## hf_script

`{"code": "<style>…</style><div>…</div><script>…</script>", "values": {...}}`. Pagina are deja mărimea montajului,
fontul, GSAP și cronologia `tl`, pornită oprită. Tu pui conținutul și mișcările pe `tl`.

```html
<style>.t{position:absolute;left:80px;top:700px;font:800 150px/1 Montserrat;color:#fff}</style>
<div class="t">Încălzire</div>
<script>
tl.from(".t",{y:120,opacity:0,duration:.6,ease:"expo.out"},0);
V.onFrame(t=>{ /* canvas sau three.js: desenezi starea de la secunda t */ });
</script>
```

- `V` = `P` (values), `W H FPS DUR`, `S`, `FACE`, `CAPS`, `IMAGES` (nume de fișier, direct în `src`).
- Culorile stilului: `var(--accent) var(--accent2) var(--ink) var(--dark)`.
- `THREE` în cod încarcă three.js. Pe three.js: `preserveDrawingBuffer:true` și `alpha:true`.
- Fonturi: doar cele din vedit, după nume (Montserrat, Archivo Black, Caveat, Anton, Instrument Serif, DM Mono…).

Reguli, altfel cadrele ies greșite sau diferite:
- Totul pe `tl` sau în `V.onFrame`. Fără `setTimeout`, `requestAnimationFrame`, `Date.now()`, CSS `animation`,
  `repeat:-1`, `Math.random()` fără sămânță.
- Animezi `transform` și `opacity`; nu `display` sau `visibility`.
- Fără rețea: nimic de pe CDN, nimic de pe Google Fonts.

## hf_project

`{"path": "/cale/proiect", "values": {...}}` = un folder Hyperframes cu `index.html`, copiat și randat. Compoziția
trebuie să aibă mărimea montajului. Pentru catalogul lor de blocuri, omul rulează `hyperframes init` / `add`.

## Stiluri

`motion_guide("styles")`: 20+ stiluri de ilustrație făcute din cod, cu motorul și trucul fiecăruia.

Surse și măsurători: `references/cercetare.md`.
