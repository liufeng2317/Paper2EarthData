# Evaluator review

## Scope and interpretation

The evaluator grades `engps_iwv_product.csv`, the data artifact supplied to the
evaluation harness. The request also asks the construction agent for code, a report,
and a figure, but the evaluator specification explicitly says that those figures and
reports are not given in the product folder. They are therefore not used as hidden
S1 requirements.

The independent unit is a `(station, window_id)` station-window. Five-minute rows
inside a three-day window are autocorrelated and are never counted as independent
pairs. The nominal requirement is 30 pairs. There are 288 station-windows in the
manifest and in `scale.json`; after requiring enough observations to estimate a
block statistic, the supplied independent data support 283 IWV blocks and 267 ZHD
blocks. Both exceed 30, so the small-support exception is not used.

The article and request permit several careful readings: QC may use different
station-specific cutoffs and iteration rules; a builder may retain points that an
optional outlier safeguard rejects; pressure-level reductions may differ in
saturation-vapour-pressure formula, humidity clipping, layer quadrature,
vertical-versus-horizontal interpolation order, and extrapolation at the station
height; physical constants may be rounded differently; hourly interpolation has
endpoint conventions. The article's IWV screening (Sect. 2.4: range 0–100 and a
moving-window check) is a safeguard the request does not impose: the request defines
one IWV estimate for every accepted ZTD timestamp and forbids silently deleting rows
for physical-range failure, so a correct product may keep slightly negative IWV.
ZTD is observed until 23:55 on the last day of each window while the last hourly
ERA5 profile is at 23:00 (manifest `end_utc`); a builder may drop those epochs (as
the authors do), extrapolate ERA5, or keep the rows with ERA5-derived values left
empty rather than fabricated. Thus the evaluator never requires the author's
missing-value mask or row count. It requires every output row to trace to raw ZTD, every one of the
288 windows to remain nonempty, and makes author comparisons only on common support.

## Criteria

Levels are cumulative. A failure at a level returns the preceding level. Structural
rules below S3 have `pairs: null`; reference comparisons at S3 and above report the
station-window count and `required: 30`.

### S0 — usable data

- `readable_csv`: the named UTF-8 CSV must exist. Its safety-size Boolean must be 1,
  meaning no larger than 100 MB. Source: the requested filename and evaluator
  runtime judgement; the limit is almost five times the 20.4 MB reference-form CSV.
- `csv_schema`: exact eight columns in order and at least one row. Threshold: Boolean
  1. Source: Expected Outputs in the request.
- `parseable_values`, `finite_values`: all numeric fields and UTC timestamps must
  parse (empty cells parse as missing), and every `ztd_mm` and `ztd_sigma_mm` must be
  finite (fraction 1). Source: the request's typed variables and its rule that every
  row is an observed, accepted ZTD record. Missing ERA5-derived values are judged at
  S1 (`missing_values`), not here.
- `reference_available`, `manifest_read`, and `evaluator_guard` are defensive
  continuation checks, each with Boolean threshold 1. Sources are the supplied
  reference inventory, the requested manifest, and the requirement that malformed
  products be scored instead of crashing. They appear only when ordinary evaluation
  cannot continue.

### S1 — complete requested form

- `support_and_keys`: all 72 manifest stations and all 288 manifest windows must
  occur; every timestamp must be an observed five-minute epoch inside its keyed
  window and have exact `YYYY-MM-DDTHH:MM:SSZ` form; `(station,timestamp_utc)` must be
  unique and lexically sorted; every flag must be `pass`. Threshold: all eight rules
  pass (`contract_rules_fraction = 1`). Source: Selection and Quality Rules and
  Expected Outputs in the request. A nonempty window is required, but no author's
  row count or mask is required because QC is explicitly a construction choice.
- `missing_values`: `era5_zhd_mm`, `era5_tm_k` and `iwv_kg_m2` may be empty only on
  rows after the window's last hourly ERA5 profile (manifest `end_utc`, i.e.
  23:05–23:55 of the last day), where the request forbids both fabricating values and
  silently deleting rows for a time-support mismatch. Elsewhere, and infinite values
  anywhere, are not allowed. Threshold: fraction of offending rows 0. Source: the
  request's Selection and Quality Rules. Reason code
  `MISSING_VALUES_OUTSIDE_ALLOWED_SUPPORT`.
