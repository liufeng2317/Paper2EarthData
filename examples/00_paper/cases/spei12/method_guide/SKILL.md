---
name: spei12
description: How the dataset 'Bounded-grid monthly SPEI-12, 1981–2022' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Bounded-grid monthly SPEI-12, 1981–2022: how it was built

## What this task is

This product contains monthly 12-month Standardized Precipitation Evapotranspiration Index values for the supplied 20×20, 0.05-degree cell-centre grid spanning 40–41°E and 5–6°N. It preserves all 504 month-start timestamps from January 1981 through December 2022.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

The monthly climatic water balance was taken as precipitation minus PET and summed over a trailing 12-month window.
A sum was formed only when every month in the window was finite and flagged valid, so January-November 1981 are missing
by construction and no input was imputed. At each grid cell the accumulated values were grouped by ending calendar month,
and a three-parameter log-logistic distribution was fitted to each group with unbiased probability-weighted moments
(the L-moment convention of established SPEI practice). The fitted cumulative probability was mapped to the standard
normal scale with the inverse normal CDF, after clipping probabilities to [1e-10, 1-1e-10] to avoid infinite tail
values. Fits that failed the parameter validity checks were left missing rather than replaced by defaults.

Steps:

1. **construct_spei12** (construct): Accumulate water balance, fit calendar-month log-logistic distributions, transform, and plot. Reference script: `scripts/reference/construct_spei12.py`.
2. **validate_product** (evidence): Check structure, masks, fitted standardization, numerical range, and PNG decoding. Reference script: `scripts/reference/validate_product.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| water_balance | Monthly precipitation minus monthly PET, summed over a trailing 12-month window; the first 11 months are missing. | This is the published SPEI climatic water-balance convention and preserves a causal 12-month accumulation. | high |
| seasonal_fitting | Fit accumulated values independently for each ending calendar month and grid cell. | Calendar-month fitting removes the seasonal distribution while retaining cell-specific climate. | high |
| distribution_estimation | Three-parameter log-logistic distribution fitted by unbiased probability-weighted moments (L-moments). | The article identifies log-logistic with robust L-moment parameter estimation; unbiased PWMs are the established SPEI implementation convention. | high |
| tail_handling | Clip fitted probabilities to [1e-10, 1-1e-10] before the inverse-normal transform. | Prevents infinite floating-point normal scores without affecting ordinary probabilities. | low |
| missingness | A 12-month sum is defined only when every month is finite and valid_input equals one; failed fits remain missing. | Imputation and fallback values are excluded by the product definition. | high |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| monthly_precipitation_pet.nc | NetCDF4 | precipitation (mm month-1); pet (mm month-1); valid_input (1) |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| accumulation_months | 12 |
| minimum_fit_sample | 20 |
| probability_clip | 1e-10 |
| target_date | 2015-12 |
| figure_color_limit | 2.5 |
| figure_dpi | 160 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

A separate step checked the NetCDF structure (dimensions, format, data type, metadata, and coordinates identical to the
input) and that the first 11 months and every window with an unusable input month are missing. It tested the
calendar-month standardization by pooling values across cells for each month (absolute mean at most 0.20, standard
deviation within 0.25 of one), required finite values with absolute SPEI at most 7, and decoded the representative
figure. These checks are construction-oriented: they show that the implementation behaved coherently and do not compare
the index with independent observations.

Full record: `references/checks.md`.

## Lessons and limits

`spei12` is dimensionless (`units="1"`); negative values indicate a drier standardized climatic water balance and positive values a wetter one. This is a bounded reconstruction conditional on the supplied precipitation, PET, missingness, period, and fitted distribution. It is not a global reconstruction and is not direct evidence of soil moisture, streamflow, crop loss, or drought impacts. Internal construction checks and plausible ranges are not independent observational validation.
Results depend most on: water_balance, seasonal_fitting, distribution_estimation, missingness (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct_spei12.py | Accumulate water balance, fit calendar-month log-logistic distributions, transform, and plot. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate_product.py | Check structure, masks, fitted standardization, numerical range, and PNG decoding. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_spei12` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
