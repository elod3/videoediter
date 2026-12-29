---
name: motion-godot
description: 3D în timp real în vedit cu Godot 4 (blocurile gd_*). Modele .glb (case, produse, mobilier) înconjurate de cameră, plimbări printr-o clădire, confetti, text 3D rapid, scene din proiecte Godot existente. Folosește-l când cineva zice „Godot”, „model 3D”, „.glb”, „casa în 3D”, „plimbare prin casă”, „walkthrough”, „confetti”, „low-poly”, „voxel”, sau când Blenderul ar dura prea mult. Citește-l înainte de gd_script sau gd_project.
---

# 3D rapid cu Godot

**Stilul implicit e ultrarealist.** Dacă omul nu cere alt stil, nu alegi tu low-poly, desen sau culori plate: lumină
dintr-un HDRI fotografiat, materiale scanate, umbre, reflexii și motion blur. Vin singure din `light()`, `scan()` și
`gd_model`. Doar când se cere explicit un stil desenat: `look: "flat"`.

Godot randează de zeci de ori mai repede ca Blenderul; pe reflexii apropiate (sticlă, crom), Blenderul rămâne mai bun.

| vrei | motor |
|---|---|
| clădire, produs, mobilier dintr-un `.glb`; cameră lungă; mult cadru (peste 3 s) | **Godot** |
| particule, low-poly, voxel, stil de joc | **Godot** |
| crom, sticlă, reflexii de aproape, obiect lipit realist în filmare | Blender |
| text, carduri, desen plat | HTML, `ae_*` sau `hf_script` |

## Blocuri

- **`gd_reveal`** `{"model": "/cale/casa.glb", "at": 2.4, "zoom": 2.3}`. Piesa de forță la arhitectură: casa se
  desenează ca planșă tehnică, apoi un val o face reală, cu aceeași cameră. `at` = cuvântul pe care pornește valul.
- **`gd_model`** `{"model": "/cale/casa.glb", "light": "day", "turn": 50, "zoom": 1.5}`. Camera înconjoară obiectul.
  Modelele fără texturi (ArchiCAD, Revit, SketchUp) primesc materiale scanate după numele materialului („Gazon”,
  „Lemn - pin”, „Tabla”); `sky: true` cu `ground` pune și terenul.
  `zoom` peste 1 când modelul are teren în jur. `sky: true` = cadru plin, cu cer și sol; altfel fundal transparent.
- **`gd_confetti`** `{"amount": 180, "from": "sides"}`. Peste vorbitor, doar pe o reușită reală.
- **`gd_script`** `{"code": "...", "values": {...}, "model": "/cale/x.glb"}`. GDScript scris de tine.
- **`gd_project`** `{"path": "/cale/proiect", "scene": "res://x.tscn", "camera": "Calea/Camerei", "from": 2}`.
  O scenă dintr-un proiect Godot existent, cu animațiile ei. Proiectul se vede într-un strat unde scrierile se pierd,
  deci rămâne neatins. Trebuie să fi fost deschis o dată în editor (resursele importate). Doar pe Linux cu bwrap.

`.glb`-urile comprimate cu meshopt sau Draco (exporturi pentru web) nu se citesc: folosește exportul necomprimat.

## gd_script

Codul extinde singur `_lib.gd`. Scrii `build()` (scena) și `at(t)` (unde e totul la secunda `t`).

```gdscript
var titlu: MeshInstance3D

func build() -> void:
	light("studio")                                  # studio | day | sunset
	camera(Vector3(0, 0.3, 6), Vector3.ZERO, 35)
	titlu = text3d("Încălzire", 1.7, "display", 0.2, mat("accent", 0.3, 0.6))

func at(t: float) -> void:
	titlu.rotation.y = deg_to_rad(lerpf(-60, -8, ease_at(t, 0, 0.7)))
	titlu.position.y = lerpf(-0.8, 0, ease_at(t, 0, 0.7))
```

Ai la îndemână: `P` (values), `W H FPS DUR`, `S` (culorile stilului), `FACE` și `CAPS` (de ocolit), `IMAGES`;
`col mat mesh text3d font texture model camera light ease_at fail`; `ui` = strat 2D în pixeli de montaj.

Reguli:
- Mișcarea stă în `at(t)`, ca funcție de timp. Hazardul: `RandomNumberGenerator` cu `seed` fix.
- La 9:16 lățimea văzută e mică: la `camera(z=6, fov=35)` se văd cam 2,1 unități pe lățime.
- O eroare de script oprește blocul și apare în răspuns, cu linia.
- Motion blur adevărat: `at(t)` e chemat de 6 ori pe cadru (obturator de 180°). `"blur": 1` îl oprește. Preview-ul nu îl
  are.
- Fără culori plate pe obiecte reale: `scan("oak")`, `scan("concrete")`… (concrete plaster brick oak planks floor grass
  asphalt slate metal marble fabric leather gravel), `glass()`. Peste filmare: `shadow_floor()`, ca obiectul să stea pe
  ceva. La cadru plin: `focus(distanță)`.

## Modele și materiale libere

`assets3d_search("oak table")` caută pe Poly Haven, ambientCG, Sketchfab și Fab (în engleză). Nu modela din cap ce există
scanat.

1. „direct”: `assets3d_get(project, source, id, kind, name)`. Modelul ajunge în `proiect/3d/<nume>.glb`.
2. „browser” (Sketchfab, Fab, inclusiv Quixel Megascans): cer cont. Deschizi pagina în browserul omului (la Előd,
   Safari; altfel Chromium), apeși Download, alegi **glTF / GLB**, apoi `assets3d_add` cu fișierul. Nu faci cont, nu bifezi
   termeni și nu cumperi în locul omului: îl rogi pe el.
3. CC-BY cere creditul în descrierea clipului: e adunat în `proiect/3d/CREDITE.md`. NC și ND sunt refuzate.

## Verificare

`motion_preview` pe 3 momente (intrare, mijloc, sfârșit), cu filmarea dedesubt. Te uiți: se citește pe telefon, fața e
liberă, umbrele există, obiectul nu iese din cadru în toată mișcarea.

Măsurători și surse: `references/cercetare.md`.
