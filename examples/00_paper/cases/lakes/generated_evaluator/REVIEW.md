# Evaluator review

This is the delivered evaluator's account. It is the candidate's account, revised where the review changed a criterion or a threshold. The changes are: S1 inventory support, S1 change support, S1 attributes, S2 area identity, S2 trend slope, S2 trend class, S3 temperature, and the `pairs` counts at S3.

## Decision and ceiling

The evaluator grades the three scientific data artifacts that the evaluation harness supplies. The requested PNG is not checked, because the evaluator specification says figures and reports are not present in the product folder.

The maximum attainable score is **S3 (0.6)**. `scale.json` gives independent support count zero and calls the article tables the truth, not an independent observation. The kind-A annual polygons, the kind-B paper tables and the raw task inputs can show that a product faithfully reproduces the authors' method. None of them can show that a product is better than the authors' product. The S4 and S5 checks are therefore reported with `judged: false`, zero pairs and required count 30. A valid S3 result carries `INDEPENDENT_VALIDATION_UNAVAILABLE` to explain the ceiling.

At S3, annual observations of the same lake are not counted as independent. Each S3 criterion reports the number of distinct lakes it actually compared:

- area: 1,948 lakes (1,946 when the 0.05 km² filter is applied)
- trend: 1,696 lakes (1,695 with the filter)
- temperature: 2,481 lakes
- spatial overlap: 350 lakes (50 deterministically selected in each of seven regions)

All of these exceed the default requirement of 30.

## Criteria

Levels are cumulative. If a criterion assigned to a level fails, the product cannot reach that level. Checks below S3 apply rules to every applicable row and are not sample estimates, so their `pairs` and `required` fields are null.

### S0: readable and comparable

| ID | Requirement / threshold | Source |
|---|---|---|
| `s0_files` | All three data files exist (3 of 3). | Request, Core scientific outputs; evaluator contract excluding figures |
| `s0_schema` | Each table is nonempty and contains all required columns. | Request, artifact column specifications |
| `s0_crs` | Inventory CRS resolves to EPSG:3413. | Request, annual inventory specification |

Missing files, unreadable files, missing comparison columns, empty tables, and a wrong or absent CRS produce S0. Extra columns do not by themselves fail a product, because they do not alter the requested variables.

### S1: complete requested form

| ID | Requirement / threshold | Source |
|---|---|---|
| `s1_key_types` | Every year and lake ID is finite and integer-like. | Request identifiers and years |
| `s1_unique` | No duplicate `(year,lake_id)` inventory or temperature key and no duplicate change-table `lake_id`. | Request, one row per key |
| `s1_order` | Inventory and temperature are sorted by year then lake ID; change is sorted by lake ID. | Request ordering |
| `s1_inventory_support` | Count of inventory keys that are not supplied SAR/VIS keys, plus supplied SAR/VIS keys missing without a permitted exclusion: **0**. | Request, direct-water support and "record every exclusion"; Article Sect. 2.1/3.1.4, 0.05 km² lake size |
| `s1_inventory_omitted` | Reported only (`judged: false`): the number of SAR/VIS keys omitted under a permitted exclusion. | — |
| `s1_change_support` | The change-table lakes are exactly the lakes with at least two years in the product's own inventory. | Request, Lake-area change |
| `s1_temperature_support` | The temperature keys are exactly the 14,604 `(year, lake_id)` keys with a finite input `temp_aver`, taken from all methods. | Request, "independently of the geometry filter" |
| `s1_attributes` | Region and margin agree with the supplied input for every inventory key the product releases. | Request identifiers and attributes |

**Direct-water support.** The direct-water support is the union of the supplied SAR and VIS lake-year keys, 9,311 keys. These are also the keys of the paper's annual table. A product may release none outside this set, and it may omit a key only in two cases:

1. **Invalid input geometry.** One of the key's SAR/VIS input geometries is invalid, empty or non-polygonal. There are 4 such keys: 2016/2148, 2017/1674, 2020/302 and 2020/2952. The request asks builders to handle such geometry explicitly and to record every exclusion, so it allows exclusion as well as repair. In 2020/2952 the only direct-water geometry is the invalid VIS polygon, so excluding it removes the key.
2. **Below the article's lake-size threshold.** The key's dissolved direct-water area is below the article's 0.05 km² lake definition (Sect. 2.1, 3.1.4). There are 4 such keys. Re-applying the documented size filter is a defensible reading. Not re-applying it is equally correct, since the request defines presence as at least one supplied direct-water geometry.

At most 8 keys can therefore be omitted. Any other missing or extra key fails S1, for example SAR-only support, DEM geometries in the union, or randomly dropped lakes.

**Change support** follows the product's own inventory, so a lake that falls below two years through a permitted omission may leave the change table. S2 then verifies that the counts, endpoints and slopes recompute.

**Temperature support** is fixed by the request. The authors' published product (`CURATED-ESA-GRIML-IML-fv3.gpkg`, `temp_YYYY`) has temperatures for exactly the same 14,604 keys. That includes DEM-only lakes, and none of these keys depends on an invalid geometry.

### S2: internally consistent and plausible

