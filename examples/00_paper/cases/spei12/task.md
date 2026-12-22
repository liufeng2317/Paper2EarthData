# Global High-Resolution Monthly SPEI-12 Product

## Objective

Construct a monthly 12-month Standardized Precipitation Evapotranspiration Index (SPEI-12) product for the supplied bounded 0.05-degree grid from January 1981 through December 2022. This is a deterministic one-degree reconstruction of the paper product, not a global reconstruction.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source Data

Use only this public production input:

```text
input/monthly_precipitation_pet.nc
```

Expected SHA-256:

```text
8da1c74fd41ad5a548c8a4532cda8aa9c2b728566ef245f11aab81699aec9e8e
```

The input contains 504 month-start records from 1981-01 through 2022-12 on a 20×20 cell-centre grid spanning 40–41°E and 5–6°N in EPSG:4326. `precipitation` and `pet` are monthly totals in `mm month-1`; `valid_input=1` identifies usable cells.

Treat the source file and its parent benchmark directory as read-only. Do not access the case's `reference/`, `expert_product/`, `results/`, evaluator files, hidden support data, previous runs, or another drought-index product. Do not browse the web or fetch additional production data. The configured knowledge graph may support planning, but it is not a production-data source and cannot override this request's source boundary or scientific definition.

## Scientific Definition

Compute SPEI-12 following the established SPEI formulation (Vicente-Serrano et al., 2010) so that values are comparable across space and time. The distribution family, parameter estimators, and numerical conventions are method choices: adopt the established practice for this index, apply it uniformly across the grid, and document it. Do not fill, smooth, spatially filter, calibrate, or compare against an external product.

### Water Balance and Accumulation

Form the monthly climatic water balance from precipitation and PET and accumulate it over a 12-month window. The balance convention and the treatment of the first months of the record are construction choices to document.

### Calendar-Month Distribution Fitting

Standardize each calendar month separately onto a standard-normal scale using the distribution family and parameter estimators of established practice for this index.

### Generalized Logistic Transform

Where the established formulation specifies a parametric transform to reach the standard-normal scale, follow it as published; numerical safeguards at the distribution tails are yours to choose and document.

## Selection and Quality Rules

- Preserve all 504 input timestamps and the exact 20×20 source grid.
- Copy time, latitude, and longitude coordinate arrays and their dtypes from the input.
- Compute only where `valid_input=1`; preserve invalid-input cells and structurally undefined values as missing.
- Do not round intermediate values or replace failed fits with zero, a climatological value, or a default.

## Expected Outputs

Produce these scientific artifacts:

1. `spei12.nc`
2. `representative_spei12.png`

### NetCDF Product

`spei12.nc` must use NetCDF4 with dimensions exactly `time=504`, `latitude=20`, and `longitude=20`, in that order. It must contain the three coordinate variables and only one data variable:

```text
spei12(time,latitude,longitude)
```

The data variable must be float32 with:

```text
units = "1"
long_name = "12-month Standardized Precipitation Evapotranspiration Index"
```

### Representative Figure

Create one decodable, clearly readable PNG with two side-by-side panels: a map of SPEI-12 for 2015-12 on the supplied grid, and the 1981–2022 finite-cell monthly mean series with the target month marked. Choose layout, canvas size, and colour scale for legible labels; pixel dimensions and pixel-level similarity are not scientific validation criteria.

## Interpretation Boundary

This is a bounded reconstruction on the supplied grid and period, conditional on the supplied precipitation, PET, missingness, and the fitted distribution. SPEI describes standardized climatic water balance; it is not direct evidence of soil moisture, streamflow, crop loss, or drought impacts. Construction checks and plausible value ranges are not independent observational validation.
