"""Copy built bundles (FPV drone, PTRD, ...) into the repo and the installed Tweakbox mod, and merge their manifest into both bundles.json.
Refuses while the game or the SPT server is running (the server hashes bundles at start; a running game keeps old ones).
Usage: python deploy_bundles.py <build_dir>   (the <out_dir> of build_ptrd.py / tools/fpv/build_fpv.py; reads every
<build_dir>/bundles_*.json manifest it finds)"""
import glob, json, os, shutil, subprocess, sys

ROOTS = ["/mnt/storage/Code/Tweakbox", "/mnt/nvme1tb/SPT/SPT_Runtime/user/mods/Tweakbox"]

def main():
    build = sys.argv[1]
    for name, pat in (("game", ["-x", "EscapeFromTarko"]), ("SPT server", ["-f", "SPT.Server.Linux$"])):
        if subprocess.run(["pgrep", *pat], capture_output=True).returncode == 0:
            sys.exit(f"refusing to deploy: the {name} is running")
    new = [e for f in sorted(glob.glob(os.path.join(build, "bundles_*.json"))) for e in json.load(open(f))["manifest"]]
    keys = {e["key"] for e in new}
    for root in ROOTS:
        for e in new:
            dst = os.path.join(root, "bundles", e["key"])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(build, "bundles", e["key"]), dst)
        p = os.path.join(root, "bundles.json")
        d = json.load(open(p))
        d["manifest"] = [e for e in d["manifest"] if e["key"] not in keys] + new
        json.dump(d, open(p, "w"), indent=2)
        print(f"{root}: {len(new)} bundles copied, {len(d['manifest'])} manifest entries")

if __name__ == "__main__":
    main()
