"""Daily FAO-56 Penman-Monteith reference evapotranspiration from the EPW file -> ml/et0_monthly.json.
Run with the Ladybug Python:  lbpy -I ml/et0_epw.py
"""
import json, math, os, sys
from collections import defaultdict
from ladybug.epw import EPW

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
e = EPW(os.path.join(ROOT, "weather", "EGY_IK_Alexandria-Nozha.Intl.AP.623180_TMYx.2009-2023.epw"))
lat, z = e.location.latitude, e.location.elevation
dts = e.dry_bulb_temperature.datetimes
T, RH = e.dry_bulb_temperature.values, e.relative_humidity.values
U10, GH = e.wind_speed.values, e.global_horizontal_radiation.values
PR = e.liquid_precipitation_depth.values


def es(t):
    return 0.6108 * math.exp(17.27 * t / (t + 237.3))


P = 101.3 * ((293.0 - 0.0065 * z) / 293.0) ** 5.26
gam = 0.000665 * P
days = defaultdict(list)
for i, d in enumerate(dts):
    days[(d.month, d.day)].append(i)
et0_m, p_m, daily = defaultdict(float), defaultdict(float), []
for (m, dd), idx in sorted(days.items()):
    t = [T[i] for i in idx]
    tmax, tmin, tm = max(t), min(t), 0.5 * (max(t) + min(t))
    esd = 0.5 * (es(tmax) + es(tmin))
    ea = sum(RH[i] / 100.0 * es(T[i]) for i in idx) / len(idx)
    u2 = sum(U10[i] for i in idx) / len(idx) * 4.87 / math.log(67.8 * 10 - 5.42)
    rs = sum(GH[i] for i in idx) * 0.0036
    J = dts[idx[0]].doy
    phi = math.radians(lat)
    dr = 1 + 0.033 * math.cos(2 * math.pi * J / 365)
    dl = 0.409 * math.sin(2 * math.pi * J / 365 - 1.39)
    ws = math.acos(max(-1, min(1, -math.tan(phi) * math.tan(dl))))
    ra = 24 * 60 / math.pi * 0.0820 * dr * (ws * math.sin(phi) * math.sin(dl) + math.cos(phi) * math.cos(dl) * math.sin(ws))
    rso = (0.75 + 2e-5 * z) * ra
    rns = 0.77 * rs
    rnl = 4.903e-9 * 0.5 * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) * (0.34 - 0.14 * math.sqrt(ea)) * \
        (1.35 * min(1.0, rs / rso) - 0.35)
    rn = rns - rnl
    delta = 4098 * es(tm) / (tm + 237.3) ** 2
    et0 = (0.408 * delta * rn + gam * 900 / (tm + 273) * u2 * (esd - ea)) / (delta + gam * (1 + 0.34 * u2))
    et0 = max(0.0, et0)
    et0_m[m] += et0
    p_m[m] += sum(PR[i] for i in idx)
    daily.append(et0)
out = {"et0_mm": [round(et0_m[m], 2) for m in range(1, 13)], "rain_mm": [round(p_m[m], 2) for m in range(1, 13)],
       "et0_year": round(sum(et0_m.values()), 1), "rain_year": round(sum(p_m.values()), 1)}
json.dump(out, open(os.path.join(ROOT, "ml", "et0_monthly.json"), "w"), indent=1)
print(json.dumps(out))
