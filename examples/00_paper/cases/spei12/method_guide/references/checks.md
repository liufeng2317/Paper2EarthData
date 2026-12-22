# How we checked the result

Checks recorded with the original dataset: `validation_evidence__calendar_month_standardization`, `validation_evidence__finite_values`, `validation_evidence__netcdf_structure`, `validation_evidence__representative_figure`, `validation_evidence__structural_missingness`.

# Data quality report

The delivered NetCDF passed structural, missingness, calendar-month standardization, finite-value, and PNG-decoding checks. Coordinates are copied exactly from the supplied input, including dtypes. The first 11 timestamps are missing by construction, and no value is emitted for an unusable 12-month input window. Failed distribution fits are never replaced by defaults.

Quality evidence is construction-oriented rather than independent validation. In particular, the range and fitted-distribution diagnostics show that the implementation behaved coherently; they do not compare the index with independent observations or establish impacts. The finite 42-year calibration period, source precipitation and PET uncertainties, and log-logistic/L-moment model choice all condition the values.

Machine-readable evidence records in `evidence/` give the metrics and thresholds from the reproducible validation stage.
