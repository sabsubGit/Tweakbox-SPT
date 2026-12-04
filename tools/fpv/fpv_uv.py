# UVs for the FPV drone (FPV.blend): ONE shared 0-1 sheet for every object with the 'FPV drone' material.
# Same method as tools/rk62/rk_uv2.py / tools/ptrd/ptrd_uv.py (whose helpers this reuses): seams only on real creases, tube-like
# islands cut once along their hidden side so they unroll into straight strips, the warhead's end faces as their own islands,
# angle-based unwrap with a planar fallback for islands that stretch / are closed, zero-area slivers folded onto a neighbour,
# islands straightened. Then one texel density for the whole drone, scaled per part (warhead and frame get the most), surfaces
# hidden on the assembled drone (under the battery, inside cradles, between plates...) scaled down to 0.3, and everything packed
# into one sheet. The 4 motors share (stack on) one island set, so do the 4 props (CW props are mirror copies of the CCW one,
# same vertex / face order). The prop blur discs get their own planar 0-1 map (material 'FPV prop blur').
# Run in Blender:  exec(open('/mnt/storage/Code/Tweakbox/tools/fpv/fpv_uv.py').read());  fpv_uv()
# (or fpv_uv_unwrap(names) / fpv_uv_pack() separately if one MCP call would take too long)
import bpy, bmesh, math
from mathutils import Vector
exec(open('/mnt/storage/Code/Tweakbox/tools/rk62/rk_uv2.py').read())          # helpers: _islands _loops _cut_tubes _stretch _openness ...

FPV_COLL = 'FPV drone'
STACKED = {'FPV_motor_FR': 'FPV_motor_FL', 'FPV_motor_BL': 'FPV_motor_FL', 'FPV_motor_BR': 'FPV_motor_FL',
           'FPV_prop_FR': 'FPV_prop_FL', 'FPV_prop_BL': 'FPV_prop_FL', 'FPV_prop_BR': 'FPV_prop_FL'}
AXIAL = {'FPV_warhead'}                                   # long along Y: tip / rear faces get their own islands
HIDE = {'FPV_warhead': (0, 0, 1)}                         # tube seams along the top (under the frame / cradles); default underneath
WEIGHT = {'FPV_warhead': 1.45, 'FPV_frame': 1.25, 'FPV_battery': 1.0, 'FPV_battery_strap': 0.9, 'FPV_motor_FL': 1.15,
          'FPV_prop_FL': 0.9, 'FPV_wires': 0.8, 'FPV_stack': 0.7, 'FPV_standoffs': 0.9, 'FPV_camera': 1.1,
          'FPV_vtx_antenna': 1.0, 'FPV_rx_antennas': 0.8, 'FPV_zipties_tape': 0.95}

def _fpv_objs():
    c = bpy.data.collections[FPV_COLL]
    return [o for o in c.objects if o.type == 'MESH' and o.data.materials and o.data.materials[0].name == 'FPV drone']

def _unique():
    return [o for o in _fpv_objs() if o.name not in STACKED]

def _config(name):                                         # what occludes on the assembled drone (props spin: left out)
    return [o.name for o in _fpv_objs() if not o.name.startswith('FPV_prop')] + ([name] if name.startswith('FPV_prop') else [])

# Seams: an edge is cut when its crease is above SEAM_MIN (degrees, per part) AND its two faces fall on different sides of a
# box projection (dominant normal axis + sign). Per shell the axis with the most face area facing it is the 'cap' axis and wins
# ties, so 45-degree chamfers stay on the plate faces and the side walls come off as straight strips; tubes and smooth lathes
# (creases under SEAM_MIN) stay whole and get one cut along their hidden side.
SEAM_MIN = {'FPV_wires': 70, 'FPV_rx_antennas': 50, 'FPV_prop_FL': 50, 'FPV_vtx_antenna': 30, 'FPV_motor_FL': 22}

def _face_classes(bm):
    parent = list(range(len(bm.faces)))
    def find(a):
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = find(e.link_faces[0].index), find(e.link_faces[1].index)
            if a != b: parent[a] = b
    area = {}
    for f in bm.faces:
        r = find(f.index); A = area.setdefault(r, [0.0, 0.0, 0.0]); n = f.normal
        for i in range(3):
            if abs(n[i]) > 0.9: A[i] += f.calc_area()
    cap = {r: max(range(3), key=lambda i: A[i]) for r, A in area.items()}
    out = {}
    for f in bm.faces:
        c = cap[find(f.index)]; n = f.normal
        i = max(range(3), key=lambda k: abs(n[k]) * (1.08 if k == c else 1.0))
        out[f.index] = (i, n[i] > 0)
    return out

