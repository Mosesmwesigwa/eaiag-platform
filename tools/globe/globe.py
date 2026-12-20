# Renders the home page globe (eaiag/static/media/globe.mp4). Run from this folder after texture.py:
#   blender -b -noaudio -P globe.py -- 240 400 frames/f_
#   ffmpeg -framerate 24 -i frames/f_%04d.png -c:v libx264 -preset veryslow -crf 34 -pix_fmt yuv420p -movflags +faststart -an globe.mp4
import bpy, math, sys
argv = sys.argv[sys.argv.index("--") + 1:]
frames, size, out = int(argv[0]), int(argv[1]), argv[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 12
sc.cycles.use_denoising = False
sc.render.resolution_x = sc.render.resolution_y = size
sc.render.film_transparent = False
sc.render.image_settings.file_format = "PNG"
sc.frame_start, sc.frame_end = 1, frames
sc.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=1)
globe = bpy.context.active_object
bpy.ops.object.shade_smooth()
mat = bpy.data.materials.new("m"); mat.use_nodes = True
nt = mat.node_tree; nt.nodes.clear()
tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(__import__("os").path.abspath("texture.png")); tex.interpolation = "Cubic"
lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = 0.35
mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs[3].default_value = 1.0; mr.inputs[4].default_value = 0.78
mul = nt.nodes.new("ShaderNodeMixRGB"); mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1
em = nt.nodes.new("ShaderNodeEmission")
outn = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(lw.outputs["Facing"], mr.inputs[0])
nt.links.new(tex.outputs["Color"], mul.inputs[1])
nt.links.new(mr.outputs[0], mul.inputs[2])
nt.links.new(mul.outputs[0], em.inputs[0])
nt.links.new(em.outputs[0], outn.inputs[0])
globe.data.materials.append(mat)
pivot = bpy.data.objects.new("pivot", None); sc.collection.objects.link(pivot)
pivot.rotation_euler = (math.radians(8), 0, 0)
globe.parent = pivot
# Start with Africa facing the camera, then one full turn, so the loop is seamless.
start = math.radians(-110)
globe.rotation_euler = (0, 0, start); globe.keyframe_insert("rotation_euler", index=2, frame=1)
globe.rotation_euler = (0, 0, start + 2 * math.pi); globe.keyframe_insert("rotation_euler", index=2, frame=frames + 1)
for fc in globe.animation_data.action.fcurves:
    for k in fc.keyframe_points: k.interpolation = "LINEAR"
cam_data = bpy.data.cameras.new("c"); cam_data.type = "ORTHO"; cam_data.ortho_scale = 2.12
cam = bpy.data.objects.new("c", cam_data); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, -6, 0); cam.rotation_euler = (math.radians(90), 0, 0)
sc.render.filepath = out
if len(argv) > 3:
    sc.frame_set(int(argv[3])); sc.render.filepath = out; bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
