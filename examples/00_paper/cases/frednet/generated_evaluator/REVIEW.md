# Evaluator review

## Scope and evidence

The evaluator grades `velocity_estimates.csv` and `method.json`. The benchmark instruction says that requested figures and reports are not supplied to the evaluator, so `velocity_summary.png` and `fit_diagnostics.png` are deliberately not required or inspected. This is not evidence that the figures are correct.

The evaluator reads the station manifest, offsets, method contract, and `.pos` series below `--reference-dir/task_input/reproduction_igb14_2002_2022`. It independently rebuilds the requested offset-aware annual/semiannual weighted fits. It also reads kind-A `author_velocity.csv` and kind-B `external_velocity.csv`. It never reads the article, this review, `scale.json`, or any path outside its two arguments at evaluation time.

There are 17 independent stations. This is below the usual 30-pair requirement, so every S3–S5 criterion uses all 17 and records `pairs = required = 17`, as permitted by the scale. Daily observations are not counted as independent pairs. Seventeen stations can detect large, consistent improvements, but estimates of small differences have low power; paired station sampling uncertainty is consequently part of the thresholds.

## Criteria and thresholds

Levels are cumulative. Failure at S1 returns S0, failure at S2 returns S1, and so forth.

| ID | Level | Criterion and threshold | Source |
|---|---:|---|---|
| `S0_USABLE` | S0 | Both data files read, the CSV has exactly the ten requested columns in the requested order, and JSON has an object at top level. | Request, “Core scientific outputs”; malformed-product rule. |
| `S1_STATIONS` | S1 | Exactly the manifest station set, one row each, with four-character uppercase/alphanumeric IDs. CSV row order is not constrained. | Request, output item 1 and quality requirements. |
| `S1_VALUES` | S1 | Every numeric field is finite; `n_observations` is a positive integer. | Request, output item 1 and quality requirements. |
| `S1_DATES` | S1 | Strict `YYYY-MM-DD`, and first date is not after last date. | Request, identifier/date requirement. |
| `S1_DIAGNOSTICS_COVERAGE` | S1 | One diagnostic object for every station, keyed by station identifier. The contract does not name the block that holds them, so the station-keyed mapping is located wherever it sits (top level or one level down, any key name; a list of records carrying `station_id` is also accepted). JSON key order is not constrained. | Request, output item 2; `method_contract.json` `station_diagnostics_contract` (`key_source`). |
| `S2_METHOD` | S2 | All static values equal `method_contract.json`, including 20 mm filtering, annual/semiannual offset-aware 1/sigma-squared WLS, synchronized 3-WRMS rejection, 20-iteration limit, units, and uncertainty method. They may sit at the top level of `method.json` or together in one block of their own (e.g. a copy of `required_static_values`). | Task-input `method_contract.json`. |
| `S2_DIAGNOSTICS` | S2 | Required integer fields are nonnegative, clip iterations are at most 20, convergence is true, and all three final WRMS values are finite and nonnegative. | Task-input `method_contract.json`, `station_diagnostics_contract`. |
| `S2_IDENTITIES` | S2 | The three count identities hold, table and JSON counts agree, `n_input` equals the raw row count, and released dates lie within that station’s raw support. | Task-input method-contract invariants and request quality requirements. |
| `S2_PHYSICAL` | S2 | Absolute velocity at most 100 mm/yr; uncertainty greater than 0 and at most 100 mm/yr. | Article Sects. 1 and 4.2 establish millimetre-per-year regional motion; broad bounds are evaluator judgement to detect unit/sign catastrophes without imposing the author range. |
| `S3_REBUILD_NORTH` | S3 | Station-mean absolute difference from the contract rebuild at most **0.12 mm/yr**. | Measured kind-A versus computed-C MAE is 0.1027 mm/yr; rounded upward with a convention margin. Article Sect. 5.1 reports processing sensitivities. |
| `S3_REBUILD_EAST` | S3 | Station-mean absolute difference from rebuild at most **0.11 mm/yr**. | Measured A–C MAE is 0.0825 mm/yr; rounded upward with a convention margin. |
| `S3_REBUILD_UP` | S3 | Station-mean absolute difference from rebuild at most **0.16 mm/yr**. | Measured A–C MAE is 0.0880 mm/yr; threshold also encompasses the article Sect. 5.1 maximum vertical framework sensitivity of 0.14 mm/yr plus numerical allowance. |
| `S3_REBUILD_UNCERTAINTY` | S3 | Mean relative difference from rebuilt trend uncertainties, after removing the part explained by rounding to the digits the product prints, at most **1%**. | Contract fixes the formula. Measured: contract readings differ by at most 0.18%; omitting the semiannual term or the synchronized mask gives at least 1.4%, wrong uncertainty formulas at least 3.9%. |
| `S3_REBUILD_RETAINED_DAYS` | S3 | Mean relative retained-count difference at most **0.2%**. | Contract fixes synchronized rejection. Measured: contract readings differ by at most 0.074%; the smallest step omission (annual term only) gives 0.33%. |
| `S3_REBUILD_SIGMA_FILTER` | S3 | Number of stations whose `n_rejected_sigma` differs from the rebuild by more than the days with a formal sigma exactly at 20 mm: **0**. | Contract `formal_sigma_filter_m` = 0.02 and article Sect. 3. The `>` and `>=` readings differ only on those boundary days (one day, at MPRA). |
| `S3_EXTERNAL_HORIZONTAL_VECTOR` | S3 | Product mean horizontal-vector error against kind B is no more than author error plus **1.96 paired standard errors**. | Article Sect. 5.3 validates against NGL; actual kind-B subset and 95% paired station sampling uncertainty set the numerical threshold at run time. |
| `S3_EXTERNAL_VERTICAL` | S3 | Product mean absolute vertical error is no more than author error plus **1.96 paired standard errors**. | Same source and calculation. |
| `S4_EXTERNAL_COMBINED` | S4 | Improvement in station-level mean three-component absolute error is greater than **1.645 paired standard errors**. | Scale’s “better by more than uncertainty”; kind-B data; one-sided 95% paired test because only improvement is relevant. |
| `S5_HORIZONTAL` | S5 | Horizontal-vector MAE improvement exceeds **1.96 paired standard errors**. | Scale’s “clearly better on every main measure”; kind-B data and two-sided 95% uncertainty convention. |
| `S5_VERTICAL` | S5 | Vertical MAE improvement exceeds **1.96 paired standard errors**. | Same. Horizontal and vertical are kept separate because vertical GNSS noise is materially different. |
| `S5_STATION_MAJORITY` | S5 | Lower three-component error than the author at **at least 9 of 17 stations**. | Scale’s “most blocks, regions or periods”; a station is the independent block. |

