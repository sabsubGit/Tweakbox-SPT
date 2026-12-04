# Run inside Blender: exec(open('/mnt/storage/Code/Tweakbox/tools/rk62/rk_mount.py').read())
# RK 62 forward rail mount (2026-11-30). AK side-mount optics clip into the RK 62's rear sight, which sits on the dust cover where
# an AKM has nothing (vanilla Zenit B-13 / SAG / Kobra mounts put their sight slot at y 0.33, z 0.057 = right on the RK sight
# ears). This mount clamps on the front of the left dovetail, climbs the left side of the receiver with a forward-leaning arm and
# carries a Picatinny rail in FRONT of the rear sight, over the dust cover - the same place as the RK 62 M cover's own rail.
# Measured (Blender world, metres): dovetail block y .2617-.3628, z -.0216-.0014, outer face x -.029, base plate x -.0205..-.0162;
# cover top .0357, left skirt x -.0194; rear sight ramp ends y .352 (z .0368); plastic handguard starts y .488 (top .0403).
exec(open('/mnt/storage/Code/Tweakbox/tools/rk62/rk_lib.py').read())
exec(open('/mnt/storage/Code/Tweakbox/tools/rk62/rk_variants.py').read().split('# ---------------- RK 62 M top cover')[0].split('# ---------------- picatinny rail helper ----------------')[1])  # pic_rail()
STEEL = (0.22, 0.23, 0.24)
from mathutils import Vector, Matrix

Y_RAIL0, Y_RAIL1 = 0.3565, 0.4845        # rail: in front of the rear sight ramp (.352), 3.5 mm short of the plastic handguard (.488)
Z_PLATE0, Z_PLATE1 = 0.0365, 0.0385      # bridge under the rail, 0.8 mm over the cover top (.0357)
X_OUT, X_IN = -0.0235, -0.0207           # side plate hugging the receiver: cover skirt -.0194, receiver wall -.0183
Y_CL0, Y_CL1 = 0.2920, 0.3930            # clamp block, 101 mm like the real one: grips the front 71 mm of the dovetail (ends .3628) and
                                         # runs 30 mm on past it beside the receiver, so the plate can stand at the real mount's ~40 deg
X_CL0, X_CL1 = -0.0360, -0.0292          # block outside the dovetail's outer face (-.029)
Z_CL0, Z_CL1 = -0.0255, 0.0050
# Round 4 (2026-11-30): the real Finnish mount (user photo "VA301088-00-X MADE IN FINLAND"): long clamp block over the
# dovetail with a groove, two cross bolts (half-round heads on the top edge, hex nuts below), a forward-leaning plate with one
# big slanted window, and a long Picatinny rail overhanging the plate at the front. Rounds 1-3 in rk_mount.py.bak1-3.
# Engraving = texture.
# Round 6: straight inward-leaning plate into the rail base (no bend). Round 5: no boxes - C-shaped clamp with rounded corners, plate rounded, bent strip with a 5 mm radius into the bridge.

if 'RK_forward_mount' not in bpy.data.collections:
    bpy.data.collections['RK62 parts (your models)'].children.link(bpy.data.collections.new('RK_forward_mount'))

def fillet_poly(ctrl, n=8):
    """Closed polygon from ((x, y), radius) corners: each corner rounded with its own radius (0 = sharp)."""
    out = []
    m = len(ctrl)
    for i, (p, r) in enumerate(ctrl):
        p = Vector(p)
        if not r: out.append(tuple(p)); continue
        a_ = Vector(ctrl[i - 1][0]); b_ = Vector(ctrl[(i + 1) % m][0])
        r = min(r, (a_ - p).length / 2, (b_ - p).length / 2)
        q0 = p + (a_ - p).normalized() * r; q1 = p + (b_ - p).normalized() * r
        out += [tuple((1 - t) ** 2 * q0 + 2 * t * (1 - t) * p + t * t * q1) for t in [k / n for k in range(n + 1)]]
    return out

parts = []
# --- clamp (round 5): ONE C-shaped piece round the dovetail, every corner rounded (user: "very angular still") ---
X_CLO = -0.0365
c_sec = fillet_poly([((X_CLO, Z_CL0), 0.0025), ((-0.0226, Z_CL0), 0.0010), ((-0.0226, -0.0220), 0.0008), ((X_CL1, -0.0220), 0.0006),
                     ((X_CL1, 0.0016), 0.0006), ((X_IN, 0.0016), 0.0008), ((X_IN, Z_CL1), 0.0010), ((X_CLO, Z_CL1), 0.0025)])
