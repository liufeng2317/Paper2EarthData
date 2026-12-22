# Evaluator review: GC-Net multistation hourly product

(Reviewed version.)

## Outcome and scope

The evaluator grades `gcnet_multistation_hourly.csv`. The evaluator contract says requested figures and reports are not supplied in the product folder, so the PNG is not graded. The CSV contains the five scientific measures available in both kind A and kind B references: upper air temperature, pressure, primary relative humidity, upper wind speed, and upper wind-from direction.

There is no evidence ceiling below S5. The independent kind B table covers every main measure and provides 83 station-months in total. After requiring at least 24 shared hourly observations in a station-month, the usable independent counts for the published product are 59 (TA2), 44 (P), 54 (RH1), 47 (VW2), and 58 (DW2). Each exceeds the scale's required 30 independent units. The evidence can therefore decide S4 and S5. It cannot establish performance outside these four stations, and the product must not be read as a Greenland-wide validation.

Station-month is the independent unit throughout S3–S5. Hours within a month are used to calculate a block statistic (MAE or RMSE), but never counted as independent pairs. A month needs 24 shared hours. This minimum prevents an hourly statistic based on a handful of values; it does not pretend that those hours are independent.

## Criteria and thresholds

All levels are cumulative. A failed judged check stops progression. A non-judged check is emitted for information but cannot stop progression.

### S0: usable input

- `S0_USABLE`: the named CSV must exist, be readable, have exactly the seven requested columns in order, contain parseable UTC timestamps and numeric-or-missing data, and contain no infinity. Source: request. A 100 MB input cap is an evaluator safety limit, over 30 times the reference CSV size. Missing, empty, malformed, nonnumeric, invalid-timestamp, infinite, or oversized products receive S0 rather than crashing the evaluator.

### S1: requested form and complete support

- `S1_FIXED_SUPPORT`: fraction of exact ordered hourly keys must be 1. The evaluator constructs the five inclusive hourly ranges from the request. This simultaneously checks the 55,657 rows, UTC interpretation, window order, station identifiers, starts, ends, and hourly continuity. Source: request.
- `S1_UNIQUE_KEYS`: duplicate `(station_id, timestamp)` count must be 0. Source: request.
- `S1_VARIABLE_PRESENCE`: each of the five requested variables must contain at least one value; threshold 1 (all five). Source: request. The request leaves every QC rule to the builder and requires QC rejections to be represented as missing values, so a whole station-window channel may legitimately be empty. The authors' own product empties DYE2 VW2 (both windows) and DYE2 2022 P and RH1; a rebuild that applies the article's low-wind direction rule (Section 4.1) when the DYE2 upper wind speed has been rejected cannot screen those directions and masks DYE2 DW2 too. This check therefore does not require the authors' window-level availability; how much of the authors' support a product retains is judged at S3 (`S3_COVERAGE_*`).

### S2: consistency and plausibility

- `S2_RANGE_TA2`: no finite value outside -90 to 30 °C.
- `S2_RANGE_P`: no finite value outside 500 to 1100 hPa.
- `S2_RANGE_RH1`: no finite value outside 0 to 120%.
- `S2_RANGE_VW2`: no finite value outside 0 to 80 m s-1.
- `S2_RANGE_DW2`: no finite value outside the request's half-open interval `[0, 360)` degrees.
- `S2_NONCONSTANT`: no populated station-window-variable series may be constant. Source: request prohibition on fabricated constants.
- `S2_CORRUPT_PACKETS_MASKED`: in the two NEAD transmission windows (Swiss Camp, DYE2 2022) no row may keep marker values in `[23.15, 23.65]` in two or more of the five output variables; threshold 0, applied to every row (pairs `null`). Source: request, transmission facts (the definition of a corrupted packet is supplied by the network operator and is not an analysis choice). Every reading that applies the request's packet rule leaves no such row, whether it masks the whole row or only the marker fields, and the authors' product has none; a product that skips the rule keeps 4 to 7 such rows. Rows whose markers fall in at most one output variable cannot be identified from the product alone; this check is a lower bound on unmasked packets.
- `S2_LOW_WIND_DIRECTION_REPORTED`: reports the fraction of paired directions retained when VW2 is below 0.5 m s-1. Article section 4.1 says such directions are non-meaningful, but this check is **not judged**. The request delegates QC rules to the builder, and kind A itself retains 334 such hours. Requiring either mask would make one careful reading fail.

