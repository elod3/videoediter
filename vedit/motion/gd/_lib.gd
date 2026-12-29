# Biblioteca blocurilor gd_*. Codul agentului o extinde singur: scrie build() (face scena) și at(t) (o mută la secunda t).
extends Node3D

var P := {}            # valorile blocului
var W := 1080.0
var H := 1920.0
var FPS := 30.0
var DUR := 1.0
var S := {}            # stilul: accent, accent2, ink, dark (hex)
var FACE = null        # {x, y, w, h} 0..1, fața din cadru, sau null
var CAPS = null        # unde stau subtitrările (0..1 pe înălțime), sau null
var IMAGES := {}
var ui: Control        # strat 2D peste 3D (Label, TextureRect...), în pixeli de montaj
var cam: Camera3D
var env: Environment
var sun: DirectionalLight3D      # sun.directional_shadow_max_distance = cât de departe se văd umbrele
var unit := 1.0        # câte unități de scenă are un metru (model() o pune singur): scara materialelor scanate
var SCANS := {}
var DRAFT := false
var _scans := {}
var _dir := ""
var _model := ""

func setup(job: Dictionary, dir: String, layer: Node) -> void:
	P = job.P; W = job.W; H = job.H; FPS = job.FPS; DUR = job.DUR; S = job.S
	FACE = job.FACE; CAPS = job.CAPS; IMAGES = job.IMAGES
	_dir = dir; SCANS = job.SCANS; DRAFT = job.DRAFT
	_model = job.get("MODEL", "")
	ui = Control.new()
	ui.size = Vector2(W, H)
	layer.add_child(ui)

func build() -> void: pass
func at(_t: float) -> void: pass

## exporturile de arhitectură vin des fără normale: fără ele lumina și materialele ies greșit. Fețe plate, ca în glTF
func _normals(mi: MeshInstance3D) -> void:
	var src := mi.mesh as ArrayMesh
	if src == null or src.get_surface_count() == 0 or src.surface_get_format(0) & Mesh.ARRAY_FORMAT_NORMAL:
		return
	var out := ArrayMesh.new()
	for i in src.get_surface_count():
		if src.surface_get_primitive_type(i) != Mesh.PRIMITIVE_TRIANGLES:
			continue
		var st := SurfaceTool.new()
		st.create_from(src, i)
		st.deindex()
		var arr := st.commit_to_arrays()
		var v: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
		var nor := PackedVector3Array()
		nor.resize(v.size())
		for t in range(0, v.size() - 2, 3):
			var face := (v[t + 2] - v[t]).cross(v[t + 1] - v[t]).normalized()
			nor[t] = face; nor[t + 1] = face; nor[t + 2] = face
		arr[Mesh.ARRAY_NORMAL] = nor
		arr[Mesh.ARRAY_TANGENT] = null
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
		out.surface_set_material(out.get_surface_count() - 1, src.surface_get_material(i))
	mi.mesh = out

## oprește randarea cu un mesaj pentru cine a cerut blocul
func fail(msg: String) -> void:
	printerr("SCRIPT ERROR: " + msg)

func col(name: String, a := 1.0) -> Color:
	var c := Color(S.get(name, name))
	c.a = a
	return c

## 0..1 între secundele a și b, cu ușurare: "expo" (intrări), "sine", "back", "linear"
func ease_at(t: float, a: float, b: float, kind := "expo") -> float:
	var x := clampf((t - a) / maxf(b - a, 0.0001), 0.0, 1.0)
	match kind:
		"expo": return 1.0 if x >= 1.0 else 1.0 - pow(2.0, -10.0 * x)
		"sine": return 0.5 - 0.5 * cos(PI * x)
		"back": return 1.0 + 2.70158 * pow(x - 1.0, 3.0) + 1.70158 * pow(x - 1.0, 2.0)
	return x

func camera(pos: Vector3, target := Vector3.ZERO, fov := 35.0) -> Camera3D:
	if cam == null:
		cam = Camera3D.new()
		add_child(cam)
	cam.fov = fov
	cam.look_at_from_position(pos, target)
	return cam

