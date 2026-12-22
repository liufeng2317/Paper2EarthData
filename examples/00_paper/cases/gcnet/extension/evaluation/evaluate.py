"""GC-Net science adapter: original numerical gates, no report/figure packaging gates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

try:  # Packaged evaluators keep the base verifier beside this file.
    import base as _base
except ModuleNotFoundError:  # Case-factory calibration imports from the project package.
    from case_factory import gcnet_multistation_verify as _base


B_MAPPING = _base.B_MAPPING
OUTPUT_FIELDS = _base.OUTPUT_FIELDS
_coherence = _base._coherence
_direction_metrics = _base._direction_metrics
_linear_metrics = _base._linear_metrics
_maximum_identical_run = _base._maximum_identical_run


def _metric(field: str, observed: np.ndarray, values: np.ndarray) -> dict:
    return _direction_metrics(observed, values) if field == "DW2" else _linear_metrics(observed, values)


def _squared_errors(observed: np.ndarray, values: np.ndarray, circular: bool) -> np.ndarray:
    differences = values - observed
    if circular:
        differences = ((differences + 180.0) % 360.0) - 180.0
    return np.square(differences)


def _bootstrap_gain_lcb(
    observed: np.ndarray,
    expert: np.ndarray,
    candidate: np.ndarray,
    labels: np.ndarray,
    *,
    circular: bool,
    samples: int,
    seed: int,
    confidence: float,
) -> float | None:
    finite = np.isfinite(observed) & np.isfinite(expert) & np.isfinite(candidate)
    observed = observed[finite]
    expert = expert[finite]
    candidate = candidate[finite]
    labels = labels[finite]
    blocks = sorted(set(labels.tolist()))
    if not blocks:
        return None
    summaries = []
    for block in blocks:
        mask = labels == block
        summaries.append(
            [
                mask.sum(),
                _squared_errors(observed[mask], expert[mask], circular).sum(),
                _squared_errors(observed[mask], candidate[mask], circular).sum(),
            ]
        )
    summaries = np.asarray(summaries, dtype=float)
    rng = np.random.default_rng(seed)
    selected = rng.integers(0, len(blocks), size=(samples, len(blocks)))
    sampled = summaries[selected].sum(axis=1)
    gains = np.sqrt(sampled[:, 1] / sampled[:, 0]) - np.sqrt(sampled[:, 2] / sampled[:, 0])
    return float(np.quantile(gains, 1.0 - confidence))


def _superiority_checks(
    stage_key: str,
    expert,
    candidate,
    independent,
    c_metrics: dict,
    contract: dict,
) -> tuple[dict, bool]:
    output = {}
    all_passed = True
    stage = contract[stage_key]
    bootstrap = stage["bootstrap"]
    for group_id, group in stage["comparison_groups"].items():
        group_checks = {}
        for field_index, field in enumerate(group["fields"]):
            observed_parts = []
            expert_parts = []
            candidate_parts = []
            label_parts = []
            segment_gains = {}
            direct_checks = {}
            fixed_support_pairs = 0
            matched_pairs = 0
            rmse_key = "circular_rmse" if field == "DW2" else "rmse"
            for segment_id in group["segments"]:
                specification = contract["segments"][segment_id]
                left = _base._segment_frame(expert, specification)
                right = _base._segment_frame(candidate, specification)
                observations = _base._segment_frame(independent, specification)
                observed = observations[B_MAPPING[field]].to_numpy(float)
                expert_values = left[field].to_numpy(float)
                candidate_values = right[field].to_numpy(float)
                support = np.isfinite(observed) & np.isfinite(expert_values)
                fixed_support_pairs += int(support.sum())
                matched_pairs += int((support & np.isfinite(candidate_values)).sum())
                observed_support = observed[support]
                expert_support = expert_values[support]
                candidate_support = candidate_values[support]
                expert_metric = _metric(field, observed_support, expert_support)
                candidate_metric = _metric(field, observed_support, candidate_support)
                segment_gains[segment_id] = (
                    None
                    if candidate_metric[rmse_key] is None
                    else expert_metric[rmse_key] - candidate_metric[rmse_key]
                )
                direct_checks[segment_id] = _base._direct_check(
                    c_metrics[segment_id][field], contract["direct_comparison"], field, strict=True
                )
                observed_parts.append(observed_support)
                expert_parts.append(expert_support)
                candidate_parts.append(candidate_support)
                label_parts.append(left.index[support].strftime("%Y-%m").to_numpy())

            observed_all = np.concatenate(observed_parts)
            expert_all = np.concatenate(expert_parts)
            candidate_all = np.concatenate(candidate_parts)
            labels_all = np.concatenate(label_parts)
            expert_metric = _metric(field, observed_all, expert_all)
            candidate_metric = _metric(field, observed_all, candidate_all)
            gain = (
                None
                if candidate_metric[rmse_key] is None
                else expert_metric[rmse_key] - candidate_metric[rmse_key]
            )
            gain_lcb = _bootstrap_gain_lcb(
                observed_all,
                expert_all,
                candidate_all,
                labels_all,
                circular=field == "DW2",
                samples=int(bootstrap["samples"]),
                seed=int(bootstrap["seed"]) + field_index,
                confidence=float(bootstrap["one_sided_confidence"]),
            )
            threshold = group["thresholds"][field]
            pair_ratio = matched_pairs / fixed_support_pairs if fixed_support_pairs else 0.0
            checks = {
                "fixed_support_coverage": pair_ratio >= stage["minimum_b_pair_ratio"],
                "strict_expert_product": all(direct_checks.values()),
                "rmse_noninferiority": candidate_metric[rmse_key] is not None
                and candidate_metric[rmse_key] <= threshold["maximum_rmse"],
                "bias_noninferiority": candidate_metric[
                    "circular_bias" if field == "DW2" else "bias"
                ]
                is not None
                and abs(candidate_metric["circular_bias" if field == "DW2" else "bias"])
                <= threshold["maximum_absolute_bias"],
                "positive_point_gain": gain is not None and gain > stage["minimum_point_gain"],
                "positive_bootstrap_gain_lcb": gain_lcb is not None
                and gain_lcb > stage["minimum_gain_lcb"],
                "positive_gain_each_segment": not stage["require_positive_gain_each_segment"]
                or all(
                    value is not None and value > stage["minimum_point_gain"]
                    for value in segment_gains.values()
                ),
            }
            if field != "DW2":
                checks["r_squared_noninferiority"] = (
                    candidate_metric["pearson_r_squared"] is not None
                    and candidate_metric["pearson_r_squared"] >= threshold["minimum_r_squared"]
                )
            passed = all(checks.values())
            all_passed = all_passed and passed
            group_checks[field] = {
                "fixed_support_pairs": fixed_support_pairs,
                "candidate_matched_pairs": matched_pairs,
                "candidate_to_fixed_support_pair_ratio": pair_ratio,
                "expert": expert_metric,
                "candidate": candidate_metric,
                "rmse_gain": gain,
                "bootstrap_gain_lcb": gain_lcb,
                "segment_rmse_gains": segment_gains,
                "direct_checks": direct_checks,
                "checks": checks,
                "passed": passed,
            }
        output[group_id] = group_checks
    return output, all_passed


def verify(output_dir: Path, reference_dir: Path) -> dict:
    output_dir = Path(output_dir)
    reference_dir = Path(reference_dir)
    try:
        contract, expert, independent = _base._load_private(reference_dir)
    except Exception:
        return _base._internal_error()

    try:
        # Scientific CSV names differ between the benchmark and the product contract.
        paths = [output_dir / name for name in ("gcnet_hourly.csv", "gcnet_multistation_hourly.csv")
                 if (output_dir / name).is_file()]
        if len(paths) != 1:
            raise _base.AgentOutputError("MISSING_OR_AMBIGUOUS_PRODUCT")
        candidate = _base._load_csv(paths[0], OUTPUT_FIELDS,
                                   int(contract["output"]["row_count"]), _base.AgentOutputError)
        if not candidate.index.equals(_base._expected_keys(contract)):
            raise _base.AgentOutputError("INVALID_TIMESTAMP_KEYS")
    except _base.AgentOutputError as exc:
        return _base._agent_error(str(exc), False, tuple(contract["implemented_stages"]))
    except Exception:
        return _base._agent_error("UNPARSEABLE_OUTPUT", False, tuple(contract["implemented_stages"]))

    try:
        s1_metrics, s1_passed = _base._s1_metrics(candidate, contract)
        c_metrics = _base._c_metrics(expert, candidate, contract)
        b_metrics = _base._b_metrics(expert, candidate, independent, contract)
        s2_checks, s2_raw_passed = _base._s2_checks(c_metrics, contract)
        s2_passed = s1_passed and s2_raw_passed
        s3_checks, s3_raw_passed = _base._s3_checks(c_metrics, b_metrics, contract)
        s3_passed = s2_passed and s3_raw_passed
        s4_checks, s4_raw_passed = _superiority_checks(
            "s4", expert, candidate, independent, c_metrics, contract
        )
        s4_passed = s3_passed and s4_raw_passed
        s5_checks, s5_raw_passed = _superiority_checks(
            "s5", expert, candidate, independent, c_metrics, contract
        )
        s5_passed = s4_passed and s5_raw_passed
    except Exception:
        return _base._internal_error()

    achieved = (
        "S5"
        if s5_passed
        else "S4"
        if s4_passed
        else "S3"
        if s3_passed
        else "S2"
        if s2_passed
        else "S1"
        if s1_passed
        else "S0"
    )
    return _base._clean(
        {
            "schema_version": "1.0",
            "status": "scored",
            "score": contract["scoring"][achieved],
            "score_level": achieved,
            "evaluation_version": "gcnet_science_v1",
            "artifact_checks": {"scientific_csv_valid": True},
            "metrics": {
                "minimum_science_validity": s1_metrics,
                "expert_product_comparison": c_metrics,
                "independent_validation": b_metrics,
                "s4_superiority": s4_checks,
                "s5_superiority": s5_checks,
            },
            "stage_evaluation": {
                "achieved_stage": achieved,
                "aggregation": "strict_worst_station_gate",
                "stages": {
                    "S0": {"passed": True},
                    "S1": {"passed": s1_passed},
                    "S2": {"passed": s2_passed, "station_variable_checks": s2_checks},
                    "S3": {"passed": s3_passed, "station_checks": s3_checks},
                    "S4": {"passed": s4_passed, "comparison_group_checks": s4_checks},
                    "S5": {"passed": s5_passed, "comparison_group_checks": s5_checks},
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
    encoded = json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False)
    print(encoded, file=sys.stderr)
    print(encoded)


if __name__ == "__main__":
    main()
