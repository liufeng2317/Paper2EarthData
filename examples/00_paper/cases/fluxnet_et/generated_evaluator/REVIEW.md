# Evaluator review

## Decision design

The evaluator grades only `daily_le_prolonged.csv.gz`. The harness description says that figures and reports requested from the builder are not supplied to the evaluator; consequently absence of `method.json`, `solution.py`, and a figure is not treated as product failure. Their contents cannot be verified here.

Levels are cumulative. A failure at S1 yields S0, a failure at S2 yields S1, and so on. All comparisons use exactly the files below `--reference-dir`; no path under the evaluator's development `input/` directory is read. Product input is bounded to 10 MB compressed and 10 MB expanded, decoded as UTF-8, and parsed without executing any product content.

The 7,463 independent tower days form 96 possible site × calendar-year × season groups. Six US-NR1 groups contain fewer than 30 observations and are excluded, exactly reproducing the 90 independent blocks in `scale.json`. “DJF within calendar year” follows the scale's explicit convention: December, January, and February carrying the same calendar-year label. Every S3–S5 comparison therefore has `pairs=90` and the scale's default `required=30`, except `high_flux_noninferior`: top-decile tower days fall in only 48 of the 90 eligible blocks (17 at US-MMS, 16 at US-Ne1, 15 at US-NR1, mostly JJA), so that criterion reports `pairs=48` (still ≥ 30). S2 distribution checks use the 96 complete product/predictor seasonal blocks and the same requirement of 30. Days within a block are never counted as independent replicates.

## Criteria and thresholds

### S0 — usable structure

`core_readable_schema` requires a present, gzip-compressed, UTF-8 CSV with the exact header `site_id,date,le_w_m2`, at least one row, and at least some parseable recognized keys and numeric values. This comes directly from the request. Missing, oversized, non-gzip, undecodable, empty, wrong-header, or wholly incomparable input receives S0 safely.

### S1 — requested form and complete support

- `exact_support_order`: exactly 8,766 unique rows; site order `US-MMS`, `US-Ne1`, `US-NR1`; within each site every date from 2015-01-01 through 2022-12-31 in ascending order; dates exactly `YYYY-MM-DD`. Source: Required product.
- `finite_physical_range`: every `le_w_m2` parses to a finite number in inclusive range [-100, 350] W m-2. Source: Required product.

No missing values are allowed: unlike many reconstruction tasks, the request explicitly requires every value to be finite. Units are fixed by the exact column name and request; a CSV has no separate unit attribute.

### S2 — internal plausibility

- `nondegenerate_variability`: the smallest site-level daily standard deviation must be at least 5 W m-2. Source: the request's “constant or degenerate pattern” prohibition. The article does not give a cutoff; 5 W m-2 is a deliberately low judgement floor relative to a daily flux series.
- `seasonal_cycle`: the smallest, across sites, difference between the largest and smallest monthly-climatology means must be at least 10 W m-2. Source: the request's plausible-seasonal-cycle requirement and article Sect. 4.2.3. The article supplies no threshold; 10 W m-2 is a conservative judgement threshold.
- `radiation_response`: the smallest site-level Pearson correlation with supplied daily `sw_in_w_m2` must be at least 0.30. Source: request and article Sect. 5.2, which identify radiation as a physical driver (though NDVI is most important for daily prolongation). The modest threshold permits vegetation and moisture controls and site differences.
- `no_boundary_clipping`: at most 0.001 of values may equal exactly -100 or 350. Source: request prohibition on clipping. The tolerance allows up to eight coincidental boundary values, avoiding an unjustified exact-zero rule while detecting mass clipping.

The first three are sample summaries and report 96 seasonal blocks with `required=30`. The boundary check is a universal row-wise rule, so its pair fields are null.

### S3 — author-level independent performance

The independent reference is `independent_fluxnet_daily_le.csv.gz` (kind B); the baseline is `author_daily_le.csv.gz` (kind A). Metrics use identical tower-observed days for product and author.

