# How we checked the result

Checks recorded with the original dataset: `validation_evidence__block_state_boundary`, `validation_evidence__figure_decodable_png`, `validation_evidence__finite_nonnegative`, `validation_evidence__held_out_generalisation_available`, `validation_evidence__independent_formula_recalculation`, `validation_evidence__required_columns`, `validation_evidence__source_rows_and_dates_preserved`, `validation_evidence__temporal_non_degeneracy`, `validation_evidence__zero_depth_zero_swe`.

# Data quality report

## Conclusion

The delivered reconstruction passes all structural, numerical, recurrence, state-boundary, figure, and temporal-nondegeneracy checks. It is suitable as a deterministic, explicitly conditional daily SWE reconstruction for the supplied Kühtai record. It is not independent validation or a transferable station model.

## Source and structural checks

- All 7,305 source dates occur exactly once, in their original order, with the required `date,swe_mm` columns.
- Values are finite and non-negative; all 3,315 zero-depth rows have zero SWE.
- The independent validation stage recalculated every value from source depth and documented selected parameters to within the 0.0005 mm rounding tolerance.
- State is continuous on adjacent dates and explicitly reset at the single discontinuity between 2000-08-31 and 2002-09-01.
- The PNG is decodable, readable, labeled in millimetres, distinguishes reconstructed and observed values, and marks the gap.

## Calibration and physical behaviour

The predeclared candidate grid crossed seven fresh-snow densities (60–180 kg m^-3) with seven maximum densities (300–600 kg m^-3). The selected pair is 120 and 300 kg m^-3. Across 1,556 finite public calibration observations, RMSE is 19.65 mm, bias is +2.77 mm, and MAE is 12.19 mm.

Leave-one-snow-year-out RMSEs are 15.27, 25.27, 41.08, 1.09, and 21.88 mm for held-out starts 1992 through 1996, respectively. The 1994 result shows meaningful interannual uncertainty; the very low 1995 score should not be overinterpreted because that year has only 157 public observations and agreement is not independent validation.

Diagnosed positive-depth bulk density ranges from 120 to 300 kg m^-3 (median 243.18 kg m^-3); no diagnosed density lies outside the stated 50–600 kg m^-3 physical envelope. Annual peak reconstructed SWE ranges from 245.4 to 489.0 mm. There are 2,041 nonzero daily changes, and the complete figure shows seasonally coherent accumulation and melt rather than a temporally degenerate conversion.

## Limitations

- Public SWE exists only in snow years 1992–1996 and is also used for parameter selection; it is not an external test of later years.
- The two-density construction is deliberately parsimonious and does not use temperature, precipitation, or detailed layer thermodynamics because those are absent from the permitted inputs.
- Every positive measured depth increment is interpreted as fresh accumulation; measurement noise and source flag 62 are not corrected without supplied flag semantics.
- Density capacity is a physical melt-transition rule, not a post-hoc concealment of implausible density. Diagnosed density statistics and all candidate results remain visible in the construction record.
- No state or inference crosses the two-year record gap, and the product should not be generalized beyond this station.
