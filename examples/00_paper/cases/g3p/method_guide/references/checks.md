# How we checked the result

Checks recorded with the original dataset: `validation_evidence__finite_output_on_mask`, `validation_evidence__in_situ_brazil`, `validation_evidence__in_situ_france`, `validation_evidence__in_situ_united_states`, `validation_evidence__official_product_reproduction_diagnostic`.

# Data quality report

## Conclusion

The workflow completed successfully and produced a scientifically consistent, reproducible water-balance residual. No evidence check failed. The output is suitable as a G3P-comparable reconstruction, subject to the lineage and in-situ limitations below.

## Input and harmonization checks

- TWS and SWS contain 225 observed months; SWE, RZSM, and glacier contain all 258 calendar months from 2002-04 through 2023-09.
- All storage and standard-uncertainty variables use mm and share a 360 × 720, 0.5° grid.
- Calendar is proleptic Gregorian. Matching uses calendar year and month rather than raw day offsets.
- The land mask has the same longitudes but opposite latitude order; it is explicitly reversed by coordinate.
- The strict majority-land condition leaves 59,018 valid cells per observed month.
- Output finite support agrees with the official product support for all compared months.

## Official-product reproduction diagnostic

Across 13,279,050 matched cell-months:

| Metric | Value |
|---|---:|
| Bias (reconstructed − official) | 0.0861 mm |
| Mean absolute error | 0.4495 mm |
| Root mean square error | 3.4443 mm |
| Pearson correlation | 0.998829 |

Regional time-series RMSE is 0.804 mm for the Paris Basin box, 0.00084 mm for the High Plains box, and 0.0264 mm for the Guarani proxy box. The spatial bias and RMSE fields are in `figures/official_spatial_difference_maps.png`; monthly and regional values are retained in the validation CSV.

Because construction components and the official target share G3P lineage, these statistics diagnose reproduction only. They are not evidence of independent global groundwater accuracy, and no construction choice was tuned against them.

## Bounded independent observations

| Region | Inspected | Usable | Matched months | Pearson r |
|---|---:|---:|---:|---:|
| Brazil | 12 | 12 | 116 | 0.652 |
| France | 12 | 10 | 225 | 0.443 |
| United States | 12 | 5 | 221 | 0.685 |

Candidates were selected deterministically from metadata by groundwater-level availability and overlap, capped at 12 per country. Only water depth from ground/top of well or water-level elevation was admitted. Depth was sign-inverted so positive changes imply higher water level; units were converted to metres, daily/submonthly readings were averaged monthly, and series were standardized before correlation.

The checks are independent of gridded construction but deliberately bounded. They do not convert head to storage, use aquifer storage coefficients, reproduce the article's aquifer selection, or establish global accuracy. The evidence JSON files preserve availability and interpretation status.

## Reproducibility checks

- Contract JSON files validate against the supplied schemas.
- `workflow/run.py` and `workflow/stages/edp_io.py` are byte-identical copies of the contract helpers.
- A shipped 4-month, 12 × 16-cell sample run passes exactly against expected data outputs.
- A full workflow run completed with both construction and evidence stages successful.
