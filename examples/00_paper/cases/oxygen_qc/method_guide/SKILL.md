---
name: oxygen-qc
description: How the dataset 'Global Ocean Oxygen Profile QC — bounded paired-profile subset' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Global Ocean Oxygen Profile QC — bounded paired-profile subset: how it was built

## What this task is

This dataset applies the automated dissolved-oxygen checks described by Gouretski et al. (2024), DOI `10.5194/essd-16-5503-2024`, to the two supplied paired core/BGC-Argo profiles. It contains 574 observed levels and preserves every source row, its order, and its exact `(profile_id, level_index)` key.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Each observed level was tested by the paper's automated checks in paper order, and each check writes a binary
rule-violation flag; the unusable mask is iap_bad = qc_2 OR qc_3 OR qc_4 OR qc_7 OR qc_8 OR qc_9. Enabled were the global
ranges by depth and temperature (qc_2, qc_3), maximum solubility (qc_4, observed saturation from Garcia-Gordon
coefficients in umol kg-1 against the depth-varying oversaturation curve to 200 m and 100% below), stuck value (qc_5),
multiple extrema (qc_6, ranked local-extremum magnitudes against the Argo Figure 7d curve, flagging the whole profile),
spike (qc_7) and excessive flagged percentage (qc_10). Because the collection is paired core and BGC-Argo profiles, the
paper's Argo thresholds were used: a standard deviation of 1 umol kg-1 and at least seven valid levels for qc_5, and all
levels flagged by qc_10 when checks 1-9 flag more than 15% of them. Tabulated thresholds were linearly interpolated in
their physical coordinate and never extrapolated. qc_1, qc_8 and qc_9 were set to zero because GEBCO bathymetry and the
paper's gridded local oxygen and gradient fences were not supplied, and missing oxygen counts as a qc_2 failure without
imputation.

Steps:

1. **construct** (construct): Apply the enabled paper-aligned checks and construct tables, metadata, and diagnostic. Reference script: `scripts/reference/construct_qc.py`.
2. **validate** (evidence): Independently verify row identity, binary logic, disabled checks, missing-data policy, and profile closure. Reference script: `scripts/reference/validate_qc.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| disable-unavailable-spatial-checks | Set qc_1, qc_8, and qc_9 to zero. | GEBCO bathymetry and the paper's gridded local oxygen and gradient fences are absent; task rules require disabling only affected checks and forbid replacement inputs. | high |
| collection-is-argo | Use the paper's Argo thresholds for qc_5, qc_6, and qc_10. | The supplied bounded source is explicitly described as paired core and BGC-Argo profiles; this is a collection-level property, not an identity-derived label. | high |
| threshold-interpolation | Linearly interpolate tabulated thresholds and never extrapolate. | Tables are regular 1 m or 1 degree sampled curves; linear interpolation respects their continuous physical coordinates without extending supported ranges. | low |
| solubility-units | Use the Garcia-Gordon coefficient form returning oxygen saturation in umol kg-1. | This standard oceanographic form consumes reported temperature and salinity and directly matches the observation and percent-threshold units described in section 3.3. | medium |
| multiple-extrema-curve | Compare ranked successive local-extremum magnitudes with the transcribed Argo Figure 7d threshold curve and flag the whole profile. | This operationalizes the figure's two-dimensional number-versus-magnitude boundary and its profile-shape interpretation. | medium |
| missing-oxygen | Treat missing/nonfinite oxygen as a qc_2 gross-range failure and do not impute any variable. | This guarantees missing oxygen is never classified as usable while retaining the source level and exact key. | low |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| paired_profiles.csv | CSV | profile_id; level_index; latitude (degrees_north); longitude (degrees_east); depth_m (m); temperature_c (degree_C); salinity_psu (PSU); oxygen_umol_kg (umol ... |
| article.md | Markdown |  |
| public_support/global_oxygen_limits_vs_depth_1m.dat | whitespace table |  |
| public_support/global_oxygen_limits_vs_temperature_on_1_degree.dat | whitespace table |  |
| public_support/oversaturation_limit_vs_depth_1m.dat | whitespace table |  |
| public_support/spike_threshold_vs_depth_1m.dat | whitespace table |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| instrument_type | argo |
| argo_stuck_std_umol_kg | 1.0 |
| argo_excessive_flag_fraction | 0.15 |
| minimum_profile_levels | 7 |
| deep_supersaturation_limit_percent | 100.0 |
| supersaturation_transition_depth_m | 200.0 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step checked that output rows and their order match the source (profile_id, level_index) keys exactly,
that the flag table has the declared schema and all flags are binary integers, and that the disabled checks qc_1, qc_8
and qc_9 are zero. It recomputed the six-component iap_bad formula on every row, checked the missing-oxygen policy and
the coverage of the threshold-table supports, and checked that the per-profile summary counts close against the flag
table.

Full record: `references/checks.md`.

## Lessons and limits

A flag identifies a rule violation, not proof that an observation is physically impossible. Real extremes can be rejected, and thresholds may require revision as observing systems and benchmark collections evolve. No measurements were repaired, imputed, synthesized, removed, or interpolated.
Results depend most on: disable-unavailable-spatial-checks, collection-is-argo (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct_qc.py | Apply the enabled paper-aligned checks and construct tables, metadata, and diagnostic. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate_qc.py | Independently verify row identity, binary logic, disabled checks, missing-data policy, and profile closure. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_oxygen_qc` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
