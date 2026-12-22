# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| ndvi_min | 0.22 | construct | literal | Bare-soil NDVI endmember (article Appendix A). |
| ndvi_max | 0.83 | construct | literal | Full-vegetation NDVI endmember (article Appendix A). |
| priestley_taylor_alpha | 1.26 | construct | literal | Wet-surface Priestley-Taylor coefficient from the article. |
| psychrometric_constant_pa_k | 66.0 | construct | agent | Sea-level psychrometric constant in Pa K-1. |
| stefan_boltzmann | 5.670374419e-08 | construct | literal | Stefan-Boltzmann constant in W m-2 K-4. |
| latent_heat_j_kg | 2450000.0 | construct | agent | Latent heat used to convert W m-2 to mm d-1. |
| air_density_kg_m3 | 1.225 | construct | agent | Standard air density. |
| air_heat_capacity_j_kg_k | 1005.0 | construct | agent | Specific heat capacity of air. |
| soil_heat_fraction | 0.4 | construct | agent | Midpoint of the article's wet-to-dry exposed-soil range. |
| stomatal_rmin_crop | 33.0 | construct | literal | Article crop/herbaceous minimum canopy resistance in s m-1. |
| stomatal_rmin_forest | 50.0 | construct | literal | Article forest minimum canopy resistance in s m-1. |
| cuticle_resistance | 100000.0 | construct | literal | Article cuticle resistance in s m-1. |
| stomatal_tmin_k | 275.85 | construct | literal | Article minimum stomatal activity temperature. |
| stomatal_topt_k | 304.25 | construct | literal | Article optimum stomatal activity temperature. |
| stomatal_tmax_k | 318.45 | construct | literal | Article maximum stomatal activity temperature. |
| par_absorption | 152.0 | construct | literal | Article low-light photon absorption parameter. |
| par_per_shortwave | 2.05 | construct | literal | Article shortwave-to-PAR conversion. |
| pressure_pa | 101300.0 | construct | literal | Article standard pressure for total soil resistance. |
| von_karman | 0.4 | construct | literal | Article von Karman constant. |
| soil_roughness_m | 0.005 | construct | literal | Article bare-soil roughness length. |
| grass_roughness_m | 0.01 | construct | literal | Article grass/canopy roughness length used in wind-profile transfer. |
| dewpoint_arid_offset_k | 2.0 | construct | literal | Article arid/semiarid dewpoint offset below minimum temperature. |
| edge_neighbour_count | 25 | construct | literal | Article 5x5 equivalent nearest-pixel neighborhood size. |
| edge_min_fveg_span | 0.15 | construct | agent | Minimum vegetation-fraction support before weak-triangle fallback. |
| ef_max | 1.3 | construct | agent | Upper physical diagnostic bound allowing mild advection above equilibrium. |
| et_max_mm_d | 15.0 | construct | human | Task-required ET output ceiling. |
