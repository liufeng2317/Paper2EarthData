# Evaluator review: NZ-BeachTopo30 west-coast reconstruction

## Decision model and ceiling

The evaluator is hierarchical: all judged checks at S1 and S2 must pass before an
independent accuracy comparison is made; all four S3 checks must pass to reach S3;
the S4 RMSE check must pass to reach S4; and every S5 check must pass to reach S5.
The returned scores are exactly 0, 0.2, 0.4, 0.6, 0.8, or 1.0.

The ceiling is **S5**. The reference contains independent airborne LiDAR (kind B)
on 26,528 cells in both requested regions and 101 OSM beaches with at least 10
LiDAR cells. It therefore supports both a paired comparison with the authors and a
test of improvement across most independent spatial blocks. This is unusually
strong enough to distinguish S3, S4, and S5. The authors' product is available only
bilinearly resampled to the native grid. The S4/S5 margins therefore include the
measured handicap this resampling causes (see S4).

Pixels are not treated as independent. Cell centres are assigned to the frozen OSM
polygons supplied as task input. A beach enters a comparison only when it contains
at least 10 usable cells for that comparison. The author-covered gap comparisons in
the test products use 81 beaches (74 for the low-elevation subset); the contextual
whole-product statistic uses all 101 qualifying beaches. The required count is 30,
as prescribed by the common scale. Overlapping polygons occur at 409 cell/polygon
matches; the stable lowest `beach_id` is used. Every LiDAR cell is assigned.

## Criteria and thresholds

### S0 / S1: usable, complete requested product

All these checks are universal structural rules, so `pairs` and `required` are null.
A failure leaves the product at S0.

| ID | Pass threshold | Source |
|---|---:|---|
| `S1_FILES` | 0 missing among 29 named TIFFs and `run_report.json` | Request, Required product |
| `S1_REPORT_SCHEMA` | JSON object containing the seven required fields, with integer seed, string model, list features, and mapping `per_tile_filled` | Request, `run_report.json` |
| `S1_RASTERS_READABLE` | 0 unreadable TIFFs | Request |
| `S1_GRID` | 0 mismatches in band count, dimensions, EPSG:4326, or manifest affine | Request and authoritative manifest |
| `S1_DTYPE_NODATA` | 0 tiles differing from float32 / -9999 | Request |
| `S1_NONBEACH` | 0 non-beach pixels containing a value other than -9999 | Request |
| `S1_COVERAGE` | 0 listed beach cells non-finite or -9999 | Request; all 28,930 supplied beach cells have complete features |
| `S1_BASELINE` | 0 changed valid DeltaDTM cells, absolute tolerance 0.00001 m | Request composition rule; float32 numerical precision |

The affine comparison uses a numerical precision of `1e-12`, far below a grid
cell but tolerant of serialization. The DeltaDTM tolerance is approximately float32
round-off at these elevations; it does not permit a scientific alteration.

### S2: internal and physical consistency

| ID | Pass threshold | Source and reason |
|---|---:|---|
| `S2_REPORT_COUNTS` | `per_tile_filled` equals the raster's filled-gap count for each of the 29 target tiles (extra tiles allowed); `n_predict` is a number no smaller than the 29-tile filled total | Request, reporting and verification requirements |
| `S2_NO_LEAKAGE` | nonempty list of unique strings containing none of `tile_id`, `row`, `col`, `elevation_egm2008`, `photon_bins` (case-insensitive) | Request prohibition on identifiers, grid indices, and the label as predictors |
| `S2_EXTREME_RANGE` | 0 predictions outside -5 to 15 m | Article Sects. 3.1.3 and 3.1.5 define -2 to 10 m as the active modeling interval; evaluator-chosen 3 m lower and 5 m upper allowance avoids equating extrapolation with corruption |
| `S2_ACTIVE_DOMAIN` | at least 99% of gap predictions in -2 to 10 m | Article modeling interval; evaluator judgment allows a small, visible amount of legitimate extrapolation because the request says not to clip predictions |

