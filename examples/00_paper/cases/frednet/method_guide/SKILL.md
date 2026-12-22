---
name: frednet
description: How the dataset 'FReDNet IGb14 three-component long-term velocity product' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# FReDNet IGb14 three-component long-term velocity product: how it was built

## What this task is

This product contains station-level north, east and up velocities for the 17 supplied FReDNet daily position series. It uses offset-aware, annual/semiannual, formal-uncertainty-weighted linear fits with synchronized iterative outlier-day rejection. Velocities and their 1-sigma trend uncertainties are in millimetres per year.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Each station's north, east and up daily positions were fitted separately by weighted least squares with weights
1/sigma^2 from the formal position uncertainties. The model has an intercept, a linear trend, annual and semiannual sine
and cosine terms, and one step term for each listed discontinuity date; time is elapsed days from the station's first
epoch divided by 365.25. Days with a formal uncertainty above 0.02 m in any component were excluded first. Then, in up
to 20 rounds, a day was rejected from all three components when any component residual exceeded 3 times that
component's weighted RMS (WRMS), until no day exceeded the threshold. The trend uncertainty is the residual-scaled
standard error from the inverse WLS normal matrix; the filter, rejection multiple and iteration bound were fixed by the
method contract, not tuned.

Steps:

1. **construct** (construct): Verify inputs, parse PBO series, fit contract model, and render scientific artifacts. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Check station coverage, finite values, diagnostics invariants, reference frame and figure readability. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| decimal-year-basis | Use elapsed days divided by 365.25 from each station's first epoch. | This is stable, translation-invariant and supplies the trend and harmonic phase basis without reducing date precision. | low |
| synchronized-rejection | Reject a day from all components when any component residual exceeds its component-specific 3-WRMS threshold. | This directly implements the contract's synchronized iterative day rejection and preserves component comparability. | medium |
| diagnostic-subset | Plot the first, middle and last stations in manifest order. | Manifest-index selection is deterministic and does not tune presentation to fit outcomes. | low |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| station_manifest.csv | CSV |  |
| station_offsets.csv | CSV |  |
| positions | PBO .pos directory |  |
| input_format_contract.json | JSON |  |
| method_contract.json | JSON |  |
| public_manifest.json | JSON |  |
| README.md | Markdown |  |
| execution_output_contract.json | JSON |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| formal_sigma_filter_m | 0.02 |
| wrms_rejection_multiple | 3.0 |
| maximum_clip_iterations | 20 |
| days_per_year | 365.25 |
| figure_dpi | 160 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step checked that the output station set and order match the station manifest with one row per
station, that all velocities are finite and all uncertainties non-negative, and that date ranges are ordered. It also
checked the method diagnostics: observation and rejection counts reconcile with the table and the two exclusion stages,
every fit converged within the iteration bound and final WRMS values are finite and non-negative. The declared static
method values and the IGb14 reference frame, the byte size and SHA-256 of every file in the public manifest, and the
readability of the figures were checked as well.

Full record: `references/checks.md`.

## Lessons and limits

The estimates are conditional on the supplied processed daily positions, formal uncertainties, observation span and
listed discontinuities. They are IGb14 velocities, not ETRF14 or Eurasia-fixed velocities. Offset coefficients are
nuisance parameters and do not classify events. The uncertainties are conditional fit uncertainties, not complete
geophysical error budgets: they include no temporally correlated noise model, no external frame uncertainty and no
uncertainty in discontinuity dates. The product does not recreate raw GNSS observations and does not independently
validate the upstream positioning.


## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Verify inputs, parse PBO series, fit contract model, and render scientific artifacts. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Check station coverage, finite values, diagnostics invariants, reference frame and figure readability. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_frednet` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
