# How we checked the result

Checks recorded with the original dataset: `validation_evidence__column_contract`, `validation_evidence__csv_reopen_roundtrip`, `validation_evidence__declared_source_channels_and_formulas`, `validation_evidence__direction_domain`, `validation_evidence__dye2_2016_wind_unsupported`, `validation_evidence__finite_temporal_variation`, `validation_evidence__fixed_window_support_and_order`, `validation_evidence__gits_exact_key_alignment`, `validation_evidence__overview_daily_statistics`, `validation_evidence__qc_missingness_audit`, `validation_evidence__source_inventory`, `validation_evidence__total_row_count`, `validation_evidence__unique_keys`.

# Data quality report

## Conclusion

The released CSV passed all 13 workflow validation checks. It has the required seven columns, 55,657 rows, 55,657 unique `(station_id, timestamp)` keys, exact fixed-window ordering and hourly continuity, and no finite `DW2` value outside `[0,360)`. The two GITS source tables passed exact ordered `(TIMESTAMP, RECORD)` alignment across all 25,192 source records before pairing. An independent source comparison found zero mismatches across every released finite value and its declared channel/formula. Reopening the CSV preserved all serialized rows, and an independent recomputation matched all 4,646 plotted daily support/value cells within `1e-12`.

The source archive contained the expected ten members. Only the latest cumulative EGRIP snapshot was transformed. The two transmission files were interpreted in their displayed units and at timezone 0; no `add_value`, `scale_factor`, or additional time shift was applied.

## Final missingness

| Window | Rows | TA2 | P | RH1 | VW2 | DW2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| EGRIP | 43,919 | 0 | 1,267 | 0 | 60 | 60 |
| Swiss Camp | 1,695 | 73 | 80 | 200 | 56 | 55 |
| DYE2 2016 | 4,091 | 7 | 7 | 7 | 4,091 | 7 |
| DYE2 2022 | 2,718 | 207 | 463 | 107 | 100 | 102 |
| GITS 2018 | 3,234 | 1 | 0 | 0 | 0 | 0 |

These totals include absent source hours, source sentinels/non-finite values, unsupported channels, and declared QC masks. Fixed hourly keys were never deleted.

## Applied QC reason counts

Counts below are decisions attributed to a declared rule. Reasons can overlap; in particular, 1,184 EGRIP pressure plateau hours are within the 1,267 hours also rejected below 600 hPa, so reason counts should not be summed to infer final missingness.

| Window | Variable | Reason | Count |
| --- | --- | --- | ---: |
| EGRIP | P | corrected pressure below 600 hPa | 1,267 |
| EGRIP | P | exact source-pressure plateau at least 24 consecutive hours | 1,184 |
| EGRIP | VW2 | three-channel wind stagnation at least 24 consecutive hours | 60 |
| EGRIP | DW2 | three-channel wind stagnation at least 24 consecutive hours | 60 |
| Swiss Camp | TA2 | mapped primary carried packet marker | 2 |
| Swiss Camp | RH1 | mapped primary carried packet marker | 2 |
| Swiss Camp | VW2 | mapped primary carried packet marker | 2 |
| Swiss Camp | DW2 | mapped primary carried packet marker | 1 |
| Swiss Camp | RH1 | both source RH channels saturated at 100% for at least 24 hours | 143 |
| DYE2 2016 | VW2 | no defensible unified channel | 4,091 |
| DYE2 2022 | TA2 | mapped primary carried packet marker | 2 |
| DYE2 2022 | TA2 | packet-associated temperature outside −50 to 10 °C | 2 |
| DYE2 2022 | RH1 | mapped primary carried packet marker | 4 |
| DYE2 2022 | VW2 | mapped primary carried packet marker | 2 |
| DYE2 2022 | DW2 | mapped primary carried packet marker | 5 |

Mapped pressure did not carry the marker on an identified corrupted packet in either transmission window. Auxiliary transmission fields were used only to establish whether at least two distinct numeric fields carried the marker, never to reject a plausible primary value on their own.

## Diagnostic ranges

Finite values show non-constant temporal variation in every supported variable and station window. Examples of released extrema are EGRIP `TA2` −65.53 to 0.534 °C, Swiss Camp `P` 688.3 to 896.7 hPa, DYE2 2016 `DW2` 5.81 to 348.0°, DYE2 2022 `VW2` 0.0 to 27.19 m s⁻¹, and GITS 2018 calibrated `TA2` −31.9957582 to 2.06637188 °C. These plausibility diagnostics did not create additional masks. A finite DYE2 2022 `TA2` value of 23.4 °C remains because the row did not meet the required two-field corrupted-packet criterion; the packet-associated temperature range was not used as a general filter.

## Figure support

For each UTC calendar day, expected hours are the hours falling inside that window's fixed support. Daily statistics require `ceil(0.75 × expected hours)` finite observations. Temperature uses an arithmetic mean; direction uses a circular mean. Unsupported days remain missing, and direction is plotted as unconnected points. The figure was generated only after reopening the completed CSV.

## Provenance records

Detailed per-window/per-variable reason counts, source absence/sentinel counts, and every daily support/value cell are in the construction-stage `qc_counts.json`; inspected fields, source coverage, and GITS alignment are in `source_diagnostics.json`. The workflow preserves these under the runner's `_stages/construct/` directory on every run. Machine-readable pass/fail conclusions are delivered in `quality/evidence/`.
