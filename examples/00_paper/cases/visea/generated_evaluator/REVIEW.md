# Review of the VISEA evaluator

*Reviewed version.* This account describes the evaluator delivered in `evaluate.py`. It differs from the candidate in three places:

1. The S3 method-fidelity criterion (stabilized relative RMSE to the author product ≤ 0.35, or the S4 RMSE cutoff) is now a reported diagnostic (`author_relative_difference`, `judged=false`). Rebuilds of the method from the task inputs never come within 0.35 of the author product (they score 1.06–2.76).
2. The S2 `daily_energy_bound` threshold is now 2.0 instead of 1.35. Literal rebuilds of the method reach 1.58.
3. The S1 `coordinates` tolerance is now 1e-4° instead of 1e-6°. Float32 storage of the copied coordinates produces errors of up to 7.3e-6°.

## Decision logic and ceiling

The evaluator grades `visea_et.nc`. The evaluation contract does not supply the representative PNG or the framework reports to the evaluator. Levels are cumulative: failing S1 leaves the product at S0, failing S2 leaves it at S1, and so on. All 68 FLUXNET tower sites are independent spatial units, so reference comparisons use `pairs=68` against the normal requirement of 30. The S5 block criterion uses the 65 sites in IGBP groups that have at least three sites.

There is no evidence ceiling below S5. `independent_observations.nc` is kind B and gives independent same-day tower ET at all 68 sites. It can test whether the main RMSE improves, whether spatial association improves, and whether improvement occurs in most of the represented land-cover blocks. That is enough to decide S4 and S5 for this bounded one-day product. It cannot establish global, multi-day, seasonal, drought or autocorrelation performance, so the score applies only to the requested 68-site date.

What S3 can and cannot establish here is set out under "Sensitivity" below. The tower data decide whether a product's errors are no larger than the author product's. They cannot decide whether the VISEA method was applied.

The same-site author baseline is:

- RMSE against towers: 1.21459937 mm d-1;
- spatial Pearson correlation against towers: 0.26051524;
- across-site standard deviation: 0.87921324 mm d-1.

These differ from the article's figures of about 1.4 mm d-1 RMSE and a mean R of 0.56. The article summarizes many daily observations in 12 land-cover panels at 149 towers; this task is one date at 68 towers. The evaluator therefore takes the main measures from the article and sets their numerical thresholds from the same-pair references.

## Criteria

### S0 — usable/readable core

| ID | Pass threshold | Source |
|---|---|---|
| `file_present` | `visea_et.nc` exists | Request, Expected Outputs |
| `file_readable` | opens as a NETCDF4 or NETCDF4_CLASSIC container; files over 100 MiB are rejected before opening | The request says NetCDF4; 100 MiB is a safety bound far above a 68-by-1 product |
| `core_structure` | dimensions include `time=1` and `site=68`; all six required variables exist; `et` is exactly `(time,site)` with shape `(1,68)` | Request, Daily ET Product |
| `product_arrays_readable` | the prescribed arrays decode without error | Request, readable requested structure |

Missing, unreadable, oversized or structurally incomparable products score S0 without raising an evaluator error.

### S1 — requested form and complete support

| ID | Pass threshold | Source |
|---|---|---|
| `variable_types_dimensions` | `et` is floating point; coordinate variables use the required dimensions | Request, Daily ET Product |
| `site_identity_order` | all 68 `site_id` and public IGBP labels match the task input in exact order | Request: preserve exact site order and copy identifiers |
| `coordinates` | maximum absolute latitude/longitude difference from the task input is at most **`1e-4`°** | The request says to copy the coordinates but fixes no storage type. Float32 storage rounds by up to 7.6e-6° at \|lon\| ≤ 180 (measured: 7.3e-6°). 1e-4° (about 11 m) admits that and stays far below the closest spacing between two sites (IT-CA1/IT-CA2, 0.0032°). |
| `units` | exact strings `mm d-1`, `degrees_north`, `degrees_east` | Request, Daily ET Product |
| `target_time` | the time coordinate, decoded with its own units and calendar, is 2014-09-15 | Request, target date |
| `global_attributes` | exact `task_id`, `target_date`, `validation_fidelity`, and a non-blank `method` | Request, Daily ET Product |
| `complete_support` | 68 of 68 ET values finite | Request: one finite value for every site |

