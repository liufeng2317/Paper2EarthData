# Multi-Source Vegetation Phenology Product

## Objective

Construct a bounded 0.05-degree annual vegetation-phenology product for 2001–2020 by fusing several satellite phenology products into one estimate of start of season (SOS) and end of season (EOS) per pixel and year, each with an uncertainty. The target grid covers `0–20° E, 45–55° N`, has 400 columns and 200 rows, and uses EPSG:4326.

This is not a reconstruction of the upstream satellite products or of a complete Northern Hemisphere dataset.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Inputs

Use only the scientific inputs under this read-only directory:

```text
input/public_a
```

The inventory is `a_manifest_v03_r4.json`. The production inputs are:

- `mcd12q2/`: annual greenup and dormancy support for 2001–2020;
- `vipphen/`: annual SOS, EOS, and reliability support for 2001–2014;
- `gimms3g_method3/`: annual SOS and EOS for 2001–2014 (the source product's own retrieval variant);
- `gimms4g/`: annual SOS and EOS for 2001–2020;
- `mcd12q1/`: annual IGBP `LC_Type1` land-cover classes for 2001–2020.

Do not modify the source directory or use expert products, evaluator files, prior runs, published fused phenology rasters, method code or other method descriptions, or replacement production data from the network. The configured knowledge graph may support planning, but it is not a production-data source and cannot override this request's source boundary or scientific definition.

## Scientific construction

Inspect the actual raster schemas, CRS, transforms, dimensions, row direction, missing encodings, valid ranges, date encodings and year coverage before processing. Align the sources to the declared target grid. Implement and document a deterministic fusion of the available source estimates for SOS and EOS separately, and an uncertainty that reflects the disagreement among the sources used. How sources are weighted, how source reliability is assessed, any temporal smoothing, and which land-cover classes are treated as non-vegetated and excluded are construction choices: follow the article where it specifies them, make the choices it leaves open yourself, and record each choice and its justification. VIPPHEN and GIMMS3g end in 2014 by data availability: keep unavailable source-years missing rather than imputing them, and make the 2014–2015 change in source support auditable in the construction evidence.

## Core outputs

Produce these scientific artifacts:

1. `rea_sos_2001_2020.tif`;
2. `rea_eos_2001_2020.tif`;
3. `rea_sos_uncertainty_2001_2020.tif`;
4. `rea_eos_uncertainty_2001_2020.tif`;
5. `rea_qflag_2001_2020.tif`;
6. `representative_phenology.png`;
7. `rea_fusion_diagnostics.png`.

Each GeoTIFF must contain 20 bands ordered from 2001 through 2020 on the verified 400×200 target grid, with an explicit nodata value and a year description for every band. SOS and EOS are day of year; uncertainty is in days and must be finite and non-negative wherever its corresponding estimate is valid. The quality-flag layer records, per pixel and year, the number of source products that contributed to the estimate. Rasterio/GDAL may not be usable in the configured code environment; any method that writes standard, correctly georeferenced GeoTIFF files is acceptable. Reopen completed files to verify their structure and metadata.

Generate both figures from the completed product and declared inputs: a compact spatial overview of representative SOS, EOS and uncertainty fields, and a fusion diagnostic that compares the fused result with the available sources and summarizes annual source support and the 2014–2015 transition.

## Scientific acceptance criteria

Verify that:

- raster registration, dimensions, band order, year descriptions, nodata and units match the declared product;
- finite SOS/EOS values and uncertainties are physically coherent, and each uncertainty is computed from the same sources as its estimate;
- source nodata and the land-cover classes you exclude remain missing;
- the quality-flag layer and source-use evidence agree with the sources actually used, and VIPPHEN and GIMMS3g never contribute after 2014;
- the 2014–2015 source transition is quantified and does not cause an unexplained product collapse;
- outputs are deterministic and contain meaningful spatial and temporal variation.

Empty or degenerate rasters, invalid date decoding, missing-source imputation, target leakage or inconsistent source-use evidence are scientific construction failures. Minor reporting or presentation defects must not invalidate otherwise correct core rasters.

## Interpretation boundary

The result represents agreement among available satellite phenology products, not direct observation of plant phenology. Source products differ in sensors and phenological definitions, and their absence is spatially and temporally structured. The uncertainty layer measures inter-product disagreement rather than complete observational error.
