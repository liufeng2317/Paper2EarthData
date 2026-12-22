# How we checked the result

Checks recorded with the original dataset: `validation_evidence__diagnostic_figure_created`, `validation_evidence__direct_water_union_and_area_recomputation`, `validation_evidence__inventory_schema_keys_crs_geometry_and_order`, `validation_evidence__missing_support_not_reconstructed`, `validation_evidence__reopen_preserves_schema_keys_values_and_missingness`, `validation_evidence__source_hashes_and_archive_inventory`, `validation_evidence__source_schema_crs_and_annual_support`, `validation_evidence__temperature_finite_support_and_aggregate`, `validation_evidence__trend_recomputation_all_supported_years`.

# Data quality report

## Conclusion

The released files passed all nine validation checks. The fixed input archive and all
eight annual members match their supplied SHA-256 manifests; schemas and CRS agree with
the declared release. Reopening the output GeoPackage and CSV files preserved schema,
ordering, keys, values, CRS, geometry, and missing support.

## Inspected source

The archive contains 36,275 method rows for 2,918 lake identifiers across 2016–2023.
All eight GeoParquet members use EPSG:3413 and contain only Polygon/MultiPolygon input.
There are four invalid polygons, no empty or null geometries, no exact duplicate records,
and no within-key conflicts in region or margin. The only field with missing values is
`temp_aver` (9,777 input rows). Categories are the seven declared regions, two margin
types, methods `DEM/SAR/VIS`, and sources `ARCTICDEM/S1/S2`.

## Construction results

The direct-water methods contribute 15,438 source rows. Their standardized unions yield
9,311 unique annual rows for 1,948 lakes. All four invalid direct-water polygons were
successfully repaired and logged. The 20,837 excluded geometry records are exactly the
`DEM` records excluded by the declared direct-water rule; there were no unrepairable,
empty, non-polygonal, year-disagreeing, or attribute-conflicting direct-water records.

| Year | Inventory lakes | Total area (km²) | Finite temperature keys |
|---:|---:|---:|---:|
| 2016 | 1,449 | 2,238.536 | 1,884 |
| 2017 | 1,226 | 1,853.746 | 1,454 |
| 2018 | 846 | 1,222.244 | 1,477 |
| 2019 | 1,478 | 2,277.070 | 2,147 |
| 2020 | 1,398 | 2,265.397 | 1,946 |
| 2021 | 1,393 | 2,135.512 | 1,696 |
| 2022 | 675 | 867.891 | 1,810 |
| 2023 | 846 | 1,214.645 | 2,190 |

There are 14,604 finite temperature aggregates. Because temperature support is
independent of the annual direct-water geometry filter, some temperature keys do not
have an inventory geometry and some inventory rows have no finite temperature.

OLS slopes could be estimated for 1,696 lakes: 83 are `larger`, 240 `smaller`, and
1,373 `stable` at the documented ±0.05 km²/year threshold.

## Independent validation

The evidence stage independently reread all archive members and reconstructed every
accepted direct-water union. Released areas agreed with geometry-derived areas to the
configured numerical tolerance; the maximum reported difference was zero. Recomputed
OLS slopes differed by at most 1.78×10⁻¹⁴ km²/year. Recomputed temperature means differed
by at most 4.98×10⁻¹⁴ °C. Output key sets exactly equal their declared finite/direct
source support, confirming that missing years, geometries, and temperatures were not
reconstructed.

Detailed machine-readable checks are in `evidence/`. Full inspection statistics and the
row-level exclusion and repair ledgers are in `records/`.
