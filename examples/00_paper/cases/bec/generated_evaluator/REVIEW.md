# Evaluator review: Southern Ocean SSS correction

## Decision design

The evaluator treats the requested file as a calibration product, not as an attempt
to reproduce upstream SMOS retrieval. The supplied `author_sss` is the uncorrected
satellite predictor, ship salinity is the calibration target, and method choice is
explicitly open. Consequently, equality with the published field is neither
required nor rewarded. The independent TSG values at the prediction queries decide
S3–S5.

The 2,610 TSG points are correlated samples along six ship tracks. Following
`scale.json`, `validation_epoch` is treated as the independent cruise unit. Metrics
are first calculated within each cruise and then averaged with equal cruise weight;
the point-rich cruises therefore cannot dominate. All six available independent
units are used, so `required=6` for the overall comparisons. Only four cruises have
offshore (`hard_southern_boundary_proxy=false`) samples, so the offshore-spread
criterion reports `pairs=required=4`. This is less than the usual 30 because six
cruises (four offshore) are all the subset provides. It can distinguish the large
effects in this case but gives imprecise inference and weak geographic
generalisation.

For a reference metric with cruise values \(m_i\), the author threshold uses the
mean and its cruise-level standard error
`SD(m_i, ddof=1)/sqrt(n)`. S3 permits one such standard error above the author;
clear improvement requires one below. This is deterministic and measures sampling
uncertainty at the independent-unit scale rather than pretending that 2,610 track
points are independent.

## Criteria and thresholds

### S0 / S1 — usable, complete interchange product

- The named Parquet file must exist and be readable. Source: request, “Required
  product”. A missing or unreadable file is S0.
- Columns must be exactly `query_id, corrected_sss_psu`, in that order. Source:
  request, “Required product”.
- There must be exactly 2,610 rows. Source: request, “Required product”.
- Query identifiers must be non-missing, unique, and exactly match the prediction
  support in its source order. Source: request, “Preserve query identifiers and
  their order”. This uses kind E input, not the author outcome.
- `corrected_sss_psu` must be `float64` and every value finite. Source: request,
  “Required product” and “Construction requirements”.

Failure of any interchange check leaves the score at S0 because the product has not
reached S1. Reference files are also guarded: a deployment with unreadable
references emits S0 JSON rather than a traceback.

### S2 — physical and internal plausibility

- Every value must be in `[20, 40]` PSU (fraction in range = 1). Source: the
  request's explicit broad physical range.
- Product population standard deviation must be at least 0.05 PSU. Source: request,
  “retain reasonable spatial and temporal variation”. The value is evaluator
  judgement: it rejects constants and nearly constant fields while remaining far
  below the variation in either tested defensible construction.
- Product population standard deviation must be at most 3.0 PSU. Source: article
  Sect. 1, which identifies low Southern Ocean SSS variability. The deliberately
  broad ceiling is evaluator judgement and does not impose the author's exact
  variance.
- The 99th percentile of `abs(corrected_sss_psu - author_sss)` must be at most
  5 PSU. Source: request, “detect ... unstable extrapolation”. This judgement
  threshold is deliberately much wider than normal calibration corrections but
  catches wholesale unit/sign failures without requiring an author-like field.
- At most 0.5% of values may equal exactly 20 or 40 PSU. Source: request, “Do not
  hide failures by clipping”. The 0.5% numerical allowance avoids interpreting a
  handful of legitimate exact values as clipping.

These are exhaustive row-level rules, not sample estimates, so `pairs` and
`required` are null below S3.

### S3 — author level

All three comparisons must pass:

| Metric (equal-weight mean over cruises) | Author mean | Author SE | S3 maximum |
|---|---:|---:|---:|
| Within-cruise RMSE (PSU), 6 cruises | 1.021398 | 0.238934 | 1.260332 |
| Absolute within-cruise bias (PSU), 6 cruises | 0.469169 | 0.115677 | 0.584846 |
| Offshore within-cruise error SD (PSU), 4 cruises | 0.159798 | 0.020273 | 0.25 (article) |

RMSE and bias are the article Sect. 3.2.2 validation statistics applied at the
independent cruise scale; their thresholds are author performance plus one
cruise-level SE.

Offshore spread follows the article abstract, Sect. 3.3.2 and the Conclusions,
which give a TSG standard deviation of about 0.25 beyond 100–150 km from the ice
edge. That stated number is the threshold. (Review change: the threshold was the
subset author value plus one SE, 0.180.) Open choices move the offshore error SD of
a correct product by several hundredths of a PSU on either side of the author's
0.160:

- Regression, tree and kNN corrections give 0.120–0.166.
- Bias-table corrections in the article's own style give 0.164–0.208. These are
  satellite-minus-ship offsets binned by latitude (0.5–10°), by latitude × month
  as in Table 1 (0.25–5°), by uncertainty decile, or by grid cell with shrinkage.