The first four physical limits are not fixed numerically by the article. They are deliberately much broader than the observed Greenland ranges and are used only to catch unit, offset, sign, and normalization failures. RH permits moderate supersaturation and the published maximum of 114.5%; pressure bounds accommodate the full ice-sheet elevation range; wind and temperature limits are conservative polar-AWS plausibility bounds. These are reviewer-judgement thresholds, not observed extrema. Because these bounds are broad, values from failed sensors (for example pressure 45–220 hPa off at DYE2 2022, Swiss Camp or EGRIP in August–September 2018) pass S2; they are judged at S3 by `S3_RETAINED_*`.

There are no algebraic closure variables in this product. Cross-file consistency cannot be tested because the CSV is the only supplied core data file.

### S3: author level

For each of TA2, P, RH1, VW2, and DW2 there are three checks against kind A and kind B on the authors' hours, and for TA2, P, RH1 and VW2 a fourth check on every value the product keeps:

- `S3_COVERAGE_<var>`: at least 80% of eligible kind A station-months must retain at least 90% of the author's available hourly values. At least 30 station-months are required. The inner 90% allows independently chosen QC masks within a month (judgement; the strictest rebuild, with persistence and RH filters, keeps at least 84% in its worst month but at least 90% in 97% of months). The outer 80% is measured: a rebuild that masks the DYE2 directions because their wind speed was rejected (above) covers 0.866 of DW2 months (71 of 82), and every other rebuild covers at least 0.97; 80% leaves about five months of margin below the lowest correct reading. For the unchanged kind A product the pair counts are respectively 83, 68, 78, 71, and 82.
- `S3_METHOD_<var>`: for each station window, the median station-month MAE to kind A on shared values; the largest of these window medians must be at most 0.1 °C, 0.1 hPa, 10 percentage points RH, 0.1 m s-1, and 5 circular degrees. At least 30 months are required in total. Sources: kind A and article Table 2. Table 2 reports 0.1 precision for temperature, pressure, and wind speed, 5° for direction, and RH accuracy of 5% below 90% and 10% above 90%; the conservative 10% RH value accommodates both regimes. Circular error is used for direction. The statistic is on shared values, so a correct alternative mask is not penalized. The median is taken per window because the supplied calibrations are station-specific: across all months, EGRIP's 61 months would hide a calibration skipped at one of the small windows. Measured on the rebuilds, the largest window medians are 0.009 °C, 0 hPa, 5.04% RH (Swiss Camp, where the authors' RH1 comes from another source than the transmission file), 0.024 m s-1 and 0°, all well inside the tolerances; omitting the GITS `VW2 × 1.0302` calibration gives 0.144 m s-1.
- `S3_INDEPENDENT_<var>`: on exactly the same submitted-kind-B hours, mean station-month product RMSE minus kind A RMSE must be no greater than the larger of (a) 1.96 standard errors of the monthly paired differences and (b) the Table 2 tolerance above. At least 30 months are required. Source: kind B paired with kind A, article Table 2, and 95% sampling uncertainty. Pair counts for unchanged kind A are respectively 59, 44, 54, 47, and 58. Direction again uses circular error.
- `S3_RETAINED_<var>` (TA2, P, RH1, VW2): the fraction of the product's station-months (at least 24 product–kind-B pairs) whose MAE against kind B exceeds twice the authors' worst station-month MAE must be at most 0.10. At least 30 months are required; `pairs` is the number of product station-months screened. The bound is computed at run time from kind A against kind B: 2 × 0.94 °C, 2 × 2.40 hPa, 2 × 16.8% RH and 2 × 1.43 m s-1. Sources: article Section 4.1 (removal of periods where a sensor was not functioning, min/max filtering) and kind B paired with kind A; the factor 2 and the 10% are judgement, checked on rebuilds. Rationale: the three checks above only look at hours the authors kept, so they cannot see values a product keeps where the authors' QC rejected them. In this subset those are failed sensors: DYE2 2022 and most Swiss Camp pressure (45–200 hPa off), EGRIP pressure in August–September 2018 (about 220 hPa off), DYE2 2016 and 2022 upper wind speed (half and a third of the actual speed), DYE2 2022 RH1 (falling to about 10% every afternoon). Correct rebuilds never have a non-failed month above 1.0 × the authors' worst month, so the factor 2 leaves margin; failed-sensor months are 1.5 to 85 times it. Measured fractions: careful rebuilds 0 to 0.037 (P), 0 to 0.051 (RH1), 0 (TA2, VW2); a rebuild without any plausibility screening of pressure 0.17 to 0.22 (P); a rebuild that does not compare the two anemometer levels 0.136 (VW2). DW2 is not screened: the authors' worst direction month is 148° off (Swiss Camp vane orientation), so twice it bounds nothing, and direction QC beyond the optional low-wind rule barely changes the series. RH1 is screened but the retained DYE2 2022 RH1 (three bad months, 0.051) stays within the allowance: whether a builder can identify that failure from the inputs alone is open, and the criterion does not decide it.

