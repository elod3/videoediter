# @help: casa din planșă în realitate: modelul 3D se desenează linie cu linie ca plan tehnic pe albastru, apoi un val pornit din mijloc îl transformă în clădire reală (materiale, soare, iarbă), cu aceeași cameră în mișcare. Cadru plin. Deschidere de clip la arhitectură, construcții, imobiliare
# @params: {"model": "path*", "at": "num", "light": "day|sunset", "ground": "grass|asphalt|gravel|concrete", "turn": "num", "zoom": "num", "paper": "str"}
# @dur: [3.5, 12]
# @hits: [["whoosh", 0.0, -6]]
# at = secunda în care pornește valul (implicit 45% din durată), pusă pe cuvântul spus.
var size := Vector3.ONE
var radius := 1.0
var wave_at := 1.0
var far := 1.0
var mats: Array[ShaderMaterial] = []
var shaders := {}
var lines: ShaderMaterial

# Materialele obișnuite nu lasă să li se adauge cod, deci scena folosește shaderul ăsta: aceleași hărți (scanate, pe
# trei axe, sau pe UV-ul modelului), plus valul: dincolo de el, suprafața e hârtie albastră.
const WAVE := "shader_type spatial; render_mode %s;
uniform vec4 tint = vec4(1.0); uniform bool has_tex = false; uniform bool tri = false; uniform bool has_nor = false; uniform bool has_arm = false;
uniform sampler2D t_diff : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D t_nor : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D t_arm : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float scale = 1.0; uniform float rough = 1.0; uniform float metal = 0.0; uniform float spec = 0.5; uniform bool see = false;
uniform float vd_r = 0.0; uniform vec3 vd_paper; uniform float vd_edge = 1.0; uniform float vd_grid = 0.0;
varying vec3 w; varying vec3 wn;
void vertex(){ w = (MODEL_MATRIX*vec4(VERTEX,1.0)).xyz; wn = normalize(mat3(MODEL_MATRIX)*NORMAL); }
float line(vec2 p, float s, float k){ vec2 g = abs(fract(p/s-0.5)-0.5)*s/fwidth(p); return 1.0-clamp(min(g.x,g.y)-k,0.0,1.0); }
vec4 three(sampler2D t, vec3 b){ return texture(t,w.zy*scale)*b.x + texture(t,w.xz*scale)*b.y + texture(t,vec2(w.x,-w.y)*scale)*b.z; }
void fragment(){
	vec3 n = normalize(wn); vec3 b = pow(abs(n), vec3(6.0)); b /= b.x+b.y+b.z;
	vec4 c = tint; vec3 arm = vec3(1.0, rough, metal);
	if (has_tex) c *= tri ? three(t_diff, b) : texture(t_diff, UV);
	if (has_arm) { vec3 x = tri ? three(t_arm, b).rgb : texture(t_arm, UV).rgb; arm = vec3(x.r, x.g*rough, x.b*metal); }
	if (has_nor && tri) {
		vec2 k = (three(t_nor, b).xy*2.0-1.0)*0.8;
		vec3 up = abs(n.y) > 0.7 ? vec3(1.0,0.0,0.0) : vec3(0.0,1.0,0.0);
		vec3 tg = normalize(cross(up, n)); vec3 bt = cross(n, tg);
		vec3 m = normalize(n + tg*k.x + bt*k.y);
		NORMAL = normalize((VIEW_MATRIX*vec4(FRONT_FACING ? m : -m, 0.0)).xyz);
	}
	float d = length(w.xz) + 0.35*w.y;
	float paper = smoothstep(vd_r, vd_r + vd_edge*0.04, d);
	float front = exp(-pow((d - vd_r)/(vd_edge*0.035), 2.0)) * step(0.001, vd_r);
	vec3 blue = vd_paper;
	if (vd_grid > 0.0) blue += (0.05*line(w.xz, vd_grid, 0.0) + 0.09*line(w.xz, vd_grid*5.0, 0.3)) * exp(-d/(vd_edge*1.8));
	ALBEDO = mix(c.rgb, vec3(0.0), paper);
	AO = mix(arm.r, 1.0, paper); ROUGHNESS = mix(arm.g, 1.0, paper); METALLIC = mix(arm.b, 0.0, paper); SPECULAR = mix(spec, 0.0, paper);
	EMISSION = blue*paper + vec3(1.0, 0.82, 0.55)*front*0.9;
	%s
}"