The statistical `value` for S3 external parity is product error minus author error, while its positive `threshold` is the uncertainty margin; pass means the value does not exceed that margin. S4/S5 values are author error minus product error, so positive is improvement.

## Choices not fixed by the article

The article supplies several useful anchors: the 20 mm formal-error filter and 3-WRMS editing rule (Sect. 3), processing-test mean changes up to 0.02 north, 0.06 east, and 0.14 mm/yr vertical (Sect. 5.1), and NGL-comparison means/standard deviations (Sect. 5.3). The task’s method contract is more specific than the article. It adds semiannual terms, shared-day rejection, exact weighting, an iteration cap, and a precise uncertainty formula.

The text still permits careful implementations to differ over a Julian versus tropical year, phase/time origin, whether an observation exactly at 20 mm is retained, weighted-RMS normalization, simultaneous versus sequential handling of points exactly at a clipping boundary, floating-point least-squares details, and whether a rejected endpoint supplies the reported first/last retained date. The MPRA offsets are already collapsed by the supplied manifest because no valid observation separates the two source dates. Nonfinite values and nonpositive sigmas must be excluded because they cannot define the required shared 1/sigma-squared fit. No missing velocity is allowed: the request demands a released fit for every station and explicitly calls empty results and silent non-convergence failures.

The evaluator therefore does not require an exact missing-day mask, exact A values, exact C values, row order, JSON key order, the name of the diagnostics block, the placement of the static values, the printed precision, or author date endpoints. The A–C velocity discrepancy provides the principal tolerance calibration for velocities: A is one correct outcome and must pass. Contract readings differ from the rebuild by at most 0.0005 mm/yr, so a product built by the contract method has ample room. Neither A nor the article gives uncertainties, retained counts or sigma-filter counts. Those tolerances were measured on products built from `task_input/` by different defensible readings: 365.25 vs 365.2425-day year, leap-year-aware decimal year, MJD vs calendar time base, `>` vs `>=` at the 20 mm filter and at the offset date, WRMS normalised by Σw or by Σw·(n−p)/n, cumulative vs re-admitting clipping, all-at-once vs worst-k sequential clipping, uncertainty scaled by χ²/(n−p) vs χ²/n, retained vs input endpoints, and combinations of these. The thresholds sit between the largest spread among these readings (retained days ≤ 0.074%, uncertainty ≤ 0.18%, sigma-filter counts equal up to the one boundary day) and the smallest effect of a skipped or misapplied step (0.33%, 1.4%, and 340 days respectively). Uncertainties are about 0.002–0.03 mm/yr, so printing them to 3 decimals is a legitimate choice. The comparison therefore subtracts half the product's last printed digit before computing the relative difference. Broad S2 physical bounds are intentionally much wider than the observed author range.

