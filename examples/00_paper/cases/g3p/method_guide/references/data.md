# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| G3P/G3P_v1.12/TWS/tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc | NetCDF |  |  |
| G3P/G3P_v1.12/SWS/sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |  |
| G3P/G3P_v1.12/SWE/swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |  |
| G3P/G3P_v1.12/RZSM/rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |  |
| G3P/G3P_v1.12/Glacier/glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |  |
| G3P/land_ocean_mask/land_ocean_mask_fraction_05deg_based_on_esa_150m_land_ocean_mask_without_greenland_antarctic_region.nc | NetCDF |  |  |
| G3P/G3P_v1.12/GWSA/gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc | NetCDF |  |  |
| G3P/in_suit_data/BR_GGMN | GGMN ODS directory |  |  |
| G3P/in_suit_data/FRA_GGMN | GGMN ODS directory |  |  |
| G3P/in_suit_data/US_GGMN | GGMN ODS directory |  |  |

### G3P/G3P_v1.12/TWS/tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc

_None recorded._

### G3P/G3P_v1.12/SWS/sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc

_None recorded._

### G3P/G3P_v1.12/SWE/swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc

_None recorded._

### G3P/G3P_v1.12/RZSM/rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc

_None recorded._

### G3P/G3P_v1.12/Glacier/glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc

_None recorded._

### G3P/land_ocean_mask/land_ocean_mask_fraction_05deg_based_on_esa_150m_land_ocean_mask_without_greenland_antarctic_region.nc

_None recorded._

### G3P/G3P_v1.12/GWSA/gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc

_None recorded._

### G3P/in_suit_data/BR_GGMN

_None recorded._

### G3P/in_suit_data/FRA_GGMN

_None recorded._

### G3P/in_suit_data/US_GGMN

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc | data | NetCDF4/CF-1.8 | gwsa (mm); uncertainty (mm); land_fraction (1) | Monthly residual GWSA and propagated uncertainty |
| component_inventory.csv | data | CSV |  | Inspected component metadata and harmonization inventory |
| validation_against_official_g3p.csv | data | CSV |  | Global, monthly, and regional comparison statistics |
| in_situ_validation_summary.csv | data | CSV |  | Bounded independent groundwater-level sanity checks |
| official_spatial_difference_maps.png | figure | PNG |  |  |
| global_mean_timeseries.png | figure | PNG |  |  |
| selected_regional_timeseries.png | figure | PNG |  |  |
| in_situ_sanity_check_timeseries.png | figure | PNG |  |  |
| validation_evidence.json | evidence | JSON evidence/v1 list |  |  |
