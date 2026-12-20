"""Collect every number quoted in the manuscript from the result files -> ml/numbers.json (+ printed summary).
Usage: python ml/analyse_staff.py
"""
import itertools, json, math, os, sys
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator")); sys.path.insert(0, os.path.join(ROOT, "ml"))
import staff_courtyard_gen as sg
import water_use as wu

R = os.path.join(ROOT, "ml", "runs")
N = {}
d = pd.read_csv(os.path.join(ROOT, "simulation", "dataset_staff.csv"))
base = pd.read_csv(os.path.join(ROOT, "simulation", "results_baseline.csv")).iloc[0]
b = float(base.utci_mean)
N["existing"] = {k: (float(base[k]) if base[k] == base[k] else None) for k in base.index if k != "id"}
nph = 12616 * 11
N["existing"]["pointhours_ge38"] = round(float(base.pct_ph_ge38) / 100 * nph)
N["existing"]["hours_ge38_per_point"] = float(base.pct_ph_ge38) / 100 * 11
N["existing"]["area_ge38_at14_m2"] = float(base.pct_pts_ge38_14) / 100 * 12616
u = d.utci_mean
N["space"] = {"min": u.min(), "max": u.max(), "median": u.median(), "red_min": b - u.max(), "red_max": b - u.min(),
              "pct38_min": d.pct_ph_ge38.min(), "pct38_max": d.pct_ph_ge38.max(),
              "n_all_cooler": int((u < b).sum())}
sp = {}
for v in ["tree_cover", "paving_albedo", "grass_cover", "shade_cover", "water_cover", "tree_radius", "parking_pos"]:
    r, p = spearmanr(d[v], u); sp[v] = (round(float(r), 3), float(p))
N["spearman"] = sp
N["canopy_minus_trees"] = float(d[d.parking_shade == 0].utci_mean.mean() - d[d.parking_shade == 1].utci_mean.mean())
for fs in ("design", "design_layout"):
    N["model_" + fs] = json.load(open(os.path.join(ROOT, "ml", fs, "results_utci_mean.json")))

# ---- optimum + candidates
cand = pd.read_csv(os.path.join(ROOT, "ml", "opt", "candidates.csv")).merge(pd.read_csv(os.path.join(ROOT, "ml", "opt", "candidates_sim.csv")), on="id")
cand = cand.sort_values("utci_mean")
N["cand"] = {"best": cand.utci_mean.min(), "worst40": cand.utci_mean.max(), "mae": float((cand.utci_pred - cand.utci_mean).abs().mean()),
             "bias": float((cand.utci_pred - cand.utci_mean).mean()), "best_sampled": u.min()}
hist = pd.read_csv(os.path.join(ROOT, "ml", "opt", "history.csv"))
N["ga"] = {"evaluated": int(hist.evaluations.iloc[-1]), "gen70_gap": float(hist.best.iloc[69] - hist.best.iloc[-1]),
           "last10_improve": float(hist.best.iloc[-11] - hist.best.iloc[-1])}
roles = json.load(open(os.path.join(R, "roles.json")))
N["roles"] = roles["roles"]
site = sg.load_site()
NAMES = [v[0] for v in sg.VARIABLES]
def realised(p):
    g = sg.generate(p, site); m = g["metrics"]; ag, at, aw = wu.areas(g)
    m = dict(m); m.update(water=wu.water_use(g), a_tree=at, a_grass=ag, a_water=aw, n_pergola_cells=sum(1 for c in g["canopies"] if c[2] == "pergola"),
                           n_park_canopy=sum(1 for c in g["canopies"] if c[2] == "parking"))
    return m
N["realised"] = {k: realised({n: v[n] for n in NAMES}) for k, v in roles["roles"].items()}

# ---- Table 1/3: full-simulation rows for key designs
ref = pd.read_csv(os.path.join(R, "sens_ref.csv")).set_index("id")
N["table1"] = {k: ref.loc[k].to_dict() for k in ("opt", "knee")}
ks = pd.read_csv(os.path.join(R, "key_sim.csv")).set_index("id")
N["key_sim"] = {k: ks.loc[k].to_dict() for k in ks.index}
fr = pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "pareto_for_sim.csv")).merge(pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "pareto_sim.csv")), on="id")
N["front_sim"] = fr.to_dict("records")
N["front_stats"] = {"mae": float((fr.utci_pred - fr.utci_mean).abs().mean()), "n_cooler_than_pred": int((fr.utci_mean < fr.utci_pred).sum()),
                    "n_nondominated": len(roles["nondominated_ids"])}
