"""Extract vanilla AK dovetail mounts (LOD0) placed on the AKMN mod_mount_000 slot (side dovetail), same frame as
akmn_reference.json ('AK reference (game)'). Usage: python extract_mag_refs.py <game_dir> <out.json>"""
import json, re, sys
import numpy as np
sys.path.insert(0, "/mnt/storage/Code/Tweakbox/tools/rk62")
from akref import Game, world, path_of

GAME, OUT = sys.argv[1:3]
P = np.array([[-1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)
to_blender = lambda M: P @ M @ np.linalg.inv(P)
RX90 = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)
WEAPON = "assets/content/weapons/akm/weapon_izhmash_akmn_762x39_container.bundle"
D = "assets/content/items/mods/mounts/"
import json as _json
_items = _json.load(open(GAME + "/SPT_Runtime/SPT_Data/database/templates/items.json"))
_akmn = _items["5a0ec13bfcdbcb00165aa685"]
_filter = next(x for x in _akmn["_props"]["Slots"] if x["_name"] == "mod_mount_000")["_props"]["filters"][0]["Filter"]
MAGS = {t: "assets/content/" + _items[t]["_props"]["Prefab"]["path"].split("assets/content/", 1)[1] for t in _filter}

SKIP = re.compile(r"LOD[1-9]|collider|_simple", re.I)

def parse_obj(text):
    V, VT, F = [], [], []
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            x, y, z = map(float, p[1:4]); V.append((x, -z, y))
        elif p[0] == "vt":
            VT.append(tuple(map(float, p[1:3])))
        elif p[0] == "f":
            F.append([tuple(int(i) - 1 if i else -1 for i in (c.split("/") + ["", ""])[:2]) for c in p[1:]])
    return V, VT, F

g = Game(GAME)
W = g.load(WEAPON)
T = W.transforms()
weapon_pid = next(p for p, t in T.items() if t[0] == "weapon" and "_simple" not in path_of(T, p))
weapon_w = world(T, weapon_pid)
slot = next(np.linalg.inv(weapon_w) @ world(T, p) for p, t in T.items()
            if t[0] == "mod_mount_000" and path_of(T, p).startswith(path_of(T, weapon_pid) + "/"))
frame = slot @ RX90
out = {"objects": [], "points": []}
for label, key in MAGS.items():
    Pp = g.load(key)
    sf = Pp.main
    Tp = Pp.transforms()
    root = next(p for p, t in Tp.items() if t[1] == 0)
    root_w = world(Tp, root)
    seen = set()
    for pid, (name, par, M, go_pid) in Tp.items():
        full = path_of(Tp, pid)
        if SKIP.search(full):
            continue
        if name.startswith("mod_") or name in ("aim_camera", "mod_align"):
            loc = np.linalg.inv(root_w) @ world(Tp, pid)
            out["points"].append({"part": label, "name": name, "matrix": to_blender(frame @ loc).tolist()})
        go = Pp.typetree(sf, go_pid)
        mesh = None
        for c in go["m_Component"]:
            csf, cpid = Pp.deref(sf, c["component"])
            if csf is not None and csf.objects[cpid].type.name == "MeshFilter":
                msf, mpid = Pp.deref(csf, Pp.typetree(csf, cpid)["m_Mesh"])
                if msf is not None:
                    mesh = msf.objects[mpid]
        if mesh is None or mesh.path_id in seen:
            continue
        seen.add(mesh.path_id)
        m = mesh.read()
        V, VT, F = parse_obj(m.export())
        local = np.linalg.inv(root_w) @ world(Tp, pid)
        out["objects"].append({"part": label, "name": name, "mesh": m.m_Name, "matrix": to_blender(frame @ local).tolist(),
                               "verts": [[round(c, 6) for c in v] for v in V], "uvs": [[round(c, 6) for c in t] for t in VT],
                               "faces": [[c[0] for c in f] for f in F], "face_uvs": [[c[1] for c in f] for f in F]})
        print(f"  {label:8} {full:70} {len(V):6} verts")
json.dump(out, open(OUT, "w"))
print(len(out["objects"]), "meshes ->", OUT)