The independent comparison `S3_INDEPENDENT_*` uses exactly the same hours for product and author. Selectively masking difficult hours therefore cannot manufacture an improvement. A submitted month must still retain at least 80% of the author-independent hourly pairs and at least 24 pairs to enter the comparison. The 80% threshold is evaluator judgement: it allows QC disagreement while making selective omission expensive. Months that fail it reduce the reported pair count and cannot help reach the required 30.

Article Table 4 reports validation RMSDs, but it concerns different collections of station pairs and periods and does not give thresholds for this exact subset. It supports the choice of RMSE as the main error statistic. Thresholds here are calculated directly from the supplied paired kind A/B data, as the scale directs. Although Table 4 sometimes uses fewer stations, this reference has more than 30 station-month units, so the standard requirement of 30 is retained.

### S4: better than the authors

- `S4_AGGREGATE_IMPROVEMENT`: for each variable-month, improvement is `(author RMSE - product RMSE) / max(author RMSE, Table 2 tolerance)`. Variables available in the same station-month are averaged first, yielding one independent value per station-month. The mean improvement must be greater than both 1.96 standard errors and 0.05. At least 30 blocks are required. Source: kind B versus kind A and the scale's “more than uncertainty” rule. The 5% floor is judgement: it prevents negligible but extremely uniform numerical changes from being called better.

Equal-variable averaging prevents the variable with the largest numerical units from dominating, while averaging within month avoids counting five correlated measures as five independent units.

### S5: clearly better

- `S5_EVERY_MEASURE_<var>`: for every one of the five variables, mean monthly RMSE improvement in native units must exceed the larger of its 95% sampling uncertainty and its Table 2 tolerance. Each measure needs 30 months. Source: kind B versus kind A, article Table 2, and the scale's “every main measure” requirement.
- `S5_MOST_BLOCKS`: more than 60% of station-months must have positive equal-variable aggregate improvement; at least 30 blocks are required. Source: scale. The scale says “most”; 60%, chosen by judgement, is a clear majority rather than a result one or two blocks above 50%.

## Open readings and why identity is not required

The request fixes the timestamps, calibrations, upper/lower semantics, exact GITS join keys, corruption-marker definition, and output units. It leaves source-channel selection and remaining QC rules to the builder. The article additionally describes station-specific flag and adjustment files, persistence filtering, broad min/max filtering, and removal of direction below 0.5 m s-1, but it does not provide all station-period parameters in the paper.

Careful builders can consequently differ in:

- whether the article's low-wind direction filter is applied literally to this bounded Level-0 reconstruction, and whether directions are kept where the wind speed is missing or rejected (the rule then cannot be applied);
- persistence-run length and whether a constant-looking run is meteorological or a frozen sensor;
- physical extreme cutoffs, station-elevation pressure plausibility bands, and treatment of isolated spikes;
- whether a whole station-window channel is rejected (a barometer, an anemometer that reads below the lower level);
- which Swiss Camp humidity field represents RH1;
- whether borderline transmission or sentinel-adjacent observations are rejected, and whether a corrupted packet is masked as a whole row or field by field;
- floating-point application and CSV rounding of the supplied calibrations;
- the missing mask after those QC choices.

They cannot legitimately omit the supplied pressure offsets, the GITS multipliers, packet corruption masking, UTC/hourly support, GITS key join, or direction normalization, and they cannot keep values from sensors that have plainly failed (pressure hundreds of metres of altitude away from the station elevation, an upper anemometer reading half the lower one). The evaluator therefore demands close agreement on shared values, allows masking differences (90% of values in 80% of months), and screens retained values against the independent reference with a margin over the authors' own worst month. It never requires kind A's exact mask, its window-level channel availability, exact formatting, or raw row order.

## What cannot be tested

- The overview PNG, implementation, diagnostics, QC-count report, and prose documentation are absent by evaluator contract and cannot be graded.
- A final CSV cannot prove which raw archive member or source channel was read, whether the archive was altered, whether GITS was temporarily joined by row number (in this archive both tables align row for row, so a row-number join gives the same values), or whether a value was interpolated. Their observable consequences are tested through support, method agreement, retained-value screening and independent performance, but provenance itself is not observable.
- The GITS `TA2 × 1.00018` calibration changes values by about 0.005 °C, far below Table 2 precision; omitting it is not detectable and is not penalized.
- Corrupted packets whose markers fall in at most one output variable cannot be identified from the product.
- Kind A is not a complete catalogue of every permissible missing value. The evaluator therefore uses only broad coverage, never exact mask equality. Retained values are screened only where kind B has observations and only at station-month level, so a few retained spikes inside an otherwise good month are not detected.
- Independent observations do not make four stations spatially representative of Greenland. S4/S5 mean better on this bounded subset only.
- Hourly errors within a station-month are autocorrelated. They inform that month's loss but do not increase `pairs`.

