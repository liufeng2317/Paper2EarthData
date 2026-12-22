# G3P evaluator review

(Updated by the reviewer.)

## Decision and ceiling

The evaluator can award S0 through S3. Its ceiling is S3 (score 0.6). The only reference product the evaluator reads is the official G3P product (kind A), which shares the inputs and processing lineage. `scale.json` gives the independent support as zero. The raw in-situ files are task inputs (kind E), not a curated reference, and the request itself notes that their sign and scale depend on the monitoring convention. Selecting records, resolving the direction of groundwater levels and converting head to storage would introduce choices that cannot be tested. No available evidence can therefore establish "better than the authors" at S4 or S5.

The S4 and S5 checks appear in the JSON as unjudged (`judged: false`) transparency checks. They never raise or lower a score.

## Interpretation of the method

The fixed scientific operation is article Eq. 1 and Sections 2.3.3–2.3.4:

`GWSA = TWSA - RZSM - SWE - SWS - glacier mass anomaly`.

The supplied component files are already on the 0.5° grid. The four non-TWS compartments already carry the 250 km Gaussian filtering the article names. The evaluator aligns the components by year and month and computes this residual directly (C). It does not compare file bytes, ordering, compression, attributes, or an exact missing-value mask beyond the output support the method requires.

**Comparison target.** C is used when all five component files under `task_input/G3P/G3P_v1.12` can be opened and contain every official month. Otherwise the evaluator compares with A and takes the A–C statistics recorded when C was available (below) as the threshold basis. The `source` of each S3 criterion names the target used. A reference-side read failure is never reported as a product defect.

Careful builders can reasonably differ in these readings:

- subtracting the supplied individually filtered components directly, versus the authors' internal aggregate-then-filter implementation;
- **the anomaly reference (Eq. 6)**: using the supplied component anomalies as they are, re-centring the result on the 04/2002–12/2020 mean, or re-anomalising each component over all of its own months in 04/2002–12/2020 (which include the GRACE-gap months). These differ by a constant per cell;
- **the time axis**: only the 225 GRACE/GRACE-FO months, or a regular monthly axis 04/2002–09/2023 that carries the gap months as missing (or filled);
- floating-point precision, NetCDF packing, chunking and the order of the algebra;
- coordinate order, and `[-180, 180)` versus `[0, 360)` longitude;
- the variable name and the spelling of the water-equivalent unit (mm, kg m-2, or a declared cm or m);
- whether the optional uncertainty is emitted: the article describes it, but the request's expected output specifies no uncertainty variable or schema;
- the layout and column names of the two requested validation CSV files;
- decisions in the bounded in-situ inspection, including excluding every well. A header-only in-situ table is therefore accepted.

How these readings are measured and accommodated:

- **Algorithmic and precision differences.** A and C differ by RMSE 3.444271 mm, MAE 0.449503 mm and correlation 0.9988292 over 13,279,050 valid cell-months. Both are accepted.
- **Baseline readings.** These are removed from the S3 comparison by centring both sides on the article's baseline period, and are judged once, at S2.
- **Coordinate conventions** are normalised before comparison.
- **Units** are converted to mm.
- **Extra months** beyond the 225 official months are allowed and are not judged.

## Criteria by level

A product reaches a level only if every judged criterion at that level and at every level below it passes.

### S0 — usable files

| ID | Check and threshold | Source |
|---|---|---|
| `files_present` | All three named data files exist: the NetCDF and both CSV files (3/3). | Request, Expected Outputs. |
| `product_readable` | The NetCDF, its coordinates, a GWSA data variable with a recognisable water-equivalent unit, and both CSV files can be parsed. Malformed input returns S0 rather than raising. | Request, Expected Outputs; evaluator robustness requirement. |

The GWSA variable is found in this order:

1. a 3-D variable named `gwsa` (any case);
2. the only 3-D variable whose name, standard name or long name identifies a groundwater storage anomaly;
3. the only 3-D data variable that is not an uncertainty.

Accepted units are mm, millimetre(s), mm weq or mm water equivalent and similar spellings, and kg m-2, all taken as mm. A declared cm or m is converted to mm. Rate units such as mm/month are rejected.

### S1 — requested form and coverage

