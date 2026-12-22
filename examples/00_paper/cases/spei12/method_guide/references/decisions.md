# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## water_balance (step construct_spei12; high sensitivity)

- Choice: Monthly precipitation minus monthly PET, summed over a trailing 12-month window; the first 11 months are missing.
- Alternatives: PET minus precipitation; partial leading windows; centred windows
- Why: This is the published SPEI climatic water-balance convention and preserves a causal 12-month accumulation.

## seasonal_fitting (step construct_spei12; high sensitivity)

- Choice: Fit accumulated values independently for each ending calendar month and grid cell.
- Alternatives: one fit for all months; spatially pooled fit
- Why: Calendar-month fitting removes the seasonal distribution while retaining cell-specific climate.

## distribution_estimation (step construct_spei12; high sensitivity)

- Choice: Three-parameter log-logistic distribution fitted by unbiased probability-weighted moments (L-moments).
- Alternatives: maximum-likelihood log-logistic; gamma distribution; empirical ranks
- Why: The article identifies log-logistic with robust L-moment parameter estimation; unbiased PWMs are the established SPEI implementation convention.

## tail_handling (step construct_spei12; low sensitivity)

- Choice: Clip fitted probabilities to [1e-10, 1-1e-10] before the inverse-normal transform.
- Alternatives: no clipping; rank-dependent clipping
- Why: Prevents infinite floating-point normal scores without affecting ordinary probabilities.

## missingness (step construct_spei12; high sensitivity)

- Choice: A 12-month sum is defined only when every month is finite and valid_input equals one; failed fits remain missing.
- Alternatives: fill missing inputs; shorten incomplete windows; replace failed fits with defaults
- Why: Imputation and fallback values are excluded by the product definition.

