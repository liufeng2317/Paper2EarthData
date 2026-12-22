# GC-Net extension evaluation

The same evaluator as `examples/00_paper/cases/gcnet/evaluation/`, used with the reference of the extension.

`evaluate.py` scores the hourly multi-station product (`gcnet_hourly.csv` or `gcnet_multistation_hourly.csv`; both present is ambiguous and refused) with the scientific stages and thresholds of the GC-Net benchmark, implemented in `base.py`; reports and figures are not scored. S1 (0.2): fixed hourly support, columns, keys and basic range, validity and variability checks. S2 (0.4): every station variable reaches the basic agreement with the expert product. S3 (0.6): strict expert agreement and coverage, RMSE, bias and correlation against the external references at EGRIP, Swiss Camp and DYE2 (wind direction with circular errors). S4 (0.8): positive RMSE gains for DYE2 2016 temperature and wind direction with a positive one-sided monthly block-bootstrap lower bound. S5 (1.0): S4 plus further gains at GITS 2018. MAE against the independent observations is reported under `independent_mae` and does not change the score.

Run from the case directory (`reference/` must hold the reference data; not all of them are distributed in this repository):

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
