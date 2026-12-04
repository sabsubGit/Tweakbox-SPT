# Run inside Blender (FPV.blend):  exec(open('/mnt/storage/Code/Tweakbox/tools/fpv/fpv_model.py').read())
# Improvised 7" FPV kamikaze quad with an RPG-7 type HEAT warhead (PG-7V / PG-7VL style: piezo fuze tip, ogive cone, 85 mm
# body, boat-tail rear with the motor thread - no rocket motor, no fins) zip-tied and taped under the frame, pointing forward.
# Real size, metres. +Y = flight direction (warhead tip), +Z up, +X right. Origin = frame centre (centre of the motor X,
# between the plates). Everything lands in the collection 'FPV drone'. One shared material 'FPV drone' (one 2048 UV sheet,
# fpv_uv.py); the prop blur discs use 'FPV prop blur'. Every face carries a float attribute 'zone' (material zone id,
# fpv_zones.py) that the texture baker (fpv_bake_maps.py / fpv_textures.py) reads.
#
# Props: FL + BR spin clockwise seen from above, FR + BL counter-clockwise (Betaflight default "props in"). Each prop and blur
# disc has its origin on its motor axis at the hub centre; the 4 motors are identical meshes (stacked UVs), the CW props are
# mirror copies of the CCW one (same vertex/face order).
#
# Set FPV_ONLY = {'FPV_battery', ...} before exec to rebuild just those objects (they then need fpv_uv.py again).
import bpy, bmesh, math
from mathutils import Vector, Matrix
exec(open('/mnt/storage/Code/Tweakbox/tools/rk62/rk_lib.py').read())
exec(open('/mnt/storage/Code/Tweakbox/tools/fpv/fpv_zones.py').read())

COLL, MAT, MAT_BLUR = 'FPV drone', 'FPV drone', 'FPV prop blur'
ONLY = globals().pop('FPV_ONLY', None)
def want(name): return ONLY is None or name in ONLY
def mm(v): return v / 1000.0

# ------------------------------------------------------------------------------------------------------------- layout
SQ2 = math.sqrt(2.0)
MR = 0.155                                   # motor axis radius from the centre: 310 mm motor-to-motor diagonal
MXY = MR / SQ2
MOTORS = {'FL': (-MXY, MXY, 'CW'), 'FR': (MXY, MXY, 'CCW'), 'BL': (-MXY, -MXY, 'CCW'), 'BR': (MXY, -MXY, 'CW')}
BP_Z0, BP_Z1 = -0.0150, -0.0125              # bottom plate, 2.5 mm
ARM_Z0, ARM_Z1 = BP_Z1, -0.0075              # X arm plate, 5 mm, on the bottom plate
TP_Z0, TP_Z1 = 0.0220, 0.0240                # top plate, 2 mm (29.5 mm standoffs)
MZ0 = ARM_Z1                                 # motor base on the arm
HUB_Z0 = MZ0 + 0.0231                        # prop hub sits on the bell's bearing boss
PROP_ZC = HUB_Z0 + 0.0034                    # prop / blur disc origin height (hub centre)
PROP_R = 0.089                               # 7 inch props
BAT = (-0.0225, 0.0225, -0.077, 0.073, 0.0255, 0.0705)     # 6S LiPo 150 x 45 x 45, on a 1.5 mm rubber pad
STRAP_Y = (-0.037, 0.033)
WH_TIP, WH_Z = 0.240, -0.0595                # warhead tip y, axis height (2 mm of cradle between it and the bottom plate)
STANDOFFS = [(sx * 0.018, y) for y in (0.058, 0.032, -0.032, -0.058) for sx in (1, -1)]      # 8 hex M3 standoffs
CRADLES = (0.040, -0.012)                    # y of the two printed warhead cradles
CR_X, CR_Z = 0.0458, -0.0575                 # cradle cheeks: 3 mm walls hugging the warhead down to just above its equator
CAM_P, CAM_TILT = Vector((0.0, 0.060, 0.0045)), 25.0
VTX_O = Vector((-0.009, -0.068, 0.0)); VTX_D = Vector((0.0, -math.cos(math.radians(30)), math.sin(math.radians(30))))

# --------------------------------------------------------------------------------------------------------- helpers
def tag(ob, zone):
    zid = ZONES[zone] if isinstance(zone, str) else zone
    a = ob.data.attributes.get('zone') or ob.data.attributes.new('zone', 'FLOAT', 'FACE')
    a.data.foreach_set('value', [float(zid)] * len(ob.data.polygons))
    return ob

def retag(ob, fn):
    """fn(face centre, face normal, current zone id) -> zone name or None (keep)."""
    me = ob.data; a = me.attributes['zone']
    vals = [0.0] * len(me.polygons); a.data.foreach_get('value', vals)
    for p in me.polygons:
        z = fn(Vector(p.center), Vector(p.normal), int(round(vals[p.index])))
        if z is not None: vals[p.index] = float(ZONES[z])
    a.data.foreach_set('value', vals)
    return ob

