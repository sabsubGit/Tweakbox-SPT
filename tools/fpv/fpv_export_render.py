# FBX export for Painter + the preview render of the FPV drone. BACKGROUND Blender only, on a COPY of FPV.blend (an FBX export
# through the MCP once closed the user's Blender):
#   blender -b --factory-startup <copy.blend> --python tools/fpv/fpv_export_render.py -- [fbx] [render] [cpu]
# fbx:    ~/Downloads/TarkovMods/FPV/export/FPV_drone.fbx - every 'FPV drone' mesh incl. the blur discs, Blender's default FBX
#         axes / scale, triangulated, custom normals, materials pointing at the 2048 textures.
# render: ~/Downloads/TarkovMods/FPV/renders/FPV_drone.png - 1920x1080 Cycles, three-quarter view from the front right, blades
#         shown (blur discs hidden), soft studio light over a dark ground.
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['fbx', 'render']
ROOT = os.path.expanduser('~/Downloads/TarkovMods/FPV')
exec(open('/mnt/storage/Code/Tweakbox/tools/fpv/fpv_material.py').read())
fpv_material(preview=False)
scene = bpy.context.scene
coll = bpy.data.collections['FPV drone']
objs = [o for o in coll.objects if o.type == 'MESH']
for o in objs: o.hide_set(False); o.hide_render = False

if 'fbx' in argv:
    os.makedirs(os.path.join(ROOT, 'export'), exist_ok=True)
    for o in bpy.context.view_layer.objects: o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    path = os.path.join(ROOT, 'export', 'FPV_drone.fbx')
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={'MESH'}, use_triangles=True,
                             use_mesh_modifiers=True, path_mode='ABSOLUTE', bake_anim=False)
    print('FBX written', path, os.path.getsize(path), 'bytes')

if 'render' in argv:
    for o in objs:
        if o.name.startswith('FPV_propblur_'): o.hide_render = True
    scene.render.engine = 'CYCLES'
    dev = 'CPU'
    if 'cpu' not in argv:
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            for t in ('OPTIX', 'CUDA'):
                try: prefs.compute_device_type = t
                except TypeError: continue
                prefs.get_devices()
                if any(d.type == t for d in prefs.devices):
                    for d in prefs.devices: d.use = (d.type == t)
                    scene.cycles.device = 'GPU'; dev = t; break
        except Exception as e:
            print('GPU setup failed:', e)
    print('render device', dev)
    scene.cycles.samples = 192 if dev != 'CPU' else 64
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1920, 1080, 100
    scene.render.image_settings.file_format = 'PNG'; scene.render.image_settings.color_mode = 'RGB'
    scene.render.film_transparent = False
    # world: dim neutral studio
    w = bpy.data.worlds.new('FPV studio'); scene.world = w
    nt = w.node_tree; bg = next(n for n in nt.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.045, 0.047, 0.05, 1); bg.inputs['Strength'].default_value = 1.0
    # ground far below (flying), matte
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, -0.22))
    gnd = bpy.context.object; gm = bpy.data.materials.new('ground'); gm.use_nodes = True
    gb = next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    gb.inputs['Base Color'].default_value = (0.06, 0.058, 0.055, 1); gb.inputs['Roughness'].default_value = 0.9
    gnd.data.materials.append(gm)
    target = Vector((0.0, 0.035, -0.012))
    def light(name, kind, loc, energy, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, kind); ld.energy = energy; ld.color = color
        if kind == 'AREA': ld.size = size
        ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob); ob.location = loc
        d = target - Vector(loc); ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        return ob
    light('key', 'AREA', (0.9, 0.6, 1.1), 22, 0.9, (1.0, 0.96, 0.9))
    light('fill', 'AREA', (-1.1, 0.9, 0.5), 6, 1.2, (0.85, 0.9, 1.0))
    light('rim', 'AREA', (-0.4, -1.2, 0.8), 16, 0.6, (0.95, 0.97, 1.0))
    cam_d = Vector((0.8, 1.0, 0.42)).normalized()
    camd = bpy.data.cameras.new('cam'); camd.lens = 50; camd.sensor_width = 36
    cam = bpy.data.objects.new('cam', camd); scene.collection.objects.link(cam)
    cam.location = target + cam_d * 0.78
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam
    camd.dof.use_dof = True; camd.dof.focus_distance = 0.78; camd.dof.aperture_fstop = 8.0
    os.makedirs(os.path.join(ROOT, 'renders'), exist_ok=True)
    scene.render.filepath = os.path.join(ROOT, 'renders', 'FPV_drone.png')
    bpy.ops.render.render(write_still=True)
    print('render written', scene.render.filepath)
