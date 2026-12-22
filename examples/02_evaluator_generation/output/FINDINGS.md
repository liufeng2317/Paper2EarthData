# Findings: review of the Kühtai SWE evaluator

The corrected copy is in `output/evaluator/`. Only `evaluate.py` and `REVIEW.md` changed. `evaluator.json` and `reference/` are unchanged.

## Changes

### 1. S2 judged days that a correct reading leaves at zero SWE (relaxed)

**Finding.** S2 required positive SWE on 99.9% of all positive-depth days and a bulk density of 40–610 kg m^-3 on 99% of them. Article Sect. 3.2 says the new snow module is "activated if ΔHS(t) > τ" (τ = 2.4 cm) and that the scaling module handles |ΔHS| < τ. Under a literal reading, a snowpack that starts with a sub-τ depth (for example 0 → 1 cm) has no layer, so SWE is 0 until the first increase greater than τ. The article does not rule this out; the reference rebuilds, by contrast, start a layer whenever depth leaves zero. In the input, 69 of 3,990 positive-depth days (1.73%) fall before any increase greater than τ in their episode. The candidate therefore failed such a product at S2:
- the snow-representation fraction was 0.983, below the 0.999 gate;
- the density fraction was 0.983, below the 0.99 gate.

**Change.** Both checks now apply to *layered snow days* only. A layered snow day is a positive-depth day after a within-block depth increase greater than 2.4 cm since the last snow-free day or block start. The gap between blocks resets this state, so none is carried across it. After the new snow module has created a layer, the article's model can lose mass only through runoff with falling depth. So SWE stays positive while depth is positive, and the check still holds for every ΔSNOW reading. The bounds, fractions and accumulation check are unchanged. A new metric, `layered_snow_days`, is reported.

**Effect** (all days after the first increase greater than τ taken from the rebuilds, earlier days set to zero):

| Product | Candidate score | Corrected score |
|---|---|---|
| Alpine rebuild, literal-τ variant | 0.2 | 1.0 |
| Author rebuild, literal-τ variant | 0.2 | 0.6 |

The unmodified rebuilds score the same under both evaluators (1.0 and 0.6).

### 2. The S4 threshold (80% of author level) was not derived (re-derived)

**Finding.** The review sheet itself calls the 20% improvement "evaluator judgment". The factor does not come from the article, the task or a reference quantity, and it is uneven relative to the site-suited benchmark. Taken as a fraction of the way from the author error to the benchmark error, the 80% line sits at:

| Period and metric | Position of the 80% line |
|---|---|
| transfer daily | 73% |
| primary daily | 55% |
| primary peak | 51% |
| transfer peak | 36% |

**Change.** "Materially closer than author level" now means the product is nearer the site-suited benchmark than the author level on every measure. Each of the four RMSE values must be at most the midpoint between the `private_c.csv.gz` error and the `original_alpine_parameters.csv.gz` error for the same period and metric. These are the two reference quantities that S3 and S5 already use.

**Effect.**
- The author rebuild still fails S4.
- The Alpine rebuild still passes.
- An average of the two rebuilds passes both versions of S4 (0.8 in both).

### 3. A missing independent observation broke S3 for every product (reader fix)

**Finding.** `validation_metrics` parsed every `observed_swe_mm` cell with `finite_float`. A single blank or NaN cell in `private_b.csv.gz` raised an error, the held-out assessment was "not completed", and every product was capped at 0.4. The task treats blank SWE cells as missing observations, not as zero.

**Change.** Blank or NaN observation cells are skipped, so they form no pair and are never read as zero. The current `private_b.csv.gz` has no blank cells, so scores on it are unchanged.

**Effect.** With one blank and one NaN cell injected into a copy of `private_b`:

| Evaluator | Alpine rebuild score | Pairs used |
|---|---|---|
| Candidate | 0.4 | — |
| Corrected | 1.0 | 5,063 |

### 4. The S3–S5 metrics disclosed held-out observation statistics (removed)

**Finding.** S3–S5 reported each product's daily bias, NSE and annual-peak bias per period, alongside the RMSEs. Bias is modelled minus observed. A product knows its own series and the held-out snow years, so one evaluation gives back reference values:
- observed mean SWE: the product's own mean minus the daily bias;
- observed mean annual peak: its own mean peak minus the peak bias;
- the variance of the observations: from RMSE and NSE.

With the Alpine rebuild as the product, I recovered the mean observed annual peak exactly (390.14 and 347.86 mm, primary and transfer). The mean observed daily SWE came back within 1 mm (113.1 vs 113.7, 103.0 vs 102.3 mm). None of these three quantities is a gate; the review sheet calls them "diagnostic".

