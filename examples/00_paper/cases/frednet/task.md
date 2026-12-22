# FReDNet GNSS Three-Component Long-Term Velocity Product: Historical Reproduction

## Objective and intended use

Construct a station-level GNSS velocity product for the 17 supplied FReDNet daily position time series. Estimate long-term north, east, and up velocities and their trend uncertainties while accounting for seasonal signals, known discontinuities, heterogeneous observation uncertainty, and isolated anomalous days.

The product should support regional crustal-deformation analysis, station comparison, and subsequent geodetic modelling. It is a velocity estimate derived from the supplied processed daily position series; it is not a new GNSS observation archive or an independent validation of the upstream positioning solution.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source data and authoritative contracts

Use only the copied local, read-only reproduction snapshot:

`input/reproduction_igb14_2002_2022`

The scientific inputs are:

- `station_manifest.csv`, defining the expected stations and position files;
- `positions/*.pos`, containing daily north, east, and up displacements and formal uncertainties in metres;
- `station_offsets.csv`, containing station-specific effective discontinuity dates;
- `input_format_contract.json`, defining the PBO `.pos` grammar and relevant columns;
- `method_contract.json`, defining the required estimation method and diagnostics;
- `public_manifest.json` and `README.md`, providing source provenance and public context.

Treat `input_format_contract.json` and `method_contract.json` as authoritative: the estimation model, outlier handling, and uncertainty calculation are read from the contract rather than restated here. Before fitting, verify every file declared by `public_manifest.json` against its recorded byte size and SHA-256. Do not read `data/future_snapshots/`, retrieve replacement task data from the network, read prior agent outputs as inputs, or modify the source directory.

## Scientific construction

Implement the estimation method declared in `method_contract.json` for all three components of every station, using a shared valid-day mask so the components remain comparable. Handle non-finite or unusable days, seasonal terms, listed discontinuities, and convergence behaviour as the contract and the data require, and record the exclusions and per-station diagnostics needed to audit every released fit. Do not fit undocumented nonlinear trends, smoothers, external priors, or station-specific hand-tuned corrections.

## Core scientific outputs

Produce the following scientific artifacts:

1. `velocity_estimates.csv`, with exactly one row for each station in `station_manifest.csv` and columns in this order:
   `station_id,north_mm_per_year,east_mm_per_year,up_mm_per_year,north_uncertainty_mm_per_year,east_uncertainty_mm_per_year,up_uncertainty_mm_per_year,n_observations,first_date,last_date`.
2. `method.json`, recording the contract method's static values together with, for every released station, the observation counts, rejection counts, iteration and convergence diagnostics, and final residual scatter required to audit the fit. Record the input snapshot and reference frame declared by the source files.
3. `velocity_summary.png`, comparing north, east, and up velocities with their uncertainties in one readable figure with a stable station order.
4. `fit_diagnostics.png`, showing fitted time series for a small deterministic subset of stations, distinguishing retained observations, rejected days, and listed offset dates.

Station identifiers must remain four-character uppercase codes and dates must use `YYYY-MM-DD`. Keep numeric outputs at sufficient precision for scientific reuse.

## Scientific quality requirements

At minimum, verify that the output station set exactly matches `station_manifest.csv` with no duplicate rows; that velocities, uncertainties, and residual diagnostics are finite and correctly signed; that `method.json` counts agree with `velocity_estimates.csv`; and that both figures agree with the released table and station diagnostics.

Empty results, a missing input station, silent non-convergence, or hard-coded station estimates are scientific construction failures. Minor presentation or report-format issues must not invalidate otherwise correct scientific artifacts.

## Interpretation boundary

The velocities are conditional on the supplied FReDNet daily position solutions, observation span, formal uncertainties, known discontinuity table, and the contract's model. They remain expressed in the IGb14 frame declared by the source files and must not be described as ETRF14 or Eurasia-fixed velocities. Known offsets are nuisance parameters, not inferred event classifications.

No author or processing-center velocity product is available within this construction boundary. Such products may be used by a separate evaluation process, but must not be sought, read, fitted, or used for tuning during this run.
