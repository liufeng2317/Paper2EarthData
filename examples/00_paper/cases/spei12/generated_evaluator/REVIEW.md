# Evaluator review

## Scope and decision rule

`evaluate.py` grades only `spei12.nc`. The evaluation harness does not provide the requested PNG, so the figure is not made a scoring condition. Levels are cumulative: the reported score is the highest level for which every judged criterion at that level and below passes. A missing, unreadable, or structurally incomparable file returns S0 rather than raising an exception.

The central scientific check follows Article Sect. 2.2: form monthly `P - PET`, accumulate 12 months, fit each calendar month separately, and apply a monotone log-logistic-to-normal transform. The reference comparison averages each 10 x 10 group of requested cells to the four 0.5-degree SPEIbase cells and uses January 1981 through December 2021, the common period. The product and the authors' product are compared with SPEIbase on the same coarse cell-months (those finite in all three), so a product that fills the first 11 months is not compared on months the authors left missing.

The independent units are the 164 non-overlapping SPEIbase cell-years stated in `scale.json` (4 cells x 41 years). They are not 1968 independent monthly observations. Thirty pairs are required, as the article did not establish a smaller validation sample. For the method comparison, the 42 non-overlapping years are the independent units. The evaluator reports the actually comparable cell-year count when a product has missing values.

## Criteria and thresholds

### S0 — usable for comparison

- `S0_READABLE`: `spei12.nc` must exist and be readable. Source: Request, Expected Outputs.
- `S0_STRUCTURE`: the named dimensions and coordinate/data variables must exist with sizes 504 x 20 x 20, and `spei12` must have `(time, latitude, longitude)` dimensions. Extra variables or mere formatting errors are left to S1; only structure that prevents comparison causes S0. Source: Request, NetCDF Product.

### S1 — complete requested form

- `S1_NETCDF_FORM`: the file must be an HDF5 NetCDF4 file (`NETCDF4` or the scientifically equivalent `NETCDF4_CLASSIC` used by the organiser rebuild), dimensions must occur exactly in the requested order, there must be exactly the three coordinates and `spei12`, `spei12` must be float32, and its `units` and `long_name` must exactly match the request. Threshold: all conditions.
- `S1_COORDINATES`: coordinate arrays, dtypes and dimensions must equal the supplied input exactly, and `time` must decode (its `units` and `calendar`, default `standard`) to the same 504 instants as the input. Threshold: exact equality. Source: Request, Selection and Quality Rules ("copy ... coordinate arrays and their dtypes"). The request fixes arrays and dtypes, not attribute strings: xarray's usual write gives `units = "days since 1981-01-01"` for the input's `"days since 1981-01-01 00:00:00"`, the same encoding, and a builder may spell the calendar `standard`; both are accepted. Coordinate attributes of latitude and longitude are not required.
- `S1_COVERAGE`: at least 99% of valid-input values from the first complete 12-month window onward must be finite, and invalid input must remain missing. Source: Request, Selection and Quality Rules; chosen threshold. Both A and C have zero failed post-spin-up fits; reviewer-built readings without tail safeguards leave at most 0.05% non-finite (observations outside the fitted log-logistic support give ±inf). The 1% allowance admits isolated numerical fit failures, which the request explicitly permits, without admitting a sparse product. The first 11 months may be missing or finite because the request calls their treatment a construction choice.

### S2 — internally consistent and plausible

- `S2_RANGE`: at most 1% of finite values may have |SPEI| > 8. Source: Article Sect. 2.2 standard-normal transform; chosen numerical-sanity bound, with the same 1% allowance as `S1_COVERAGE`. A and C lie within about -4.19 to 2.98. The request leaves tail safeguards to the builder; without them an observation just inside the fitted support yields an arbitrarily large finite value (the Vicente-Serrano et al. 2010a plotting-position reading reaches 7.38 on this input with nothing beyond 8, by chance), so a single maximum cannot decide. Unit errors still fail: an index in mm or multiplied by 100 has most values beyond 8.
- `S2_WATER_BALANCE`: in at least 95% of cell-calendar-month groups with adequate data, Spearman correlation between output and the 12-month `P - PET` accumulation must be at least 0.99. Source: Article Sect. 2.2. Any fitted continuous CDF is monotone, so estimator and tail choices do not change this ordering. The 5% allowance is for missing or tied float32 tails. This catches reversed balance, missing accumulation, and failure to fit calendar months separately.
- `S2_STANDARDIZATION`: from the first complete 12-month window onward, at least 95% of finite cell-calendar-month groups must have absolute mean <= 0.20 and sample SD in [0.75, 1.35]. Source: Article Sect. 2.2 states mean 0 and SD 1; tolerance measured on reviewer-built readings. For A and C, the worst absolute group mean is about 0.026 and SDs lie in 0.985–1.117. The plotting-position PWM of Vicente-Serrano et al. (2010a), which the article cites for the parameter computation, gives SDs of 1.04–1.58 (99th percentile 1.32 with clipping at 1e-6) and means up to 0.17 on these 41–42-value samples; with the earlier bounds [0.80, 1.20] and 0.10 that correct reading passed only 0.935–0.956 of groups. The first 11 months are excluded because the request leaves their treatment to the builder (partial accumulations, if emitted, are not standardized quantities). An index scaled by 1.5 or 0.7, or left in mm, still fails.

