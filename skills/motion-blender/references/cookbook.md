# Cookbook bpy: bucăți de cod verificate în Blender 5.2

Fiecare bloc ```python de aici e rulat de `tests/test_blender.py::test_cookbook_snippets_run` în Blender-ul
instalat, cu biblioteca `_lib.py` încărcată (deci `P`, `W`, `H`, `FPS`, `DUR`, `FACE`, `CAPS`, `S`, `text()`,
`mat()`, `key()`, `camera()`, `studio()`, `ypos()`, `fit()`... există), pe o scenă goală, apoi randat un cadru.
Dacă unul nu mai merge după o versiune nouă de Blender, testul pică: nu copia de aici cod pe care testul nu l-a
trecut.

Se lipesc în `blender_scene(code=...)` (scena proiectului) sau în `bl_script` (bloc de unică folosință),
combinate câte 2-3. Lumea: planul imaginii e XZ (y = 0), camera pe -Y, Z în sus; timpul în SECUNDE.

## 1. Bazele unei scene

### 1.1 Cameră, lumină de produs, HDRI în reflexii
```python
camera(lens=70, dist=12)          # 50 natural, 85+ titluri fără distorsiune, 24-35 dramatic
studio("city", 0.9)               # crom: city; cupru/aur: studio rotit la 90; produs mat: studio
three_point(0.7)                  # cheie caldă sus-stânga, contur rece din spate, umplere slabă
bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5, segments=64, ring_count=32)
bpy.ops.object.shade_smooth()
bpy.context.object.data.materials.append(mat("chrome"))   # o sferă de crom arată ce reflectă lumea
```

### 1.2 Cuvânt 3D care se ridică și se îndreaptă (intrarea de bază)
```python
import math
camera(lens=70, dist=12); studio("city", 0.9); three_point(0.7)
w = text("PASIV", "huge", depth=0.16, bevel=0.022, material="chrome")
fit(w, 0.8, 0.2)
w.location.z = ypos(free_y(0.2))
z = w.location.z
key(w, "location.z", [(0, z - visible()[1] * 0.18), (0.55, z)], "expo")
key(w, "rotation_euler.x", [(0, math.radians(20)), (0.6, math.radians(90))], "expo")
dolly(0.07)
exit_all()
```

### 1.3 Text plat cu hexul exact (emisie): etichete, rânduri mici
```python
camera()
t = text("casa care nu consumă", "display", depth=0, bevel=0, material=mat("emit", "ink"))
fit(t, 0.6, 0.04)
t.location.z = ypos(0.15)
```

### 1.4 Logo / produs din poză, ca obiect cu grosime care se întoarce
```python
import math
camera(lens=85, dist=14); studio("studio", 1.0, rotate=90); three_point(0.6)
c = card("logo", height=2.0, depth=0.05, edge="steel")
fit(c, 0.5, 0.3)
c.location.z = ypos(0.3)
key(c, "rotation_euler.z", [(0, math.radians(-90)), (0.9, 0, "back"), (DUR, math.radians(8), "sine")], "expo")
```

## 2. Materiale

### 2.1 Vopsea de mașină în culoarea de brand
```python
camera(); studio("studio", 0.8); three_point(0.5)
m = mat("paint", "accent")        # lac (coat) peste culoare: reflexie curată, culoarea rămâne a brandului
t = text("40%", "huge", material=m); fit(t, 0.5, 0.15)
```

### 2.2 Sticlă (are nevoie de ceva în spate ca să se vadă)
```python
camera(); studio("interior", 1.0)
behind = text("NOU", "huge", material=mat("emit", "accent"), depth=0); fit(behind, 0.7, 0.2)
behind.location.y = 2.5
glass = text("NOU", "huge", material="glass", depth=0.3, bevel=0.04); fit(glass, 0.72, 0.2)
```

### 2.3 Material de la zero, cu noduri (orice shader)
```python
camera(); studio("studio", 0.8)
m = bpy.data.materials.new("dungi"); m.use_nodes = True
nt = m.node_tree; b = nt.nodes["Principled BSDF"]
wave = nt.nodes.new("ShaderNodeTexWave"); wave.inputs["Scale"].default_value = 6
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = color("dark"); ramp.color_ramp.elements[1].color = color("accent")
nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5, segments=64, ring_count=32); bpy.ops.object.shade_smooth()
bpy.context.object.data.materials.append(m)
```

## 3. Procedural: modificatori și geometry nodes

### 3.1 Rând de obiecte (array) care apar pe rând
```python
import math
camera(lens=50, dist=14); studio("studio", 0.9); three_point(0.6)
for i in range(5):
    bpy.ops.mesh.primitive_cube_add(size=0.8, location=(xpos(0.1 + i * 0.2), 0, ypos(0.5)))
    c = bpy.context.object
    bev = c.modifiers.new("bevel", "BEVEL"); bev.width = 0.06; bev.segments = 4
    c.data.materials.append(mat("paint", "accent" if i == 2 else "ink"))
    key(c, "scale", [(0.1 * i, 0), (0.1 * i + 0.45, 1, "back")], "back")
    key(c, "rotation_euler.z", [(0.1 * i, math.radians(-90)), (0.1 * i + 0.6, 0)], "expo")