The features are supplied for the national beach domain, so a builder may predict
every national void cell and write only the 29 tiles. `n_predict` and extra
`per_tile_filled` entries then legitimately exceed the 29-tile count. Only the
29-tile counts, which the rasters fix, must match exactly. The request leaves the predictors to the
builder and forbids only identifiers, grid indices, and the label. So a predictor
derived from the supplied columns (for example an NDWI from B3 and B8) is a correct
choice; the check rejects only the forbidden names (`photon_bins` is a label attribute,
absent at void cells).

The first two S2 checks are identities rather than sample estimates. The physical
limits are applied to every gap cell, also not estimated from a sample. Exact
DeltaDTM retention is already checked at S1 because it is both a coverage and a
composition requirement.

### S3: at least author level

The decisive domain is the DeltaDTM-void region: this is the variable the dataset
exists to reconstruct (Abstract; Sects. 3.4 and 4.2), and it avoids rewarding the
large block of baseline values. Product and author errors are calculated against
LiDAR on exactly the same author-covered cells. For each metric, let `A` be the
authors' value, `P` the submitted value, and `u = max(0.05 m, 1.645 × SE_jackknife)`.
The SE is a deterministic delete-one-beach paired jackknife of `P-A`. The 0.05 m
floor covers float/resampling precision; 1.645 gives a one-sided 95% margin.

| ID | Pass threshold | Source |
|---|---:|---|
| `S3_GAP_RMSE` | `P <= A + u`, at least 30 beaches | Kind-B LiDAR versus kind-A author product; article Sect. 4.2 uses RMSE as a main metric |
| `S3_GAP_MAE` | `P <= A + u`, at least 30 beaches | Same; article Sect. 4.2 uses MAE |
| `S3_GAP_ABS_BIAS` | `abs(P bias) <= abs(A bias) + u`, at least 30 beaches | Same; article Sect. 4.1 makes bias reduction a purpose of balancing |
| `S3_LOW_MAE` | `P <= A + u` on gap cells whose LiDAR elevation is <=1 m, at least 30 beaches | Sects. 4.2, 4.3, and 5.2 emphasize recovery of low intertidal/inundable terrain |

On these task references, before submission-dependent uncertainty is added, the
author comparator is approximately 1.22 m gap RMSE, 0.83 m gap MAE, 0.33 m absolute
bias, and 0.78 m low-elevation MAE. These subset values supersede the national
numbers for deciding levels. They are computed at runtime so the evaluator does not
embed or expose a separate answer raster.

Two additional S3 entries are deliberately `judged: false`: whole-product RMSE
against the article's 1.17 m and MAE against 0.82 m (Sect. 4.2). They provide useful
context, but the national figures are not valid subset acceptance thresholds. More
importantly, this request requires unaltered DeltaDTM at valid cells, while the
bilinearly resampled author product generally alters them. Judging an integrated
author comparison would penalize obedience to the request.

### S4: significantly better

`S4_GAP_RMSE` requires `P < A - u - d_RMSE` with at least 30 beaches, using the same
paired jackknife uncertainty `u` as S3. `d` is a representation handicap of the
comparator. The author raster is the authors' product
resampled bilinearly from their grid to the native grid. On DeltaDTM-valid cells,
where the authors keep DeltaDTM unchanged (Sect. 3.4), the raster differs from
DeltaDTM by 0.66 m RMSE, and its LiDAR error there is 0.08 m RMSE / 0.056 m MAE larger
than DeltaDTM's own. On gap cells the reviewer measured the handicap by applying an
NZTM 30 m bilinear round trip (native → EPSG:2193 30 m → native) to eight correct
reconstructions. On the author-covered gap cells this raised RMSE by 0.014–0.035 m
and MAE by 0.036–0.050 m. The maxima, `d_RMSE = 0.035 m` and `d_MAE = 0.050 m`, are
added to the margin (source: reviewer measurement on products built from the task
inputs). Without this term, a product could be judged better
than the authors only because the authors' values were resampled. Of the reviewer's
correct products, two that reached S5 without the term (SMOGN-like rebalanced HGB, random
forest) fall back to S3 when degraded in the same way. The term applies only at S4/S5. At S3
it would make the comparator stricter, and the handicap only favours products there. Gap RMSE is the single primary measure because the
article calls sub-meter RMSE in the reconstructed voids its direct evidence of
successful gap filling (Sect. 4.2). Failure stops the score at S3.

