# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## arrival_selection (step construct; low sensitivity)

- Choice: Use the first ObsPy TauP ak135 arrival named P
- Alternatives: Infer arrival from request URL; Use another phase branch
- Why: The processing contract names ak135 and phase P; TauP is a standard local model resource and avoids treating request boundaries as observations.

## trace_continuity (step construct; medium sensitivity)

- Choice: Process each unmerged MiniSEED trace independently
- Alternatives: Merge with gap filling; Concatenate segments
- Why: The contract prohibits gap filling and requires trace-index tie breaking; an individual trace preserves actual samples and identity.

## event_observation_counts (step construct; low sensitivity)

- Choice: Set stations and waveforms to valid selected pre-trim station measurements
- Alternatives: Count all manifest requests; Count post-trim measurements
- Why: This makes both counts directly reproducible from the released one-row-per-station table while Me_waveforms_used records the post-trim count.

## serialization (step construct; low sensitivity)

- Choice: Serialize computed floats to eight decimal places
- Alternatives: Six decimals; Full binary repr
- Why: Eight decimals retain substantially more precision than the physical reconstruction supports and permit exact bounded aggregation checks.

## quantile_label_mapping (step construct; low sensitivity)

- Choice: Map the contract label 'linear, inclusive bounds' to NumPy method='linear' and retain values equal to either bound
- Alternatives: Treat the full label as a library method
- Why: The supplied label combines the quantile interpolation method and trimming-bound comparison; NumPy exposes only the interpolation portion as its method argument.

