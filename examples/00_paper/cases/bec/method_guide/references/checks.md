# How we checked the result

Checks recorded with the original dataset: `validation_evidence__all_cruise_folds_improve`, `validation_evidence__declared_schema`, `validation_evidence__finite_physical_range`, `validation_evidence__group_cv_absolute_bias_improvement`, `validation_evidence__group_cv_rmse_improvement`, `validation_evidence__prediction_variation_retained`, `validation_evidence__query_identity_and_order`.

# Data quality report

## Calibration and method

All 4,865 supplied calibration rows were usable: required fields had no missing values, calibration identifiers were unique, and no observation was removed. The natural validation groups were the two cruises `PNRA_XXVII` (2,702 rows) and `PNRA_XXXV` (2,163 rows). The baseline is the uncorrected `author_sss`; errors and biases are product minus `observed_sss_psu`.

The selected Extra Trees regression uses `author_sss`, `author_uncertainty`, `grid_latitude`, `longitude_sin`, and `longitude_cos`, with 300 fixed-seed trees and at least 30 samples per leaf. This flexible but leaf-regularised mapping captured the strong location-dependent mismatch without using identifiers. Time harmonics were excluded because the supplied prediction period includes seasonal values outside calibration support.

## Validation conclusion

Leave-one-cruise-out predictions reduce aggregate RMSE from approximately 0.747 PSU to 0.233 PSU and absolute bias from approximately 0.175 PSU to 0.031 PSU. RMSE improves separately in both held-out cruises. Machine-readable values, fold metrics, and integrity checks are in `evidence/` and `records/`.

The delivered file preserves every one of the 2,610 unique input query identifiers and their order. It has no missing or non-finite salinity values, uses `float64`, and stays within the required broad physical range without clipping.

## Limitations

Only two cruises are available, both concentrated along related Southern Ocean ship tracks and austral-season conditions. Group validation therefore tests cruise transfer but cannot establish universal circumpolar or all-season accuracy. The model returns a smoothed calibration estimate and reduces variance relative to the raw satellite field. This is a correction only for the supplied query support and should not be interpreted as in-situ truth, a replacement retrieval, or a general gridded product.
