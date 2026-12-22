# Evaluator review

## Decision model

The evaluator grades only `product.parquet`. The task runner does not provide the
requested code, report, or optional figure to the evaluator, so their contents
cannot be checked. Levels are cumulative. A failed S1 check gives S0; a failed
S2 check gives S1; and so on. The output contains all checks reached before the
first failed level.

The author's grid is treated as one valid result, not as a target that must be
copied. Model 3080 values are never an S3 accuracy target on the global grid.
They are used only (i) as the author comparator at the supplied independent
observations and (ii) to recover method-fixed, key-local factors for the two
derived variables.

## Criteria and thresholds

### S0 / S1: usable and complete

| ID | Requirement and threshold | Source |
|---|---|---|
| `s1_product_present` / `s1_product_readable` | `product.parquet` exists and is readable as Parquet | Request, Required product |
| `s1_schema` | Exactly four columns, in the requested order, with types `int64, float64, float64, float64` | Request, Required product |
| `s1_row_count` | Exactly 3,302,075 rows | Request, Required product |
| `s1_keys` | Every `sample_id` exactly equals the supplied prediction key in row order | Request, Required product and construction requirements |
| `s1_finite` | Every value of all three output variables is finite | Request, Required product |

These are exhaustive structural rules, so `pairs` and `required` are null.
Unreadable, malformed, or structurally incomparable products receive S0 rather
than raising an evaluator exception.

### S2: physical and algebraic consistency

| ID | Metric and threshold | Source |
|---|---|---|
| `s2_physical_ranges` | Fraction outside Ba 0–250 nmol kg-1, Ba* -150–150 nmol kg-1, or saturation 0–3 must be 0 | Request, Quality and interpretation |
| `s2_ba_star_identity` | Maximum absolute residual from `Ba* = Ba - (0.54 Si + 39.3)` <= 0.05 nmol kg-1 | Article Eqs. (1)–(2); chosen numerical tolerance |
| `s2_barite_identity` | 99th percentile over keys of the relative deviation of the product's Omega/Ba factor from the key-local Eq. (3) factor <= 0.30 | Article Eq. (3), Sect. 3.3, Appendix A; measured convention spread |

The ranges are deliberately the request's broad plausibility envelopes, not the
much narrower extrema of the author product. The 0.05 Ba* tolerance is a chosen
rounding allowance: Eq. (2) itself is explicit and otherwise fixes the answer.
The evaluator obtains `0.54 Si + 39.3` as `author Ba - author Ba*`; this is
algebraically the same quantity and avoids loading a 185 MB NetCDF field. It
does not constrain the submitted Ba estimate.

For saturation, at fixed temperature, salinity, pressure, and sulfate, Eq. (3)
is linear in Ba. The key-local multiplier is therefore recovered as `author
saturation / author Ba`, and the check measures, at every key,
`|Omega - Ba * multiplier| / (Ba * multiplier)`, the relative deviation of the
product's own Omega/Ba factor from the author's. Independent Ba models therefore
cost nothing here; only the Eq. (3) step itself is judged.

The tolerance is relative and not an exact match with the author's factor,
because the Ksp constants of Eq. (3) are in the Supplement, which is not
supplied (request), so every builder re-derives the Rushdi et al. (2000)
solubility product. The open conventions alone move the factor by measured
amounts: Ba and sulfate in molality or per kg of seawater (3.6%), pressure from
depth as 1 dbar/m or by Saunders (1981) (up to 1.8%), partial molal volume
change +/-3 cm3/mol (up to 7.5%), log Ksp +/-0.01 (2.3%). Combinations reach
6-12% (p99 0.061-0.109 measured on the grid). On top of these, the article's
Appendix A documents offsets of 0.13-0.21 in Omega (at Omega about 1) between
thermodynamic models applied to the same inputs. The tolerance 0.30 is the
largest documented offset (0.21) plus the measured convention spread (about
0.1). It is judged on the 99th percentile of keys (about 33,000 cells may
exceed it), so that low-salinity cells, where stoichiometric Ksp fits are
extrapolated, are not decisive. This still rejects omitting the pressure
correction (p99 1.06), a constant Omega/Ba factor (1.61), Omega computed from
Ba* (1.38), and any error in units or in the temperature dependence of Ksp
(factors of 2 or more). The candidate's earlier maximum absolute residual of
0.10 took the article's Omega accuracy against literature profiles (0.08-0.10
MAE) as a bound on differences between readings. It rejected correct
combinations of conventions (maximum 0.103-0.108) and a 20% thermodynamic
offset (0.34).

All three checks cover every cell without sampling, so their pair counts are
null.

### S3: as good as the author

Samples within a vertical profile are autocorrelated and are not counted as
independent. Errors are first averaged within `block_id`; station profiles are
then weighted equally. This gives 31 GP17 pairs and 60 Indian Ocean pairs. The
four Indian observations whose depths are outside their matched product profile
are excluded; all 60 profiles remain. All finite GP17 observations are retained
because the supplied reference describes the quality flag but specifies no
flag rejection rule, and none is depth-clamped.