**Change.** `validation_metrics` now returns only the gate quantities and the counts: `independent_pairs`, `snow_years`, `daily_rmse_mm` and `peak_rmse_mm`. The `independent_pairs` path in `evaluator.json` is unaffected. No score changes.

### 5. The S3/S5 margin (0.1%) was not derived from the precision the task allows (re-derived)

**Finding.** S3 and S5 compare against a reference error with a relative margin of 0.1%, said to absorb "serialization differences". The task fixes SWE in millimetres but not the number of decimals, so writing whole millimetres is a legitimate encoding. I rounded both rebuilds to whole millimetres. The transfer-period peak RMSE moved by up to 0.17 mm (Alpine rebuild). The 0.1% margin there is 0.018 mm. The rounded rebuilds kept their scores only because the shifts happened to be negative. The sign depends on how seven annual maxima round, so a reproduction of a reference level could lose S3 or S5 through its decimal count alone.

**Change.** The margin is now an absolute 0.5 mm, constant `PRECISION_MARGIN_MM`. Rounding to whole millimetres changes each value by at most 0.5 mm, so it changes each RMSE (daily and peak) by at most 0.5 mm. The margin is far below the S3–S4 and S4–S5 gaps (smallest gap: 3.0 mm, transfer daily RMSE), so the ladder keeps its order. S4 (midpoint) has no margin: no reference sits on its line.

**Effect.** Whole-mm and 0.1-mm spellings of both rebuilds score the same as the originals (0.6 and 1.0). Unlike before, this no longer depends on the sign of the rounding shift.

## Checked, no change

- **S1.** Columns are found by name in either order, and any finite decimal spelling is accepted; I confirmed this with swapped columns, scientific notation and compression level 1 (score unchanged). gzip, UTF-8, the exact column set, the 7,305 dates in source order and `YYYY-MM-DD` are all fixed by the task. Negative values give S0.
- **Zero rule.** The 1e-6 mm tolerance on zero-depth days applies the task's "zero wherever the snow depth is zero" and allows only serialization noise.
- **Accumulation check.** τ = 2.4 cm comes from article Table 2. Input depths are whole centimetres, so "> 0.024 m" is unambiguous. Comparisons never cross the gap. No ΔSNOW module lowers SWE on a depth increase.
- **Density bounds.** The 40–610 kg m^-3 envelope with a 1% allowance widens the article's ρ0/ρmax ranges (50–600). Article Sect. 5.2 acknowledges artificially low densities after sub-τ increases. Both rebuilds clear it with wide slack, and so does the literal-τ reading once change 1 is in place. I left it as is.
- **Author level (S3).**
  - `private_c.csv.gz` is the article's regionalised ΔSNOW, which the published dataset uses. It is rebuilt on the task's own 7,305 rows: depths are identical to the input, depth and SWE are zero on both sides of the gap, and snow year 2012 (sensor outage) is excluded from scoring.
  - Its implied parameters (ρ0 ≈ 108, ρmax ≈ 380 kg m^-3) lie within the article's regionalised bounds (54–197, 309–580).
  - Its held-out errors (daily RMSE 31.8 / 20.5 mm, peak RMSE 54.6 / 41.1 mm, primary / transfer) match the article's Table C1 Regio values for Kühtai (37.3 and 58.5 mm).
  - It uses none of Kühtai's SWE observations, so it is a fair floor for readings that calibrate on 1992–1996. (Its margin is change 5.)
- **S5.** The Alpine rebuild uses the article's Table 2 parameters, which can be reproduced from the article and the task input. Article Sect. 4.1 names it as the better configuration at Kühtai. It is a reference quantity, not a threshold measured on a submitted product.
- **Leakage.** The `reasons` contain no numbers. Author and benchmark errors, the S4 midpoints and observed values are never emitted, and reference-read exceptions are not echoed. The bias and NSE diagnostics did leak observation statistics; they are removed (change 4).
- **Figure.** The task asks for a figure, but it is not scored. The evaluator only reads the product's data folder, and the review sheet states this limit. I made no change.

## Regression run of the final evaluator

| Product | Candidate | Corrected |
|---|---|---|
| Author rebuild (`private_c`) | 0.6 | 0.6 |
| Author rebuild, whole mm, swapped columns | 0.6 | 0.6 |
| Author rebuild, literal-τ variant | 0.2 | 0.6 |
| Alpine rebuild | 1.0 | 1.0 |
| Alpine rebuild, whole mm, swapped columns | 1.0 | 1.0 |
| Alpine rebuild, literal-τ variant | 0.2 | 1.0 |
| Mean of the two rebuilds | 0.8 | 0.8 |
| Constant density 300 kg m^-3 | 0.4 | 0.4 |
| One negative value / one blank value / dates reversed | 0.0 | 0.0 |
| Alpine rebuild, `private_b` with one blank and one NaN observation | 0.4 | 1.0 (5,063 pairs) |