| ID | Requirement / threshold | Source |
|---|---|---|
| `s2_geometry` | 100% of inventory geometries are nonmissing, nonempty, valid Polygon/MultiPolygon geometries. | Request quality requirements |
| `s2_area_identity` | Every `area_km2` is finite and > 0. `|area_km2 − geometry area/1e6|` is at most max(1e-6 × area, 5.001e-5 km²); the reported value is the largest ratio of error to tolerance, and must be ≤ 1. | Request identity; numerical precision, or half the 1e-4 km² unit at which the authors' tables and published product (`area_sqkm`) report area |
| `s2_temperature_range` | 100% of released values are finite and in 0–40 °C. | Article Sect. 3.2 removes values below 0 °C; upper bound is a deliberately broad physical plausibility choice |
| `s2_trend_support` | Every count, first year, and last year exactly recomputes from the inventory. | Request, Lake-area change |
| `s2_trend_slope` | Maximum absolute difference from the ordinary least-squares slope over all supported years is at most `5.001e-5 km² yr⁻¹`. | Request all-supported-year rate; half the 1e-4 km² yr⁻¹ unit of the authors' trend tables |
| `s2_trend_class` | Every class follows the ±0.05 km² yr⁻¹ rule (larger above +0.05, smaller below −0.05, stable between) applied to either the released slope or the recomputed slope. A slope exactly at ±0.05 may be classed on either side. | Article Sect. 4.2 and Fig. 4 |

The article's 0.05 km² inventory-size filter is not imposed at S2. The supplied post-classification geometries contain 4 direct-water lake-years below it, and keeping them is correct (see S1).

The 40 °C upper temperature bound is not an article validation number. It sits far above the supplied maximum (19.87 °C), catches unit and coding failures, and does not act as an undocumented scientific filter.

Rounding `area_km2` to 1e-4 km² is accepted. It must not, however, turn a lake's area into zero: the 50 m² remnant 2020/4083 rounds to 0, so a product that rounds without the size filter fails `area > 0`.

### S3: author-level reproduction

| ID | Metric | Passing threshold | Pairs | Source |
|---|---|---:|---:|---|
| `s3_lake_area` | Median absolute relative lake-area error against the paper annual table (denominator floored at 0.0001 km² for tiny remnants) | ≤ 0.05 | lakes compared (1,948) | Article Sect. 5.3, central area error ±5% |
| `s3_annual_area` | Maximum relative error among the eight annual total areas | ≤ 0.05 | lakes compared (1,948) | Article Sect. 5.3, total-area central error ±5% |
| `s3_spatial_extent` | Median polygon intersection-over-union on a deterministic 350-lake regional sample | ≥ 0.95 | sampled lakes compared (350) | Request and Article Sect. 3.1.4, union of direct-water extents; chosen tolerance described below |
| `s3_trend_rate` | Mean absolute difference from paper OLS slope | ≤ 0.0025 km² yr⁻¹ | lakes compared (1,696) | 5% of the article's ±0.05 class boundary; chosen numerical allowance |
| `s3_trend_classes` | Fraction matching paper change class | ≥ 0.99 | lakes compared (1,696) | Article Sect. 4.2/Fig. 4 counts and boundary; chosen boundary allowance |
| `s3_temperature` | Maximum distance to any defensible annual aggregate | ≤ 0.00501 °C | lakes compared (2,481) | Request finite annual aggregate; half the 0.01 °C precision at which the article reports temperatures (Sect. 4.3) |

Comparisons are made on the keys the product and the reference share. Permitted omissions (at most 8 lake-years) therefore drop out of the S3 metrics instead of counting as errors.

The criteria are built so that no single trick passes them:

- Individual lake area and annual totals are both checked, so a construction cannot pass through a single compensating Greenland-wide number.
- Polygon overlap tests the spatial pattern separately. This rejects geometries that have the right size but the wrong place.
- Trend rate and class together test the temporal amplitude and the article's central categorization.
- Temperature is checked at every supported key, not only through annual means.

### S4 and S5: reported, not judged

| ID | Reported check | Why not judged |
|---|---|---|
| `s4_independent_main` | Availability of an independent main measure | No independent observation in `scale.json`; an author-derived table cannot prove improvement over the authors |
| `s5_independent_blocks` | Availability of independent block/region measures | Same absence; superiority in most independent blocks cannot be evaluated |

## Open readings and chosen tolerances

The construction fixes the scientific support more tightly than it fixes several numerical conventions:

1. **Invalid input polygons.** Four supplied SAR/VIS geometries are invalid. The request lets the builder repair them (Shapely `make_valid` or a zero-width buffer) or exclude them with a record.
   - Repair by `make_valid` and by `buffer(0)`: the products differ by at most 1.2e-5 in relative area.
   - Exclusion: the inventory loses 2020/2952, and the area of 2016/2148 changes. The S3 trend-rate MAE moves to 4.2e-5 and the classes stay 100% equal.
   - All of these reach S3.
   - The spatial median-IoU threshold of 0.95 rests on the article's central ±5% extent uncertainty. It accepts harmless boundary representation and still rejects omitted union steps and displaced shapes.