## Lumina. Implicit ultrarealistă: un HDRI fotografiat (studio | day | sunset | interior), soarele pus unde e în poză,
## lumină care ricoșează, reflexii și ocluzie pe ecran. look = "flat" (P.look) = lumină simplă, pentru stiluri desenate.
## sky = cadrul e plin (cerul se vede); altfel fundalul e transparent.
func light(kind := "studio", sky := false, look := "") -> void:
	if look == "":
		look = str(P.get("look", "real"))
	env = Environment.new()
	sun = DirectionalLight3D.new()
	var k := Sky.new()
	env.sky = k
	if look == "real":
		var pano := Image.load_from_file(SCANS.dir + "/" + kind + "_hdr.hdr")
		if pano == null:
			fail("nu am lumina „%s” (studio, day, sunset, interior)" % kind)
			return
		var m := PanoramaSkyMaterial.new()
		m.panorama = ImageTexture.create_from_image(pano)
		k.sky_material = m
		k.radiance_size = Sky.RADIANCE_SIZE_512
		_sun_from(pano)
		sun.light_energy = {"studio": 1.2, "day": 4.6, "sunset": 4.0}.get(kind, 0.35)
		sun.light_color = Color({"day": "fff5e8", "sunset": "ffb27a"}.get(kind, "ffffff"))
		env.ssr_enabled = true
		env.ssr_max_steps = 96
		env.ssil_enabled = true
		env.ssil_intensity = 0.8
		env.glow_enabled = sky
		env.glow_intensity = 0.25
		env.glow_bloom = 0.02
		if sky:
			env.adjustment_enabled = true
			env.adjustment_contrast = 1.2
			env.adjustment_saturation = 1.15
	else:
		_flat_sky(kind, k)
	env.background_mode = Environment.BG_SKY if sky else Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.ambient_light_energy = 0.8 if look != "real" else 1.0
	env.tonemap_mode = Environment.TONE_MAPPER_AGX if look == "real" else Environment.TONE_MAPPER_FILMIC
	env.tonemap_exposure = {"day": 0.7, "sunset": 1.35}.get(kind, 0.8) if look == "real" else 1.0
	env.ssao_enabled = true
	env.ssao_intensity = 2.4
	if sky:      # solul se pierde în zare, fără margine tăiată
		env.fog_enabled = true
		env.fog_mode = Environment.FOG_MODE_DEPTH
		env.fog_aerial_perspective = 1.0      # ceața ia culoarea cerului din spatele ei
		env.fog_sky_affect = 0.0
		env.fog_depth_begin = 60.0
		env.fog_depth_end = 220.0
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 30.0
	sun.shadow_blur = 1.4
	sun.light_angular_distance = 0.8
	add_child(sun)

func _flat_sky(kind: String, k: Sky) -> void:
	var s := ProceduralSkyMaterial.new()
	var c: Array = {"day": ["4f86c6", "cfdfea", "fff1dc", 1.25, Vector3(-48, 35, 0)],
		"sunset": ["3a4a74", "f2a867", "ffb473", 2.0, Vector3(-14, 50, 0)]}.get(kind,
		["ffffff", "8d939c", "ffffff", 1.3, Vector3(-42, -38, 0)])
	s.sky_top_color = Color(c[0])
	for p in ["sky_horizon_color", "ground_horizon_color", "ground_bottom_color"]:
		s.set(p, Color(c[1]))
	sun.light_color = Color(c[2])
	sun.light_energy = c[3]
	sun.rotation_degrees = c[4]
	k.sky_material = s

## întoarce lumina direcțională dinspre cel mai luminos punct al panoramei: umbrele cad cum cere cerul
func _sun_from(pano: Image) -> void:
	var im: Image = pano.duplicate()
	im.resize(256, 128, Image.INTERPOLATE_TRILINEAR)
	var best := -1.0
	var at_px := Vector2(64, 40)
	for y in 62:
		for x in 256:
			var v := im.get_pixel(x, y).get_luminance()
			if v > best:
				best = v
				at_px = Vector2(x + 0.5, y + 0.5)
	var phi := (at_px.x / 256.0 - 0.5) * TAU
	var th := clampf(at_px.y / 128.0, 0.1, 0.46) * PI
	var d := Vector3(sin(th) * sin(phi), cos(th), -sin(th) * cos(phi))
	sun.basis = Basis.looking_at(-d, Vector3.UP if absf(d.y) < 0.98 else Vector3.RIGHT)

