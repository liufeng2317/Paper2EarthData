# ENGPS evaluation

`evaluate.py` scores the integrated water-vapour product (`engps_iwv_product.csv`) with the station-balanced cumulative stages of the ENGPS benchmark; only the CSV is a scoring input. Public-support coverage is graded: at least 95% overall and at every station is needed to reach S3; a candidate with 95% to below 100% coverage that passes S3 is capped at 0.4, an exact key match can reach 0.6; S4 and above require gains over the author product against the independent IGRA and ISD observations. A row is legal when an observed five-minute record exists at that time inside the input window (`reference/raw_window_support.csv.gz`). `absolute_metrics` reports MSE, RMSE, MAE and bias against the author product and the two independent supports. `reference/evaluator/` holds the benchmark's reference evaluator, whose files are hash-checked by the contract.

Run from the case directory (`reference/` must hold the reference data; not all of them are distributed in this repository):

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
