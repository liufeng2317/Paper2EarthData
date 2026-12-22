---
name: visea
description: How the dataset 'VISEA near-real-time daily ET — 2014-09-15' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# VISEA near-real-time daily ET — 2014-09-15: how it was built

## What this task is

This product contains one model-derived daily terrestrial evapotranspiration estimate for each of 68 supplied tower sites. The sites retain the exact order, identifiers, coordinates, and public IGBP labels in `site_metadata.csv`.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Daily ET was estimated at each tower with the article's VISEA two-source energy balance, which combines vegetation
transpiration and exposed-soil evaporation by a reflectance-derived vegetation fraction. MODIS state was carried only
from 2014-08-01 through 2014-09-14, as the last finite value for each site and pixel, then a same-site spatial median,
then a declared physical default, so no information crosses a site boundary or comes from the target day. The 25 native
cells nearest each tower stand for the article's 5x5 VI-temperature triangle; its warm and cold edges were chosen
between an endpoint envelope and an OLS edge using only public-input diagnostics (sign, vegetation-fraction span and
physical bounds), with within-neighbourhood temperature quantiles when the triangle is weak. Daily temperature comes
from a one-harmonic diurnal curve fitted to the day and night views, daily radiation from the mean of the 24 hourly
shortwave values, and atmospheric emissivity from the Brutsaert coefficient with vapour pressure in hPa. Jarvis and
aerodynamic resistances and decoupled evaporation fractions give daily ET, routed by the nearest native MCD12C1 code
(water, forest, snow/ice, other land); constants were taken from the article where it states them and otherwise
declared as established physical values.

Steps:

1. **construct** (construct): Carry pre-target state, solve the two-source energy balance, and create the review figure. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Inspect completed data and figure artifacts and write evidence records. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| pre_target_state | Last finite observation through 2014-09-14 independently for each site and pixel; then same-site spatial median; then a declared physical default. | Preserves near-real-time causality and site isolation while guaranteeing a finite carried state. | medium |
| temperature_edge | For the 25 pixels nearest each tower, compare an endpoint-envelope triangle and an OLS warm edge using sign, fveg span and physical bounds; use within-neighborhood temperature quantiles if the triangle is weak. | The article specifies the 5x5 VI-temperature triangle but not a numerical edge extractor; the public-input diagnostics provide deterministic selection without ET-score tuning. | high |
| daily_temperature_curve | One-harmonic diurnal curve peaking at the daytime view, constrained by the nighttime view; use its analytic daily mean. | Implements the article's sine-cosine extension with the supplied UTC observation times and avoids adding meteorological inputs. | medium |
| shortwave_aggregation | Arithmetic mean of 24 hourly W m-2 values for daily mean radiation; nearest daytime-view hour for instantaneous radiation. | The supplied variable explicitly has W m-2 units and 24 hourly values. | low |
| land_cover | Use the nearest native MCD12C1 code for physics: class 0 Priestley-Taylor water, 1-5 forest resistances, 15 low-EF snow/ice, and other land two-source with herbaceous/crop resistance; retain public tower IGBP only as ... | Follows the article's MCD12C1 routing while preserving the requested public label exactly. | medium |
| atmospheric_emissivity_units | Apply Brutsaert coefficient with vapor pressure in hPa and temperature in K, clipped to 0.45-1.0. | hPa gives the established physical magnitude for the published 1.24 coefficient; the article explicitly distinguishes atmospheric and surface emissivity. | medium |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| visea_public_inputs.nc | NetCDF4 |  |
| site_metadata.csv | CSV |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| ndvi_min | 0.22 |
| ndvi_max | 0.83 |
| priestley_taylor_alpha | 1.26 |
| psychrometric_constant_pa_k | 66.0 |
| stefan_boltzmann | 5.670374419e-08 |
| latent_heat_j_kg | 2450000.0 |
| air_density_kg_m3 | 1.225 |
| air_heat_capacity_j_kg_k | 1005.0 |
| soil_heat_fraction | 0.4 |
| stomatal_rmin_crop | 33.0 |
| stomatal_rmin_forest | 50.0 |
| cuticle_resistance | 100000.0 |
| stomatal_tmin_k | 275.85 |
| stomatal_topt_k | 304.25 |
| stomatal_tmax_k | 318.45 |
| par_absorption | 152.0 |
| par_per_shortwave | 2.05 |
| pressure_pa | 101300.0 |
| von_karman | 0.4 |
| soil_roughness_m | 0.005 |
| grass_roughness_m | 0.01 |
| dewpoint_arid_offset_k | 2.0 |
| edge_neighbour_count | 25 |
| edge_min_fveg_span | 0.15 |
| ef_max | 1.3 |
| et_max_mm_d | 15.0 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

A separate step reopened the completed NetCDF and figure and checked the file structure and metadata, the exact site
order against the site table, the decoded target date and the source lineage. It tested that all ET values are finite
and within 0-15 mm d-1, that daily available energy and evaporation fraction stay within bounds, that values vary
across sites and public IGBP groups, and it recorded input coverage, the scope of the state fallbacks and which
temperature-edge configuration each site used. These are construction diagnostics, not validation against tower
fluxes.

Full record: `references/checks.md`.

## Lessons and limits

`et` is in mm d-1 for the single date 2014-09-15. The public tower IGBP label is descriptive metadata; the nearest
native MCD12C1 code controls the physics. These are conditional, model-derived estimates, not flux validation. The 68
sites are discrete samples and must not be interpolated as a continuous or global field, and performance must not be
generalized beyond this date or these sites. Known limitations are weak VI-temperature triangles in homogeneous or cold
neighbourhoods, no direct soil-moisture constraint, simplified cloud longwave enhancement, standard-pressure resistance
constants and limited frozen-surface physics (the snow/ice route caps the evaporation fraction at 0.15 because
sublimation is not resolved).
Results depend most on: temperature_edge (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Carry pre-target state, solve the two-source energy balance, and create the review figure. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Inspect completed data and figure artifacts and write evidence records. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_visea` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
