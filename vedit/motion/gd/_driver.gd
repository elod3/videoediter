# Rulează în Godot-ul lui vedit: pune blocul (sau scena unui proiect) într-un viewport de mărimea montajului și scrie
# cadrele PNG cu alfa. Timpul e fix (--fixed-fps), deci particulele și fizica ies la fel la fiecare randare.
extends SceneTree

# Godot dă culoarea înmulțită cu alfa: în liniar la 3D, direct în sRGB la 2D. Le adun în liniar (de `blur` ori pe
# cadru, la momente diferite din obturator: motion blur adevărat), apoi despart culoarea de alfa pentru PNG.
const LIN := "vec3 lin(vec3 c){return mix(pow((c+0.055)/1.055,vec3(2.4)),c/12.92,vec3(lessThan(c,vec3(0.04045))));}
vec3 enc(vec3 c){return mix(1.055*pow(c,vec3(1.0/2.4))-0.055,c*12.92,vec3(lessThan(c,vec3(0.0031308))));}
"
const ADD := "shader_type canvas_item; render_mode blend_add, unshaded;
uniform sampler2D ui : filter_nearest; uniform float w;
" + LIN + "void fragment(){
	vec4 a = texture(TEXTURE, UV), b = texture(ui, UV);
	vec3 cb = b.a > 0.0 ? lin(clamp(b.rgb/b.a, 0.0, 1.0))*b.a : vec3(0.0);
	COLOR = vec4(cb + a.rgb*(1.0-b.a), w);     // TEXTURE vine deja liniar într-un viewport HDR 2D;     // blend_add înmulțește singur cu alfa
}"
const ADD_A := "shader_type canvas_item; render_mode blend_add, unshaded;
uniform sampler2D ui : filter_nearest; uniform float w;
void fragment(){
	float a = texture(TEXTURE, UV).a, b = texture(ui, UV).a;
	COLOR = vec4(vec3(b + a*(1.0-b)) * w, 1.0);
}"
const OUT := "shader_type canvas_item; render_mode blend_disabled, unshaded;
uniform sampler2D alfa : filter_nearest;
" + LIN + "void fragment(){
	vec3 c = texture(TEXTURE, UV).rgb; float a = clamp(texture(alfa, UV).r, 0.0, 1.0);
	COLOR = vec4(a > 0.002 ? enc(clamp(c/a, 0.0, 1.0)) : vec3(0.0), a > 0.998 ? 1.0 : a);
}"

func _sheet(tex: Texture2D, code: String, size: Vector2i, parent: Node) -> ShaderMaterial:
	var r := TextureRect.new()
	r.texture = tex
	r.size = Vector2(size)
	var m := ShaderMaterial.new()
	m.shader = Shader.new()
	m.shader.code = code
	r.material = m
	parent.add_child(r)
	return m

func _viewport(size: Vector2i, parent: Node) -> SubViewport:
	var v := SubViewport.new()
	v.size = size
	v.transparent_bg = true
	v.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	parent.add_child(v)
	return v

func _initialize() -> void:
	var job: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	var dir: String = OS.get_cmdline_user_args()[0].get_base_dir()
	seed(7)
	root.size = Vector2i(64, 64)
	var size := Vector2i(int(job.W), int(job.H))
	var final := _viewport(size, root)
	var sum := _viewport(size, final)          # suma culorilor și suma alfa, pe 16 biți
	var sum_a := _viewport(size, final)
	for v: SubViewport in [sum, sum_a]:
		v.use_hdr_2d = true
	var world := _viewport(size, sum)
	world.own_world_3d = true
	world.msaa_3d = Viewport.MSAA_4X
	world.positional_shadow_atlas_size = 4096
	var ui := _viewport(size, sum)
	var blur: int = maxi(1, int(job.BLUR))
	for pair in [[sum, ADD], [sum_a, ADD_A]]:
		var m := _sheet(world.get_texture(), pair[1], size, pair[0])
		m.set_shader_parameter("ui", ui.get_texture())
		m.set_shader_parameter("w", 1.0 / blur)
	_sheet(sum.get_texture(), OUT, size, final).set_shader_parameter("alfa", sum_a.get_texture())

	paused = true
	var block: Node = null
	var skip := 0
	if job.PROJECT:
		var packed: PackedScene = load(job.PROJECT.scene)
		if packed == null:
			quit(1)
			return
		var scene := packed.instantiate()
		world.add_child(scene)
		if job.PROJECT.camera != "":
			scene.get_node(NodePath(job.PROJECT.camera)).make_current()
		skip = int(round(job.PROJECT.from * job.FPS))
	else:
		var script: GDScript = load("res://block.gd")
		if script == null or not script.can_instantiate():
			quit(1)
			return
		block = script.new()
		block.setup(job, dir, ui)
		world.add_child(block)
		block.build()
	if job.PROJECT or (block.env and block.env.background_mode == Environment.BG_SKY):
		world.transparent_bg = false      # altfel cerul iese transparent
	# câteva cadre pe loc: shadere compilate, umbre și lumină așezate, înainte să pornească timpul
	for i in 8:
		await RenderingServer.frame_post_draw
	paused = false
	var last: int = int(job.ONLY) if job.ONLY >= 0 else int(job.N) - 1
	var tasks: Array[int] = []
	var first := -skip
	if job.ONLY >= 0 and block and block.find_children("*", "GPUParticles3D", true, false).is_empty() \
			and block.find_children("*", "RigidBody3D", true, false).is_empty():
		first = last      # blocul e funcție de timp: un cadru de preview nu are de ce să treacă prin toate dinainte
	for i in range(first, last + 1):
		for v: SubViewport in [sum, sum_a]:
			v.render_target_clear_mode = SubViewport.CLEAR_MODE_ONCE
		for k in blur:    # obturator de 180°: momentele stau în prima jumătate a cadrului
			if block:
				block.at((i + 0.5 * k / blur) / float(job.FPS))
			await RenderingServer.frame_post_draw
			for v: SubViewport in [sum, sum_a]:
				v.render_target_clear_mode = SubViewport.CLEAR_MODE_NEVER
		if i < 0 or (job.ONLY >= 0 and i != last):
			continue
		var img := final.get_texture().get_image()
		img.convert(Image.FORMAT_RGBA8)
		var path := "%s/%05d.png" % [job.OUT, 0 if job.ONLY >= 0 else i]
		tasks.append(WorkerThreadPool.add_task(func(): img.save_png(path)))
		if tasks.size() > 8:    # cel mult 8 cadre în memorie
			WorkerThreadPool.wait_for_task_completion(tasks.pop_front())
	for t in tasks:
		WorkerThreadPool.wait_for_task_completion(t)
	FileAccess.open(dir + "/ok", FileAccess.WRITE).store_string("ok")
	quit()
