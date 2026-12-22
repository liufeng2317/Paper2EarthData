# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## method (step construct; high sensitivity)

- Choice: Mass-conserving depth-increment bucket with density capacity
- Alternatives: Independent daily bulk-density regression; Full published ΔSNOW implementation
- Why: Preserves temporal evolution and explicitly represents fresh snow, settlement, and melt with variables and information supplied; original code/site climate parameters are outside the permitted production bundle.

## parameter_selection (step construct; high sensitivity)

- Choice: Fixed 7x7 density grid, RMSE selection, leave-one-snow-year-out check
- Alternatives: Use article Alpine defaults without local checking; Continuous numerical optimisation
- Why: Finite predeclared candidates make every searched configuration auditable and held-out behaviour explicit while remaining within published physical ranges.

## state_boundary (step construct; high sensitivity)

- Choice: Carry state on adjacent days and reset at discontinuous blocks only
- Alternatives: Reset each snow year; Carry across the two-year gap
- Why: Matches the supplied continuous blocks and prevents prohibited leakage across the gap without imposing artificial annual discontinuities.

