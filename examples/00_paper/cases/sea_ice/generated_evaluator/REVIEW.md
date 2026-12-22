# Evaluator review

## Decision and ceiling

The evaluator can establish S0 through S3. Its ceiling is **S3 (0.6)**. The reference set contains the authors' product (kind A) and the task inputs (kind E), but no independent observations or product (kind B); `scale.json` records independent support as zero and `rule3` as false. It is therefore impossible to decide whether a delivery is better than the authors (S4), or better on every main measure and in most independent blocks (S5). The evaluator emits non-judged S4 and S5 criteria and the reason code `CEILING_NO_INDEPENDENT_REFERENCE` when S3 is reached.

The representative PNG is not evaluated because the evaluator interface explicitly says that requested figures and reports are not supplied in the product folder.

## Interpretive choices

This task is deliberately narrower than the published CDR. Section 3.6 of the article initializes a year using advected fields from 5–14 September, but those inputs are absent here and the request explicitly initializes on 15 September. The published file also has seven historical classes, while the request says that all ice present on 15 September is one second-year-or-older survivor class. Consequently, the evaluator compares `conc_2yi` with the **sum** of published classes 2–7 and does not compare the delivered age values directly with the published weighted age.

A careful builder can make several readings that the request expressly leaves open:

- Lagrangian trajectories or an Eulerian update; interpolation on the 75 km drift grid before or after transfer to the 25 km grid.
- Linear or nearest interpolation, smoothing/filling drift before interpolation, and forward deposition versus back-trajectories.
- Conservative area transfer, local SIC capping, and details of edge and missing-drift treatment.
- Actual elapsed age (new ice between 0 and 16 days and survivors at least one year), integer-class ages following article Eq. (11), the oldest class present, or the dominant class, provided the definition is stated.
- Which valid-SIC cells are left `invalid`. The authors' file marks 79,331 cells with a valid final SIC as invalid (status 3, NaN), including 1,240 cells with SIC > 0.15, because its mesh covers only the Arctic Ocean above 60° N without Baffin Bay and the Canadian Archipelago (Sect. 3.2) and land-spill-over pixels are masked (Sect. 4.3). A builder may follow that domain, or flag every valid-SIC cell nominal; both are correct.
- How finely the fractions are stored (float32, or CF packing at 0.001 like the authors' file).

The author comparison therefore tests robust spatial pattern, amount, bounded-advection agreement and the presence of advection with tolerances; it does not demand identity, the author's missing-value mask, or the author's exact seven-class age.

## Criteria

Levels are cumulative. All judged checks at a level must pass, as must all lower levels. Structural and exhaustive cell rules below S3 have `pairs=null`; they are not sample estimates.

### S0 — unusable

- `readable_core`: the named NetCDF must exist, open, and expose comparable `time,y,x` core arrays. Missing, unreadable, oversized (over 1 GB), or structurally incomparable products are S0. Source: request, “Core scientific outputs”; universal S0 definition.

### S1 — complete requested form

- `structure`: dimensions must be exactly `time=1,y=432,x=432`; `x`, `y`, `time`, `sea_ice_age`, `conc_1yi`, `conc_2yi`, and `status_flag` must exist; all four data arrays must be ordered `(time,y,x)`. Threshold: exact. Source: request, “Core scientific outputs”.
- `grid`: maximum absolute error in supplied `x` or `y` coordinates must be at most **0.01 m**. Source: request requirement to preserve the mesh; chosen numerical-precision allowance. The mesh values are on exact 25 km centers, so 1 cm accommodates float representation without permitting a shifted grid.
- `cf_time_projection`: time must decode to 2020-10-01; the named mapping must be Lambert azimuthal equal area with origins 90° N, 0° E; each numeric scientific field must reference it. Threshold: exact except `1e-8` degree numeric comparison. Source: request, “Core scientific outputs”.
- `units_metadata`: coordinates must use metres, age years, fractions dimensionless (`1`, `fraction`, `unitless` or `dimensionless`), the status flag must be integer, its meanings must include nominal/land/invalid, and metadata must state source lineage, method/advection, and an age definition. Threshold: all present. Source: request, “Core scientific outputs” and “Scientific construction”.
- `coverage_status`: rules every reading shares, on every one of 186,624 cells: status is 1, 2 or 3; status 2 (land) exactly on the final SIC land bit; status 1 (nominal) only where the final SIC decodes; nominal cells have all three numeric fields finite and land/invalid cells have all three NaN. Valid-SIC cells may be nominal or invalid. Threshold: every cell. Source: request status and missingness requirements; the final-day SIC land bit (the authors' land mask equals it exactly).
- `ice_coverage`: fraction of final-day ice cells (valid SIC > 0.15, the article's extent threshold, Sect. 2.6) that are nominal must be at least **0.70**. Source: request coverage; article Sects. 2.6, 3.2, 4.3; threshold by judgement below the measured readings: authors' own mask 0.839, article domain (> 60° N without Baffin Bay/CAA, land spill-over masked) 0.761, all valid SIC 1.0. It rejects products that leave much of the ice pack undefined without imposing one domain.

### S2 — internal and physical consistency

- `physical_ranges`: finite fractions must be in `[0,1]` and age nonnegative, with maximum violation no greater than **0.0005**. Source: request; chosen precision allowance. The SIC packing resolution is 0.01 percent = 0.0001 fraction, so the allowance is five input quantization steps and also covers float32 arithmetic.
- `sic_closure`: maximum `|conc_1yi + conc_2yi - decoded final SIC|` must be at most **0.0015** on every nominal cell. Source: request and article Eq. (1); the authors' file packs fractions at 0.001, so two packed fractions can miss the 0.0001-step SIC by up to 0.001 (measured 0.0009 on a packed correct product); 0.0015 keeps a float32 margin. A closure error of a few percent is still rejected.
- `open_water`: maximum absolute age or fraction in nominal zero-SIC cells must be at most **0.0005**. Source: request; same precision allowance.
- `age_semantics`: on every nominal cell, (a) a positive survivor fraction has positive age; (b) where survivors dominate an ice cell (`conc_2yi >= conc_1yi`, total ≥ 0.15) the age is at least the survivor share minus 0.01; (c) the age is at most **7 years**. Threshold: 100% of nominal cells. Source: request (survivors at least one year old, new ice no older than the transition, builder-stated definition) and article Eq. (11) (class ages 1–7). Rules (a)–(c) hold for every definition listed above (weighted mean with actual or integer ages, oldest class, dominant class); the 0.01 covers 0.001 packing at SIC ≥ 0.15. They reject ages left in days or months, and ages that ignore the fractions.

### S3 — author level

Comparison units are the common nominal ice cells (`SIC > 0.15`) on a fixed every-third-cell lattice. Thus cells are 75 km apart, matching the drift product's grid scale rather than treating adjacent 25 km pixels as independent. There are **664 pairs** for a product nominal over the authors' domain; `required=30` follows the universal rule.

- `bounded_advection`: MAE of delivered survivor fraction against a deterministic bounded back-trajectory reconstruction must be at most **0.18 fraction**. The reconstruction smooths/fills daily drift as in article Sect. 2.6, follows the 16 supplied daily displacement intervals as in Sect. 3.3, and caps by daily SIC as in Eq. (9)/Sect. 3.5. Source: article Sects. 2.6, 3.3, 3.5, and 3.7; measured calibration. Method readings built in review differ by MAE 0.0015–0.054, the arranged authors' classes by 0.1274. The remaining 0.0526 allowance covers the known 5–14 versus 15 September initialization difference, triangular remeshing versus grid trajectories, and edge/mask conventions.
- `author_spatial_pattern`: Pearson correlation of delivered survivor fraction with the sum of published classes 2–7 must be at least **0.80**. Source: article Eqs. (1)–(4); measured calibration plus judgment. Method readings correlate 0.874–0.913 and the arranged author field 0.9996. The margin admits open interpolation/remeshing choices while still requiring the large-scale survivor pattern.
- `survivor_extent`: relative difference in survivor sum from the bounded reconstruction must be at most **0.25**. Source: article Eqs. (5)–(9); measured calibration plus judgment. Method readings differ by 0.0006–0.050 and the arranged author field by 0.1468. The extra margin accommodates initialization and boundary/mask choices but rejects constructions that omit the survivor class.
- `advection_skill`: on the comparison cells where the bounded reconstruction differs from persistence by more than 0.1 (persistence = 15 September SIC left in place, capped by the final SIC: the construction without advection), `1 - MAE(product, rebuild) / MAE(persistence, rebuild)` must be at least **0.30**. `pairs` is the number of such lattice cells (121 for a fully nominal product, 75 km apart). Source: article Sects. 3.1, 3.3–3.5 (the survivor field is advected with the daily drift); threshold from measured values: method readings 0.49–0.99 (lowest: readings without the optional drift fill/smoothing/extent safeguards), authors' product 0.43 (bootstrap SE 0.06), constructions without advection 0–0.11 (SE 0.04), drift three times too large 0.20–0.25, reversed or y-flipped drift negative. 0.30 is about two standard errors below the authors' value and two above the no-advection constructions; values were stable over all four lattice offsets tried. The other three S3 checks cannot make this distinction: persistence reaches MAE 0.066, r 0.826 and extent 0.022.
- `age_reference` is reported with `judged=false`. The request permits a builder-stated age definition, whereas kind A contains seven historical classes unavailable from the bounded inputs. No common exact age target is scientifically defensible.

### S4 and S5 — not judged

- `independent_improvement` (S4) and `independent_block_superiority` (S5) have `judged=false`, `pairs=0`, and `required=0`. Source: reference README and `scale.json`, which provide no kind-B support. They never raise or lower the score.

## What the references cannot test

Besides S4/S5, the final product alone cannot prove that the builder decoded packing exactly once, inspected time bounds, used exactly 16 transitions, or conserved area at every intermediate update. Gross failures of these steps (no advection, drift in the wrong unit, sign or direction) fail `advection_skill` or the pattern check, but implementation history is not observable from a single final field. In particular, omitting the daily Eq. (9) capping while keeping the final cap changes the survivor field by MAE 0.048 relative to the same scheme with capping — within the spread between correct readings (MAE 0.04–0.09 between pairs of them) — so such a product (advection skill 0.73) still reaches S3; the references cannot separate it. Likewise, a shift of the chronology by one day is below the resolution of the comparison. The references also cannot choose among valid age definitions, validate a trajectory-level missing-drift decision, test uncertainty (not requested), or independently validate sea-ice age. These limitations are why the evaluator uses multiple field-level S3 measures and leaves exact age non-judged.

## Evaluator tests

Products were built in review solely from the supplied archive and the reference file, written in the request's format and scored with the same command as grading (`python3 evaluate.py --output-dir … --reference-dir …`). The candidate's `test_evaluator.py` is not delivered (it is not imported by the evaluator); its products are covered by `back`, `back_near`, `author_full` and the defect cases below.

| Product | Construction / defect | Result |
|---|---|---|
| `lag_fwd` | Forward Lagrangian particles carrying area (CIC deposit), drift nearest-filled, 3-D Gaussian (0.5,1,1, truncated 2σ), set to zero outside SIC > 15 %, daily Eq. (9) cap; actual-age weighted mean | S3 |
| `lag_fwd_eq11`, `age_max`, `age_mode` | Same fractions; Eq. (11) integer ages / oldest class / dominant class | S3 |
| `lag_fwd_dom` | Same; article domain (> 60° N, no Baffin/CAA) and land spill-over invalid (ice coverage 0.761) | S3 |
| `lag_fwd_raw` | Forward Lagrangian without optional safeguards (no fill, no smoothing, no extent mask) | S3 |
| `euler`, `euler_raw` | Conservative donor-cell Eulerian advection, with / without safeguards | S3 |
| `back`, `back_near`, `back_raw_dom` | Back-trajectory min-along-path (linear; nearest; no safeguards + article domain) | S3 |
| `author_ownmask` | Published classes 2–7 clipped to final SIC, authors' own nominal mask (coverage 0.839) | S3 |
| `author_full` | Same, gaps filled with `lag_fwd`, all valid SIC nominal | S3 |
| `V_packed0001` | `lag_fwd` with fractions and age CF-packed at 0.001 (closure 0.0009) | S3 |
| `V_units_dimensionless` | `lag_fwd` with fraction units `dimensionless` | S3 |
| `N_nocap` | No daily cap, final cap only | S3 (limitation above) |
| `N_static`, `N_static_min_all` | No advection: min(15 Sep, 1 Oct SIC) / min over all 17 days | S2 (`advection_skill`) |
| `N_drift_km_as_m` | Drift read in metres instead of km | S2 (`advection_skill`) |
| `N_drift_x3`, `N_reverse`, `N_dysign`, `N_shift100km` | Drift ×3, reversed, y sign flipped, field shifted 100 km | S2 |
| `N_half`, `N_all_survivor`, `N_zero_survivor` | Survivors halved / all ice survivor / none | S2 |
| `N_age_days`, `N_age_const` | Correct fractions; age in days labelled years / constant 0.5 | S1 (`age_semantics`) |
| `D_closure` | First-year fraction reduced by 30% | S1 |
| `D_all_invalid` | All valid SIC cells invalid | S0 (`ice_coverage`) |
| `D_float_status` | Float status flag containing NaN | S0 |
| `D_bad_grid` | x shifted 1 km | S0 |
| `D_malformed`, `D_missing` | Non-NetCDF bytes / file absent | S0 |

A normal evaluation completes in about 11–12 seconds in this environment. Two runs on the same product give byte-identical output; the product folder is not modified and nothing is written outside the temporary extraction folder. Malformed products return a score rather than a traceback.
