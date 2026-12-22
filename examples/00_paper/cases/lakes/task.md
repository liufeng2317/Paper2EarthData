# Greenland Ice-Marginal Lake Inventory: 2016–2023 Reproduction

## Objective and intended use

Construct a standardized 2016–2023 annual inventory and change product for Greenland ice-marginal lakes from the supplied post-classification method geometries. The product should support lake-level, regional, and Greenland-wide analysis of annual lake extent, surface area, area trend, and the available August surface-temperature estimates.

This is a post-classification derivative. It begins from annual `DEM`, `SAR`, and `VIS` geometries and does not claim to rerun satellite-image acquisition, Google Earth Engine classification, or manual lake verification. Within these geometries, direct annual water extent is represented by the `SAR` and `VIS` methods; `DEM` identifies potential depressions and is not annual observed water.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Current input release and data boundary

Use only these local, read-only historical inputs:

- `input/greenland_lake_method_geometries.zip`
- `input/public_a_manifest.json`
- `input/public_a_profile.json`

The ZIP SHA-256 is `e5ac91addb3cf9b9d10c204789325d8135da041f54abb86e5a7215100d48ab8f`. It contains an internal README, an internal manifest, and eight annual GeoParquet files named `method_geometries_YEAR.parquet` for 2016 through 2023. Each annual table has `year,lake_id,region,margin,method,source,start_date,end_date,temp_aver,geometry` and uses EPSG:3413.

Inspect the archive inventory, manifests, schemas, CRS, geometry types, invalid or empty geometries, duplicate records, categorical values, annual support, lake identifiers, and missingness before transformation. Leave the copied inputs unchanged and extract only inside your working directory.

The sibling `data/future_releases/` directory is a download staging area and is not an input to this run. Do not read files from it, even if it is no longer empty. Do not read example references, expert products, evaluator materials, previous runs, other papers, author outputs, or network resources.

## Scientific construction

### Annual direct-water inventory

Build one annual direct-water inventory row per lake and year from the supplied geometries: standardize the geometries, combine the direct-water method extents for the same lake and year so overlapping methods are not double-counted, and derive each lake's annual surface area from its combined geometry in EPSG:3413. Handle invalid, empty, or non-polygonal input geometry, conflicting attribute values, and year disagreements explicitly rather than silently, and record every exclusion.

### Lake-area change

For every lake observed in at least two annual inventories, estimate an annual area-change rate from all of its supported years, and classify each lake as `larger`, `smaller`, or `stable` under a documented rate threshold. Record the supported-year count, first and last year, the estimated rate, and the change class. Do not replace the all-supported-year rate with first-to-last change or interpolation.

### Surface-temperature derivative

Independently of the geometry filter, aggregate the available finite surface-temperature values for each lake and year into one standardized annual value. Do not fill missing temperatures or infer them from region, lake area, or neighbouring years.

### Method and provenance diagnostics

Record annual input and output counts, unique lakes, geometry repairs and exclusions, direct-water rows, areas, missing temperatures, and trend-class counts, plus the filtering reasons, so the construction can be audited. These diagnostics are not additional scientific products.

Keep archive inspection, geometry standardization, annual inventory construction, temperature aggregation, trend estimation, and visualization in one compact scientific construction stage rather than splitting the work by year or region.

## Core scientific outputs

Produce four core artifacts:

1. `greenland_lake_annual_inventory.gpkg`
   - one inventory layer in EPSG:3413;
   - columns `year,lake_id,region,margin,area_km2,geometry`;
   - one unique row per `(year, lake_id)`, sorted by year and lake ID;
   - geometry and area derived only from the declared direct-water extent.
2. `greenland_lake_area_change.csv`
   - columns `lake_id,n_years,first_year,last_year,slope_km2_per_year,change_class`;
   - one sorted row for every lake with at least two supported years.
3. `greenland_lake_surface_temperature.csv`
   - columns `year,lake_id,temp_aver_c`;
   - one sorted row for every finite supported `(year, lake_id)` temperature aggregate.
4. `greenland_lake_inventory_overview.png`, a readable four-panel diagnostic figure derived from the released tables: the 2016 and 2023 inventories as maps, annual Greenland-wide lake count and total observed area, and the distribution of estimated area-change rates by change class.

Use equal map aspect, clear units, and no basemap or interpolated lake geometry. Implementation code, workflow figures, manifests, QC diagnostics, framework reports, and validation records are supporting provenance rather than additional core products.

## Scientific quality requirements

At minimum, verify that:

- the copied source hashes, archive inventory, eight annual members, schemas, and CRS agree with the inspected inputs;
- output keys are unique and sorted, years remain within 2016–2023, and every annual geometry is valid, non-empty, polygonal, and in EPSG:3413;
- every `area_km2` agrees numerically with its released geometry area and no method overlap is double-counted;
- trend rates, supported years, endpoints, and classes can be recomputed from the released annual inventory;
- temperature keys and aggregates can be recomputed from the declared finite input support;
- missing source years, geometries, and temperatures remain missing rather than being silently reconstructed;
- reopening the GPKG and CSV files preserves schema, CRS, keys, values, geometry, ordering, and missingness.

Diagnostic plausibility checks must not become undocumented geometry, area, or temperature filters. Presentation or report formatting must not invalidate an otherwise correct scientific dataset.

## Interpretation boundary

Annual presence in this product means that at least one supplied direct-water method geometry supports the lake in that year. Absence can reflect true lake absence, observational limitations, classification failure, or later filtering. Area-change rates describe the supplied 2016–2023 support and do not alone establish a climatic cause. This run is a fixed historical reproduction; extending the time series belongs to the separate extension request.
