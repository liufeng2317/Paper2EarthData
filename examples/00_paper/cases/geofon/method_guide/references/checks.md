# How we checked the result

Checks recorded with the original dataset: `validation-evidence__event_aggregation_reproducible`, `validation-evidence__exact_csv_headers`, `validation-evidence__fixed_event_identity_and_order`, `validation-evidence__raw_manifest_integrity`, `validation-evidence__station_measurement_constraints`, `validation-evidence__station_table_reproduces_event_counts`, `validation-evidence__supporting_figure_integrity`.

# Data quality report

## Outcome

All 13 fixed events are present in the required order and all meet the contract minimum of eight valid selected stations before trimming. The station table contains 138 valid selected measurements; every event-level count and aggregate is reproducible from it.

All 171 manifest entries matched both expected byte count and SHA-256 checksum. The 145 waveform response files yielded 149 scientifically valid trace candidates. After deterministic event/network/station selection, 138 measurements remained. Eleven otherwise-valid traces were excluded as lower-ranked duplicates. Of the unusable candidates, five had waveform sample rates inconsistent with their unique channel metadata and two did not exceed the exclusive SNR threshold of 3. No observation was fabricated, padded, or gap-filled.

## Validation

The independent validation stage passed checks for event identity/order, exact CSV headers, raw integrity, unique station keys and station constraints, event counts, aggregation reproducibility, and PNG integrity. Reaggregation from eight-decimal station values differs from released event statistics by at most 5.8e-9 magnitude units, below the declared 2e-8 serialization tolerance.

## Method boundary and limitations

This is explicitly a sensitivity-only reconstruction. It converts counts to velocity using the supplied scalar channel sensitivity but does not deconvolve frequency-dependent instrument response. The resulting values should therefore be interpreted within this task's supplied processing contract, not as a byte-for-byte reproduction of the published GEOFON catalog.

P arrivals use the first `P` result from ObsPy TauP's local ak135 model. Each continuous MiniSEED trace is processed independently, preserving actual samples; traces are never merged across gaps. Signal spectra use unnormalized continuous-Fourier-transform scaling, supplied ak135Q propagation lookup values, source-medium parameters by depth, and the article's radiated-energy and magnitude equations.

The supplied contract label `linear, inclusive bounds` is implemented as NumPy's linear quantile interpolation followed by inclusive comparisons at both bounds. The figure uses a longitude/latitude frame without coastlines so it requires no external geographic data.