The required count is 30. Each regional check meets it, and the pooled check has
91 pairs. This follows the scale's default and the 91-profile independent
support in `scale.json`.

| ID | Metric | Passing threshold | Measured author basis |
|---|---|---|---|
| `s3_gp17_profile_mae` | Equal-profile MAE, nmol kg-1 | <= author mean x 1.25 = **5.32618** | Author mean 4.26095 over 31 profiles |
| `s3_indian_profile_mae` | Equal-profile MAE, nmol kg-1 | <= author mean x 1.25 = **5.29654** | Author mean 4.23723 over 60 profiles; article Sects. 3.2/4.2 report sample MAE 4.3 |
| `s3_pooled_profile_mape` | Equal-profile MAPE, percent | <= author mean x 1.25 = **7.67732%** | Author mean 6.14185% over 91 profiles; article reports 6.0% sample MAPE |

The margin (25% of the author's error) is the measured size of legitimate
differences between readings of the method, not the sampling error of the
author's own error. The article fixes the predictors of model 3080 (z, T, S, O2,
PO4, NO3, Si) and the learner (Gaussian process regression). The
hyperparameters (Table S1 of the unsupplied Supplement), the kernel, ARD, and
the 80% training fold are left open. Five such readings were trained on the
supplied training table in leave-one-cruise-out tests (in situ predictors;
sklearn GPR, standardized predictors, normalized target): ARD and isotropic
squared-exponential, ARD and isotropic Matern 5/2, and ARD squared-exponential
on a seeded 80% fold. Their mean held-out profile MAE differs by 17%, 24%,
21% and 44% (best to worst) on the four cruises with at least 30 profiles
(GA03, GIPY05, GP15, GP16), by 8-10% on two smaller ones, and by 14% pooled over
all 229 held-out profiles (MAPE: 18%, 22%, 25%, 62%; pooled 15%). The author's
product was moreover selected among 4095 models on the Indian profiles
(Sect. 5.1), which a rebuild cannot do. A margin of 1.96 SE (13.6% GP17, 19.3%
Indian, 14.1% MAPE) is narrower than this spread. 25% covers the reading spread
on all but one held-out cruise. It stays well below the naive constructions:
the Ba-Si regression is 62-76% worse, the depth-and-Si-only GPR 67-96% worse,
and a 5 nmol kg-1 noise product 35-36% worse. Separate regional MAE gates prevent a model from
offsetting poor post-publication Pacific performance with good Indian
performance, or vice versa. MAPE is also required because the article defines
both MAE and MAPE (Eqs. 4–5) and emphasizes its 6.0% result.

### S4: better than the author

`s4_significant_mae_gain` uses the mean, over all 91 profiles, of candidate MAE
minus author MAE. It passes only when this difference is at most
`-1.96 * SE(paired profile differences)`. A minimum magnitude of `1e-12` avoids
classifying exact identity as improvement. The printed threshold is therefore
candidate-dependent, as paired comparison uncertainty must be. MAE is the
primary measure in the article's model comparisons (Sects. 3.2 and 4.1). Pairs
are 91 and required is 30.

### S5: clearly better on every main measure and most blocks

Both checks below must pass in addition to S4:

| ID | Requirement | Source |
|---|---|---|
| `s5_significant_mape_gain` | Mean candidate-minus-author profile MAPE <= `-1.96 * paired SE`, again with a `1e-12` identity floor | Scale S5; article Eqs. (4)–(5) |
| `s5_profile_majority` | Candidate profile MAE is lower than author MAE in strictly more than 0.5 of the 91 profiles | Scale S5, “in most blocks” |

Together with the significant MAE improvement already required at S4, these
establish improvement in both published main error measures and in a majority
of independent blocks. Both report 91 pairs and 30 required.

## Legitimate readings and choices

The construction request intentionally leaves the learning algorithm,
hyperparameters, validation split, and safeguards open. It also removes three
of the article's predictors. Consequently, exact global agreement, exact
missing masks, exact extrema, and exact spatial ordering of author values are
not criteria. Any deterministic model trained on the supplied target and
predictors can pass if its independent profile errors are author-level.

The supplied match tables fix how independent observations are compared to the
grid: linear vertical interpolation between the stated keys. Using direct model
3080 predictions instead would privilege the author's off-grid implementation,
so the evaluator uses the gridded author and candidate on exactly the same
pairs. Equal-profile aggregation is another deliberate reading; treating all
depth samples as independent would inflate support and allow densely sampled
profiles to dominate.

Ba* has no open estimator after Ba and WOA silicate are chosen. The author's
Ba - Ba* equals 0.54 Si + 39.3 to float32 precision of the WOA silicate, and an
OLS refit of Ba on Si in the training table returns 0.540/39.29, so the 0.05
tolerance leaves no reading out. Saturation has more thermodynamic convention
freedom because the Supplement constants are absent; the relative 0.30
allowance on 99% of keys covers that freedom (see S2).

Within the S3 margin, some mildly degraded products are indistinguishable from
legitimate readings on 91 profiles. Examples are author Ba with N(0, 3) noise
(+15-17%), author Ba with Eq. (2) substituted below 1000 m (+7-15%), and author
Ba x 1.03. The independent support cannot separate errors of that size from
the measured differences between correct readings, so these reach S3.

