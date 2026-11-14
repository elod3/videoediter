"""Biblioteca vedit pentru codul bpy (rețete, bl_script, blender_scene). Rulează ÎN Blender, în același spațiu de
nume cu codul: P, W, H, FPS, N, DUR, FACE, CAPS, LUMA, BEHIND, S, IMAGES, ASSETS, ENGINE sunt deja definite.

Convenția lumii: planul imaginii e XZ (y = 0), camera stă pe -Y și se uită spre +Y, Z e în sus. text() și card()
pun obiectele în picioare în planul ăsta, deci ypos()/xpos() traduc direct din cadru (0..1, ca la frames_look).
Timpul e în SECUNDE din bloc peste tot (key, exit_all); T(t) îl face cadru.

Tot restul Blenderului rămâne la îndemână: `bpy`, `bmesh`, `mathutils`, geometry nodes, modificatori, particule,
fizică, compositor. Biblioteca doar scurtează ce se repetă în motion design.
"""
import math
import os

import bpy
from mathutils import Vector

SC = bpy.context.scene
_fonts = {}
_CAM_Y = -10.0


def T(t):
    """Secunde din bloc -> cadru (fracționar: cheile pot sta între cadre)."""
    return SC.frame_start + t * FPS


def hexc(h, a=1.0):
    """#RRGGBB (sRGB) -> RGBA liniar, cum vrea Blender în nodurile de culoare."""
    h = h.lstrip("#")
    def lin(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(h[0:2]), lin(h[2:4]), lin(h[4:6]), a)


def color(c):
    """'accent' / 'accent2' / 'ink' / 'dark' (din stilul proiectului) sau #hex."""
    return hexc(S.get(c, c) if not str(c).startswith("#") else c)


# ---------------------------------------------------------------- materiale
METALS = {"chrome": ("#E8E8EA", 0.06), "copper": ("#F7C1A9", 0.22), "gold": ("#FFE29A", 0.18),
          "steel": ("#B8BCC2", 0.32)}


def mat(kind="chrome", c=None, rough=None, emit=0.0, name=None):
    """Material PBR (Principled). kind: chrome, copper, gold, steel (metale), paint (vopsea lucioasă cu lac,
    culoarea c sau accentul), matte (plastic mat), clay (gri cald), glass, emit (culoare plată exactă, ca un
    ecran: hexul iese identic în Standard). c = 'accent' / '#hex'."""
    m = bpy.data.materials.new(name or f"vedit_{kind}")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    out = nt.nodes.get("Material Output")
    if kind in METALS:
        hx, r = METALS[kind]
        b.inputs["Base Color"].default_value = color(c or hx)
        b.inputs["Metallic"].default_value = 1.0
        b.inputs["Roughness"].default_value = r if rough is None else rough
    elif kind == "paint":
        b.inputs["Base Color"].default_value = color(c or "accent")
        b.inputs["Roughness"].default_value = 0.35 if rough is None else rough
        b.inputs["Coat Weight"].default_value = 1.0
        b.inputs["Coat Roughness"].default_value = 0.04
    elif kind in ("matte", "clay"):
        b.inputs["Base Color"].default_value = color(c or ("#CFC6BC" if kind == "clay" else "ink"))
        b.inputs["Roughness"].default_value = 0.7 if rough is None else rough
    elif kind == "glass":
        b.inputs["Base Color"].default_value = color(c or "#FFFFFF")
        b.inputs["Transmission Weight"].default_value = 1.0
        b.inputs["Roughness"].default_value = 0.03 if rough is None else rough
        b.inputs["IOR"].default_value = 1.45
    elif kind == "emit":
        nt.nodes.remove(b)
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = color(c or "ink")
        e.inputs["Strength"].default_value = 1.0
        nt.links.new(e.outputs[0], out.inputs["Surface"])
        return m
    else:
        raise ValueError(f"mat: tip necunoscut {kind!r}")
    if emit:
        b.inputs["Emission Color"].default_value = b.inputs["Base Color"].default_value
        b.inputs["Emission Strength"].default_value = emit
    return m


