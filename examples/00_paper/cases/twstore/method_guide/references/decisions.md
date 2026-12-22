# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## model_family (step construct; medium sensitivity)

- Choice: variance-weighted deterministic ridge per regional mode
- Alternatives: unregularized linear regression; random forest; pooled regional model
- Why: Stable with 96 labels, deterministic, explicit preprocessing, and no cross-region pooling.

## temporal_validation (step construct; medium sensitivity)

- Choice: four contiguous held-out blocks with three-month exclusion gaps
- Alternatives: random row split; ungapped blocked split
- Why: Respects monthly autocorrelation and prevents preprocessing leakage.

## slr_selection (step construct; medium sensitivity)

- Choice: accept SLR-DORIS augmented model only at one-percent blocked-RMSE improvement
- Alternatives: always use SLR-DORIS; climate only; unvalidated average
- Why: Compares the requested candidates while preferring the simpler deterministic model for negligible gains.

## covariance (step construct; high sensitivity)

- Choice: independent regional-mode prediction errors
- Alternatives: independent grid cells; estimated full mode covariance
- Why: A full covariance is not supplied or estimable robustly from the short label window; mode independence permits correct shared-mode grid and global propagation.

