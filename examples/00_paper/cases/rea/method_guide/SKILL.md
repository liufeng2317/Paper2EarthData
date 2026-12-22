---
name: rea
description: How the dataset 'Multi-Source Vegetation Phenology Product, 2001–2020' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Multi-Source Vegetation Phenology Product, 2001–2020: how it was built

## What this task is

This bounded annual product estimates start of season (SOS) and end of season (EOS) by fusing MCD12Q2, VIPPHEN, GIMMS3g Method 3, and GIMMS4g over 0–20° E and 45–55° N. It is a satellite-product agreement estimate, not a direct observation of plant phenology.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

The raster grid was taken from annual MCD12Q1, every input raster was checked against it, and MCD12Q2 days since
1970-01-01 were decoded to day of year. A source contributes to a pixel-year only if it supplies both SOS and EOS within
days 1-366 with SOS < EOS, and annual MCD12Q1 IGBP classes 12, 14, 15, 16 and 17 are excluded. For each event a source's
base reliability is the inverse of its pixelwise median absolute departure from the annual cross-source median, floored
at 10 days; annual weights are then reduced iteratively by min(1, 10 / departure) from the current fused estimate, and
VIP reliability codes add an ordinal factor (7 - code) / 7. The fused SOS or EOS is the weighted mean after convergence,
and its uncertainty is the square root of the weighted mean squared departure of the contributing values (article
Eq. 6). The weighting implements the article's reliability, convergence and voting ideas; no method code was supplied,
so the 10-day tolerance and the iteration scheme were designed for this product. There is no temporal
interpolation or smoothing, so VIPPHEN and GIMMS3g, which end in 2014, never contribute after that year.

Steps:

1. **construct** (construct): Inspect, decode, mask, robustly fuse, write, reopen, and plot the product. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Reopen completed outputs and independently verify scientific and structural acceptance criteria. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| common_pair_support | A source contributes only where it supplies a physically coherent SOS/EOS pair; the shared source count applies to both events. | A single qflag is then unambiguous and both transition dates describe a coherent season without discarding pixels merely because another product is absent. | medium |
| robust_reliability | Combine pixelwise temporal consistency with iteratively updated annual agreement weights using a 10-day robust tolerance. | This implements the article's reliability, convergence, and voting concepts deterministically while the bounded task permits method design and supplies no external method code. | high |
| vip_quality | Use VIP reliability codes as ordinal support, with factor (7-code)/7 for codes 0 through 6. | This retains all valid VIP estimates but gives progressively less influence to weaker reliability support; observed extreme boundary dates are concentrated in high codes. | medium |
| uncertainty | Report the square root of the weighted mean squared departure from the fused estimate using exactly the contributing values and final weights. | It directly represents inter-product disagreement and follows Eq. 6 in the article; it is zero for a lone source and is not a complete observational-error estimate. | low |
| land_cover | Apply annual MCD12Q1 exclusions for IGBP 12, 14, 15, 16, and 17. | The article explicitly removes cropland, cropland/natural mosaic, permanent snow/ice, barren, and water, and annual masks preserve land-cover change. | medium |
| no_temporal_imputation | Do not smooth or fill across years; fuse only explicitly available source-year values. | This preserves the mandated 2014 endpoint of VIPPHEN and GIMMS3g and makes the 2014-2015 support change auditable. | low |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| public_a | directory of GeoTIFF and JSON files |  |
| article.md | Markdown |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| first_year | 2001 |
| last_year | 2020 |
| valid_doy_min | 1 |
| valid_doy_max | 366 |
| excluded_igbp_classes | [12, 14, 15, 16, 17] |
| agreement_tolerance_days | 10.0 |
| iterations | 8 |
| convergence_days | 0.01 |
| phenology_nodata | -9999.0 |
| qflag_nodata | 255 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

A separate step reopened all five rasters and checked their registration, grid, nodata values, units and year
descriptions, and that SOS, EOS, uncertainty and qflag share one valid mask. It tested physical coherence (days 1-366,
SOS earlier than EOS, finite non-negative uncertainty), that no valid value falls in the excluded IGBP classes, and that
qflag matches an independent count of contributing source pairs. It also confirmed that VIPPHEN and GIMMS3g contribute
nothing after 2014, that the 2014-2015 drop in source support does not collapse the valid area (-1.15%), and that SOS
and EOS vary meaningfully in space and time. No ground observations were available, so these checks are not
independent validation against plant phenology.

Full record: `references/checks.md`.

## Lessons and limits

Use the uncertainty and qflag alongside SOS/EOS. Source availability is spatially structured, source definitions and sensors differ, and values supported by one source have no measurable inter-product disagreement. The annual land-cover mask intentionally removes managed cropland as well as non-vegetated classes. The method is deterministic but represents an explicitly designed bounded fusion, not a reconstruction of an upstream published fused raster.

Results depend most on: robust_reliability (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Inspect, decode, mask, robustly fuse, write, reopen, and plot the product. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Reopen completed outputs and independently verify scientific and structural acceptance criteria. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_rea` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