Every bias-table correction lowers RMSE and bias below the author's, yet 18 of them
exceeded 0.180 and were held at S2. Two near-perfect synthetic products, the TSG
plus 0.2 PSU noise (RMSE 0.20), were also held at S2 (offshore SD 0.194 and
0.198). The article's 0.25 is a pooled SD; within-cruise SDs are no larger than
pooled ones, so applying it within cruises is at least as strict as the article's
own validation. The published outcome (0.160) and every correct reading built in
review (maximum 0.208) reach S3.

### S4 — better on the main measure

Cruise-balanced RMSE must be no more than `1.021398 - 0.238934 = 0.782464 PSU`.
Source: scale S4 and the paired subset's author metric minus one cruise-level SE.
This is improvement beyond the estimated uncertainty, not merely a numerically
smaller error.

### S5 — clearly better on every main measure and most blocks

S4 is cumulative, and all of the following must additionally pass:

- Cruise-balanced absolute bias <= `0.469169 - 0.115677 = 0.353492 PSU`.
- Offshore cruise-balanced error SD <= `0.159798 - 0.020273 = 0.139525 PSU`.
- At least four of the six cruises must have RMSE at least 5% below the author
  RMSE for that same cruise.

The first two thresholds are the kind-A/kind-B author statistics minus one
cruise-level SE. The four-of-six rule is the literal “most blocks” requirement in
the scale. Five percent is an evaluator-chosen practical margin so floating-point
noise or a negligible win does not count as block improvement.

## Open readings and non-requirements

Several careful constructions are possible. A builder may model observed salinity
directly or model the observation-minus-satellite residual; use a linear,
regularised nonlinear, tree, or other deterministic regressor; choose different
covariate subsets and encodings; and choose different group-aware folds,
regularisation strengths, robust losses, or extrapolation safeguards. The request
fixes neither an estimator nor hyperparameters. Identifiers may not be predictors,
but this cannot be inferred from the two-column result alone. No criterion requires
an exact author mask, ordering beyond the request's explicit query order, exact
author values, a particular correction sign at every point, or a particular model.

There are no permissible missing predictions: unlike the article's upstream map
filtering, this request explicitly demands one finite value for every supplied
query and says to apply the chosen model once to every row. The article describes
larger errors inside roughly 100–150 km of ice/coast boundaries rather than a
single mandatory correction there. The reference supplies a hard southern-boundary
proxy, not physical distance; it is used only to define the shared offshore spread
check. Overall RMSE and bias retain all boundary rows.

The article's ~0.25 PSU TSG SD is the operative S3 offshore threshold (see S3). The
subset author value plus one SE (0.180) was tried and rejected because it fails
correct bias-table corrections. The kind-A file is exactly equal to the
supplied `author_sss` at these queries, so an A-versus-E agreement check would add no
method evidence and is intentionally omitted.

## Ceiling and limitations

The formal ceiling is S5 because kind-B independent TSG observations cover every
query and six cruise blocks permit direct author/product comparisons, including a
majority-of-blocks test. There is therefore a judged criterion at every level.

The evidence cannot establish global Southern Ocean skill, winter skill, other
years, performance away from these tracks, the article's monthly/interannual map
dynamics, leakage-free model selection, use of group-aware cross-validation, or
whether identifiers were secretly used. Reports and diagnostics are not supplied
to the evaluator. These limitations make an S5 score mean clearly superior on this
fixed independent subset only. With just six cruises, uncertainty estimates are
coarse; the evaluator makes that visible through `pairs` and `required` rather than
inflating support with along-track points.

The authors' product is the uncorrected satellite field, and that field has large
errors near the southern boundary (cruise-balanced RMSE 1.02). Any product that
pulls values towards typical ship salinities therefore beats it against the TSG,
whether or not the product uses the satellite. The reference data cannot tell a
satellite correction from a statistical prediction that ignores the satellite.
Some products built in review show this:

- A latitude climatology of the calibration ship salinities reaches S4.
- A random forest on position and season only (no satellite value) reaches S5.
- A ridge correction with its values shuffled across rows reaches S4 (RMSE 0.396,
  offshore SD 0.221). With the earlier 0.180 offshore threshold it stopped at S2,
  but only by a margin of 0.04.

The candidate caught the shuffled ridge only by chance. A shuffled low-variance
correction (shuffled OLS on the satellite value: RMSE 0.378, offshore SD 0.168)
already reached S4 with the candidate's 0.180 threshold.

Three other checks were tried to separate such products from correct ones:

