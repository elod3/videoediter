"""Rulează ÎN Blender (blender -b --python _driver.py -- job.json <mod>).

Moduri:
  exec          deschide scene.blend (sau face o scenă nouă), rulează block.py, salvează scene.blend; ce tipărește
                codul ajunge în out.txt, rezumatul scenei în out.json (blender_scene)
  anim          randează cadrele în frames/ (00000.png...): din scene.blend dacă există (bl_scene), altfel construiește
                scena din block.py (rețete, bl_script) și o salvează ca block.blend, de deschis în Blender
  still:<cadru> un singur cadru în still.png
Scena nouă: rezoluția montajului, film transparent, PNG RGBA, Standard, motion blur la 180°. O scenă deschisă își
păstrează motorul, transparența și culoarea; se impun doar rezoluția, cadrele și formatul de ieșire.
"""
import contextlib
import io
import json
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
job_path, mode = argv[0], argv[1]
work = os.path.dirname(os.path.abspath(job_path))
os.chdir(work)
J = json.load(open(job_path, encoding="utf-8"))
blend = os.path.join(work, "scene.blend")
opened = os.path.exists(blend)


def setup_new(sc):
    r = sc.render
    sc.frame_start, sc.frame_end = 0, J["N"] - 1
    r.film_transparent = True
    # Standard, nu AgX: culorile de brand ies cu hexul lor (AgX le mută spre alb și le desaturează).
    # Scenele fotorealiste cer look("agx").
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.5          # obturator la 180°, ca o cameră de film (și ca motion_blur din vedit)
    r.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.taa_render_samples = 48
    if hasattr(ev, "use_raytracing"):
        ev.use_raytracing = True         # reflexii adevărate pe crom/cupru, nu doar din lume
        o = getattr(ev, "ray_tracing_options", None)
        if o is not None:                # la rezoluție întreagă: la 1/2 (implicit) marginile de metal ies în trepte
            o.resolution_scale = "1"
            o.use_denoise = True
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    sc.cycles.seed = 0                   # același t = aceeași imagine


def output(sc):
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = J["W"], J["H"], 100
    fps = J["FPS"]
    r.fps = max(1, round(fps))
    r.fps_base = r.fps / fps
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 15
    if J.get("DRAFT"):                   # preview: ~10x mai repede; forma, mișcarea și culoarea rămân
        r.resolution_percentage = 50
        r.use_motion_blur = False
        sc.eevee.taa_render_samples = 8
        if hasattr(sc.eevee, "use_raytracing"):
            sc.eevee.use_raytracing = False
        sc.cycles.samples = 12
    if J["ENGINE"] == "cycles":          # fără GPU (VPS): EEVEE nu pornește, Cycles pe procesor da
        r.engine = "CYCLES"
        sc.cycles.device = "CPU"
        r.use_persistent_data = True


if opened:
    bpy.ops.wm.open_mainfile(filepath=blend, load_ui=False, use_scripts=False)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_new(bpy.context.scene)
sc = bpy.context.scene
output(sc)

if mode == "exec" or not opened:
    ns = {k: J[k] for k in ("P", "W", "H", "FPS", "N", "DUR", "FACE", "CAPS", "LUMA", "BEHIND", "S", "IMAGES",
                            "ASSETS", "ENGINE")}
    ns["__name__"] = "vedit_block"
    exec(compile(open("_lib.py", encoding="utf-8").read(), "_lib.py", "exec"), ns)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        exec(compile(open("block.py", encoding="utf-8").read(), "block.py", "exec"), ns)
    ns["_finish"]()
    sc = bpy.context.scene
    if mode == "exec":
        open("out.txt", "w", encoding="utf-8").write(printed.getvalue()[-6000:])
        obs = [{"name": o.name, "type": o.type, "at": [round(v, 2) for v in o.matrix_world.translation],
                "parent": o.parent.name if o.parent else None, "anim": bool(o.animation_data and o.animation_data.action)}
               for o in sc.objects]
        json.dump({"frames": [sc.frame_start, sc.frame_end], "fps": sc.render.fps / sc.render.fps_base,
                   "engine": sc.render.engine, "camera": sc.camera.name if sc.camera else None,
                   "transparent": sc.render.film_transparent, "view": sc.view_settings.view_transform,
                   "objects": obs[:80], "count": len(obs)}, open("out.json", "w", encoding="utf-8"))
        bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)

if mode == "anim":
    if not opened:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(work, "block.blend"), compress=True)
    else:
        sc.frame_end = sc.frame_start + J["N"] - 1
    sc.render.filepath = os.path.join(work, "frames", "#####")
    bpy.ops.render.render(animation=True)
    # numerotarea pornește de la frame_start al scenei; vedit vrea 00000.png...
    fr = sorted(f for f in os.listdir(os.path.join(work, "frames")) if f.endswith(".png"))
    for i, f in enumerate(fr):
        os.rename(os.path.join(work, "frames", f), os.path.join(work, "frames", f"_{i:05d}.png"))
    for i in range(len(fr)):
        os.rename(os.path.join(work, "frames", f"_{i:05d}.png"), os.path.join(work, "frames", f"{i:05d}.png"))
elif mode.startswith("still:"):
    # cadru cu cadru până la cel cerut: particulele și fizica se calculează doar pe drum, nu la un salt
    for f in range(sc.frame_start, sc.frame_start + int(mode.split(":")[1]) + 1):
        sc.frame_set(f)
    sc.render.filepath = os.path.join(work, "still.png")
    bpy.ops.render.render(write_still=True)
