# @help: confetti care zboară, încetinesc în aer și se rostogolesc prinzând lumina, în culorile stilului; transparent, peste vorbitor. Doar pe o reușită reală (lansare, rezultat, „am câștigat”)
# @params: {"amount": "num", "from": "sides|top"}
# @dur: [1.5, 6]
# @hits: [["pop", 0.0, 0]]
# Fără GPUParticles: fiecare hârtie e o funcție de timp (frecare cu aerul, plutire, rotație pe trei axe), deci cadrul
# de la secunda t e mereu același, și în preview, și în render.
var bits: Array[Dictionary] = []
var mm := MultiMesh.new()

func build() -> void:
	light("studio")
	camera(Vector3(0, 0, 10), Vector3.ZERO, 35)
	var hh := tan(deg_to_rad(17.5)) * 10.0
	var hw := hh * W / H
	var sides: bool = P.get("from", "sides") == "sides"
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	var quad := QuadMesh.new()
	quad.size = Vector2(0.10, 0.17)
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = quad
	mm.instance_count = clampi(int(P.get("amount", 180)), 10, 1500)
	var colors := [col("accent"), col("accent2"), col("ink")]
	for i in mm.instance_count:
		var b := {}
		if sides:
			var x := -1.0 if i % 2 == 0 else 1.0
			var a := rng.randfn(0.42, 0.2)      # unghiul tunului față de verticală
			var v := rng.randf_range(0.45, 1.0) * hh * 6.0
			b.p = Vector3(x * (hw + 0.25), -hh * 0.45, rng.randf_range(-0.6, 0.6))
			b.v = Vector3(-x * sin(a) * v * clampf(W / H * 1.6, 0.7, 1.7), cos(a) * v, rng.randfn(0, 1.0))
			b.t0 = rng.randf() * 0.12
		else:
			b.p = Vector3(rng.randf_range(-hw, hw) * 1.1, hh + 0.3, rng.randf_range(-1, 1))
			b.v = Vector3(rng.randfn(0, 0.8), -1.0, 0)
			b.t0 = rng.randf() * DUR * 0.5
		b.k = rng.randf_range(2.4, 3.6)         # frecarea
		b.fall = rng.randf_range(1.0, 1.9)      # viteza de plutire
		b.ph = rng.randf() * TAU
		b.sway = rng.randf_range(0.08, 0.28)
		b.axis = Vector3(rng.randfn(), rng.randfn(), rng.randfn()).normalized()
		b.spin = rng.randf_range(4.0, 11.0) * (1 if rng.randf() < 0.5 else -1)
		b.s = rng.randf_range(0.6, 1.25)
		bits.append(b)
		mm.set_instance_color(i, colors[[0, 0, 1, 1, 2][i % 5]])
	var node := MultiMeshInstance3D.new()
	node.multimesh = mm
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	node.custom_aabb = AABB(Vector3(-20, -20, -20), Vector3(40, 40, 40))
	var m := StandardMaterial3D.new()
	m.vertex_color_use_as_albedo = true
	m.vertex_color_is_srgb = true
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	m.roughness = 0.35
	m.disable_receive_shadows = true
	node.material_override = m
	add_child(node)

func at(t: float) -> void:
	for i in bits.size():
		var b := bits[i]
		var x := maxf(t - b.t0, 0.0)
		var e: float = (1.0 - exp(-b.k * x)) / b.k
		var pos: Vector3 = b.p + b.v * e + Vector3(0, -b.fall * (x - e), 0)
		pos.x += sin(x * 3.1 + b.ph) * b.sway * minf(x, 1.0)
		var turn := Basis(Vector3.UP, b.ph) * Basis(b.axis, b.ph + b.spin * x)
		var show: float = b.s if t >= b.t0 else 0.0
		mm.set_instance_transform(i, Transform3D(turn.scaled(Vector3.ONE * maxf(show, 0.0001)), pos))
