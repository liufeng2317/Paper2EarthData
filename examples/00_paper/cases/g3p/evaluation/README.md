# G3P groundwater evaluation

`evaluate.py` recomputes the article's Eq. (1), GWSA = TWS - SWS - SWE - RZSM - Glacier, from the supplied filtered components under `data/input/G3P_v1.12/` (mm on the official 0.5 degree grid) and judges the candidate against this difference R on the official product's 225 months, matched by year-month. After the structure check (grid 360 x 720, 225- or 258-month axis from 2002-04 to 2023-09, units mm, finite values) three gates follow: G1 coverage, finite on at least 99% of the official product's finite cell-months; G2 formula, RMSE to R at most 0.01 mm after removing each cell's time mean; G3 own construction, on the cells where R and the official product differ by more than 5 mm RMS the candidate is closer to R than to the official product (a copy of, or a fit to, the official product fails here).

Score: 0.6 (S3) when the structure check and G1-G3 pass, 0.4 (S2) when only the structure check passes, 0.0 (S0) otherwise; a missing input or an evaluator error is `blocked` with a null score. 0.6 is the ceiling, as the product is fixed by its inputs. The comparison with the official product is reported under `official_product_comparison` and the gate values under `formula_gates`; in-situ wells are a bounded sanity check that never changes the score.

Run from the case directory, in an environment with `xarray` and a NetCDF backend:

```bash
python evaluation/evaluate.py --candidate <candidate NetCDF>
```
