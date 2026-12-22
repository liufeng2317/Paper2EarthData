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

## 1.2 (Level-0 network extension; made by hand, no agent session)

Two more checks for every station and profile, applied in `workflow/stages/construct.py` (`plausibility_checks_v12`)
after the v1.1 checks; existing parameters, mappings and checks are unchanged.

| Check | Parameter | Removes | QC reason |
| --- | --- | --- | --- |
| Relative humidity lower bound | `rh_min_percent` = 0 | RH1 < 0 % | `rh_below_0_percent` |
| Temperature spike | `ta_median_window_hours` = 9, `ta_median_tolerance_c` = 9.5 | TA2 more than 9.5 C from the median of the valid TA2 values in the centred 9 h window (at least three values) | `ta_spike_vs_window_median` |

Window and tolerance were chosen against the PROMICE/GC-Net v39 Level-3 values of the new hours and the author's product in
the original windows (see the decision `plausibility_checks_v1_2`); neither is an independent check of these two parameters.
In the original windows 1.2 removes one value, DYE2 TA2 23.4 C on 2022-07-01 (missing in the author's product).
Changed files (relative to 1.1): `workflow/stages/construct.py`, `workflow/params.json`, `workflow/decisions.json`, `CHANGES.md`.