- `numeric_precision`: every non-empty numeric field must have at least four digits
  after the decimal point. Threshold: fraction 1. Source: Expected Outputs in the
  request.
- `raw_traceability`: every ZTD and uncertainty must match a row in
  `gps_ztd_sigma_igs14_2020.csv.gz` at the same key to within 0.0005. Threshold:
  fraction 1. Source: Selection and Quality Rules in the request; 0.0005 is the
  half-unit rounding allowance at four decimal places. Its reason code is
  `RAW_ZTD_TRACEABILITY_FAILED`.

### S2 — internal and physical consistency

- `physical_ranges`: every row must have ZTD 1000–3000 mm and formal uncertainty
  0–6 mm (Article Sect. 2.2); where ERA5-derived values are present, Tm
  208.9–304.9 K (Appendix A) and IWV −1.0 to 100 kg m-2. The upper IWV bound is the
  article's (Sect. 2.4, Appendix A). The lower bound is not the article's 0: the
  request does not impose the Sect. 2.4 IWV screening and forbids silent deletion
  for physical-range failure, and the article itself reports unscreened enGPS
  negatives (Sect. 2.5, down to −0.3 kg m-2 at PHIG). −1.0 kg m-2 is the article's
  6 mm σ_ZTD acceptance limit (Sect. 2.2) times its largest conversion factor
  0.17 kg m-2 mm-1 (Sect. 2.3), i.e. zero IWV within the accepted ZTD error. A rebuild
  without IWV screening has 784 negative rows (EUR2 and TIXG in January) with minimum
  −0.60 kg m-2. ZHD must additionally be positive and at most 3000 mm, a deliberately
  broad physical check chosen by the evaluator; the article fixes its Saastamoinen
  definition but not a standalone range. Threshold: fraction 1.
- `iwv_identity`: recompute Eqs. (1)–(3) using Rv = 461.522,
  k2' = 22.1, k3 = 373900, Tm, and ZTD-ZHD. With ZWD in millimetres and refractivity
  constants in hPa units, the combined unit factor is 1e5. Threshold: maximum
  absolute error 0.02 kg m-2 over rows with ERA5-derived values. Source: Article
  Sect. 2.3, Eqs. (1)–(3). The article
  fixes the identity; the 0.02 allowance is evaluator judgement, comfortably covering
  four-decimal serialization and defensible rounding of constants.

### S3 — author level

- `igra_representative_support` and `isd_representative_support`: common usable
  blocks must be at least 80% of the blocks usable by the author reference, as well
  as at least 30 in absolute count. Source: the request's fixed support and
  no-silent-deletion rules. The 80% threshold is evaluator judgement: it permits far
  more alternative QC loss than the article's reported sub-percent screening rates,
  while preventing cherry-picking a small favourable part of the independent data.
- `method_zhd`, `method_tm`, `method_iwv`: on common timestamps with
  `author_baseline.csv.gz`, calculate each station-window MAE and use its 90th
  percentile. Thresholds are respectively 2.0 mm, 2.0 K, and 0.50 kg m-2, with at
  least 30 station-windows. Source: Article Sect. 2.3 and Appendix C. These are
  judgement thresholds necessitated by the open reduction choices above. Equation
  (6) bounds a 2 K Tm difference to about 1% IWV; the article gives 0.12–0.17
  kg m-2 per mm of ZHD, so 2 mm plus temperature/constant effects fits inside the
  0.50 kg m-2 IWV allowance. The 90th percentile tests spatial and seasonal blocks
  rather than accepting one good global average.
- `igra_mab_author_level`: form centred one-hour means with at least four five-minute
  values exactly as Article Sect. 2.6, then calculate the mean across blocks of the
  absolute block bias against IGRA IWV. Threshold: the author's value on the exact
  same observation pairs plus 1.96 block standard errors, with a minimum margin of
  0.05 kg m-2. Source: Article Sects. 2.6, 4, and 5. On the formatted baseline test,
  283 blocks gave an author value 0.896110 and threshold 0.996268 kg m-2.
