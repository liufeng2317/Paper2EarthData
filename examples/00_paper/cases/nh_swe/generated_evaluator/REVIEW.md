# Evaluator review: NH-SWE Kuhtai

## Scope and decision rule

The evaluator grades `nh_swe_kuhtai.csv.gz`, the only artifact supplied to the evaluator under the evaluation contract. The requested PNG and construction record are explicitly not present in the product folder at evaluation time, so they cannot be criteria. The source daily depth file is kind E, the organiser's DeltaSNOW reconstruction is kind C, and held-out snow-pillow SWE is kind B.

Levels are cumulative. Failure of an S1 requirement gives S0; failure of S2 after passing S1 gives S1, and so on. All independent comparisons use the 14 held-out snow years as independent time blocks. Daily samples within a year are never counted as independent. This is below the default 30, but it is all the independent support available (`scale.json`); consequently `pairs = required = 14`. The small sample gives limited power to distinguish close models and cannot establish spatial transferability.

The independent measures follow article Table 3 and Sects. 3.1, 4.1, and 4.2. For every snow year, the evaluator computes daily RMSE, absolute annual peak error, and absolute snowmelt-onset error. The annual snow season is the longest continuous run with SWE above zero; peak is its maximum and onset is the last day attaining that peak, exactly following Sect. 3.1. Annual losses are averaged with equal weight, consistent with the article's warning in Sect. 4.4 against overweighting long series.

## Criteria and thresholds

### S0/S1: requested form and complete support

All are judged and all must pass.

| ID | Requirement / threshold | Source |
|---|---|---|
| `product_readable` | Requested file exists (a symlink inside the product folder counts as the file), is at most 50 MB compressed and 5 MB expanded, has gzip magic, decompresses, is UTF-8, and parses as CSV. | Request, Daily SWE Product; size bounds are evaluator safety bounds far above the reference's 22 kB. |
| `schema` | Columns are exactly `date,swe_mm` in that order. | Request, Daily SWE Product. |
| `row_count` | Exactly 7,305 data rows. | Request, Daily SWE Product. |
| `date_sequence` | All 7,305 date strings equal the source strings, in source order. | Request, Selection and Quality Rules. |
| `finite_nonnegative` | Every SWE value parses as a finite number and is at least zero. | Request, Selection and Quality Rules. |

These checks use the task input rather than the author reconstruction, so no author-specific missing-value pattern or formatting choice is imposed.

### S2: internal consistency and physical plausibility

All are judged and all must pass. They use no kind A/B/C target values. The source snow-depth quality flag (`f_snd`, 40 flagged days) is supplied but its use is left open by the request: a builder may keep those depths or screen them (e.g. interpolate across them). Flagged days and the day-to-day transitions that touch them are therefore excluded from the density and transition checks below; `zero_depth_zero_swe` keeps every day.