The two S2 sample summaries report 42 independent year blocks and require 30; they are computed over all cell-calendar groups rather than treating 4,800 spatially adjacent groups as independent evidence.

### S3 — author level

- `S3_METHOD_RMSE`: RMSE against kind C must be <= 0.1974 (= 1.25 x 0.1579). Source: the largest RMSE to C among reviewer-built correct readings (plotting-position PWM, F = (i-0.35)/N, tails clipped at 1e-6) plus a 25% allowance. RMSE(A,C) = 0.0289 is not a usable scale: C equals the unbiased-PWM reading, and the plotting-position reading, which the article points to through Vicente-Serrano et al. (2010a), differs from it by 0.150–0.158 over the whole distribution (median |difference| 0.09, not only in the tails).
- `S3_METHOD_PATTERN`: Pearson correlation against C must be >= 0.9965 (= 1 - 1.25 x 0.00280). Source: the largest 1 - r to C among correct readings (same product, r = 0.99720) plus 25%. This is the criterion that separates the method from its misapplications: products that skip calendar-month fitting (pooled months, r = 0.99493), use another distribution family (Pearson III, 0.99578), contaminate the fit with partial first-month sums (0.99569), or leave the distribution out (empirical ranks 0.99016, z-scores 0.98515) all fall below it, as do 11- and 13-month windows and lags. These two criteria jointly check magnitude, spatial/temporal pattern, extremes, and the actual method; agreement with SPEIbase alone cannot substitute for constructing the requested dataset.
- `S3_INDEPENDENT_RMSE`: candidate RMSE against kind B must be no larger than author RMSE plus a 95% cell-year standard-error margin plus 0.0723, the measured excess of the plotting-position PWM reading (fitted on 41 years) over the authors' RMSE. Both RMSEs are taken on the same cell-months. Here author RMSE is 1.061232 and the pass threshold is 1.200178. Source: kind A versus B, 164 cell-years, and reviewer-built readings. Without the reading allowance the threshold (1.127878) lay inside the spread of correct readings (1.1297–1.1335).
- `S3_INDEPENDENT_CORRELATION`: candidate Pearson correlation against B must be at least author correlation minus a 95% delete-one-year jackknife margin. Article Sects. 2.2 and 3.1 use Pearson correlation as the validation measure. Here author correlation is 0.452019 and the threshold is 0.195803 (both on the cell-months the product shares with A and B). The large margin is a measured consequence of one small region and strong SPEI-12 temporal persistence; the stringent A/C method checks prevent this uncertainty allowance from admitting a naive series.
- `REPORT_INDEPENDENT_RMSE` reports the author RMSE but is not a separate decision.

All S3 reference comparisons have 42 method years or up to 164 independent cell-years and require 30.

### S4 — better than the author

- `S4_BETTER_CORRELATION`: candidate correlation with B must exceed author correlation plus the 95% year-jackknife uncertainty. The threshold is 0.708235 here. Source: the article's main Pearson-correlation validation measure, kind A/B, and measured sampling uncertainty. Strict `>` is used because S4 requires improvement by more than uncertainty.

### S5 — clearly better

- `S5_CLEARLY_BETTER_CORRELATION`: correlation with B must exceed the author value plus twice the already 95% jackknife margin; threshold 0.964452. Source: chosen conservative meaning of “clearly”.
- `S5_CLEARLY_BETTER_RMSE`: RMSE against B must be below author RMSE minus twice its 95% cell-year SE; threshold 0.927941. Source: kind A/B and chosen conservative meaning of “every main measure”.
- `S5_MOST_BLOCKS`: the candidate must have lower RMSE than A (beyond 1e-6 numerical noise) in at least 60% of the 164 cell-years. Source: scale requirement “most blocks”; 60% is a chosen threshold that is materially stronger than a bare majority.

## Open readings and legitimate differences

Careful builders can differ in the L-moment/PWM finite-sample convention, inverse-normal approximation, probability clipping at the tails, float precision, and whether the first 11 partial accumulations are emitted or left undefined. The request also explicitly leaves the first-month convention, parameter estimators within established practice, and numerical safeguards open. These choices can change extremes and the first 11 values, but all defensible readings share: 12-month `P - PET` ordering, separate calendar-month standardization, near-zero means and unit SDs, and close agreement with the method reconstruction after spin-up.

Accordingly, the evaluator does not require A's missing mask in the first 11 months, exact A values, its extrema, or byte/layout identity. The spread between correct readings, measured on products built from the task input, sets the S3 tolerance (not the A–C spread, which is narrower than the legitimate estimator difference):

