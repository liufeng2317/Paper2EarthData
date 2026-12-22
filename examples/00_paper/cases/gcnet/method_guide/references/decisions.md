# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## latest_egrip_only (step construct; high sensitivity)

- Choice: Read only the 2019 cumulative EGRIP snapshot.
- Alternatives: Concatenate cumulative versions
- Why: Avoids duplicated historical observations and follows the declared construction boundary.

## utc_no_shift (step construct; high sensitivity)

- Choice: Interpret NEAD timezone-0 and the selected TOA5 timestamps as UTC without shifting.
- Alternatives: Apply a local-time offset
- Why: Matches the supplied metadata and declared convention.

## fixed_hourly_support (step construct; high sensitivity)

- Choice: Generate every declared hourly key and left-map available source observations.
- Alternatives: Emit observation rows only; Interpolate absent hours
- Why: Preserves missing source hours without deleting or inventing measurements.

## gits_key_join (step construct; high sensitivity)

- Choice: Require exact ordered TIMESTAMP and RECORD identity before pairing GITS tables.
- Alternatives: Merge by row number; Append tables
- Why: Enforces the one-to-one logger record relationship.

## daily_support (step construct; medium sensitivity)

- Choice: Require ceil(0.75 times expected hours in each fixed-window day portion).
- Alternatives: Use a fixed 18-hour threshold on boundary days; Interpolate missing days
- Why: Correctly handles partial first and last UTC days.

