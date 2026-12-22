# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## vertical_tm_endpoint (step construct; medium sensitivity)

- Choice: Height-linear station endpoint; lapse-rate extrapolation below bottom with bottom RH held constant.
- Alternatives: Nearest-level truncation; Log-pressure interpolation
- Why: Preserves the article's station-to-top integral and ICAO temperature convention with supplied profile variables.

## horizontal_idw (step construct; low sensitivity)

- Choice: Inverse great-circle distance with exponent 1 across the four supplied nodes.
- Alternatives: Inverse-square distance; Bilinear latitude-longitude interpolation
- Why: Appendix C specifies IDW but no exponent; ordinary IDW is the least additional assumption.

## iwv_outlier_context (step construct; low sensitivity)

- Choice: Apply physical 0–100 kg m-2 range only after full ZTD QC; do not approximate the article's 15-day IWV IQR with a three-day window.
- Alternatives: Three-day IQR; Pad/fabricate missing profiles
- Why: Only three-day profile windows are supplied; a centred 15-day IWV statistic cannot be evaluated faithfully.

## time_interpolation (step construct; low sensitivity)

- Choice: Linear interpolation of hourly ERA5 ZHD and Tm at accepted observed ZTD epochs only.
- Alternatives: Nearest hour; Cubic interpolation
- Why: Explicitly prescribed by article Sect. 2.3 and does not alter ZTD observation support.

## iwv_unit_conversion (step construct; high sensitivity)

- Choice: Use numerical numerator 100000 with k2-prime and k3 per hPa and ZWD in mm.
- Alternatives: Apply 10^6 literally without implicit density/unit conversions
- Why: This is algebraically consistent with the standard Bevis conversion including liquid-water density and yields the article's stated Pi range of approximately 0.12–0.17 kg m-2 mm-1.

