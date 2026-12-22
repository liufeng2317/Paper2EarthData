# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| ridge_alphas | [0.1, 1.0, 10.0, 100.0] | construct | agent | Ridge penalties compared by blocked validation |
| validation_blocks | 4 | construct | agent |  |
| validation_gap_months | 3 | construct | agent |  |
| slr_min_relative_improvement | 0.01 | construct | agent |  |
| weight_clip_min | 0.1 | construct | agent |  |
| weight_clip_max | 10.0 | construct | agent |  |
| uncertainty_month_shrinkage | 6.0 | construct | agent |  |
| uncertainty_disagreement_fraction | 0.25 | construct | agent |  |
| uncertainty_target_variance_fraction | 0.25 | construct | agent |  |
| compression_level | 4 | construct | agent |  |
| time_chunk | 1 | construct | agent |  |
| lat_chunk | 180 | construct | agent |  |
| lon_chunk | 360 | construct | agent |  |
| figure_dpi | 180 | figure | agent |  |
| trend_percentile | 98.0 | figure | agent |  |
| jump_inspection_sigma | 12.0 | validate | agent |  |
| minimum_temporal_std_mm | 1e-06 | validate | agent |  |
