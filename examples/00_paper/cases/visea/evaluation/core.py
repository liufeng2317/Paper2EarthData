from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import xarray as xr

TASK_ID = "hydrology/visea_nrt_et_v03"
EVALUATION_VERSION = "visea_science_v3"


def _level(passed: bool, checks: dict) -> dict:
    return {"passed": bool(passed), "checks": checks}


def _result(score: float, levels: dict, metrics: dict, reasons: list[str]) -> dict:
    return {"schema_version": "1.0", "evaluation_version": EVALUATION_VERSION, "status": "completed", "task_id": TASK_ID, "score": float(score), "achieved_level": f"S{int(round(score * 5))}", "levels": levels, "metrics": metrics, "reason_codes": reasons}


def _failed_structure(detail: str) -> dict:
    levels = {name: _level(False, {"detail": detail}) for name in ("0.2", "0.4", "0.6", "0.8", "1.0")}
    return _result(0.0, levels, {}, ["STRUCTURE_FAILED"])


def _metric(candidate: np.ndarray, truth: np.ndarray) -> dict:
    error = candidate - truth
    return {"rmse": float(np.sqrt(np.mean(error ** 2))), "mae": float(np.mean(np.abs(error))), "bias": float(np.mean(error))}


def evaluate(output_dir: str | Path, reference_dir: str | Path) -> dict:
    output = Path(output_dir)
    reference = Path(reference_dir)
    try:
        thresholds = json.loads((reference / "thresholds.json").read_text(encoding="utf-8"))
        support = json.loads((reference / "fixed_support.json").read_text(encoding="utf-8"))
        with xr.open_dataset(reference / "independent_observations.nc") as source:
            truth = np.asarray(source["et_observed"].values[0], dtype=np.float64)
            keys = np.asarray(source["site_id"].values).astype(str)
            latitude = np.asarray(source["latitude"].values, dtype=np.float64)
            longitude = np.asarray(source["longitude"].values, dtype=np.float64)
            igbp = np.asarray(source["igbp"].values).astype(str)
    except Exception:
        return {"schema_version": "1.0", "status": "evaluator_internal_error", "task_id": TASK_ID, "score": None, "detail": "PRIVATE_PACKAGE_INVALID"}
    try:
        if not output.is_dir():
            return _failed_structure("OUTPUT_DIRECTORY_MISSING")
        with xr.open_dataset(output / "visea_et.nc") as data:
            if dict(data.sizes) != {"time": 1, "site": 68} or not {"et", "site_id", "igbp", "latitude", "longitude"}.issubset(data.variables):
                return _failed_structure("NETCDF_SCHEMA_FAILED")
            if list(data["et"].dims) != ["time", "site"] or str(data["et"].attrs.get("units")) != "mm d-1":
                return _failed_structure("ET_SCHEMA_FAILED")
            if np.asarray(data["time"].values).astype("datetime64[D]").tolist() != [np.datetime64("2014-09-15")]:
                return _failed_structure("TIME_FAILED")
            if not np.array_equal(np.asarray(data["site_id"].values).astype(str), keys) or not np.array_equal(np.asarray(data["igbp"].values).astype(str), igbp):
                return _failed_structure("SITE_KEYS_FAILED")
            if not np.allclose(data["latitude"].values, latitude, atol=1e-10, rtol=0) or not np.allclose(data["longitude"].values, longitude, atol=1e-10, rtol=0):
                return _failed_structure("COORDINATES_FAILED")
            if data["latitude"].attrs.get("units") != "degrees_north" or data["longitude"].attrs.get("units") != "degrees_east":
                return _failed_structure("COORDINATE_UNITS_FAILED")
            # No input-checksum attribute is required (the task does not ask for one);
            # version labels and descriptive text are not scientific performance gates.
            candidate = np.asarray(data["et"].values[0], dtype=np.float64)
    except Exception as error:
        return _failed_structure(type(error).__name__)

    levels = {"0.2": _level(True, {"schema": True, "keys": True, "coordinates": True})}
    finite = candidate[np.isfinite(candidate)]
    physical_checks = {
        "finite_68": bool(np.isfinite(candidate).sum() == 68),
        "range_0_15": bool(np.isfinite(candidate).all() and np.all((candidate >= 0) & (candidate <= 15))),
        "standard_deviation": float(np.std(finite)) if finite.size else None,
        "rounded_unique": int(np.unique(np.round(finite, 4)).size),
        "interdecile_range": float(np.percentile(finite, 90) - np.percentile(finite, 10)) if finite.size else None,
    }
    pass04 = physical_checks["finite_68"] and physical_checks["range_0_15"] and physical_checks["standard_deviation"] >= thresholds["physical"]["minimum_standard_deviation"] and physical_checks["rounded_unique"] >= thresholds["physical"]["minimum_rounded_unique"] and physical_checks["interdecile_range"] >= thresholds["physical"]["minimum_interdecile_range"]
    levels["0.4"] = _level(pass04, physical_checks)
    if not pass04:
        for name in ("0.6", "0.8", "1.0"):
            levels[name] = _level(False, {"blocked_by": "0.4"})
        return _result(0.2, levels, {}, ["STRUCTURE_PASSED", "PHYSICAL_QC_FAILED"])

    aggregate = _metric(candidate, truth)
    author = thresholds["author_aggregate"]
    pass06 = aggregate["mae"] <= author["mae"] + thresholds["author_mae_tolerance_mm_d"] + thresholds["noninferiority_tolerance"]
    levels["0.6"] = _level(pass06, {"candidate": aggregate, "author": author, "criterion": "candidate MAE <= author MAE + tolerance; RMSE diagnostic at 0.6", "mae_tolerance_mm_d": thresholds["author_mae_tolerance_mm_d"]})
    if not pass06:
        levels["0.8"] = _level(False, {"blocked_by": "0.6"})
        levels["1.0"] = _level(False, {"blocked_by": "0.6"})
        return _result(0.4, levels, {"aggregate": aggregate}, ["PHYSICAL_QC_PASSED", "AUTHOR_MAE_PROXIMITY_FAILED"])

    gains = {"rmse": author["rmse"] - aggregate["rmse"], "mae": author["mae"] - aggregate["mae"]}
    pass08 = gains["rmse"] >= thresholds["aggregate_gain"]["rmse_min"] and gains["mae"] >= thresholds["aggregate_gain"]["mae_min"]
    levels["0.8"] = _level(pass08, {"candidate": aggregate, "author": author, "gain": gains, "required_gain": thresholds["aggregate_gain"]})
    if not pass08:
        levels["1.0"] = _level(False, {"blocked_by": "0.8"})
        return _result(0.6, levels, {"aggregate": aggregate}, ["AUTHOR_LEVEL_PASSED", "AGGREGATE_GAIN_FAILED"])

    index = {site: position for position, site in enumerate(keys)}
    checks = {}
    for family in ("macro_igbp_blocks", "geographic_transfer_blocks"):
        for name, block_keys in support[family].items():
            positions = [index[key] for key in block_keys]
            block_candidate = _metric(candidate[positions], truth[positions])
            block_author = thresholds["author_blocks"][family][name]
            block_gains = {"rmse": block_author["rmse"] - block_candidate["rmse"], "mae": block_author["mae"] - block_candidate["mae"]}
            passed = block_gains["rmse"] >= thresholds["block_gain_min"] and block_gains["mae"] >= thresholds["block_gain_min"]
            checks[f"{family}:{name}"] = {"passed": bool(passed), "count": len(positions), "candidate": block_candidate, "author": block_author, "gain": block_gains}
    pass10 = all(item["passed"] for item in checks.values())
    levels["1.0"] = _level(pass10, {"block_gain_min": thresholds["block_gain_min"], "blocks": checks})
    score = 1.0 if pass10 else 0.8
    reasons = ["AGGREGATE_GAIN_PASSED", "ALL_TRANSFER_BLOCKS_PASSED" if pass10 else "TRANSFER_BLOCK_GAIN_FAILED"]
    return _result(score, levels, {"aggregate": aggregate}, reasons)
