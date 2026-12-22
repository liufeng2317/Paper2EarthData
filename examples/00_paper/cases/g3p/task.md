# G3P Groundwater Storage Anomaly Product

## Objective

Reproduce the construction workflow of the G3P (Global Gravity-based Groundwater Product) dataset and rebuild a comparable groundwater storage anomaly product.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source Data

All raw and reference data are stored in:

```text
input/G3P
```

Use these subdirectories:

- `G3P_v1.12`: official G3P v1.12 component data and reference product.
- `G3P_v1.12/TWS`, `G3P_v1.12/SWS`, `G3P_v1.12/SWE`, `G3P_v1.12/RZSM`, `G3P_v1.12/Glacier`: the supplied water-balance component datasets.
- `in_suit_data`: in-situ groundwater observations for Brazil, France, and the United States.
- `land_ocean_mask`: land-ocean masks at multiple spatial resolutions.

The official `G3P_v1.12/GWSA` product is a comparison target only. Construct your product from the supplied components and your documented method; do not copy from, fit against, or tune toward the official product, and compare with it only after your reconstruction is complete and frozen.

## Construction Workflow

Inspect the supplied datasets and identify their variables, dimensions, units, calendars, resolutions, and missing values. Harmonize the components onto a common monthly time axis, grid, and unit convention, and reconstruct monthly groundwater storage anomaly over the available period as the residual of the terrestrial water balance given the supplied components, following the published G3P formulation. The harmonization and implementation choices are yours to derive and document.

Use in-situ groundwater observations as a bounded independent sanity check when usable records are available. Produce a clean, reproducible Python workflow with clear functions, saved intermediate outputs, figures, and a final report.

## Scientific Definition

Groundwater storage anomaly is reconstructed from the supplied component datasets through the G3P water-balance relationship; its exact formulation and handling of the land mask follow the published G3P method and the supplied data conventions.

## Validation Requirements

Compare against the official product using global difference measures, error statistics, spatial difference maps, and selected regional time series. For in-situ validation, inspect each region's records independently, select a bounded set of usable storage-related observations (groundwater level, water depth, or water-level elevation only), and summarize temporal agreement where possible. If a region has no usable wells after bounded inspection, report the exclusion reason and continue.

## Expected Outputs

Save all outputs under the run directory:

- `reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc`
- `validation_against_official_g3p.csv`
- `in_situ_validation_summary.csv`
- Figures for maps and time series.
- A concise README or report explaining data sources, processing steps, assumptions, validation results, and remaining differences from the official G3P product.

## Implementation Notes

- Be careful not to overwrite original data.
- Prefer robust NetCDF/xarray-based processing.
- Document every assumption.

## Interpretation Boundary

Agreement with the official G3P product is a reproduction diagnostic rather than independent validation because official G3P components and the comparison product share processing lineage. In-situ comparisons are bounded sanity checks whose sign and scale depend on each monitoring record's measurement convention; they do not establish global groundwater accuracy or causal attribution.