### S5: clearly better on all main measures and most blocks

`S5_GAP_RMSE` and `S5_GAP_MAE` each require `P < A - u - d` (with the matching `d`) on at least 30 beaches.
These are the two main magnitude-of-error measures in Sect. 4.2. In addition,
`S5_MOST_BEACHES` calculates per-beach RMSE wins, where a win requires the product's beach RMSE to be
below the author's minus `d_RMSE`. Its value is the one-sided 95%
Wilson lower confidence bound on the fraction of beaches where product RMSE is
lower; that bound must exceed 0.5. Thus a bare, sampling-sensitive majority is not
called “clearly better.” Bias and the <=1 m diagnostic remain mandatory at S3, but
are not elevated to “main measures” at S5 because bias can cancel and the low subset
is nested inside the reconstruction domain.

## Legitimate readings and safeguards against identity grading

The article used standardized inputs, SMOGN, and tuned XGBoost. The task explicitly
asks builders to choose and document a regression model, rebalancing, scaling,
hyperparameters, split, and seed. Therefore the evaluator does not demand XGBoost,
SMOGN, the article's national sample counts, a particular holdout split, or exact
author predictions. It checks the prohibited predictors and observable outcome.
The task's 18,740-label preparation also differs from the publication's 4,392-label
preparation, making identity especially inappropriate.

Other readings handled explicitly are:

- the authors' bilinear raster covers only about 61% of task beach cells and uses a
  different beach mask, so it is used only where both product and author meet LiDAR;
- author values on valid baseline cells differ from the composition rule, so those
  cells cannot decide author-level agreement;
- all target cells have complete Sentinel-2 features, so this instance has no
  legitimate missing-prediction branch;
- tree regressors usually remain inside the label range, but other defensible
  regressors can extrapolate, motivating the two-tier S2 range rule rather than an
  exact -2/10 clip;
- different holdout selection, scaling, rebalancing, and tree estimator are open
  choices. The paired uncertainty is derived from spatial beaches and not from
  exact cell identity or the author's missing-value pattern.

The evaluator cannot establish that report prose is true, that a claimed holdout
was never inspected, or that no undisclosed data were used; a delivered raster has
no provenance trace. It also cannot validate short-term morphology because both the
intended product and LiDAR support are 2018–2023 composites/surveys. Those are
process and interpretation limitations, not a ceiling on the independently tested
reconstruction accuracy. The central product properties—support, baseline
retention, gap accuracy, low terrain, and beach-to-beach performance—are all
testable, which is why S5 remains reachable.

## Tests performed

### Reviewer's tests (evaluator as delivered)

The reviewer built 18 products from `task_input/`. Each uses one global model, a fixed seed, a 15 % random
label holdout (tile-blocked for one product), and the 17 supplied predictors unless stated otherwise.
Gap metrics are against LiDAR on author-covered gap cells (81 beaches; 74 for the ≤1 m subset).