| ID | Requirement / threshold | Source and rationale |
|---|---|---|
| `zero_depth_zero_swe` | Maximum absolute SWE on a zero-depth day is at most `1e-6 mm`. | The request requires zero; `1e-6` is a numerical serialization allowance. |
| `physical_density` | On every unflagged positive-depth day, implied bulk density `SWE(mm) / depth(m)` is at most `600 kg m-3`. SWE may be zero at a positive depth. | Article Sect. 3.3 searches maximum density through `600 kg m-3`; the request requires plausible density. No lower bound and no positivity requirement: Sect. 3.2 activates the new-snow module only for `ΔHS > τ`, so a careful builder may leave SWE at zero when depth rises from zero by less than tau (measured: such a reading of the article's own parameters reaches S4). A product that is zero everywhere still fails `accumulation_response`. |
| `accumulation_response` | Zero cases in which depth increases by more than tau (`0.024 m`) but SWE does not increase. | Article Sect. 3.2 new-snow module and Sect. 5.2 tau of 2.4 cm. Holds in every ΔSNOW reading built. |
| `no_mass_gain_on_depth_loss` | At most `0.15` of depth-loss days increase SWE by over `1e-6 mm`; date-block boundaries excluded. `pairs` = snow years spanned (20), `required` = 20. | Sect. 3.2 says compaction/drenching conserve SWE and runoff reduces it. ΔSNOW does, however, add new snow on a day of net depth loss whenever the observed depth exceeds the compacted model depth by more than tau, and how often depends strongly on rho0: measured 0 to 0.122 over rebuilds spanning the article's calibration ranges (rho0 50–200, rho_max 300–600) and three implementation readings; the article's own Table 2 parameters give 0.015, the public-calibration fit 0.014, rho0 = 54 (the Eq. 2 lower clamp) up to 0.093 while still reaching S3. The threshold 0.15 lies above all of these and below the systematic mass gain of smoothed (0.55), lagged (0.22–0.27) or noisy (0.41) series. Judgement from measured spread. |
| `swe_conserved_during_settling` | At least `0.10` of depth-loss days with snow on both days have no SWE loss (`ΔSWE ≥ −0.01 mm`); flagged transitions and the block boundary excluded. `pairs` = snow years spanned (20), `required` = 20. | Article Sects. 3.2 and 4.1: dry compaction and drenching densify without loss of SWE; only runoff (all layers at rho_max) removes mass, and "a period of snow depth decline but no change in SWE can last for many days" is what separates ΔSNOW from regression models. Measured: 0.19–0.92 over ΔSNOW rebuilds across the full parameter ranges (≥ 0.41 for those reaching S3; kind C 0.71); 0.006 for a public-calibration density regression, 0 for any constant-density construction. Threshold chosen below the smallest ΔSNOW value with margin; `−0.01 mm` absorbs float noise only (rounding of a constant value cannot create a loss). |

The two fraction checks are statistics pooled over days; the days are not independent, so they report the 20 snow years of the input as their pairs. The input holds only 20 snow years, so `required` is 20 rather than 30; with all 20 always present after S1, the checks rest on the full input. Their thresholds are set from the spread of whole-series rebuilds on this same record, not from a sampling distribution.

### S3: author level

All four criteria are judged and all must pass. Every criterion reports 14 pairs and requires 14.

| ID | Metric and threshold | Source and rationale |
|---|---|---|
| `daily_dynamics` | Pearson correlation with the kind-C daily reconstruction at least `0.95`. | Article Sects. 3.2 and 4.2 make temporal evolution central. The chosen threshold is deliberately not identity: the tested public-calibration constant-density construction has correlation 0.975 yet is rejected by independent errors, while small method/numerical variants have correlation 1. This is only a broad non-degeneracy safeguard. |
| `independent_daily` | Mean annual daily RMSE no more than the author's mean plus a one-sided 95% Student-t margin across snow years. With the supplied references this is `29.6075 mm` (author mean `25.3048`, margin `4.3027`). | Kind B versus C; article Table 3 and Sects. 4.1–4.2. |
| `independent_peak` | Mean annual peak absolute error no more than the author's mean plus the same type of margin: `53.5620 mm` (`45.1855 + 8.3765`). | Kind B versus C; article Table 3 and Sect. 4.1. Absolute error is used because a near-zero signed bias can hide opposing annual errors. |
| `independent_onset` | Mean annual absolute onset error no more than `14.1275 days` (`8.5714 + 5.5561`). | Kind B versus C; article Sect. 3.1, Table 3, and Sect. 4.1. Absolute error again prevents cancellation. |

The article reports Kuhtai aggregate bias/RMSE values (Table 4 and Appendix C), but those cover the publication's particular period and aggregation. The fixed task references permit direct paired evaluation on the exact held-out subset, so the thresholds use kind B/C and retain the article's variables and definitions. The one-sided t margin is chosen because 14 autocorrelation-separated years are available and it represents uncertainty in the author's mean annual performance. A product may differ substantially from kind C and still pass if its independent daily, peak, and onset performance is author-level.

### S4: better than the author

`better_daily` is judged. Daily SWE is the primary measure because daily SWE is the delivered variable and the article introduces daily RMSE first in Table 3. For each year, product daily RMSE minus author daily RMSE is formed. The mean difference must be less than the negative one-sided 95% paired t margin. Thus improvement must be larger than its snow-year sampling uncertainty, not merely numerically positive. The numeric threshold is product-dependent because paired uncertainty depends on the candidate's annual loss differences; it is printed in the criterion record. Source: scale S4, article Table 3, and kind B/C.

### S5: clearly better throughout

All four S5 checks are judged and must pass in addition to S4:

| ID | Requirement | Source and rationale |
|---|---|---|
| `clear_daily` | Mean paired daily-RMSE difference is below its negative one-sided 95% t margin. | Scale S5, kind B/C, article Table 3. This repeats the inherited principal S4 condition explicitly among all main measures. |
| `clear_peak` | Mean paired peak-absolute-error difference is below its negative one-sided 95% t margin. | Scale S5, kind B/C, article Table 3. |
| `clear_onset` | Mean paired onset-absolute-error difference is below its negative one-sided 95% t margin. | Scale S5, kind B/C, article Table 3. |
| `most_snow_years` | Daily RMSE is lower than the author's in at least 8 of 14 years. | Scale S5 “most blocks”; 8 is the smallest strict majority of the available independent snow years. |

## Open readings and fairness

The request unusually permits empirical, statistical, or process-based construction and permits fitting on the five public years. It therefore does not justify exact agreement with DeltaSNOW, its missing pattern, or its parameter values. The evaluator shares only these consequences across careful readings:

- dates, zeros, non-negativity, and continuity boundaries are fixed by the request;
- a depth gain larger than the article's tau is an accumulation event;
- depth loss cannot systematically create water mass, but ΔSNOW legitimately adds new snow on some net-loss days, at a rate set by rho0;
- settling and drenching do not remove SWE, so SWE stays constant on a substantial share of depth-loss days;
- SWE may be zero at small positive depths, and flagged depths may be kept or screened;
- plausible bulk density cannot exceed the article's calibrated maximum-density range;
- regardless of model family, a successful product must reproduce daily dynamics, peaks, and onset at least as well as the author within uncertainty.

Choices left open include model family, public calibration use, estimator, regularisation, density representation, treatment of sub-tau depth changes, numerical integration, flat-peak convention at floating-point precision, and how to handle flagged but supplied depth values (flagged days are excluded from the S2 transition and density checks). No exact kind-C values, flags, peak dates, or zero-pattern beyond the request's zero-depth rule are required.

The judgement thresholds not fixed verbatim by the article are: `1e-6` numerical tolerance, the 0.15 depth-loss SWE-gain fraction and the 0.10 settling-conservation fraction (both from the measured spread of ΔSNOW rebuilds, above), correlation 0.95, one-sided 95% t uncertainty, and 8/14 for “most.” Their measured or logical reasons are given above. The S3 performance cutoffs themselves are computed from kind B/C, in the preferred threshold-source order.

## Ceiling and untestable properties

The ceiling for the requested one-station product is **S5** because kind B provides independent daily snow-pillow observations for all 14 held-out years, sufficient to test better and clearly-better performance temporally. The evaluator does not claim that S5 establishes performance at other stations or climates.

The references cannot test the PNG's readability/content or the construction record because those artifacts are not supplied to the evaluator. They also cannot test Northern Hemisphere spatial transferability, behavior outside Kuhtai, provenance of code, whether the public calibration protocol was honestly predeclared, or parameter identifiability. The one-station sample cannot separate a genuinely transferable improvement from site-specific fitting. These limitations do not lower the outcome ceiling for the bounded requested Kuhtai series, but they sharply limit generalisation.

## Evaluator tests

Tests were run offline with the delivered evaluator and the supplied references. Products marked "rebuild" come from an independent re-implementation of ΔSNOW (Sect. 3.2, Table 2 constants for eta0, k, k_ov, c_ov, tau) run on the task input with block-wise state reset; its rebuild with the kind-C parameters (rho0 = 108.04, rho_max = 380.34, read off kind C) differs from kind C by 5.3 mm daily RMSE (correlation 0.9998), which is the measured size of an implementation difference.

| Test product | Construction | Result |
|---|---|---|
| Kind C | Rearranged to the requested two-column gzip CSV. | S3 (0.6), stopping at S4 (no improvement over itself). |
| Rebuild, kind-C parameters | As above; also with the new-snow test against raw ΔHS instead of compacted depth, with overburden load excluding the layer itself, with no layer created by a rise from zero below tau, and with flagged depths interpolated. | S4 for all five (daily RMSE 19.3–21.5 mm vs author 25.3). |
| Rebuild, Table 2 original parameters (rho0 81, rho_max 401) | Same variants (no layer below tau from zero, raw ΔHS + no layer below tau, flagged depths interpolated, Sect. 5.2 density correction, rounded to integer mm). | S4 for all (daily RMSE 15.3–18.1 mm). |
| Rebuild, public calibration | rho0/rho_max by 400-point Latin hypercube over the article's ranges, Eq. 1 objective on the public 1992–1996 rows (81.2, 306.7); also the leave-1995-out fold choice (72.8, 364.1). | S3 and S4. |
| Rebuild, other regional guesses | (95, 360) S4; (54, 401) S3; (54, 309), (125, 400), (130, 450), (197, 580) S2, failing held-out daily and peak error. | As listed. |
| Constant density 250.3 (public least squares), 81, 401 | SWE proportional to depth. | S1 (`swe_conserved_during_settling` = 0). |
| Density regression | Density = a + b·day-of-snow-year + c·depth fitted on public years (Hill-type, Sect. 3.5). | S1 (conserved fraction 0.006). |
| ΔSNOW without dry compaction | eta0 → ∞. | S2, failing held-out daily and peak error. |
| ΔSNOW without runoff; without density cap in the scaling module | SWE never decreases while snow lies; bulk density allowed above rho_max. | S1 (densities above ice density, missing accumulation response). |
| ΔSNOW smoothed 7 days, lagged 1 or 3 days, 5 % multiplicative noise | Degraded copies of the original-parameter rebuild. | S1. |
| ΔSNOW without overburden; with tau = 0 | Misapplied sub-steps. | S3 and S4 (see limitation below). |
| Missing file, directory in place of the file, non-gzip bytes, empty gzip, renamed column, extra index column, 7,304 rows, shuffled rows, one NaN, one negative value | Malformed. | S0, with no crash. |
| Symlinked file, UTF-8 BOM | Valid product delivered differently. | Scored normally (S4). |
| Missing reference folder | | S0 `REFERENCE_UNREADABLE`, no crash. |

Limitation: skipping the overburden submodule or setting tau to 0 changes the series less than the legitimate spread of rho0/rho_max choices does, and both remain at least as good as the authors' product against the snow pillow. No criterion can reject them without also rejecting correct readings (tau = 0 gives a depth-loss gain fraction of 0.024–0.42 depending on rho0, overlapping the 0–0.122 of correct readings), so they are not separated. Runtime is about 5 s per product; repeated runs give identical output; nothing is written.