These limitations do not impose a score ceiling because all five requested scientific variables have at least 30 independent station-month comparisons. They do constrain the interpretation of any S4/S5 result.

## Tests performed

All tests invoked the evaluator through its specified command line, with temporary products outside `output/`. Rebuilds were made directly from `task_input/gcnet_l0_inputs.zip` (latest EGRIP snapshot; NEAD transmission fields with `-999` as missing; DYE2 2016 logger; exact-key GITS merge; supplied offsets and multipliers; direction modulo 360), with the readings below.

| Product | Construction | Candidate | Reviewed |
|---|---|---|---|
| Published kind A | Reference CSV in requested location | S3 | S3 |
| Kind A, timestamps written `YYYY-MM-DD HH:MM:SS+00:00` | Format variant | S3 | S3 |
| Rebuild R1 | Packet masking, broad ranges, rolling-median spike filter, pressure within ±40 hPa of the station-elevation standard atmosphere, upper anemometer rejected where it reads below 0.8 × the lower one | S3 | S3 |
| R1 + Swiss Camp RH1 from the RH2 field | Channel reading | S3 | S3 |
| R1 without spike filter | No optional safeguard | S3 | S3 |
| R1 + low-wind DW2 mask, DW2 masked where VW2 rejected | Article 4.1 rule applied literally | S0 | S3 |
| R1 + low-wind mask, persistence filter, RH1 < 40% rejected, DW2 masked where VW2 rejected, pressure-jump screen | Strictest reading | S0 | S3 |
| R1 with ±60 hPa pressure band | Keeps the failed DYE2 2022 barometer (5 months) | S3 | S2 |
| Rebuild without pressure plausibility (spike filter only) | Keeps failed barometers | S3 | S2 |
| Rebuild with ±60 hPa band and without level comparison of anemometers | Keeps half-speed DYE2 VW2 | S3 | S2 |
| Naive: calibrations, packet masking, sentinels, no other QC | Method's filtering left out | S3 | S2 |
| Naive without packet masking | Request step skipped | S3 | S1 |
| R1 without packet masking | Request step skipped | S3 | S1 |
| R1 without GITS `VW2 × 1.0302` | Calibration skipped | S3 | S2 |
| R1 without GITS `TA2 × 1.00018` | 0.005 °C, below precision | S3 | S3 |
| R1 with EGRIP TA2 from truncated `t_air_Avg(2)` | Wrong channel | S2 | S2 |
| R1 with EGRIP lower-level channels | Wrong level | S2 | S2 |
| R1 with values moved one hour (start-of-interval labels) | Timestamp misreading | S2 | S2 |
| Kind A with every gap linearly interpolated | Silent interpolation | S3 | S2 |
| Kind A with 10 hPa / 2 hPa added to P, 0.5 °C added to TA2 | Offsets | S2 | S2 |
| Kind A monthly means; kind A 24 h running mean | Naive smoothing | S2 | S2 |
| Kind A with RH1 removed; rows reversed; one row dropped | Structure | S0 | S0 |
| Missing CSV; wrong columns; binary garbage; empty file; header only; text value; bad timestamp | Malformed | S0 | S0 |
| Kind A moved toward kind B by at most each Table 2 tolerance | Oracle stress test of S4/S5 logic only (uses kind B) | S4 | S4 |

Key reviewed values: `S3_RETAINED_P` 0.037 (R1), 0.103 (±60 hPa band), 0.169 (spike filter only), 0.220 (naive); `S3_RETAINED_VW2` 0 (R1), 0.136 (no level comparison); `S3_RETAINED_RH1` 0.051 for all rebuilds keeping DYE2 2022 RH1, 0 with the RH1 < 40% filter; `S3_COVERAGE_DW2` 0.866 for rebuilds that mask DYE2 directions; `S3_METHOD_VW2` 0.024 (R1) and 0.144 (GITS multiplier skipped); `S2_CORRUPT_PACKETS_MASKED` 0 for kind A and every rebuild that applies the packet rule, 4 and 7 for the two that skip it.

The published product stops at S3 because it has zero improvement over itself. The S4 stress product is not a permissible agent construction; it reached a mean normalized improvement of 0.22, passed S4, and failed all five S5 per-measure practical-improvement floors, as expected.

The evaluator is deterministic (identical output on repeated runs), uses no randomness or network access, writes no files, and a full run takes about 15 s.