## material scanat (culoare, relief, rugozitate), proiectat la scara lumii, deci merge și pe modele fără UV:
## concrete plaster brick oak planks floor grass asphalt slate metal marble fabric leather gravel
func scan(name: String, tint := Color.WHITE, size := 1.0) -> StandardMaterial3D:
	var key := "%s|%s|%s" % [name, tint, size]
	if _scans.has(key):
		return _scans[key]
	if not SCANS.mat.has(name):
		fail("material scanat necunoscut „%s” (merg: %s)" % [name, ", ".join(SCANS.mat.keys())])
		return StandardMaterial3D.new()
	var m := StandardMaterial3D.new()
	var tex := {}
	for part in ["diff", "nor", "arm"]:
		var im := Image.load_from_file("%s/%s_%s.jpg" % [SCANS.dir, name, part])
		im.generate_mipmaps(part == "nor")
		tex[part] = ImageTexture.create_from_image(im)
	m.albedo_texture = tex.diff
	m.albedo_color = tint
	m.normal_enabled = true
	m.normal_texture = tex.nor
	m.ao_enabled = true
	m.ao_texture = tex.arm
	m.ao_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	m.roughness_texture = tex.arm
	m.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_GREEN
	m.metallic = 1.0 if name == "metal" else 0.0
	m.metallic_texture = tex.arm
	m.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_BLUE
	if name in ["grass", "gravel", "asphalt", "fabric", "brick", "concrete"]:
		m.metallic_specular = 0.2       # mat în realitate: fără luciu de plastic la lumină razantă
	if name == "grass":
		m.albedo_color = tint * Color(0.46, 0.5, 0.4)
	m.uv1_triplanar = true
	m.uv1_world_triplanar = true
	m.uv1_scale = Vector3.ONE / maxf(float(SCANS.mat[name]) * unit * size, 0.0001)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	_scans[key] = m
	return m

func glass(tint := Color(0.75, 0.85, 0.88)) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(tint, 0.28)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.roughness = 0.03
	m.metallic = 0.3
	m.metallic_specular = 0.9
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	return m

const NAMES := [      # numele materialelor din programele de arhitectură (română, engleză) -> scanarea potrivită
	["sticl|glass|geam", "glass"], ["gazon|iarb|grass|lawn|vegeta", "grass"], ["asfalt|asphalt|pavaj", "asphalt"],
	["pietri|gravel", "gravel"], ["beton|concrete|bca|sapa|șap", "concrete"], ["caramid|cărămid|brick", "brick"],
	["tigl|țigl|ardezie|slate|roof_til", "slate"], ["tabl|tablă|zinc|metal|otel|oțel|alumin|steel|iron|fier|crom", "steel"],
	["lambriu|scandur|scândur|plank|lemn|wood|pin |stejar|oak|timber", "planks"], ["parchet|pardos|floor", "floor"],
	["marmur|marble|granit|piatr|stone", "marble"], ["textil|fabric|stof", "fabric"], ["piele|leather", "leather"],
	["tencui|vopsea|plaster|paint|zugrav|gips|alb|white|perete|wall|izola", "plaster"]]

## Modele fără texturi (exporturi din ArchiCAD, Revit, SketchUp): pune materialul scanat după numele materialului,
## păstrând culoarea aleasă de arhitect la vopsele, tencuieli și metale. Întoarce câte materiale a schimbat.
func realize(root: Node3D) -> int:
	var done := {}
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var old := mi.get_active_material(i) as BaseMaterial3D
			if old == null or old.albedo_texture != null:
				continue
			if not done.has(old):
				done[old] = _real_for(old)
			if done[old]:
				mi.set_surface_override_material(i, done[old])
	return done.values().filter(func(x): return x != null).size()

