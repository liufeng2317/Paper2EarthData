---
name: bec
description: How the dataset 'BEC Southern Ocean SSS corrected query product' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# BEC Southern Ocean SSS corrected query product: how it was built

## What this task is

`data/bec_southern_ocean_sss_corrected.parquet` contains 2,610 rows in the supplied query order and exactly two columns: `query_id` and `corrected_sss_psu` (`float64`). The salinity field is practical salinity on PSS-78, conventionally reported here as PSU.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

A fixed-seed Extra Trees regression was trained to map the supplied BEC satellite SSS to ship thermosalinograph
observations, using as features the BEC SSS, its supplied uncertainty, latitude, and longitude encoded as sine and
cosine. The trained model was applied once, in source order, to every query row; the implied additive correction is the
predicted ship-reference SSS minus the supplied BEC value. Identifiers and time-index fields were not predictors, and
seasonal harmonics were left out because part of the prediction period lies outside their calibration range. The model
family and features were chosen by leave-one-cruise-out validation over the two cruises, against a global mean
correction, ridge regression and an unsmoothed tree ensemble; 300 trees with at least 30 rows per leaf limit local
overfitting.

Steps:

1. **construct** (construct): Fit the cruise-calibrated SSS model and construct the query product. Reference script: `scripts/reference/construct_product.py`.
2. **validate** (evidence): Validate product integrity and leave-one-cruise-out generalisation. Reference script: `scripts/reference/validate_product.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| model_family | Deterministic Extra Trees regression with 30-row minimum leaves | It reduced leave-one-cruise-out RMSE and bias in both cruise folds while leaf regularisation limits local overfit. | medium |
| feature_set | Satellite SSS, supplied uncertainty, latitude, and cyclic longitude | Identifiers are prohibited; seasonal terms were excluded because the prediction period extends outside their calibration support; the selected physical features generalised best by cruise. | medium |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| calibration_matchups.parquet | parquet |  |
| prediction_support.parquet | parquet |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| n_estimators | 300 |
| min_samples_leaf | 30 |
| random_seed | 42 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

A separate step checked the declared two-column schema, that every query identifier is kept once and in source order,
and that all corrected salinities are finite and within 20-40 PSU. Leave-one-cruise-out predictions were compared with
the uncorrected BEC SSS: aggregate RMSE fell from about 0.747 to 0.233 PSU and absolute bias from about 0.175 to 0.031
PSU, and RMSE improved in each held-out cruise. A last check required the corrected values to keep at least 5% of the
standard deviation of the raw satellite field, so the correction does not collapse to a constant.

Full record: `references/checks.md`.

## Lessons and limits

`corrected_sss_psu` is practical salinity on PSS-78, reported as PSU. All 4,865 calibration rows were usable and none
was removed. Only two cruises were available, both along related Southern Ocean ship tracks in austral-season
conditions, so the group validation tests transfer between cruises but cannot establish circumpolar or all-season
accuracy. The model smooths extreme satellite values, so corrected variance is lower than raw BEC variance. The product
is a calibrated estimate for the supplied query support only; it is not in-situ truth, a replacement retrieval, or a
complete Southern Ocean grid.


## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct_product.py | Fit the cruise-calibrated SSS model and construct the query product. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate_product.py | Validate product integrity and leave-one-cruise-out generalisation. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_bec` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