- `igra_sd_author_level`: mean station-window SD of IWV errors. Threshold: paired
  author value plus 1.96 block SE, floor 0.05 kg m-2. Same source. In the baseline
  test the author value was 1.193810 and threshold 1.285781 kg m-2 over 283 blocks.
- `igra_correlation_author_level`: mean within-window Pearson correlation with IGRA.
  Threshold: paired author value minus 1.96 block SE, floor 0.001. Source: Article
  Sects. 4 and 5, which report correlation as a validation measure. In the baseline
  test the author value was 0.896724 and threshold 0.872071 over 283 blocks.
- `isd_zhd_author_level`: pair each ISD time with the nearest five-minute ZHD within
  8 minutes and calculate mean absolute station-window bias, requiring at least 12
  observations to form a block. Threshold: paired author value plus 1.96 block SE,
  floor 0.10 mm. Source: Article Sects. 2.6 and 4. The floor reflects pressure/ZHD
  numerical precision. In the baseline test the author value was 1.408186 and the
  threshold 1.610232 mm over 267 blocks.

The statistical margins are recomputed on the product's common pairs. This enforces
the scale's “same pairs” rule and prevents differences in optional QC from changing
the benchmark. Blocks lacking three IGRA soundings or 12 ISD readings are not used;
a sparse submission consequently cannot manufacture nominally independent support.

### S4 — significantly better

- `igra_mab_better`: the IGRA mean absolute block bias must be below the paired
  author's value by more than 1.96 block SE (minimum improvement 0.05 kg m-2), with
  at least 30 blocks. Source: scale S4 and the article's primary MAB validation
  measure. For the baseline pairs the threshold is 0.795951 kg m-2.

### S5 — clearly better throughout

All S4 checks and all of these must pass:

- `igra_sd_clearly_better`: mean block error SD below the author's by more than the
  95% block-SE margin (minimum 0.05 kg m-2). Baseline-pair threshold: 1.101838.
- `igra_correlation_clearly_better`: mean block correlation above the author's by
  more than its 95% block-SE margin (minimum 0.001). Baseline-pair threshold:
  0.921377.
- `igra_block_majority`: strictly lower absolute bias than the author in at least
  60% of station-windows. The scale says “most”; 60%, rather than a bare 50% + one
  block, is the evaluator's stated judgement of a clear majority.

Sources are scale S5 and Article Sects. 4–5. Together these cover bias, variability,
temporal pattern, and spatial/seasonal blocks.

## Ceiling and untestable properties

There is no imposed ceiling below S5. IGRA independently tests the target IWV in up
to 283 usable station-windows, and ISD independently tests the important ZHD
intermediate in 267. This is enough to decide S4 and S5. The references cannot test
the provenance or quality of the requested report, code, or figure because those
artifacts are not passed to the evaluator. They also cannot independently isolate Tm
error; Tm is therefore tested by method agreement and indirectly through IWV, not
claimed as an independent validation result.

## Tests performed

All products used six-decimal serialization and were evaluated by the delivered CLI.

- Formatted `author_baseline.csv.gz` with `qc_flag`: **S3 (0.6)**. It passed all S1–S3
  checks and, correctly, did not claim significant improvement over itself. Runtime
  was about 29 seconds, well below two minutes.
- Alternate-constant method product: same traced ZTD and ERA5 reduction, with IWV
  recomputed using the defensible rounded Rv = 461.5 J kg-1 K-1. It reached
  **S3 (0.6)**. Its 90th-percentile block IWV MAE from the baseline was 0.002224
  kg m-2. This directly tests a reading left open by the request.
- Less-safeguarded method product: the 240,847-row baseline processing chain retains
  910 more rows than the 239,937-row published-product extraction. It reached
  **S3 (0.6)**, demonstrating that the evaluator does not require the published
  missingness mask. The rounded-constant version above supplies the second defensible
  method reading.
- Physically consistent degradation: subtract 20 mm from every ZHD and recompute IWV
  so Eqs. (1)–(3) still close. It passed S2 but stopped at **S2 (0.4)** on method,
  IGRA, and ISD checks. This verifies that closure alone cannot reach author level.
- Sparse product with one genuine, physically valid row in each of 288 windows:
  **S2 (0.4)**. It passes form and physics but has no blocks with enough independent
  temporal support for S3.
