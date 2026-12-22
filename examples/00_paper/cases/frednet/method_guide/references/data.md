# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| station_manifest.csv | CSV |  | Expected station identifiers and PBO position filenames. |
| station_offsets.csv | CSV |  | Station-specific effective discontinuity dates. |
| positions | PBO .pos directory |  | Daily north, east and up displacement series with formal uncertainties. |
| input_format_contract.json | JSON |  | Authoritative PBO position grammar. |
| method_contract.json | JSON |  | Authoritative estimation and diagnostics contract. |
| public_manifest.json | JSON |  | Optional provenance, byte-size and SHA-256 manifest. |
| README.md | Markdown |  | Public snapshot context verified when it is listed by the optional public manifest. |
| execution_output_contract.json | JSON |  | Public output contract verified when it is listed by the optional public manifest. |

### station_manifest.csv

_None recorded._

### station_offsets.csv

_None recorded._

### positions

_None recorded._

### input_format_contract.json

_None recorded._

### method_contract.json

_None recorded._

### public_manifest.json

_None recorded._

### README.md

_None recorded._

### execution_output_contract.json

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| velocity_estimates.csv | data | CSV |  | Station-level three-component velocities and 1-sigma trend uncertainties. |
| method.json | data | JSON |  | Static method record and per-station audit diagnostics. |
| velocity_summary.png | figure | PNG |  | Three-component velocity comparison with 1-sigma uncertainty bars. |
| fit_diagnostics.png | figure | PNG |  | Fitted time series, exclusions and offset dates for a deterministic station subset. |
| validation_evidence.json | evidence | JSON |  | Machine-readable validation evidence records. |
