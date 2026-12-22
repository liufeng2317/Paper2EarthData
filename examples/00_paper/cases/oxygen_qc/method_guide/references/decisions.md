# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## disable-unavailable-spatial-checks (step construct; high sensitivity)

- Choice: Set qc_1, qc_8, and qc_9 to zero.
- Alternatives: Invent replacement bathymetry or climatological thresholds; Retrieve data from the network
- Why: GEBCO bathymetry and the paper's gridded local oxygen and gradient fences are absent; task rules require disabling only affected checks and forbid replacement inputs.

## collection-is-argo (step construct; high sensitivity)

- Choice: Use the paper's Argo thresholds for qc_5, qc_6, and qc_10.
- Alternatives: Infer instrument type from record identifiers; Disable instrument-specific checks
- Why: The supplied bounded source is explicitly described as paired core and BGC-Argo profiles; this is a collection-level property, not an identity-derived label.

## threshold-interpolation (step construct; low sensitivity)

- Choice: Linearly interpolate tabulated thresholds and never extrapolate.
- Alternatives: Nearest-neighbor lookup; Clamp outside the published support
- Why: Tables are regular 1 m or 1 degree sampled curves; linear interpolation respects their continuous physical coordinates without extending supported ranges.

## solubility-units (step construct; medium sensitivity)

- Choice: Use the Garcia-Gordon coefficient form returning oxygen saturation in umol kg-1.
- Alternatives: Use ml L-1 without conversion; Disable the solubility check
- Why: This standard oceanographic form consumes reported temperature and salinity and directly matches the observation and percent-threshold units described in section 3.3.

## multiple-extrema-curve (step construct; medium sensitivity)

- Choice: Compare ranked successive local-extremum magnitudes with the transcribed Argo Figure 7d threshold curve and flag the whole profile.
- Alternatives: Use an unsupported scalar threshold; Treat every local extremum as an observation failure
- Why: This operationalizes the figure's two-dimensional number-versus-magnitude boundary and its profile-shape interpretation.

## missing-oxygen (step construct; low sensitivity)

- Choice: Treat missing/nonfinite oxygen as a qc_2 gross-range failure and do not impute any variable.
- Alternatives: Leave a missing oxygen row with all enabled bad-mask components zero; Impute oxygen
- Why: This guarantees missing oxygen is never classified as usable while retaining the source level and exact key.