| Reading (built from `task_input`) | RMSE to C | r to C | RMSE to B − author |
|---|---:|---:|---:|
| unbiased PWM (= C), exact or Abramowitz–Stegun inverse normal, float32 or float64 | ≤ 0.0003 | 1.0000 | −0.0006 |
| unbiased PWM, tails clipped 1e-4 / 1e-6 | 0.0011 / 0.0000 | 0.99999 / 1.0000 | −0.0006 |
| unbiased PWM, all months fitted on 1982–2022 (41 values) | 0.0188 | 0.99983 | +0.0020 |
| plotting-position PWM a = 0.44 | 0.0677 | 0.99962 | +0.0293 |
| plotting-position PWM a = 0.35 (VS2010a), no safeguard | 0.1538 | 0.99746 | +0.0691 |
| same, clipped 1e-4 / 1e-6 | 0.1508 / 0.1579 | 0.99779 / 0.99720 | +0.0685 / +0.0695 |
| same, fitted on 41 values | 0.1572 | 0.99737 | +0.0723 |
| first 11 months emitted as partial accumulations (fit unchanged) | as the reading | as the reading | as the reading |

What remains undecidable: the plotting-position reading inflates group SDs by about 13% relative to C (regression slope 1.13), so a correct index rescaled uniformly by up to about 1.2 is indistinguishable from that reading against C and reaches S3; a rescaling by 1.3 fails.

## Evidence limits and ceiling

Kind B supplies 164 cell-year units, so the formal ceiling for the gridded SPEI variable is S5; S4 and S5 have judged criteria. This is an independent drought-index product, not direct rain-gauge, soil-moisture, streamflow, vegetation, or impact observation. Thus “better” means closer to SPEIbase on this one 1-degree East African region and common period. It cannot establish global superiority, hydrological or agricultural impact validity, or source-data provenance. Strong temporal persistence and only four spatial cells make the measured uncertainty large. The evaluator also cannot assess the omitted PNG or the builder's documentation. Those limitations are why no impact or visual criterion is silently inferred.

## Evaluator tests

The author's tests used only supplied inputs/references and temporary products under `output/test_products`:

| Product | Result | Purpose |
|---|---:|---|
| Kind A values rearranged with requested coordinates/dtypes/attributes | S3 (0.6) | Author outcome passes author level |
| Kind C organiser rebuild in requested NetCDF4 form | S3 (0.6) | Reference method passes author level |
| Independently computed unbiased L-moment log-logistic SPEI | S3 (0.6) | First defensible method reading |
| Same construction with probability tails clipped at 1e-4 | S3 (0.6) | Second defensible numerical reading |
| Correct construction multiplied by 1.10 | S2 (0.4) | Internally ordered/standardized enough, but method RMSE 0.09843 exceeds 0.03609 |
| Sign-reversed correct construction | S1 (0.2) | Fails water-balance monotonic direction |
| Constant-zero post-spin-up construction | S1 (0.2) | Fails monotonicity and standardization |
| Missing file | S0 (0) | Returns `MISSING_SPEI12_NC` |
| Plain text named `spei12.nc` | S0 (0) | Returns `UNREADABLE_NETCDF` |

Under the delivered thresholds the 1.10-scaled product reaches S3 (method RMSE 0.0984 <= 0.1974); see the limit above.

The reviewer rebuilt and extended these tests (products built from `task_input` in a scratch folder), with the delivered evaluator:

| Product | Delivered evaluator | Purpose |
|---|---:|---|
| A in request form; C as delivered | S3, S3 | Author outcome and rebuild |
| Unbiased PWM: exact / A–S inverse normal / float32 / clipped 1e-4, 1e-6 / 41-year fit / first 11 months emitted | S3 (all) | Correct readings |
| Plotting-position PWM (VS2010a): no safeguard / A–S / float32 / clipped 1e-4, 1e-6 / 41-year fit / first 11 emitted / a = 0.44, 0.5 | S3 (all) | Correct readings (candidate: S1–S2) |
| Correct product written by xarray (`days since 1981-01-01`; also calendar `standard`) | S3 | Correct encoding (candidate: S0) |
| Months pooled into one fit | S2 | Skips calendar-month fitting |
| Pearson III instead of log-logistic | S2 | Wrong distribution family |
| Partial first-month sums included in the fit | S2 | Contaminated fitting sample |
| Normal z-score; empirical ranks | S2, S2 | Distribution fit left out |
| 11- or 13-month window; 1-month lag; SPEI-3; precipitation only | S1 | Wrong accumulation or balance |
| Sign-reversed correct product; constant zero after spin-up | S1, S1 | Reversed balance; no standardization |
| Window centred instead of trailing | S0 | Coverage fails (last 6 months missing) and pattern fails |
| Scaled by 1.05 / 1.10 / 1.20 | S3 | Within the estimator spread (stated limit) |
| Scaled by 1.30 | S2 | Method RMSE 0.295 |
| Scaled by 100; raw 12-month P−PET in mm | S1, S1 | Range and standardization fail |
| float64 data variable | S0 | Request form |
| Missing file; text file; renamed variable; 492 months; transposed dimensions | S0 | Robustness |
| All-NaN data variable | S0 | Robustness (the first corrected version crashed here on a NaN threshold; fixed) |

A valid-product evaluation takes about 19 seconds. Repeated runs produce identical JSON. The evaluator performs no writes and catches malformed-product exceptions at the reader, the top level and JSON serialization.
