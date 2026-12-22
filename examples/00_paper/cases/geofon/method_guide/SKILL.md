---
name: geofon
description: How the dataset 'Sensitivity-calibrated energy magnitudes for 13 GEOFON earthquakes' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Sensitivity-calibrated energy magnitudes for 13 GEOFON earthquakes: how it was built

## What this task is

This dataset reconstructs station- and event-level P-wave energy magnitudes from the supplied public GEOFON observations. It is a bounded, sensitivity-only velocity calibration, not a full instrument-response reproduction of the published catalog.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Station P-wave energy magnitudes were computed from the supplied public GEOFON BHZ waveforms after a sensitivity-only
velocity calibration: counts were divided by the scalar channel sensitivity, and frequency-dependent poles, zeros and
response stages were not applied. The P arrival is the first ObsPy TauP ak135 arrival named P, and each unmerged
MiniSEED trace was processed on its own, so no gap was filled. Valid traces were reduced by deterministic
event/network/station selection to one measurement per event and station. The event Me is the mean of the station magnitudes
within inclusive linear 5th-95th percentile bounds (the contract label 'linear, inclusive bounds' mapped to NumPy
method='linear' with values equal to either bound kept), Me_stddev is the population standard deviation (ddof=0) of the
same set, and stations and waveforms count the selected measurements before trimming. Scientific constants were not
tuned; they were read from the supplied processing contract and ak135Q propagation lookup, and computed values were
written to eight decimal places.

Steps:

1. **construct** (construct): Verify, calibrate, measure, select, aggregate and plot all supplied observations Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Recompute aggregation and validate identity, constraints, counts and PNG integrity Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| arrival_selection | Use the first ObsPy TauP ak135 arrival named P | The processing contract names ak135 and phase P; TauP is a standard local model resource and avoids treating request boundaries as observations. | low |
| trace_continuity | Process each unmerged MiniSEED trace independently | The contract prohibits gap filling and requires trace-index tie breaking; an individual trace preserves actual samples and identity. | medium |
| event_observation_counts | Set stations and waveforms to valid selected pre-trim station measurements | This makes both counts directly reproducible from the released one-row-per-station table while Me_waveforms_used records the post-trim count. | low |
| serialization | Serialize computed floats to eight decimal places | Eight decimals retain substantially more precision than the physical reconstruction supports and permit exact bounded aggregation checks. | low |
| quantile_label_mapping | Map the contract label 'linear, inclusive bounds' to NumPy method='linear' and retain values equal to either bound | The supplied label combines the quantile interpolation method and trimming-bound comparison; NumPy exposes only the interpolation portion as its method argument. | low |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| event_subset_contract.json | JSON |  |
| processing_contract_v1.json | JSON |  |
| ak135q_propagation_lookup.json | JSON |  |
| raw | directory containing manifest, FDSN text and MiniSEED |  |
| gfz2021ykge.txt | FDSN event text |  |
| gfz2022atdz.txt | FDSN event text |  |
| gfz2022jsxr.txt | FDSN event text |  |
| gfz2022oogo.txt | FDSN event text |  |
| gfz2022shod.txt | FDSN event text |  |
| gfz2022skgc.txt | FDSN event text |  |
| gfz2022sovf.txt | FDSN event text |  |
| gfz2022uoko.txt | FDSN event text |  |
| gfz2022wcnj.txt | FDSN event text |  |
| gfz2022wpnl.txt | FDSN event text |  |
| gfz2023antj.txt | FDSN event text |  |
| gfz2023bfnq.txt | FDSN event text |  |
| gfz2023cnwr.txt | FDSN event text |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| serialization_decimals | 8 |
| figure_dpi | 180 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step checked the integrity of the raw manifest, the fixed identity and order of the 13 events, the exact
CSV headers, unique station keys and station measurement constraints, and that the event counts follow from the station
table. It also re-aggregated the event statistics from the eight-decimal station values (largest difference 5.8e-9
magnitude units, below the declared 2e-8 tolerance) and checked the integrity of the supporting figure.

Full record: `references/checks.md`.

## Lessons and limits

This is a sensitivity-only reconstruction: counts are converted to velocity with the supplied scalar channel
sensitivity, but the frequency-dependent instrument response is not deconvolved. The values should be interpreted within
the supplied processing contract, not as a byte-for-byte reproduction of the published GEOFON catalog. The 145
waveform files gave 149 valid trace candidates, and 138 station measurements remain after eleven lower-ranked duplicates
were excluded; among the unusable candidates, five had sample rates inconsistent with their channel metadata and two did
not exceed the exclusive SNR threshold of 3. No observation was fabricated, padded or gap-filled, and traces are never
merged across gaps. Every event meets the contract minimum of eight valid selected stations before trimming. The figure
uses a longitude/latitude frame without coastlines.


## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Verify, calibrate, measure, select, aggregate and plot all supplied observations |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Recompute aggregation and validate identity, constraints, counts and PNG integrity |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_geofon` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
