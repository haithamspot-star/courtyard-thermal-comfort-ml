"""Pick the key designs from the optimisation runs and write the design lists for all verification runs.
Run after phase A:  python ml/phaseB_build.py
"""
import itertools, json, os, sys
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator")); sys.path.insert(0, os.path.join(ROOT, "ml"))
import staff_courtyard_gen as sg
import water_use as wu

NAMES = [v[0] for v in sg.VARIABLES]
RUNS = os.path.join(ROOT, "ml", "runs"); os.makedirs(RUNS, exist_ok=True)

cand = pd.read_csv(os.path.join(ROOT, "ml", "opt", "candidates.csv")).merge(pd.read_csv(os.path.join(ROOT, "ml", "opt", "candidates_sim.csv")), on="id")
opt = cand.sort_values("utci_mean").iloc[0]
site = sg.load_site()
opt_p = {n: (int(opt[n]) if k == "cat" else float(opt[n])) for n, lo, hi, k in sg.VARIABLES}
opt_w = wu.water_use(sg.generate(opt_p, site))

fr = pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "pareto_for_sim.csv")).merge(pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "pareto_sim.csv")), on="id")
fr = fr.sort_values("water_m3").reset_index(drop=True)
# non-dominated after re-simulation (simulated UTCI, exact water use)
keep = []
for i, r in fr.iterrows():
    dom = ((fr.utci_mean <= r.utci_mean) & (fr.water_m3 <= r.water_m3) & ((fr.utci_mean < r.utci_mean) | (fr.water_m3 < r.water_m3))).any()
    keep.append(not dom)
nd = fr[keep].reset_index(drop=True)
x = (nd.water_m3 - nd.water_m3.min()) / (np.ptp(nd.water_m3) or 1)
y = (nd.utci_mean - nd.utci_mean.min()) / (np.ptp(nd.utci_mean) or 1)
x0, y0, x1, y1 = x.iloc[0], y.iloc[0], x.iloc[-1], y.iloc[-1]
line = y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1)
knee = nd.iloc[int(np.argmax(line - y))]
nowater, coolest = nd.iloc[0], nd.sort_values("utci_mean").iloc[0]

def params(r):
    return {n: (int(r[n]) if k == "cat" else float(r[n])) for n, lo, hi, k in sg.VARIABLES}

roles = {"optimum": dict(params(opt_p and pd.Series(opt_p)), id="opt", water=opt_w, utci=float(opt.utci_mean)),
         "knee": dict(params(knee), id="knee", water=float(knee.water_m3), utci=float(knee.utci_mean)),
         "nowater": dict(params(nowater), id="front0", water=float(nowater.water_m3), utci=float(nowater.utci_mean)),
         "coolest": dict(params(coolest), id="front_cool", water=float(coolest.water_m3), utci=float(coolest.utci_mean))}
json.dump({"roles": roles, "front_resimulated": fr[["id", "utci_pred", "utci_mean", "water_m3"]].to_dict("records"),
           "nondominated_ids": [int(i) for i in nd.id]}, open(os.path.join(RUNS, "roles.json"), "w"), indent=1)
print(json.dumps({k: {"id": v["id"], "utci": round(v["utci"], 3), "water": round(v["water"], 1)} for k, v in roles.items()}))

# ---- Shapley: 6 measures of the optimum, 64 on/off combinations
M = ["parking_canopy", "paving_albedo", "grass", "water", "pergolas", "trees"]
rows = []
for mask in itertools.product([0, 1], repeat=6):
    on = dict(zip(M, mask)); p = dict(opt_p)
    p["parking_shade"] = 1
    p["paving_albedo"] = opt_p["paving_albedo"] if on["paving_albedo"] else 0.12
    p["grass_cover"] = opt_p["grass_cover"] if on["grass"] else 0.0
    p["water_cover"] = opt_p["water_cover"] if on["water"] else 0.0
    p["shade_cover"] = opt_p["shade_cover"] if on["pergolas"] else 0.0
    p["tree_cover"] = opt_p["tree_cover"] if on["trees"] else 0.0
    r = dict(p); r["id"] = "sh_" + "".join(map(str, mask)); r["no_park_shade"] = 0 if on["parking_canopy"] else 1
    rows.append(r)
pd.DataFrame(rows)[["id", "no_park_shade"] + NAMES].to_csv(os.path.join(RUNS, "shapley.csv"), index=False)

# ---- sensitivity (existing site, optimum, compromise) and year runs
dl = lambda r: dict(r, **{k: r[k] for k in NAMES})
sens = [{"id": "baseline"}, dict(roles["optimum"], id="opt"), dict(roles["knee"], id="knee")]
json.dump([{k: v for k, v in s.items() if k not in ("water", "utci")} for s in sens], open(os.path.join(RUNS, "sens_designs3.json"), "w"))
yr = [{"id": "baseline"}] + [{k: v for k, v in roles[n].items() if k not in ("water", "utci")} for n in ("nowater", "knee", "optimum", "coolest")]
json.dump(yr, open(os.path.join(RUNS, "year_designs.json"), "w"))

# ---- grass counterfactual: the compromise design's water spent on turf instead of trees
k = dict(params(pd.Series(roles["knee"])))
target = roles["knee"]["water"]
lo, hi = 0.0, 0.60
for _ in range(40):
    mid = (lo + hi) / 2
    q = dict(k, tree_cover=0.0, grass_cover=mid)
    w = wu.water_use(sg.generate(q, site))
    lo, hi = (mid, hi) if w < target else (lo, mid)
gcov = round((lo + hi) / 2, 3)
q = dict(k, tree_cover=0.0, grass_cover=gcov)
wq = wu.water_use(sg.generate(q, site))
json.dump([dict(q, id="cf_grass")], open(os.path.join(RUNS, "cf_grass.json"), "w"))
print("counterfactual grass cover", gcov, "water", round(wq, 1), "target", round(target, 1))

kn2 = {n_: roles['knee'][n_] for n_ in NAMES}
json.dump([dict(kn2, id='alb_%s' % a_, paving_albedo=a_) for a_ in (0.12, 0.20, 0.30, 0.40)], open(os.path.join(RUNS, 'knee_albedo.json'), 'w'))

kn2 = {n_: roles['knee'][n_] for n_ in NAMES}
json.dump([dict(kn2, id='alb_%s' % a_, paving_albedo=a_) for a_ in (0.12, 0.20, 0.30, 0.40)], open(os.path.join(RUNS, 'knee_albedo.json'), 'w'))
