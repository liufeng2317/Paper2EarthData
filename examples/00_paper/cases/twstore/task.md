# TWSTORE Multidecadal Terrestrial-Water-Storage Reconstruction

## Objective and intended use

Construct a monthly global terrestrial-water-storage anomaly (TWSA) reconstruction for January 1984 through December 2020. Combine the supplied climate predictors with the long-wavelength SLR–DORIS constraint in regional EOF space, then reconstruct TWSA and its uncertainty on the supplied 0.5° land grid.

The product is intended for analysing multidecadal terrestrial-water-storage variability and for testing updates with additional months or predictor records. It is a bounded, paper-aligned reconstruction from the supplied regional-mode package, not an exact reproduction of unpublished TWSTORE processing choices. The 0.5° grid is a sampling grid; the effective resolving scale remains several hundred kilometres.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source data and authoritative boundary

Use only the local, read-only directory:

`input/input`

Its scientific inputs are:

- `input_contract.json`, defining keys, support, prohibited inputs, and the EOF reconstruction equation;
- `target_grid.nc`, defining the target coordinates, land mask, region identifiers, cell identifiers, and cell areas;
- `regional_mode_features.csv.gz`, containing monthly climate predictors and SLR–DORIS mode series for 1984–2020;
- `target_pc_training.csv.gz`, containing GRACE-derived target PCs and variances only for 2003–2010;
- `regional_eof_basis.csv.gz`, mapping regional-mode PCs to valid grid cells;
- `regional_static.csv.gz` and `slr_doris_pc.csv.gz`, providing regional metadata and the explicit geodetic mode series;
- the source-lineage files, documenting the meaning and provenance of the bounded predictor package; use them as metadata, not as additional numerical predictors.

`input_contract.json` is authoritative for the interfaces, coverage, masks, and the EOF reconstruction equation; this request does not restate that equation, and you should read and apply the contract rather than transcribe it. Leave the source directory unchanged. Do not use author TWSTORE fields, ESA validation data, benchmark references, previous run outputs, or externally retrieved replacements as construction or tuning inputs.

Before modelling, inspect schemas, dtypes, units, coordinate ordering, missingness, duplicate keys, temporal coverage, region/mode support, and consistency between the feature, target, basis, static, and grid tables. Do not infer scientific values from row positions or filenames.

## Regional-mode reconstruction

Use `(time, region_id, mode_id)` as the feature and target key. Target PCs are available only for a limited public training window; the complete output period spans January 1984 through December 2020. Establish both covers from the data and the contract rather than from this request.

Build a deterministic, leakage-free model independently for each regional mode: train only on that mode's public target-PC labels within the training window, never manufacture labels outside it, fit any preprocessing only on the training portion of each validation split, and account for the supplied target-PC variance as training-observation uncertainty where statistically appropriate rather than as a predictor. Compare a climate-driven candidate with one that incorporates the supplied SLR–DORIS mode series, and select or combine them from blocked temporal validation — random row splits are not scientifically appropriate for autocorrelated monthly data. Refit the selected rule on all public training months and predict every month of the output period, using explicit random seeds wherever an estimator is stochastic. Prefer the simpler deterministic model when added complexity does not improve held-out performance, and handle missing or constant predictors explicitly rather than silently replacing an entire mode with pooled information from other regions.

The modes are repeated instances of one regional-mode modelling operation, not separate scientific products or planning stages. Process them with a common deterministic implementation and retain compact aggregate diagnostics plus only the mode-level details needed to audit exceptions.

Estimate a finite, non-negative uncertainty for every predicted regional-mode PC from blocked residual behaviour, the supplied target-PC variance, model disagreement, or a documented combination of these sources. The resulting gridded variance must have meaningful spatial and temporal variation; do not create time variation by an arbitrary multiplier solely to satisfy this requirement. A zero field or global constant is not acceptable. Record material model choices, validation results, fallbacks, and uncertainty assumptions in stage evidence or product metadata rather than creating an extra scientific output solely for bookkeeping.