def _link(ob):
    SC.collection.objects.link(ob)
    return ob


def _mat_of(m):
    return mat(m) if isinstance(m, str) else m


# ---------------------------------------------------------------- obiecte
def font(which="display"):
    """'display' / 'huge' / 'script' / 'body' (fonturile stilului) sau o cale .ttf/.otf."""
    path = S.get("font_" + which, which)
    if path not in _fonts:
        _fonts[path] = bpy.data.fonts.load(path)
    return _fonts[path]


def text(body, which="display", size=1.0, depth=0.12, bevel=0.018, material="chrome", align="CENTER",
         spacing=1.0, stand=True, name=None):
    """Text 3D cu bevel (bevelul prinde lumina: diferența dintre „3D ieftin” și „3D scump”). depth și bevel sunt
    relative la mărime. Originea e în centrul textului."""
    cu = bpy.data.curves.new(name or "text", type="FONT")
    cu.body = body
    cu.font = font(which)
    cu.size = size
    cu.extrude = depth * size
    cu.bevel_depth = bevel * size
    cu.bevel_resolution = 4
    cu.align_x, cu.align_y = align, "CENTER"
    cu.space_character = spacing
    ob = _link(bpy.data.objects.new(name or "text", cu))
    if stand:
        ob.rotation_euler.x = math.radians(90)
    ob.data.materials.append(_mat_of(material))
    return ob


def card(key, height=1.0, depth=0.03, edge="ink", rough=0.25, name=None):
    """O poză din IMAGES (logo, produs) ca obiect cu grosime: fața cu imaginea (alfa păstrat), marginea în `edge`."""
    img = bpy.data.images.load(os.path.abspath(IMAGES[key]))
    w, h = img.size
    asp = w / h if h else 1.0
    bpy.ops.mesh.primitive_plane_add(size=1)
    ob = bpy.context.object
    ob.name = name or key
    ob.scale = (height * asp, height, 1)
    bpy.ops.object.transform_apply(scale=True)
    ob.rotation_euler.x = math.radians(90)
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = rough
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "DITHERED"
    ob.data.materials.append(m)
    ob.data.materials.append(_mat_of(edge))
    if depth:
        s = ob.modifiers.new("grosime", "SOLIDIFY")
        s.thickness = depth * height
        s.material_offset_rim = 1
        s.offset = 0
    return ob


def footage(aid):
    """Filmarea unui asset (ASSETS: id -> cale) ca imagine-film, pentru texturi, fundal de cameră sau VFX."""
    path = os.path.abspath(ASSETS[aid])
    img = bpy.data.images.load(path)
    img.source = "MOVIE" if not path.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) else "FILE"
    return img