The identifiers and their order come from the kind E task input, not from the author's output pattern. Extra dimensions or variables are harmless when the required structure is present. The request leaves no missing values to the builder: it requires 68 finite values, so `complete_support` admits none.

### S2 — internal and physical plausibility

| ID | Pass threshold | Pairs | Source and reason |
|---|---:|---:|---|
| `physical_range` | every ET value in `[0,15]` mm d-1 | n/a | Explicit request |
| `nondegenerate_sites` | population SD at least `0.05` mm d-1 | 68 (30 required) | The request requires non-degenerate variation across sites. `0.05` is evaluator judgement: well above roundoff, but only 5.7% of the author SD. It excludes constant or nearly constant products without prescribing the author's spread. Correct rebuilds have SD 0.59–1.82. |
| `daily_energy_bound` | for every site, ET divided by the latent-water equivalent of its daily incoming shortwave is at most **`2.0`** | n/a | Article Sect. 2.1, Eqs. (3), (11)–(17). The bound comes from the measured spread between method readings (see below). It is a per-site rule, not a sample estimate. |

The radiation equivalent is `mean(ssrd_hourly) * 86400 / 2.45e6`, in mm d-1. Eq. (12) multiplies the downward longwave by `(1 + Cloud^d)`, so the method's available energy Q can exceed incoming shortwave at cloudy, low-radiation sites. ET/shortwave ratios measured on the reference data:

- author product: maximum 0.727;
- tower observations: maximum 1.184 (RU-SkP);
- reviewer rebuilds of the method with NDVI cloud screening and bounded decoupling factors: up to 1.16;
- 128 literal rebuilds (Brutsaert vapour pressure in hPa, no optional safeguards): up to **1.58** (RU-Cok). 40% of them exceed the candidate's 1.35.

The bound is 2.0, about 25% above the largest measured value, to cover combinations of open choices that were not built. It still rejects gross energy violations; for example, a 15 mm d-1 value at the lowest-radiation site has a ratio of 11.9.

The evaluator deliberately does not require particular IGBP means. The request asks that they be inspected, but neither the article nor a one-variable output fixes their ordering on this date.

### S3 — author level

All judged criteria below use 68 independent tower pairs, with 30 required.

| ID | Pass threshold | Source and reason |
|---|---:|---|
| `tower_rmse_author_level` | RMSE no more than **1.68490739 mm d-1** | Kinds A+B: author RMSE plus 1.96 times its fixed-seed, 10,000-resample site-bootstrap SE (SE 0.23995307). This applies "no larger, within uncertainty" on identical pairs. |
| `tower_spatial_correlation_author_level` | Pearson R at least **-0.06549245** | Article Sect. 2.2 and Fig. 6 make correlation a main measure. The threshold is author R minus 1.96 bootstrap SE (SE 0.16633046). The wide interval reflects the weak power of a single date. |
| `author_relative_difference` | reported only (`judged=false`, no threshold) | Kind A diagnostic: `sqrt(mean(((p - A) / max(A, 0.5))^2))`. See "Why agreement with the author product is not judged". |
| `author_absolute_difference` | reported only (`judged=false`, no threshold) | Kind A diagnostic. |

#### Why agreement with the author product is not judged

The candidate required a stabilized relative RMSE to A of at most 0.35, citing Sect. 2.1.1. That passage, however, describes the 10–30% daily-ET underestimation that the decoupling factor corrects; it is not a tolerance between readings.

The reviewer rebuilt the method from `task_input/` following Eqs. (1)–(17) and Appendices A–D. Eighteen correct readings varied the open choices:

- 10×10 or 5×5 neighbourhood;
- latest-valid or 8-day-mean MODIS state;
- daily NDVI cloud screening, 16-day maximum-value composite, or MOD13 NDVI only;
- cold edge taken as the minimum, the 5% quantile, a fitted edge, or Ts at the highest-NDVI pixel;
- warm-edge estimator, and the NDVI at which T_soil,max is read;
- C_G of 0.3, 0.4 or 0.5;
- white-sky or mean albedo; broadband emissivity rule;
- cosine-fit or two-point daily temperature curve;
- Brutsaert vapour pressure in kPa (as printed) or hPa (as in Brutsaert 1975);
- arid dew-point offset; 3×3 or single-pixel site value;
- with or without the optional safeguards.

