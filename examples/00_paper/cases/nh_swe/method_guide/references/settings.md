# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| input_file | kuhtai_daily_input.csv.gz | construct | literal | Relative path, within the runner input directory, of the gzip CSV to process. |
| site_label | Kühtai | construct | literal | Station or site label used in human-readable figure and construction metadata. The selected input file supplies the station records. |
| date_windows | [{"start_date": "1992-09-01", "end_date": "2000-08-31"}, {"start_date": "2002-09-01", "end_date": "2014-08-31"}] | construct | literal | Inclusive output date windows. Each item has ISO start_date and end_date; records keep source order and state resets between windows. Use an empty array for every date in the selected file. |
| fresh_density_candidates_kg_m3 | [60, 80, 100, 120, 140, 160, 180] | construct | agent | Predeclared fresh-snow density candidate grid (kg m^-3). |
| maximum_density_candidates_kg_m3 | [300, 350, 400, 450, 500, 550, 600] | construct | agent | Predeclared maximum bulk-density candidate grid (kg m^-3). |
| date_gap_days | 1 | construct | literal | Expected interval for continuous daily state. |
| zero_depth_tolerance_m | 0.0 | construct | literal | Exact supplied zero-depth threshold (m). |
| output_decimals | 3 | construct | agent | Decimal places for output SWE in mm. |
| figure_dpi | 150 | construct | agent | Representative PNG resolution. |
