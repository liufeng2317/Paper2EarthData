# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| input_contract.json | JSON |  |  |
| target_grid.nc | NetCDF4 |  |  |
| regional_mode_features.csv.gz | gzip CSV |  |  |
| target_pc_training.csv.gz | gzip CSV |  |  |
| regional_eof_basis.csv.gz | gzip CSV |  |  |
| regional_static.csv.gz | gzip CSV |  |  |
| slr_doris_pc.csv.gz | gzip CSV |  |  |
| source_lineage.json | JSON |  |  |

### input_contract.json

_None recorded._

### target_grid.nc

_None recorded._

### regional_mode_features.csv.gz

_None recorded._

### target_pc_training.csv.gz

_None recorded._

### regional_eof_basis.csv.gz

_None recorded._

### regional_static.csv.gz

_None recorded._

### slr_doris_pc.csv.gz

_None recorded._

### source_lineage.json

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| twstore_monthly_1984_2020.nc | data | NetCDF4 | twsa (mm); twsa_variance (mm2) | Monthly reconstructed TWSA and variance on the supplied land grid |
| regional_pc_predictions.npz | auxiliary | NumPy NPZ |  | Regional-mode predictions and variances for covariance-aware aggregation |
| model_diagnostics.json | evidence | JSON |  | Input audit, aggregate validation diagnostics, and mode exceptions |
| twstore_overview.png | figure | PNG |  | Trend map and global deseasonalized TWSA with uncertainty |
| figure_diagnostics.json | evidence | JSON |  | Figure derivation record |
| validation_evidence.json | evidence | JSON |  | Scientific quality evidence records |
| validation_summary.json | evidence | JSON |  | Validation summary |
