# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| greenland_lake_method_geometries.zip | ZIP containing GeoParquet |  | Eight annual post-classification method-geometry tables for 2016-2023. |
| public_a_manifest.json | JSON |  | Public release manifest and member checksums. |
| public_a_profile.json | JSON |  | Public release row-count and recoverability profile. |
| article.md | Markdown |  | Read-only scientific method description supplied with the inputs. |

### greenland_lake_method_geometries.zip

_None recorded._

### public_a_manifest.json

_None recorded._

### public_a_profile.json

_None recorded._

### article.md

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| greenland_lake_annual_inventory.gpkg | data | GeoPackage | year; lake_id; region; margin; area_km2 (km2); geometry (m) | One polygonal direct-water union per observed lake and year. |
| greenland_lake_area_change.csv | data | CSV |  | OLS annual area-change rate for lakes with at least two supported years. |
| greenland_lake_surface_temperature.csv | data | CSV |  | Annual finite mean surface-temperature value per lake and year. |
| greenland_lake_inventory_overview.png | figure | PNG |  | Four-panel inventory, annual support, and trend-rate diagnostic figure. |
| construction_diagnostics.json | evidence | JSON |  | Input inspection, provenance, counts, missingness, exclusions, and output summaries. |
| construction_exclusions.csv | evidence | CSV |  | One row for every source geometry record excluded from direct-water construction. |
| geometry_repairs.csv | evidence | CSV |  | One row for every direct-water input geometry repaired before union. |
| validation_evidence.json | evidence | JSON |  | Independent evidence/v1 validation records. |
