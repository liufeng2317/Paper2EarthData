# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| gcnet_l0_inputs.zip | ZIP archive of CSV/TOA5 text |  | Bounded ten-member GC-Net Level-0 source archive. |

### gcnet_l0_inputs.zip

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| gcnet_multistation_hourly.csv | data | CSV | station_id; timestamp (UTC); TA2 (degrees C); P (hPa); RH1 (%); VW2 (m s-1); DW2 (degrees) | UTC-hourly harmonized and quality-controlled five-window product. |
| gcnet_multistation_overview.png | figure | PNG |  | Five-row daily TA2 and circular-DW2 diagnostic overview. |
| qc_counts.json | auxiliary | JSON |  | QC reason counts, final missingness, and daily figure support/value audit. |
| source_diagnostics.json | auxiliary | JSON |  | Inspected inventory, fields, temporal coverage, duplicate diagnostics, and GITS alignment. |
| validation_evidence.json | evidence | JSON evidence/v1 list |  | Independent validation evidence records. |
