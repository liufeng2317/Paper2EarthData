# Checklist

The reviewed evaluator, checked by domain experts against `paper2earthdata/evaluation/templates/CHECKLIST.md`, with the two corrections the check required. Tests on the Paper2EarthData case's product (`paper2earthdata evaluator test output/evaluator --base ../01_paper2earthdata_case/product`): C1–C4 pass (score 0.6, S3), C5 not declared.

| Item | Outcome |
| --- | --- |
| A criterion rejects every real product | No. As written, S2 rejected the Paper2EarthData case's product (score 0.4: positive SWE required on every snow day, also before the first increase above τ); the review relaxed it (`FINDINGS.md`, change 1) and the product scores 0.6. |
| A threshold set at the value measured on one product | No product thresholds. S3 and S5 are the errors of the two rebuilds in `reference/` (kind `rebuild`) against the held-out observations, with a margin of 0.5 mm for the precision the task allows; S4 is their midpoint. These are reference levels; S3 leaves no further room for a reading less accurate than the authors' method, which is what author level means in the task. |
| Class labels or names in the evaluator's own wording | Not applicable (no classes); columns are those named by the task. |
| File reader | Columns by name, missing observations skipped, gzip and any decimal spelling accepted. |
| A criterion added or tightened by the review rejects a correct reading | No: the review relaxed S2, re-derived S4 and the margins, removed diagnostics and fixed the reader. |
| Author level on a suitable reference, independent reference dense enough | The author level is the article's method rebuilt on the task's input, judged on held-out snow-pillow SWE; strong perturbations fall below it (C3). **Corrected:** the report counted the 5,065 daily pairs as independent pairs and `evaluator.json` declared C5 on them (minimum 5,000). Daily SWE is autocorrelated; the independent units are the 14 held-out snow years, too few for C5. The count is now reported as `daily_pairs` beside `snow_years`, and C5 is not declared. |
| The report shows reference values | No: the review removed bias and NSE, from which the observations' mean and variance could be recovered (`FINDINGS.md`, change 4); the report gives the product's own errors and counts only. |
| C1–C5 pass, including the same data written differently | C1–C4 pass. **Corrected:** `evaluator.json` gave `rewrites` as an object and listed `column_order`, although the task fixes the columns; it is now the list `["float_format"]`. |