def screen(aid, height=None, offset=0.0, name=None):
    """Un plan cu filmarea pe el (emisie, culorile filmării neatinse), cât cadrul dacă height=None. offset = de la
    ce secundă din filmare pornește."""
    img = footage(aid)
    vw, vh = visible()
    hh = height or vh
    asp = img.size[0] / img.size[1] if img.size[1] else W / H
    bpy.ops.mesh.primitive_plane_add(size=1)
    ob = bpy.context.object
    ob.name = name or f"screen_{aid}"
    ob.scale = (hh * asp, hh, 1)
    bpy.ops.object.transform_apply(scale=True)
    ob.rotation_euler.x = math.radians(90)
    m = bpy.data.materials.new(ob.name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    if img.source == "MOVIE":
        u = tex.image_user
        u.frame_duration = max(1, img.frame_duration)
        u.frame_start = SC.frame_start
        u.frame_offset = int(offset * FPS)
        u.use_auto_refresh = True
    e = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(tex.outputs["Color"], e.inputs["Color"])
    nt.links.new(e.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    ob.data.materials.append(m)
    return ob


# ---------------------------------------------------------------- cameră, lumină, compoziție
def camera(lens=50, dist=10.0, shift=(0.0, 0.0), name="cam"):
    """Camera pe -Y, cu fața spre planul imaginii. 50 mm = perspectivă naturală; 85+ = titluri fără distorsiune;
    24-35 = dramatic, aproape de obiect."""
    global _CAM_Y
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "VERTICAL" if H >= W else "HORIZONTAL"
    cd.shift_x, cd.shift_y = shift
    cd.clip_end = 1000
    ob = _link(bpy.data.objects.new(name, cd))
    ob.location = (0, -dist, 0)
    ob.rotation_euler = (math.radians(90), 0, 0)
    SC.camera = ob
    _CAM_Y = -dist
    return ob


def visible(dist=None):
    """(lățime, înălțime) din lume care se văd în cadru la distanța dist de cameră (implicit: până la y = 0)."""
    cam = SC.camera
    d = dist if dist is not None else (-cam.location.y if cam else -_CAM_Y)
    lens = cam.data.lens if cam else 50
    sensor = cam.data.sensor_height if cam and cam.data.sensor_fit == "VERTICAL" else (cam.data.sensor_width if cam else 36)
    span = d * sensor / lens
    return (span * W / H, span) if (not cam or cam.data.sensor_fit == "VERTICAL") else (span, span * H / W)


def ypos(y):
    """Locul din cadru (0 = sus, 1 = jos) -> z în lume, pe planul imaginii."""
    return (0.5 - y) * visible()[1]


def xpos(x):
    return (x - 0.5) * visible()[0]


def fit(ob, width=0.8, height=None):
    """Scalează obiectul ca lățimea lui să fie `width` din cadru (și înălțimea cel mult `height`)."""
    bpy.context.view_layer.update()
    vw, vh = visible()
    d = ob.dimensions
    s = width * vw / max(d.x, 1e-6)
    if height:
        tall = d.y if abs(ob.rotation_euler.x - math.radians(90)) < 1e-3 or d.z < 1e-6 else d.z
        s = min(s, height * vh / max(tall, 1e-6))
    ob.scale = (s, s, s)
    bpy.context.view_layer.update()   # altfel ob.dimensions rămâne cea dinainte de scalare (rândul de deasupra intra în cuvânt)
    return s


def free_y(span=0.2, prefer=("top", "center", "bottom")):
    """Unde încape în cadru o bandă de înălțime `span` fără să acopere fața (FACE) sau subtitrările (CAPS)."""
    spots = {"top": 0.12 + span / 2, "center": 0.5, "bottom": min(0.86, (CAPS or 0.9) - 0.04) - span / 2}
    def clear(y):
        a, b = y - span / 2, y + span / 2
        if FACE and not (b < FACE["y"] - 0.02 or a > FACE["y"] + FACE["h"] + 0.02):
            return False
        return not (CAPS and b > CAPS - 0.02)
    for p in prefer:
        if clear(spots[p]):
            return spots[p]
    return spots[prefer[0]]


def studio(hdri="studio", strength=1.0, rotate=0.0):
    """Lumea = un HDRI real din Blender (studio, city, courtyard, forest, interior, night, sunrise, sunset).
    Pe metal, HDRI-ul e ce se vede în reflexii; fundalul rămâne transparent."""
    w = SC.world or bpy.data.worlds.new("vedit")
    SC.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    path = os.path.join(bpy.utils.system_resource("DATAFILES", path="studiolights/world"), f"{hdri}.exr")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(path, check_existing=True)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value[2] = math.radians(rotate)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], env.inputs["Vector"])
    nt.links.new(env.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return w


def light(loc, energy=600, size=4.0, c="#FFFFFF", kind="AREA", target=(0, 0, 0), name=None):
    ld = bpy.data.lights.new(name or "light", kind)
    ld.energy = energy
    ld.color = color(c)[:3]
    if kind == "AREA":
        ld.size = size
    ob = _link(bpy.data.objects.new(name or "light", ld))
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def three_point(scale=1.0, key="#FFF4E8", rim="#E8F0FF"):
    """Cheie mare și caldă sus-stânga, contur rece din spate, umplere slabă: lumina clasică de produs."""
    s = scale
    return [light((-5 * s, -6 * s, 5 * s), 900 * s * s, 6 * s, key, name="key"),
            light((5 * s, 4 * s, 4 * s), 700 * s * s, 3 * s, rim, name="rim"),
            light((6 * s, -5 * s, -1 * s), 150 * s * s, 6 * s, "#FFFFFF", name="fill")]


def _comp_tree():
    """Arborele compositorului: în Blender 5 e un grup de noduri pe scenă, înainte era scene.node_tree."""
    if hasattr(SC, "compositing_node_group"):
        ng = SC.compositing_node_group
        if ng is None:
            ng = bpy.data.node_groups.new("vedit_comp", "CompositorNodeTree")
            ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            SC.compositing_node_group = ng
            rl, out = ng.nodes.new("CompositorNodeRLayers"), ng.nodes.new("NodeGroupOutput")
            ng.links.new(rl.outputs["Image"], out.inputs[0])
        out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
        return ng, out.inputs[0]
    SC.use_nodes = True
    nt = SC.node_tree
    return nt, nt.nodes["Composite"].inputs["Image"]


def _set(node, name, value):
    """Opțiunile nodurilor au devenit intrări în Blender 4.4+; merge pe ambele."""
    if name in node.inputs:
        node.inputs[name].default_value = value
    else:
        setattr(node, name.lower().replace(" ", "_"), value)


def glow(threshold=1.0, size=0.5, strength=1.0):
    """Strălucire (bloom) în compositor, după randare. Pe fundal transparent, strălucirea își face și alfa ei
    (altfel s-ar tăia exact pe marginea obiectului)."""
    nt, sink = _comp_tree()
    src = sink.links[0].from_socket
    g = nt.nodes.new("CompositorNodeGlare")
    if "Type" in g.inputs:
        g.inputs["Type"].default_value = "Bloom"
    else:
        g.glare_type = "BLOOM"
    _set(g, "Threshold", threshold)
    _set(g, "Strength", strength)
    if "Size" in g.inputs:
        g.inputs["Size"].default_value = size
    nt.links.new(src, g.inputs["Image"])
    # alfa = max(alfa obiectului, cât de luminoasă e strălucirea)
    sep = nt.nodes.new("CompositorNodeSeparateColor")
    bw = nt.nodes.new("CompositorNodeRGBToBW")
    mx = nt.nodes.new("ShaderNodeMath" if nt.bl_idname == "CompositorNodeTree" and hasattr(SC, "compositing_node_group")
                      else "CompositorNodeMath")
    mx.operation = "MAXIMUM"
    sa = nt.nodes.new("CompositorNodeSetAlpha")
    nt.links.new(src, sep.inputs[0])
    nt.links.new(g.outputs["Image"], bw.inputs[0])
    nt.links.new(sep.outputs["Alpha"], mx.inputs[0])
    nt.links.new(bw.outputs[0], mx.inputs[1])
    nt.links.new(g.outputs["Image"], sa.inputs["Image"])
    nt.links.new(mx.outputs[0], sa.inputs["Alpha"])
    nt.links.new(sa.outputs[0], sink)
    return g


def look(name="standard"):
    """standard = hexurile ies exact (grafică de brand); agx = fotorealist, luminile mari nu se ard."""
    SC.view_settings.view_transform = {"standard": "Standard", "agx": "AgX", "filmic": "AgX"}[name]
    SC.view_settings.look = "None"


# ---------------------------------------------------------------- animație
EASE = {"expo": ("EXPO", "EASE_OUT"), "expo_in": ("EXPO", "EASE_IN"), "expo_io": ("EXPO", "EASE_IN_OUT"),
        "quart": ("QUART", "EASE_OUT"), "quart_io": ("QUART", "EASE_IN_OUT"), "sine": ("SINE", "EASE_IN_OUT"),
        "back": ("BACK", "EASE_OUT"), "back_in": ("BACK", "EASE_IN"), "elastic": ("ELASTIC", "EASE_OUT"),
        "bounce": ("BOUNCE", "EASE_OUT"), "linear": ("LINEAR", "AUTO"), "hold": ("CONSTANT", "AUTO"),
        "bezier": ("BEZIER", "AUTO")}
_AXIS = {"x": 0, "y": 1, "z": 2, "w": 3}


def fcurves(idb):
    """F-curve-urile unui obiect / date, și cu acțiunile pe straturi din Blender ≥ 4.4 (fără .fcurves)."""
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "layers") and act.layers:
        from bpy_extras.anim_utils import action_get_channelbag_for_slot

        cb = action_get_channelbag_for_slot(act, ad.action_slot)
        return list(cb.fcurves) if cb else []
    return list(getattr(act, "fcurves", []))


