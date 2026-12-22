# NH-SWE Kuhtai Daily Snow Water Equivalent Product

## Objective

Construct one daily snow water equivalent (SWE) estimate for every supplied Kuhtai snow-depth record. This is a bounded reconstruction of the NH-SWE method for one station and 20 complete snow years, not a reconstruction of the full Northern Hemisphere product.

## Source Data

Use only the ordinary files in this public input directory:

```text
examples/00_paper/2_reproduction/data/revision_loop/inputs/nh_swe_described
```

The production input is:

- `kuhtai_daily_input.csv.gz`: 7,305 daily rows containing date, snow-year start, snow depth, the source snow-depth quality flag, and public calibration SWE for five snow years.

The method and its parameter values are described below; no model code or parameter file is supplied.

Treat the input directory as read-only. Do not access the case's `reference/`, `expert_product/`, `results/`, evaluator files, hidden support data, previous runs, or host-side benchmark products. Do not use the network or fetch additional production data. The configured knowledge graph may support planning, but it is not a production-data source and cannot override the source boundary or scientific method described here.

## Input Semantics

The source contains two separate continuous date blocks and 20 complete snow years running from 1 September through 31 August. Process the two continuous blocks independently so model state never crosses the gap.

The supplied rows were selected at source `TIME=07:00`. The source timezone is unspecified; preserve the dates as supplied and do not reinterpret them as UTC or perform another daily aggregation.

`snow_depth_m` is snow depth in metres. Blank `calibration_swe_mm` cells are missing observations, not zero. Public calibration SWE is available only for snow years 1992–1996 and may be used for transparent, deterministic calibration under the selection rule below. Do not fabricate calibration targets for other years or treat the public observations as values for unobserved years.

## Scientific Construction

Construct SWE with the DeltaSNOW model in its regionalised form (the NH-SWE method), with a 24-hour timestep (Δt = 86,400 s) and g = 9.81 m s⁻².

### Parameters for Kühtai

| Symbol | Meaning | Value |
| --- | --- | --- |
| ρ₀ (`rho_null`) | density of new snow | 108.04084136389035 kg m⁻³ |
| ρ_max (`rho_max`) | maximum layer density | 380.33623035805954 kg m⁻³ |
| η₀ (`eta_null`) | snow viscosity | 8,523,356 Pa s |
| k | viscosity–density coefficient | 0.02993175 m³ kg⁻¹ |
| k_ov | overburden coefficient | 0.37856737 |
| c_ov | overburden coefficient | 0.0005104722 Pa⁻¹ |
| τ | depth-change threshold for new snow | 0.02362476 m |

ρ₀ and ρ_max are the regionalised values: ρ₀ = clip(206.71·VP_DJF + 51.547, 54, 197) with the winter (DJF) mean vapour pressure VP_DJF = 0.273299992085 kPa of the site's grid cell, and ρ_max = clip(42.82·HS̄_max + 85.82·T̄* + 324.76, 309, 580) with the mean annual peak snow depth HS̄_max = 1.4682608695652173 m (23 snow years 1991–2013) and T̄* = −0.085000000894 of the site's grid cell. The five other parameters are the published DeltaSNOW defaults.

### Model

Run the model separately on each continuous date block, day by day, from the observed depth H_obs(t); each block must start with zero depth. The snowpack is a stack of layers i = 1 … L from the bottom (i = 1) to the top (i = L), each with thickness h_i [m], water equivalent swe_i [kg m⁻² = mm] and age [days]. Modelled depth H = Σ h_i and SWE = Σ swe_i. The overburden of layer i, ŝ_i = Σ_{j ≥ i} swe_j, includes the layer itself. Numerical comparisons use a precision of 1e-10.

**Dry compaction** (today's state → the predicted state for tomorrow; mass conserved). For every layer with h_i > 0:
h_i' = h_i / (1 + ŝ_i·g·Δt/η₀ · exp(−k·swe_i/h_i)); if swe_i/h_i' > ρ_max, set h_i' = swe_i/ρ_max; swe_i' = swe_i; age +1. The predicted depth for tomorrow is H_pred = Σ h_i' and the predicted layer densities are ρ_i' = swe_i/h_i'.

Each day t is one of:

1. **No snow**, H_obs(t) = 0: all layers are removed; H = SWE = 0.
2. **First snow**, H_obs(t) > 0 and H_obs(t−1) = 0: one layer with h = H_obs(t), swe = ρ₀·H_obs(t), age 1; then dry compaction for tomorrow.
3. **Snow on both days**: Δ = H_obs(t) − H_pred(t), where H_pred(t) is today's depth predicted by yesterday's dry compaction.
   - **New snow**, Δ > τ: σ₀ = Δ·ρ₀·g. Each existing layer is compressed by the new load: ε_i = c_ov·σ₀·exp(−k_ov·ρ_i'/(ρ_max − ρ_i')), with ρ_i' the predicted densities (a predicted density within 1e-10 of ρ_max counts as ρ_max, and then ε_i = 0); h_i ← (1 − ε_i)·h_i' (masses unchanged, age +1). A new top layer is added with h = H_obs(t) − Σ h_i, swe = ρ₀·h, age 1. Then dry compaction for tomorrow.
   - **Small change**, −τ ≤ Δ ≤ τ (no mass change): today's layers are recomputed from yesterday's layers (h_i, swe_i, ŝ_i, ρ_i = swe_i/h_i) with a layer-wise corrected viscosity chosen so that today's modelled depth equals H_obs(t): x_i = Δt·g·ŝ_i·exp(−k·ρ_i), P_i = h_i/H_obs(t−1), η_i = H_obs(t)·x_i·P_i / (h_i − H_obs(t)·P_i), and today's h_i = h_i / (1 + ŝ_i·g·Δt/η_i · exp(−k·swe_i/h_i)). When the denominator h_i − H_obs(t)·P_i is zero (H_obs(t) = H_obs(t−1)), η_i is infinite and the layer keeps yesterday's thickness; η_i can be negative when the depth increases slightly, which thickens the layer. A layer of zero thickness stays at zero. Layers whose density then exceeds ρ_max are set to ρ_max; their excess mass is added to the other layers, starting with the top-most of them and going down, each up to ρ_max; mass that cannot be placed leaves as runoff (also when every layer exceeds ρ_max). Then dry compaction for tomorrow.
   - **Melt**, Δ < −τ: the layers are densified from the top down to match H_obs(t): for i = L, L−1, …, 1, if Σ_{j ≠ i} h_j + swe_i/ρ_max − H_obs(t) ≥ 1e-10, set h_i = swe_i/ρ_max and continue; otherwise set h_i = swe_i/ρ_max + |Σ_{j ≠ i} h_j + swe_i/ρ_max − H_obs(t)| and stop. If every layer is then at ρ_max (within 1e-10), all layers are scaled by H_obs(t)/Σ h (thickness and mass), and (Σ h − H_obs(t))·ρ_max leaves as runoff. Then dry compaction for tomorrow.

