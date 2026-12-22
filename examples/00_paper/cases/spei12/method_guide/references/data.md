# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| monthly_precipitation_pet.nc | NetCDF4 | precipitation (mm month-1); pet (mm month-1); valid_input (1) | Monthly precipitation, PET, and usability mask on the supplied grid. |

### monthly_precipitation_pet.nc

| Variable | Units | Description |
| --- | --- | --- |
| precipitation | mm month-1 |  |
| pet | mm month-1 |  |
| valid_input | 1 |  |

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| spei12.nc | data | NetCDF4 | spei12 (1) | Monthly 12-month Standardized Precipitation Evapotranspiration Index. |
| representative_spei12.png | figure | PNG |  | December 2015 map and full-period finite-cell monthly mean series. |
| validation_evidence.json | evidence | JSON |  | Machine-readable product checks. |
