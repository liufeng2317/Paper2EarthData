# Evaluator review

The evaluator reads columns by name and accepts any finite decimal spelling and either order of the two columns. Row order is not a rewrite: the task explicitly requires source order. The gzip container itself is required. The figure is not scored because the evaluator interface is scoped to the product's data folder and image readability cannot be assessed reproducibly offline; the scientific content represented by the figure is assessed directly from the full series.

## S1 — required records and format (score 0.2)

| Criterion | Check and threshold | Threshold source and rationale |
|---|---|---|
| File and encoding | `nh_swe_kuhtai.csv.gz` must be a readable gzip-compressed UTF-8 CSV. | Task, which names the file, compression, and encoding. |
| Schema | Exactly the named columns `date` and `swe_mm`; column position is ignored. | Task and the evaluator design rule to read by column name. |
| Complete records | Exactly the 7,305 dates from `public_a.csv.gz`, once each and in source order. | Task; dates are matched to the supplied input rather than duplicated as constants. |
| Numeric domain | Every SWE is finite and non-negative. | Task. Missing cells, infinities, and NaNs are not valid SWE estimates. |
| Snow-free days | Absolute SWE at every zero-depth input record is at most `1e-6` mm. | Task requires zero wherever depth is zero. The small tolerance admits decimal serialization noise only. |

## S2 — physical and internal consistency (score 0.4)

| Criterion | Check and threshold | Threshold source and rationale |
|---|---|---|
| Snow representation | At least 99.9% of layered snow days have positive SWE. A layered snow day is a positive-depth day after a within-block depth increase exceeding 2.4 cm since the last snow-free day (or block start). | Article Sect. 3.2: the new snow module creates a layer only for increases greater than tau = 2.4 cm, and after that SWE can fall only through runoff with depth, so it stays positive while depth is positive. Before any such increase, a literal reading leaves sub-tau depth to the scaling module with no layer and zero SWE; the article does not rule this out (69 of 3,990 positive-depth days in the input), so those days are not judged. The 0.1% allowance prevents isolated end-of-pack numerical values from deciding the stage. |
| Bulk density | At least 99% of layered snow days (as above) have implied bulk density from 40 to 610 kg m^-3. | Article Sects. 3.3–3.4 bound fresh/maximum density at 50–600 kg m^-3 (regionalized values 54–580). The widened physical envelope and 1% allowance cover thin-pack end effects measured in both `private_c.csv.gz` and `original_alpine_parameters.csv.gz`; both references exceed the threshold. |
| Accumulation response | For at least 99% of within-block depth increases exceeding 2.4 cm, SWE does not decrease. | Article Sect. 3.2 and Table 2: increases greater than tau = 2.4 cm activate new-snow accumulation. Both rebuild references satisfy this for all such events. Comparisons are never made across the two-year input gap, as required by the task. |

## S3 — author level on independent observations (score 0.6)

The evaluator computes daily RMSE and annual-peak RMSE separately for the `primary` and `transfer` portions of `private_b.csv.gz` (5,065 daily pairs in 14 snow years; the daily pairs are autocorrelated, so the independent units are the 14 snow years, too few for a test of independent pairs). A blank or NaN observation cell is a missing observation: it is skipped, never treated as zero. All four errors must be no larger than the corresponding errors obtained by evaluating `private_c.csv.gz`, the article's regionalized ΔSNOW method rebuilt on the task input, plus 0.5 mm. The task fixes SWE in millimetres but not the number of decimals; rounding a series to whole millimetres changes each value, and therefore each RMSE, by at most 0.5 mm, so this margin keeps the stage independent of the output precision.

This threshold is measured solely from `private_b.csv.gz` (kind `independent_observations`) and `private_c.csv.gz` (kind `rebuild`). It directly implements the requested “as close as the published dataset's own” level. Separate periods prevent success from an accidental fit confined to one part of the record. Daily RMSE and peak RMSE are the article's calibration and evaluation quantities (Sects. 3.3, 3.6, and Table 3). Bias and NSE are not gates, and they are not reported: together with the product's own series they would disclose the held-out observation means and variance. The metrics report only daily-pair and snow-year counts and the four gate RMSEs.

## S4 — materially closer than author level (score 0.8)

All four S3 RMSE quantities must be at most the midpoint between the author-level error (`private_c.csv.gz`) and the site-suited benchmark error (`original_alpine_parameters.csv.gz`) for the same period and metric. In other words, the product must be nearer the benchmark than the author level on every measure. The threshold comes from these two reference quantities and needs no extra improvement factor. The S5 benchmark clears it by construction, and the author rebuild does not.

## S5 — site-suited benchmark (score 1.0)

All four RMSE quantities must be no larger than the corresponding errors measured for `original_alpine_parameters.csv.gz` against `private_b.csv.gz`, plus the same 0.5 mm precision margin as S3. The article Sect. 4.1 states that Kühtai was among the Alpine sites used for the original calibration and that original ΔSNOW parameters outperform regionalized parameters there. Thus this is a principled, stronger benchmark for this bounded Alpine station, not a threshold selected from a submitted product. The 0.5 mm margin again covers output precision (it stays well below the S4 midpoints), and products that outperform the benchmark are accepted.

## Robustness checks

The evaluator is intended to be tested with: gzip streams produced at different compression levels; swapped column order; integer, fixed-point, and scientific float spellings; exact author and Alpine rebuilds; simple constant-density estimates; zero/negative/non-finite values; reordered or missing dates; and perturbations that break accumulation physics. Formatting-only rewrites leave scores unchanged, while structural, physical, and scientific degradations fail at their respective cumulative stages.