func _real_for(old: BaseMaterial3D) -> Material:
	var n := old.resource_name.to_lower()
	for pair in NAMES:
		var r := RegEx.create_from_string(pair[0])
		if r.search(n) == null:
			continue
		var c := old.albedo_color
		c.a = 1.0
		match pair[1]:
			"glass": return glass()
			"steel":      # tabla vopsită: culoarea ei, luciu satinat, nu scanarea ruginită
				var m := StandardMaterial3D.new()
				m.albedo_color = c.lightened(0.12)
				m.metallic = 0.55
				m.roughness = 0.38
				return m
			"plaster": return scan("plaster", c.lightened(0.25) if c.get_luminance() > 0.3 else c)
			"planks", "marble", "fabric":
				var g := c.get_luminance()
				return scan(pair[1], Color.WHITE.lerp(c / maxf(g, 0.05), 0.35))
		return scan(pair[1])
	return null

## plan invizibil care prinde doar umbra: obiectul „stă” pe filmare sau pe grafică
func shadow_floor(y := 0.0, size := 40.0) -> MeshInstance3D:
	var m := StandardMaterial3D.new()
	m.shadow_to_opacity = true
	m.albedo_color = Color.BLACK
	m.metallic_specular = 0.0
	var p := PlaneMesh.new()
	p.size = Vector2(size, size)
	return mesh(p, m, Vector3(0, y, 0))

## claritate de obiectiv: clar la `distance`, neclar în rest. Doar la cadru plin (strică alfa pe fundal transparent)
func focus(distance: float, amount := 0.06) -> void:
	var a := CameraAttributesPractical.new()
	a.dof_blur_far_enabled = true
	a.dof_blur_far_distance = distance * 1.15
	a.dof_blur_far_transition = distance * 0.8
	a.dof_blur_near_enabled = true
	a.dof_blur_near_distance = distance * 0.8
	a.dof_blur_near_transition = distance * 0.4
	a.dof_blur_amount = amount
	cam.attributes = a

func mat(color := "accent", rough := 0.45, metal := 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col(color)
	m.roughness = rough
	m.metallic = metal
	return m

func mesh(shape: Mesh, material: Material, pos := Vector3.ZERO) -> MeshInstance3D:
	var m := MeshInstance3D.new()
	m.mesh = shape
	m.material_override = material
	m.position = pos
	add_child(m)
	return m

func font(which := "display") -> FontFile:
	var f := FontFile.new()
	f.load_dynamic_font(_dir + "/" + S.fonts["font_" + which])
	return f

## text 3D cu grosime, centrat; width = lățimea lui în unități de scenă
func text3d(txt: String, width := 2.0, which := "display", depth := 0.12, material: Material = null) -> MeshInstance3D:
	var m := TextMesh.new()
	m.text = txt
	m.font = font(which)
	m.font_size = 96
	m.pixel_size = 0.01
	m.curve_step = 0.3
	var k := width / maxf(m.get_aabb().size.x, 0.001)
	m.pixel_size *= k
	m.depth = depth
	return mesh(m, material if material else mat("ink"))

func texture(name: String) -> ImageTexture:
	return ImageTexture.create_from_image(Image.load_from_file(_dir + "/" + IMAGES[name]))

## modelul .glb dat blocului, adus la înălțimea `size`, centrat, cu talpa la y = 0
func model(size := 2.0) -> Node3D:
	var doc := GLTFDocument.new()
	var st := GLTFState.new()
	if _model == "" or doc.append_from_file(_dir + "/" + _model, st) != OK:
		fail("modelul .glb nu se citește (lipsește, sau e comprimat cu meshopt / Draco: folosește exportul necomprimat)")
		return Node3D.new()
	var n: Node3D = doc.generate_scene(st)
	add_child(n)
	for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false):
		_normals(m)
	var box := AABB()
	var first := true
	for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false):
		var b := m.global_transform * m.get_aabb()
		box = b if first else box.merge(b)
		first = false
	var k := size / maxf(box.size.y, 0.001)
	var pivot := Node3D.new()
	add_child(pivot)
	n.reparent(pivot)
	n.scale *= k
	n.position = -Vector3(box.get_center().x, box.position.y, box.get_center().z) * k
	pivot.set_meta("size", box.size * k)
	unit = k
	pivot.set_meta("xf", Transform3D(Basis.from_scale(Vector3.ONE * k), n.position))
	if str(P.get("look", "real")) == "real":
		realize(pivot)
	return pivot
