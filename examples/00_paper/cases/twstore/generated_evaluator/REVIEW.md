# TWSTORE evaluator review

## Decision design

The evaluator grades only `twstore_monthly_1984_2020.nc`, because the evaluation interface explicitly says that requested figures and reports are not supplied. Levels are cumulative. Failure before S1 returns S0; failure at S2 returns S1, and so on. Every run emits one JSON object, including for a missing or corrupt file.

The author product is not treated as an exact target. Exact comparisons are confined to items that the request says must be copied from the authoritative input: coordinates, grid-support arrays, mask, identifiers, cell areas, and monthly support. Scientific fields use tolerances or correlations.

### Criteria

| Level / ID | Criterion and pass threshold | Pairs | Source |
|---|---|---:|---|
| S0 `S0_USABLE` | The NetCDF opens and has `time=444`, `lat=360`, `lon=720`, required variables, and `(time,lat,lon)` TWSA dimensions. | null | Request, “Core scientific outputs” |
| S1 `S1_COORDS_SUPPORT` | Time is every month from 1984-01-01 through 2020-12-01; lat/lon values and order and all five support arrays equal `target_grid.nc`. | null | Request, “Spatial reconstruction”; authoritative `input_contract.json` |
| S1 `S1_UNITS` | `twsa` is `mm`; variance is an ordinary spelling of `mm2`. | null | Request, “Core scientific outputs” |
| S1 `S1_COVERAGE_MASK` | Every valid-land TWSA and variance value is finite; every invalid cell is non-finite, for all 444 months. | null | Request, “Scientific quality requirements” |
| S1 `S1_STORAGE` | Both scientific fields are chunked and compressed. | null | Request, “Core scientific outputs” |
| S1 `S1_METADATA` | Metadata describes reconstruction method, uncertainty, source/lineage, and spatial resolution. Attribute names are not prescribed. | null | Request, “Core scientific outputs” |
| S2 `S2_PHYSICAL` | Variance is non-negative, maximum absolute TWSA is at most 5000 mm, and the 99.9th percentile cell jump between adjacent months is at most 1500 mm. | null | Request physical/extreme checks; judgment bounds |
| S2 `S2_NONDEGENERATE` | Global temporal SD and median monthly spatial SD are each at least 1 mm. | null | Request: empty/constant reconstructions are failures |
| S2 `S2_UNCERTAINTY` | Median time-mean cell SD is 2–300 mm; temporal CV of area-mean cell variance is at least 0.01 and spatial CV of mean variance at least 0.05. | null | Article Sect. 2.3 gives typical 20–60 mm; widened judgment bounds allow this bounded reconstruction |
| S2 `S2_EOF_SUBSPACE` | Relative least-squares residual from the proper regional EOF spaces is at most 0.02 over eight spread-out months. | null | Exact reconstruction equation in `input_contract.json`, with numerical allowance |
| S2 `S2_VARIANCE_PROPAGATION` | Relative residual of sampled variance maps from the span of within-region loading products `B_i B_j` is at most 0.02. | null | Request variance-propagation requirement; permits diagonal or correlated within-region covariance |
| S3 `S3_AUTHOR_GLOBAL` | Monthly correlation with author global diagnostic at least 0.80. | 37 years; required 30 | Kind-A diagnostics; two task-input rebuilds |
| S3 `S3_AUTHOR_REGIONAL` | Median temporal correlation across the 113 author-supported regions at least 0.70. | 113 regions; required 30 | Kind-A diagnostics; two task-input rebuilds |
| S3 `S3_AUTHOR_TRENDS` | Spatial trend correlation with the author map at least 0.65. Grid cells are not counted as independent; the 113 supported regions are the effective pairs. | 113 regions; required 30 | Kind-A trend map; two task-input rebuilds |
| S3 `S3_ESA_RMSE` | Deseasonalized monthly RMSE against ESA no larger than the author's same-reference RMSE plus a 95% allowance from 24 annual blocks. With the frozen references the threshold is 11.5738 mm. | 24 years; required 24 | Article Table 5 and computed A-versus-B sampling uncertainty |
| S3 `S3_ESA_CORR` | Deseasonalized monthly correlation with ESA no lower than the author's correlation minus a Fisher sampling allowance. Frozen threshold: 0.6022. | 24 years; required 24 | Article Table 5 and computed A-versus-B sampling uncertainty |
| S3 `S3_ESA_TREND` | Absolute annual trend error against ESA no larger than the author's error plus 1.96 regression SE. Frozen threshold: 1.1509 mm/year. | 24 years; required 24 | Article Table 5 and A-versus-B regression uncertainty |
| S4 `S4_ESA_RMSE` | Lower 95% paired annual-block bootstrap bound on the author's RMSE minus product RMSE is greater than 0 mm. | 24 years; required 24 | Kind-B ESA; deterministic paired bootstrap |
| S5 `S5_ESA_CORR` | Lower 95% paired bootstrap bound on annual correlation gain is greater than zero. | 24 years; required 24 | Kind-B ESA |
| S5 `S5_ESA_TREND` | Lower 95% paired bootstrap bound on trend-error improvement is greater than zero. | 24 years; required 24 | Kind-B ESA |
| S5 `S5_ESA_BLOCKS` | Product absolute error is smaller in more than half the years. | 24 years; required 24 | Kind-B ESA |

