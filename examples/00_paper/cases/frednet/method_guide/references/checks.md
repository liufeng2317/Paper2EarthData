# How we checked the result

Checks recorded with the original dataset: `validation_evidence__date_ranges_ordered`, `validation_evidence__figures_are_readable_png`, `validation_evidence__finite_scientific_values`, `validation_evidence__method_diagnostic_invariants`, `validation_evidence__method_static_values_and_frame`, `validation_evidence__public_manifest_verification`, `validation_evidence__station_set_and_order`, `validation_evidence__uncertainties_nonnegative`.

# Data quality report

The released product passed manifest integrity, station completeness, numeric finiteness, uncertainty-sign, date-order, method-diagnostic, convergence, reference-frame and figure-readability checks. All files listed by the supplied public manifest were checked against both byte size and SHA-256 before fitting.

The output station set exactly matches `station_manifest.csv` in its stable order, with one row per station. Every component uses the same retained-day mask at a station. Counts in `method.json` reconcile with the table and with the two exclusion stages. All released fits converged within the declared iteration bound; per-component final WRMS values are finite and nonnegative.

Uncertainties are residual-scaled inverse-WLS normal-matrix standard errors for the trend under the declared deterministic model. They do not include a temporally correlated noise model, external frame uncertainty, or uncertainty in discontinuity dates. Consequently they should be interpreted as conditional fit uncertainties, not complete geophysical error budgets.

Machine-readable check records are in `evidence/`. The figures are derived in the same construction stage from the same table and fit objects used for release.