2. **Lake-size threshold.** The article defines lakes as ≥ 0.05 km². Re-applying that filter to the dissolved direct-water extent removes 4 lake-years and 1 trend lake; the S3 trend MAE is 8e-7. Not re-applying it is equally correct. Both are accepted (S1 above).
3. **Temperature reducer.** The task does not name the temperature reducer. Arithmetic mean over rows, median over rows, and the mean after removing duplicate finite values are all careful readings. All finite input values of a lake-year are identical, so the three agree to 1.8e-15 °C. The evaluator accepts proximity to any of the three within half of 0.01 °C. Missing values are never filled.
4. **OLS and class boundary.** OLS means a slope with an intercept over every supported year; first-to-last and Theil–Sen rates are not accepted. The article states larger as "greater than" 0.05 and stable as "limited to ±0.05", so the boundary convention is open, and either side is accepted at exactly ±0.05. The S3 slope allowance of 0.0025 is 5% of that published boundary. The 99% class threshold prevents wholesale boundary manipulation while allowing very small formatting-induced crossings. The correct readings measured below reach 100%; the nearest naive construction reaches 98.3%.
5. **Output precision.** The request says that presentation or report formatting must not invalidate a correct dataset. Areas and slopes written at the 1e-4 precision of the authors' tables, and temperatures written at 0.01 °C, are therefore accepted, with half-unit tolerances.
6. **Geometry serialization.** Union ordering and coordinate serialization can differ without changing the represented polygon. The evaluator compares area and topological overlap, not WKB byte identity, ring order or exact file formatting.
7. **Region and margin.** These are unambiguous within every supplied key: there are no conflicts across methods or years. They are therefore required exactly on the keys a product releases.

No exact missing-value mask from the authors' broad published product is imposed. The only support required is what the task inputs fix: SAR/VIS support for area, less the permitted exclusions, and finite input support for temperature.

## Testing performed

All products were built from `input/` only, by one construction script with a variant switch, in temporary storage inside the working directory. Each invocation emitted one parseable JSON object.

**Correct readings.** Each must reach S3.

| Product | Construction | Result |
|---|---|---|
| `ref` | Union of SAR+VIS per lake-year, invalid polygons repaired with `make_valid`, OLS, strict ±0.05 classes, row-mean temperature, full precision | **S3** |
| `buffer0` | Invalid polygons repaired with `buffer(0)` | **S3** |
| `exclude_invalid` | Invalid SAR/VIS geometries excluded (1 key lost) | **S3** |
| `size_filter` | 0.05 km² filter on dissolved extent (4 keys lost) | **S3** |
| `excl_size` | Both of the above (5 keys lost) | **S3** |
| `round4s` | Slopes written at 1e-4 | **S3** |
| `round_t2` | Temperatures written at 0.01 °C | **S3** |
| `size_round4` | Size filter, areas written at 1e-4 km² | **S3** |
| `inclusive` | ≥/≤ class boundary | **S3** |
| `temp_median` | Median temperature reducer | **S3** |

**Constructions that skip or misapply a step.** Each must stay below S3.

| Product | Construction | Result |
|---|---|---|
| `largest_method` | Larger single-method extent instead of union | **S2** (trend rate 0.0058, classes 0.983) |
| `vis_preferred` | VIS extent where available, else SAR | **S2** (annual area 0.24, trend) |
| `first_polygon` | First polygon only, no dissolve | **S2** (annual area 0.48, trend) |
| `area_scaled` | All areas and polygons scaled by 1.07 | **S2** (area, IoU 0.90, trend) |
| `temp_offset` | Temperature +0.5 °C | **S2** |
| `sum_methods` | Area = SAR area + VIS area (double counting) | **S1** (area identity) |
| `first_last` | First-to-last rate | **S1** (slope not OLS) |
| `theil_sen` | Theil–Sen rate | **S1** (slope not OLS) |
| `thr01` | ±0.1 class threshold | **S1** (classes) |
| `round4` | Areas at 1e-4 without size filter: one lake area becomes 0 | **S1** |
| `sar_only` | SAR-only support | **S0** (2,780 keys missing) |
| `dem_in_union` | DEM included in extent and support | **S0** |
| `drop_random` | 200 random lake-years dropped | **S0** |
| `temp_fill` | Missing temperatures filled with regional means | **S0** (temperature support) |
| `temp_direct_only` | Temperatures only for SAR/VIS lake-years | **S0** (temperature support) |

**Malformed products.** Missing files, a corrupt GPKG, an empty CSV, missing `area_km2`, the inventory in EPSG:4326, and non-integer lake IDs all give **S0**, with the matching reason code.

A single evaluation takes 20–30 s, within the 2-minute limit. The evaluator writes no files.

Repeated sequential runs of the same product give byte-identical JSON. When about 17 evaluations ran at once on this machine's file system, a plain `geopandas.read_file` of an unchanged GPKG occasionally returned different content, and a reference read occasionally failed. This was reproduced outside the evaluator. It is an I/O fault of the test host, not nondeterminism in the evaluator. Evaluations should be run sequentially or on a reliable file system.