## Independent comparison and ceiling

Kind-B NGL velocities cover all 17 stations and all three components, so there is no evidence-imposed ceiling below S5. The highest reachable level is **S5**. The NGL records extend into 2024 and use IGS14 while the requested estimates end in 2022 and are declared IGb14. Direct equality would therefore be invalid. Every upper-level comparison is paired against the kind-A product on the same stations, which removes much of the shared frame/span discrepancy. S4 and S5 still demand improvement larger than station-to-station sampling uncertainty.

The independent data cannot test the requested uncertainty estimates, daily rejection mask, seasonal amplitudes, offsets, diagnostic WRMS, figures, or provenance statements. Those properties are tested only through the task inputs and internal contract; the two PNG files cannot be tested at all in the supplied-product evaluation interface.

## Testing performed

Tests were run offline with the evaluator’s exact CLI. Temporary products were generated under the working directory from the supplied references.

| Test product | Purpose | Result |
|---|---|---:|
| Literal contract rebuild from every `.pos` file | Positive method reproduction | **S3** |
| Same rebuild using a 365.2425-day tropical-year scaling instead of 365.25, with sufficient numeric precision | Second defensible year convention | **S3** |
| Published kind-A velocities rearranged into the requested table, combined with rebuild-derived diagnostics/uncertainties because A does not contain them | Verify that the author outcome is not rejected by C identity | **S3** |
| Literal rebuild with CSV rows and diagnostic JSON keys both reversed | Verify unspecified ordering is not imposed | **S3** |
| Rebuild plus 1 mm/yr on every north velocity | Detect a materially wrong trend | **S2** (`S3_REBUILD_NORTH` and external horizontal parity fail) |
| Rebuild declaring a 5-WRMS rather than 3-WRMS method | Detect contract inconsistency | **S1** |
| Rebuild with one JSON observation count altered | Detect cross-file/count inconsistency | **S1** |
| Velocities multiplied by 1000 (metre/mm unit error) | Detect physical/unit catastrophe | **S1** |
| Wrong CSV schema | Malformed input handling | **S0** |
| Empty product directory | Missing-file handling | **S0** |
| Rebuild velocities moved 40% toward kind B, retaining valid contract diagnostics | Exercise significant-improvement and majority logic (not claimed as an independently constructed scientific product) | **S5** |

Reviewer tests (the evaluator as delivered). Every product was built from `task_input/` by an independent implementation of the contract, with honest `method.json` diagnostics:

| Test product | Purpose | Result |
|---|---|---:|
| 17 contract readings and combinations (year length, decimal year, MJD time, filter/offset boundaries, WRMS normalisation, re-admission, worst-k clipping, uncertainty dof, endpoints) | Correct readings | all **S3** |
| Diagnostics under `diagnostics`, `per_station`, or as a list of records; static values nested under `required_static_values`; a second station-keyed block | Open `method.json` layout | all **S3** |
| Uncertainties printed to 3, 4 or 5 decimals; all values in `%.3e` | Open printed precision | all **S3** |
| No sigma filter; no seasonal terms; annual term only; per-component (unsynchronised) masks | Skipped or misapplied steps | all **S2** |
| Unweighted fit; unweighted RMS or σ-normalised RMS clipping; 5-WRMS; no clipping; no offsets; formal, OLS or WRMS²-scaled uncertainty | Misapplied steps | all **S2** |
| Unweighted linear trend on all days, no offsets, no seasonal terms, no filtering | Naive construction | **S2** |
| Missing diagnostic for one station; non-converged flag; NaN velocity; garbage bytes; JSON list | Malformed | **S0** / **S1** / **S0** / **S0** / **S0** |

Results were identical on repeated runs, and each evaluation took about 4 s. For the literal rebuild, independent all-component MAE was 0.1975 mm/yr versus 0.1938 mm/yr for kind A, and it correctly stopped at S3. The reordered product gave the same level. Repeated runs were deterministic. A full positive evaluation took about 3–4 seconds on the supplied runtime, comfortably below two minutes. `py_compile` succeeded, and malformed/missing products emitted one valid JSON object rather than raising an exception.
