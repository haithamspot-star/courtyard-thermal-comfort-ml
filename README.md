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
