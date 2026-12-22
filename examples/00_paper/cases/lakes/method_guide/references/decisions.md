# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## direct-water-support (step construct; high sensitivity)

- Choice: Use SAR and VIS geometries; exclude DEM from annual water extent.
- Alternatives: Include DEM depressions as water; Use one direct-water method only
- Why: The task and supplied article distinguish direct observed water from potential DEM depressions.

## overlap-combination (step construct; high sensitivity)

- Choice: Union all standardized polygonal SAR/VIS fragments per lake and year.
- Alternatives: Sum method areas; Prefer one method; Intersect methods
- Why: A union preserves all declared direct-water support without double-counting overlap.

## geometry-repair (step construct; low sensitivity)

- Choice: Apply make_valid to invalid direct-water geometries and retain polygon components only; log every repair or exclusion.
- Alternatives: Drop all invalid geometry; Use zero-width buffering
- Why: This is deterministic, explicit, and avoids turning lines or points into lake area.

## attribute-conflicts (step construct; low sensitivity)

- Choice: Reject and log a lake-year group if region or margin has more than one distinct value.
- Alternatives: Select the first value; Use a majority value
- Why: Rejecting an ambiguous key avoids silently assigning categorical metadata.

## temperature-aggregate (step construct; low sensitivity)

- Choice: Take the arithmetic mean of every finite temp_aver row per lake and year, independently of method and geometry filters.
- Alternatives: Use only direct-water rows; Impute missing values; Select the first finite value
- Why: This uses all available finite support and makes no spatial or temporal inference.

## trend-estimator (step construct; medium sensitivity)

- Choice: Fit an ordinary least-squares slope to all supported annual areas and classify using an inclusive stable interval of ±0.05 km2/year.
- Alternatives: First-to-last change; Interpolate absent years; Robust regression
- Why: The article specifies a linear-regression rate and the task requires every supported year without interpolation.

