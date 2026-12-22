# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## use_filtered_supplied_components (step construct; high sensitivity)

- Choice: Treat SWS, SWE, RZSM and glacier files as already 250-km Gaussian-filtered and do not filter twice.
- Alternatives: Apply a second 250-km filter; Rebuild from unavailable native-resolution source products
- Why: File names and variable metadata explicitly identify the supplied components as 250-km filtered; the article requires this filtering before subtraction.

## month_alignment (step construct; high sensitivity)

- Choice: Use TWS observed months as the target axis and match other components by calendar year and month.
- Alternatives: Interpolate missing GRACE months; Use all 258 calendar months
- Why: Article section 2.3.4 performs subtraction only for months with GRACE/GRACE-FO data; this preserves the mission gaps.

## land_mask (step construct; medium sensitivity)

- Choice: Retain cells with land_fraction > 0.5 from the supplied no-Greenland/no-Antarctica mask.
- Alternatives: Any-land mask; Unmasked grid
- Why: Article section 2.3.1 defines the output mask as the strict majority-land mask.

## official_is_downstream (step validate; high sensitivity)

- Choice: Read official GWSA only after the reconstruction is written and frozen.
- Alternatives: Fit or tune construction to official GWSA
- Why: Required interpretation boundary and source-data restriction; shared lineage permits only a reproduction diagnostic.

## bounded_wells (step validate; medium sensitivity)

- Choice: Inspect up to 12 deterministic metadata-selected groundwater-level wells per country and standardize sign/scale before correlation.
- Alternatives: Load every available well; Use water-quality or abstraction observations
- Why: Provides a bounded sanity check while respecting measurement convention and excluding non-storage-related parameters.

