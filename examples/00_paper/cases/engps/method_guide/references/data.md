# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| engps_iwv_public_a.zip | ZIP archive |  | Public production archive containing manifest, full-year IGS14 ZTD and station-window ERA5 profiles. |
| article.md | Markdown |  | Task-supplied method article. |

### engps_iwv_public_a.zip

_None recorded._

### article.md

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| engps_iwv_product.csv | data | CSV | station; timestamp_utc; ztd_mm (mm); ztd_sigma_mm (mm); era5_zhd_mm (mm); era5_tm_k (K); iwv_kg_m2 (kg m-2); qc_flag | Sparse accepted five-minute GNSS IWV observations. |
| process_data.py | data | Python source |  | Framework-generated exact copy of the construction stage. |
| processing_report.md | data | Markdown |  | Methods, provenance, assumptions, uncertainty, and 288-key row-count audit. |
| representative_iwv.png | figure | PNG |  | Station-by-season median IWV summary built from final CSV. |
| validation_evidence.json | evidence | JSON |  | Independent structural and source traceability checks. |