def _unwrap_one(ob):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.view_layer.objects: o.select_set(False)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    if not ob.data.uv_layers: ob.data.uv_layers.new(name='UVMap')
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data); bm.faces.ensure_lookup_table(); bm.edges.ensure_lookup_table()
    axial = ob.name in AXIAL
    cls = _face_classes(bm); smin = math.radians(SEAM_MIN.get(ob.name, 20))
    for e in bm.edges:
        if len(e.link_faces) != 2: e.seam = False; continue
        f0, f1 = e.link_faces
        e.seam = (e.calc_face_angle(0) > smin and cls[f0.index] != cls[f1.index]) or \
                 (axial and (abs(f0.normal.y) > 0.8) != (abs(f1.normal.y) > 0.8))
    hide = HIDE.get(ob.name, (0, 0, -1))
    closed = []
    for faces in _islands(bm):
        if not _loops(faces): closed.append(faces); continue
        if _cut_tubes(bm, faces, hide) == 'frame': closed.append(faces)
    bmesh.update_edit_mesh(ob.data)
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.unwrap(method='ANGLE_BASED', fill_holes=True, correct_aspect=True, margin=0.001)
    bm = bmesh.from_edit_mesh(ob.data); bm.faces.ensure_lookup_table(); uvl = bm.loops.layers.uv.active
    fallback = set(f.index for faces in closed for f in faces)
    isl = _islands(bm); dens = []
    for faces in isl:
        a3 = sum(f.calc_area() for f in faces); a2 = sum(_uva(f, uvl) for f in faces)
        dens.append((a2 / a3 if a3 > 1e-12 else 1.0, a3))
    tot = sum(a for _, a in dens); acc = 0; med = 1.0
    for d, a in sorted(dens):
        acc += a
        if acc >= tot / 2: med = d; break
    for faces, (d, a) in zip(isl, dens):
        s, fl = _stretch(bm, faces, uvl)
        if s > 0.08 or fl > 0 or d < 0.3 * med or d > 3.0 * med: fallback |= {f.index for f in faces}
    if fallback:
        for f in bm.faces: f.select = f.index in fallback
        bmesh.update_edit_mesh(ob.data)
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.002, area_weight=0.0, scale_to_bounds=False)
    bm = bmesh.from_edit_mesh(ob.data); bm.faces.ensure_lookup_table(); uvl = bm.loops.layers.uv.active
    degen = {f for f in bm.faces if f.calc_area() < 1e-10}
    for f in degen:
        nb = next((g for e in f.edges for g in e.link_faces if g not in degen), None) or \
             next((g for v in f.verts for g in v.link_faces if g not in degen), None)
        if nb is None:
            for l in f.loops: l[uvl].uv = f.loops[0][uvl].uv.copy()
            continue
        ref = {l.vert: l[uvl].uv for l in nb.loops}
        for l in f.loops:
            src = ref.get(l.vert) or min(nb.loops, key=lambda k: (k.vert.co - l.vert.co).length)[uvl].uv
            l[uvl].uv = src.copy()
    bmesh.update_edit_mesh(ob.data)
    bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT')
    try: bpy.ops.uv.align_rotation(method='AUTO')
    except Exception as ex: print('align skipped', ex)
    bpy.ops.object.mode_set(mode='OBJECT')
    return len(fallback) / max(len(ob.data.polygons), 1)

def _saved():
    vl = bpy.context.view_layer
    return {'active': vl.objects.active, 'sel': [o for o in vl.objects if o.select_get()],
            'mode': bpy.context.object.mode if bpy.context.object else 'OBJECT'}

def _restore(saved):
    vl = bpy.context.view_layer
    if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    for o in vl.objects: o.select_set(o in saved['sel'])
    vl.objects.active = saved['active']

def fpv_uv_unwrap(names=None):
    saved = _saved()
    if saved['mode'] != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    out = {}
    try:
        for ob in _unique():
            if names is not None and ob.name not in names: continue
            out[ob.name] = _unwrap_one(ob)
            print(f'{ob.name:20} unwrapped, planar fallback {out[ob.name] * 100:4.0f}%')
    finally:
        _restore(saved)
    return out

