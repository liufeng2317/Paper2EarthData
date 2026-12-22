# Enhanced GNSS Integrated Water Vapour Product for 2020

## Objective

Build five-minute integrated water vapour (IWV) time series for the 72 GNSS stations listed in `station_manifest.csv`. Each station has four fixed three-day windows in January, April, July, and October 2020, giving 288 station-window combinations.

The target is a sparse station time-series product, not a regular grid. Preserve the observation support of the GNSS ZTD records: never interpolate, resample, smooth, or fabricate missing ZTD observations.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source Data

Use only this public production-input archive:

```text
input/engps_iwv_public_a.zip
```

Expected SHA-256:

```text
ba1c59de5feac33ee2a2a57ff13aa1ff457fdd6047b79aa0d7e8e7b5ad01b43c
```

The archive contains the full-year five-minute IGS14 ZTD observations for the 72 stations, the station manifest with coordinates and heights, and one hourly ERA5 pressure-level file per station-window. Treat the archive as read-only. Do not access the benchmark task's `reference/`, `expert_product/`, evaluator implementation/support files, previous runs, or any alternative PWV/IWV product. Do not browse the web or fetch additional production data. The NGL reference frame is IGS14.

## Construction Workflow

Verify the archive hash, then inspect members, schemas, dimensions, units, time coverage, and station-window coverage before modelling. Derive station pressure and mean temperature from the supplied ERA5 profiles, apply quality control to the ZTD observations, and convert the accepted observations to IWV following established GNSS meteorology practice. Validate source fidelity, time support, and product structure without using hidden or reference products.

This request deliberately does not prescribe quality-control rules, conversion formulas, constants, thresholds, or interpolation choices: derive them from the supplied metadata and established practice, and document every choice the inputs do not determine.

## Scientific Definition

The product is defined semantically: for every observed, accepted five-minute ZTD timestamp within its manifest window, one IWV estimate derived from that ZTD and the supplied ERA5 profile data through standard atmospheric conversions. The specific estimators, thresholds, and parameters are part of the work, not part of the task statement. Do not let the knowledge graph or generic recommendations override source metadata and established practice.

### ZTD Quality Control

Decide which ZTD observations enter the product: acceptance rules, outlier treatment, and uncertainty handling are construction choices to declare and document.

### ERA5 Station Pressure and Weighted Mean Temperature

Derive station-level pressure and a weighted mean temperature from the supplied ERA5 profile levels by a documented reduction rule consistent with the profiles' vertical support.

### ZHD and IWV

Convert accepted ZTD, station pressure, and mean temperature to zenith hydrostatic delay and integrated water vapour following established GNSS meteorology practice, documenting every constant and interpolation choice the source data do not determine.

## Selection and Quality Rules

- Preserve all 72 stations and their four manifest windows.
- Treat `(station, window_id)` as the fixed processing key; never join ERA5 data by station alone.
- Keep only timestamps backed by an observed, accepted input ZTD record.
- Report input, matched, and final row counts separately for every station-window. A window with no final rows must be treated as a construction failure unless the source window is demonstrably empty.
- Do not silently delete rows because of an unresolved ERA5 join, time-support mismatch, unit problem, or physical-range failure; diagnose and report the affected keys.
- Verify unique `(station,timestamp_utc)` output keys and that output ZTD and uncertainty values trace to accepted input rows.

## Expected Outputs

The final release product must contain exactly these four ordinary files:

1. `engps_iwv_product.csv`
2. `process_data.py`
3. `processing_report.md`
4. `representative_iwv.png`

The CSV must be UTF-8, sorted by `station,timestamp_utc`, and use exactly this column order:

```text
station,timestamp_utc,ztd_mm,ztd_sigma_mm,era5_zhd_mm,era5_tm_k,iwv_kg_m2,qc_flag
```

Use timestamps formatted as `YYYY-MM-DDTHH:MM:SSZ`. Set `qc_flag` to `pass` for every retained row. Store at least four decimal places for numeric CSV output.

Build the representative figure from the final CSV so that the seasonal and station-to-station structure of the product is legible; layout, aggregation, and colour scale are yours to choose. The processing report must record the input hash, software versions, reproducible command, assumptions, uncertainty and missingness, and final counts for every station-window.

## Implementation Notes

- Write all generated artifacts only inside your working directory; never modify or unpack into the original benchmark directory.
- Use a run-local working directory for extracted and intermediate data.
- Prefer deterministic, modular Python.
- Keep generated intermediate files outside the final four-file release product.

## Interpretation Boundary

The product is conditional on the supplied NGL ZTD observations, ERA5 profiles, station metadata, and fixed windows. Source traceability and conversion consistency demonstrate reproducible construction, not independent validation of atmospheric water vapour. Do not infer continuous spatial coverage or conditions outside the retained station timestamps.