def key(target, path, keys, ease="expo"):
    """Chei pe o proprietate: key(ob, "location.z", [(0, -3), (0.6, 0)]); key(ob, "scale", [(0, 0), (0.4, 1, "back")]).
    Valoarea poate fi număr (pe o axă sau pe toate trei la scale) sau tuplu. Fiecare cheie poate avea ușurarea ei
    (a treia valoare), altfel `ease`; ușurarea se aplică segmentului care PLEACĂ din cheie."""
    base, _, ax = path.partition(".")
    index = _AXIS.get(ax, -1) if ax else -1
    for k in keys:
        t, v = k[0], k[1]
        cur = getattr(target, base)
        if index >= 0:
            cur[index] = v
        elif hasattr(cur, "__len__") and not isinstance(v, (tuple, list)):
            setattr(target, base, tuple([v] * len(cur)))
        else:
            setattr(target, base, v)
        target.keyframe_insert(base, index=index, frame=T(t))
    for fc in fcurves(target):
        if fc.data_path != base or (index >= 0 and fc.array_index != index):
            continue
        for kp in fc.keyframe_points:
            match = [k for k in keys if abs(T(k[0]) - kp.co.x) < 1e-3]
            e = (match[0][2] if match and len(match[0]) > 2 else ease)
            kp.interpolation, easing = EASE[e]
            if easing != "AUTO":
                kp.easing = easing
    return target