def prism_z(pts, z0, z1):
    """Polygon given as (x, y) points, extruded along Z."""
    n = len(pts)
    v = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    f = [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return _obj('prism', v, f)

def axis_M(origin, direction):
    return Matrix.Translation(Vector(origin)) @ Vector((0, 1, 0)).rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()

def lathe_pole(prof, seg=24, M=None):
    """Solid of revolution round local +Y: (h, r) profile whose first and last points lie ON the axis (poles, so both ends
    close with triangle fans - no n-gon caps). M places it (axis_M)."""
    rings = prof[1:-1]
    v = [(0.0, prof[0][0], 0.0)]
    for h, r in rings:
        v += [(r * math.cos(2 * math.pi * i / seg), h, r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
    v.append((0.0, prof[-1][0], 0.0))
    top, n = len(v) - 1, len(rings)
    f = [(0, 1 + (i + 1) % seg, 1 + i) for i in range(seg)]
    f += [(1 + j * seg + i, 1 + j * seg + (i + 1) % seg, 1 + (j + 1) * seg + (i + 1) % seg, 1 + (j + 1) * seg + i)
          for j in range(n - 1) for i in range(seg)]
    f += [(1 + (n - 1) * seg + i, 1 + (n - 1) * seg + (i + 1) % seg, top) for i in range(seg)]
    ob = _obj('lathe', v, f)
    return xform(ob, M) if M is not None else ob

def lathe_ring(prof, seg=24, M=None):
    """Ring (torus topology) round local +Y from a CLOSED (h, r) cross-section loop."""
    n = len(prof); v, f = [], []
    for h, r in prof:
        v += [(r * math.cos(2 * math.pi * i / seg), h, r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
    for j in range(n):
        k = (j + 1) % n
        f += [(j * seg + i, j * seg + (i + 1) % seg, k * seg + (i + 1) % seg, k * seg + i) for i in range(seg)]
    ob = _obj('ring', v, f)
    return xform(ob, M) if M is not None else ob

ZUP = Matrix.Rotation(math.radians(90), 4, 'X')            # local +Y -> world +Z
def at_z(x, y, z=0.0): return Matrix.Translation((x, y, z)) @ ZUP

def tube3d(pts, r, seg=8):
    """Round rod along a 3D polyline, parallel-transported ring frames (no twist), flat end caps."""
    P = [Vector(p) for p in pts]; v, f = [], []
    T = [(P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized() for i in range(len(P))]
    ref = Vector((1, 0, 0)) if abs(T[0].dot(Vector((1, 0, 0)))) < 0.9 else Vector((0, 0, 1))
    n1 = (ref - T[0] * ref.dot(T[0])).normalized()
    for i, c in enumerate(P):
        if i: n1 = (n1 - T[i] * n1.dot(T[i])).normalized()
        n2 = T[i].cross(n1)
        v += [tuple(c + (n1 * math.cos(2 * math.pi * k / seg) + n2 * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)]
    for i in range(len(P) - 1):
        f += [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for k in range(seg)]
    f.append(tuple(range(seg))[::-1]); f.append(tuple(range((len(P) - 1) * seg, len(P) * seg)))
    return _obj('tube3d', v, f)

def smooth_path(pts, rounds=2, closed=False):
    """Chaikin corner cutting (keeps the end points of an open path)."""
    p = [Vector(q) for q in pts]
    for _ in range(rounds):
        q = [] if closed else [p[0]]
        pairs = list(zip(p, p[1:] + p[:1])) if closed else list(zip(p, p[1:]))
        for a, b in pairs: q += [a.lerp(b, 0.25), a.lerp(b, 0.75)]
        if not closed: q.append(p[-1])
        p = q
    return p

def resample(pts, n, closed=True):
    P = [Vector(p) for p in pts] + ([Vector(pts[0])] if closed else [])
    L = [0.0]
    for a, b in zip(P, P[1:]): L.append(L[-1] + (b - a).length)
    out, j = [], 0
    for k in range(n if closed else n + 1):
        s = L[-1] * k / n
        while j < len(P) - 2 and L[j + 1] < s: j += 1
        u = (s - L[j]) / max(L[j + 1] - L[j], 1e-12)
        out.append(P[j].lerp(P[j + 1], u))
    return out

def band(P, nvec, w, t, closed=True):
    """Flat band (strap, zip tie, tape) along the centre line P: width w across nvec, thickness t in the path plane."""
    P = [Vector(p) for p in P]; n = Vector(nvec).normalized(); m = len(P); v, f = [], []
    for i in range(m):
        T = (P[(i + 1) % m] - P[i - 1]) if closed else (P[min(i + 1, m - 1)] - P[max(i - 1, 0)])
        o = T.normalized().cross(n).normalized()
        for a, b in ((-t / 2, -w / 2), (t / 2, -w / 2), (t / 2, w / 2), (-t / 2, w / 2)):
            v.append(tuple(P[i] + o * a + n * b))
    for i in (range(m) if closed else range(m - 1)):
        j = (i + 1) % m
        f += [(i * 4 + k, i * 4 + (k + 1) % 4, j * 4 + (k + 1) % 4, j * 4 + k) for k in range(4)]
    if not closed: f += [(3, 2, 1, 0), tuple(range((m - 1) * 4, m * 4))]
    return _obj('band', v, f)

def hull2d(pts):
    pts = sorted(set((round(x, 7), round(y, 7)) for x, y in pts))
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0: hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]

def fillet2d(pts, corners, n=4):
    """Closed 2D polygon; corners = {index: radius or (radius, steps)} get a quadratic (tangent-continuous) rounding, the
    rest stay sharp."""
    out = []; m = len(pts); n0 = n
    for i, p in enumerate(pts):
        rr = corners.get(i, 0.0); n = n0
        if isinstance(rr, tuple): rr, n = rr
        if not rr: out.append(tuple(p)); continue
        p = Vector(p); a = Vector(pts[i - 1]); b = Vector(pts[(i + 1) % m])
        rr = min(rr, (a - p).length * 0.45, (b - p).length * 0.45)
        q0 = p + (a - p).normalized() * rr; q1 = p + (b - p).normalized() * rr
        out += [tuple((1 - t) ** 2 * q0 + 2 * t * (1 - t) * p + t * t * q1) for t in [k / n for k in range(n + 1)]]
    return out

def rbox(x0, x1, y0, y1, z0, z1, r, seg=2):
    return bevel(box(x0, x1, y0, y1, z0, z1), r, seg, 30)

def button(r, origin, direction, h, seg=8):
    """Low button / pan screw head sitting on a surface at origin, bulging along direction."""
    return lathe_pole([(-0.0003, 0), (-0.0003, r), (h * 0.55, r * 0.93), (h, r * 0.5), (h, 0)], seg, axis_M(origin, direction))

def tri_ngons(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng, quad_method='BEAUTY', ngon_method='BEAUTY')
    bm.to_mesh(ob.data); bm.free()
    return ob

def material(name, rgb):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
        try: m.use_nodes = True
        except Exception: pass
        bsdf = next((nd for nd in m.node_tree.nodes if nd.type == 'BSDF_PRINCIPLED'), None) if m.node_tree else None
        if bsdf: bsdf.inputs['Base Color'].default_value = (*rgb, 1)
        m.diffuse_color = (*rgb, 1)
    return m

coll = bpy.data.collections.get(COLL) or bpy.data.collections.new(COLL)
if coll.name not in [c.name for c in bpy.context.scene.collection.children]:
    bpy.context.scene.collection.children.link(coll)
MAIN = material(MAT, (0.25, 0.25, 0.24))
BLUR = material(MAT_BLUR, (0.05, 0.05, 0.05))
VIEW = {'FPV_frame': (0.10, 0.10, 0.11), 'FPV_standoffs': (0.35, 0.35, 0.37), 'FPV_stack': (0.08, 0.20, 0.12), 'FPV_camera': (0.30, 0.12, 0.08),
        'FPV_vtx_antenna': (0.12, 0.12, 0.12), 'FPV_rx_antennas': (0.12, 0.12, 0.12), 'FPV_battery': (0.10, 0.14, 0.22),
        'FPV_battery_strap': (0.05, 0.05, 0.05), 'FPV_wires': (0.55, 0.08, 0.06), 'FPV_zipties_tape': (0.06, 0.10, 0.35),
        'FPV_warhead': (0.27, 0.29, 0.17)}

def fin(ob, name, zone=None, weighted=True, blur=False, loc=None):
    """Tag, triangulate n-gons, smooth + weighted normals (rk_lib.finish), shared material, colour for the solid view."""
    if zone is not None: tag(ob, zone)
    if not ob.data.attributes.get('zone'): tag(ob, 0)
    tri_ngons(ob)
    finish(ob, name, COLL, (0.5, 0.5, 0.5), sharp=35, dissolve=False, weighted=weighted)
    old = ob.data.materials[0] if ob.data.materials else None
    ob.data.materials.clear(); ob.data.materials.append(BLUR if blur else MAIN)
    if old is not None and old.users == 0: bpy.data.materials.remove(old)
    c = VIEW.get(name) or ((0.32, 0.33, 0.35) if 'motor' in name else (0.04, 0.04, 0.04) if 'prop_' in name else (0.6, 0.6, 0.65))
    ob.color = (*c, 1.0)
    if loc is not None: ob.location = loc
    return ob

def drop(ob):
    d = ob.data; bpy.data.objects.remove(ob); bpy.data.meshes.remove(d)

# ============================================================================================================== FRAME
def arm_outline(ang):
    """Arm in its own (r along the arm, w across) frame: tapers from 25 mm at the root to 17 mm, round 33 mm motor pad."""
    d = Vector((math.cos(ang), math.sin(ang))); p = Vector((-d.y, d.x))
    R, wj = 0.0165, 0.0087
    left = [(-0.006, 0.0125), (0.030, 0.0116), (0.070, 0.0103), (0.110, 0.0092)]
    tj = math.pi - math.asin(wj / R); jr = MR + R * math.cos(tj)
    pts = left + [(jr, wj)] + [(MR + R * math.cos(tj - 2 * tj * k / 12), R * math.sin(tj - 2 * tj * k / 12)) for k in range(1, 12)]
    pts += [(jr, -wj)] + [(r, -w) for r, w in reversed(left)]
    pts = fillet2d(pts, {4: 0.006, 16: 0.006}, n=2)               # soft inside corners where the arm meets the pad
    return [tuple(d * r + p * w) for r, w in pts]

def build_frame():
    plate = prism_z([(x, y) for x, y in rrect(-0.0235, 0.0235, -0.079, 0.081, 0.008, n=3)], BP_Z0, BP_Z1)
    arms = [prism_z(arm_outline(math.radians(a)), ARM_Z0, ARM_Z1) for a in (45, 135, 225, 315)]
    body = bevel(union(plate, *arms), 0.0007, 1, 30)
    top = prism_z([(x, y) for x, y in rrect(-0.021, 0.021, -0.066, 0.066, 0.006, n=3)], TP_Z0, TP_Z1)
    top = bevel(top, 0.0006, 1, 30)
    for sy in STRAP_Y:                                                       # strap slots
        for sx in (1, -1):
            top = diff(top, box(sx * 0.0165 - 0.00125, sx * 0.0165 + 0.00125, sy - 0.0105, sy + 0.0105, TP_Z0 - 0.001, TP_Z1 + 0.001))
    frame = tag(join(body, top), 'carbon')
    # printed cradles under the bottom plate that the warhead is zip-tied / taped into
    for yc in CRADLES:
        prof = [(-0.022, BP_Z0), (0.022, BP_Z0), (CR_X, -0.036), (CR_X, CR_Z), (-CR_X, CR_Z), (-CR_X, -0.036)]
        cr = prism_y(fillet2d(prof, {0: 0.002, 1: 0.002, 2: 0.010, 3: 0.0015, 4: 0.0015, 5: 0.010}, n=2), yc - 0.007, yc + 0.007)
        cr = diff(cr, cyl_y(0.0428, yc - 0.01, yc + 0.01, x=0.0, z=WH_Z, seg=32))
        frame = join(frame, tag(bevel(cr, 0.0007, 1, 30), 'pla'))
    return fin(frame, 'FPV_frame')

# =========================================================================================================== STANDOFFS
def build_standoffs():
    parts = []
    for x, y in STANDOFFS:
        so = lathe_pole([(BP_Z1, 0), (BP_Z1, 0.0028), (TP_Z0, 0.0028), (TP_Z0, 0)], 6, at_z(x, y))
        parts.append(tag(so, 'alu'))
        parts.append(tag(button(0.0029, (x, y, BP_Z0), (0, 0, -1), 0.0017), 'black_steel'))         # button heads under the plate
    return fin(join(*parts), 'FPV_standoffs')

# =============================================================================================================== MOTORS
BELL_TOP = 0.0225
def motor_mesh():
    """2807 outrunner at the origin, base on z = 0: black base, copper stator, 35 mm bell with 5 windows in the top, 5 mm shaft."""
    base = tag(lathe_pole([(0.0, 0), (0.0, 0.0158), (0.0032, 0.0163), (0.0046, 0.0150), (0.0046, 0)], 20, ZUP), 'alu_base')
    bell = lathe_pole([(0.0055, 0), (0.0055, 0.0166), (0.0064, 0.0175), (0.0208, 0.0175), (0.0220, 0.0168), (BELL_TOP, 0.0154),
                       (BELL_TOP, 0.0063), (0.0231, 0.0056), (0.0231, 0)], 20, ZUP)
    tag(bell, 'alu')
    for k in range(5):                                                       # windows: annular sectors, rounded corners
        a0, a1 = math.radians(72 * k + 9), math.radians(72 * k + 63)
        out = [(0.0146 * math.cos(a0 + (a1 - a0) * i / 4), 0.0146 * math.sin(a0 + (a1 - a0) * i / 4)) for i in range(5)]
        b0, b1 = a0 + 0.12, a1 - 0.12
        inn = [(0.0078 * math.cos(b1), 0.0078 * math.sin(b1)), (0.0078 * math.cos(b0), 0.0078 * math.sin(b0))]
        pts = fillet2d(out + inn, {0: 0.0016, 4: 0.0016}, n=2)
        bell = diff(bell, tag(prism_z(pts, 0.0203, 0.026), 'copper'))
    # window walls in the 1.6 mm top skin stay aluminium, the floors / deeper walls read as the windings under it
    retag(bell, lambda c, n, z: 'alu' if (z == ZONES['copper'] and c.z > 0.0209 and abs(n.z) < 0.5) else None)
    shaft = tag(lathe_pole([(0.022, 0), (0.022, 0.0025), (0.0336, 0.0025), (0.0336, 0)], 6, ZUP), 'steel')
    # (no stator mesh: the bell is solid; the faces facing the 0.9 mm base/bell gap read as the windings)
    retag(base, lambda c, n, z: 'copper' if n.z > 0.9 and c.z > 0.0045 else None)
    retag(bell, lambda c, n, z: 'copper' if n.z < -0.9 and c.z < 0.0056 else None)
    return tri_ngons(join(base, bell, shaft))

def clone(src, name, M=None, loc=None):
    """Exact copy of a finished part (same vertex / face order, so stacked UVs can be copied over), moved by M."""
    c = bpy.data.collections[COLL]
    for o in list(c.objects):
        if o.name.split('.')[0] == name and o != src: drop(o)
    me = src.data.copy(); me.name = name
    if M is not None: me.transform(M)
    ob = bpy.data.objects.new(name, me); c.objects.link(ob); ob.name = name
    ob.color = src.color
    if loc is not None: ob.location = loc
    return ob

def build_motors():
    keys = [k for k in MOTORS if want('FPV_motor_' + k)]
    if not keys: return
    fl = bpy.data.objects.get('FPV_motor_FL')
    if 'FL' in keys or fl is None:
        src = motor_mesh(); src.data.transform(Matrix.Translation((MOTORS['FL'][0], MOTORS['FL'][1], MZ0)))
        fl = fin(src, 'FPV_motor_FL')
    for k in keys:
        if k != 'FL':
            clone(fl, 'FPV_motor_' + k, Matrix.Translation((MOTORS[k][0] - MOTORS['FL'][0], MOTORS[k][1] - MOTORS['FL'][1], 0)))

# ================================================================================================================ PROPS
# 7x4x3 three-blade: (radius, chord, thickness, pitch angle deg); pitch follows a 4" helix, chord peaks at 1/3 span
BLADE = [(0.0050, 0.0095, 0.0038, 32), (0.0120, 0.0150, 0.0034, 33), (0.0240, 0.0187, 0.0026, 28), (0.0410, 0.0184, 0.0018, 21),
         (0.0590, 0.0158, 0.0013, 15.5), (0.0750, 0.0118, 0.0009, 12), (0.0862, 0.0062, 0.0007, 10.5)]
FOIL_U = [(0.50, 0.00), (0.26, 0.62), (-0.18, 0.50), (-0.50, 0.00), (-0.18, -0.16), (0.26, -0.34)]       # flat-bottom section

def blade(phi):
    """One CCW blade (moves toward +phi seen from above; leading edge high = thrust up) along angle phi, root in the hub."""
    er = Vector((math.cos(phi), math.sin(phi), 0)); et = Vector((-math.sin(phi), math.cos(phi), 0)); ez = Vector((0, 0, 1))
    v, f = [], []
    for r, c, t, b in BLADE:
        b = math.radians(b); ch = et * math.cos(b) + ez * math.sin(b); nr = -et * math.sin(b) + ez * math.cos(b)
        sweep = -0.007 * (r / PROP_R) ** 2.2                             # tips swept back
        for u, h in FOIL_U:
            v.append(tuple(er * r + ch * (u * c + sweep) + nr * (h * t)))
    n = len(FOIL_U); ns = len(BLADE)
    for j in range(ns - 1):
        f += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
    tip = len(v); v.append(tuple(er * PROP_R + (et * math.cos(math.radians(10)) + ez * math.sin(math.radians(10))) * (-0.007 + 0.0005)))
    f += [((ns - 1) * n + i, (ns - 1) * n + (i + 1) % n, tip) for i in range(n)]
    f.append(tuple(range(n))[::-1])                                      # root cap (inside the hub)
    return _obj('blade', v, f)

def prop_mesh(mirror=False):
    hub = tag(lathe_pole([(-0.0034, 0), (-0.0034, 0.0069), (-0.0029, 0.0075), (0.0029, 0.0075), (0.0034, 0.0069), (0.0034, 0)], 12, ZUP), 'prop')
    blades = [tag(blade(math.radians(90 + 120 * k)), 'prop') for k in range(3)]
    nut = tag(lathe_pole([(0.0034, 0), (0.0034, 0.0046), (0.0072, 0.0046), (0.0072, 0)], 6, ZUP), 'steel')                 # nylock nut
    cap = tag(lathe_pole([(0.0070, 0), (0.0070, 0.0037), (0.0086, 0.0029), (0.0093, 0)], 8, ZUP), 'steel')
    ob = tri_ngons(join(hub, *blades, nut, cap))
    if mirror:                                                           # CW prop: mirror image, same vertex / face order
        for vt in ob.data.vertices: vt.co.x = -vt.co.x
        ob.data.flip_normals()
    return ob

def build_props():
    # FL (CW) and FR (CCW) are built, BR / BL are exact clones of them
    for key in ('FL', 'FR', 'BR', 'BL'):
        mx, my, rot = MOTORS[key]; name = 'FPV_prop_' + key
        if not want(name): continue
        if key in ('FL', 'FR'):
            fin(prop_mesh(mirror=(rot == 'CW')), name, weighted=False, loc=(mx, my, PROP_ZC))
        else:
            twin = bpy.data.objects.get('FPV_prop_' + ('FL' if rot == 'CW' else 'FR'))
            if twin is None: twin = fin(prop_mesh(mirror=(rot == 'CW')), 'FPV_prop_' + ('FL' if rot == 'CW' else 'FR'), weighted=False)
            clone(twin, name, loc=(mx, my, PROP_ZC))
    for key, (mx, my, rot) in MOTORS.items():
        name = 'FPV_propblur_' + key
        if want(name):
            disc = lathe_pole([(-0.0002, 0), (-0.0002, PROP_R), (0.0002, PROP_R), (0.0002, 0)], 24, ZUP)
            fin(disc, name, zone=0, blur=True, weighted=False, loc=(mx, my, PROP_ZC))

# ================================================================================================================ STACK
def board(cx, cy, w, h, z0, z1, r=0.003):
    return prism_z([(x, y) for x, y in rrect(cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2, r, n=2)], z0, z1)

def build_stack():
    P = []
    ESC_Z = (-0.0045, -0.0029); FC_Z = (0.0045, 0.0061)
    P.append(tag(board(0, 0, 0.036, 0.036, *ESC_Z), 'pcb'))
    for sx, sy, w, h in ((0, 0.0105, 0.020, 0.005), (0, -0.0105, 0.020, 0.005), (0.0105, 0, 0.005, 0.020), (-0.0105, 0, 0.005, 0.020)):
        P.append(tag(box(sx - w / 2, sx + w / 2, sy - h / 2, sy + h / 2, ESC_Z[1], ESC_Z[1] + 0.0011), 'chip'))      # MOSFET rows
    for sx in (1, -1):
        for sy in (1, -1):                                                   # motor pads on the side edges
            P.append(tag(box(sx * 0.0165 - 0.0013, sx * 0.0165 + 0.0013, sy * 0.008 - 0.0030, sy * 0.008 + 0.0030, ESC_Z[1], ESC_Z[1] + 0.0002), 'gold'))
    for x in (0.0034, 0.0106):
        P.append(tag(box(x - 0.0022, x + 0.0022, -0.0178, -0.0128, ESC_Z[1], ESC_Z[1] + 0.0002), 'gold'))     # battery pads
    P.append(tag(board(0, 0, 0.036, 0.036, *FC_Z), 'pcb'))
    P.append(tag(rbox(-0.0036, 0.0036, -0.0036, 0.0036, FC_Z[1], FC_Z[1] + 0.0011, 0.0003, 1), 'chip'))         # MCU
    P.append(tag(box(0.0065, 0.0095, 0.0065, 0.0095, FC_Z[1], FC_Z[1] + 0.0009), 'chip'))                       # gyro
    P.append(tag(box(-0.0105, -0.0060, 0.0080, 0.0110, FC_Z[1], FC_Z[1] + 0.0008), 'chip'))
    P.append(tag(rbox(-0.0186, -0.0120, -0.0046, 0.0046, FC_Z[1], FC_Z[1] + 0.0033, 0.0008, 1), 'shield'))     # USB-C port
    for x0, y0, w, h in ((-0.006, 0.0135, 0.012, 0.0035), (0.004, -0.0165, 0.010, 0.0035), (0.0115, 0.002, 0.0035, 0.009)):
        P.append(tag(box(x0, x0 + w, y0, y0 + h, FC_Z[1], FC_Z[1] + 0.0028), 'white'))                         # JST sockets
    for sx in (1, -1):
        for sy in (1, -1):
            x, y = sx * 0.01525, sy * 0.01525
            P.append(tag(cyl_z(0.0024, ARM_Z1, FC_Z[0], x=x, y=y, seg=6), 'nylon'))                             # spacers
            P.append(tag(cyl_z(0.0029, FC_Z[1], FC_Z[1] + 0.0022, x=x, y=y, seg=6), 'nylon'))                   # nylon nuts
    cap = lathe_pole([(-0.0395, 0), (-0.0395, 0.0041), (-0.0390, 0.0045), (-0.0215, 0.0045), (-0.021, 0.0040), (-0.021, 0)], 10,
                     Matrix.Translation((-0.009, 0, -0.0020)))
    P.append(retag(tag(cap, 'heatshrink'), lambda c, n, z: 'alu' if n.y < -0.7 else None))                       # low-ESR capacitor
    P.append(tag(board(0, -0.048, 0.020, 0.024, -0.0115, -0.0103, 0.0015), 'pcb'))                                # VTX
    P.append(tag(rbox(-0.008, 0.008, -0.057, -0.039, -0.0103, -0.0076, 0.0004, 1), 'shield'))
    P.append(tag(rbox(-0.006, 0.006, -0.059, -0.043, -0.0076, -0.0046, 0.0012, 2), 'heatshrink'))                # receiver
    return fin(join(*P), 'FPV_stack')

# =============================================================================================================== CAMERA
def build_camera():
    M = Matrix.Translation(CAM_P) @ Matrix.Rotation(math.radians(CAM_TILT), 4, 'X')
    body = tag(rbox(-0.0095, 0.0095, -0.0110, 0.0060, -0.0095, 0.0095, 0.0013, 1), 'cam')
    body = join(body, tag(box(-0.004, 0.004, -0.0135, -0.0108, -0.004, 0.002), 'white'))                   # connector at the back
    lens = tag(lathe_pole([(0.0058, 0), (0.0058, 0.0078), (0.0088, 0.0078), (0.0090, 0.0066), (0.0158, 0.0064), (0.0160, 0.0050),
                           (0.0152, 0.0046), (0.0152, 0)], 14), 'cam')
    glass = tag(lathe_pole([(0.0150, 0), (0.0150, 0.0047), (0.0156, 0.0032), (0.0159, 0)], 14), 'lens')
    cam = xform(join(body, lens, glass), M)
    parts = [cam]
    for sx in (1, -1):                                                     # TPU side plates, camera screws
        prof = [(0.047, BP_Z1), (0.0715, BP_Z1), (0.0745, -0.004), (0.0700, 0.0150), (0.0560, 0.0212), (0.0470, 0.0212)]
        side = prism_x(fillet2d(prof, {0: 0.002, 1: 0.003, 2: 0.006, 3: 0.006, 4: 0.004, 5: 0.002}, n=2), sx * 0.0098, sx * 0.0124)
        parts.append(tag(bevel(side, 0.0007, 1, 30), 'tpu'))
        parts.append(tag(button(0.0021, (sx * 0.0124, CAM_P.y, CAM_P.z), (sx, 0, 0), 0.0012), 'black_steel'))
    parts.append(tag(rbox(-0.0124, 0.0124, 0.0665, 0.0742, BP_Z1, -0.0080, 0.0012, 1), 'tpu'))                   # chin bumper
    return fin(join(*parts), 'FPV_camera')

# ========================================================================================================= ANTENNAS
def build_vtx_antenna():
    plate = prism_y(fillet2d([(-0.0155, BP_Z1), (0.0155, BP_Z1), (0.0155, 0.0100), (-0.0155, 0.0100)], {0: 0.001, 1: 0.001, 2: 0.004, 3: 0.004}, n=3),
                    -0.0680, -0.0625)
    plate = tag(bevel(plate, 0.0008, 1, 30), 'tpu')                         # printed antenna mount at the rear
    M = axis_M(VTX_O, VTX_D)
    nut = tag(lathe_pole([(-0.0005, 0), (-0.0005, 0.0046), (0.0030, 0.0046), (0.0030, 0)], 6, M), 'steel')
    ant = lathe_pole([(0.0030, 0), (0.0030, 0.0031), (0.0090, 0.0031), (0.0090, 0.0046), (0.0165, 0.0046), (0.0175, 0.0034), (0.0210, 0.0034),
                      (0.0216, 0.0056), (0.0236, 0.0090), (0.0262, 0.0100), (0.0400, 0.0100), (0.0435, 0.0086), (0.0455, 0.0050), (0.0462, 0)], 14, M)
    tag(ant, 'antenna')
    retag(ant, lambda c, n, z: 'steel' if (c - VTX_O).dot(VTX_D) < 0.0089 else None)        # SMA barrel
    return fin(join(plate, nut, ant), 'FPV_vtx_antenna')

def build_rx_antennas():
    parts = []
    for sx in (1, -1):
        d = Vector((sx * 0.30, -0.64, 0.707)).normalized()
        o = Vector((sx * 0.0125, -0.0680, 0.0045))
        parts.append(tag(lathe_pole([(-0.004, 0), (-0.004, 0.0014), (0.0600, 0.0014), (0.0636, 0.0010), (0.0650, 0)], 8, axis_M(o, d)), 'heatshrink'))
    return fin(join(*parts), 'FPV_rx_antennas')

# ============================================================================================================== BATTERY
def build_battery():
    x0, x1, y0, y1, z0, z1 = BAT
    return fin(tag(rbox(x0, x1, y0, y1, z0, z1, 0.0042, 3), 'shrink'), 'FPV_battery')

def build_strap():
    x0, x1, y0, y1, z0, z1 = BAT
    parts = []
    t = 0.0012
    for yc in STRAP_Y:
        loop = [(-0.0165, TP_Z0 - t / 2 - 0.0001), (0.0165, TP_Z0 - t / 2 - 0.0001), (0.0165, TP_Z1 + t / 2 + 0.0001),
                (x1 + t / 2 + 0.0002, TP_Z1 + t / 2 + 0.0001), (x1 + t / 2 + 0.0002, z1 + t / 2 + 0.0002),
                (x0 - t / 2 - 0.0002, z1 + t / 2 + 0.0002), (x0 - t / 2 - 0.0002, TP_Z1 + t / 2 + 0.0001), (-0.0165, TP_Z1 + t / 2 + 0.0001)]
        loop = fillet2d(loop, {0: 0.0008, 1: 0.0008, 2: 0.0008, 3: 0.0012, 4: (0.0048, 4), 5: (0.0048, 4), 6: 0.0012, 7: 0.0008}, n=2)
        parts.append(tag(band([(x, yc, z) for x, z in loop], (0, 1, 0), 0.020, t), 'strap'))
        parts.append(tag(rbox(-0.008, 0.008, yc - 0.0125, yc + 0.0125, z1 + 0.0012, z1 + 0.0048, 0.0011, 1), 'buckle'))
        parts.append(tag(rbox(-0.0215, -0.0075, yc - 0.0098, yc + 0.0098, z1 + 0.0012, z1 + 0.0024, 0.0004, 1), 'strap'))  # tail
    parts.append(tag(rbox(-0.0165, 0.0165, -0.070, 0.066, TP_Z1, BAT[4], 0.0005, 1), 'rubber'))                       # pad
    return fin(join(*parts), 'FPV_battery_strap')

# ================================================================================================================ WARHEAD
# PG-7V(L)-style HEAT warhead, (distance from the tip, radius) in mm. Densified cone (long thin quads bake with streaks).
def wh_cone(d): return 14.0 + 27.0 * ((d - 30.0) / 142.0) ** 0.9
WH_PROF = [(0, 0), (0.6, 5.0), (2.5, 8.8), (5.5, 10.7), (9.0, 11.1), (21.0, 11.1), (22.0, 11.9), (24.5, 12.6), (27.0, 12.6),
           (28.5, 13.6)] + [(d, wh_cone(d)) for d in (30, 58, 86, 114, 142, 165, 172)] + \
          [(173.0, 42.2), (174.0, 43.2), (180.0, 43.2), (181.0, 42.5), (262.0, 42.5), (272.0, 41.6), (284.0, 38.8), (296.0, 34.6),
           (307.0, 29.8), (316.0, 25.6), (319.0, 24.6), (320.0, 22.4), (331.0, 22.4), (332.0, 21.4), (333.5, 22.4), (344.5, 22.4),
           (346.5, 21.0), (347.0, 19.5), (347.0, 15.0), (343.0, 14.0), (343.0, 0)]
WH_LEN = 347.0
def wh_r(d):
    """Warhead outer radius (m) at d mm from the tip."""
    for (d0, r0), (d1, r1) in zip(WH_PROF, WH_PROF[1:]):
        if d0 <= d <= d1 and d1 > d0: return mm(r0 + (r1 - r0) * (d - d0) / (d1 - d0))
    return 0.0
def wh_y(d): return WH_TIP - mm(d)

def build_warhead():
    prof = [(wh_y(d), mm(r)) for d, r in WH_PROF]
    wh = tag(lathe_pole(prof, 32, Matrix.Translation((0, 0, WH_Z))), 'paint')
    def zone(c, n, z):
        d = (WH_TIP - c.y) * 1000.0
        if d < 28.0: return 'fuze'
        if d > 319.5: return 'steel'
        return None
    return fin(retag(wh, zone), 'FPV_warhead', weighted=False)

# ================================================================================================================ WIRES
def surf_pt(d, side, lift):
    """Point on the warhead surface at d mm from the tip, `side` metres right of the top line, lifted off by `lift`."""
    r = wh_r(d) + lift
    return Vector((side, wh_y(d), WH_Z + math.sqrt(max(r * r - side * side, 0.0))))

def ribbon(path, r, zones, up=lambda c: Vector((0, 0, 1))):
    """Flat lead of len(zones) round cores (radius r) side by side along path; each core's faces get its own zone."""
    n = len(zones); cs = [(k - (n - 1) / 2) * 2 * r for k in range(n)]
    sec = [(cs[0] - r, 0.0)]
    for k in range(n):
        sec.append((cs[k], r))
        if k < n - 1: sec.append((cs[k] + r, 0.62 * r))
    sec.append((cs[-1] + r, 0.0))
    for k in reversed(range(n)):
        sec.append((cs[k], -r))
        if k > 0: sec.append((cs[k] - r, -0.62 * r))
    m = len(sec); P = [Vector(q) for q in path]; v, f, zf = [], [], []
    for i, c in enumerate(P):
        T = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        S = T.cross(up(c)).normalized(); U = S.cross(T).normalized()
        v += [tuple(c + S * a + U * b) for a, b in sec]
    core = lambda a: min(range(n), key=lambda k: abs(cs[k] - a))
    for i in range(len(P) - 1):
        for j in range(m):
            f.append((i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j))
            zf.append(zones[core((sec[j][0] + sec[(j + 1) % m][0]) / 2)])
    f += [tuple(range(m))[::-1], tuple(range((len(P) - 1) * m, len(P) * m))]; zf += [zones[n // 2]] * 2
    ob = _obj('ribbon', v, f)
    ob.data.attributes.new('zone', 'FLOAT', 'FACE').data.foreach_set('value', [float(ZONES[z]) for z in zf])
    return ob

def build_wires():
    W = []
    # motor leads: three silicone cores side by side along the arm top, onto the pads on the ESC's side edge
    for key, (mx, my, _) in MOTORS.items():
        d = Vector((mx, my, 0)).normalized(); sx, sy = math.copysign(1, mx), math.copysign(1, my)
        r = 0.0009; zc = ARM_Z1 + r
        pts = [d * (MR - 0.010) + Vector((0, 0, zc)), d * 0.060 + Vector((0, 0, zc)), d * 0.040 + Vector((0, 0, zc + 0.0010)),
               Vector((sx * 0.0215, sy * 0.008, -0.0016)), Vector((sx * 0.0158, sy * 0.008, -0.0029 + r + 0.0001))]
        cores = ('wire_red', 'wire_black', 'wire_black') if sx * sy > 0 else ('wire_black', 'wire_black', 'wire_red')
        W.append(ribbon(smooth_path(pts, 1), r, cores))
    # battery leads -> XT60 pair behind the battery -> ESC pads
    XT = Vector((0.007, -0.0890, 0.0375))
    for sx, zone in ((-0.0036, 'wire_black'), (0.0036, 'wire_red')):
        x = XT.x + sx; r = 0.0019
        bat = [(x, -0.0760, 0.0610), (x, -0.0830, 0.0610), (x, -0.0888, 0.0575), (x, -0.0890, 0.0490)]
        W.append(tag(tube3d(smooth_path(bat, 1), r, seg=6), zone))
        esc = [(x, -0.0890, 0.0270), (x, -0.0870, 0.0200), (x, -0.0760, 0.0158), (x, -0.0500, 0.0075), (x, -0.0300, 0.0005),
               (x, -0.0153, -0.0029 + r)]
        W.append(tag(tube3d(smooth_path(esc, 1), r, seg=6), zone))
    xt = rbox(XT.x - 0.0078, XT.x + 0.0078, XT.y - 0.0042, XT.y + 0.0042, 0.0260, 0.0378, 0.0010, 1)
    xt = join(xt, rbox(XT.x - 0.0082, XT.x + 0.0082, XT.y - 0.0045, XT.y + 0.0045, 0.0376, 0.0495, 0.0010, 1))
    W.append(tag(xt, 'xt60'))
    # balance lead over the rear top edge, white plug on the battery top
    bal = [(-0.012, -0.0760, 0.050), (-0.012, -0.0792, 0.0640), (-0.012, -0.0760, 0.0718), (-0.012, -0.0600, 0.0716)]
    W.append(tag(tube3d(smooth_path(bal, 1), 0.0011, seg=5), 'wire_black'))
    W.append(tag(rbox(-0.0175, -0.0065, -0.0605, -0.0545, BAT[5], BAT[5] + 0.0048, 0.0006, 1), 'white'))
    # improvised firing lead: red/black pair from the FC out the front, over the plate edge, down the cone to the fuze head
    path = [Vector(q) for q in ((0.010, 0.012, -0.0020), (0.0138, 0.040, -0.0075), (0.0138, 0.074, -0.0112), (0.0136, 0.084, -0.0118),
                                (0.0128, 0.0895, -0.0170))]
    path += [surf_pt(dd, side, 0.0007) for dd, side in ((148, 0.0110), (120, 0.0080), (90, 0.0062), (60, 0.0050), (38, 0.0040), (26, 0.0034), (14, 0.0032))]
    radial = lambda c: Vector((c.x, 0, c.z - WH_Z)).normalized() if c.z < -0.018 else Vector((0, 0, 1))
    W.append(ribbon(smooth_path(path, 1), 0.00062, ('wire_red', 'wire_black'), up=radial))
    return fin(join(*W), 'FPV_wires')

# ======================================================================================================= ZIP TIES, TAPE
def build_zipties_tape():
    Z = []
    t = 0.0012
    def hull_loop(yc, extra, npts=24):
        pts = [(math.cos(a) * (0.0425 + extra), WH_Z + math.sin(a) * (0.0425 + extra)) for a in [2 * math.pi * k / 72 for k in range(72)]]
        for x, z in ((CR_X, -0.040), (CR_X, CR_Z), (0.0235, -0.0178)):
            for sx in (1, -1): pts.append((sx * (x + extra), z))
        h = hull2d(pts)
        return [Vector((x, yc, z)) for x, z in resample(smooth_path([Vector((x, z)) for x, z in h], 2, closed=True), npts)]
    # two zip ties through the rear cradle
    for k, yc in enumerate((CRADLES[1] - 0.0046, CRADLES[1] + 0.0046)):
        Z.append(tag(band(hull_loop(yc, t / 2 + 0.0002), (0, 1, 0), 0.0036, t), 'nylon'))
        a = math.radians(-50 if k == 0 else -130)                         # ratchet head on the lower flank + cut tail
        c = Vector((math.cos(a) * 0.0451, yc, WH_Z + math.sin(a) * 0.0451)); nrm = Vector((math.cos(a), 0, math.sin(a)))
        tng = Vector((0, 1, 0)).cross(nrm)
        head = box(-0.0030, 0.0030, -0.0029, 0.0029, -0.0006, 0.0034)
        Mh = Matrix((tng, Vector((0, 1, 0)), nrm)).transposed().to_4x4(); Mh.translation = c
        Z.append(tag(xform(head, Mh), 'nylon'))
        tail = box(0.0028, 0.0105, -0.0018, 0.0018, 0.0010, 0.0022)
        Z.append(tag(xform(tail, Mh), 'nylon'))
    # black tape wrapped round the warhead and the front cradle
    loop = hull_loop(CRADLES[0], 0.0006, 28)
    Z.append(tag(band(loop, (0, 1, 0), 0.019, 0.0009), 'tape_black'))
    # tape over the firing lead: one band on the cone, one round the fuze head
    for d0, d1, zone, seg in ((96.0, 109.0, 'tape_black', 24), (11.0, 20.0, 'tape_black', 16)):
        lift_in, lift_out = 0.0014, 0.0022
        prof = [(wh_y(d0), wh_r(d0) + lift_in), (wh_y(d1), wh_r(d1) + lift_in), (wh_y(d1), wh_r(d1) + lift_out), (wh_y(d0), wh_r(d0) + lift_out)]
        Z.append(tag(lathe_ring(prof, seg, Matrix.Translation((0, 0, WH_Z))), zone))
    # blue tape over the empty motor thread at the rear
    prof = [(wh_y(321.0), 0.0226), (wh_y(344.0), 0.0226), (wh_y(344.0), 0.0234), (wh_y(321.0), 0.0234)]
    Z.append(tag(lathe_ring(prof, 20, Matrix.Translation((0, 0, WH_Z))), 'tape_blue'))
    # zip ties holding the motor leads on the front arms
    for key in ('FL', 'FR'):
        mx, my, _ = MOTORS[key]
        d = Vector((mx, my, 0)).normalized(); p = Vector((-d.y, d.x, 0)); s = 0.088
        w = 0.0099 + t / 2 + 0.0003
        sec = [(-w, ARM_Z0 - t / 2 - 0.0002), (w, ARM_Z0 - t / 2 - 0.0002), (w, ARM_Z1 + 0.0026), (-w, ARM_Z1 + 0.0026)]
        sec = fillet2d(sec, {0: 0.0012, 1: 0.0012, 2: 0.0022, 3: 0.0022}, n=1)
        Z.append(tag(band([d * s + p * a + Vector((0, 0, b)) for a, b in sec], d, 0.0036, t), 'nylon'))
        hd = box(-0.0029, 0.0029, -0.0030, 0.0030, ARM_Z1 + 0.0024, ARM_Z1 + 0.0060)
        Mh = Matrix((p, d, Vector((0, 0, 1)))).transposed().to_4x4(); Mh.translation = d * s
        Z.append(tag(xform(hd, Mh), 'nylon'))
    return fin(join(*Z), 'FPV_zipties_tape')

# ================================================================================================================= BUILD
BUILD = [('FPV_frame', build_frame), ('FPV_standoffs', build_standoffs), ('FPV_stack', build_stack), ('FPV_camera', build_camera),
         ('FPV_vtx_antenna', build_vtx_antenna), ('FPV_rx_antennas', build_rx_antennas), ('FPV_battery', build_battery),
         ('FPV_battery_strap', build_strap), ('FPV_wires', build_wires), ('FPV_zipties_tape', build_zipties_tape),
         ('FPV_warhead', build_warhead)]
for name, fn in BUILD:
    if want(name): fn()
if ONLY is None or any(n.startswith('FPV_motor_') for n in ONLY): build_motors()
if ONLY is None or any(n.startswith('FPV_prop') for n in ONLY): build_props()

tris = {}
for o in coll.objects:
    if o.type == 'MESH':
        o.data.calc_loop_triangles(); tris[o.name] = len(o.data.loop_triangles)
print('FPV built:', sum(tris.values()), 'tris;', ', '.join(f'{k} {v}' for k, v in sorted(tris.items())))
