# Run in a BACKGROUND Blender on a copy of FPV.blend (exports through MCP once closed the user's Blender):
#   blender -b --factory-startup <copy.blend> --python fpv_export_unity.py
# Writes the FPV drone's game meshes as Unity mesh data for tools/fpv/build_fpv.py:
#   FPV_body.npz      every part except props / blur discs, in the drone's own Unity space (origin = frame centre,
#                     x right, y up, z forward = the warhead tip): u = (b.x, b.z, b.y) - a mirror, so triangle winding flips
#   FPV_prop_CW.npz   the FL prop (clockwise seen from above), around its own hub
#   FPV_prop_CCW.npz  the FR prop (counter-clockwise), around its own hub
#   points.json       hub positions (Unity drone space) and spin direction per motor
# npz: pos (n,3) f32, nrm (n,3) f32, uv (n,2) f32, tris (m,3) u32. Evaluated meshes (modifiers on), custom normals kept.
import bpy, os, json
import numpy as np
from mathutils import Matrix

OUT = os.path.expanduser('~/Downloads/TarkovMods/FPV/unity_meshes')
SWAP = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))       # Blender (x, y, z) -> Unity (x, z, y)
PROPS = {'FL': 'CW', 'FR': 'CCW', 'BL': 'CCW', 'BR': 'CW'}                     # spin seen from above (model's motor layout)

def collect(objs, M_of):
    dg = bpy.context.evaluated_depsgraph_get()
    pos, nrm, uv, tris = [], [], [], []
    for ob in objs:
        ev = ob.evaluated_get(dg); me = ev.to_mesh()
        M = M_of(ob); R = M.to_3x3().inverted().transposed()
        me.calc_loop_triangles()
        cn = me.corner_normals
        uvl = me.uv_layers.active.data if me.uv_layers.active else None
        key = {}
        for t in me.loop_triangles:
            idx = []
            for li in t.loops:
                vi = me.loops[li].vertex_index
                p = M @ me.vertices[vi].co
                n = (R @ cn[li].vector).normalized()
                u = uvl[li].uv if uvl else (0.0, 0.0)
                k = (vi, round(n.x, 4), round(n.y, 4), round(n.z, 4), round(u[0], 6), round(u[1], 6))
                if k not in key:
                    key[k] = len(pos); pos.append(p[:]); nrm.append(n[:]); uv.append((u[0], u[1]))
                idx.append(key[k])
            tris.append((idx[0], idx[2], idx[1]))                       # mirror: flip winding
        ev.to_mesh_clear()
    return (np.array(pos, np.float32), np.array(nrm, np.float32), np.array(uv, np.float32), np.array(tris, np.uint32))

def save(name, data):
    os.makedirs(OUT, exist_ok=True)
    pos, nrm, uv, tris = data
    np.savez(os.path.join(OUT, name + '.npz'), pos=pos, nrm=nrm, uv=uv, tris=tris)
    print('%-14s %6d verts %6d tris  min %s max %s' % (name, len(pos), len(tris), pos.min(0).round(4), pos.max(0).round(4)))

def export_all():
    coll = bpy.data.collections['FPV drone']
    objs = [o for o in coll.all_objects if o.type == 'MESH']
    body = [o for o in objs if not o.name.startswith(('FPV_prop_', 'FPV_propblur_'))]
    save('FPV_body', collect(body, lambda ob: SWAP @ ob.matrix_world))
    for name, motor in (('FPV_prop_CW', 'FL'), ('FPV_prop_CCW', 'FR')):
        ob = bpy.data.objects['FPV_prop_' + motor]
        hub = Matrix.Translation(ob.matrix_world.translation)
        save(name, collect([ob], lambda o: SWAP @ hub.inverted() @ o.matrix_world))
    hubs = {m: list((SWAP @ bpy.data.objects['FPV_prop_' + m].matrix_world.translation.to_4d()).xyz) for m in PROPS}
    json.dump({'hubs': hubs, 'spin': PROPS}, open(os.path.join(OUT, 'points.json'), 'w'), indent=1)
    print('hubs:', {m: [round(v, 4) for v in p] for m, p in hubs.items()})

export_all()