def roots():
    """Obiectele de prim nivel animabile (fără cameră și lumini)."""
    return [o for o in SC.objects if o.parent is None and o.type not in ("CAMERA", "LIGHT")]


def exit_all(at=None, dur=0.35, obs=None):
    """Ieșirea comună: totul urcă și se rotește spre cameră pe ultimele `dur` s (expo_in), ca intrarea inversată."""
    t0 = (DUR - dur) if at is None else at
    rise = visible()[1] * 0.7
    for o in obs or roots():
        SC.frame_set(int(T(t0)), subframe=T(t0) % 1)
        z, rx = o.location.z, o.rotation_euler.x
        key(o, "location.z", [(t0, z, "expo_in"), (t0 + dur, z + rise)])
        key(o, "rotation_euler.x", [(t0, rx, "expo_in"), (t0 + dur, rx - math.radians(35))])
    SC.frame_set(SC.frame_start)


def dolly(frac=0.06, ease="sine"):
    """Camera nu stă niciodată pe loc: se apropie `frac` din distanță pe toată durata."""
    cam = SC.camera
    y = cam.location.y
    key(cam, "location.y", [(0, y), (DUR, y * (1 - frac))], ease)


def _finish():
    if SC.camera is None:
        camera()
    if SC.world is None:
        studio()