- `independent_rmse_noninferior`: pooled tower RMSE no more than author RMSE × 17.35/16.58. The factor 1.0464 is the measured forward/backward method spread reported in article Sect. 4.2.1, not an identity tolerance.
- `independent_correlation_noninferior`: pooled Pearson CC at least author CC − 0.01. The 0.01 allowance is the article's reported 0.91 versus 0.90 forward/backward spread in Sect. 4.2.1.
- `independent_bias_noninferior`: absolute pooled bias no more than author absolute bias plus 1.64485 times the standard error of the authors' signed seasonal-block biases. Source: article Sects. 3.4 and 4.2.2 and a one-sided 95% sampling allowance computed from kinds A/B.
- `sitewise_rmse_noninferior`: no site's RMSE may exceed its author counterpart by more than 15%.
- `sitewise_correlation_noninferior`: no site's CC may be more than 0.05 below its author counterpart.
- `high_flux_noninferior`: within each site's top observed LE decile, no RMSE may exceed the author counterpart by more than 15%.

The site-wise checks rest on the 90 blocks (26–32 per site). The top-decile check rests on the 48 eligible blocks that contain top-decile days; the candidate reported 90 here, which overstated its support. The last three prevent pooled compensation and test the site patterns and extremes emphasized in article Sects. 4.1.2, 4.2.1, and 4.2.3. The article gives no numeric site/extreme allowance. Fifteen percent RMSE and 0.05 CC are evaluator judgements: wide enough for site-specific hyperparameters, RF randomness, residual-fitting conventions, and the article's reported land-cover variation, but narrow enough to reject a method that omits the predictive relation. Thirteen independent method reconstructions (see the review tests below) remain well inside these allowances.

### S4 — better main error, beyond sampling and method uncertainty

For every eligible seasonal block, the evaluator calculates author MSE minus product MSE. `rmse_significantly_better` requires the mean paired improvement divided by its block standard error to exceed 1.64485, the one-sided 95% normal critical value. Source: scale S4 and kinds A/B. The metric is expressed as a z statistic so heteroskedastic block errors remain paired.

`rmse_better_beyond_method_spread` requires the pooled tower RMSE to be below author RMSE × 16.58/17.35 (a 4.4% improvement; 18.12 W m-2 for the current reference). Source: article Sect. 4.2.1, the same forward/backward spread that S3 tolerates in the opposite direction. The paired z alone is not enough. Its block standard error captures only sampling noise for a fixed pair of series, so negligible but consistent changes are “significant”. Clipping the authors' negatives to 0 (which the request forbids) changes RMSE by 0.003 W m-2 and gives z = +1.94. Rounding the authors' product to two decimals changes it by 0.0001 W m-2 and gives z = −2.05. Correct method builds spread over RMSE 18.78–19.45 W m-2 (author 18.96), so an improvement inside the method spread is not evidence of being better.

### S5 — clearly better across all main measures and most periods

- `correlation_significantly_better`: the paired-block improvement in Fisher-transformed Pearson correlation must have z > 1.64485.
- `correlation_better_beyond_method_spread`: pooled tower CC must exceed author CC + 0.01, the article's forward/backward CC spread (Sect. 4.2.1). It mirrors the S3 allowance and the S4 effect-size requirement for the same reason: the z test alone accepts negligible changes. Correct builds span CC 0.898–0.905 (author 0.903).
- `bias_significantly_better`: the paired-block improvement in absolute block bias must have z > 1.64485.
- `most_blocks_better_all_measures`: the minimum of the RMSE, CC, and absolute-bias block win fractions must be strictly greater than 0.5.

S5 is cumulative, so the S4 RMSE significance check also applies. Thus all three article main measures (Sect. 3.4) must improve significantly, RMSE and CC by more than the article's method spread, and each must improve in a strict majority of independent periods. CV is not treated as a fourth accuracy measure: in the article it describes year-to-year stability of RMSE/CC, and the available eight-year subset is already explicitly stratified into seasonal periods.

## Legitimate readings and non-identity policy

