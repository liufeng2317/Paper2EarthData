# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| ztd_min_mm | 1000.0 | construct | literal | Article Sect. 2.2 lower ZTD range. |
| ztd_max_mm | 3000.0 | construct | literal | Article Sect. 2.2 upper ZTD range. |
| sigma_max_mm | 6.0 | construct | literal | Article formal-error ceiling. |
| sigma_median_multiplier | 2.0 | construct | literal | Station-specific formal-error multiplier. |
| iqr_multiplier | 3.0 | construct | literal | Article robust outlier multiplier. |
| ztd_window_days | 15 | construct | literal | Article centred ZTD screening window. |
| max_qc_iterations | 12 | construct | agent | Deterministic convergence safeguard. |
| iwv_min_kg_m2 | 0.0 | construct | literal | Article physical IWV lower bound. |
| iwv_max_kg_m2 | 100.0 | construct | literal | Article physical IWV upper bound. |
| gravity_m_s2 | 9.80665 | construct | literal | Standard gravity and geopotential conversion. |
| lapse_rate_k_m | 0.0065 | construct | literal | ICAO lapse rate in article Appendix C. |
| dry_air_gas_constant | 287.033 | construct | literal | Appendix C dry-air gas constant. |
| water_vapour_gas_constant | 461.522 | construct | literal | Article Eq. 2 water-vapour gas constant. |
| k2_prime_k_hpa_inv | 22.1 | construct | literal | Article refractivity constant. |
| k3_k2_hpa_inv | 373900.0 | construct | literal | Article refractivity constant. |
| iwv_conversion_numerator | 100000.0 | construct | agent | Unit-consistent numerator for per-hPa refractivity constants and millimetre ZWD, including liquid-water density. |
| zhd_coefficient | 2.2768 | construct | literal | Article Eq. 5 coefficient. |
| zhd_latitude_coefficient | 0.00266 | construct | literal | Article Eq. 5 latitude term. |
| zhd_height_coefficient | 2.8e-07 | construct | literal | Article Eq. 5 height term. |
| horizontal_idw_power | 1.0 | construct | agent | Inverse-distance interpolation exponent; article specifies IDW but not exponent. |
