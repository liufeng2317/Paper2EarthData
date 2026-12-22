# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| kuhtai_daily_input.csv.gz | gzip-compressed CSV | date; snow_year_start; snow_depth_m (m); f_snd; calibration_swe_mm (mm); calibration_f_swe | Default daily Kühtai snow depth and public calibration SWE. The input_file parameter may select another relative gzip CSV of the same schema; this default declaration is optional so such a file can be used by itself. |

### kuhtai_daily_input.csv.gz

| Variable | Units | Description |
| --- | --- | --- |
| date |  | Supplied civil date, preserved without timezone reinterpretation. |
| snow_year_start |  | Year in which the 1 September snow year begins. |
| snow_depth_m | m |  |
| f_snd |  | Source snow-depth quality flag. |
| calibration_swe_mm | mm | Sparse public calibration observation; blank is missing. |
| calibration_f_swe |  | Source calibration SWE flag. |

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| nh_swe_kuhtai.csv.gz | data | gzip-compressed UTF-8 CSV | date; swe_mm (mm) | Daily reconstructed SWE. |
| representative_swe.png | figure | PNG |  | Complete reconstruction with public calibration observations and date gap. |
| construction_record.json | evidence | JSON |  | Complete construction, calibration, configuration, and physical-check record. |
| validation_evidence.json | evidence | JSON |  | Independent workflow validation evidence records. |