## Reference limits and ceiling

There is no independent global Ba field, no independent Ba* field, and no
independent saturation field in the reference package. GP17 covers 31 Pacific
profiles and the paper holdout covers 60 Indian/Southern profiles; accuracy in
the Atlantic, Arctic, unsampled basins, horizontal fine structure, river plumes,
and whole-ocean inventory cannot be established independently. The A product
can reveal gross method disagreement but cannot make those properties
independent evidence. There is also no kind-C rebuild with alternative open
choices.

The evaluator's ceiling is nevertheless **S5** for this product: 91 independent
profiles are sufficient to compare the primary learned quantity, dissolved Ba,
and Ba* and saturation are deterministic transformations checked at every key.
An S5 score means clearly better on the supplied independent support, not proven
superiority everywhere in the global ocean. No untestable global superiority
check is reported as judged.

## Evaluator tests

All tests used full 3,302,075-row products and the public reference directory.
One evaluation took about 10-11 seconds, well below the two-minute limit, and
two runs on the same product gave byte-identical output. The WOA18 NetCDF files
of the task input were not readable in the review environment, so a full
7-predictor product could not be built on the grid; the reading spread was
measured on the training table instead (above). The candidate's own tests
follow; their outcomes are unchanged under the corrected thresholds.

| Test product | Result | Purpose |
|---|---|---|
| Eq. (3) convention readings on author Ba: C1 (no molality conversion, dV -3 cm3/mol, Saunders pressure), C2 (molality twice, dV +3), C3 (molality twice, log Ksp +0.01) | **S3** each (p99 deviation 0.109, 0.107, 0.061); the candidate's check gave S1 (max residual 0.108, 0.106, 0.103) | Legitimate Ksp conventions must pass S2 |
| Omega x 0.80 (article's 0.13-0.21 thermodynamic-model offset) | **S3** (0.20); candidate S1 | Same |
| Omega x 1.35; Omega without pressure correction; Omega = Ba x constant; Omega from Ba* | **S1** each (0.35, 1.06, 1.61, 1.38) | Misapplied Eq. (3) must fail |
| Author Ba and Omega rounded to 2 decimals; 10 keys with Ba = 0 | **S3** | Rounding and zero-Ba edge cases |
| Depth-and-Si-only GPR (ARD squared-exponential), the WOA fields being unreadable here | **S2** (GP17 8.37, Indian 7.09, MAPE 10.6) | Method without five of its seven predictors must fail S3 |
| OLS Ba-Si fit; depth-bin mean Ba; author Ba x 1.10 / x 0.90; N(0, 5) noise; Eq. (2) above 500 m | **S2** each | Naive and degraded products must fail S3 |
| Diagnostic fitted to the reference keys | **S5** | Upper gates reachable |
| Empty file, text file, missing file, float32 column, renamed column, shuffled rows, one row missing, one NaN | **S0** with the matching reason code | Interface |
| Leave-one-cruise-out GPR readings (5 variants x 9 cruises; training table only) | Spread 14-44% in held-out profile MAE | Size of the S3 margin |
| Author product renamed/reordered to the requested schema | **S3 (0.6)** | Confirms author level is attainable and identity is not misclassified as S4 |
| Formula-preserving +0.2% and -0.2% Ba realization variants, with both derived variables recomputed | **S3 (0.6)** each | Confirms small legitimate realization/numerical differences (article maximum realization variability 0.32%) remain author-level |
| Formula-preserving author Ba +20 nmol kg-1 | **S2 (0.4)** | Passes form and identities but fails all three independent accuracy gates |
| Article Ba–Si linear benchmark, with Ba* = 0 and saturation recomputed | **S2 (0.4)** | A defensible naive construction is rejected at author level; measured profile MAEs were 7.479 (GP17) and 6.851 (Indian) |
| Missing product | **S0 (0.0)** | Returns `PRODUCT_MISSING` JSON |
| Eleven-byte non-Parquet file | **S0 (0.0)** | Returns `PRODUCT_UNREADABLE` JSON without crashing |
| Bounded diagnostic fitted directly to the private comparison pairs | **S5 (1.0)** | Exercises the upper gates: MAE and MAPE improvements were significant and 98.9% of profiles improved |

The last diagnostic is intentionally not a valid construction product—it uses
the evaluator-only observations—and is not evidence of a scientific method. It
only verifies that S4/S5 are reachable and that the direction and paired
uncertainty logic are implemented correctly. The two realization variants are
also sensitivity tests, not claims of independently retraining the unavailable
MATLAB model. A true second reconstruction of model 3080 cannot be made from
the package because its trained model, Supplement parameters, and processing
code are explicitly absent. The article's 0.32% realization bound measures
retraining the same model, not other readings of its open choices, so it is
not used to set any threshold. Legitimate model freedom is calibrated from the
leave-one-cruise-out spread between GPR readings (S3) and from the
convention spread of Eq. (3) (S2). Alternate constructions are judged on
independent data, not on agreement with the author's grid.
