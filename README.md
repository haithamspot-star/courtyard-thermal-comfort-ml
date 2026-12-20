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
The simulation, surrogate and single-objective optimisation files in this repository come from an earlier run (existing site 34.71 °C; optimised design 32.52 °C; surrogate test R² 0.986). The numbers reported in the manuscript (existing site 34.11 °C; comfort-only optimum 32.02 °C; compromise design 32.23 °C at 1,488 m³/yr; surrogate test R² 0.983) come from the final run, whose two-objective NSGA-II and landscape water-use scripts and outputs will be added here before submission. Until then, the results files in this repository do not reproduce the manuscript's reported values.
