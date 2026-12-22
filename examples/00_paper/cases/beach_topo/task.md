# New Zealand West Coast Beach Topography Product

## Objective and intended use

Construct a seamless 30 m beach topography product for 29 target NZTM 10 km tiles on the west coast of New Zealand's South Island, in two regions (R1: NZTM 1400000–1430000 E, 4910000–4990000 N; R2: NZTM 1310000–1380000 E, 4820000–4890000 N). Heights are EGM2008 orthometric heights in metres on the DeltaDTM native 1-arcsecond grid (EPSG:4326). Inside the beach domain, the DeltaDTM baseline is retained wherever it is valid, and the intertidal cells where DeltaDTM is void are reconstructed from the supplied ICESat-2 elevation labels and Sentinel-2 spectral–geometric features. The product is intended for coastal applications that need continuous topography from the backshore to the lower foreshore.

This is a bounded test setup, which differs from a national production in the following ways:

- the product covers only the 29 target tiles, although labels and features are supplied for the national beach domain;
- the input preparation is already done: the Sentinel-2 percentile composites (2018–2023), the geometric features, the beach domain (OSM polygons frozen on 2025-01-01) and the cleaned, 30 m-aggregated ICESat-2 ATL03 labels are supplied as tables, so no raw imagery or photons are provided and they are not to be rebuilt;
- the label set (18,740 cell labels) was prepared separately for this setup and is not identical to any published label set;
- the baseline is DeltaDTM v1.1 on its native grid.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Inputs

Use only the read-only input directory:

`input`

It contains:

- `input/features_cells/features_<tile_id>.parquet`: 430 per-tile tables covering the national OSM beach domain, including the 29 target tiles, with one row per beach cell: `tile_id`, `row`, `col` (native-grid indices), `X`, `Y` (cell-centre longitude and latitude), `DeltaDTM` (m, `-inf` where void), `is_deltadtm_gap`, `In_dis`, `Coast_dis` (m), `Co_ratio`, the twelve Sentinel-2 percentile composites `B{2,3,4,8}_{20,50,80}p` (2018–2023 L2A reflectance × 10000) and `has_all_s2_features`;
- `input/atl03_labels_public.parquet`: 18,740 ICESat-2 ATL03 elevation labels (30 m medians of cleaned terrain photons, EGM2008 m) for DeltaDTM-void cells, with `tile_id`, `row`, `col`, `elevation_egm2008`, `photon_bins`, `X`, `Y`;
- `input/deltadtm_target_tiles/deltadtm_v1_1_native1as_<tile_id>.tif`: the 29 DeltaDTM baseline tiles (float32, NoData `-inf`), which also define the target tiles;
- `input/feature_grid_manifest.csv`: per-tile CRS, affine transform, width, height and cell counts; the authoritative grid definition;
- `input/osm_beaches_cleaned.gpkg` (beach polygons, context only) and `README.md` (column documentation).

Inspect the schemas, dtypes, keys, missing encodings, units and row counts before modelling, and verify that every key used for joining is unique. Leave the inputs unchanged. Do not use network access, any published version of this beach topography product or other reconstruction of these beaches, or any elevation data not derived from these inputs.

## Construction requirements

Implement a deterministic, reproducible construction appropriate for these data and document the choices: how labels and features are joined and filtered, which supplied columns are predictors, the regression model and any rebalancing or scaling, the hyperparameters and how they were selected, and the fixed random seed. Identifiers and grid indices (`tile_id`, `row`, `col`) and the label itself must not enter the predictors; transformations fitted to data must use only training data.

Hold out labels that are not used for fitting or tuning, and report the reconstruction's error and bias on them. Treat this as an assessment of the model against ICESat-2 labels, not as proof of accuracy against the true surface. Avoid selecting the model on the held-out labels.

Compose each target tile as follows: DeltaDTM-valid beach cells carry the DeltaDTM value unchanged; DeltaDTM-void beach cells carry the reconstructed elevation; all other pixels are NoData. Do not clip or discard predictions to hide failure; diagnose implausible values instead.

## Required product

Produce, in the run's output directory:

1. `<tile_id>.tif` for each of the 29 target tiles (for example `NZTM_10km_1410000_4910000.tif`): single-band float32 GeoTIFF, EPSG:4326, affine transform, width and height exactly equal to that tile's row in `feature_grid_manifest.csv`, NoData `-9999`, EGM2008 elevation in metres written only on the beach cells listed in that tile's `features_cells` table. Every non-beach pixel is NoData; every beach cell with complete features carries a finite value.
2. `run_report.json`, a JSON object with at least `seed` (integer), `model` (short description), `features` (list of predictor columns), `n_train` (label rows used for fitting), `n_predict` (void cells predicted), `per_tile_filled` (tile id → number of void cells filled) and `notes`.

A representative map of one reconstructed tile may be supplied as a supporting figure; its size and layout are not acceptance criteria.

## Quality and interpretation

Before finishing, reopen every tile and verify its grid against the manifest, its NoData discipline, that DeltaDTM-valid cells are unchanged, that every void beach cell is filled, and that values are finite and physically plausible for beaches. Report the per-tile filled counts, held-out performance and limitations.

The reconstructed intertidal elevations are model estimates conditioned on ICESat-2 labels and multi-year Sentinel-2 composites; they represent a time-composite surface for 2018–2023, not a survey of a particular date, and their accuracy outside the sampled beaches is not established by this construction.
