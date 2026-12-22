# Southern Ocean sea-surface-salinity correction product

## Objective

Using the supplied BEC satellite sea-surface-salinity product and ship-based
thermosalinograph matchups, construct a reproducible correction product for the
provided Southern Ocean prediction locations. The correction should reduce the
systematic mismatch between the satellite product and the ship observations while
preserving the spatial and temporal support of the supplied product.

This is a calibration and product-construction task. Do not attempt to reproduce
the upstream satellite retrieval or create a complete Southern Ocean gridded
product.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Inputs

Use only the following read-only input directory:

`input`

The core input files are:

- `input/calibration_matchups.parquet`, containing satellite values matched with ship
  observations and the fields needed to identify location, time and cruise;
- `input/prediction_support.parquet`, containing the satellite values and covariates for
  locations to which the final correction must be applied;
- `input/input_manifest.json` for input provenance and integrity checks.

Inspect the schemas, units, missing values, time fields and grouping identifiers
before modelling. Preserve the supplied query locations, identifiers and source
row order. Do not alter the input files or silently remove observations; if a
record cannot be used, document the reason and retain its identity in diagnostics.

## Construction requirements

Use the ship observations as the calibration reference and estimate a deterministic
correction from the information available in the calibration and prediction
tables. Choose a method appropriate for the data and explain the choice briefly.
The method may use the supplied product, environmental, spatial and seasonal
variables, but identifiers must not be used as predictive information. Avoid
features that encode the target or its future observation.

Assess generalisation with group-aware validation using the natural cruise or
campaign groups in the calibration data. Compare the corrected product with the
uncorrected satellite baseline using suitable error and bias measures. Use the
validation results to detect leakage, unstable extrapolation or a correction that
only improves the calibration sample. Prefer a stable, scientifically defensible
correction over an unnecessarily complex model.

After selecting the method, fit it using the available calibration data and apply
it once to every row in `prediction_support.parquet`. Keep the correction direction
consistent with the definition of the ship observation and satellite value. Check
that predictions are finite, physically plausible for the input domain, and retain
reasonable spatial and temporal variation. Do not hide failures by clipping or
discarding difficult cases.

## Required product

Create one core product named:

`bec_southern_ocean_sss_corrected.parquet`

The DataAgent framework will place the product in the run's release directory.
It must contain one row for every input query and exactly these columns, in this
order:

```text
query_id, corrected_sss_psu
```

Preserve query identifiers and their order, with 2,610 unique rows and no missing
queries. Store `corrected_sss_psu` as finite `float64` values in the broad physical
range `[20, 40]`; document the units. Do not add extra product columns. Add a small provenance or diagnostics file only when it
helps a downstream user understand the method, validation groups, coverage or
known limitations; it is not a substitute for the corrected product.

An overview figure may be supplied as a supporting diagnostic, but image dimensions,
layout and the presence of a figure are not scientific acceptance criteria.

## Quality and interpretation

Before finishing, verify that the output can be reopened, has the declared schema,
contains no duplicate or missing query identifiers, and was generated from the
supplied inputs. Record the calibration support, validation design, baseline
comparison and important limitations. The result is a corrected product for the
provided query support, not direct in-situ truth or a claim of universal Southern
Ocean accuracy.