## Spatial reconstruction

Reconstruct the target grid using the exact convention defined in `input_contract.json`, including its loading and area-weight factors, and use only the modes associated with each cell's declared region. Propagate the regional-mode uncertainty through the same linear basis under a clearly stated covariance assumption, applying the variance-propagation form the contract requires rather than reconstructing variance as if it were a PC value. Do not resample, interpolate, smooth, or geographically extend the supplied EOF basis. Cells that the source grid encodes as invalid land, including Greenland and Antarctica, must remain missing.

Preserve the supplied latitude and longitude values and their ordering. Use monthly timestamps from `1984-01-01` through `2020-12-01` without gaps or duplication.

## Core scientific outputs

Produce two core artifacts:

1. `twstore_monthly_1984_2020.nc` containing:
   - dimensions and coordinate order `time=444`, `lat=360`, `lon=720`;
   - `twsa(time,lat,lon)` in `mm`;
   - `twsa_variance(time,lat,lon)` in `mm2`;
   - the supplied `valid_land`, `region_id`, `superregion_id`, `cell_id`, and `cell_area` grid-support variables;
   - compressed, chunked storage suitable for time-slice and regional access;
   - clear coordinate, variable, source-lineage, reconstruction-method, uncertainty, and spatial-resolution metadata.
2. `twstore_overview.png`, generated by reopening the completed NetCDF. Use one concise two-panel scientific figure showing:
   - the 1984–2020 valid-land linear TWSA trend on the longitude/latitude grid with a zero-centred diverging colour scale and units; and
   - the area-weighted global valid-land deseasonalized TWSA series with a corresponding ±1 standard-deviation uncertainty envelope. State the climatology period used for deseasonalization. Derive the global uncertainty from the regional-mode uncertainty under the same declared covariance assumption; do not obtain it by treating grid cells that share EOF modes as independent observations.

The implementation scripts, model diagnostics, framework workflow figure, reports, manifests, and validation records are supporting provenance rather than additional core dataset products.

## Scientific quality requirements

At minimum, verify that:

- all expected feature, target, and EOF keys are unique and their region/mode membership agrees with the input contract;
- training labels outside the public training window are absent and never synthesized or used during model selection;
- validation is temporally blocked and preprocessing does not leak information from held-out blocks;
- every declared regional mode produces a complete-period finite PC estimate and a finite non-negative uncertainty estimate;
- the EOF reconstruction applies the contract's loading and area-weight factors exactly once;
- output coordinates, grid-support variables, masks, and cell identifiers match `target_grid.nc` exactly;
- no invalid-land cell contains finite TWSA or variance values, and all valid-land cells have complete monthly coverage;
- TWSA and variance are finite and non-degenerate on valid land, variance is non-negative, and extreme values or abrupt temporal jumps are inspected rather than silently clipped;
- representative regional and global series retain seasonal and low-frequency variability and are consistent with the released grid values;
- reopening the NetCDF preserves values, missingness, dimensions, metadata, compression, and coordinate order;
- the overview figure is calculated from the released NetCDF and agrees with its time span, masks, values, and uncertainty.

Empty or constant reconstructions, temporal leakage, use of prohibited reference data, incorrect EOF scaling, changed grid geometry, finite values outside the land mask, or undocumented replacement of failed regional modes are scientific construction failures. Minor presentation and report-format issues must not invalidate otherwise correct scientific artifacts.

## Interpretation boundary

The reconstruction is conditional on the supplied regional EOF basis, the GRACE-era target-PC training window, the climate predictors, the SLR–DORIS series, and the selected blocked-validation model. Regional EOFs learned from the GRACE era are assumed to remain applicable before that era, and human water-management signals may not be transferable through climate predictors alone. Uncertainty estimates describe the bounded reconstruction and its stated covariance assumptions; they are not a complete account of structural error in the source products or EOF stationarity.

Author TWSTORE products and independent ESA land-water-storage products may be used only for post-construction evaluation, never for fitting, selection, calibration, or repair.