| ID | Check and threshold | Source |
|---|---|---|
| `netcdf_schema` | A 360×720 global 0.5° latitude/longitude grid. Unique monthly time stamps that include all 225 official observation months from April 2002 to September 2023; other months are allowed and are not judged. One GWSA variable on time/latitude/longitude, in water-equivalent depth. Coordinate ordering is unrestricted. | Request, Construction Workflow; article Table 1 and Section 2.3.4. |
| `csv_nonempty` | Both CSVs parse with at least one column. `validation_against_official_g3p.csv` holds at least one record. The in-situ table may be header-only, since no usable wells is an allowed outcome. | Request, Validation Requirements and Expected Outputs. |
| `required_support` | At least 99.9 % of the official output land cell-months are finite. | Article Sections 2.3.1 and 2.3.4 require data for all output-mask land cells. |

The 99.9 % coverage threshold is the evaluator's judgement. Exact equality would make isolated encoding differences fatal; the 0.1 % allowance tolerates them without accepting a materially incomplete global product. The official support has 59,018 valid cells in every available month. It excludes Greenland along its coastline and keeps Iceland, Svalbard and Ellesmere Island. The supplied components already carry this support (the direct rebuild C passes), so no builder-made coastline or Greenland definition is needed.

### S2 — consistency and plausibility

| ID | Check and threshold | Source |
|---|---|---|
| `mask_consistency` | Finite values outside the official output support are at most 0.5 % of the required support. | Article Sections 2.3.1 and 2.3.4 exclude ocean, Greenland and Antarctica. |
| `physical_range` | No finite GWSA value has an absolute magnitude above 2,000 mm water equivalent. | Physical-plausibility judgement. |
| `anomaly_baseline` | The median across cells of the absolute 04/2002–12/2020 cell mean is at most **4 mm**. `pairs` = 30°×30° blocks holding a mean; `required` = 30. | Article Section 2.3.2, Eq. 6. |

These thresholds are not fixed by the article and were chosen as follows:

- **Outside-mask allowance (0.5 %).** It avoids forcing the authors' exact coastline pattern of missing values while rejecting an ocean-filled grid.
- **Range bound (2,000 mm).** It is almost twice the official maximum absolute value (1,030.39 mm), so it detects unit or fill-value failures rather than clipping scientifically unusual extremes.
- **Baseline tolerance (4 mm).** This is the reviewer's judgement, placed between measured readings:
  - the article's own reading (A, or the result re-centred on the GRACE months) gives 0.0001 mm;
  - re-anomalising each component over all of its months in the period gives 2.75 mm. This is a proxy built from A interpolated across the gaps, because the component series could not be read during review;
  - using the full-period 04/2002–09/2023 mean instead of the article's stated period gives 4.96 mm and is rejected.

  The statistic is a median over cells, so its independent units are spatial blocks: 49 for the full support.

### S3 — author-level method reproduction

The comparison uses all mutually finite cell-months over the official months. Before the statistics are computed, each cell's mean over the 04/2002–12/2020 months where both sides are finite is removed from both the product and the target. This applies Eq. 6 identically to both sides, so the anomaly reference (judged at S2) does not count against the method. The A–C statistics that set the thresholds are computed the same way when C is available.

Independence is counted conservatively as non-empty 30°×30° spatial blocks. There are 49 such land blocks, each far larger than the article's 250 km filter scale, so `pairs` = 49 and `required` = 30 for each S3 criterion.

| ID | Check and threshold | Source |
|---|---|---|
| `method_rmse` | Centred RMSE to the target ≤ `1.25 × RMSE(A,C) + 0.25 mm` (4.555 mm with the recorded A–C value). | Article Eq. 1 and Sections 2.3.3–2.3.4; measured A–C difference. |
| `method_mae` | Centred MAE ≤ `1.25 × MAE(A,C) + 0.10 mm` (0.662 mm with the recorded value). | Article Eq. 1; measured A–C difference. |
| `spatiotemporal_pattern` | Centred Pearson correlation ≥ `max(0.95, corr(A,C) − 0.002)` (0.99683 with the recorded value). | Article Sections 3.1–3.3 emphasise spatial and temporal patterns; measured A–C difference. |

The 25 % plus small absolute margins and the 0.002 correlation margin are the evaluator's judgement. Once the baseline is removed, the legitimate differences measured are numerical (int16 packing at 0.1 mm: RMSE 0.029 mm) or the A–C difference itself. Misapplied or missing steps lie well outside the thresholds: double filtering gives 6.6 mm RMSE and 4.1 mm MAE, and omitting the compartments (TWS only) gives 84 mm and 51 mm. RMSE checks magnitude and extremes, MAE checks typical values, and correlation separately checks the spatio-temporal pattern. No criterion requires identity with A or C.