```

### 3.2 Geometry nodes din cod: instanțe pe o sferă
```python
camera(lens=50, dist=12); studio("city", 0.9); three_point(0.6)
bpy.ops.mesh.primitive_ico_sphere_add(radius=2.0, subdivisions=3)
host = bpy.context.object
ng = bpy.data.node_groups.new("puncte", "GeometryNodeTree")
ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
n = ng.nodes
gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
pts = n.new("GeometryNodeMeshToPoints")
cube = n.new("GeometryNodeMeshCube"); cube.inputs["Size"].default_value = (0.18, 0.18, 0.18)
inst = n.new("GeometryNodeInstanceOnPoints")
real = n.new("GeometryNodeRealizeInstances")
setm = n.new("GeometryNodeSetMaterial"); setm.inputs["Material"].default_value = mat("chrome")
ng.links.new(gin.outputs[0], pts.inputs["Mesh"])
ng.links.new(pts.outputs[0], inst.inputs["Points"])
ng.links.new(cube.outputs[0], inst.inputs["Instance"])
ng.links.new(inst.outputs[0], real.inputs[0])
ng.links.new(real.outputs[0], setm.inputs["Geometry"])
ng.links.new(setm.outputs[0], gout.inputs[0])
host.modifiers.new("gn", "NODES").node_group = ng
key(host, "rotation_euler.z", [(0, 0), (DUR, 1.2, "linear")])
```

### 3.3 Text pe o curbă (cuvinte pe arc / pe cerc)
```python
camera(lens=50, dist=12)
bpy.ops.curve.primitive_bezier_circle_add(radius=2.2, rotation=(math.radians(90), 0, 0))
arc = bpy.context.object
t = text("TREI ANI · ZERO FACTURI · ", "display", size=0.5, depth=0.04, bevel=0.01, material=mat("emit", "ink"),
         stand=False)
t.data.follow_curve = arc
t.rotation_euler.x = 0
key(arc, "rotation_euler.y", [(0, 0), (DUR, 1.0, "linear")])
```

## 4. Simulare

### 4.1 Particule care cad (confetti) pe toată durata
```python
camera(lens=50, dist=14); studio("studio", 1.0); three_point(0.6)
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, visible()[1] * 0.6))
em = bpy.context.object; em.show_instancer_for_render = False   # NU hide_render: ar ascunde și particulele
ps = em.modifiers.new("ps", "PARTICLE_SYSTEM").particle_system.settings
ps.count, ps.frame_start, ps.frame_end, ps.lifetime = 300, -20, SC.frame_start + N, N + 60
ps.normal_factor, ps.factor_random = 0, 0.3
bpy.ops.mesh.primitive_plane_add(size=0.15, location=(0, 50, 0)); piece = bpy.context.object   # modelul, în afara cadrului
piece.data.materials.append(mat("paint", "accent"))
ps.render_type, ps.instance_object = "OBJECT", piece
ps.use_rotations, ps.rotation_factor_random, ps.angular_velocity_factor = True, 1.0, 4.0
```

### 4.2 Corpuri rigide: cuburi care cad și se lovesc (simularea se calculează înainte de randare)
```python
camera(lens=40, dist=14); studio("studio", 1.0); three_point(0.6)
bpy.ops.rigidbody.world_add()
SC.rigidbody_world.point_cache.frame_start, SC.rigidbody_world.point_cache.frame_end = SC.frame_start, SC.frame_start + N
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, ypos(0.8)), rotation=(0.15, 0, 0))
floor = bpy.context.object; bpy.ops.rigidbody.object_add(type="PASSIVE"); floor.hide_render = True
for i in range(6):
    bpy.ops.mesh.primitive_cube_add(size=0.7, location=(xpos(0.3 + 0.08 * i), 0, ypos(0.1) + i * 0.9),
                                    rotation=(i * 0.4, i * 0.7, 0))
    bpy.context.object.data.materials.append(mat("paint", "accent" if i % 2 else "ink"))
    bpy.ops.rigidbody.object_add(type="ACTIVE")
bpy.ops.ptcache.bake_all(bake=True)
```

## 5. Cameră și compoziție

### 5.1 Profunzime de câmp: focus pe obiect, fundalul moale
```python
cam = camera(lens=85, dist=12)
cam.data.dof.use_dof = True
w = text("FOCUS", "huge", material="copper"); fit(w, 0.6, 0.15)
cam.data.dof.focus_object = w
cam.data.dof.aperture_fstop = 1.8
back = text("FOCUS", "huge", material="steel"); back.location.y = 8; fit(back, 1.2, 0.3)
```

### 5.2 Camera care zboară printre obiecte (spline cu ușurare)
```python
import math
cam = camera(lens=35, dist=12)
for i in range(4):
    t = text(f"0{i + 1}", "huge", material="chrome"); fit(t, 0.4, 0.1); t.location = (i * 3.0, i * 6.0, 0)
key(cam, "location", [(0, (0, -12, 0)), (DUR * 0.5, (4.5, -3, 0.6), "sine"), (DUR, (9, 6, 0))], "quart_io")
```

## 6. Fundal și strălucire

### 6.1 Scenă pe tot ecranul (fără transparență): fundal de culoare + podea care prinde umbra
```python
SC.render.film_transparent = False
camera(lens=50, dist=12); three_point(0.8)
w = SC.world or bpy.data.worlds.new("bg"); SC.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = color("dark")
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, ypos(0.62)))
bpy.context.object.data.materials.append(mat("matte", "dark", rough=0.5))
t = text("40", "huge", material="paint"); fit(t, 0.5, 0.2); t.location.z = ypos(0.5)
```

### 6.2 Strălucire (glow) prin compositor
```python
camera(); t = text("LIVE", "huge", material=mat("emit", "accent"), depth=0.05); fit(t, 0.6, 0.15)
t.data.materials[0].node_tree.nodes["Emission"].inputs["Strength"].default_value = 6
glow(threshold=0.8, size=0.6)
```
