# Paints the FPV drone's texture set (Unity HDRP layout) from the helper maps baked by fpv_bake_maps.py.
#   tools/.venv/bin/python tools/fpv/fpv_textures.py [maps_dir] [out_dir] [preview_dir]
# Outputs (2048, sRGB albedo, linear masks):
#   FPV_drone_BaseMap.png  RGB albedo, A = 1
#   FPV_drone_MaskMap.png  R metallic, G ambient occlusion, B 0, A smoothness
#   FPV_drone_Normal.png   tangent-space normal, OpenGL (green = +V)
#   FPV_propblur_BaseMap.png  512 RGBA disc for the 'FPV prop blur' material
# plus 1024 px preview copies for the live Blender viewport. Everything is procedural and evaluated in 3D (world position of
# each texel, from pos.npy), so patterns run on across UV seams; the normal map comes from 3D height functions differentiated
# along each texel's tangent / bitangent (tan.npy, nrm.npy). Per material zone (fpv_zones.py): carbon-fibre twill, anodised
# aluminium with turning marks and bare edges, copper windings, black plastics, shrink wrap, webbing, tape, silicone wire, PCB,
# TPU, glass, olive-drab paint with chips to bare steel, primer halos and a little rust; then dust / grime over everything.
import os, sys, math
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fpv_zones import ZONES

MAPS = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/Downloads/TarkovMods/FPV/work/maps')
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser('~/Downloads/TarkovMods/FPV/textures')
PREV = sys.argv[3] if len(sys.argv) > 3 else os.path.expanduser('~/Downloads/TarkovMods/FPV/work/preview')
os.makedirs(OUT, exist_ok=True); os.makedirs(PREV, exist_ok=True)
MXY = 0.155 / math.sqrt(2)
MOTOR_FL = np.array([-MXY * 1000, MXY * 1000])                 # the FL motor owns the stacked motor islands (mm)
WH_Z = -59.5                                                    # warhead axis height (mm)

# ------------------------------------------------------------------------------------------------------------ inputs
zone = np.load(os.path.join(MAPS, 'zone.npy'))[..., 0].astype(np.float32)
H, W = zone.shape
valid = zone > -0.5
Zi = np.where(valid, np.rint(zone), -1).astype(np.int32)
iy, ix = np.nonzero(valid)
Zv = Zi[iy, ix]
P = np.load(os.path.join(MAPS, 'pos.npy')).astype(np.float32)[iy, ix] * 1000.0          # mm
Nn = np.load(os.path.join(MAPS, 'nrm.npy')).astype(np.float32)[iy, ix]
Tt = np.load(os.path.join(MAPS, 'tan.npy')).astype(np.float32)[iy, ix]
AO = np.load(os.path.join(MAPS, 'ao.npy')).astype(np.float32)[iy, ix]
def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)
Nn = unit(Nn)
Tt = unit(Tt - Nn * (Tt * Nn).sum(-1, keepdims=True))
Bb = np.cross(Nn, Tt)
ao_far, ao_near, edge = np.clip(AO[:, 0], 0, 1), np.clip(AO[:, 1], 0, 1), np.clip(AO[:, 2], 0, 2)
M = len(Zv)
print(f'{M} texels, zones {sorted(set(Zv.tolist()))}')

