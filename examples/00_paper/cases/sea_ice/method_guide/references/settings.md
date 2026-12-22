# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| initialization_time | 2020-09-15T12:00:00Z | construct | human | Decoded SIC initialization reference time |
| target_time | 2020-10-01T12:00:00Z | construct | human | Decoded target reference time |
| survivor_age_years | 1.0 | construct | agent | Lower-bound representative age assigned to survivor class |
| year_days | 365.2425 | construct | agent | Days per year for transition-duration age |
| figure_dpi | 160 | figure | agent | Representative figure resolution |
| fraction_tolerance | 1e-06 | validate | agent | Maximum final fraction closure error |
| coordinate_tolerance_m | 0.0 | validate | human | Maximum allowed difference from supplied mesh coordinates |