func _paper() -> Vector3:
	var c := Color(str(P.get("paper", "#0f3d78"))).srgb_to_linear()
	return Vector3(c.r, c.g, c.b) * 1.7

func _wave(m: BaseMaterial3D, grid := 0.0) -> ShaderMaterial:
	var glassy := m.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA
	var x := ShaderMaterial.new()
	if not shaders.has(glassy):
		shaders[glassy] = Shader.new()
		shaders[glassy].code = WAVE % ["cull_disabled", "ALPHA = mix(c.a, 1.0, paper);" if glassy else ""]
	x.shader = shaders[glassy]
	var set_ := {"tint": m.albedo_color, "has_tex": m.albedo_texture != null, "t_diff": m.albedo_texture,
		"has_nor": m.normal_enabled and m.normal_texture != null, "t_nor": m.normal_texture,
		"has_arm": m.roughness_texture != null, "t_arm": m.roughness_texture, "tri": m.uv1_triplanar,
		"scale": m.uv1_scale.x, "rough": m.roughness, "metal": m.metallic, "spec": m.metallic_specular,
		"vd_paper": _paper(), "vd_edge": radius, "vd_grid": grid}
	for k in set_:
		x.set_shader_parameter(k, set_[k])
	mats.append(x)
	return x

func build() -> void:
	light(P.get("light", "day"), true)
	env.background_energy_multiplier = 1.35
	var root := model(2.0)
	size = root.get_meta("size", Vector3.ONE)
	radius = Vector2(size.x, size.z).length() * 0.5
	far = radius * 60.0
	env.fog_depth_begin = radius * 3.0
	env.fog_depth_end = radius * 26.0
	env.fog_density = 0.0
	wave_at = clampf(float(P.get("at", DUR * 0.45)), 0.5, DUR - 0.8)
	var cache := {}
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var m := mi.get_active_material(i) as BaseMaterial3D
			if m == null:
				continue
			if not cache.has(m):
				cache[m] = _wave(m)
			mi.set_surface_override_material(i, cache[m])
	var ground := mesh(PlaneMesh.new(), scan(str(P.get("ground", "grass")), Color.WHITE, 2.0), Vector3(0, -0.03, 0))
	(ground.mesh as PlaneMesh).size = Vector2(far, far) * 2.2
	ground.material_override = _wave(ground.material_override, unit * 1.0)
	# cerul de hârtie: o cupolă care se stinge când valul ajunge la ea
	var dome := SphereMesh.new()
	dome.radius = far
	dome.height = far * 2.0
	var dm := StandardMaterial3D.new()
	dm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	dm.cull_mode = BaseMaterial3D.CULL_FRONT
	dm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	var pv := _paper()
	dm.albedo_color = Color(pv.x, pv.y, pv.z).linear_to_srgb()
	var d := mesh(dome, dm)
	d.name = "Hartie"
	d.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	lines = ShaderMaterial.new()
	lines.shader = Shader.new()
	lines.shader.code = "shader_type spatial; render_mode unshaded, cull_disabled, shadows_disabled, depth_draw_never;
uniform float t; uniform float vd_r; uniform float px; varying float at_; varying float heavy; varying vec3 w;
void vertex(){
	vec3 a = (MODELVIEW_MATRIX*vec4(VERTEX,1.0)).xyz; vec3 dir = mat3(MODELVIEW_MATRIX)*NORMAL;
	a += normalize(cross(normalize(dir), normalize(a)))*UV.x*(-a.z)*px + normalize(-a)*(-a.z)*0.0012;
	heavy = mix(0.35, 1.0, UV2.y); w = VERTEX; at_ = UV.y - (t-UV2.x)/0.45; POSITION = PROJECTION_MATRIX*vec4(a,1.0);
}
void fragment(){
	if (at_ > 0.0) discard;
	float d = length(w.xz) + 0.35*w.y;
	ALBEDO = vec3(1.0); ALPHA = heavy*smoothstep(vd_r, vd_r+0.02, d);
}"
	lines.set_shader_parameter("px", tan(deg_to_rad(17.5)) / H * 1.05 * H / 1920.0)
	var lm := MeshInstance3D.new()
	lm.mesh = _edges(root.get_meta("xf"))
	lm.material_override = lines
	lm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(lm)