nh = pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "history.csv"))
arch = pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "archive.csv")); pf = pd.read_csv(os.path.join(ROOT, "ml", "nsga2", "pareto.csv"))
N["nsga2"] = {"evaluated": int(len(arch)), "front": int(len(pf)), "hv_growth_pct": float((nh.hypervolume.iloc[-1] / nh.hypervolume.iloc[0] - 1) * 100),
              "hv_last20_change_pct": float((nh.hypervolume.iloc[-1] / nh.hypervolume.iloc[-21] - 1) * 100),
              "front_water_max": float(pf.water_m3.max())}
sw = [wu.water_use(sg.generate({n: int(r[n]) if k == "cat" else float(r[n]) for n, lo, hi, k in sg.VARIABLES}, site)) for _, r in d.iterrows()]
N["sample_water"] = {"min": min(sw), "max": max(sw), "median": float(np.median(sw))}
d["water"] = sw
N["median_design_water"] = float(d.iloc[(d.utci_mean - u.median()).abs().argsort().iloc[0]].water)

# ---- Shapley
sh = pd.read_csv(os.path.join(R, "shapley_sim.csv")).set_index("id")
M = ["parking_canopy", "paving_albedo", "grass", "water", "pergolas", "trees"]
v = {m: float(sh.loc["sh_" + "".join(map(str, m))].utci_mean) for m in itertools.product([0, 1], repeat=6)}
f = lambda S: v[(0,) * 6] - v[tuple(1 if i in S else 0 for i in range(6))]
n = 6; phi = []; alone = []; last = []
for i in range(n):
    tot = 0.0
    for r in range(n):
        for S in itertools.combinations([j for j in range(n) if j != i], r):
            tot += math.factorial(r) * math.factorial(n - r - 1) / math.factorial(n) * (f(set(S) | {i}) - f(set(S)))
    phi.append(tot); alone.append(f({i})); last.append(f(set(range(n))) - f(set(range(n)) - {i}))
tot = f(set(range(n)))
N["shapley"] = {"total": tot, "all_off_equals_existing": abs(v[(0,) * 6] - b) < 1e-4,
                "measures": {M[i]: {"shapley": phi[i], "pct": phi[i] / tot * 100, "alone": alone[i], "added_last": last[i]} for i in range(n)}}
st = pd.read_csv(os.path.join(R, "steps_sim.csv")).set_index("id")
N["steps"] = {k: float(st.loc[k].utci_mean) for k in ("S0", "S1", "S2", "S3", "S4", "S5")}

# ---- local reductions (Table S4)
def local(design):
    A, B = np.load(os.path.join(ROOT, "simulation", "maps", "pts_baseline.npz"), allow_pickle=True), \
        np.load(os.path.join(ROOT, "simulation", "maps", "pts_%s.npz" % design), allow_pickle=True)
    dd = A["utci_day"] - B["utci_day"]; d14 = A["utci_14"] - B["utci_14"]
    UD = A["U"].astype(float) - B["U"].astype(float)
    hr = UD.mean(1); k = np.unravel_index(np.argmax(UD), UD.shape)
    return {"mean": dd.mean(), "peak_hour": int(np.argmax(hr)) + 8, "peak_hour_val": hr.max(), "median": np.median(dd),
            "p90_of_gain": np.percentile(dd, 90), "best_point": dd.max(), "p90_gain_14": np.percentile(d14, 90),
            "best_point_hour": UD.max(), "best_hour": int(k[1]) + 8, "best_xy": (float(A["x"][k[0]]), float(A["y"][k[0]])),
            "from_to": (float(A["U"][k]), float(B["U"][k])), "gt3_pct": float((dd > 3).mean() * 100), "gt4_pct": float((dd > 4).mean() * 100),
            "pct38": (float((A["U"] >= 38).mean() * 100), float((B["U"] >= 38).mean() * 100)),
            "area38_14": (float((A["utci_14"] >= 38).mean() * 100), float((B["utci_14"] >= 38).mean() * 100)),
            "sun_frac": (float(A["sun"].mean()), float(B["sun"].mean()))}
N["local"] = {"opt": local("opt"), "knee": local("knee")}
Bd = np.load(os.path.join(ROOT, "simulation", "maps", "pts_knee.npz"), allow_pickle=True)
kinds = Bd["kind"]; N["knee_ped_park"] = {"ped": float(Bd["U"][:, kinds != "parking"].mean()), "park": float(Bd["U"][:, kinds == "parking"].mean())}

