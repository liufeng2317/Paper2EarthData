# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## model_family (step construct; medium sensitivity)

- Choice: Deterministic Extra Trees regression with 30-row minimum leaves
- Alternatives: global mean correction; ridge regression; unsmoothed tree ensemble
- Why: It reduced leave-one-cruise-out RMSE and bias in both cruise folds while leaf regularisation limits local overfit.

## feature_set (step construct; medium sensitivity)

- Choice: Satellite SSS, supplied uncertainty, latitude, and cyclic longitude
- Alternatives: include identifiers; include seasonal harmonics; satellite SSS only
- Why: Identifiers are prohibited; seasonal terms were excluded because the prediction period extends outside their calibration support; the selected physical features generalised best by cruise.

