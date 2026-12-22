"""Validate product integrity and leave-one-cruise-out generalisation."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.model_selection import LeaveOneGroupOut

from edp_io import input_path, output_path, params, upstream_path


P = params({"n_estimators": 300, "min_samples_leaf": 30, "random_seed": 42})
FEATURES = [
    "author_sss",
    "author_uncertainty",
    "grid_latitude",
    "longitude_sin",
    "longitude_cos",
]


def record(check: str, anchor_type: str, metric: str, value, threshold, passed: bool,
           notes: str, independent: bool = True) -> dict:
    return {
        "schema_version": "evidence/v1",
        "stage": "validate",
        "check": check,
        "anchor_type": anchor_type,
        "metric": metric,
        "value": value,
        "threshold": threshold,
        "status": "passed" if passed else "failed",
        "inputs": ["calibration_matchups.parquet", "prediction_support.parquet"],
        "independent_of_construction": independent,
        "notes": notes,
    }


def model() -> ExtraTreesRegressor:
    return ExtraTreesRegressor(
        n_estimators=int(P["n_estimators"]),
        min_samples_leaf=int(P["min_samples_leaf"]),
        max_features=1.0,
        random_state=int(P["random_seed"]),
        n_jobs=1,
    )


def main() -> None:
    calibration = pd.read_parquet(input_path("calibration_matchups.parquet"))
    support = pd.read_parquet(input_path("prediction_support.parquet"))
    product = pd.read_parquet(
        upstream_path("construct", "bec_southern_ocean_sss_corrected.parquet")
    )
    evidence: list[dict] = []

    expected_columns = ["query_id", "corrected_sss_psu"]
    schema_ok = (
        list(product.columns) == expected_columns
        and product["corrected_sss_psu"].dtype == np.dtype("float64")
    )
    evidence.append(record(
        "declared_schema", "internal", "columns_and_float64", schema_ok, True, schema_ok,
        "Exactly query_id and corrected_sss_psu in order; correction is float64.", False,
    ))
    ids_ok = (
        len(product) == len(support)
        and not product["query_id"].duplicated().any()
        and product["query_id"].astype(str).tolist() == support["query_id"].astype(str).tolist()
    )
    evidence.append(record(
        "query_identity_and_order", "internal", "all_input_queries_preserved", ids_ok, True,
        ids_ok, "Row count, uniqueness, identity, and source order are checked.", False,
    ))
    values = product["corrected_sss_psu"].to_numpy(dtype=float)
    physical_ok = bool(np.isfinite(values).all() and (values >= 20).all() and (values <= 40).all())
    evidence.append(record(
        "finite_physical_range", "formula", "finite_and_within_20_40_psu", physical_ok, True,
        physical_ok, "No post-prediction clipping is used.", False,
    ))

    groups = calibration["cruise_id"].astype(str).to_numpy()
    y = calibration["observed_sss_psu"].to_numpy(dtype=float)
    baseline = calibration["author_sss"].to_numpy(dtype=float)
    cv = np.empty(len(calibration), dtype=float)
    fold_metrics = []
    splitter = LeaveOneGroupOut()
    for train, test in splitter.split(calibration, y, groups):
        fitted = model().fit(calibration.iloc[train][FEATURES], y[train])
        cv[test] = fitted.predict(calibration.iloc[test][FEATURES])
        base_rmse = float(np.sqrt(np.mean((baseline[test] - y[test]) ** 2)))
        corr_rmse = float(np.sqrt(np.mean((cv[test] - y[test]) ** 2)))
        fold_metrics.append({
            "held_out_group": str(groups[test][0]),
            "n": int(len(test)),
            "baseline_rmse_psu": base_rmse,
            "corrected_rmse_psu": corr_rmse,
            "baseline_bias_psu": float(np.mean(baseline[test] - y[test])),
            "corrected_bias_psu": float(np.mean(cv[test] - y[test])),
        })
    base_error = baseline - y
    cv_error = cv - y
    base_rmse = float(np.sqrt(np.mean(base_error ** 2)))
    corr_rmse = float(np.sqrt(np.mean(cv_error ** 2)))
    base_bias = float(np.mean(base_error))
    corr_bias = float(np.mean(cv_error))
    evidence.append(record(
        "group_cv_rmse_improvement", "observation", "leave_one_cruise_out_rmse_psu",
        corr_rmse, base_rmse, corr_rmse < base_rmse,
        "Held-out cruises are never used to fit their predictions.", True,
    ))
    evidence.append(record(
        "group_cv_absolute_bias_improvement", "observation", "absolute_bias_psu",
        abs(corr_bias), abs(base_bias), abs(corr_bias) < abs(base_bias),
        "Bias is satellite/corrected minus ship observation.", True,
    ))
    improved_folds = sum(x["corrected_rmse_psu"] < x["baseline_rmse_psu"] for x in fold_metrics)
    evidence.append(record(
        "all_cruise_folds_improve", "observation", "improved_cruise_folds", improved_folds,
        len(fold_metrics), improved_folds == len(fold_metrics),
        "Guards against an aggregate gain caused by only one cruise.", True,
    ))
    variation_ratio = float(np.std(values) / np.std(support["author_sss"].to_numpy(dtype=float)))
    evidence.append(record(
        "prediction_variation_retained", "internal", "corrected_to_author_standard_deviation_ratio",
        variation_ratio, {"minimum": 0.05}, variation_ratio >= 0.05,
        "A low floor detects a collapsed constant prediction; lower variance is expected from calibration.", False,
    ))

    report = {
        "validation_design": "Leave one cruise out; two natural cruise groups",
        "baseline_definition": "uncorrected author_sss",
        "error_definition": "product minus observed_sss_psu",
        "baseline_rmse_psu": base_rmse,
        "corrected_rmse_psu": corr_rmse,
        "baseline_bias_psu": base_bias,
        "corrected_bias_psu": corr_bias,
        "baseline_mae_psu": float(np.mean(np.abs(base_error))),
        "corrected_mae_psu": float(np.mean(np.abs(cv_error))),
        "folds": fold_metrics,
        "product_min_psu": float(values.min()),
        "product_max_psu": float(values.max()),
        "product_std_psu": float(values.std()),
        "variation_ratio": variation_ratio,
    }
    output_path("validation_evidence.json").write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
    )
    output_path("validation_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
