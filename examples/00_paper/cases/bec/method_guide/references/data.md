# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| calibration_matchups.parquet | parquet |  | Ship thermosalinograph matchups used for calibration and cruise-group validation. |
| prediction_support.parquet | parquet |  | Ordered query support to which the fitted correction is applied. |

### calibration_matchups.parquet

_None recorded._

### prediction_support.parquet

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| bec_southern_ocean_sss_corrected.parquet | data | parquet |  | Corrected practical sea-surface salinity at every supplied query. |
| construction_diagnostics.json | auxiliary | json |  | Construction method and prediction summary. |
| validation_evidence.json | evidence | json |  | Machine-readable acceptance checks. |
| validation_report.json | evidence | json |  | Group-validation metrics and fold details. |
