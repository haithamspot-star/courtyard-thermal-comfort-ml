# Courtyard landscape retrofit: Ladybug UTCI simulation, XGBoost surrogate and optimisation (Smouha, Alexandria)

Code and data supporting the manuscript on ML-enhanced generative design of courtyard landscape for outdoor thermal comfort (Teaching Staff Housing compound, Smouha, Alexandria, Egypt).

## Layout
- `generator/` parametric courtyard generator and sampler (10 design variables)
- `simulation/` Ladybug Tools UTCI simulation, physics module, Grasshopper definition, results and maps
- `ml/` XGBoost surrogate training, TreeSHAP, optimiser, trained models, run outputs
- `site_data/staff_housing/` site geometry, Rhino model, site-fetch scripts
- `weather/` Alexandria (Nozha) TMYx EPW and .stat

## Software
Rhino 8 with Grasshopper; Ladybug Tools 1.10 (Python 3.10). Surrogate and optimisation: Python 3.14, XGBoost 3.4.1, NumPy 2.5.4, pandas 3.1.0, SciPy 1.18.1.

## Licence
MIT (code). Weather file: Climate.OneBuilding.Org TMYx, see its terms.

## Status of this repository
This repository holds the final run that the manuscript reports (existing site 34.11 °C; comfort-only optimum 32.02 °C with 2,865 m³/yr; compromise design 32.09 °C with 1,870 m³/yr; surrogate test R² 0.983). The scripts were run in this order:

1. `ml/make_runs_staff.py`, `simulation/sim_staff.py`: simulate the 1,200 designs (`simulation/dataset_staff.csv`) and the existing site.
2. `ml/train_staff.py`, `ml/optimise_staff.py`: XGBoost surrogate, SHAP and the comfort-only genetic algorithm.
3. `ml/et0_epw.py`, `ml/water_use.py`: FAO-56 Penman-Monteith ET0 from the EPW (1,605 mm/yr) and the landscape water-use model (Eq. 3).
4. `ml/nsga2_staff.py`: NSGA-II (population 100, 100 generations, seed 2026); outputs in `ml/nsga2/`.
5. `ml/phaseB_build.py` and `simulation/sim_staff.py`, `simulation/sim_year.py`: re-simulation of the front, Shapley decomposition, sensitivity cases, grass counterfactual and the 365-day runs; outputs in `ml/runs/`.
6. `ml/analyse_staff.py`: writes `ml/numbers.json`, which holds every number quoted in the manuscript.

Code checks: `ml/nsga2_staff.py` and `ml/water_use.py` were checked line by line against the Methods and Eq. 3 of the paper (SBX index 15 with probability 0.9, polynomial mutation index 20 with probability 1/10 per gene, integer genes rounded down, binary tournament on rank and crowding distance, (mu + lambda) survival, population 100 for 100 generations, seed 2026, hypervolume reference 35 C and 12,000 m3; monthly FAO-56 ET0, effective rain max(0, 0.6P - 10), efficiencies 0.75 and 0.90, crowns over turf counted once). V1 (Grasshopper with the standard Ladybug components vs the batch simulator) was re-run with the final parameter file: `simulation/gh/run_v1_gh.py` (in Rhino 8) and `sim_staff.py --designs simulation/validation/designs_abc.json --ids B_default --step 2 --dump simulation/validation/dump_final`, compared by `simulation/validation/compare_v1.py`; the summary is `simulation/validation/v1_final.json` (3,151 points, mean absolute difference 0.007 C). The per-point outputs are not stored; the scripts regenerate them. The saved `Staff_Courtyard_Designer.gh` still holds the earlier code in its script boxes; `run_v1_gh.py` loads the current files into them. The weather file in `weather/` comes from climate.onebuilding.org and keeps the terms of its source, which are separate from this repository's MIT licence.

Site geometry: building footprints were traced from Google Maps building outlines at zoom 20 and checked on Google satellite imagery (`site_data/staff_housing/trace_google.py`); the Google images are not redistributed. The site boundary is the OpenStreetMap outline (`osm_staff_housing.json`, way 742815118); `staff_z19_georef.json` is the zoom-19 frame in which all site coordinates are measured.
