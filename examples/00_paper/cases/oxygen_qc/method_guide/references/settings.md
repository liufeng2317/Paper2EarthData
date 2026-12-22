# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| instrument_type | argo | construct | literal | Collection-level instrument class declared by the bounded source. |
| argo_stuck_std_umol_kg | 1.0 | construct | literal | Paper section 3.4 Argo stuck-profile standard-deviation threshold. |
| argo_excessive_flag_fraction | 0.15 | construct | literal | Paper section 3.9 Argo excessive flagged-level threshold. |
| minimum_profile_levels | 7 | construct | literal | Minimum valid oxygen levels for stuck and multiple-extrema checks. |
| deep_supersaturation_limit_percent | 100.0 | construct | literal | All supersaturated observations below 200 m are flagged. |
| supersaturation_transition_depth_m | 200.0 | construct | literal | Deep boundary of the published depth-varying oversaturation curve. |