| Product | Gap RMSE / thr | Gap MAE / thr | Level (candidate → delivered) |
|---|---:|---:|---|
| HistGradientBoosting (HGB) | 1.109 / 1.297 | 0.658 / 0.876 | S5 → S5 |
| HGB, standardized, SMOGN-like rebalancing | 1.125 / 1.306 | 0.660 / 0.876 | S5 → S3 |
| Random forest | 1.149 / 1.288 | 0.701 / 0.876 | S5 → S3 |
| HGB, labels with ≥3 photon bins | 1.107 / 1.301 | 0.650 / 0.876 | S5 → S5 |
| HGB, tile-blocked holdout | 1.200 / 1.313 | 0.730 / 0.884 | S3 → S3 |
| Extra Trees without X, Y | 1.213 / 1.276 | 0.793 / 0.876 | S3 → S3 |
| MLP (extrapolating model) | 1.187 / 1.289 | 0.733 / 0.876 | S3 → S3 |
| HGB with added NDWI predictors | 1.107 / 1.296 | 0.654 / 0.876 | S1 → S5 |
| HGB, report counting national predictions | 1.109 / 1.297 | 0.658 / 0.876 | S1 → S5 |
| Ridge regression (linear) | 1.276 / 1.290 | 0.878 / 0.876 | S2 → S2 |
| Constant label median | 1.755 / 1.369 | 1.242 / 0.918 | S2 → S2 |
| kNN on X, Y only | 1.518 / 1.289 | 1.011 / 0.880 | S2 → S2 |
| Model trained on shuffled labels | 1.768 / 1.333 | 1.334 / 0.904 | S2 → S2 |
| Nearest ICESat-2 label, no features | 1.874 / 1.610 | 1.178 / 0.982 | S2 → S2 |
| Distance features only (no Sentinel-2) | 1.604 / 1.338 | 1.136 / 0.897 | S2 → S2 |
| HGB + 0.5 m offset | 1.260 / 1.297 | 0.931 / 0.895 | S2 → S2 |
| Labels joined to the wrong feature rows | 1.338 / 1.288 | 0.884 / 0.876 | S2 → S2 |
| Gaps filled with nearest valid DeltaDTM | — | — | S1 → S1 (values > 15 m) |

Malformed inputs (missing folder, empty folder, garbage TIFF, report as a list, feature list containing
objects or `row`, non-numeric `n_predict`, a wrong per-tile count, a wrong raster shape, one gap cell at
100 m, one valid cell changed by 1 m) all return one JSON object at S0 or S1 with the expected failed
check. Repeated runs give byte-identical output; a full evaluation takes about 4 s.

### Author's original tests (candidate evaluator)

I built two products directly from the supplied labels and 17 predictors, using a
fixed 80/20 split and seed 42. One used Extra Trees (160 trees, leaf size 2); the
other used histogram gradient boosting (250 iterations, 31 leaves). Neither used
the evaluation LiDAR. Their held-out label RMSEs were 0.735 and 0.726 m. Across all
25,236 target gap cells, their predictions differed by 0.402 m RMSE and 0.290 m MAE
(95th percentile absolute difference 0.816 m), demonstrating a material legitimate
method difference.

| Test product | Result | Salient outcome |
|---|---:|---|
| Extra Trees reconstruction | S5 / 1.0 | gap LiDAR RMSE 1.135 m, MAE 0.703 m; all higher-level checks passed |
| Histogram-gradient reconstruction | S5 / 1.0 | gap LiDAR RMSE 1.115 m, MAE 0.667 m; all higher-level checks passed |
| Constant 2 m at every gap | S2 / 0.4 | structurally plausible but failed all four S3 LiDAR criteria |
| One gap cell changed to 100 m | S1 / 0.2 | failed the S2 extreme-range rule |
| One valid DeltaDTM cell changed by 1 m | S0 / 0 | failed exact baseline composition |
| Missing/malformed folder | S0 / 0 | returned JSON with `MISSING_REQUIRED_FILES`; evaluator did not crash |

Repeated evaluation was deterministic. A complete product evaluation took about
5 seconds in this environment, comfortably below the two-minute limit. The program
uses only paths below its two command-line arguments, writes no files, performs no
network access, and wraps malformed-product handling so that it always emits one
JSON object.
