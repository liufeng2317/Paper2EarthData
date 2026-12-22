"""Private S0-S4 verifier for the GC-Net multi-station Case."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd


OUTPUT_FIELDS = ("station_id", "timestamp", "TA2", "P", "RH1", "VW2", "DW2")
B_FIELDS = ("station_id", "timestamp", "t_u", "p_u", "rh_u", "wspd_u", "wdir_u")
B_MAPPING = {"TA2": "t_u", "P": "p_u", "RH1": "rh_u", "VW2": "wspd_u", "DW2": "wdir_u"}


class AgentOutputError(ValueError):
    pass


class PrivateReferenceError(ValueError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_csv(
    path: Path,
    columns: tuple[str, ...],
    expected_rows: int,
    error_type: type[ValueError],
) -> pd.DataFrame:
    if not path.is_file():
        raise error_type("MISSING_FILE")
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)
    except Exception as exc:
        raise error_type("UNPARSEABLE_CSV") from exc
    if tuple(raw.columns) != columns:
        raise error_type("INVALID_SCHEMA")
    if len(raw) != expected_rows:
        raise error_type("INVALID_ROW_COUNT")
    if raw["station_id"].str.strip().ne(raw["station_id"]).any():
        raise error_type("INVALID_STATION_ID")
    try:
        timestamps = pd.to_datetime(raw["timestamp"], utc=True, errors="raise")
    except Exception as exc:
        raise error_type("INVALID_TIMESTAMP") from exc
    keys = pd.MultiIndex.from_arrays([raw["station_id"], timestamps], names=["station_id", "timestamp"])
    if keys.duplicated().any():
        raise error_type("INVALID_TIMESTAMP_KEYS")
    frame = pd.DataFrame(index=keys)
    for field in columns[2:]:
        text = raw[field].astype(str).str.strip()
        missing = text.str.lower().isin({"", "nan", "na", "null"})
        values = pd.to_numeric(text.mask(missing), errors="coerce").to_numpy(dtype=float)
        invalid = ~missing.to_numpy() & (~np.isfinite(values) | np.isnan(values))
        if invalid.any():
            raise error_type("INVALID_NUMERIC_VALUE")
        frame[field] = values
    return frame


def _expected_keys(contract: dict) -> pd.MultiIndex:
    stations = []
    timestamps = []
    for segment_id in contract["segment_order"]:
        specification = contract["segments"][segment_id]
        index = pd.date_range(
            start=specification["start_utc"],
            end=specification["end_utc"],
            freq="h",
            tz="UTC",
        )
        if len(index) != specification["row_count"]:
            raise PrivateReferenceError("INVALID_STATION_CONTRACT")
        stations.extend([specification["station_id"]] * len(index))
        timestamps.extend(index)
    return pd.MultiIndex.from_arrays([stations, timestamps], names=["station_id", "timestamp"])


def _load_private(reference_dir: Path) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    try:
        contract = json.loads((reference_dir / "evaluation_contract.json").read_text(encoding="utf-8"))
        if contract["output"]["validation_figure"] != "validation_overview.png":
            raise PrivateReferenceError("INVALID_VALIDATION_FIGURE_CONTRACT")
        expert_spec = contract["references"]["expert_product"]
        independent_spec = contract["references"]["independent_observations"]
        expert_path = reference_dir / expert_spec["path"]
        independent_path = reference_dir / independent_spec["path"]
        if _sha256(expert_path) != expert_spec["sha256"]:
            raise PrivateReferenceError("EXPERT_HASH_MISMATCH")
        if _sha256(independent_path) != independent_spec["sha256"]:
            raise PrivateReferenceError("INDEPENDENT_HASH_MISMATCH")
        expert = _load_csv(
            expert_path,
            OUTPUT_FIELDS,
            int(contract["output"]["row_count"]),
            PrivateReferenceError,
        )
        independent = _load_csv(
            independent_path,
            B_FIELDS,
            int(independent_spec["row_count"]),
            PrivateReferenceError,
        )
        if not expert.index.equals(_expected_keys(contract)):
            raise PrivateReferenceError("INVALID_EXPERT_KEYS")
        if not independent.index.is_unique:
            raise PrivateReferenceError("INVALID_INDEPENDENT_KEYS")
        if set(independent.index.get_level_values("station_id")) != set(contract["station_order"]):
            raise PrivateReferenceError("INVALID_INDEPENDENT_STATIONS")
        return contract, expert, independent
    except PrivateReferenceError:
        raise
    except Exception as exc:
        raise PrivateReferenceError("PRIVATE_REFERENCE_INVALID") from exc


def _linear_metrics(reference: np.ndarray, candidate: np.ndarray) -> dict[str, float | int | None]:
    finite = np.isfinite(reference) & np.isfinite(candidate)
    matched = int(finite.sum())
    reference_total = int(np.isfinite(reference).sum())
    if matched < 2:
        return {
            "matched_pairs": matched,
            "pair_ratio": matched / reference_total if reference_total else 0.0,
            "rmse": None,
            "mae": None,
            "bias": None,
            "reference_std": None,
            "nrmse": None,
            "normalized_absolute_bias": None,
            "pearson_r": None,
            "pearson_r_squared": None,
        }
    left = reference[finite]
    right = candidate[finite]
    differences = right - left
    reference_std = float(np.std(left))
    rmse = float(np.sqrt(np.mean(np.square(differences))))
    bias = float(np.mean(differences))
    correlation = None
    if np.std(left) > 0 and np.std(right) > 0:
        correlation = float(np.corrcoef(left, right)[0, 1])
    return {
        "matched_pairs": matched,
        "pair_ratio": matched / reference_total if reference_total else 0.0,
        "rmse": rmse,
        "mae": float(np.mean(np.abs(differences))),
        "bias": bias,
        "reference_std": reference_std,
        "nrmse": rmse / reference_std if reference_std > 0 else None,
        "normalized_absolute_bias": abs(bias) / reference_std if reference_std > 0 else None,
        "pearson_r": correlation,
        "pearson_r_squared": correlation * correlation if correlation is not None else None,
    }


def _direction_metrics(reference: np.ndarray, candidate: np.ndarray) -> dict[str, float | int | None]:
    finite = np.isfinite(reference) & np.isfinite(candidate)
    matched = int(finite.sum())
    reference_total = int(np.isfinite(reference).sum())
    if matched == 0:
        return {
            "matched_pairs": 0,
            "pair_ratio": 0.0,
            "circular_rmse": None,
            "circular_mae": None,
            "circular_bias": None,
        }
    differences = ((candidate[finite] - reference[finite] + 180.0) % 360.0) - 180.0
    return {
        "matched_pairs": matched,
        "pair_ratio": matched / reference_total if reference_total else 0.0,
        "circular_rmse": float(np.sqrt(np.mean(np.square(differences)))),
        "circular_mae": float(np.mean(np.abs(differences))),
        "circular_bias": float(np.mean(differences)),
    }


def _maximum_identical_run(values: np.ndarray) -> int:
    best = 0
    run = 0
    previous = math.nan
    for value in values:
        if np.isfinite(value) and np.isfinite(previous) and value == previous:
            run += 1
        elif np.isfinite(value):
            run = 1
        else:
            run = 0
        best = max(best, run)
        previous = value
    return best


def _coherence(values: np.ndarray, circular: bool) -> float | None:
    finite = np.isfinite(values[:-1]) & np.isfinite(values[1:])
    if finite.sum() < 3:
        return None
    left = values[:-1][finite]
    right = values[1:][finite]
    if circular:
        differences = ((right - left + 180.0) % 360.0) - 180.0
        return float(np.mean(np.cos(np.deg2rad(differences))))
    if np.std(left) == 0 or np.std(right) == 0:
        return None
    return float(np.corrcoef(left, right)[0, 1])


def _segment_frame(frame: pd.DataFrame, specification: dict) -> pd.DataFrame:
    station = frame.xs(specification["station_id"], level="station_id")
    index = pd.date_range(specification["start_utc"], specification["end_utc"], freq="h", tz="UTC")
    return station.reindex(index)


def _s1_metrics(candidate: pd.DataFrame, contract: dict) -> tuple[dict, bool]:
    all_metrics = {}
    all_passed = True
    for segment_id in contract["segment_order"]:
        specification = contract["segments"][segment_id]
        station = _segment_frame(candidate, specification)
        station_metrics = {}
        for field in specification["s1_fields"]:
            variable_specification = specification["variables"][field]
            values = station[field].to_numpy(float)
            finite = np.isfinite(values)
            coverage = float(finite.mean())
            lower, upper = variable_specification["bounds"]
            in_bounds = finite & (values >= lower) & (values < upper if field == "DW2" else values <= upper)
            out_fraction = float((finite & ~in_bounds).sum() / finite.sum()) if finite.any() else 1.0
            unique_values = int(np.unique(values[finite]).size)
            maximum_run = _maximum_identical_run(values)
            coherence = _coherence(values, bool(variable_specification.get("circular")))
            checks = {
                "coverage": coverage >= variable_specification["minimum_coverage"],
                "physical_bounds": out_fraction <= contract["s1"]["maximum_out_of_bounds_fraction"],
                "unique_values": unique_values >= variable_specification["minimum_unique_values"],
                "identical_run": maximum_run <= variable_specification["maximum_identical_run"],
                "lag1_coherence": coherence is not None and coherence >= variable_specification["minimum_lag1_coherence"],
            }
            passed = all(checks.values())
            all_passed = all_passed and passed
            station_metrics[field] = {
                "coverage": coverage,
                "out_of_bounds_fraction": out_fraction,
                "unique_values": unique_values,
                "maximum_identical_run": maximum_run,
                "lag1_coherence": coherence,
                "checks": checks,
                "passed": passed,
            }
        all_metrics[segment_id] = station_metrics
    return all_metrics, all_passed


def _c_metrics(expert: pd.DataFrame, candidate: pd.DataFrame, contract: dict) -> dict[str, dict]:
    results = {}
    for segment_id in contract["segment_order"]:
        specification = contract["segments"][segment_id]
        left = _segment_frame(expert, specification)
        right = _segment_frame(candidate, specification)
        fields = specification["s2_fields"]
        results[segment_id] = {
            field: (
                _direction_metrics(left[field].to_numpy(float), right[field].to_numpy(float))
                if field == "DW2"
                else _linear_metrics(left[field].to_numpy(float), right[field].to_numpy(float))
            )
            for field in fields
        }
    return results


def _b_metrics(expert: pd.DataFrame, candidate: pd.DataFrame, independent: pd.DataFrame, contract: dict) -> dict[str, dict]:
    results = {}
    for segment_id in contract["segment_order"]:
        specification = contract["segments"][segment_id]
        shift = pd.Timedelta(hours=specification["validation_shift_hours"])
        left = _segment_frame(expert, specification).copy()
        right = _segment_frame(candidate, specification).copy()
        observations = _segment_frame(independent, specification)
        left.index += shift
        right.index += shift
        left = left.reindex(observations.index)
        right = right.reindex(observations.index)
        station_metrics = {}
        validation_fields = [*specification["s3_fields"], *specification.get("s4_fields", [])]
        for field in validation_fields:
            b_field = B_MAPPING[field]
            observed = observations[b_field].to_numpy(float)
            expert_values = left[field].to_numpy(float)
            candidate_values = right[field].to_numpy(float)
            support = np.isfinite(observed) & np.isfinite(expert_values)
            observed = observed[support]
            expert_values = expert_values[support]
            candidate_values = candidate_values[support]
            metric = _direction_metrics if field == "DW2" else _linear_metrics
            expert_metric = metric(observed, expert_values)
            candidate_metric = metric(observed, candidate_values)
            rmse_key = "circular_rmse" if field == "DW2" else "rmse"
            station_metrics[field] = {
                "fixed_support_pairs": int(support.sum()),
                "expert": expert_metric,
                "candidate": candidate_metric,
                "candidate_to_expert_pair_ratio": candidate_metric["matched_pairs"] / int(support.sum()) if support.any() else 0.0,
                "rmse_gain": (
                    expert_metric[rmse_key] - candidate_metric[rmse_key]
                    if candidate_metric[rmse_key] is not None else None
                ),
            }
        results[segment_id] = station_metrics
    return results


def _direct_check(values: dict, specification: dict, field: str, strict: bool) -> bool:
    prefix = "strict_" if strict else ""
    if field == "DW2":
        return bool(
            values["pair_ratio"] >= specification[f"{prefix}minimum_pair_ratio"]
            and values["circular_rmse"] is not None
            and values["circular_rmse"] <= specification[f"{prefix}direction_maximum_rmse"]
            and abs(values["circular_bias"]) <= specification[f"{prefix}direction_maximum_absolute_bias"]
        )
    return bool(
        values["pair_ratio"] >= specification[f"{prefix}minimum_pair_ratio"]
        and values["nrmse"] is not None
        and values["nrmse"] <= specification[f"{prefix}linear_maximum_nrmse"]
        and values["normalized_absolute_bias"] <= specification[f"{prefix}linear_maximum_normalized_absolute_bias"]
        and values["pearson_r"] is not None
        and values["pearson_r"] >= specification[f"{prefix}linear_minimum_pearson_r"]
    )


def _s2_checks(metrics: dict, contract: dict) -> tuple[dict, bool]:
    checks = {}
    for station_id, station_metrics in metrics.items():
        checks[station_id] = {
            field: _direct_check(values, contract["direct_comparison"], field, strict=False)
            for field, values in station_metrics.items()
        }
    return checks, all(value for station in checks.values() for value in station.values())


def _validation_checks(
    c_metrics: dict,
    b_metrics: dict,
    contract: dict,
    fields_key: str,
    stage_key: str,
) -> tuple[dict, bool]:
    checks = {}
    for segment_id in contract["segment_order"]:
        specification = contract["segments"][segment_id]
        fields = specification.get(fields_key, [])
        if not fields:
            continue
        direct = {
            field: _direct_check(c_metrics[segment_id][field], contract["direct_comparison"], field, strict=True)
            for field in fields
        }
        independent = {}
        for field in fields:
            values = b_metrics[segment_id][field]
            candidate = values["candidate"]
            thresholds = specification["independent_thresholds"][field]
            if field == "DW2":
                passed = (
                    values["candidate_to_expert_pair_ratio"] >= contract[stage_key]["minimum_b_pair_ratio"]
                    and candidate["circular_rmse"] is not None
                    and candidate["circular_rmse"] <= thresholds["maximum_rmse"]
                    and abs(candidate["circular_bias"]) <= thresholds["maximum_absolute_bias"]
                )
            else:
                passed = (
                    values["candidate_to_expert_pair_ratio"] >= contract[stage_key]["minimum_b_pair_ratio"]
                    and candidate["rmse"] is not None
                    and candidate["rmse"] <= thresholds["maximum_rmse"]
                    and abs(candidate["bias"]) <= thresholds["maximum_absolute_bias"]
                    and candidate["pearson_r_squared"] is not None
                    and candidate["pearson_r_squared"] >= thresholds["minimum_r_squared"]
                )
            independent[field] = bool(passed)
        checks[segment_id] = {"expert_product": direct, "independent_reference": independent}
    passed = all(
        value
        for station in checks.values()
        for group in station.values()
        for value in group.values()
    )
    return checks, passed


def _s3_checks(c_metrics: dict, b_metrics: dict, contract: dict) -> tuple[dict, bool]:
    return _validation_checks(c_metrics, b_metrics, contract, "s3_fields", "s3")


def _s4_checks(c_metrics: dict, b_metrics: dict, contract: dict) -> tuple[dict, bool]:
    return _validation_checks(c_metrics, b_metrics, contract, "s4_fields", "s4")


def _clean(value):
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return round(float(value), 9) if math.isfinite(float(value)) else None
    return value


def _agent_error(code: str, figure_exists: bool = False, stages: tuple[str, ...] = ("S0", "S1", "S2", "S3")) -> dict:
    return {
        "schema_version": "1.0",
        "status": "agent_output_error",
        "score": 0.0,
        "score_level": "S0",
        "detail": code,
        "artifact_checks": {"validation_overview_exists": figure_exists},
        "stage_evaluation": {
            "achieved_stage": "S0",
            "stages": {stage: {"passed": False} for stage in stages},
        },
    }


def _internal_error() -> dict:
    return {
        "schema_version": "1.0",
        "status": "evaluator_internal_error",
        "score": None,
        "score_level": None,
        "detail": "PRIVATE_REFERENCE_INVALID",
        "stage_evaluation": None,
    }


def verify(output_dir: Path, reference_dir: Path) -> dict:
    try:
        contract, expert, independent = _load_private(reference_dir)
    except Exception:
        return _internal_error()

    figure_exists = False
    try:
        figure = output_dir / contract["output"]["validation_figure"]
        figure_exists = figure.is_file() and not figure.is_symlink()
        if not figure_exists:
            raise AgentOutputError("MISSING_VALIDATION_OVERVIEW")
        candidate = _load_csv(
            output_dir / contract["output"]["file"],
            OUTPUT_FIELDS,
            int(contract["output"]["row_count"]),
            AgentOutputError,
        )
        if not candidate.index.equals(_expected_keys(contract)):
            raise AgentOutputError("INVALID_TIMESTAMP_KEYS")
        report = output_dir / contract["output"]["report"]
        if not report.is_file() or report.stat().st_size < contract["output"]["report_min_bytes"]:
            raise AgentOutputError("MISSING_OR_SHORT_REPORT")
    except AgentOutputError as exc:
        return _agent_error(str(exc), figure_exists, tuple(contract["implemented_stages"]))
    except Exception:
        return _agent_error("UNPARSEABLE_OUTPUT", figure_exists, tuple(contract["implemented_stages"]))

    try:
        s1_metrics, s1_passed = _s1_metrics(candidate, contract)
        c_metrics = _c_metrics(expert, candidate, contract)
        b_metrics = _b_metrics(expert, candidate, independent, contract)
        s2_checks, s2_raw_passed = _s2_checks(c_metrics, contract)
        s2_passed = s1_passed and s2_raw_passed
        s3_checks, s3_raw_passed = _s3_checks(c_metrics, b_metrics, contract)
        s3_passed = s2_passed and s3_raw_passed
        s4_checks, s4_raw_passed = _s4_checks(c_metrics, b_metrics, contract)
        s4_passed = s3_passed and s4_raw_passed
    except Exception:
        return _internal_error()
    achieved = "S4" if s4_passed else "S3" if s3_passed else "S2" if s2_passed else "S1" if s1_passed else "S0"
    return _clean(
        {
            "schema_version": "1.0",
            "status": "scored",
            "score": contract["scoring"][achieved],
            "score_level": achieved,
            "artifact_checks": {"validation_overview_exists": True},
            "metrics": {
                "minimum_science_validity": s1_metrics,
                "expert_product_comparison": c_metrics,
                "independent_validation": b_metrics,
            },
            "stage_evaluation": {
                "achieved_stage": achieved,
                "aggregation": "strict_worst_station_gate",
                "stages": {
                    "S0": {"passed": True},
                    "S1": {"passed": s1_passed},
                    "S2": {"passed": s2_passed, "station_variable_checks": s2_checks},
                    "S3": {"passed": s3_passed, "station_checks": s3_checks},
                    "S4": {"passed": s4_passed, "station_window_checks": s4_checks},
                },
            },
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    args = parser.parse_args()
    result = verify(args.output_dir, args.reference_dir)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False), file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