Results:

- Every one of the 18 readings has stabilized relative RMSE to A of **1.06–2.76**, and correlation with A of **−0.25 to 0.09**.
- Between themselves, the readings differ by 0.08–2.40 (median 0.51) and correlate at 0.69–0.87.
- Against the towers they are at author level: RMSE 1.09–1.58 against the author's 1.21, R 0.17–0.43 against the author's 0.26.

Naive constructions are *closer* to A than the method rebuilds: NDVI×3 scores 0.96, and fveg×Priestley–Taylor scores 0.74. No tolerance on agreement with A can therefore admit correct readings while excluding naive ones. A tolerance wide enough for the readings (about 2.9) would only reject products that already fail the tower RMSE. Agreement with A is therefore reported, not judged. Without a kind C rebuild, the author's undocumented internal choices cannot be recovered from the article.

#### Sensitivity: what S3 can and cannot establish

S3 here certifies that a product's errors against the 68 towers on 2014-09-15 are no larger than the author product's, within sampling uncertainty. It does **not** certify that the VISEA method was applied. On this date the author product barely beats a constant (R 0.26). Simple constructions that leave the method out match or beat it against the towers, and none of the reference files can tell them apart from correct rebuilds:

| Construction | Tower RMSE | R | Reviewed level |
|---|---:|---:|---|
| NDVI(16-day) × 3 | 1.005 | 0.42 | S3 |
| fveg × Priestley–Taylor | 0.901 | 0.58 | S3 |
| 0.5 × NDVI × shortwave equivalent | 0.927 | 0.54 | S3 |
| IGBP class constants | 1.079 | 0.33 | S3 |
| 0.3 × shortwave equivalent | 1.239 | 0.09 | S3 |
| Author values permuted across sites | 1.422 | −0.03 | S3 |
| Method without the decoupling step (Eqs. 7–9) | 1.096 | 0.50 | S3 |
| Method with fveg forced to 0 | 1.429 | 0.21 | S3 |

These products fall below S3:

| Construction | Tower RMSE | R | Reviewed level |
|---|---:|---:|---|
| Wet-surface Priestley–Taylor everywhere | 1.887 | 0.05 | S2 |
| Method with fveg forced to 1 | 1.764 | 0.03 | S2 |
| W m-2 converted with MJ instead of λ (×2.45) | 2.035 | 0.33 | S2 |
| Daily ET reported per hour (÷24) | — | — | S1 |
| Constant | — | — | S1 |

This is a limit of the reference data (one date, no kind C file), not a choice of thresholds. The candidate's 0.35 criterion did not remove the limit: it also failed every correct rebuild, so its S3 rewarded only products numerically close to A, such as scaled copies of A (A×0.7 and A×1.3 pass it). It never tested whether the method had been used.

### S4 — significantly better on the main error measure

| ID | Pass threshold | Pairs | Source |
|---|---:|---:|---|
| `tower_rmse_significantly_better` | RMSE at most **0.74429135 mm d-1** | 68 (30 required) | Scale S4: author RMSE minus 1.96 fixed-seed site-bootstrap SE |

RMSE is the main error measure because the article validates daily ET with RMSE and quotes its 1.4 mm d-1 value in the abstract and in the Fig. 6 results. The cutoff requires an improvement at the 95% scale, not a one-standard-error or arbitrary percentage improvement. No reviewer-built product reaches it except the tower observations themselves; the best naive construction has RMSE 0.901.

### S5 — clearly better across measures and blocks

| ID | Pass threshold | Pairs | Source |
|---|---:|---:|---|
| `tower_correlation_significantly_better` | Pearson R at least **0.58652294** | 68 (30 required) | Scale S5 and article Sect. 2.2: author R plus 1.96 bootstrap SE |
| `majority_landcover_blocks_better` | lower RMSE than the author in at least **5 of 9** eligible IGBP groups | 65 (30 required) | Scale S5 says "most blocks". CRO, DBF, EBF, ENF, GRA, MF, OSH, SAV and WET have at least 3 sites; the singleton DNF and the 2-site WSA are too unstable for block decisions. |