- Wrong two-column CSV: **S0 (0.0)** with `BAD_SCHEMA_OR_EMPTY`. An absent CSV also
  returns **S0 (0.0)** with `MISSING_PRODUCT_CSV`. These tests confirm malformed
  products are scored rather than raising an exception.

### Review tests (method rebuilds from the task inputs)

The reviewer rebuilt the product from `task_input/` by Article Sects. 2.2–2.4 and
Appendix C (C1/C2 vertical reduction, Eq. (4) Tm, IDW of four nodes, Eq. (5) ZHD,
hourly-to-5-min linear interpolation), with the open choices varied. Columns give
the p90 station-window MAE against `author_baseline.csv.gz` (ZHD mm / Tm K / IWV
kg m-2) and the level with the candidate evaluator and with this one.

| Product | Readings | p90 MAE | Candidate | This evaluator |
|---|---|---|---|---|
| R1 | full ZTD QC (range, 2×median σ, 15-d 3×IQR, iterated), IWV screening, IDW 1/d, trapezoid Tm with station-level partial layer, Eq. (C5) mixed-phase e_sat, epochs to 23:00 | 0.05 / 0.05 / 0.008 | S3 | S3 |
| R2 | as R1 but ZTD range check only, no IWV screening, ERA5 held after 23:00 (no optional safeguards; 784 rows with IWV down to −0.60) | 0.05 / 0.05 / 0.008 | **S1** | S3 |
| R3 | no ZTD QC, no IWV screening, ERA5 extrapolated after 23:00 | 0.05 / 0.05 / 0.008 | **S1** | S3 |
| R4 | bilinear horizontal, log-pressure vertical interpolation, level-sum Tm, e_sat over water | 0.14 / 1.02 / 0.076 | S3 | S3 |
| R5 | IDW 1/d², log-pressure, level-sum Tm, range-only QC, no IWV screening | 0.18 / 0.13 / 0.030 | **S1** | S3 |
| R6 | R2 with the 23:05–23:55 rows kept and ZHD/Tm/IWV left empty | — | **S0** | S3 |
| D1 | pressure of nearest ERA5 level, no vertical adjustment | 41 / 0.05 / 6.5 | S2 | S2 |
| D3 | Tm from Bevis Tm = 70.2 + 0.72 T instead of Eq. (4) | 0.05 / 5.06 / 0.44 | S2 | S2 |
| D4 | constant Tm = 270 K | — / 19.4 / 2.9 | S2 | S2 |
| D5 / D9 | ZHD +2 mm / −3 mm | 2.02 / 3.02 (ZHD) | S2 | S2 |
| D6 | Tm +2 K | 2.01 (Tm) | S2 | S2 |
| D11 | ERA5 time axis shifted 6 h | 5.92 (ZHD) | S2 | S2 |
| D10b | ERA5 joined by station only (January file for all windows) | — | S1 | S1 |
| N1b | ZHD from a standard atmosphere (no ERA5) | — | S1 | S1 |
| D7 / D8 / D12 | nearest node / stepwise hourly values / ERA5 shifted 1 h | ≤ 0.40 / ≤ 0.23 / ≤ 0.07 | S3 | S3 |

The published product (`author_product.csv.gz` in the request's format) scores S0
with both evaluators: 1.3% of its ZTDs differ from the supplied raw ZTD (up to
5.5 mm, another NGL release), which the request's traceability rule forbids. The
authors' chain on the supplied inputs (`author_baseline.csv.gz`) is the author-level
anchor.

D7, D8 and D12 deviate from the article's interpolation choices, but their effect
on every variable is no larger than the spread between the defensible readings
R1–R5 (and their IGRA/ISD statistics are within 0.01 of the author's), so the
reference data cannot separate them from correct products. Malformed products
(missing, empty, header-only, random bytes, wrong columns, text in a numeric column,
NaN ZTD, NaN or infinite IWV inside the ERA5 support, duplicate keys, unsorted rows,
untraceable ZTD, IWV < −1.0 with a consistent identity) are all scored, at S0 or S1,
with the matching reason code. An 83 MB product was scored in 43 s; ordinary
products take about 32 s.

Runs were deterministic. The evaluator uses no network, creates no files, reads the
product only through `--output-dir`, and reads raw/reference material only through
`--reference-dir`.
