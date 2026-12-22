# BEC evaluation

`evaluate.py` scores a Southern Ocean sea-surface-salinity product (`product.parquet`) cumulatively against the contract and reference data in `reference/`: S1 table structure on the fixed prediction support, S2 paper-scale agreement far from the boundary, S3 agreement with the author product on the whole support (0.6), S4 a significant whole-cruise RMSE gain over the author product against the independent TSG reference (0.8), and S5 a strict gain in the southern boundary zone (1.0). Reports, code and figures do not affect the score. The result also reports MSE, RMSE, MAE and bias against the TSG reference and the author product.

Run from the case directory (`reference/` must hold the reference data; not all of them are distributed in this repository):

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