# ---- sensitivity
cases = ["s01_facade_air", "s02_facade_alb015", "s03_H36", "s04_H48", "s05_shade_m14", "s06_shade_p04", "s07_grass0", "s08_grass06", "s09_asph005",
         "s10_asph020", "s11_tau005", "s12_tau015", "s13_suburban", "s14_wind_half", "s15_abs057", "s16_abs084"]
sens = {"ref": {k: float(ref.loc[k].utci_mean) for k in ("baseline", "opt", "knee")}}
for c in cases:
    t = pd.read_csv(os.path.join(R, c + ".csv")).set_index("id")
    sens[c] = {k: float(t.loc[k].utci_mean) for k in ("baseline", "opt", "knee")}
N["sens"] = sens
cf1 = pd.read_csv(os.path.join(R, "cf1.csv")).iloc[0].utci_mean; cf2 = pd.read_csv(os.path.join(R, "cf2.csv")).iloc[0].utci_mean
cfd = json.load(open(os.path.join(R, "cf_grass.json")))[0]
N["counterfactual"] = {"grass_cover": cfd["grass_cover"], "water": wu.water_use(sg.generate({n_: cfd[n_] for n_ in NAMES}, site)),
                       "cf1": float(cf1), "cf2": float(cf2), "knee": float(ref.loc["knee"].utci_mean),
                       "d1": float(cf1 - ref.loc["knee"].utci_mean), "d2": float(cf2 - ref.loc["knee"].utci_mean)}
# albedo test for the compromise design (Discussion): 0.20/0.30/0.40 vs 0.12
kn = {k: roles["roles"]["knee"][k] for k in NAMES}
json.dump([dict(kn, id="alb_%s" % a, paving_albedo=a) for a in (0.12, 0.20, 0.30, 0.40)], open(os.path.join(R, "knee_albedo.json"), "w"))

# ---- year
YF = os.path.join(R, "year.csv")
if os.path.exists(YF) and os.path.exists(os.path.join(R, "year_done.flag")):
    y = pd.read_csv(os.path.join(R, "year.csv"))
    piv = y.pivot_table(index=["month", "day"], columns="id", values="utci_mean").reset_index()
    N["year_cols"] = list(piv.columns)
    ex = piv["baseline"]; kneec = piv["knee"]; optc = piv["opt"]
    hot = piv.iloc[int(ex.idxmax())]
    ydf = y.pivot_table(index=["month", "day"], columns="id", values=["utci_mean", "pct_ph_ge38", "air_max", "ghi_kwh"])
    def row(m, dd):
        r = {}
        for idn in ("baseline", "front0", "knee", "opt", "front_cool"):
            r[idn] = (float(ydf.loc[(m, dd)][("utci_mean", idn)]), float(ydf.loc[(m, dd)][("pct_ph_ge38", idn)]))
        r["air_max"] = float(ydf.loc[(m, dd)][("air_max", "baseline")]); r["ghi"] = float(ydf.loc[(m, dd)][("ghi_kwh", "baseline")])
        return r
    red = ex - kneec
    hotd = (int(hot.month), int(hot.day)); redd = piv.iloc[int(red.idxmax())]
    s32 = piv[ex >= 32]; r32 = (s32.baseline - s32.knee); b32 = s32.iloc[int(r32.argmax())]
    summer = piv[piv.month.isin([6, 7, 8, 9])]; rs = summer.baseline - summer.knee
    N["year"] = {"hot_day": hotd, "hot_row": row(*hotd), "design_day": row(7, 15),
                 "max_red_day": (int(redd.month), int(redd.day)), "max_red_row": row(int(redd.month), int(redd.day)),
                 "n_days_ex_ge32": int(len(s32)), "max_red_ge32_day": (int(b32.month), int(b32.day)), "max_red_ge32_row": row(int(b32.month), int(b32.day)),
                 "summer_mean_red": float(rs.mean()), "summer_red_min": float(rs.min()), "summer_red_max": float(rs.max()),
                 "knee_days_ge32": int((kneec >= 32).sum()), "opt_days_ge32": int((optc >= 32).sum()),
                 "order_holds_every_day": bool(((piv.baseline > piv.front0) & (piv.front0 > piv.knee) & (piv.knee > piv.opt)).all()),
                 "hot_red_knee": float(hot.baseline - hot.knee), "hot_red_opt": float(hot.baseline - hot.opt),
                 "maxred_knee": float(red.max()), "maxred_opt": float((ex - optc).max())}

def clean(o):
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return round(float(o), 4)
    if isinstance(o, (np.integer,)): return int(o)
    return o
json.dump(clean(N), open(os.path.join(ROOT, "ml", "numbers.json"), "w"), indent=1)
print(json.dumps(clean(N), indent=1)[:200000])
