---
name: nh-swe
description: How the dataset 'Kühtai daily snow water equivalent' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Kühtai daily snow water equivalent: how it was built

## What this task is

This dataset contains one reconstructed snow water equivalent (SWE) estimate for each of 7,305 supplied daily Kühtai snow-depth records, covering 20 complete snow years in two continuous date blocks (1992-09-01–2000-08-31 and 2002-09-01–2014-08-31).

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

SWE was reconstructed from daily snow depth alone with a mass-conserving depth-increment bucket. A rise in depth adds
SWE at a fresh-snow density; a fall in depth is first treated as settlement at constant SWE, and once the bulk density
reaches a maximum density further loss removes SWE as melt; zero depth means zero SWE. The state is carried from day to
day and reset only where the record has a gap. The two densities were not fixed in advance but selected for the site
from a predeclared 7 x 7 grid (fresh 60-180, maximum 300-600 kg m-3) by the root-mean-square error against the sparse
SWE observations of the calibration years, with a leave-one-snow-year-out check of how the selection generalizes.

Steps:

1. **construct** (construct): Select densities using public calibration and reconstruct SWE. Reference script: `scripts/reference/construct_swe.py`.
2. **validate** (evidence): Independently check source preservation, recurrence, values, block boundary, figure, and temporal behaviour. Reference script: `scripts/reference/validate_product.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| method | Mass-conserving depth-increment bucket with density capacity | Preserves temporal evolution and explicitly represents fresh snow, settlement, and melt with variables and information supplied; original code/site climate parameters are outside the permitted production bundle. | high |
| parameter_selection | Fixed 7x7 density grid, RMSE selection, leave-one-snow-year-out check | Finite predeclared candidates make every searched configuration auditable and held-out behaviour explicit while remaining within published physical ranges. | high |
| state_boundary | Carry state on adjacent days and reset at discontinuous blocks only | Matches the supplied continuous blocks and prevents prohibited leakage across the gap without imposing artificial annual discontinuities. | high |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| kuhtai_daily_input.csv.gz | gzip-compressed CSV | date; snow_year_start; snow_depth_m (m); f_snd; calibration_swe_mm (mm); calibration_f_swe |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| input_file | kuhtai_daily_input.csv.gz |
| site_label | Kühtai |
| date_windows | [{"start_date": "1992-09-01", "end_date": "2000-08-31"}, {"start_date": "2002-09-01", "end_date": "2014-08-31"}] |
| fresh_density_candidates_kg_m3 | [60, 80, 100, 120, 140, 160, 180] |
| maximum_density_candidates_kg_m3 | [300, 350, 400, 450, 500, 550, 600] |
| date_gap_days | 1 |
| zero_depth_tolerance_m | 0.0 |
| output_decimals | 3 |
| figure_dpi | 150 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step recalculated every value from depth and the selected densities, and checked that every source date
is kept once and in order, that SWE is finite, non-negative and zero at zero depth, that the state resets only at the
record gap, and that the diagnosed bulk density stays within a physical range (50-600 kg m-3). Agreement with the
calibration observations (RMSE, bias, MAE) and the leave-one-snow-year-out errors were reported; they show the
interannual spread and are not an independent validation of the series.

Full record: `references/checks.md`.

## Lessons and limits

Read the CSV directly with software supporting gzip compression. `swe_mm` is finite, non-negative, and exactly zero wherever supplied snow depth is zero. These are reconstructed values; they are not the sparse public calibration measurements.

The result is conditional on the supplied point snow-depth record and documented construction. Calibration agreement is not independent validation of the full series. Do not generalize the estimates beyond Kühtai, infer conditions across the unsupplied gap, or treat blank calibration cells as observed zeros. Source quality flags are reported but not corrected because their coding semantics were not supplied.
Results depend most on: method, parameter_selection, state_boundary (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct_swe.py | Select densities using public calibration and reconstruct SWE. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate_product.py | Independently check source preservation, recurrence, values, block boundary, figure, and temporal behaviour. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_nh_swe` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
