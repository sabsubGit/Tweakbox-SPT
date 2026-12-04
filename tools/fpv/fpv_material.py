# Wires the FPV drone textures into the 'FPV drone' and 'FPV prop blur' materials (Principled BSDF), Unity HDRP channel layout:
# BaseMap RGB -> Base Color; MaskMap R -> Metallic, A (smoothness) -> 1 - x -> Roughness, G (AO) left unconnected (Blender adds
# its own); Normal (OpenGL) -> Normal Map node (tangent space, UVMap). Blur disc: RGB + alpha.
#   exec(open('/mnt/storage/Code/Tweakbox/tools/fpv/fpv_material.py').read()); fpv_material(preview=True)
# preview=True uses the 1024 px copies in work/preview (the live viewport must not load 2048 maps), False the 2048 originals.
import bpy, os

FPV_TEX = os.path.expanduser('~/Downloads/TarkovMods/FPV/textures')
FPV_PREV = os.path.expanduser('~/Downloads/TarkovMods/FPV/work/preview')

def _img(path, colorspace, packed=False):
    name = os.path.basename(path)
    img = bpy.data.images.get(name)
    if img is None or os.path.abspath(bpy.path.abspath(img.filepath)) != os.path.abspath(path):
        if img is not None: bpy.data.images.remove(img)
        img = bpy.data.images.load(path); img.name = name
    else:
        img.reload()
    img.colorspace_settings.name = colorspace
    if packed: img.alpha_mode = 'CHANNEL_PACKED'
    return img

def fpv_material(preview=True):
    suf = '_1024' if preview else ''
    d = FPV_PREV if preview else FPV_TEX
    base = _img(os.path.join(d, f'FPV_drone_BaseMap{suf}.png'), 'sRGB')
    mask = _img(os.path.join(d, f'FPV_drone_MaskMap{suf}.png'), 'Non-Color', packed=True)
    nrm = _img(os.path.join(d, f'FPV_drone_Normal{suf}.png'), 'Non-Color')
    m = bpy.data.materials['FPV drone']; nt = m.node_tree; nt.nodes.clear(); L = nt.links.new
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (900, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled'); bsdf.location = (550, 0)
    tb = nt.nodes.new('ShaderNodeTexImage'); tb.image = base; tb.location = (-400, 300); tb.label = 'BaseMap'
    tm = nt.nodes.new('ShaderNodeTexImage'); tm.image = mask; tm.location = (-400, 0); tm.label = 'MaskMap (R metal, G AO, A smooth)'
    tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = nrm; tn.location = (-400, -320); tn.label = 'Normal (OpenGL)'
    sep = nt.nodes.new('ShaderNodeSeparateColor'); sep.location = (-80, 40)
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0; inv.location = (150, -60)
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.space = 'TANGENT'; nm.uv_map = 'UVMap'; nm.location = (150, -320)
    L(tb.outputs['Color'], bsdf.inputs['Base Color'])
    L(tm.outputs['Color'], sep.inputs['Color']); L(sep.outputs['Red'], bsdf.inputs['Metallic'])
    L(tm.outputs['Alpha'], inv.inputs[1]); L(inv.outputs[0], bsdf.inputs['Roughness'])
    L(tn.outputs['Color'], nm.inputs['Color']); L(nm.outputs['Normal'], bsdf.inputs['Normal'])
    L(bsdf.outputs['BSDF'], out.inputs['Surface'])
    m.diffuse_color = (0.25, 0.25, 0.24, 1)
    # prop blur disc
    b = bpy.data.materials['FPV prop blur']; nt = b.node_tree; nt.nodes.clear(); L = nt.links.new
    img = _img(os.path.join(FPV_TEX, 'FPV_propblur_BaseMap.png'), 'sRGB')
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (600, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled'); bsdf.location = (300, 0); bsdf.inputs['Roughness'].default_value = 0.6
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img; t.location = (-100, 0)
    L(t.outputs['Color'], bsdf.inputs['Base Color']); L(t.outputs['Alpha'], bsdf.inputs['Alpha']); L(bsdf.outputs['BSDF'], out.inputs['Surface'])
    for attr, val in (('surface_render_method', 'BLENDED'), ('blend_method', 'BLEND')):
        try: setattr(b, attr, val)
        except Exception: pass
    print('FPV materials wired to', d)
