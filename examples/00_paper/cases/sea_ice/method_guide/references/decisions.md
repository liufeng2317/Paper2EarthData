# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## advection (step construct; medium sensitivity)

- Choice: Daily Lagrangian-style forward transport of equal-area 25 km cell concentration with bilinear conservative deposition
- Alternatives: Eulerian backward interpolation; triangular-mesh remeshing
- Why: Forward deposition conserves transported cell area before boundary loss and observation conditioning, is deterministic, and can be implemented from the supplied regular grids without importing external mesh code.

## conditioning (step construct; high sensitivity)

- Choice: Cap the advected survivor concentration at each day's valid observed SIC
- Alternatives: Cap only on target day; Renormalize all fractions
- Why: Implements article equation 9, represents melt/ridging or observation constraints, and ensures the survivor class never exceeds observed concentration.

## drift_gaps (step construct; medium sensitivity)

- Choice: Nearest-fill missing 75 km drift components, then linearly interpolate and clip edge queries
- Alternatives: Zero drift; Mask survivor concentration
- Why: Maintains deterministic motion through product gaps without silently deleting survivor mass; the limitation is disclosed.

## age (step construct; high sensitivity)

- Choice: Concentration-weighted age using transition duration for first-year ice and one-year lower bound for survivors
- Alternatives: Article integer class labels; Report only fractions
- Why: Satisfies the bounded definition: new ice is no older than the transition and survivors are at least one year old, without pretending older classes were recovered.

## mask (step construct; low sensitivity)

- Choice: SIC land and lake bits are land; other finite SIC is nominal; missing non-land SIC is invalid
- Alternatives: Treat all nonzero SIC flags as invalid; Treat lakes as nominal
- Why: Preserves usable flagged SIC retrievals while separating unavailable numeric data and non-ocean cells.

