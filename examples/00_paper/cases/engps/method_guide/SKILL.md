---
name: engps
description: How the dataset 'Enhanced GNSS integrated water vapour, 2020' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Enhanced GNSS integrated water vapour, 2020: how it was built

## What this task is

This is a sparse, observation-supported five-minute IWV product for 72 GNSS stations and four fixed three-day seasonal windows in 2020. The primary table is `data/engps_iwv_product.csv`; its timestamps are accepted IGS14 ZTD observation epochs, not a regularized time axis. `figures/representative_iwv.png` summarizes station and seasonal structure. Full methods and per-window counts are in `data/processing_report.md`.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

IWV was derived from the supplied NGL ZTD observations and ERA5 profiles at the accepted ZTD epochs only; ZTD itself was
never interpolated, resampled or smoothed. ZTD was first screened to 1000-3000 mm, its formal error limited to 6 mm and
to twice the station median, and a station-specific iterative 3-IQR filter over a 15-day window removed outliers. At each
of the four ERA5 nodes around a station, the weighted mean temperature Tm was integrated from a height-linear station
endpoint (lapse-rate extrapolation below the bottom level, bottom RH held constant), the nodes were combined by
inverse great-circle distance with exponent 1, and hourly ZHD and Tm were linearly interpolated to the observed epochs.
ZWD = ZTD - ZHD was converted to IWV with the Bevis factor, using a numerator of 100000 because k2' and k3 are per hPa
and ZWD is in mm, which gives the article's Pi range of about 0.12-0.17 kg m-2 mm-1. Final IWV had to be finite and
within 0-100 kg m-2; the article's 15-day IWV IQR screen was not approximated, because only three-day profile windows
were supplied.

Steps:

1. **construct** (construct): Screen ZTD, reduce ERA5 profiles, convert to IWV, report, and plot. Reference script: `scripts/reference/process_data.py`.
2. **validate** (evidence): Validate schema, keys, physical ranges, station coverage, and source traceability. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| vertical_tm_endpoint | Height-linear station endpoint; lapse-rate extrapolation below bottom with bottom RH held constant. | Preserves the article's station-to-top integral and ICAO temperature convention with supplied profile variables. | medium |
| horizontal_idw | Inverse great-circle distance with exponent 1 across the four supplied nodes. | Appendix C specifies IDW but no exponent; ordinary IDW is the least additional assumption. | low |
| iwv_outlier_context | Apply physical 0–100 kg m-2 range only after full ZTD QC; do not approximate the article's 15-day IWV IQR with a three-day window. | Only three-day profile windows are supplied; a centred 15-day IWV statistic cannot be evaluated faithfully. | low |
| time_interpolation | Linear interpolation of hourly ERA5 ZHD and Tm at accepted observed ZTD epochs only. | Explicitly prescribed by article Sect. 2.3 and does not alter ZTD observation support. | low |
| iwv_unit_conversion | Use numerical numerator 100000 with k2-prime and k3 per hPa and ZWD in mm. | This is algebraically consistent with the standard Bevis conversion including liquid-water density and yields the article's stated Pi range of approximately 0.12–0.17 kg m-2 mm-1. | high |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| engps_iwv_public_a.zip | ZIP archive |  |
| article.md | Markdown |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| ztd_min_mm | 1000.0 |
| ztd_max_mm | 3000.0 |
| sigma_max_mm | 6.0 |
| sigma_median_multiplier | 2.0 |
| iqr_multiplier | 3.0 |
| ztd_window_days | 15 |
| max_qc_iterations | 12 |
| iwv_min_kg_m2 | 0.0 |
| iwv_max_kg_m2 | 100.0 |
| gravity_m_s2 | 9.80665 |
| lapse_rate_k_m | 0.0065 |
| dry_air_gas_constant | 287.033 |
| water_vapour_gas_constant | 461.522 |
| k2_prime_k_hpa_inv | 22.1 |
| k3_k2_hpa_inv | 373900.0 |
| iwv_conversion_numerator | 100000.0 |
| zhd_coefficient | 2.2768 |
| zhd_latitude_coefficient | 0.00266 |
| zhd_height_coefficient | 2.8e-07 |
| horizontal_idw_power | 1.0 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

A separate step checked the exact column schema, canonical UTC timestamps, sorted and unique station-timestamp keys,
that all retained quality flags pass, and that all values are finite and physical. It also checked that all 72 manifest
stations are present and that every retained ZTD and formal-error value traces exactly to its source record. These
checks test structure and traceability; they are not independent atmospheric validation.

Full record: `references/checks.md`.

## Lessons and limits

Timestamps are accepted IGS14 ZTD observation epochs, not a regular time axis; missing observations stay as gaps.
Quality control removes only the declared ZTD and formal-error outliers and physically invalid IWV. IWV is conditional on
the supplied ZTD and ERA5 profiles. It is not independent atmospheric validation, gives no continuous spatial coverage,
and should not be extended beyond the retained timestamps or the four manifest windows. The ZTD formal uncertainty is
kept, but a complete IWV uncertainty is not available because profile and representativeness covariances were not
supplied.
Results depend most on: iwv_unit_conversion (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/process_data.py | Screen ZTD, reduce ERA5 profiles, convert to IWV, report, and plot. |
| scripts/reference/validate.py | Validate schema, keys, physical ranges, station coverage, and source traceability. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_engps` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