The daily product value is SWE(t) = Σ swe_i after the day's update, in millimetres; SWE is zero wherever H_obs(t) = 0.

Before producing the final series, create a formula-audit record mapping every state variable and update of the model described above to the implementation, including layer age, layer SWE, cumulative SWE, density, compaction, the new-snow load, the small-change recompaction, melt, runoff, and the two-block reset. Exercise short synthetic traces for zero depth, first snow, new-layer creation, dry compaction, small-change recompaction, melt, maximum-density behavior, and the date-gap reset, and check mass/state transitions against the description. A calibration run is not valid if these formula and state tests are incomplete.

First construct the fixed regionalized baseline. Then **must actually construct at least one deterministic calibration candidate** when finite public calibration SWE is available; an empty calibration stub or an unconditional `candidate = baseline` is not an acceptable attempt. Use a small, physically interpretable parameter family supported by the method (for example a documented grid for fresh-snow density `rho_null`) and perform snow-year leave-one-out fitting on 1992–1996, excluding the held-out year's observations from fitting. Record every candidate parameter, fold prediction, and fold metric.

Select the final series using a predeclared, auditable rule aligned with the case evaluation: require lower pooled and year-balanced MAE/RMSE, no increase in pooled absolute bias, a positive lower bootstrap bound for the pooled error gain, and strict improvement in all 5 held-out snow years. Also report the aggregate and majority-year summaries as secondary diagnostics so one noisy year is visible rather than hidden. If no candidate satisfies the strict rule, retain the baseline, but only after the candidate search and all fold results have been written to the evidence file. Fit the selected parameter on all public calibration years only after selection, apply it to all 7,305 rows, and state clearly whether the submitted CSV is baseline or calibrated. Hidden evaluation information must not be used for parameter selection.

## Selection and Quality Rules

- Preserve all 7,305 source dates exactly once and in their original order.
- Produce finite, non-negative SWE values in millimetres.
- Require SWE to be zero wherever supplied snow depth is zero.
- Preserve continuity of model state within each date block and prevent state leakage across the gap.
- Check that accumulation events, compaction, peak SWE, and melt behavior are physically plausible and temporally non-degenerate.
- Check implied snow density where snow depth is positive and investigate non-finite or implausible values rather than hiding them through clipping.
- Verify the final selected series is not byte-for-byte the baseline unless the documented candidate search genuinely failed the predeclared rule; report the maximum and mean difference from baseline.
- Preserve and report the distinction between reconstructed SWE and the sparse public calibration observations.
- Validate the completed scientific product against the input records and method, not against declarations made by the generated script alone.

## Expected Outputs

Produce these scientific artifacts:

1. `nh_swe_kuhtai.csv.gz`
2. `representative_swe.png`
3. `formula_audit.json`
4. `calibration_selection_evidence.json`

### Daily SWE Product

`nh_swe_kuhtai.csv.gz` must be a UTF-8 gzip-compressed CSV with exactly these columns:

```text
date,swe_mm
```

It must contain 7,305 data rows. Dates must use `YYYY-MM-DD`, remain unique, and match the source date sequence exactly. Each `swe_mm` value must be a finite, non-negative daily SWE estimate in millimetres.

### Representative Figure

Create one decodable, clearly readable PNG for human scientific plausibility review. Choose a reasonable canvas size and DPI; fixed pixel dimensions and pixel-level similarity are not scientific requirements.

Show the complete reconstructed SWE time series, overlay the public calibration SWE only where observations are finite, and make the gap between the two continuous date blocks visually clear. Label the date axis and the SWE axis with millimetre units, and distinguish reconstructed and calibration values in the legend.

### Audit Artifacts

`formula_audit.json` must contain the mapping from the described model's variables and updates to the implementation, units, synthetic-trace checks, date-gap reset check, and any known numerical edge cases. `calibration_selection_evidence.json` must contain the candidate parameter grid, all leave-one-snow-year-out fold metrics, pooled and year-balanced metrics, bootstrap gain, strict all-five-years and secondary majority-year summaries, the selected parameter, and the maximum/mean difference between the selected series and the baseline.

## Interpretation Boundary

The reconstructed SWE is conditional on the supplied snow-depth record,
DeltaSNOW implementation, regional parameters, and any publicly justified
calibration. Sparse calibration agreement is not independent validation of the
full daily series, and the result must not be generalized beyond the Kühtai
site or across the gap between the two continuous source blocks.
