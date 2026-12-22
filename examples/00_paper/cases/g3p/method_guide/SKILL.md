---
name: g3p
description: How the dataset 'G3P-comparable groundwater storage anomaly reconstruction' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# G3P-comparable groundwater storage anomaly reconstruction: how it was built

## What this task is

This dataset reconstructs monthly groundwater storage anomaly (GWSA) from the supplied G3P v1.12 water-storage components without reading, fitting, or tuning to the official GWSA product during construction.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

GWSA was computed as the water-balance residual of the article, GWSA = TWSA - SWSA - SWEA - RZSMA - glacier mass
anomaly, from supplied components that are already monthly, on a common 0.5 degree grid and in mm. The SWS, SWE, RZSM
and glacier files are identified by name and metadata as already 250-km Gaussian-filtered, so they were used as-is and
not filtered again. Components were matched by calendar year and month to the 225 observed TWS months, so the 33 mission
gaps stay absent rather than interpolated. The supplied land mask was reversed by coordinate to the north-to-south
component grid, and only cells with land_fraction > 0.5 (the article's strict majority-land mask, without Greenland and
Antarctica) were kept. The uncertainty follows article equation 7: the component standard uncertainties combined in
quadrature. No parameter was fitted; the official GWSA was read only after the reconstruction was frozen.

Steps:

1. **construct** (construct): Align supplied components by month and compute the masked water-balance residual and uncertainty. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Compare the frozen reconstruction with official G3P and bounded independent GGMN observations. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| use_filtered_supplied_components | Treat SWS, SWE, RZSM and glacier files as already 250-km Gaussian-filtered and do not filter twice. | File names and variable metadata explicitly identify the supplied components as 250-km filtered; the article requires this filtering before subtraction. | high |
| month_alignment | Use TWS observed months as the target axis and match other components by calendar year and month. | Article section 2.3.4 performs subtraction only for months with GRACE/GRACE-FO data; this preserves the mission gaps. | high |
| land_mask | Retain cells with land_fraction > 0.5 from the supplied no-Greenland/no-Antarctica mask. | Article section 2.3.1 defines the output mask as the strict majority-land mask. | medium |
| official_is_downstream | Read official GWSA only after the reconstruction is written and frozen. | Required interpretation boundary and source-data restriction; shared lineage permits only a reproduction diagnostic. | high |
| bounded_wells | Inspect up to 12 deterministic metadata-selected groundwater-level wells per country and standardize sign/scale before correlation. | Provides a bounded sanity check while respecting measurement convention and excluding non-storage-related parameters. | medium |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| G3P/G3P_v1.12/TWS/tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc | NetCDF |  |
| G3P/G3P_v1.12/SWS/sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |
| G3P/G3P_v1.12/SWE/swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |
| G3P/G3P_v1.12/RZSM/rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |
| G3P/G3P_v1.12/Glacier/glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |
| G3P/land_ocean_mask/land_ocean_mask_fraction_05deg_based_on_esa_150m_land_ocean_mask_without_greenland_antarctic_region.nc | NetCDF |  |
| G3P/G3P_v1.12/GWSA/gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |
| G3P/in_suit_data/BR_GGMN | GGMN ODS directory |  |
| G3P/in_suit_data/FRA_GGMN | GGMN ODS directory |  |
| G3P/in_suit_data/US_GGMN | GGMN ODS directory |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| land_fraction_threshold | 0.5 |
| compression_level | 4 |
| latitude_chunk_size | 30 |
| max_wells_per_region | 12 |
| minimum_matched_months | 24 |
| minimum_region_matched_months | 24 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

The output was checked to be finite exactly on the majority-land mask, with support matching the official product for
all compared months. It was then compared with official G3P v1.12 GWSA over 13,279,050 cell-months (bias 0.086 mm, MAE
0.450 mm, RMSE 3.444 mm, r = 0.99883); because both share G3P lineage this diagnoses reproduction only, not accuracy.
Bounded checks against at most 12 metadata-selected GGMN groundwater-level wells per country, with depth sign-inverted,
monthly means and standardized series, gave correlations of 0.65 (Brazil), 0.44 (France) and 0.68 (United States);
they are sanity checks of temporal behaviour, not storage validation.

Full record: `references/checks.md`.

## Lessons and limits

- The product inherits errors, smoothing, leakage, uncertainty assumptions, and processing lineage from the supplied components.
- The supplied filtered component products are used as-is; native-resolution component processing and Gaussian filtering cannot be independently reconstructed from these inputs.
- Different anomaly-reference metadata appear across supplied files. No additional rebaselining is imposed because the files are already anomaly products prepared for G3P combination.
- Official comparison is not independent. Differences can reflect upstream filtering/aggregation details, version-specific handling, or numerical conventions unavailable in the supplied processed components.
- In-situ level is not storage without aquifer storage coefficients. Sign and scale are convention-dependent, wells are sparse and local, and the bounded samples are not the article's aquifer masks.
Results depend most on: use_filtered_supplied_components, month_alignment, official_is_downstream (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Align supplied components by month and compute the masked water-balance residual and uncertainty. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Compare the frozen reconstruction with official G3P and bounded independent GGMN observations. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_g3p` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
