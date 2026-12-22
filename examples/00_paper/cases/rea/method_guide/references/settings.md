# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| first_year | 2001 | construct | human | First product year |
| last_year | 2020 | construct | human | Last product year |
| valid_doy_min | 1 | construct | agent | Minimum valid day of year |
| valid_doy_max | 366 | construct | agent | Maximum valid day of year |
| excluded_igbp_classes | [12, 14, 15, 16, 17] | construct | agent | Annual IGBP classes excluded following the article |
| agreement_tolerance_days | 10.0 | construct | agent | Robust-agreement and temporal-reliability floor |
| iterations | 8 | construct | agent | Maximum robust fusion iterations |
| convergence_days | 0.01 | construct | agent | Iteration stopping tolerance |
| phenology_nodata | -9999.0 | construct | agent | Float output nodata |
| qflag_nodata | 255 | construct | agent | Quality-flag nodata |
