# TWStore evaluation

`evaluate.py` (derived from benchmark `hydrology/twstore_multidecadal_twsa_v04`) selects the NetCDF with variables `twsa` and `twsa_variance` (time, lat, lon; 444 x 360 x 720) and scores cumulatively: 0.2 readable product with valid dimensions, dates, grid, units and ranges; 0.4 valid land coverage (95% land-month tolerance), masks, non-degenerate signal and variance and temporal QC; 0.6 agreement with the authors' global and regional variability and spatial trend; 0.8 against the independent ESA series 1993-2016, correlation up by >= 0.01 and centred RMSE down by >= 2% relative to the author product; 1.0 the same gains in both 1993-2002 and 2011-2016. `uncertainty_proxy` (area-averaged cell variance) is a diagnostic only. Reports, code and figures do not affect the score.

Run from the case directory:

```bash
python evaluation/evaluate.py --output-dir <candidate folder or NetCDF> --reference-dir evaluation/reference
```