The request explicitly permits any deterministic construction appropriate for the supplied data. Even within the paper's bias-corrected RF, the exact site hyperparameters and seeds are absent; the random 80/20 splits and repeated CV choices are not reproducible from prose; “training prediction” for the residual RF can reasonably mean in-sample RF predictions or out-of-fold predictions; Fig. 3 has an apparent test/gap prediction notation inconsistency; and tree-library numerical conventions differ. Here all training missing ratios are below 1 and all target predictors are complete, so there is no ambiguous target missing-value mask. The request fixes all target dates and requires finite output, leaving no permissible missing values.

For these reasons S3 never requires equality to kind A, its row order, its missing pattern, or its numeric values. Independent tower accuracy is primary. The article's measured forward/backward spread provides the pooled allowance, while site and extreme allowances were checked against two defensible builds.

## Reference limits and ceiling

There is no ceiling below S5. Kind B supplies post-2014 tower measurements that the authors did not use, with 90 independent seasonal blocks spanning all three sites and all eight target years. It can therefore decide whether the delivered outcome is significantly better overall and in most periods.

The reference still cannot establish provenance, absence of target leakage, the declared validation search, fixed seeds, input hash, reproducibility of `solution.py`, or whether values were smoothed or replaced except where their numerical consequences are visible. Outcome criteria also cannot separate every method step whose effect is smaller than the spread between correct readings. A plain RF without the bias-correction RF (RMSE 19.07), a single model pooled over the three sites (19.70), and the authors' product plus N(0, 5 W m-2) noise (19.67) all reach S3. The bias-correction step changes the tower RMSE by less than the in-sample/out-of-bag/out-of-fold residual readings differ from each other (19.20–19.40). It also cannot test the paper's half-hourly gap-filling stage, sites outside the three-site subset, or the 1,303 target days omitted by the tower QC filter. These limitations constrain interpretation to outcome quality on this requested product; they do not prevent S5 because S4/S5 are defined by independent performance of the delivered daily series, which is directly observed on ample support.

## Tests performed

All tests used the same command-line interface as deployment.

| Test product | Construction | Result |
|---|---|---|
| Author, direct copy | Kind A without reordering | S0: correctly rejected because author order differs from the request order |
| Author, reordered | Kind A rearranged to exact requested order | S3; RMSE 18.9605 W m-2, CC 0.90265, absolute bias 2.7443; S4 improvement z = 0 |
| RF reading 1 | Per-site 200-tree RF; paper-style second RF fitted to in-sample RF1 residuals; leaf size 2 | S3; RMSE 19.4010, CC 0.89818; worst site RMSE ratio 1.039; worst top-decile ratio 1.020 |
| RF reading 2 | Per-site 200-tree RF; second RF fitted to five contiguous-fold out-of-fold RF1 residuals; leaf size 5 | S3; RMSE 18.9859, CC 0.90251; worst site RMSE ratio 1.009; worst top-decile ratio 1.0005 |
| Constant product | All 8,766 values set to 20 W m-2 | S1; rejected at S2 for zero variability, zero seasonal amplitude, and no radiation response |
| Independent-observation oracle | Reordered author series with all available kind-B days replaced by tower observations | S5; used only to verify the upper levels are reachable (RMSE/CC/bias z = 12.61/122.07/9.89; all block win fractions 1) |
| One row short | Otherwise parseable product missing its last date | S0 from failed S1 support completeness |
| Non-gzip bytes | File named correctly but containing plain text | S0 with `S0_NOT_GZIP` |
| Missing file | Empty product directory | S0 with `S0_MISSING` |

The two RF builds differ materially in the ambiguous residual-fitting reading, yet both reach author level. The deliberately perfect oracle confirms S4 and S5 are not dead code; it is not presented as a legitimate construction because builders did not receive the independent observations. Syntax compilation and JSON parsing were also checked. End-to-end valid evaluation takes about 10 seconds in the supplied environment, well below two minutes.

### Review tests of the delivered evaluator

