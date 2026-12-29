---
name: motion-blender
description: 3D, VFX și motion graphics cu TOT Blenderul în vedit. Pânza 3D a proiectului (blender_scene + blender_look + motion_add bl_scene), rețetele bl_* (bl_title_3d) și bl_script (cod bpy). Modele, materiale PBR cu HDRI reale, geometry nodes, particule, fizică, cameră cu DOF, compositor, obiecte 3D lipite în filmare. Folosește-l ORI DE CÂTE ORI cineva zice „3D”, „Blender”, „VFX”, „obiect în cadru”, „logo 3D”, „produs care se rotește”, „crom”, „metal”, „sticlă”, „particule”, „confetti”, „fizică”, „simulare”, „geometry nodes”, „cameră care zboară”, sau când HTML-ul și EffectCraft arată prea plat. Citește-l înainte de blender_scene, bl_script sau bl_title_3d.
---

# 3D și VFX cu Blender

vedit are **trei motoare** de motion. Toate randează PNG-uri cu alfa, intră în același cache, stau peste video
(sau în spatele persoanei cu `behind=true`), primesc sunete din `sfx_auto`.

| motor | blocuri | când |
|---|---|---|
| HTML + GSAP | `stack_title`, `headline`, `stat`, `review`... | UI, carduri, grafice de date; cel mai rapid |
| EffectCraft (AE) | `ae_*`, `ae_script` | text animat pe litere, efecte 2D, trim paths, expresii |
| **Blender** | `bl_title_3d`, `bl_script`, **`bl_scene`** | obiecte 3D adevărate: lumină, reflexii, umbre, materiale, simulare, modele, VFX în filmare |

Blender e cel mai lent: pe laptop ~5 s pe cadru la 1080×1920 (EEVEE). Un bloc 3D de 3 s înseamnă ~7 minute de
randare. Folosește-l unde 3D-ul e chiar ideea scenei, nu ca decor.

> **Preview = draft.** La `render(preview=true)`, `timeline_frame` și `motion_preview`, blocurile `bl_*` se randează
> la jumătate de rezoluție, cu puține eșantioane, fără raytracing și fără motion blur (~3× mai repede). Forma,
> mișcarea și culoarea sunt cele finale; reflexiile de pe metal și marginile fine, nu. Render-ul final le face
> întreg. Judecă materialele pe `blender_look` sau pe final, nu pe preview.

## 1. Pânza 3D: scena proiectului

Fluxul unui motion designer în Blender, prin tool-uri:

1. **`blender_scene(project, scene, code, duration)`**: cod bpy pe scena `scene`. Prima oară o face: rezoluția și
   fps-ul montajului, `duration` secunde, fundal transparent, EEVEE cu raytracing, Standard, motion blur la 180°.
   Apelurile următoare **continuă** scena: obiectele rămân și le găsești după nume (`bpy.data.objects["inel"]`).
   Dă-le nume la creare (`text(..., name="cifra")`, `ob.name = "inel"`). `print()` ajunge în răspuns.
2. **`blender_look(project, scene, at="0,0.6,2.5")`**: cadrele, pe gri. Citește PNG-ul. Verifică: se citește la
   dimensiunea telefonului? Lumina arată forma (bevel, margini)? Compoziția lasă fața liberă?
3. Corectezi cu alt `blender_scene` (sau `blender_undo` dacă ai stricat).
4. **`motion_add(block="bl_scene", start, end, params={"scene": "inel"})`**. Secunda 0 a blocului = primul cadru
   al scenei. Montajul ia o copie înghețată; un `blender_scene` ulterior pe aceeași scenă o actualizează pe montaj.
5. `motion_preview` pe bloc (cu filmarea dedesubt), apoi render.

Scenele se văd cu `blender_scenes`. Fișierul e `proiect/blender/<scena>.blend`: omul îl poate deschide în Blender
pentru retușuri. Rețetele și `bl_script` lasă și ele un `block.blend` lângă cadre, în cache.

## 2. Biblioteca (în tot codul bpy)

Pe lângă tot `bpy` (`bmesh`, `mathutils`, operatori, noduri), codul primește:

| ce | pentru |
|---|---|
| `P`, `W`, `H`, `FPS`, `N`, `DUR` | valorile date (`values`), cadrul, durata |
| `FACE`, `CAPS`, `LUMA`, `BEHIND` | fața și subtitrările de sub bloc (la bl_script/rețete), lumina, stratul |
| `S` | stilul proiectului: `S["accent"]`, `S["ink"]`, `S["dark"]`, fonturile `font_huge`/`display`/`script`/`body` |
| `ASSETS` | `{id: cale}` filmările date la `blender_scene(assets="a0,a2")`; `IMAGES` pozele blocului |
| `camera(lens, dist)` | camera pe -Y spre planul imaginii (XZ). 50 natural, 70-85 titluri, 24-35 dramatic |
| `studio(hdri, strength, rotate)` | lumea = HDRI real din Blender (studio, city, courtyard, forest, interior, night, sunrise, sunset) |
| `three_point(scale)` / `light(...)` | lumina de produs: cheie caldă, contur rece, umplere |
| `text(body, font, size, depth, bevel, material, name)` | text 3D cu bevel; `depth=0, bevel=0` = plat |
| `card(key, height, depth)` | o poză (logo, produs) ca obiect cu grosime |
| `screen(aid)` / `footage(aid)` | filmarea pe un plan / ca imagine-film, pentru VFX |
| `mat(kind, c, rough, emit)` | chrome, copper, gold, steel, paint, matte, clay, glass, emit |
| `color(c)` / `hexc(h)` | `"accent"` sau `#hex` → culoare liniară pentru noduri |
| `ypos(y)`, `xpos(x)`, `visible()`, `fit(ob, w, h)` | din cadru (0..1, ca la frames_look) în lume și invers; mărimea pe ecran |
| `free_y(span)` | rândul liber de față și subtitrări |
| `key(ob, "location.z", [(t, v), (t, v, "back")], ease)` | chei în SECUNDE; ușurări: expo, expo_in, expo_io, quart, quart_io, sine, back, back_in, elastic, bounce, linear, hold |
| `dolly(frac)`, `exit_all()` | camera care nu stă; ieșirea comună pe ultimele 0,35 s |
| `glow(threshold, size)` | strălucire în compositor, cu alfa ei |
| `look("agx")` | fotorealist (luminile mari nu se ard); implicit Standard = hexul de brand exact |

