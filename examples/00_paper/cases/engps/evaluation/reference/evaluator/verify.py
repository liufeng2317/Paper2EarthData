"""Private station-balanced evaluator wrapper for enGPS-IWV v0.4."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import evaluator_core as core


def _bootstrap_upper(values: np.ndarray, contract: dict) -> float:
    samples = int(contract["independent_bootstrap_samples"])
    seed = int(contract["independent_bootstrap_seed"])
    quantile = float(contract["independent_bootstrap_upper_quantile"])
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, len(values), size=(samples, len(values)))
    means = values[indices].mean(axis=1)
    return float(np.quantile(means, quantile, method="linear"))


def _independent_stage(
    name: str,
    candidate,
    baseline,
    support,
    value_field: str,
    reference_field: str,
    stations: list[str],
    blocks: dict[str, str],
    contract: dict,
) -> dict:
    reasons: list[str] = []
    metrics: dict = {}
    ratios_by_block: dict[str, list[float]] = {}
    station_ratios: list[float] = []
    station_gains: list[float] = []

    for station in stations:
        station_support = support[support.station == station]
        candidate_match = candidate[candidate.station == station].merge(
            station_support, on=["station", "timestamp_utc"]
        )
        baseline_match = baseline[baseline.station == station].merge(
            station_support, on=["station", "timestamp_utc"]
        )
        if (
            station_support.empty
            or len(candidate_match) != len(station_support)
            or len(baseline_match) != len(station_support)
        ):
            metrics[station] = {
                "support": len(candidate_match),
                "expected_support": len(station_support),
                "candidate_rmse": None,
                "author_rmse": None,
                "absolute_gain": None,
                "rmse_ratio": None,
            }
            reasons.append(f"{station}_{name}_FIXED_SUPPORT_FAILED")
            continue

        candidate_rmse = core._rmse(candidate_match[value_field], candidate_match[reference_field])
        baseline_rmse = core._rmse(baseline_match[value_field], baseline_match[reference_field])
        ratio = candidate_rmse / baseline_rmse if baseline_rmse > 0 else float("inf")
        gain = baseline_rmse - candidate_rmse
        finite = np.isfinite(candidate_rmse) and np.isfinite(baseline_rmse) and np.isfinite(ratio)
        metrics[station] = {
            "support": len(candidate_match),
            "expected_support": len(station_support),
            "candidate_rmse": candidate_rmse if np.isfinite(candidate_rmse) else None,
            "author_rmse": baseline_rmse if np.isfinite(baseline_rmse) else None,
            "absolute_gain": gain if np.isfinite(gain) else None,
            "rmse_ratio": ratio if np.isfinite(ratio) else None,
        }
        if not finite:
            reasons.append(f"{station}_{name}_NONFINITE_METRIC")
            continue
        station_ratios.append(float(ratio))
        station_gains.append(float(gain))
        ratios_by_block.setdefault(blocks[station], []).append(float(ratio))
        if ratio > contract["independent_catastrophic_station_ratio_max"]:
            reasons.append(f"{station}_{name}_CATASTROPHIC_REGRESSION")

    aggregate = {
        "station_count": len(station_ratios),
        "mean_rmse_ratio": None,
        "median_rmse_ratio": None,
        "mean_absolute_gain": None,
        "bootstrap_upper_mean_rmse_ratio": None,
    }
    if len(station_ratios) != len(stations):
        reasons.append(f"{name}_STATION_BALANCE_INCOMPLETE")
    else:
        ratios = np.asarray(station_ratios, dtype=float)
        gains = np.asarray(station_gains, dtype=float)
        mean_ratio = float(ratios.mean())
        mean_gain = float(gains.mean())
        upper = _bootstrap_upper(ratios, contract)
        aggregate.update(
            {
                "mean_rmse_ratio": mean_ratio,
                "median_rmse_ratio": float(np.median(ratios)),
                "mean_absolute_gain": mean_gain,
                "bootstrap_upper_mean_rmse_ratio": upper,
            }
        )
        if mean_ratio > contract["independent_station_mean_ratio_max"]:
            reasons.append(f"{name}_STATION_BALANCED_GAIN_FAILED")
        if mean_gain < contract["independent_station_mean_absolute_gain_min"]:
            reasons.append(f"{name}_ABSOLUTE_GAIN_FAILED")
        if upper >= contract["independent_bootstrap_upper_ratio_max"]:
            reasons.append(f"{name}_BOOTSTRAP_GAIN_FAILED")

    block_metrics = {}
    expected_blocks = set(blocks.values())
    for block in sorted(expected_blocks):
        ratios = ratios_by_block.get(block, [])
        mean_ratio = float(np.mean(ratios)) if ratios else None
        block_metrics[block] = {
            "station_count": len(ratios),
            "mean_rmse_ratio": mean_ratio,
        }
        if (
            len(ratios) != sum(value == block for value in blocks.values())
            or mean_ratio is None
            or not np.isfinite(mean_ratio)
            or mean_ratio > contract["independent_block_mean_ratio_max"]
        ):
            reasons.append(f"{block}_{name}_BLOCK_NONREGRESSION_FAILED")

    metrics["aggregate"] = aggregate
    metrics["blocks"] = block_metrics
    return core._stage(name, not reasons, sorted(set(reasons)), metrics)


core._independent_stage = _independent_stage


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        result = core.evaluate(arguments.output_dir.resolve(), arguments.reference_dir.resolve())
    except Exception as exc:
        result = {
            "schema_version": "1.0",
            "status": "evaluator_internal_error",
            "score": None,
            "detail": type(exc).__name__,
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
