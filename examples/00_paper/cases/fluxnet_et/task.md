# Prolonged Daily Latent Heat Flux at Three FLUXNET Sites, 2015–2022

## Objective and intended use

Construct a seamless daily mean latent heat flux (LE) series for the eddy-covariance sites `US-MMS`, `US-Ne1` and `US-NR1` from 2015-01-01 through 2022-12-31, beyond the end of their FLUXNET2015 records. The prolonged values must be estimated from each site's historical daily LE and from meteorological and vegetation predictors that are available for both the historical and the target period.

The product is intended as a benchmark-style extension of tower evapotranspiration records for evaluating global ET models and products. It is a bounded three-site construction. It is not a reproduction of the 64-site global dataset, a gap-filling of half-hourly records, or a set of new tower measurements.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Inputs

Use only the following read-only input directory:

`input`

The core input files are:

- `input/daily_predictors_and_training.csv.gz`: one row per site and local calendar date with `site_id`, `date`, `row_role`, seven predictors (`ta_c`, `ws_m_s`, `rh_percent`, `sw_in_w_m2`, `lw_in_w_m2`, `pa_kpa`, `ndvi`), the historical daily label `le_training_w_m2` (W m⁻²) and its daily missing ratio `training_missing_ratio` (0–1). The 10,164 `training` rows cover 2000–2014; the 8,766 `target` rows cover 2015–2022 and carry no labels;
- `input/source_lineage.json`, `source_lineage.md` and `README.md`: provenance of every column (FLUXNET2015, ERA5-Land, MODIS MYD13Q1.061).

Differences between these inputs and the sources used in the published method:

- the scope is reduced to 3 of the 64 sites and to the forward prolongation period 2015–2022; the published product covers 2000–2022;
- the predictors are supplied as a pre-aligned daily table: the published workflow's site extraction, conversion to local time, debiasing of ERA5-Land against tower meteorology and daily resampling of MODIS NDVI have already been applied, and the raw ERA5-Land and MYD13Q1 data are not supplied;
- the historical labels are supplied as daily values with their daily missing ratio; the half-hourly FLUXNET2015 records, their quality flags and the auxiliary tower meteorology are not supplied;
- the published code and product are not supplied.

Inspect distributions, missingness, time support and site differences before modelling. Do not use the network, tower observations after 2014, other evapotranspiration products, or any published version of this dataset. Leave the input file unchanged.

## Construction requirements

Choose and implement a deterministic construction appropriate for the data, and document the choices and the reasons for them. Use the supplied predictors for both fitting and prediction, never target-period labels or information derived from target-period outcomes. Select any model settings with a declared validation design whose candidates are fixed before fitting, and report the validation results. Report how far the target-period predictors lie outside the training range.

Keep every target site-date. Do not smooth, clip or replace predictions with climatology to make the series look plausible. Use fixed seeds and deterministic ordering throughout.

## Required product

Create one core product named `daily_le_prolonged.csv.gz`, a gzip-compressed UTF-8 CSV with exactly this header:

```text
site_id,date,le_w_m2
```

It contains exactly 8,766 unique rows: sites in the order `US-MMS`, `US-Ne1`, `US-NR1`, and for each site all 2,922 dates from 2015-01-01 through 2022-12-31 in ascending `YYYY-MM-DD` order. `le_w_m2` is the daily mean latent heat flux in W m⁻², finite and within the broad physical range [−100, 350]. Do not add other columns.

Also write `method.json`, a JSON record of the input hash, predictors, training rows used per site, the validation design, candidates and results, selected settings, seeds, predictor-shift diagnostics and limitations, and `solution.py`, the complete script that regenerates the product from the input directory. A representative figure, for example a smoothed daily LE series for each site over 2015–2022, may be supplied as a supporting diagnostic; its size and layout are not acceptance criteria.

## Quality and interpretation

Before finishing, reopen the CSV and verify the header, row count, order, uniqueness, date completeness, finiteness and range, and that each site's series shows a plausible seasonal cycle and response to radiation rather than a constant or degenerate pattern. Report anomalies rather than hiding them.

The prolonged LE is a statistical estimate conditional on the supplied predictors and each site's historical relation between them and LE. Validation on the training period is not independent evidence for 2015–2022, and the values are not tower observations.
