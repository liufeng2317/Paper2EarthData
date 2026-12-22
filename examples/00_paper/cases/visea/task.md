# VISEA Near-Real-Time Daily Evapotranspiration Product

## Objective

Construct one daily terrestrial evapotranspiration (ET) estimate for each of the 68 supplied global sites on 2014-09-15. This is a bounded, tower-sampled task, not a global gridded reconstruction: the product is a two-source (vegetation plus exposed-soil) energy-balance ET estimate.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source Data

Use only these two production inputs:

```text
input/visea_public_inputs.nc
input/site_metadata.csv
```

`visea_public_inputs.nc` contains 45 context days of MODIS Collection 6.1 state on a 10x10 native 0.05-degree neighbourhood around each site and 24 target-day ERA5-Land shortwave-radiation values.

`site_metadata.csv` defines the ordered 68 site identifiers, coordinates, and public IGBP labels. `land_cover_igbp` in `visea_public_inputs.nc` uses the MCD12C1 IGBP code table: `0` is water bodies, `1`–`16` are the IGBP land classes (`11` permanent wetlands, `12` croplands, `13` urban and built-up, `14` cropland/natural vegetation mosaic, `15` snow and ice, `16` barren), `-1` is fill; there is no code `17`.

Treat both inputs and their parent benchmark directory as read-only. Do not access the case's `reference/`, `expert_product/`, `results/`, evaluator files, hidden support data, or previous runs. Do not use the network or introduce another ET or meteorological product. The configured knowledge graph may support planning, but it is not a production-data source and cannot override this request's source boundary or scientific definition.

Do not use target-day MODIS observations. Update the carried MODIS state only from 2014-08-01 through 2014-09-14, then estimate ET for 2014-09-15.

## Scientific Construction

Implement and document a deterministic two-source energy-balance parameterization for daily ET. Follow the article for every modelling choice it specifies — vegetation-fraction formulation, endmember or temperature-limit selection from the neighbourhood observations, temperature-curve construction, resistances and stomatal behaviour, radiation components, land-cover treatment, and unit conversions; choices it leaves open are yours to construct from the supplied variables' semantics and established land-surface physics. Inspect source units and missingness before calculation, and record every constant, threshold, and fallback rule you adopt with its physical justification.

Keep temporal state and fallback operations independent by site and pixel; never transfer values between sites. Where more than one physically plausible configuration exists, define the compared set before evaluation and select deterministically using only public-input diagnostics such as finite coverage, energy closure, evaporative-fraction bounds, spatial non-degeneracy, land-cover consistency, and sensitivity stability. Do not hard-code site ET values or tune against external scores.

## Selection and Quality Rules

- Preserve the exact site order from `site_metadata.csv` (68 sites in the supplied input).
- Produce one finite ET value in `[0,15] mm d-1` for every site.
- Keep MODIS temporal state, pixel fallbacks, and energy accumulators isolated by site.
- Confirm non-degenerate variation across sites and physically plausible differences among public IGBP groups.
- Record source-variable coverage, fallback counts, the constants you adopted, any compared configurations, the selection rationale, and final range/mean/standard deviation in validation evidence.
- Validate the completed NetCDF product and source lineage, rather than relying only on declarations in generated code.

## Expected Outputs

Produce these scientific artifacts:

1. `visea_et.nc`
2. `representative_et.png`

DataAgent manages generated code, runtime provenance, validation evidence, reports, and release packaging separately; do not create duplicate scientific stages solely to produce those framework records.

### Daily ET Product

`visea_et.nc` must be NetCDF4 and contain:

- dimensions `time=1` and `site` equal to the number of sites in `site_metadata.csv` (68 for the supplied input);
- `et(time,site)` as floating point with units `mm d-1`;
- time value `2014-09-15`;
- `site_id(site)`, `igbp(site)`, `latitude(site)`, and `longitude(site)` copied in exact source order;
- latitude units `degrees_north` and longitude units `degrees_east`;
- global attributes `task_id="hydrology/visea_nrt_et_v03"`, `target_date="2014-09-15"`, a concise non-empty `method`, and `validation_fidelity="reconstructed"`.

### Representative Figure

Create one decodable, clearly readable PNG for human scientific plausibility review. Use a reasonable canvas size and DPI; fixed pixel dimensions and pixel-level similarity are not scientific requirements.

The main panel should show the 68 sites positioned by longitude and latitude, with markers coloured by predicted ET on a fixed linear 0-15 `viridis` scale. Include geographic context, a labelled colour bar, the target date, and site count. Include a compact secondary view comparing ET distributions among public IGBP groups.

## Interpretation Boundary

These are model-derived one-day site estimates conditional on the supplied
MODIS history, ERA5-Land forcing, land-cover classes, and documented fallback
rules. Physical range, energy closure, and spatial variation are construction
diagnostics rather than independent flux validation. Do not interpret the 68
sites as a continuous field or generalize performance beyond the target date.
