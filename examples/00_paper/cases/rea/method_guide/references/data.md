# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| public_a | directory of GeoTIFF and JSON files |  | Bounded production inputs listed by a_manifest_v03_r4.json: four phenology sources and annual MCD12Q1 land cover. |
| article.md | Markdown |  | Published article supplied as the scientific method context. |

### public_a

_None recorded._

### article.md

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| rea_sos_2001_2020.tif | data | GeoTIFF | SOS (day_of_year) |  |
| rea_eos_2001_2020.tif | data | GeoTIFF | EOS (day_of_year) |  |
| rea_sos_uncertainty_2001_2020.tif | data | GeoTIFF | SOS uncertainty (days) |  |
| rea_eos_uncertainty_2001_2020.tif | data | GeoTIFF | EOS uncertainty (days) |  |
| rea_qflag_2001_2020.tif | data | GeoTIFF | contributing source count (source_count) |  |
| representative_phenology.png | figure | PNG |  | Spatial overview for 2010. |
| rea_fusion_diagnostics.png | figure | PNG |  | Source comparison and annual support diagnostics. |
| source_use_audit.json | evidence | JSON |  | Construction method, inspected schemas, source-use counts, and transition audit. |
| validation_evidence.json | evidence | JSON evidence/v1 list |  | Independent structural and scientific checks. |