## muchiile vin gata calculate (motion/edges.py): câte 6 numere pe muchie; aici devin panglici cu grosime fixă în pixeli
func _edges(xf: Transform3D) -> ArrayMesh:
	var raw := FileAccess.get_file_as_bytes(_dir + "/edges.bin").to_float32_array()
	var n := raw.size() / 6
	var v := PackedVector3Array(); v.resize(n * 4)
	var d := PackedVector3Array(); d.resize(n * 4)
	var uv := PackedVector2Array(); uv.resize(n * 4)
	var uv2 := PackedVector2Array(); uv2.resize(n * 4)
	var ix := PackedInt32Array(); ix.resize(n * 6)
	var draw := maxf(wave_at - 0.9, 0.4)
	for i in n:
		var a := xf * Vector3(raw[i * 6], raw[i * 6 + 1], raw[i * 6 + 2])
		var b := xf * Vector3(raw[i * 6 + 3], raw[i * 6 + 4], raw[i * 6 + 5])
		var mid := (a + b) * 0.5
		var when := -0.3 + (draw + 0.3) * (0.55 * clampf(Vector2(mid.x, mid.z).length() / radius, 0, 1) + 0.45 * clampf(mid.y / size.y, 0, 1))
		var dir := (b - a).normalized()
		for c in 4:
			var o := i * 4 + c
			v[o] = a if c < 2 else b
			d[o] = dir
			uv[o] = Vector2(-1 if c % 2 == 0 else 1, 0 if c < 2 else 1)
			uv2[o] = Vector2(when, clampf(a.distance_to(b) / (radius * 0.18), 0, 1))
		var j := i * 6
		ix[j] = i * 4; ix[j + 1] = i * 4 + 1; ix[j + 2] = i * 4 + 3
		ix[j + 3] = i * 4; ix[j + 4] = i * 4 + 3; ix[j + 5] = i * 4 + 2
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v; arr[Mesh.ARRAY_NORMAL] = d; arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_TEX_UV2] = uv2; arr[Mesh.ARRAY_INDEX] = ix
	var out := ArrayMesh.new()
	out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return out

func at(t: float) -> void:
	var x := clampf((t - wave_at) / minf(1.5, DUR - wave_at), 0.0, 1.0)
	var r := 0.0 if x <= 0.0 else radius * (2.6 * pow(x, 1.7)) + far * 1.5 * smoothstep(0.72, 1.0, x)
	for m in mats:
		m.set_shader_parameter("vd_r", r)
	lines.set_shader_parameter("vd_r", r)
	lines.set_shader_parameter("t", t)
	env.fog_density = smoothstep(0.7, 1.0, x)
	var dome := get_node("Hartie") as MeshInstance3D
	var fade := smoothstep(0.45, 0.85, x)
	(dome.material_override as StandardMaterial3D).albedo_color.a = 1.0 - fade
	dome.visible = fade < 0.999
	# camera: coboară din plan (aproape de sus) spre ochiul omului; accelerează în val, apoi abia alunecă
	var k := smoothstep(0.0, 1.0, clampf(t / (wave_at + 1.1), 0, 1))
	var a := deg_to_rad(-62.0 + float(P.get("turn", 46)) * (0.6 * k + 0.4 * t / DUR))
	var half := atan(tan(deg_to_rad(17.5)) * minf(1.0, W / H))
	var dist := radius / sin(half) / clampf(P.get("zoom", 1.5), 0.5, 6.0) * lerpf(1.2, 0.72, k) * (1.0 - 0.08 * t / DUR)
	var up := lerpf(0.95, 0.17, k)
	sun.directional_shadow_max_distance = dist + radius * 1.5
	camera(Vector3(sin(a) * cos(up), sin(up), cos(a) * cos(up)) * dist, Vector3(0, size.y * 0.35, 0))
	cam.far = far * 3.0
	cam.near = dist * 0.01
