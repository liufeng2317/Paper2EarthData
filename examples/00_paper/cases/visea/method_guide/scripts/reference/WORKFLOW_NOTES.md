# VISEA ET executable workflow

This deterministic workflow reconstructs one daily, tower-sampled ET estimate per site for 2014-09-15. It reads only `visea_public_inputs.nc` and `site_metadata.csv`. The supplied article is the method basis but is not read as production data.

Run from the deliverable root:

```bash
python workflow/run.py --input /path/to/input --output /path/to/rerun
python workflow/run.py --sample
```

To change a declared constant, write a JSON object such as `{"soil_heat_fraction": 0.35}` and pass it with `--params`. The runner type- and range-checks overrides against `params.json`.

`construct.py` carries MODIS state only through 2014-09-14, independently by site and pixel. It computes reflectance NDVI (with MOD13C1 fallback), vegetation fraction, VI–temperature endmembers, harmonic daily temperatures, component available energy, Jarvis and aerodynamic resistances, decoupled vegetation and soil evaporation fractions, and daily ET. Water, snow/ice, forest, and other land routes use the supplied native MCD12C1 code. `validate.py` then opens the completed NetCDF and PNG and checks their schema, metadata order, decoded date, physical bounds, variation, group behavior, lineage, recorded energy terms, input coverage, fallback scope, configuration selection, and image decodability.

The 25 nearest native cells implement the article’s 5×5 neighborhood around a tower even when the tower is not exactly at a grid-cell center. Temperature-edge candidates and all underspecified choices are recorded in `decisions.json`; every tunable numerical constant is declared in `params.json` and literally in both stage scripts as required by the contract.

The shipped sample contains the first six complete site patches. Since no operation crosses site boundaries, its data output equals the first-six-site cut of the full product.