Cod verificat, pe teme: `motion_guide("bpy")` (cookbook). VFX în filmare: `motion_guide("vfx")`.

## 3. Ce face 3D-ul să arate scump (și ce îl face ieftin)

Măsurat pe grile de probă (referințele în `references/research.md`):

- **Bevel-ul face 3D-ul.** Un text extrudat fără bevel arată ca din 2005: muchia nu prinde lumină. `bevel` 0,015-0,03
  din mărime, `bevel_resolution` 4 (implicit în `text()`).
- **Metalul e ce reflectă.** Cromul pe HDRI-ul `studio` iese cu fața neagră; pe `city` se vede forma. Cuprul și
  aurul arată bine pe `studio` rotit la 90°. Dacă un metal arată mort, rotește HDRI-ul, nu urca lumina.
- **Lumina mai slabă decât crezi.** Vopseaua (`paint`) se arde spre roz la `three_point(1.4)`; 0,5 e corect.
- **Standard pentru brand, AgX pentru realism.** AgX mută hexurile spre alb și le desaturează (e făcut să
  imite filmul). Logo-ul și culoarea clientului: Standard (implicit). Produs fotorealist: `look("agx")`.
- **Motion blur la 180°** e pornit implicit. Nu-l opri: fără el, rotațiile rapide sacadează.
- **Camera nu stă.** `dolly(0.05-0.08)` pe toată durata, ca la ae_canvas.
- **Sticla are nevoie de ceva în spate**: pe fundal transparent nu are ce refracta și dispare (cookbook 2.2).
- **Un singur obiect 3D pe scenă.** Trei titluri crom unul după altul obosesc la fel ca trei extrude.
- Ieftin, de evitat: blob-uri abstracte, particule decorative fără motiv, rotații infinite pe loc ale logo-ului,
  „lens flare”, culori neon pe metal. Fiecare mișcare răspunde la „de ce se mișcă?”.

## 4. Capcane bpy (le-am călcat)

- **După `key()`, valoarea proprietății e cea din animație, nu ce ai scris.** Orice `view_layer.update()`
  (îl face `fit()`, `frame_set()`) readuce `location`/`rotation` la cadrul curent. Ține pozițiile finale în
  variabile (`z = ...`) și calculează din ele, nu din `ob.location` după chei.
- `ob.dimensions` include scara și e corectă doar după `bpy.context.view_layer.update()`.
- `hide_render` pe emițătorul de particule ascunde și particulele: `show_instancer_for_render = False`.
- Particulele și fizica se calculează cadru cu cadru; la corpuri rigide `bpy.ops.ptcache.bake_all(bake=True)`.
- `system_resource("DATAFILES", path=...)` merge doar pe foldere; pune numele fișierului cu `os.path.join`.
- În Blender 5 compositorul e `scene.compositing_node_group` și acțiunile au straturi (`fcurves(ob)` din
  bibliotecă le găsește pe ambele).

## 5. Rețete și bl_script

```
motion_add(block="bl_title_3d", start=4.2, end=6.0, params={"word":"PASIV","top":"casa care nu consumă","material":"copper"})
motion_add(block="bl_script", start=1, end=3, params={"code":"camera(); t=text(P['w'],'huge',material='chrome'); fit(t,.7,.2)","values":{"w":"40%"}})
```
`bl_title_3d`: cuvântul se ridică din jos, culcat, se îndreaptă (expo), se răsucește ușor, rândul plat deasupra
(emisie, hexul exact). material: chrome, copper, gold, steel, paint (accentul), clay.

`bl_script` e pentru un bloc de unică folosință; ce construiești în pași sau refolosești merge în `blender_scene`.

## 6. Erori

Eroarea din cod vine cu rândul: `Blender: NameError: name 'x' is not defined (rândul 4 din codul tău)`.
Fără GPU (VPS), EEVEE nu pornește și blocul trece singur pe Cycles pe procesor (mai lent). Lipsește Blender?
Primul bloc îl instalează (LTS oficial, SHA256 verificat); `blender_setup("status")` spune ce e.

Siguranța: pe Linux Blender rulează în bwrap, fără rețea, fără home (doar Blender-ul, fonturile vedit și
filmările date), singurul loc cu scriere = folderul de lucru. Într-un job din site fără sandbox, codul bpy e
refuzat; rețetele bl_* merg.