The reviewer built 51 products from `input/` and scored each with the candidate evaluator and with this one. Pooled tower RMSE / CC are on the 7,463 shared days; the author is 18.960 / 0.903.

**Correct readings of the method (all S3 with both evaluators).** All are per-site bias-corrected RF trained on every labelled day (article Sect. 3.3.1: all days with missing ratio < 1) unless noted:

| Reading | RMSE | CC | worst site RMSE ratio | worst site CC diff | worst top-decile ratio |
|---|---|---|---|---|---|
| RF2 on in-sample residuals, leaf 1, all features, seeds 0/11/22 | 19.40–19.44 | 0.898 | 1.040–1.047 | −0.026 to −0.033 | 1.011–1.023 |
| in-sample residuals, leaf 5 | 19.45 | 0.898 | 1.048 | −0.034 | 1.019 |
| in-sample residuals, `max_features=sqrt` | 18.93 | 0.903 | 1.006 | −0.011 | 1.039 |
| out-of-bag residuals | 19.27 | 0.900 | 1.032 | −0.015 | 1.023 |
| five contiguous-fold out-of-fold residuals | 19.20 | 0.900 | 1.028 | −0.015 | 1.024 |
| out-of-bag residuals, leaf 5, sqrt | 18.78 | 0.905 | 1.002 | −0.008 | 0.998 |
| rows weighted by 1 − missing ratio | 19.35 | 0.899 | 1.033 | −0.026 | 1.021 |
| hyperparameters by random 10-fold CV (leaf 3, 0.5) | 19.02 | 0.902 | 1.009 | −0.021 | 1.018 |
| hyperparameters by year-blocked 10-fold CV, OOB residuals | 18.88 | 0.904 | 1.006 | −0.012 | 0.996 |
| ExtraTrees / gradient boosting (request allows any construction) | 18.97 / 19.38 | 0.903 / 0.899 | 1.009 / 1.057 | −0.004 / −0.029 | 1.019 / 1.018 |

The legitimate spread is ratio 0.991–1.026 on pooled RMSE, −0.005 to +0.002 on pooled CC, ≤ 1.057 on site RMSE, ≥ −0.034 on site CC and ≤ 1.039 on the top decile. These all lie inside the S3 thresholds (1.046, −0.01, 1.15, −0.05, 1.15). The S2 floors are far below every model-built product, including the rejected ones (site SD ≥ 17.8, seasonal amplitude ≥ 41, SW_IN correlation ≥ 0.52).

**Training only on low-missing-ratio days (S2).** Training on days with missing ratio ≤ 0.5 (two residual readings) or < 0.1 fails `high_flux_noninferior` (top-decile ratio 1.20–1.49). The article fixes the training rule (all days with missing ratio < 1), so these are departures from it, not open readings. The loss is real: the US-MMS top-decile error is worse than the author's in 8 of 8 years (paired yearly z ≈ 10), with a systematic additional underestimation of about 7 W m-2.

**Degraded and naive products.** Results with this evaluator:

- S2: day-of-year climatology, linear regression, BC-RF without NDVI, BC-RF without SW_IN, author lagged 1 or 30 days, 7/15/31-day running means, sites swapped, +4 W m-2 offset, ×1.1 scaling, and +N(0, 10) noise.
- S3: +N(0, 5) noise, plain RF, pooled RF. These are within the legitimate spread; see Reference limits.
- S3 (was S4 with the candidate): the author with negatives clipped to 0.

**Format and malformed input.** A BOM, CRLF line endings, quoted fields and two-decimal rounding all keep the author's S3. S0 with a reason for: a missing file, a directory in place of the file, plain text, an empty gzip, a wrong header, Latin-1 bytes, slash dates, one row short, and a NaN value.

**Oracles (S4/S5 reachable).** Moving the author's product toward the tower observations gives the following: a 5 % shrink gives S4 (RMSE 18.01, CC 0.912, so CC is not beyond the 0.01 spread); 10 % and 30 % shrinks and full replacement give S5.

**Runtime and determinism.** One evaluation takes about 11 s, and two runs give byte-identical output.
