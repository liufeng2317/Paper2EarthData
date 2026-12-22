# Global SPEI-12 evaluation

`evaluate.py` scores `spei12.nc`, the bounded deterministic reconstruction specified by the task. 0.6 (reproduction passed): the scientific structure passes (NetCDF4, variables, dimension order, coordinates, units and dtypes, finite mask, range, non-degeneracy) and either every finite value agrees with the Public-A formula reference within 8 x float32 eps x max(1, |reference|), or the graded agreement holds: support inside the reference, coverage >= 0.95, correlation >= 0.9999 and RMSE <= 1e-3 on the common support (`exact_reference_match` tells the two apart). 0: structure or reconstruction fails. null: reference data or evaluator infrastructure unavailable. 0.8 and 1.0 are not assessed for this fixed-input, fixed-formula task. Comparisons with the author product and SPEIbase are diagnostics only. `--accept-published-method` also accepts a match to the reconstruction with the PWM estimator of the cited method paper.

Run from the case directory:

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
