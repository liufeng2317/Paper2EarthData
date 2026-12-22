# Changes

## 1.1 (quality-control revision; one revision, made by hand, no agent session)

Three plausibility checks for every station and profile, applied in `workflow/stages/construct.py`
(`plausibility_checks`) after each profile's own QC; existing parameters, mappings and checks are unchanged.

| Check | Parameter | Removes | QC reason |
|---|---|---|---|
| Pressure plausibility | `pressure_tolerance_hpa` = 100 | P with \|P - ISA(z)\| > 100 hPa, ISA(z) = 1013.25 (1 - 2.25577e-5 z)^5.25588 | `pressure_outside_isa_tolerance_100_hpa` |
| Relative humidity bound | `rh_max_percent` = 105 | RH1 > 105 % | `rh_above_105_percent` |
| Stuck anemometer | `sustained_hours` = 24 (existing) | VW2 and DW2 where VW2 = 0 over >= 24 exact-hour-contiguous source records | `wind_speed_zero_ge_24h` |

Station elevations (`station_elevation_m`): DYE2 2165 m and SWISS_CAMP 1138 m from the NEAD headers
(`# geometry = POINTZ (...)`) of `DYE2/transmission_v1.2.csv` and `SWISS_CAMP/transmission_v1.0.csv`; EGRIP 2653 m and
GITS 1887 m from Table 1 of the case article (the TOA5 inputs carry no location). A window whose station is not in
the table is an error.

The DYE2 2016 profile has no VW2 channel (unsupported), so the stuck-anemometer check cannot act there.
Changed files: `workflow/stages/construct.py`, `workflow/params.json`, `workflow/decisions.json`, `CHANGES.md` (new).
`manifest.json` and `product/` are those of 1.0 (not regenerated here).
