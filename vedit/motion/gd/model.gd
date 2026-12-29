# @help: un model 3D (.glb: casă, produs, mobilier) sub lumină de zi, cu camera care îl înconjoară încet și umbră pe sol. Pe momentul în care se vorbește chiar despre obiectul acela
# @params: {"model": "path*", "light": "studio|day|sunset|interior", "ground": "grass|asphalt|gravel|concrete", "look": "real|flat", "turn": "num", "zoom": "num", "sky": "bool"}
# @dur: [1.5, 20]
# @hits: [["whoosh", -0.1, -4]]
var size := Vector3.ONE
var radius := 1.0

func build() -> void:
	light(P.get("light", "day"), P.get("sky", false))
	size = model(2.0).get_meta("size", Vector3.ONE)
	radius = size.length() * 0.5
	if P.get("sky", false):
		var g := str(P.get("ground", "grass"))
		mesh(BoxMesh.new(), scan(g, Color.WHITE, 2.0) if P.get("look", "real") == "real" else mat("#a9a597", 0.95),
			Vector3(0, -0.52, 0)).scale = Vector3(1200, 1, 1200)
		env.fog_depth_begin = radius * 5.0
		env.fog_depth_end = radius * 22.0
	else:
		shadow_floor()

func at(t: float) -> void:
	var a := deg_to_rad(-35.0 + float(P.get("turn", 50)) * t / DUR)
	var half := atan(tan(deg_to_rad(17.5)) * minf(1.0, W / H))      # cadrul vertical e mai strâmt pe lățime
	var d := radius / sin(half) * lerpf(1.12, 1.0, ease_at(t, 0, 0.8))
	d /= clampf(P.get("zoom", 1.0), 0.5, 6.0)      # zoom > 1: modelul are teren în jur și contează clădirea din mijloc
	sun.directional_shadow_max_distance = d + radius
	camera(Vector3(sin(a) * d, size.y * 0.5 + d * 0.24, cos(a) * d), Vector3(0, size.y * 0.45, 0))