block = bevel(prism_y(c_sec, Y_CL0, Y_CL1), 0.0015, 3, 40)                   # rounded ends
block = diff(block, box(X_CLO - 0.01, X_CLO + 0.0006, Y_CL0 - 0.01, Y_CL1 + 0.01, -0.0142, -0.0128))   # groove on the outer face
parts.append(block)
BOLTS = (Y_CL1 - 0.0228, Y_CL1 - 0.0841)
XB = (X_CLO + X_CL1) / 2
for yb in BOLTS:
    parts.append(cyl_x(0.0034, X_CLO - 0.0004, X_CL1 - 0.0005, y=yb, z=Z_CL1, seg=24))                    # half-round bolt head on the top edge
    parts.append(cyl_z(0.0016, Z_CL0 - 0.0075, Z_CL0 + 0.001, x=XB, y=yb, seg=12))                       # bolt end below the block
    parts.append(bevel(cyl_z(0.0031, Z_CL0 - 0.0060, Z_CL0 - 0.0008, x=XB, y=yb, seg=6), 0.0003, 1, 30)) # hex nut

# --- round 6: the plate (struts + window) leans straight in from the clamp to the rail's side - no bend, no bridge
# (user: "this extra 45 degree loop is unnecessary, connect them to the rail's side directly, angled towards the gun's body").
# Built flat (side outline in y/z, 3.2 mm thick in x), then sheared in x along z so it runs from the clamp top (x -.030 at
# z .005) to the rail base's left side (x -.0115 at z .0375): ~30 deg from vertical, 3.5-4.4 mm off the dust cover.
Y_TOP0, Y_TOP1 = Y_RAIL0, 0.4250                 # where the plate's slanted ends meet the rail (~36 / 41 deg lean, side view)
Y_BOT0, Y_BOT1 = 0.3300, Y_CL1                   # plate foot on the front part of the block
Z_PT = 0.0380                                    # plate top, inside the rail base
XB0, ZB0, XT, ZT = -0.0300, Z_CL1, -0.0115, 0.0375
K = (XT - XB0) / (ZT - ZB0)                      # x shift per metre of height
def lean(z, y_at_bottom, y_at_top):
    k = (z - (Z_CL1 - 0.0030)) / (Z_PLATE1 - (Z_CL1 - 0.0030))
    return y_at_bottom + (y_at_top - y_at_bottom) * k
plate = [(Y_BOT0 - 0.0012, Z_CL1 - 0.0030), (Y_BOT1 + 0.0012, Z_CL1 - 0.0030), (lean(Z_PT, Y_BOT1, Y_TOP1), Z_PT), (lean(Z_PT, Y_BOT0, Y_TOP0), Z_PT)]
side = bevel(prism_x(round_poly(plate, 0.0030, 8), -0.0016, 0.0016), 0.0008, 2, 30)
zw0, zw1 = Z_CL1 + 0.0050, 0.0300                # wide struts: 20 mm along the block (~15-16 mm across), 6 mm under the rail base
win = [(lean(zw0, Y_BOT0, Y_TOP0) + 0.0200, zw0), (lean(zw0, Y_BOT1, Y_TOP1) - 0.0200, zw0),
       (lean(zw1, Y_BOT1, Y_TOP1) - 0.0200, zw1), (lean(zw1, Y_BOT0, Y_TOP0) + 0.0200, zw1)]
side = diff(side, prism_x(round_poly(win, 0.0040, 8), -0.05, 0.05))
side = xform(side, Matrix(((1, 0, K, XB0 - K * ZB0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))))
parts.append(side)

# --- rail base bar (rounded edges) and the rail ---
base_sec = fillet_poly([((-0.0122, Z_PLATE0 - 0.0002), 0.0008), ((0.0118, Z_PLATE0 - 0.0002), 0.0008),
                        ((0.0118, Z_PLATE1 + 0.0002), 0.0006), ((-0.0122, Z_PLATE1 + 0.0002), 0.0006)])
parts.append(bevel(prism_y(base_sec, Y_RAIL0, Y_RAIL1), 0.0007, 2, 40))
parts.append(pic_rail(Y_RAIL0 + 0.0005, Y_RAIL1 - 0.0005, Z_PLATE1 + 0.0001))

mount = join(parts[0], *parts[1:])
finish(mount, 'RK_forward_mount_model', 'RK_forward_mount', STEEL)
