"""Sensitivity of the results to the assumed (non-standard) physical parameters.

Re-simulates the existing site and the optimised design with one parameter of staff_physics.py changed at a time
and writes ml/runs/physics_sensitivity.csv (case, id, utci_mean, ...).
Run with any Python 3 (it starts the Ladybug Python for the simulations):  python ml/physics_sensitivity.py
"""
import csv, json, os, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, "ml", "runs")
LB_PY = os.path.join(os.path.expanduser("~"), "ladybug_tools", "python", "python.exe")
CASES = [("reference", ""),
         ("wall temperature: air + 2 K (ref. + 4 K)", "WALL_DT=2"),
         ("wall temperature: air + 8 K", "WALL_DT=8"),
         ("ground loss coefficient 22 W/m²K (ref. 30): hotter ground", "GROUND_H=22"),
         ("ground loss coefficient 40 W/m²K: cooler ground", "GROUND_H=40"),
         ("shaded hard ground: air + 0 K (ref. + 3 K)", "GROUND_SHADE_DT=0"),
         ("shaded hard ground: air + 6 K", "GROUND_SHADE_DT=6"),
         ("grass warming 20 % of dry ground (ref. 35 %)", "GRASS_FACTOR=0.2"),
         ("grass warming 60 % of dry ground", "GRASS_FACTOR=0.6"),
         ("asphalt albedo 0.05 (ref. 0.12)", "ALB_ASPHALT=0.05"),
         ("asphalt albedo 0.20", "ALB_ASPHALT=0.20"),
         ("tree crowns transmit 5 % (ref. opaque)", "TREE_TRANSMISSIVITY=0.05"),
         ("tree crowns transmit 15 %", "TREE_TRANSMISSIVITY=0.15"),
         ("wind profile: suburban site (a = 0.22, δ = 370 m)", "SITE_EXPONENT=0.22,SITE_BL=370"),
         ("wind at the person halved (sheltered)", "UTCI_WIND_FACTOR=0.75"),
         ("body absorptivity 0.57 (light clothing)", "BODY_ABSORPTIVITY=0.57"),
         ("body absorptivity 0.84 (dark clothing)", "BODY_ABSORPTIVITY=0.84")]

key = list(csv.DictReader(open(os.path.join(RUNS, "key.csv"))))
opt = [r for r in key if r["id"] == "optimised"][0]
designs = os.path.join(RUNS, "sens_designs.json")
json.dump([{"id": "baseline"}, opt], open(designs, "w"))
rows = []
for n, (label, ov) in enumerate(CASES):
    out = os.path.join(RUNS, "_sens_%02d.csv" % n)
    if os.path.exists(out):
        os.remove(out)
    cmd = [LB_PY, "-I", os.path.join(ROOT, "simulation", "sim_staff.py"), "--designs", designs, "--out", out, "--workers", "2"]
    if ov:
        cmd += ["--set", ov]
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL)
    for r in csv.DictReader(open(out)):
        r["case"], r["override"] = label, ov
        rows.append(r)
    os.remove(out)
    b = [r for r in rows if r["case"] == label]
    print("%-58s existing %.2f  optimised %.2f  improvement %.2f" % (
        label, float(b[0]["utci_mean"]) if b[0]["id"] == "baseline" else float(b[1]["utci_mean"]),
        float(b[1]["utci_mean"]) if b[1]["id"] == "optimised" else float(b[0]["utci_mean"]),
        abs(float(b[0]["utci_mean"]) - float(b[1]["utci_mean"]))), flush=True)
with open(os.path.join(RUNS, "physics_sensitivity.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["case", "override"] + [k for k in rows[0] if k not in ("case", "override")])
    w.writeheader()
    w.writerows(rows)
print("saved", os.path.join(RUNS, "physics_sensitivity.csv"))