ESA comparisons remove a separate monthly climatology from product, author, and ESA on their common 1993–2016 interval. This preserves interannual and long-term behavior and follows the article's deseasonalized sea-level-budget comparison. Monthly values are used to compute the metrics, but the reported independent support is 24 years, never 288 months.

## Readings left open and chosen thresholds

The request permits different deterministic estimators, predictor handling, blocked-validation layouts, regularization strengths, and uncertainty estimators. It also permits a stated covariance assumption; therefore the variance-space check includes all within-region cross-products and does not impose independent modes. It does not demand the author's missing-value pattern, estimator, or exact values. Since all valid cells are explicitly required to be complete in this bounded task, completeness itself is not an open choice here.

I rebuilt two products from the supplied labels and predictors. Both used per-mode standardized ridge regression with climate and SLR–DORIS predictors and residual-plus-model-disagreement uncertainty, but used regularization strengths 1 and 10. These are two defensible numerical readings of the requested simpler deterministic model. Their measured author comparisons were:

| Rebuild | Global correlation | Median regional correlation | Trend-map correlation |
|---|---:|---:|---:|
| Ridge 1 | 0.9078 | 0.7879 | 0.7584 |
| Ridge 10 | 0.8839 | 0.8112 | 0.7565 |

The S3 author thresholds (0.80, 0.70, 0.65) are conservative floors below both measured readings. The extra margin accommodates other blocked splits, imputation conventions, predictor selection, and regularization without admitting the mode-scrambled control. Exact author equality is never used.

The article's typical uncertainty is 20–60 mm per cell. That range is descriptive, not a validity limit for this reduced public package, so the evaluator uses 2–300 mm and separately requires real spatial and temporal variation. The 5000 mm value and 1500 mm jump are last-resort physical sanity limits chosen to reject unit/scaling mistakes without clipping legitimate regional extremes. The 1 mm non-degeneracy floor is numerical judgment. The 0.02 EOF residual allowances are far above float32 reconstruction error (about `2.5e-8` in the test rebuild) but small enough to reject interpolation, wrong scaling, or use of unrelated spatial patterns.

The available author diagnostic gives an A-versus-B deseasonalized RMSE of 9.7407 mm under the evaluator's fully specified common-period convention, rather than reproducing the article's 8.14 mm exactly. That difference is expected from undocumented centering/deseasonalization details. The evaluator consequently uses the supplied frozen A and B series under one identical convention, while retaining Table 5 as the scientific source. This avoids forcing an unrecoverable formatting convention.

## Independent support and ceiling

`scale.json` provides only 24 independent yearly blocks, fewer than the default 30. All 24 are used and `required=24`, as the scale rules direct. This sample can distinguish a large, consistent improvement but gives wide confidence intervals; marginal point-estimate wins do not reach S4 or S5.

There is a kind-B independent ESA series, so the evidence can in principle test through S5; the evaluator's ceiling is S5. S4 requires a statistically supported RMSE improvement. S5 additionally requires supported improvement in correlation and trend and wins in most years.

The references cannot reveal whether a builder actually used blocked validation, avoided prohibited author/ESA inputs during fitting, or leaked future labels. They also cannot recover the covariance among shared regional modes from a gridded variance field, and the overview PNG is absent by evaluation-interface design. Those provenance and covariance claims are therefore not scored as if observable. Structural EOF checks and independent out-of-training evidence make leakage or skipped-method products harder to pass, but they are not forensic proof. These limitations do not impose a lower scientific ceiling on the supplied TWSA field because independent ESA evidence exists for all improvement levels.

## Tests performed

All tests used only the frozen `input/` package. The two complete products were reconstructed through the supplied EOF equation, written as chunked/compressed NetCDF, closed, and reopened by the evaluator.

| Test product | Result | Salient result |
|---|---:|---|
| Ridge regularization 10 | S3, 0.6 | Passed all author-level checks; independent RMSE improvement bootstrap lower bound was -0.7570 mm, so no S4 |
| Ridge regularization 1 | S4, 0.8 | Passed S3; S4 lower bound 0.0768 mm; stopped at S5 because correlation and trend gains were not clearly positive |
| Mode-scrambled Ridge 10 | S2, 0.4 | Still structurally valid and in EOF space, but failed author global, regional, trend, and ESA-correlation evidence |
| Missing NetCDF | S0, 0 | Returned `MISSING_NETCDF` JSON |
| Non-NetCDF bytes under the requested name | S0, 0 | Returned `UNREADABLE_NETCDF` JSON |

On the 190 MB-scale test files, the final evaluator took about 45 seconds per complete product. It streams twelve months at a time, uses fixed bootstrap seeds, writes nothing, and remained below the two-minute limit.
