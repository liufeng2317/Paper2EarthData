# How we checked the result

Checks recorded with the original dataset: `validation_evidence__configuration_selection`, `validation_evidence__energy_and_ef_bounds`, `validation_evidence__finite_physical_range`, `validation_evidence__igbp_group_plausibility`, `validation_evidence__netcdf_contract`, `validation_evidence__representative_figure`, `validation_evidence__site_order_and_metadata`, `validation_evidence__site_variation`, `validation_evidence__source_coverage_and_fallbacks`, `validation_evidence__source_lineage`, `validation_evidence__target_date`.

# Data quality report

## Conclusion

The completed NetCDF satisfies the requested structure and metadata, preserves all 68 sites in exact source order, and contains 68 finite ET estimates within 0–15 mm d⁻¹. The reconstructed values range from 0.000 to 6.899 mm d⁻¹, with mean 2.568 and population standard deviation 2.017 mm d⁻¹. There is no 15 mm d⁻¹ ceiling saturation. Cross-site and public-IGBP group variation are non-degenerate. These are construction diagnostics, not independent flux validation.

## Source coverage and state fallback

Only the supplied NetCDF and site CSV are production data. The input NetCDF declares MODIS Collection 6.1 context through 2014-09-14 and 24 ERA5-Land target-day shortwave values. Finite raw coverage was:

| Variable | Finite / total | Coverage |
|---|---:|---:|
| Day LST and day view time | 195155 / 306000 | 63.78% |
| Night LST and night view time | 202313 / 306000 | 66.12% |
| Each thermal emissivity band | 246635 / 306000 | 80.60% |
| Each reflectance band | 293486 / 306000 | 95.91% |
| Each albedo stream | 304526 / 306000 | 99.52% |
| 16-day NDVI | 20279 / 20400 | 99.41% |
| Hourly shortwave | 1632 / 1632 | 100.00% |

After last-valid temporal carry-forward, same-site spatial medians filled 37 day-LST/day-time pixels, 20 night-LST/night-time pixels, 20 pixels in each emissivity band, and one pixel in each albedo stream. Reflectance NDVI was complete after carry-forward, so no 16-day NDVI substitution was needed in this case. No fixed physical default was used. State and fallback never cross a site boundary.

## Method and constants

Vegetation fraction follows Appendix A with NDVI endmembers 0.22 and 0.83. The article constants used directly include Priestley–Taylor α=1.26; canopy minimum resistance 33 s m⁻¹ for crop/herbaceous cover and 50 s m⁻¹ for forests; cuticle resistance 100000 s m⁻¹; stomatal temperatures 275.85, 304.25, and 318.45 K; PAR conversion 2.05 and low-light parameter 152; pressure 101300 Pa; von Kármán constant 0.4; and roughness lengths 0.005 m (soil) and 0.01 m (grass/canopy wind transfer).

Declared established-physics choices are psychrometric constant 66 Pa K⁻¹, air density 1.225 kg m⁻³, air heat capacity 1005 J kg⁻¹ K⁻¹, Stefan–Boltzmann constant 5.670374419×10⁻⁸ W m⁻² K⁻⁴, and latent heat 2.45 MJ kg⁻¹. Exposed-soil heat storage uses 0.40, the midpoint of the article’s stated 0.3–0.5 range. Arid MCD12C1 classes use the article’s 2 K dewpoint offset. Atmospheric emissivity applies the published Brutsaert coefficient with vapor pressure in hPa, the established unit convention for that coefficient, and bounds it to 0.45–1.0. Evaporation fraction is bounded to 0–1.30 to allow mild advective enhancement; final ET is bounded to the required 0–15 mm d⁻¹.

All numerical guards and fallback constants are explicit here. Reflectance NDVI requires an absolute red-plus-NIR denominator above 10⁻⁶; otherwise the latest 16-day NDVI is used. If an entire site state is absent after temporal carry-forward, fixed last-resort defaults are NDVI 0.22, daytime LST 290 K, nighttime LST 282 K, daytime/nighttime view times 13.5/1.5 UTC, emissivity 0.97, and albedo 0.18. None was invoked in the supplied full run. A temperature edge needs at least six valid land pixels among the nearest 25; otherwise that site alone expands to its 10×10 patch. Endpoint candidates use the lower/upper vegetation-fraction quartiles and their 80th/20th temperature percentiles. Candidate endpoints must lie within 5 K below and 5 K (cold) or 8 K (warm) above the observed range; a positive thermal contrast and vegetation-fraction span of at least 0.15 receive preference. Weak support uses the 15th/85th temperature percentiles and enforces at least 0.5 K warm–cold separation.

The harmonic fit limits its phase denominator to at least 0.25, amplitude to −20–30 K, and mean to within 3 K of its two anchors. Air temperature is guarded to 220–325 K; soil/surface maxima to 330–345 K as used in the corresponding instantaneous or daily term. A target with vegetation fraction below 0.02 uses observed surface temperature directly for soil; otherwise two-source temperature unmixing is used. Surface emissivity is bounded to 0.85–1.0, albedo to 0.03–0.70, clearness index to 0–1, extraterrestrial radiation to at least 1 W m⁻², and instantaneous shortwave to at least 1 W m⁻². Saturation-VPD calculations use a 10 Pa floor. Instantaneous component energy and resistance denominators use a 5 W m⁻² floor; reported daily component energy is bounded below by zero. Soil aerodynamic resistance is 5–500 s m⁻¹, soil surface resistance at least 1 s m⁻¹, and canopy aerodynamic resistance 10–1000 s m⁻¹. Stomatal temperature response has a 0.02 numerical floor outside its active interval. The snow/ice route limits EF to 0.15 because the described VISEA formulation does not resolve sublimation. These guards prevent singular equations and nonphysical extrapolation; they do not borrow information between sites.

## Configuration selection

Before calculation, the compared temperature-edge set was defined as (1) a low/high vegetation endpoint envelope and (2) an OLS edge. Each was scored only on public-input support: negative thermal slope, vegetation-fraction span, and endpoint consistency with observed neighborhood temperatures. A within-neighborhood 15th/85th temperature quantile rule was predefined for weak triangles with vegetation-fraction span below 0.15 or nonpositive thermal contrast. Endpoint envelopes were selected at 39 sites and the weak-triangle quantile fallback at 29; OLS was evaluated but selected at none. No ET observations or external scores were used.

The daily temperature choice is a one-harmonic curve peaking at the carried daytime view and constrained by the nighttime view. Daily shortwave is the mean of 24 supplied hourly W m⁻² values; instantaneous energy uses the hour nearest the daytime MODIS view. Native MCD12C1 code 0 routes to Priestley–Taylor water evaporation, codes 1–5 use forest aerodynamic/stomatal behavior, code 15 has a conservative frozen-surface EF ceiling, and remaining land codes use the two-source crop/herbaceous or exposed-soil route as appropriate.

## Artifact validation

The completed product was reopened independently by the validation stage. Its decoded date is 2014-09-15; format is NetCDF4; required global attributes and units are present; CSV metadata match exactly; and source lineage names only the two production inputs plus the method article. Recorded daily available energy is nonnegative (12.26–272.98 W m⁻²) and daily evaporation fraction is 0.000–1.127. The PNG decodes successfully at 1950×1125 pixels. All eleven evidence records passed and are retained under `evidence/`.

## Interpretation boundary

Physical range, energy closure, and spatial variation show internal construction plausibility only. They are not tower-flux accuracy claims. The sites must not be interpolated as a global field, and performance must not be generalized beyond the target date.
