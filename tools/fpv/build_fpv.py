"""FPV drone bundle for Tweakbox's drone strikes - the RK 62 / PTRD method (no Unity): a copy of a game bundle with our meshes
and textures swapped in. Base: the static PK bipod bundle (a self-contained prefab with three LOD0+LOD1 mesh parts, one
material set): its base mesh carries the drone body, its left / right leg meshes the two prop types. The client
(Client/FpvDrones.cs) loads the prefab, keeps the body and puts copies of the props on the four motors.
Meshes come from tools/fpv/fpv_export_unity.py (drone-local Unity space / prop-hub space, used as they are).
Usage: python build_fpv.py <game_dir> <mesh_dir> <out_dir>"""
import json, os, sys

GAME, MESH_DIR, OUT = sys.argv[1:4]
sys.argv = sys.argv[:4]
sys.path.insert(0, "/mnt/storage/Code/Tweakbox/tools/rk62")
import build_rk62_v2 as rk                                          # noqa: E402

rk.NEWDIR = "assets/content/items/mods/tweakbox_fpv/"
rk.MAX_TEX = {"fpv": 2048}
TEX = os.path.expanduser("~/Downloads/TarkovMods/FPV/textures/FPV_drone_")
BASE = "assets/content/items/mods/bipods/bipod_pkm_zid_pk_std.bundle"
STEM = "bipod_pkm_zid_pk_std"
lods = lambda part, npz: {f"{STEM}{part}_LOD0": npz, f"{STEM}{part}_LOD1": npz}

SPEC = dict(set=[BASE], tex=TEX, attach=None,
            meshes={**lods("", "FPV_body"), **lods("_right", "FPV_prop_CW"), **lods("_left", "FPV_prop_CCW"),
                    **lods("_lock", None), f"{STEM}_axis_LOD0": None})

def main():
    manifest = json.load(open(os.path.join(rk.SA, "Windows.json")))
    # meshes are already in the space they are shown in: no attach chain, no frames
    rk.to_local = lambda frame, pos, nrm: (pos, nrm / ((nrm ** 2).sum(1, keepdims=True) ** 0.5))
    rk.root_frame = lambda attach, moves_of=None: __import__("numpy").eye(4)
    rk.PARTS = {"fpv_drone": SPEC}
    entries = rk.build("fpv_drone", SPEC, manifest)
    json.dump({"manifest": entries}, open(os.path.join(OUT, "bundles_fpv.json"), "w"), indent=2)
    print("wrote bundles_fpv.json:", len(entries), "bundle(s)")

if __name__ == "__main__":
    main()
