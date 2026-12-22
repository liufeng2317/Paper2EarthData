# VISEA evaluation

`evaluate.py` (with `core.py`; benchmark case `hydrology/visea_nrt_et_v03`) scores `visea_et.nc` at 68 stations on 2014-09-15. 0.2: readable NetCDF with the stations in order, date, coordinates, IGBP classes and units; text attributes, reports, code and figures are not gates. 0.4: 68 finite ET values in [0, 15] mm/d, standard deviation >= 0.05, at least 10 distinct values at four decimals and P90 - P10 >= 0.25. 0.6: MAE against the station observations at most the author product's MAE + 0.2 mm/d. 0.8: RMSE improved by at least 0.02 and MAE by at least 0.01 mm/d over the author product. 1.0: in addition both errors improved by at least 0.005 in every vegetation and geographic group.

Run from the case directory:

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
