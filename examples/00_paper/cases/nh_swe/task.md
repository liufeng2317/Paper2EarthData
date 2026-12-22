# NH-SWE Kuhtai Daily Snow Water Equivalent Product

## Objective

Construct one daily snow water equivalent (SWE) estimate for every supplied Kuhtai snow-depth record over 20 complete snow years at one station. This is a bounded, single-station task: deriving daily SWE from the daily snow-depth record is the product.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source Data

Use only the ordinary files in this public input directory:

```text
input/input_open
```

The production inputs are:

- `kuhtai_daily_input.csv.gz`: 7,305 daily rows containing date, snow-year start, snow depth, the source snow-depth quality flag, and public calibration SWE for five snow years.
- `README.md` and `open_input_manifest.json`: source semantics, provenance, sizes, and hashes.

Treat the input directory as read-only. Do not access the case's `reference/`, `expert_product/`, `results/`, evaluator files, hidden support data, previous runs, or host-side benchmark products. Do not use the network or fetch additional production data or published SWE models. The configured knowledge graph may support planning, but it is not a production-data source and cannot override this request's source boundary or scientific definition.

## Input Semantics

The source contains two separate continuous date blocks and 20 complete snow years running from 1 September through 31 August; any state carried by your construction must never cross the gap between the blocks. The supplied rows were selected at source `TIME=07:00`; the source timezone is unspecified, so preserve the dates as supplied and do not reinterpret or re-aggregate them. `snow_depth_m` is snow depth in metres. Blank `calibration_swe_mm` cells are missing observations, not zero; public calibration SWE is available only for snow years 1992–1996. Do not fabricate calibration targets for other years or treat the public observations as values for unobserved years.

## Scientific Construction

Implement and document a deterministic construction that converts the daily snow-depth record into daily SWE. The choice of approach—empirical, statistical or process-based—and every modelling choice within it, including the representation of fresh-snow density, densification, melt, and any carried state, follow the article where it specifies them; choices it leaves open are yours to make from the variables' semantics and established snow physics. Record every constant, parameter and rule you adopt, with its physical justification.

You may use the public calibration SWE for 1992–1996 to choose or fit parameters. If you do, declare the approach and the selection rule before searching, fit only on the public calibration observations, use a held-out evaluation within those years to check generalisation, record every candidate and fold result, and state clearly which configuration the submitted series uses. Hidden evaluation information must not be used for any choice.

## Selection and Quality Rules

- Preserve all 7,305 source dates exactly once and in their original order.
- Produce finite, non-negative SWE values in millimetres, zero wherever supplied snow depth is zero.
- Keep any model state continuous within each date block and prevent state leakage across the gap.
- Check that accumulation, densification, peak SWE and melt behaviour are physically plausible and temporally non-degenerate, and investigate implausible implied densities rather than hiding them through clipping.
- Preserve and report the distinction between reconstructed SWE and the sparse public calibration observations.
- Validate the completed product against the input records and your documented construction, not against declarations made by the generated script alone.

## Expected Outputs

Produce these scientific artifacts:

1. `nh_swe_kuhtai.csv.gz`
2. `representative_swe.png`
3. `construction_record.json`

### Daily SWE Product

`nh_swe_kuhtai.csv.gz` must be a UTF-8 gzip-compressed CSV with exactly these columns:

```text
date,swe_mm
```

It must contain 7,305 data rows. Dates must use `YYYY-MM-DD`, remain unique, and match the source date sequence exactly. Each `swe_mm` value must be a finite, non-negative daily SWE estimate in millimetres.

### Representative Figure

Create one decodable, clearly readable PNG for human scientific plausibility review. Choose a reasonable canvas size and DPI; fixed pixel dimensions and pixel-level similarity are not scientific requirements. Show the complete reconstructed SWE series, overlay the public calibration SWE only where observations are finite, and make the gap between the two continuous date blocks visually clear. Label the date axis and the SWE axis with millimetre units, and distinguish reconstructed and calibration values in the legend.

### Construction Record

`construction_record.json` must document the construction you designed: the approach and its justification, every constant and parameter with units, any calibration approach with its predeclared selection rule and all candidate and fold results, the configuration of the submitted series, and the physical checks you performed.

## Interpretation Boundary

The reconstructed SWE is conditional on the supplied snow-depth record, the documented construction, and any publicly justified calibration. Sparse calibration agreement is not independent validation of the full daily series, and the result must not be generalized beyond the Kühtai site or across the gap between the two continuous source blocks.