S5 is cumulative, so a product must also meet the S4 RMSE threshold. Block wins carry no extra significance test because the small within-group samples cannot support one. The already-significant global RMSE and R improvements carry that burden; the block count tests breadth.

## Ambiguities and properties not testable

Careful builders can legitimately differ in many choices:

- warm- and cold-edge selection (the 5×5 neighbourhood in the text versus the supplied 10×10 one), and the regression or quantile estimator;
- daily NDVI cloud screening, and whether the 16-day NDVI is used only after a daily reflectance failure;
- which prior context day is carried forward;
- the phase of the hourly sine/cosine curve;
- the soil heat coefficient, between 0.3 and 0.5;
- the units of the Brutsaert vapour pressure (kPa as printed in Appendix D, or hPa as in the original formula);
- resistance and pressure conventions, how the daily r* and the decoupling factors are bounded, and water-pixel aggregation;
- safeguards for degenerate triangles.

The inputs also omit the direct wind, humidity, dew-point and pressure fields used by some article equations, which forces documented physical fallbacks. Measured on reviewer rebuilds, these choices move site ET by a median of 51% (relative to each other) and leave rebuilds uncorrelated with A. Exact author values, masks, flags and intermediate counts therefore cannot be required, and neither can closeness to A. The request itself removes any ambiguity about final missing values by demanding 68 finite values.

Only the final ET is delivered, so the evaluator cannot directly verify vegetation/soil component closure, individual resistances, EF, air-temperature curves, fallback counts, source coverage, or whether target-day MODIS was accessed. Nor can it validate the requested PNG, because figures are not passed to the evaluator. As shown above, it also cannot tell a VISEA construction from a simple NDVI/radiation proxy of comparable tower accuracy. These limits do not lower the ceiling, because same-day independent ET tests the final scientific quantity. They do limit what an S3–S5 score claims: tower-level accuracy on this date, not method fidelity.

## Tests performed

All products were written as request-conformant NetCDFs in a temporary folder and scored through the command-line interface with the supplied reference directory, by both the candidate and the reviewed evaluator. Method rebuilds use a reviewer implementation of Eqs. (1)–(17) and Appendices A–D on `task_input/` only.

| Test product | Candidate | Reviewed | Purpose |
|---|---|---|---|
| Author ET in the requested schema; also as char-array/NETCDF4_CLASSIC, with an `et` fill value, coordinates from the CSV, and time in hours since 1970 | S3 | S3 | The author product reaches author level and not S4, whatever the format |
| Author ET with float32 latitude/longitude | **S0** | S3 | A legitimate storage type must not fail S1 |
| 18 correct method readings, R0–R13, R16–R18, R20 (open choices listed above, incl. one without any optional safeguard) | **S2** (all) | S3 (all) | Correct readings must reach author level. Tower RMSE 1.09–1.58, R 0.17–0.43, relative difference to A 1.06–2.76 |
| Literal hPa readings without NDVI screening and with unbounded decoupling factors (L1, L2, L4; L3, R14, R15, R19) | **S1** (L1, L2, L4) / S2 | S2 | Physically plausible by construction, so S2; tower RMSE 1.74–2.24 is significantly worse than the author's, so not S3 |
| Naive and step-skipping constructions (table above) | S2 | S3 or below, as listed | Sensitivity; see the limitation above |
| Author × 0.7, author × 1.3, author with near-zero sites set to 0.5 | S3 | S3 | Bounded perturbations of A stay at author level |
| Tower observations encoded as a product | S5 | S5 | S5 is reachable. This is not a permissible production source, only a boundary test. |
| Constant author-mean ET | S1 | S1 | Fails non-degenerate variation |
| 15 mm d-1 at the lowest-radiation site | S1 | S1 | Fails the daily energy bound (ratio 11.9) |
| One NaN | S0 | S0 | Request requires 68 finite values |
| Ten-byte non-NetCDF file; missing file | S0 | S0 | Malformed or missing input is scored, not raised |

Repeated runs give byte-identical output. The evaluator uses a fixed bootstrap seed, reads only its two argument roots, creates no files, and runs offline. Each run takes about 10 s, almost all of it the site interpreter's start-up; that is well inside the two-minute limit.
