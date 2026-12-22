# GC-Net Multistation Hourly Quality-Controlled Product

## Objective and intended use

Construct one UTC-hourly quality-controlled meteorological product from the supplied GC-Net Level-0 records for `EGRIP`, `SWISS_CAMP`, `DYE2`, and `GITS`. DYE2 has separate 2016 and 2022 windows but uses `station_id=DYE2` in both. GITS contributes only its 2018 window and uses `station_id=GITS`.

The product is intended for transparent analysis of selected Greenland automatic-weather-station records and for testing reusable parsing, harmonization, and quality-control procedures across heterogeneous logger formats. It is a bounded four-station, five-window reconstruction, not the complete historical GC-Net Level-1 release.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source data and construction boundary

Use only this local, read-only archive:

`input/gcnet_l0_inputs.zip`

The archive contains exactly ten members:

- five cumulative EGRIP TOA5 snapshots from 2015 through 2019; use only `EGRIP/2019_TOA5_24.Table046.dat` as the latest cumulative snapshot and do not concatenate the five versions;
- `SWISS_CAMP/transmission_v1.0.csv` and `DYE2/transmission_v1.2.csv`, fixed hourly NEAD transmission files;
- `DYE2_2016/2017_TOA5_8.Table046.dat`, used only for the DYE2 2016 window;
- `GITS/2019_TOA5_4.Table046.dat` and `GITS/2019_TOA5_4.Table048.dat`, two tables from the same cumulative logger snapshot.

Leave the archive unchanged. Extract only inside your working directory. Do not read GC-Net Level-1 products, example reference materials, benchmark outputs, independent observations, evaluator code, previous runs, nearby stations, author code, other papers, or network-retrieved replacements.

Inspect the member list, headers, encodings, delimiters, timestamp conventions, fields, units, missing-value sentinels, duplicate keys, and temporal coverage before transformation. Source headers and metadata define their field and time semantics. Preserve source missingness: continuous output timestamps without reliable source observations must remain missing and must not be interpolated.

## Fixed hourly support and output variables

Construct one table with exactly these columns in this order:

```text
station_id,timestamp,TA2,P,RH1,VW2,DW2
```

The unique key is `(station_id, timestamp)`. `timestamp` must be an unambiguous UTC timestamp. Build every hourly key in these five windows, ordered chronologically within each window, and retain this window order:

| Station ID | Window | UTC start | UTC end |
| --- | --- | --- | --- |
| `EGRIP` | EGRIP | `2014-05-17T20:00:00Z` | `2019-05-21T18:00:00Z` |
| `SWISS_CAMP` | Swiss Camp | `2021-05-27T00:00:00Z` | `2021-08-05T14:00:00Z` |
| `DYE2` | DYE2 2016 | `2016-04-28T03:00:00Z` | `2016-10-15T13:00:00Z` |
| `DYE2` | DYE2 2022 | `2022-06-16T00:00:00Z` | `2022-10-07T05:00:00Z` |
| `GITS` | GITS 2018 | `2018-05-25T18:00:00Z` | `2018-10-07T11:00:00Z` |

Variables are upper-level air temperature `TA2` in °C, pressure `P` in hPa, primary relative humidity `RH1` in %, upper-level wind speed `VW2` in m s⁻¹, and upper-level wind-from direction `DW2` in degrees normalized to `[0, 360)`. Do not fabricate constants, use random values, or fill long gaps.

## Station-specific mappings and quality control

The numeric relations and the sensor and transmission facts listed under each station below are supplied by the network operator; they are data metadata, not analysis choices. Every remaining decision — which source channel represents each unified variable in each station window, and every quality-control rule — is yours to derive from the file headers, metadata, and physical plausibility. Document each mapping and rule you apply so the masking decisions can be audited; a defensible rule discovered from the data's own structure is part of the work, not a violation.

### EGRIP

Calibration: `P = pressure_Avg + 300 hPa`.

Sensor facts: `tc_air_Avg(1)` and `tc_air_Avg(2)` record the type-E thermocouple air temperatures. `t_air_Avg(1)` and `t_air_Avg(2)` are secondary air-temperature channels whose values are hard-truncated by the logger at about −39.8 °C; colder air is not represented in them.

### Swiss Camp and DYE2 2022 transmission files

Source `P` values expressed in mbar are numerically equal to the required hPa values.

Transmission facts: these files contain corrupted transmission packets. A corrupted packet is a row in which at least two distinct numeric source fields carry marker values in the closed interval `[23.15, 23.65]`; values in such a row are not reliable measurements.

### DYE2 2016 logger

Calibration: `P = pressure_Avg + 400 hPa`.

### GITS 2018 logger

Join Table046 and Table048 one-to-one on exactly matching `(TIMESTAMP, RECORD)` keys; do not merge by row number or append the tables vertically. Calibration: `TA2 = tc_air_Avg(2) × 1.00018`, `P = pressure_Avg + 400 hPa`, `VW2 = U_Avg(2) × 1.0302`.

Apart from the supplied calibrations and your documented rules, do not smooth observations, transfer offsets between stations, or apply undocumented empirical corrections.

## Core scientific outputs

Produce two core artifacts:

1. `gcnet_multistation_hourly.csv`, containing the declared hourly keys, columns, ordering, station IDs, timestamps, units, and missing values.
2. `gcnet_multistation_overview.png`, one readable diagnostic figure showing the daily behaviour of temperature and wind direction for the five station windows, derived from the completed CSV.

Implementation code, parsing diagnostics, and QC counts are supporting provenance rather than additional core dataset products.

## Scientific quality requirements

At minimum, verify that:

- the exact ten-member inventory agrees with the inspected source;
- the five output windows have the declared start, end, hourly continuity, and stable order, with unique `(station_id, timestamp)` keys;
- timestamp conversion follows the source headers and produces no duplicate or ambiguous UTC keys;
- each output variable uses a documented source channel and the supplied calibration, and GITS tables pass exact key alignment before merging;
- missing source hours, sentinels, and every quality-control rejection are represented as missing values without deleting hourly keys, with counts recorded by station window, variable, and reason;
- reopening the CSV preserves its keys, column order, row count, timestamps, numeric values, and missingness, and rerunning the implementation reproduces it.

Invented measurements, silent interpolation, indiscriminate thresholding, or removal of difficult fixed-support hours are scientific construction failures. Presentation and report formatting must not invalidate an otherwise correct hourly dataset.

## Interpretation boundary

This bounded product harmonizes selected Level-0 records using the supplied calibrations and your documented rules. Missing values indicate unavailable or rejected measurements, not necessarily the absence of the underlying atmospheric phenomenon. Quality control can reject real extremes or retain undetected sensor problems.

The five windows do not represent the full spatial, temporal, or variable coverage of the historical GC-Net Level-1 release. They should not be used alone to infer Greenland-wide trends, surface-energy balance, or mass balance without broader stations, metadata, and uncertainty analysis.
