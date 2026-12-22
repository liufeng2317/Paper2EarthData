---
name: sea-ice
description: How the dataset 'Arctic sea-ice-age transition, 1 October 2020' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# Arctic sea-ice-age transition, 1 October 2020: how it was built

## What this task is

This bounded product tracks the SIC present at the 15 September 2020 autumn minimum through 16 decoded daily OSI-455 drift intervals to 1 October, conditions that surviving fraction by daily OSI SAF SIC CDR v3.0, and assigns the remaining target SIC to ice formed after initialization.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

The sea-ice concentration (SIC) observed at the 15 September 2020 initialization was treated as the surviving
class and moved forward through 16 contiguous daily OSI-455 drift intervals, selected from their decoded time bounds,
to 1 October. Each day the survivor field was moved by forward Lagrangian-style transport of the equal-area 25 km cell
concentration, with bilinear conservative deposition, using the 75 km drift nearest-filled across missing vectors and
linearly interpolated, with edge queries clipped to the drift grid. After each step the survivor concentration was
capped at that day's valid observed SIC (article equation 9), so conditioning can remove survivor area but never creates
it. At the target time the first-year concentration is the non-negative residual of observed SIC minus the survivor
concentration, and the age is concentration-weighted: first-year ice takes the 16-day transition duration (0.043806
years, an upper bound) and survivors take a one-year lower bound (second-year-or-older; older classes are not
recovered). These two ages were set by the bounded definition, not fitted; valid open water has age zero.

Steps:

1. **construct** (construct): Decode sources, select chronology, advect survivor concentration, assign classes and write CF NetCDF Reference script: `scripts/reference/construct.py`.
2. **figure** (construct): Reopen released NetCDF and render two-panel projected map Reference script: `scripts/reference/figure.py`.
3. **validate** (evidence): Independently reopen archive and product and evaluate acceptance checks Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| advection | Daily Lagrangian-style forward transport of equal-area 25 km cell concentration with bilinear conservative deposition | Forward deposition conserves transported cell area before boundary loss and observation conditioning, is deterministic, and can be implemented from the supplied regular grids without importing external mesh code. | medium |
| conditioning | Cap the advected survivor concentration at each day's valid observed SIC | Implements article equation 9, represents melt/ridging or observation constraints, and ensures the survivor class never exceeds observed concentration. | high |
| drift_gaps | Nearest-fill missing 75 km drift components, then linearly interpolate and clip edge queries | Maintains deterministic motion through product gaps without silently deleting survivor mass; the limitation is disclosed. | medium |
| age | Concentration-weighted age using transition duration for first-year ice and one-year lower bound for survivors | Satisfies the bounded definition: new ice is no older than the transition and survivors are at least one year old, without pretending older classes were recovered. | high |
| mask | SIC land and lake bits are land; other finite SIC is nominal; missing non-land SIC is invalid | Preserves usable flagged SIC retrievals while separating unavailable numeric data and non-ocean cells. | low |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| public_a_open.tar.gz | tar.gz |  |
| article.md | Markdown |  |

Variable definitions and the outputs: `references/data.md`.

## Settings we used

| Setting | Value |
| --- | --- |
| initialization_time | 2020-09-15T12:00:00Z |
| target_time | 2020-10-01T12:00:00Z |
| survivor_age_years | 1.0 |
| year_days | 365.2425 |
| figure_dpi | 160 |
| fraction_tolerance | 1e-06 |
| coordinate_tolerance_m | 0.0 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

Separate checks reopened the source archive and the product and tested that exactly 16 contiguous decoded drift
intervals span initialization to target, that dimensions (432 x 432, one time) and the target date are exact, and that
coordinates and projection parameters equal the supplied mesh (tolerance 0 m). They also tested that both fractions lie
in 0-1 and sum to the independently decoded final SIC within 1e-6, that status flags, NaN placement and zero open water
are consistent, and that unavailable values stay raw IEEE NaN with automatic masking disabled. All checks are internal or
anchored to the supplied observations and mesh; none tests physical age accuracy.

Full record: `references/checks.md`.

## Lessons and limits

The product is conditional on the supplied SID and SIC fields and is a bounded deterministic method design, not the
full multi-year triangular-mesh CDR algorithm of the article. Missing drift is nearest-filled, the daily conservative
remap introduces grid-scale mixing, survivor mass can leave at the finite grid boundary, and daily SIC capping removes
transported survivor area. The survivor fraction is a single second-year-or-older class with a one-year lower-bound
age, and new ice carries an upper-bound age because its formation time within the interval is unknown. No independent
buoy, ice-chart or historical age state was supplied, so physical age accuracy cannot be assessed. This is not a direct
age observation or evidence of long-term climate behaviour. Land and invalid numeric values are IEEE NaN.
Results depend most on: conditioning, age (references/decisions.md).

## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Decode sources, select chronology, advect survivor concentration, assign classes and write CF NetCDF |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/figure.py | Reopen released NetCDF and render two-panel projected map |
| scripts/reference/validate.py | Independently reopen archive and product and evaluate acceptance checks |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_sea_ice` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