# -------------------------------------------------------------------------------------------------------------- noise
def _hash(x, y, z, seed):
    h = (x * 374761393 + y * 668265263 + z * 1274126177 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 65535.0

def vnoise(p, seed=0):
    """Smooth 3D value noise, 0..1, one cycle per unit."""
    i = np.floor(p).astype(np.int64); f = (p - i).astype(np.float32); u = f * f * (3 - 2 * f)
    out = np.zeros(len(p), np.float32)
    for dx in (0, 1):
        wx = u[:, 0] if dx else 1 - u[:, 0]
        for dy in (0, 1):
            wy = u[:, 1] if dy else 1 - u[:, 1]
            for dz in (0, 1):
                wz = u[:, 2] if dz else 1 - u[:, 2]
                out += wx * wy * wz * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out

def fbm(p, freq, octaves=4, seed=0, gain=0.5):
    s = np.zeros(len(p), np.float32); a, tot = 1.0, 0.0
    for k in range(octaves):
        s += a * vnoise(p * (freq * 2.0 ** k) + 31.7 * k, seed * 7 + k); tot += a; a *= gain
    return s / tot

def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def rgb(c):
    return np.array(c, np.float32)

# --------------------------------------------------------------------------------------------------- height functions
# h(p, n) in mm for the points of one zone (p: positions, n: their normals). Differentiated in 3D along tangent / bitangent.
TOW = 2.0                                                         # 3K twill tow width, mm
def h_carbon(p, n):
    cap = sstep(0.6, 0.85, np.abs(n[:, 2]))                       # weave only on the plate faces, not the cut edges
    x, y = p[:, 0] / TOW, p[:, 1] / TOW
    i, j = np.floor(x), np.floor(y); fx, fy = x - i, y - j
    warp = np.mod(i - j, 4) < 2                                    # 2x2 twill: which tow lies on top in this cell
    across = np.where(warp, fy, fx); along = np.where(warp, fx, fy)
    bulge = np.sqrt(np.clip(np.sin(np.pi * across), 0, 1))         # rounded tow
    dip = 0.75 + 0.25 * np.sin(np.pi * along)                      # dips where it goes under
    fib = vnoise(np.stack([np.where(warp, x * 0.6, x * 9), np.where(warp, y * 9, y * 0.6), p[:, 2]], -1), 3)
    return cap * (0.045 * bulge * dip + 0.006 * fib)

def h_paint(p, n):
    return -0.07 * chip_mask(p, n) + 0.004 * vnoise(p * 1.7, 11)   # chips sit a paint thickness deeper; orange peel

def h_tape(p, n):
    return 0.035 * fbm(p, 0.45, 3, 21) + 0.01 * vnoise(p * 2.2, 22)

def h_shrink(p, n):
    ends = sstep(0.4, 0.9, np.abs(n[:, 1]))                          # shrink-wrap folds on the pack ends
    return 0.012 * fbm(p, 0.25, 3, 31) + ends * 0.05 * vnoise(p * np.array([0.9, 0.2, 0.9], np.float32), 32)

def h_strap(p, n):
    return 0.03 * np.sin(2 * np.pi * p[:, 1] / 1.4) + 0.008 * vnoise(p * 1.5, 41)

def h_alu(p, n):
    d = p[:, :2] - MOTOR_FL
    r = np.sqrt((d ** 2).sum(-1))
    turned = np.where(np.abs(n[:, 2]) > 0.7, np.sin(2 * np.pi * r / 0.7), np.sin(2 * np.pi * p[:, 2] / 0.7))
    return 0.004 * turned + 0.003 * vnoise(p * 2.0, 51)

def h_copper(p, n):
    d = p[:, :2] - MOTOR_FL
    ang = np.arctan2(d[:, 1], d[:, 0]) * 12.0                        # wire turns round the teeth
    return 0.03 * np.abs(np.sin(ang * 6 + 2 * np.pi * p[:, 2] / 0.6))

def h_generic(amp, freq, seed):
    return lambda p, n: amp * fbm(p, freq, 3, seed)

# ----------------------------------------------------------------------------------------------- shared wear masks
def chip_mask(p, n):
    """Warhead paint chips: big soft patches on exposed edges and high points, small flecks elsewhere (0..1)."""
    big = fbm(p, 0.045, 4, 61)
    small = fbm(p, 0.35, 3, 62)
    lower = sstep(-0.2, -0.8, n[:, 2])                                 # underside got scraped on landings / handling
    v = 0.55 * big + 0.45 * small + 0.10 * lower
    return sstep(0.70, 0.74, v)

def convex(e, near):
    return np.clip(e * 5.0, 0, 1) * sstep(0.75, 0.97, near)

# ------------------------------------------------------------------------------------------------------- materials
# base albedo (sRGB 0..1), metallic, smoothness; then per zone extras below
BASE = {
    'carbon': ((0.072, 0.074, 0.078), 0.0, 0.58), 'alu': ((0.205, 0.21, 0.225), 0.75, 0.56), 'alu_base': ((0.065, 0.066, 0.07), 0.6, 0.48),
    'steel': ((0.56, 0.56, 0.57), 1.0, 0.55), 'black_steel': ((0.085, 0.085, 0.09), 0.85, 0.5), 'copper': ((0.74, 0.40, 0.22), 1.0, 0.66),
    'prop': ((0.034, 0.034, 0.036), 0.0, 0.44), 'shrink': ((0.10, 0.125, 0.165), 0.0, 0.62), 'strap': ((0.045, 0.045, 0.047), 0.0, 0.24),
    'buckle': ((0.06, 0.06, 0.062), 0.3, 0.45), 'nylon': ((0.042, 0.042, 0.044), 0.0, 0.38), 'tape_black': ((0.03, 0.03, 0.032), 0.0, 0.6),
    'tape_blue': ((0.11, 0.25, 0.52), 0.0, 0.6), 'wire_red': ((0.60, 0.075, 0.055), 0.0, 0.42), 'wire_black': ((0.035, 0.035, 0.037), 0.0, 0.42),
    'pcb': ((0.035, 0.065, 0.048), 0.0, 0.7), 'chip': ((0.05, 0.05, 0.052), 0.0, 0.35), 'gold': ((0.86, 0.66, 0.34), 1.0, 0.7),
    'shield': ((0.70, 0.70, 0.68), 1.0, 0.55), 'tpu': ((0.13, 0.13, 0.135), 0.0, 0.24), 'cam': ((0.05, 0.05, 0.052), 0.1, 0.4),
    'lens': ((0.02, 0.025, 0.045), 0.0, 0.95), 'antenna': ((0.04, 0.04, 0.042), 0.0, 0.35), 'paint': ((0.255, 0.27, 0.17), 0.0, 0.34),
    'fuze': ((0.46, 0.46, 0.45), 1.0, 0.36), 'xt60': ((0.80, 0.60, 0.14), 0.0, 0.4), 'white': ((0.78, 0.76, 0.70), 0.0, 0.35),
    'rubber': ((0.05, 0.05, 0.05), 0.0, 0.15), 'pla': ((0.155, 0.155, 0.16), 0.0, 0.33), 'heatshrink': ((0.04, 0.04, 0.042), 0.0, 0.45),
}
HEIGHT = {'carbon': h_carbon, 'paint': h_paint, 'tape_black': h_tape, 'tape_blue': h_tape, 'shrink': h_shrink, 'strap': h_strap,
          'alu': h_alu, 'alu_base': h_alu, 'copper': h_copper, 'nylon': h_generic(0.01, 0.8, 71), 'tpu': h_generic(0.02, 0.6, 72),
          'pla': h_generic(0.015, 0.6, 73), 'wire_red': h_generic(0.01, 0.6, 74), 'wire_black': h_generic(0.01, 0.6, 74),
          'rubber': h_generic(0.02, 1.0, 75), 'heatshrink': h_generic(0.01, 0.6, 76), 'steel': h_generic(0.004, 1.2, 77),
          'fuze': h_generic(0.006, 1.0, 78)}
DIRT = {'carbon': 0.8, 'paint': 1.0, 'fuze': 0.8, 'steel': 0.6, 'alu': 0.7, 'alu_base': 0.7, 'shrink': 0.6, 'strap': 0.9, 'tape_black': 0.7,
        'tape_blue': 0.8, 'pla': 0.9, 'tpu': 0.9, 'lens': 0.15, 'gold': 0.3, 'copper': 0.5, 'prop': 0.7}
NORMAL_FLAT = {'prop', 'lens'}
NSTRENGTH = {'carbon': 7.0, 'paint': 5.0, 'strap': 5.0, 'tape_black': 4.0, 'tape_blue': 4.0, 'copper': 4.0}                                     # the FL prop island is a mirror copy: keep it detail-free

alb = np.zeros((M, 3), np.float32); met = np.zeros(M, np.float32); smo = np.zeros(M, np.float32); hgt_n = np.zeros((M, 3), np.float32)
hgt_n[:, 2] = 1.0
dust_col = rgb((0.40, 0.375, 0.33))
g_dust = fbm(P, 0.02, 4, 900)                                     # large-scale blotches of dust, shared by all zones
g_fine = fbm(P, 0.3, 3, 901)
for name, (col, m0, s0) in BASE.items():
    zid = ZONES[name]; sel = np.nonzero(Zv == zid)[0]
    if not len(sel): continue
    p, n, e, an, af = P[sel], Nn[sel], edge[sel], ao_near[sel], ao_far[sel]
    c = np.tile(rgb(col), (len(sel), 1)); m = np.full(len(sel), m0, np.float32); s = np.full(len(sel), s0, np.float32)
    var = fbm(p, 0.08, 3, zid * 13)                                 # gentle tone variation everywhere
    c *= (0.92 + 0.16 * var)[:, None]
    cx = convex(e, an); gf = g_fine[sel]
    if name == 'carbon':
        cap = sstep(0.6, 0.85, np.abs(n[:, 2]))
        x, y = p[:, 0] / TOW, p[:, 1] / TOW
        warp = np.mod(np.floor(x) - np.floor(y), 4) < 2
        fib = vnoise(np.stack([np.where(warp, x * 0.6, x * 9), np.where(warp, y * 9, y * 0.6), p[:, 2]], -1), 3)
        tone = np.where(warp, 1.18, 0.86) * (0.9 + 0.2 * fib)
        c *= (1 + cap * (tone - 1))[:, None]
        s += cap * np.where(warp, 0.06, -0.05)
        cut = 1 - cap                                                   # milled edges: matte grey with fine laminate lines
        lam = 0.5 + 0.5 * np.sin(2 * np.pi * p[:, 2] / 0.5)
        c = c * (1 - cut[:, None]) + (rgb((0.15, 0.15, 0.155)) * (0.85 + 0.25 * lam)[:, None]) * cut[:, None]
        s = s * (1 - cut) + 0.28 * cut
        scuff = sstep(0.62, 0.8, fbm(p * np.array([1, 1, 0.2], np.float32), 0.12, 3, 5)) * cap * 0.6   # light scuffs / scratches
        c = c * (1 - scuff[:, None] * 0.6) + rgb((0.2, 0.2, 0.21)) * (scuff[:, None] * 0.6); s -= scuff * 0.25
        wear = cx * sstep(0.45, 0.6, gf)
        c = c * (1 - wear[:, None]) + rgb((0.17, 0.17, 0.175)) * wear[:, None]
    elif name in ('alu', 'alu_base', 'black_steel', 'buckle'):
        bare = cx * sstep(0.42, 0.58, fbm(p, 0.25, 3, zid))             # anodising / oxide worn off on the edges
        bare_col = rgb((0.62, 0.62, 0.63)) if name != 'black_steel' else rgb((0.5, 0.5, 0.5))
        c = c * (1 - bare[:, None]) + bare_col * bare[:, None]; m = m * (1 - bare) + bare; s = s * (1 - bare) + 0.6 * bare
    elif name == 'paint':
        up = sstep(0.0, 0.9, n[:, 2])
        c *= (1 + 0.07 * up)[:, None]; c[:, 2] *= (1 - 0.06 * up)        # sun-faded, slightly yellower on top
        streak = sstep(0.55, 0.85, fbm(p * np.array([0.25, 0.02, 0.25], np.float32), 1.0, 3, 63))   # run-marks along the body
        c *= (1 - 0.08 * streak)[:, None]
        chip = chip_mask(p, n)
        halo = np.clip(sstep(0.62, 0.70, 0.55 * fbm(p, 0.045, 4, 61) + 0.45 * fbm(p, 0.35, 3, 62) + 0.10 * sstep(-0.2, -0.8, n[:, 2])) - chip, 0, 1)
        rust = chip * sstep(0.55, 0.7, fbm(p, 0.15, 3, 64))
        steel = rgb((0.47, 0.47, 0.46)) * (0.85 + 0.3 * fbm(p, 0.5, 2, 65))[:, None]
        c = c * (1 - halo[:, None] * 0.55) + rgb((0.16, 0.155, 0.12)) * (halo[:, None] * 0.55)     # dark primer rim round chips
        c = c * (1 - chip[:, None]) + steel * chip[:, None]
        c = c * (1 - rust[:, None]) + rgb((0.36, 0.20, 0.10)) * rust[:, None]
        m = chip * (1 - rust); s = s * (1 - chip) + chip * (0.48 - 0.3 * rust)
        scr = sstep(0.82, 0.9, fbm(p * np.array([0.9, 0.05, 0.9], np.float32), 1.6, 2, 66)) * (1 - chip)   # light scratches
        c = c * (1 - 0.35 * scr[:, None]) + rgb((0.42, 0.42, 0.38)) * (0.35 * scr[:, None])
        rim = cx * sstep(0.4, 0.55, gf) * (1 - chip)                 # paint rubbed thin on sharp edges
        c = c * (1 - 0.5 * rim[:, None]) + rgb((0.40, 0.40, 0.36)) * (0.5 * rim[:, None])
    elif name == 'fuze':
        c *= (0.85 + 0.25 * fbm(p, 0.6, 3, 67))[:, None]
        dark = sstep(0.5, 0.75, fbm(p, 0.2, 3, 68)); c *= (1 - 0.35 * dark)[:, None]; s -= 0.12 * dark
    elif name == 'steel':
        oily = sstep(0.45, 0.7, fbm(p, 0.18, 3, 69)); c *= (1 - 0.3 * oily)[:, None]; s += 0.08 * oily
        rs = sstep(0.68, 0.8, fbm(p, 0.4, 3, 70)) * sstep(0.85, 0.6, ao_near[sel])
        c = c * (1 - rs[:, None]) + rgb((0.33, 0.19, 0.10)) * rs[:, None]; m *= 1 - rs; s -= 0.3 * rs
    elif name == 'copper':
        c *= (0.8 + 0.3 * vnoise(p * 3.0, 81))[:, None]
    elif name == 'shrink':
        scuff = sstep(0.6, 0.78, fbm(p * np.array([1, 0.3, 1], np.float32), 0.2, 3, 82))
        c = c * (1 - 0.5 * scuff[:, None]) + rgb((0.17, 0.19, 0.21)) * (0.5 * scuff[:, None]); s -= 0.25 * scuff
    elif name in ('tape_black', 'tape_blue'):
        c *= (0.9 + 0.15 * fbm(p, 0.5, 2, 83))[:, None]
        grime = sstep(0.4, 0.75, fbm(p, 0.1, 3, 84)); s -= 0.2 * grime
    elif name in ('wire_red', 'wire_black', 'prop', 'nylon', 'heatshrink', 'tpu', 'pla', 'cam', 'antenna', 'rubber', 'strap', 'chip'):
        rub = cx * sstep(0.4, 0.6, gf) * 0.5                       # plastics: edges rubbed lighter / shinier
        c = c + (rgb((0.16, 0.16, 0.16)) * rub[:, None]); s += 0.08 * rub
        if name == 'prop':
            scr = sstep(0.8, 0.9, fbm(p * np.array([0.3, 0.3, 1], np.float32), 0.8, 2, 85))
            c = c + rgb((0.06, 0.06, 0.06)) * scr[:, None]
    elif name == 'pcb':
        trace = sstep(0.45, 0.5, np.abs(np.sin(p[:, 0] * 2.1) * np.sin(p[:, 1] * 1.7)))   # faint trace pattern
        c *= (1 + 0.25 * trace)[:, None]
    # ---- dust / grime: cavities, upward faces, big soft blotches
    dz = DIRT.get(name, 0.5)
    cav = ((1 - af) ** 1.3 * 0.75 + (1 - an) * 0.5) * sstep(0.03, 0.3, af)     # (no dust in gaps nobody sees)
    upw = sstep(0.2, 0.9, n[:, 2]) * sstep(0.45, 0.75, g_dust[sel])
    dirt = np.clip(dz * (0.30 * cav + 0.30 * upw + 0.06 * g_fine[sel]), 0, 0.6)
    c = c * (1 - dirt[:, None]) + dust_col * dirt[:, None] * (0.75 + 0.25 * g_fine[sel][:, None])
    c *= (0.85 + 0.15 * af)[:, None]                                   # a little occlusion in the albedo for small parts
    m *= 1 - 0.7 * dirt; s = s * (1 - dirt) + 0.12 * dirt
    alb[sel] = c; met[sel] = m; smo[sel] = s
    # ---- normal from the 3D height field
    hf = HEIGHT.get(name)
    if hf is not None and name not in NORMAL_FLAT:
        eps = 0.2
        t, b = Tt[sel], Bb[sel]
        dhdt = (hf(p + t * eps, n) - hf(p - t * eps, n)) / (2 * eps)
        dhdb = (hf(p + b * eps, n) - hf(p - b * eps, n)) / (2 * eps)
        k = NSTRENGTH.get(name, 3.0)                                    # normal strength
        v = np.stack([-dhdt * k, -dhdb * k, np.ones_like(dhdt)], -1)
        hgt_n[sel] = v / np.linalg.norm(v, axis=-1, keepdims=True)
    print(f'  {name:12} {len(sel):8d} texels')

ao_mask = np.clip(ao_far ** 0.8 * (0.55 + 0.45 * ao_near), 0.12, 1.0)

# ------------------------------------------------------------------------------------------------- fill + write
def to_image(vals, ch, fill):
    img = np.empty((H, W, ch), np.float32); img[:] = fill
    img[iy, ix] = vals.reshape(M, ch)
    return pushpull(img, valid)

def pushpull(img, mask, levels=11):
    """Fill empty texels from blurred coarser levels, so mips do not bleed the background into the islands."""
    pyr = [(img * mask[..., None], mask.astype(np.float32))]
    for _ in range(levels):
        a, w = pyr[-1]
        if a.shape[0] < 2: break
        a2 = a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2, -1).sum((1, 3)); w2 = w.reshape(w.shape[0] // 2, 2, w.shape[1] // 2, 2).sum((1, 3))
        pyr.append((a2, w2))
    fill = pyr[-1][0] / np.maximum(pyr[-1][1], 1e-6)[..., None]
    for a, w in reversed(pyr[:-1]):
        fill = np.repeat(np.repeat(fill, 2, 0), 2, 1)
        mine = a / np.maximum(w, 1e-6)[..., None]
        fill = np.where((w > 0)[..., None], mine, fill)
    out = img.copy(); out[~mask] = fill[~mask]
    return out

def save(name, arr, mode):
    a = (np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(a, mode).save(os.path.join(OUT, name))
    Image.fromarray(a, mode).resize((1024, 1024), Image.LANCZOS).save(os.path.join(PREV, name.replace('.png', '_1024.png')))
    print('wrote', name)

base = to_image(np.clip(alb, 0, 1), 3, 0.05)
save('FPV_drone_BaseMap.png', np.dstack([base, np.ones((H, W))]), 'RGBA')
mask = to_image(np.stack([np.clip(met, 0, 1), ao_mask, np.zeros(M, np.float32), np.clip(smo, 0, 1)], -1), 4, 0.0)
mask[..., 2] = 0.0
save('FPV_drone_MaskMap.png', mask, 'RGBA')
nrm = to_image(hgt_n, 3, 0.0)
nrm = nrm / np.maximum(np.linalg.norm(nrm, axis=-1, keepdims=True), 1e-6)
save('FPV_drone_Normal.png', nrm * 0.5 + 0.5, 'RGB')

# ---------------------------------------------------------------------------------- prop blur disc (512, RGBA)
S = 512
yy, xx = (np.mgrid[0:S, 0:S] + 0.5) / S * 2 - 1
r = np.sqrt(xx ** 2 + yy ** 2); th = np.arctan2(yy, xx)
R_HUB, R_NUT = 0.0075 / 0.089, 0.0046 / 0.089
rng = np.random.default_rng(7)
bands = np.zeros_like(r)
for k in range(9):                                               # faint concentric streaks: blade edges / tips smeared round
    rr = rng.uniform(0.15, 0.97); bands += rng.uniform(0.3, 1.0) * np.exp(-((r - rr) / rng.uniform(0.004, 0.02)) ** 2)
chord = np.interp(r, [0.0, 0.1, 0.27, 0.46, 0.66, 0.84, 0.97, 1.0], [0.0, 0.5, 0.62, 0.58, 0.48, 0.36, 0.2, 0.0])   # blade cover per radius
alpha = 0.55 * chord + 0.08 * np.clip(bands, 0, 1)
alpha *= 0.85 + 0.15 * np.cos(th * 3) ** 2                        # a hint of the three blades at lower speed
alpha = np.where(r < R_HUB, 1.0, alpha)
alpha *= np.clip((1.0 - r) / 0.025, 0, 1)                         # soft rim
col = np.empty((S, S, 3), np.float32); col[:] = 0.05
col[r < R_HUB] = 0.04; col[r < R_NUT] = 0.45                      # hub and the steel nut seen from above
col += 0.08 * np.clip(bands, 0, 1)[..., None] * (r > R_HUB)[..., None]
blur = np.dstack([np.clip(col, 0, 1), np.clip(alpha, 0, 1)])
Image.fromarray((blur * 255 + 0.5).astype(np.uint8), 'RGBA').save(os.path.join(OUT, 'FPV_propblur_BaseMap.png'))
print('wrote FPV_propblur_BaseMap.png')