def _copy_uvs(src, dst):
    """Stacked copies: same faces, same vertex sets (the CW props have mirrored windings), so map by (face, vertex)."""
    if not dst.data.uv_layers: dst.data.uv_layers.new(name='UVMap')
    su, du = src.data.uv_layers.active.data, dst.data.uv_layers.active.data
    assert len(src.data.polygons) == len(dst.data.polygons), (src.name, dst.name)
    for ps, pd in zip(src.data.polygons, dst.data.polygons):
        m = {src.data.loops[li].vertex_index: su[li].uv.copy() for li in ps.loop_indices}
        for li in pd.loop_indices: du[li].uv = m[dst.data.loops[li].vertex_index]

def _blur_uvs():
    for o in bpy.data.collections[FPV_COLL].objects:
        if not o.name.startswith('FPV_propblur_'): continue
        if not o.data.uv_layers: o.data.uv_layers.new(name='UVMap')
        uv = o.data.uv_layers.active.data; R = max(max(abs(v.co.x), abs(v.co.y)) for v in o.data.vertices)
        for p in o.data.polygons:
            for li in p.loop_indices:
                co = o.data.vertices[o.data.loops[li].vertex_index].co
                uv[li].uv = (0.5 + co.x / (2 * R), 0.5 + co.y / (2 * R))

def fpv_uv_pack(hidden_scale=0.3, margin=0.0035):
    _bvh.clear()
    vl = bpy.context.view_layer; saved = _saved()
    if saved['mode'] != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    objs = _unique(); report = []
    try:
        for o in vl.objects: o.select_set(False)
        for o in objs: o.select_set(True)
        vl.objects.active = objs[0]
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT')
        bpy.ops.uv.average_islands_scale()                    # one density across the drone ...
        ops = {}
        for o in objs:
            bm = bmesh.from_edit_mesh(o.data); bm.faces.ensure_lookup_table(); uvl = bm.loops.layers.uv.active
            op = _openness(o, bm); ops[o.name] = op; w = WEIGHT.get(o.name, 1.0)
            for faces in _uv_groups(bm, uvl):                 # ... scaled per part, hidden surfaces smaller
                A = sum(f.calc_area() for f in faces) or 1e-12
                k = w * (hidden_scale + (1 - hidden_scale) * min(1.0, sum(op[f.index] * f.calc_area() for f in faces) / A / 0.35))
                if abs(k - 1) < 1e-3: continue
                us = [l[uvl] for f in faces for l in f.loops]
                cx = sum(u.uv.x for u in us) / len(us); cy = sum(u.uv.y for u in us) / len(us)
                for u in us: u.uv.x = cx + (u.uv.x - cx) * k; u.uv.y = cy + (u.uv.y - cy) * k
            bmesh.update_edit_mesh(o.data)
        try: bpy.ops.uv.pack_islands(rotate=True, rotate_method='AXIS_ALIGNED', margin_method='FRACTION', margin=margin, shape_method='CONCAVE')
        except TypeError: bpy.ops.uv.pack_islands(rotate=True, margin=margin)
        bpy.ops.object.mode_set(mode='OBJECT')
        for d, s in STACKED.items(): _copy_uvs(bpy.data.objects[s], bpy.data.objects[d])
        _blur_uvs()
        cov_all = 0.0
        for o in objs:
            bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); uvl = bm.loops.layers.uv.active
            area = sum(f.calc_area() for f in bm.faces); cov = sum(_uva(f, uvl) for f in bm.faces); cov_all += cov
            st = sum(_stretch(bm, g, uvl)[0] * sum(f.calc_area() for f in g) for g in _uv_groups(bm, uvl)) / max(area, 1e-12)
            vis_a = sum(f.calc_area() for f in bm.faces if ops[o.name].get(f.index, 1) > 0.35)
            vis_uv = sum(_uva(f, uvl) for f in bm.faces if ops[o.name].get(f.index, 1) > 0.35)
            report.append((o.name, len(_uv_groups(bm, uvl)), cov, st, 2048 * math.sqrt(vis_uv / max(vis_a * 1e6, 1e-12))))
            bm.free()
    finally:
        _restore(saved)
    for n, isl, cov, st, px in report:
        print(f'{n:20} islands {isl:4d}  uv {cov*100:4.1f}%  stretched {st*100:4.1f}%  visible px/mm at 2048: {px:4.1f}')
    print(f'sheet used {cov_all*100:.0f}%')
    return report

def fpv_uv():
    fpv_uv_unwrap(); return fpv_uv_pack()
