"""V1: compare the batch simulator with the Grasshopper (Ladybug components) run, point by point.
Inputs: simulation/validation/dump_final/pts_B_default.npz (batch, --step 2) and gh_B_final.json (run_v1_gh.py).
Output: simulation/validation/v1_final.json and a printed summary. Differences are batch minus Grasshopper."""
import json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
b = np.load(os.path.join(HERE, "dump_final", "pts_B_default.npz"))
g = json.load(open(os.path.join(HERE, "gh_B_final.json")))
key = lambda x, y: (int(round(x * 10)), int(round(y * 10)))
gi = dict((key(x, y), i) for i, (x, y) in enumerate(zip(g["x"], g["y"])))
idx = [gi.get(key(x, y)) for x, y in zip(b["x"], b["y"])]
ok = np.array([i is not None for i in idx])
gidx = np.array([i for i in idx if i is not None])
res = {"n_batch": int(len(b["x"])), "n_gh": len(g["x"]), "n_matched": int(ok.sum())}
for name, bk, gk in (("day", "utci_day", "day"), ("h14", "utci_14", "h14"), ("svf", "svf", "svf"), ("sun", "sun", "sun")):
    bv, gv = np.asarray(b[bk], float)[ok], np.asarray(g[gk], float)[gidx]
    d = bv - gv
    res[name] = {"mae": float(np.abs(d).mean()), "bias": float(d.mean()), "max_abs": float(np.abs(d).max()),
                 "r": float(np.corrcoef(bv, gv)[0, 1]), "mean_batch": float(bv.mean()), "mean_gh": float(gv.mean()),
                 "share_within_0.1": float((np.abs(d) <= 0.1).mean())}
json.dump(res, open(os.path.join(HERE, "v1_final.json"), "w"), indent=1)
print(json.dumps(res, indent=1))
