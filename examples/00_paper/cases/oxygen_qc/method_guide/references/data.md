# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| paired_profiles.csv | CSV | profile_id; level_index; latitude (degrees_north); longitude (degrees_east); depth_m (m); temperature_c (degree_C); salinity_psu (PSU); oxygen_umol_kg (umol kg-1) | Observed paired core/BGC-Argo profile levels in original order. |
| article.md | Markdown |  | Local article transcription used as the scientific method reference. |
| public_support/global_oxygen_limits_vs_depth_1m.dat | whitespace table |  | Depth, lower oxygen limit, upper oxygen limit; 6500 rows at 1 m spacing. |
| public_support/global_oxygen_limits_vs_temperature_on_1_degree.dat | whitespace table |  | Temperature, lower oxygen limit, upper oxygen limit; -2 to 32 C at 1 C spacing. |
| public_support/oversaturation_limit_vs_depth_1m.dat | whitespace table |  | Five-column saturation support; depth and column-5 threshold percent are used. |
| public_support/spike_threshold_vs_depth_1m.dat | whitespace table |  | Depth, spike threshold, unused zero column; 0 to 6000 m at 1 m spacing. |

### paired_profiles.csv

| Variable | Units | Description |
| --- | --- | --- |
| profile_id |  |  |
| level_index |  |  |
| latitude | degrees_north |  |
| longitude | degrees_east |  |
| depth_m | m |  |
| temperature_c | degree_C |  |
| salinity_psu | PSU |  |
| oxygen_umol_kg | umol kg-1 |  |

### article.md

_None recorded._

### public_support/global_oxygen_limits_vs_depth_1m.dat

_None recorded._

### public_support/global_oxygen_limits_vs_temperature_on_1_degree.dat

_None recorded._

### public_support/oversaturation_limit_vs_depth_1m.dat

_None recorded._

### public_support/spike_threshold_vs_depth_1m.dat

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| qc_flags.csv | data | CSV |  | One binary flag row per source observation, in source order. |
| qc_summary.csv | data | CSV |  | Profile counts and unusable fractions in first-appearance order. |
| method_metadata.json | data | JSON |  | Input inventory, support-table structures, check resolutions, disabled dependencies, and interpretation boundary. |
| oxygen_qc_overview.png | figure | PNG |  | Flag counts and profile unusable fractions, with disabled checks distinguished. |
| validation_evidence.json | evidence | JSON |  | Independent contract and scientific invariant checks. |
