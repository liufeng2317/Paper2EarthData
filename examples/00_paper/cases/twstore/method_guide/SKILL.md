---
name: twstore
description: How the dataset 'TWSTORE monthly reconstruction, 1984–2020' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# TWSTORE monthly reconstruction, 1984–2020: how it was built

## What this task is

This dataset contains a bounded, paper-aligned reconstruction of monthly terrestrial-water-storage anomaly (TWSA) on the supplied 0.5° land sampling grid. It is conditional on the supplied regional EOF basis, public 2003–2010 GRACE-derived PC targets, climate predictors, and SLR–DORIS mode series; it is not a byte-identical reproduction of unpublished TWSTORE processing.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Each (region_id, mode_id) principal component (PC) of the supplied regional EOF basis was predicted from climate
predictors by its own variance-weighted ridge regression, trained on the 96 public GRACE-derived PC targets of 2003-2010
with clipped inverse-variance observation weights and no pooling across regions. Four contiguous held-out blocks with
three-month exclusion gaps, with scaling fitted within each fold, tuned the ridge penalty and compared a climate-only
with a climate-plus-SLR-DORIS candidate; the SLR candidate was kept only when held-out RMSE improved by at least 1% (306
of 672 modes). The predicted PCs for 1984-2020 were synthesized on the supplied grid exactly as
PC x eof_loading x sqrt(area_weight) within the declared region, with no interpolation or spatial extension. PC
uncertainty combines gap-blocked residual variance by calendar month, a target-observation variance contribution and
climate/SLR model disagreement; regional-mode errors are assumed independent, grid variance is propagated with squared
linear coefficients, and the global envelope is aggregated in mode space so cells sharing a mode are not treated as
independent.

Steps:

1. **construct** (construct): Audit inputs, validate regional-mode models, fit all modes, and synthesize the supplied grid Reference script: `scripts/reference/construct.py`.
2. **figure** (construct): Reopen the completed NetCDF and create the scientific overview Reference script: `scripts/reference/figure.py`.
3. **validate** (evidence): Reopen and validate scientific and storage requirements Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| model_family | variance-weighted deterministic ridge per regional mode | Stable with 96 labels, deterministic, explicit preprocessing, and no cross-region pooling. | medium |
| temporal_validation | four contiguous held-out blocks with three-month exclusion gaps | Respects monthly autocorrelation and prevents preprocessing leakage. | medium |
| slr_selection | accept SLR-DORIS augmented model only at one-percent blocked-RMSE improvement | Compares the requested candidates while preferring the simpler deterministic model for negligible gains. | medium |
| covariance | independent regional-mode prediction errors | A full covariance is not supplied or estimable robustly from the short label window; mode independence permits correct shared-mode grid and global propagation. | high |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| input_contract.json | JSON |  |
| target_grid.nc | NetCDF4 |  |
| regional_mode_features.csv.gz | gzip CSV |  |
| target_pc_training.csv.gz | gzip CSV |  |
| regional_eof_basis.csv.gz | gzip CSV |  |
| regional_static.csv.gz | gzip CSV |  |
| slr_doris_pc.csv.gz | gzip CSV |  |
| source_lineage.json | JSON |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| ridge_alphas | [0.1, 1.0, 10.0, 100.0] |
| validation_blocks | 4 |
| validation_gap_months | 3 |
| slr_min_relative_improvement | 0.01 |
| weight_clip_min | 0.1 |
| weight_clip_max | 10.0 |
| uncertainty_month_shrinkage | 6.0 |
| uncertainty_disagreement_fraction | 0.25 |
| uncertainty_target_variance_fraction | 0.25 |
| compression_level | 4 |
| time_chunk | 1 |
| lat_chunk | 180 |
| lon_chunk | 360 |
| figure_dpi | 180 |
| trend_percentile | 98.0 |
| jump_inspection_sigma | 12.0 |
| minimum_temporal_std_mm | 1e-06 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

Twelve checks reopened the completed NetCDF and tested unique input keys and public-only labels, leakage-free blocked
validation, complete mode predictions, dimensions and time, coordinate order, exact agreement of grid support with the
supplied grid, and the mask and completeness of valid land. They also tested the EOF scaling and variance formula, that
TWSA is non-degenerate, that variance is non-negative, and the compressed chunked storage; extreme magnitudes and
month-to-month jumps were inspected without clipping.

Full record: `references/checks.md`.

## Lessons and limits

The reconstruction is conditional on the supplied regional EOF basis, the public 2003-2010 GRACE-derived PC targets,
the climate predictors and the SLR-DORIS mode series; it is not a byte-identical reproduction of unpublished TWSTORE
processing. The 0.5 degree grid is a sampling grid; the effective resolution is several hundred kilometres (about
330 km). The uncertainty is a bounded reconstruction uncertainty under an independent regional-mode assumption, not a
complete structural-error budget: it does not fully represent source-product structural error, EOF non-stationarity
(GRACE-era patterns are assumed stationary before GRACE) or human water-management signals that climate predictors may
not recover. Cells outside valid land, including Greenland and Antarctica, are missing.
Results depend most on: covariance (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Audit inputs, validate regional-mode models, fit all modes, and synthesize the supplied grid |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/figure.py | Reopen the completed NetCDF and create the scientific overview |
| scripts/reference/validate.py | Reopen and validate scientific and storage requirements |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_twstore` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
