# Bakes the helper maps the FPV drone textures are painted from (fpv_textures.py), on the drone's one 2048 UV sheet.
# BACKGROUND Blender only, on a COPY of FPV.blend (it rewires the 'FPV drone' material for baking):
#   blender -b --factory-startup <copy.blend> --python tools/fpv/fpv_bake_maps.py -- <out_dir> [size] [cpu]
# Writes float16 .npy arrays (H x W x C, row 0 = top of the texture):
#   zone.npy (material zone id, fpv_zones.py; -1 = empty), pos.npy (world position, m), nrm.npy (world shading normal),
#   tan.npy (world UV tangent, the one normal maps use), ao.npy (R: occlusion within 5 cm, G: within 4 mm, B: bevel edge
#   amount 1 - dot(bevel normal, normal) with a 1.2 mm radius). Props and blur discs are kept out of the AO of everything else
#   (they spin); the prop itself is baked with the arm / motor under it. Stacked copies (motors, props) are not baked - their
#   FL originals own the shared islands.
import bpy, sys, os, time
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = argv[0] if argv else os.path.expanduser('~/Downloads/TarkovMods/FPV/work/maps')
N = int(argv[1]) if len(argv) > 1 else 2048
FORCE_CPU = len(argv) > 2 and argv[2] == 'cpu'
os.makedirs(OUT, exist_ok=True)
STACKED = {'FPV_motor_FR', 'FPV_motor_BL', 'FPV_motor_BR', 'FPV_prop_FR', 'FPV_prop_BL', 'FPV_prop_BR'}

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
dev = 'CPU'
if not FORCE_CPU:
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for t in ('OPTIX', 'CUDA'):
            try:
                prefs.compute_device_type = t
            except TypeError:
                continue
            prefs.get_devices()
            if any(d.type == t for d in prefs.devices):
                for d in prefs.devices: d.use = (d.type == t)
                scene.cycles.device = 'GPU'; dev = t
                break
    except Exception as e:
        print('GPU setup failed, CPU bake:', e)
print('bake device', dev)

coll = bpy.data.collections['FPV drone']
objs = [o for o in coll.objects if o.type == 'MESH']
main = [o for o in objs if o.data.materials and o.data.materials[0].name == 'FPV drone']
mat = bpy.data.materials['FPV drone']
for o in objs: o.hide_set(False); o.hide_render = False

def image(name, fill=0.0):
    img = bpy.data.images.get(name)
    if img: bpy.data.images.remove(img)
    img = bpy.data.images.new(name, N, N, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(np.full(N * N * 4, fill, np.float32))
    return img

def wire(build, img):
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    nt.links.new(build(nt), em.inputs['Color'])
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img
    for n in nt.nodes: n.select = False
    tex.select = True; nt.nodes.active = tex

def p_zone(nt):
    a = nt.nodes.new('ShaderNodeAttribute'); a.attribute_type = 'GEOMETRY'; a.attribute_name = 'zone'
    return a.outputs['Fac']

def p_geo(name):
    def f(nt):
        return nt.nodes.new('ShaderNodeNewGeometry').outputs[name]
    return f

def p_tan(nt):
    t = nt.nodes.new('ShaderNodeTangent'); t.direction_type = 'UV_MAP'; t.uv_map = 'UVMap'
    return t.outputs['Tangent']

def p_ao(nt):
    far = nt.nodes.new('ShaderNodeAmbientOcclusion'); far.samples = 8; far.inputs['Distance'].default_value = 0.05
    near = nt.nodes.new('ShaderNodeAmbientOcclusion'); near.samples = 8; near.inputs['Distance'].default_value = 0.004
    bev = nt.nodes.new('ShaderNodeBevel'); bev.samples = 8; bev.inputs['Radius'].default_value = 0.0012
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    dot = nt.nodes.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'
    nt.links.new(bev.outputs['Normal'], dot.inputs[0]); nt.links.new(geo.outputs['Normal'], dot.inputs[1])
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    nt.links.new(dot.outputs['Value'], inv.inputs[1])
    comb = nt.nodes.new('ShaderNodeCombineXYZ')
    nt.links.new(far.outputs['AO'], comb.inputs[0]); nt.links.new(near.outputs['AO'], comb.inputs[1]); nt.links.new(inv.outputs[0], comb.inputs[2])
    return comb.outputs['Vector']

def bake(img, selected, samples, clear=True):
    vl = bpy.context.view_layer
    for o in vl.objects: o.select_set(False)
    for o in selected: o.select_set(True)
    vl.objects.active = selected[0]
    scene.cycles.samples = samples
    scene.render.bake.margin = 8; scene.render.bake.margin_type = 'EXTEND'; scene.render.bake.use_clear = clear
    t = time.time()
    bpy.ops.object.bake(type='EMIT', margin=8, margin_type='EXTEND', use_clear=clear, target='IMAGE_TEXTURES')
    print(f'  baked {img.name} ({samples} spp) in {time.time() - t:.1f}s')

def save(img, name, ch):
    a = np.empty(N * N * 4, np.float32); img.pixels.foreach_get(a)
    a = a.reshape(N, N, 4)[::-1, :, :ch]                         # Blender rows run bottom-up; store top-down like the PNGs
    np.save(os.path.join(OUT, name + '.npy'), a.astype(np.float16))

bakeable = [o for o in main if o.name not in STACKED]
props = [o for o in objs if o.name.startswith('FPV_prop')]               # props + blur discs
for o in objs:
    if o.name.startswith('FPV_propblur'): o.hide_render = True            # never in any bake

# 1) emission passes: zone id (empty texels = -1), position, normal, tangent
for name, build, ch, fill in (('zone', p_zone, 1, -1.0), ('pos', p_geo('Position'), 3, 0.0), ('nrm', p_geo('Normal'), 3, 0.0), ('tan', p_tan, 3, 0.0)):
    img = image('bake_' + name, fill)
    wire(build, img)
    scene.render.bake.use_clear = False
    bake(img, bakeable, 1, clear=False)                                    # keep the -1 fill where nothing is baked
    save(img, name, ch)

# 2) AO / edges of everything but the props, props out of the scene (they spin)
img = image('bake_ao', 1.0)
wire(p_ao, img)
for o in props: o.hide_render = True
bake(img, [o for o in bakeable if not o.name.startswith('FPV_prop')], 96, clear=False)
a_main = np.empty(N * N * 4, np.float32); img.pixels.foreach_get(a_main)
# 3) the FL prop on its own (with the frame / motor under it), into a -1 filled image so its texels can be told apart
img2 = image('bake_ao_prop', -1.0)
wire(p_ao, img2)
pfl = bpy.data.objects['FPV_prop_FL']; pfl.hide_render = False
bake(img2, [pfl], 96, clear=False)
a_prop = np.empty(N * N * 4, np.float32); img2.pixels.foreach_get(a_prop)
a_main = a_main.reshape(N, N, 4); a_prop = a_prop.reshape(N, N, 4)
m = a_prop[..., 0] > -0.5
a_main[m] = a_prop[m]
np.save(os.path.join(OUT, 'ao.npy'), a_main[::-1, :, :3].astype(np.float16))
print('maps written to', OUT, sorted(os.listdir(OUT)))
