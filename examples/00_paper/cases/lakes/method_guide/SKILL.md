---
name: lakes
description: How the dataset 'Greenland ice-marginal lake annual inventory, 2016–2023' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Greenland ice-marginal lake annual inventory, 2016–2023: how it was built

## What this task is

This dataset is a standardized post-classification derivative of the
supplied annual method geometries. It does **not** rerun satellite acquisition, Google
Earth Engine classification, or manual verification. Annual water presence means that
at least one supplied `SAR` or `VIS` geometry supports a lake in that year. `DEM`
geometries identify potential depressions and are not treated as annual observed water.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

For each lake and year, all polygonal SAR and VIS fragments were standardized and unioned, so overlap between methods
is counted once; DEM depressions were excluded from annual water extent. Area is the planar EPSG:3413 area of the union
geometry divided by 1,000,000 (km2). Invalid direct-water polygons were repaired with make_valid, keeping polygon parts
only, and a lake-year was rejected if region or margin took more than one value; every repair and exclusion was logged.
For each lake with at least two supported years, the area-change rate is the ordinary least-squares slope over every
supported year, without interpolation of missing years, as the supplied article specifies a linear-regression rate;
slopes above 0.05 km2/year are larger, below -0.05 km2/year smaller, and the inclusive interval between is stable. Lake
temperature is the arithmetic mean of every finite temp_aver value for a lake and year, independent of the method and
geometry filter, and nothing is filled or inferred.

Steps:

1. **construct** (construct): Inspect the archive and construct all scientific products and provenance diagnostics in one compact stage. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Reopen outputs and independently recompute source support, unions, areas, trends, temperatures, and structural checks. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| direct-water-support | Use SAR and VIS geometries; exclude DEM from annual water extent. | The task and supplied article distinguish direct observed water from potential DEM depressions. | high |
| overlap-combination | Union all standardized polygonal SAR/VIS fragments per lake and year. | A union preserves all declared direct-water support without double-counting overlap. | high |
| geometry-repair | Apply make_valid to invalid direct-water geometries and retain polygon components only; log every repair or exclusion. | This is deterministic, explicit, and avoids turning lines or points into lake area. | low |
| attribute-conflicts | Reject and log a lake-year group if region or margin has more than one distinct value. | Rejecting an ambiguous key avoids silently assigning categorical metadata. | low |
| temperature-aggregate | Take the arithmetic mean of every finite temp_aver row per lake and year, independently of method and geometry filters. | This uses all available finite support and makes no spatial or temporal inference. | low |
| trend-estimator | Fit an ordinary least-squares slope to all supported annual areas and classify using an inclusive stable interval of ±0.05 km2/year. | The article specifies a linear-regression rate and the task requires every supported year without interpolation. | medium |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| greenland_lake_method_geometries.zip | ZIP containing GeoParquet |  |
| public_a_manifest.json | JSON |  |
| public_a_profile.json | JSON |  |
| article.md | Markdown |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| direct_water_methods | ["SAR", "VIS"] |
| expected_crs | EPSG:3413 |
| change_threshold_km2_per_year | 0.05 |
| figure_dpi | 180 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step reread the archive members and checked them against their SHA-256 manifest, inventory, schema,
CRS and annual support. It reconstructed every accepted direct-water union and its area, recomputed the OLS slopes from all
supported years and the temperature means from all finite values, and checked the output schema, keys, CRS, geometry and
order. It confirmed that output key sets equal the direct or finite source support, so missing years, geometries and
temperatures were not filled, that reopening the outputs preserves values and missingness, and that the diagnostic
figure was created.

Full record: `references/checks.md`.

## Lessons and limits

Absence can represent true absence, observational limitations, classification failure,
or explicit filtering. The area slopes describe only supplied 2016–2023 support and do
not establish climatic causation. Areas inherit the uncertainty and omissions of the
supplied post-classification geometries. Temperature values inherit the limitations of
the source estimates and should not be read as spatially or temporally gap-filled.
Results depend most on: direct-water-support, overlap-combination (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Inspect the archive and construct all scientific products and provenance diagnostics in one compact stage. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Reopen outputs and independently recompute source support, unions, areas, trends, temperatures, and structural checks. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_lakes` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