- The median offshore correlation with the authors' product. Correct readings give
  0.64–1.0 and shuffled products about 0.03. But a lower bound taken from the
  TSG's own correlation with the authors' product (0.263) rejects the TSG plus
  0.1–0.2 PSU noise in 2–73% of draws.
- Along-track roughness relative to the satellite field. Correct in-range readings
  give up to 1.18× the satellite's roughness. Shuffled products give 0.42–1.50×,
  depending on their spread.
- A tighter offshore SD. Correct bias tables reach 0.208 against 0.221 for the
  shuffled ridge, and 0.168 for the shuffled OLS.

Each check either rejects some correct product or misses some shuffled ones, so
none is used. Products that keep
almost no variation (SD below 0.05), over-correct wildly (99th percentile correction
above 5 PSU), leave the physical range, or misalign the correction along the track
(offshore SD 0.50) are still rejected.

## Tests performed

Tests ran offline with temporary product directories and the exact command-line
interface. All processes exited successfully and emitted one parseable JSON object.

| Test product | Construction | Key cruise-balanced metrics (RMSE, abs bias, offshore SD) | Result |
|---|---|---|---|
| Published field | kind-A values rearranged to the required two columns | 1.0214, 0.4692, 0.1598 | S3 (0.6) |
| Ridge | standardized eight permitted numeric predictors, ridge alpha 10, fit on all calibration rows | 0.3524, 0.2089, 0.1330 | S5 (1.0) |
| Polynomial ridge | degree-2 expansion of the same predictors, standardized ridge alpha 100 | 0.3230, 0.1819, 0.1319 | S5 (1.0) |
| Constant | 34 PSU on every query | variation deliberately removed | S1 (0.2) |
| Offset degradation | published field plus 2 PSU | creates values beyond the required physical range | S1 (0.2) |
| Malformed file | non-Parquet bytes under the required name | unreadable | S0 (0.0) |
| Missing file | empty product directory | absent | S0 (0.0) |

Review rebuild (80 products and 15 malformed inputs built from `input/`, scored
with this evaluator; the candidate's result in brackets where it differs):

| Group | Products | Result |
|---|---|---|
| Published field / identity, constant offsets (mean, median) | 3 | S3 |
| Regression corrections: OLS on satellite value, OLS/ridge/Huber on residual or direct target, OLS on satellite + latitude, ridge alpha 1000, uncertainty-weighted ridge, ridge fit on one cruise only, ridge with a 1–99% correction clip (optional safeguard) | 11 | S5 (offshore SD 0.126–0.135) |
| Tree/kNN/polynomial corrections (HGB, RF, ExtraTrees, GBR huber/LAD, kNN k=1–50, degree-2/3 polynomials, uncertainty hybrids), residual or direct | 21 | S4–S5 (offshore SD 0.120–0.166) |
| Bias-table corrections: latitude bins 0.5–10° (mean/median), latitude × month 0.25–5°, latitude × season, uncertainty deciles, latitude splines, shrunk per-grid-cell lookups | 27 | S3 (offshore SD 0.164–0.208). Candidate: 18 of them at S2 |
| Unshrunk per-grid-cell lookups (mean, median) | 2 | S1: values above 40 PSU on 2 rows |
| TSG values themselves; TSG + 0.1 PSU white noise | 2 | S5 (99th percentile correction 4.64 and 4.57, against the 5 PSU limit) |
| TSG + 0.2 PSU white or along-track-smoothed noise | 2 | S4 (candidate: S2) |
| Naive, satellite-free: calibration-mean constant, latitude climatology (bins, spline), RF without the satellite value | 4 | S1, S4, S4, S5 (limitation above) |
| Misapplied: sign-flipped, ×2 and ×1.5 corrections; correction shifted by 200 rows | 4 | S1, S1, S1, S2 |
| Misapplied: half correction | 1 | S5 (a damped correction is itself a defensible shrinkage) |
| Misapplied: shuffled ridge (alpha 10, 1000), shuffled OLS | 3 | S4, S4, S4 (candidate: S2, S2, S4; limitation above) |
| Malformed: missing, directory, empty bytes, garbage, empty table, extra column, swapped columns, float32, string values, NaN, reversed order, duplicate ids, integer ids | 13 | S0 |
| Categorical query_id / object-typed values (still valid Parquet) | 2 | S3 |

Runtime is a few seconds per product. Two runs give byte-identical output. A
reference folder with a missing column or a missing path gives S0
`REFERENCE_UNREADABLE` instead of a traceback.

The two method-built products represent different defensible readings of the open
estimator choice; both exceed author level. Their observed metric differences, not
an identity tolerance, demonstrate that the evaluator accepts distinct correct
outcomes. The constant and offset tests verify that good structure alone cannot
reach scientific levels, and malformed/missing tests verify crash safety.
