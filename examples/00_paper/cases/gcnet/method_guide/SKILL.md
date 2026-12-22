---
name: gcnet
description: How the dataset 'GC-Net multistation hourly quality-controlled product' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# GC-Net multistation hourly quality-controlled product: how it was built

## What this task is

This dataset contains a bounded reconstruction of selected GC-Net Level-0 observations for EGRIP, Swiss Camp, DYE2, and GITS. It is intended for transparent analysis and for testing reusable parsing, harmonization, and rule-based quality control. It is not the complete historical GC-Net Level-1 release.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Five bounded station windows (EGRIP, Swiss Camp, DYE2 2016, DYE2 2022 and GITS 2018) were parsed from their TOA5 and
transmission files, mapped by declared channel mappings, pressure corrections and calibration factors to five unified
variables (TA2, P, RH1, VW2, DW2), and placed on a fixed UTC hourly key for each window. Absent source hours stay as
empty values; nothing is interpolated or deleted. Only the latest cumulative EGRIP snapshot was read, timestamps were
taken as UTC without shift, and the two GITS tables were paired only after exact ordered TIMESTAMP and RECORD identity,
with GITS TA2 and VW2 multiplied by 1.00018 and 1.0302. Rule-based QC then masked source sentinels and non-finite values,
mapped primary values carrying the corrupted-packet marker (23.15-23.65) on packets where at least two distinct numeric
fields carry it, packet-associated TA2 outside -50 to 10 °C, corrected EGRIP pressure below 600 hPa, and sustained
states of at least 24 consecutive hours (exact pressure plateaus, three-channel wind stagnation, both RH channels at
100%). These thresholds and factors are fixed rules of the method; daily figure statistics need ceil(0.75 x expected
hours) finite values per UTC day, with a circular mean for wind direction.

Steps:

1. **construct** (construct): Parse, harmonize, QC, assemble, reopen, summarize, and plot the bounded records. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Independently reopen the sources, CSV, and QC record and validate scientific requirements. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| latest_egrip_only | Read only the 2019 cumulative EGRIP snapshot. | Avoids duplicated historical observations and follows the declared construction boundary. | high |
| utc_no_shift | Interpret NEAD timezone-0 and the selected TOA5 timestamps as UTC without shifting. | Matches the supplied metadata and declared convention. | high |
| fixed_hourly_support | Generate every declared hourly key and left-map available source observations. | Preserves missing source hours without deleting or inventing measurements. | high |
| gits_key_join | Require exact ordered TIMESTAMP and RECORD identity before pairing GITS tables. | Enforces the one-to-one logger record relationship. | high |
| daily_support | Require ceil(0.75 times expected hours in each fixed-window day portion). | Correctly handles partial first and last UTC days. | medium |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| gcnet_l0_inputs.zip | ZIP archive of CSV/TOA5 text |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| scope_archive_members | ["EGRIP/2015_TOA5_24.Table046.dat", "EGRIP/2016_TOA5_24.Table046.dat", "EGRIP/2017_TOA5_24.Table046.dat", "EGRIP/2018_TOA5_24.Table046.dat", "EGRIP/2019_TOA5... |
| scope_windows | [{"station_id": "EGRIP", "label": "EGRIP", "profile": "egrip_toa5", "start": "2014-05-17T20:00:00Z", "end": "2019-05-21T18:00:00Z", "sources": {"primary": "E... |
| marker_low | 23.15 |
| marker_high | 23.65 |
| packet_temperature_low | -50.0 |
| packet_temperature_high | 10.0 |
| sustained_hours | 24 |
| pressure_min_hpa | 600.0 |
| daily_support_fraction | 0.75 |
| gits_temperature_factor | 1.00018 |
| gits_wind_factor | 1.0302 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step reopened the sources, the CSV and the QC record. It checked the source inventory, the seven-column
layout, the total row count, unique (station_id, timestamp) keys, fixed-window order and hourly continuity, wind
directions within [0,360), exact GITS key alignment, and that DYE2 2016 wind speed stays unsupported. It compared every
released finite value with its declared source channel and formula, checked that the CSV reopens without loss, audited
missingness against the QC reasons, confirmed non-constant temporal variation of finite values, and recomputed the daily
statistics shown in the figure.

Full record: `references/checks.md`.

## Lessons and limits

The product applies the declared channel mappings, pressure corrections, GITS calibration factors, sentinel handling, sustained-state rules, and packet-corruption rules. Missing values mean unavailable or rejected measurements, not absence of the atmospheric phenomenon. Rule-based QC may reject real extremes or retain undetected sensor problems. These five windows do not support Greenland-wide trend, surface-energy-balance, or mass-balance inference without broader stations, metadata, and uncertainty analysis.
Results depend most on: latest_egrip_only, utc_no_shift, fixed_hourly_support, gits_key_join (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Parse, harmonize, QC, assemble, reopen, summarize, and plot the bounded records. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Independently reopen the sources, CSV, and QC record and validate scientific requirements. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_gcnet` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
