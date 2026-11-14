# VFX: obiecte 3D în filmarea clientului

Un obiect 3D „stă” în cadru când trei lucruri se potrivesc cu filmarea: **lumina** (direcția și culoarea),
**umbra** pe ce e dedesubt și **mișcarea** camerei. Lipsește una și ochiul îl vede lipit.

## 1. Lumina din filmare

Uită-te întâi la cadru (`frames_look`): de unde vine lumina pe fața omului (umbra nasului, partea mai
luminoasă), cât de caldă e. Pune cheia din aceeași parte:
```python
camera(lens=35, dist=12)              # lentila apropiată de a telefonului (24-28 mm echivalent) = perspectivă potrivită
key_l = light((-6, -5, 4), 800, 5, "#FFE6C8", name="key")    # lumina geamului din stânga, caldă
light((5, 3, 2), 200, 3, "#C8D8FF", name="rim")
studio("interior", 0.6)               # reflexii de interior, nu de studio, într-un birou
```
`LUMA` (luminozitatea cadrului pe benzi sus/mijloc/jos, 0..1) spune cât de întunecat e: sub 0,3 obiectul
trebuie să fie și el întunecat, altfel strălucește ca un sticker.

## 2. Umbra: shadow catcher (Cycles)

Planul prinde doar umbra obiectului; restul rămâne transparent, iar filmarea se vede prin el:
```python
SC.render.engine = "CYCLES"; SC.cycles.samples = 64; SC.cycles.use_denoising = True
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, ypos(0.75)))
floor = bpy.context.object
floor.is_shadow_catcher = True
```
EEVEE nu are shadow catcher. O scenă cu umbră pe masă/podea = Cycles: mai lent, dar umbra e corectă.

## 3. Ecranul cu filmarea (pentru ce trece PRIN cadru)

`screen("a0")` pune filmarea pe un plan cât cadrul, în spatele obiectelor: util când obiectul trebuie să se
reflecte în ce e în cadru sau când scena 3D trece prin filmare (ex. filmarea se lipește pe o carte 3D care se
închide). Pentru un obiect peste filmare nu e nevoie: blocul se pune oricum peste video.
```python
camera(lens=50, dist=12)
scr = screen("a0", offset=12.5)       # de la secunda 12,5 din filmare
scr.location.y = 3                    # în spatele obiectelor
```
`blender_scene(..., assets="a0")` dă filmarea; fără asta ASSETS e gol.

## 4. Mișcarea camerei

Filmarea statică (trepied, vorbitor) = camera 3D statică sau cu `dolly` mic. Filmarea din mână: obiectul trebuie
să tremure cu ea. vedit urmărește un punct (`track_point`): pune blocul cu `track` (motion_add) și obiectul se
mută cu punctul pe ecran. Tracking-ul 3D al camerei din Blender (Movie Clip Editor, solve) cere interfața
Blender-ului; pe filmări din mână lucrează omul în fișierul .blend al scenei.

## 5. Verificare

- `motion_preview` pe bloc, la începutul, mijlocul și finalul lui: umbra stă sub obiect? Lumina vine din partea
  ferestrei? Obiectul nu e mai clar/saturat decât filmarea?
- Filmarea are grain și e ușor moale; un obiect 3D perfect clar iese în evidență. `cam.data.dof` cu f/4-5.6 și un
  grain fin (`fx_chain` pe tot cadrul, după) îl leagă de imagine.
