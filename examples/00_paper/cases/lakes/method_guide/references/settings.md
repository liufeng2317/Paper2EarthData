# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| direct_water_methods | ["SAR", "VIS"] | construct | human | Methods treated as annual observed water extent. |
| expected_crs | EPSG:3413 | construct | human | Projected CRS used for geometry and planar area. |
| change_threshold_km2_per_year | 0.05 | construct | human | Inclusive stable-class half-width for OLS area slope. |
| figure_dpi | 180 | construct | agent | Raster resolution of the diagnostic overview. |
