# How we checked the result

Checks recorded with the original dataset: `validation_evidence__all_manifest_stations`, `validation_evidence__exact_column_schema`, `validation_evidence__finite_physical_values`, `validation_evidence__retained_qc_flags`, `validation_evidence__sorted_keys`, `validation_evidence__timestamp_format`, `validation_evidence__unique_station_timestamp`, `validation_evidence__ztd_row_traceability`.

# Data quality report

The release passed checks for exact schema, canonical UTC timestamps, sorted and unique `(station, timestamp_utc)` keys, all-pass retained flags, finite physical values, all 72 manifest stations, and exact traceability of retained ZTD and formal-error values to source records. Evidence JSON files are in `evidence/`.

Quality control removes only declared ZTD/formal-error outliers and physically invalid IWV. Missing observations are preserved as gaps. ERA5 hourly fields are interpolated to observations; ZTD itself is never interpolated, resampled, or smoothed. Per-key input, matched, and final counts and any rejection causes are reported in `data/processing_report.md`.
