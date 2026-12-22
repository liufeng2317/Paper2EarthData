# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## pre_target_state (step construct; medium sensitivity)

- Choice: Last finite observation through 2014-09-14 independently for each site and pixel; then same-site spatial median; then a declared physical default.
- Alternatives: Temporal interpolation using target-day MODIS; Cross-site borrowing
- Why: Preserves near-real-time causality and site isolation while guaranteeing a finite carried state.

## temperature_edge (step construct; high sensitivity)

- Choice: For the 25 pixels nearest each tower, compare an endpoint-envelope triangle and an OLS warm edge using sign, fveg span and physical bounds; use within-neighborhood temperature quantiles if the triangle is weak.
- Alternatives: Endpoint-envelope only; OLS edge only; Unconditional extrema
- Why: The article specifies the 5x5 VI-temperature triangle but not a numerical edge extractor; the public-input diagnostics provide deterministic selection without ET-score tuning.

## daily_temperature_curve (step construct; medium sensitivity)

- Choice: One-harmonic diurnal curve peaking at the daytime view, constrained by the nighttime view; use its analytic daily mean.
- Alternatives: Arithmetic midpoint; Piecewise sine and cosine curve
- Why: Implements the article's sine-cosine extension with the supplied UTC observation times and avoids adding meteorological inputs.

## shortwave_aggregation (step construct; low sensitivity)

- Choice: Arithmetic mean of 24 hourly W m-2 values for daily mean radiation; nearest daytime-view hour for instantaneous radiation.
- Alternatives: Treat hourly values as accumulated joules; Use daily maximum as instantaneous forcing
- Why: The supplied variable explicitly has W m-2 units and 24 hourly values.

## land_cover (step construct; medium sensitivity)

- Choice: Use the nearest native MCD12C1 code for physics: class 0 Priestley-Taylor water, 1-5 forest resistances, 15 low-EF snow/ice, and other land two-source with herbaceous/crop resistance; retain public tower IGBP only as output metadata and grouping.
- Alternatives: Use public tower label for pixel physics; Treat every code identically
- Why: Follows the article's MCD12C1 routing while preserving the requested public label exactly.

## atmospheric_emissivity_units (step construct; medium sensitivity)

- Choice: Apply Brutsaert coefficient with vapor pressure in hPa and temperature in K, clipped to 0.45-1.0.
- Alternatives: Use the appendix's kPa label literally; Assume surface and atmospheric emissivity equal
- Why: hPa gives the established physical magnitude for the published 1.24 coefficient; the article explicitly distinguishes atmospheric and surface emissivity.

