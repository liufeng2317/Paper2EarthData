# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| visea_public_inputs.nc | NetCDF4 |  | Pre-target MODIS context and target-day ERA5-Land shortwave forcing for independent site patches. |
| site_metadata.csv | CSV |  | Ordered site identifiers, coordinates, and public IGBP labels. |

### visea_public_inputs.nc

_None recorded._

### site_metadata.csv

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| visea_et.nc | data | NetCDF4 | et (mm d-1); time; site_id; igbp; latitude (degrees_north); longitude (degrees_east) | One reconstructed daily two-source ET estimate for each ordered site. |
| representative_et.png | figure | PNG |  | Global site map and public-IGBP distribution review figure. |
| construction_diagnostics.json | auxiliary | JSON |  | Source coverage, fallbacks, selections, and energy diagnostics used by validation. |
| validation_evidence.json | evidence | JSON |  | Evidence/v1 validation records for completed artifacts. |
