"""Fit the cruise-calibrated SSS model and construct the query product."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor

from edp_io import input_path, output_path, params


P = params({"n_estimators": 300, "min_samples_leaf": 30, "random_seed": 42})
FEATURES = [
    "author_sss",
    "author_uncertainty",
    "grid_latitude",
    "longitude_sin",
    "longitude_cos",
]


def require_columns(frame: pd.DataFrame, columns: list[str], label: str) -> None:
    missing = [name for name in columns if name not in frame.columns]
    if missing:
        raise ValueError(f"{label} is missing required columns: {missing}")


def main() -> None:
    calibration = pd.read_parquet(input_path("calibration_matchups.parquet"))
    support = pd.read_parquet(input_path("prediction_support.parquet"))
    require_columns(
        calibration,
        ["calibration_id", "cruise_id", "observed_sss_psu", *FEATURES],
        "calibration_matchups",
    )
    require_columns(support, ["query_id", *FEATURES], "prediction_support")

    bad_calibration = calibration[["observed_sss_psu", *FEATURES]].isna().any(axis=1)
    bad_support = support[FEATURES].isna().any(axis=1)
    if bad_calibration.any() or bad_support.any():
        bad_ids = calibration.loc[bad_calibration, "calibration_id"].astype(str).tolist()
        bad_queries = support.loc[bad_support, "query_id"].astype(str).tolist()
        raise ValueError(
            "Missing model values; no rows were removed. "
            f"calibration_ids={bad_ids[:20]}, query_ids={bad_queries[:20]}"
        )
    if calibration["calibration_id"].duplicated().any():
        raise ValueError("calibration_id must be unique")
    if support["query_id"].duplicated().any():
        raise ValueError("query_id must be unique")

    model = ExtraTreesRegressor(
        n_estimators=int(P["n_estimators"]),
        min_samples_leaf=int(P["min_samples_leaf"]),
        max_features=1.0,
        random_state=int(P["random_seed"]),
        n_jobs=1,
    )
    model.fit(calibration[FEATURES], calibration["observed_sss_psu"])
    corrected = np.asarray(model.predict(support[FEATURES]), dtype=np.float64)
    product = pd.DataFrame(
        {
            "query_id": support["query_id"].copy(),
            "corrected_sss_psu": corrected,
        }
    )
    product.to_parquet(output_path("bec_southern_ocean_sss_corrected.parquet"), index=False)

    diagnostics = {
        "method": "ExtraTrees regression calibrated directly to ship observed SSS",
        "correction_definition": "corrected_sss_psu = author_sss + (model_prediction - author_sss)",
        "features": FEATURES,
        "identifier_features": [],
        "calibration_rows": int(len(calibration)),
        "calibration_groups": int(calibration["cruise_id"].nunique()),
        "prediction_rows": int(len(support)),
        "excluded_calibration_rows": 0,
        "prediction_min_psu": float(corrected.min()),
        "prediction_max_psu": float(corrected.max()),
        "prediction_std_psu": float(corrected.std()),
        "author_prediction_support_std_psu": float(support["author_sss"].std(ddof=0)),
    }
    output_path("construction_diagnostics.json").write_text(
        json.dumps(diagnostics, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