### S4 and S5 — unjudged

| ID | Reported check | Why unjudged |
|---|---|---|
| `independent_improvement` | Independent reference available: 0, threshold 1. | `scale.json` independent support is zero; S4 needs an independent main measure. |
| `broad_independent_improvement` | Independent blocks available: 0, threshold 30. | No independent blocks exist to establish improvement in most blocks, regions or periods. |

## What cannot be tested

The evaluator cannot test:

- absolute groundwater accuracy or superiority to G3P;
- regional agreement with wells;
- the truth of narrative validation claims in flexibly structured CSV files;
- the reproducibility of an agent's code or report, which are not delivered to the evaluator;
- uncertainty propagation, when the optional uncertainty variable is absent;
- the values a product gives in months outside the 225 official ones;
- whether a product's anomaly reference is exactly the article's (only to within the S2 tolerance).

It also cannot infer whether a numerically matching product was built independently or copied: the construction prohibition is a process requirement that the delivered data files cannot reveal.

## Tests performed

**Review environment.** The component files under `task_input` exist but cannot be opened, so the evaluator ran in its A-fallback mode on `input/reference`. The component path was exercised on a synthetic reference folder: TWS = A, SWS/SWE/RZSM = 0, and Glacier = N(0, 24 mm) on 2 % of cells, which gives an A–C RMSE of about 3.4 mm. All products were built from A in a temporary folder, and A stands in for C (A–C MAE 0.45 mm). Times were measured on a shared machine.

| Product | Expected | Result (fallback to A) |
|---|---|---|
| Official A, renamed, with minimal CSVs | correct | S3; 19 s |
| A rewritten as float32, zlib, default chunks | correct | S3; 18–25 s (the candidate took 81 s on the same file) |
| A, int16 packed at 0.1 mm, ascending latitude, 0–360° longitude | correct | S3; centred RMSE 0.029 mm |
| A on a 258-month axis, gap months NaN / gap months interpolated | correct (time-axis reading) | S3 / S3 |
| A with units "mm water equivalent" and variable `GWSA_mm` / values in m with units "m" | correct (formatting) | S3 / S3 |
| A with a header-only in-situ CSV | correct (no usable wells) | S3 |
| A re-centred on 04/2002–12/2020 GRACE months | correct (baseline reading) | S3; S2 baseline 0.000 mm |
| A with component-wise all-month baseline (proxy) | correct (baseline reading) | S3; S2 baseline 2.75 mm |
| A re-centred on the full 04/2002–09/2023 period | misapplied Eq. 6 period | S1; baseline 4.96 mm > 4 mm |
| A smoothed again with a ~250 km Gaussian (double filtering) | misapplied filter | S2; 6.57 / 4.12 mm, r 0.9963 |
| A × 0.9 | wrong amplitude | S2; 7.02 / 4.81 mm |
| A shifted by one month | misaligned months | S2; 39.1 / 26.5 mm, r 0.844 |
| All zeros | naive | S2; 70.2 / 48.1 mm |
| Per-cell monthly climatology of A | naive (no interannual signal) | S1; baseline 5.03 mm, 55.6 / 37.5 mm, r 0.610 |
| Text in place of the NetCDF; zero-byte CSV; 10×10 grid; time without units; 2-D variable | malformed | S0, `UNREADABLE_OR_MALFORMED_PRODUCT` |
| Empty or missing product folder | missing | S0, `MISSING_REQUESTED_FILE` |

On the synthetic reference (component path, six files read):

| Product | Result |
|---|---|
| A, the original file and the float32 copy | S3; centred 3.370 mm RMSE against thresholds of 4.463 / 0.572 / 0.99685; 25–27 s |
| Component-wise baseline proxy | S3 |
| Double-filter proxy | S2 |

The candidate author's own tests with the real components remain informative:

- the direct C rebuild reached S3;
- the TWS-only product had RMSE 84.1 mm, MAE 51.4 mm and correlation 0.688 against C, all failing. Centring removes only the per-cell mean, not these compartments' seasonal cycles.

Two runs on the same product gave byte-identical JSON. The evaluator reads whole compressed time-chunks at once, so a product with large time-chunks is decompressed only once. It keeps the product, the target and A on the 59,018 support cells in memory (about 160 MB in float32), prints exactly one JSON object, writes no files, and converts every product-read or comparison exception into an S0 result.
