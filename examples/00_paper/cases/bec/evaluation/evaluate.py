"""Private cumulative evaluator for BEC Southern Ocean SSS v0.3."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
PRODUCT_COLUMNS = ["query_id", "corrected_sss_psu"]


class EvaluatorIntegrityError(RuntimeError):
    pass


class AgentOutputError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _key_hash(values: np.ndarray) -> str:
    return hashlib.sha256("".join(f"{value}\n" for value in values).encode("ascii")).hexdigest()


def _metrics(truth: np.ndarray, prediction: np.ndarray) -> dict:
    error = prediction - truth
    return {
        "n": int(len(error)),
        "mse_psu2": float(np.mean(error**2)),
        "rmse_psu": float(np.sqrt(np.mean(error**2))),
        "mae_psu": float(np.mean(np.abs(error))),
        "bias_psu": float(np.mean(error)),
    }


def _compact_bootstrap(result: dict) -> dict:
    """Keep score-relevant aggregate uncertainty, omit per-epoch diagnostics."""
    return {
        key: value
        for key, value in result.items()
        if key != "per_epoch"
    }


def _check_outputs(output_dir: Path, contract: dict) -> None:
    if not output_dir.is_dir():
        raise AgentOutputError("OUTPUT_DIRECTORY_MISSING")
    product = output_dir / "product.parquet"
    if not product.is_file() or product.is_symlink():
        raise AgentOutputError("PRODUCT_MISSING_OR_NOT_ORDINARY_FILE")


def _load_candidate(output_dir: Path, expected_ids: np.ndarray, contract: dict) -> pd.DataFrame:
    path = output_dir / "product.parquet"
    try:
        schema = pq.read_schema(path)
        if schema.names != PRODUCT_COLUMNS:
            raise AgentOutputError("PRODUCT_COLUMNS_INVALID")
        if str(schema.field("query_id").type) not in {"string", "large_string"}:
            raise AgentOutputError("QUERY_ID_DTYPE_INVALID")
        if str(schema.field("corrected_sss_psu").type) != "double":
            raise AgentOutputError("SSS_DTYPE_INVALID")
        frame = pd.read_parquet(path)
    except AgentOutputError:
        raise
    except Exception as exc:
        raise AgentOutputError("PRODUCT_UNREADABLE") from exc
    ids = frame.query_id.astype(str).to_numpy()
    if len(frame) != len(expected_ids) or not np.array_equal(ids, expected_ids):
        raise AgentOutputError("QUERY_ORDER_OR_SUPPORT_INVALID")
    values = frame.corrected_sss_psu.to_numpy(np.float64)
    lower, upper = contract["sss_valid_range_psu"]
    if not np.isfinite(values).all() or np.any(values < lower) or np.any(values > upper):
        raise AgentOutputError("SSS_VALUE_INVALID")
    if float(np.std(values)) < contract["minimum_sss_standard_deviation_psu"]:
        raise AgentOutputError("SSS_FIELD_DEGENERATE")
    return pd.DataFrame({"query_id": ids, "candidate_sss_psu": values})


def _read_private(path: Path, expected_hash: str) -> pd.DataFrame:
    if not path.is_file() or path.is_symlink() or _sha256(path) != expected_hash:
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_MISSING_OR_DRIFTED")
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_UNREADABLE") from exc


def _load_private(reference_dir: Path) -> tuple[dict, np.ndarray, pd.DataFrame, pd.DataFrame]:
    try:
        contract = json.loads((reference_dir / "evaluation_contract.json").read_text(encoding="utf-8"))
    except Exception as exc:
        raise EvaluatorIntegrityError("PRIVATE_CONTRACT_INVALID") from exc
    if contract.get("schema_version") != "1.0" or contract.get("case_id") != "ocean/bec_so_sss_bias_correction_v04":
        raise EvaluatorIntegrityError("PRIVATE_CONTRACT_INVALID")
    support_path = reference_dir / "prediction_support.parquet"
    if not support_path.is_file() or support_path.is_symlink() or _sha256(support_path) != contract["reference_sha256"]["../input/prediction_support.parquet"]:
        raise EvaluatorIntegrityError("PUBLIC_SUPPORT_MISSING_OR_DRIFTED")
    support = pd.read_parquet(support_path, columns=["query_id"])
    expected_ids = support.query_id.astype(str).to_numpy()
    if len(expected_ids) != contract["fixed_support"]["count"] or _key_hash(expected_ids) != contract["fixed_support"]["query_id_sha256"]:
        raise EvaluatorIntegrityError("PUBLIC_FIXED_SUPPORT_MISMATCH")
    if len(np.unique(expected_ids)) != len(expected_ids):
        raise EvaluatorIntegrityError("PUBLIC_FIXED_SUPPORT_DUPLICATE")
    independent = _read_private(reference_dir / "independent_tsg_reference.parquet", contract["reference_sha256"]["independent_tsg_reference.parquet"])
    author = _read_private(reference_dir / "author_product_reference.parquet", contract["reference_sha256"]["author_product_reference.parquet"])
    if list(independent.columns) != ["query_id", "observed_sss_psu", "validation_epoch", "hard_southern_boundary_proxy", "grid_latitude"]:
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_SCHEMA_INVALID")
    if list(author.columns) != ["query_id", "author_sss_psu", "c_far_boundary"]:
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_SCHEMA_INVALID")
    if len(independent) != len(expected_ids) or len(author) != len(expected_ids):
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_COUNT_INVALID")
    if independent.query_id.duplicated().any() or author.query_id.duplicated().any():
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_DUPLICATE_KEYS")
    if not np.array_equal(independent.query_id.astype(str).to_numpy(), expected_ids) or not np.array_equal(author.query_id.astype(str).to_numpy(), expected_ids):
        raise EvaluatorIntegrityError("PRIVATE_REFERENCE_SUPPORT_MISMATCH")
    if independent.validation_epoch.nunique() != contract["bootstrap"]["expected_blocks"]:
        raise EvaluatorIntegrityError("PRIVATE_BLOCK_SUPPORT_MISMATCH")
    return contract, expected_ids, independent, author


def _epoch_bootstrap(frame: pd.DataFrame, *, replicates: int, seed: int, lower_quantile: float) -> dict:
    rows = []
    per_epoch = []
    for epoch, group in frame.groupby("validation_epoch", sort=True):
        truth = group.observed_sss_psu.to_numpy(float)
        author = group.author_sss_psu.to_numpy(float)
        candidate = group.candidate_sss_psu.to_numpy(float)
        author_rmse = float(np.sqrt(np.mean((author - truth) ** 2)))
        candidate_rmse = float(np.sqrt(np.mean((candidate - truth) ** 2)))
        author_mae = float(np.mean(np.abs(author - truth)))
        candidate_mae = float(np.mean(np.abs(candidate - truth)))
        candidate_bias = float(np.mean(candidate - truth))
        per_epoch.append({"epoch": int(epoch), "n": int(len(group)), "author_rmse_psu": author_rmse, "candidate_rmse_psu": candidate_rmse, "rmse_gain_psu": author_rmse - candidate_rmse, "author_mae_psu": author_mae, "candidate_mae_psu": candidate_mae, "mae_gain_psu": author_mae - candidate_mae, "candidate_bias_psu": candidate_bias})
        rows.append((len(group), np.sum((author - truth) ** 2), np.sum((candidate - truth) ** 2), np.sum(np.abs(author - truth)), np.sum(np.abs(candidate - truth))))
    blocks = np.asarray(rows, dtype=np.float64)
    rng = np.random.default_rng(seed)
    selected = rng.integers(0, len(blocks), size=(replicates, len(blocks)))
    sampled = blocks[selected].sum(axis=1)
    rmse_gain = np.sqrt(sampled[:, 1] / sampled[:, 0]) - np.sqrt(sampled[:, 2] / sampled[:, 0])
    mae_gain = (sampled[:, 3] - sampled[:, 4]) / sampled[:, 0]
    return {
        "epoch_blocks": int(len(blocks)), "replicates": int(replicates), "seed": int(seed),
        "rmse_gain_lower_2_5pct_psu": float(np.quantile(rmse_gain, lower_quantile)),
        "rmse_gain_median_psu": float(np.quantile(rmse_gain, 0.5)),
        "mae_gain_lower_2_5pct_psu": float(np.quantile(mae_gain, lower_quantile)),
        "mae_gain_median_psu": float(np.quantile(mae_gain, 0.5)),
        "all_blocks_strictly_improve_rmse": bool(all(item["rmse_gain_psu"] > 0 for item in per_epoch)),
        "per_epoch": per_epoch,
    }


def _verdict(score: float, stages: list[dict], reason: str) -> dict:
    return {
        "schema_version": "1.0", "status": "scored", "score": score,
        "score_level": {0.2: "S1", 0.4: "S2", 0.6: "S3", 0.8: "S4", 1.0: "S5"}[score],
        "reason": reason, "stages": stages,
        "validation_limit": "Chronologically later whole-cruise holdout within one TSG observing family; latitude <= -65 is a challenge proxy, not exact ice/coast distance.",
    }


def evaluate(output_dir: Path, reference_dir: Path) -> dict:
    stages: list[dict] = []
    try:
        contract, expected_ids, independent, author = _load_private(reference_dir)
        _check_outputs(output_dir, contract)
        candidate = _load_candidate(output_dir, expected_ids, contract)
        stages.append({"stage": "S1", "passed": True, "reasons": [], "metrics": {"rows": len(candidate), "standard_deviation_psu": float(candidate.candidate_sss_psu.std(ddof=0))}})

        c_joined = author.merge(candidate, on="query_id", validate="one_to_one")
        far = c_joined[c_joined.c_far_boundary]
        far_metrics = _metrics(far.author_sss_psu.to_numpy(float), far.candidate_sss_psu.to_numpy(float))
        far_rmse = far_metrics["rmse_psu"]
        s2_pass = far_rmse <= contract["paper_scale_transfer"]["far_rmse_max_psu"]
        stages.append({"stage": "S2", "passed": s2_pass, "reasons": [] if s2_pass else ["FAR_BOUNDARY_PAPER_SCALE_TRANSFER_FAILED"], "metrics": {**far_metrics, "rmse_to_author_psu": far_rmse, "threshold_psu": contract["paper_scale_transfer"]["far_rmse_max_psu"]}})
        if not s2_pass:
            return _verdict(0.2, stages, "S2_FAR_BOUNDARY_TRANSFER_FAILED")

        all_metrics = _metrics(c_joined.author_sss_psu.to_numpy(float), c_joined.candidate_sss_psu.to_numpy(float))
        all_c_rmse = all_metrics["rmse_psu"]
        s3_pass = all_c_rmse <= contract["paper_scale_transfer"]["all_rmse_max_psu"]
        stages.append({"stage": "S3", "passed": s3_pass, "reasons": [] if s3_pass else ["ALL_SUPPORT_AUTHOR_LEVEL_FAILED"], "metrics": {**all_metrics, "rmse_to_author_psu": all_c_rmse, "threshold_psu": contract["paper_scale_transfer"]["all_rmse_max_psu"]}})
        if not s3_pass:
            return _verdict(0.4, stages, "S3_ALL_SUPPORT_AUTHOR_LEVEL_FAILED")

        holdout = independent.merge(author[["query_id", "author_sss_psu"]], on="query_id", validate="one_to_one").merge(candidate, on="query_id", validate="one_to_one")
        truth = holdout.observed_sss_psu.to_numpy(float)
        author_values = holdout.author_sss_psu.to_numpy(float)
        candidate_values = holdout.candidate_sss_psu.to_numpy(float)
        author_metrics = _metrics(truth, author_values)
        candidate_metrics = _metrics(truth, candidate_values)
        overall_bootstrap = _epoch_bootstrap(holdout, replicates=contract["bootstrap"]["replicates"], seed=contract["bootstrap"]["overall_seed"], lower_quantile=contract["bootstrap"]["lower_quantile"])
        # S4 measures robust whole-cruise improvement. A single noisy epoch
        # should not veto an otherwise significant result, so require strict
        # RMSE and MAE improvement in all but one epoch. The per-epoch bias
        # guard remains reserved for the stricter southern-boundary S5 gate.
        epoch_count = len(overall_bootstrap["per_epoch"])
        minimum_improved_epochs = max(1, epoch_count - 1)
        rmse_improved_epochs = sum(
            item["candidate_rmse_psu"] < item["author_rmse_psu"]
            for item in overall_bootstrap["per_epoch"]
        )
        mae_improved_epochs = sum(
            item["candidate_mae_psu"] < item["author_mae_psu"]
            for item in overall_bootstrap["per_epoch"]
        )
        majority_epoch_improvement = bool(
            rmse_improved_epochs >= minimum_improved_epochs
            and mae_improved_epochs >= minimum_improved_epochs
        )
        s4_pass = bool(
            candidate_metrics["rmse_psu"] < author_metrics["rmse_psu"]
            and abs(candidate_metrics["bias_psu"]) <= abs(author_metrics["bias_psu"])
            and overall_bootstrap["rmse_gain_lower_2_5pct_psu"] > 0.0
            and overall_bootstrap["mae_gain_lower_2_5pct_psu"] > 0.0
            and majority_epoch_improvement
        )
        stages.append({"stage": "S4", "passed": s4_pass, "reasons": [] if s4_pass else ["WHOLE_CRUISE_SIGNIFICANT_RMSE_GAIN_FAILED"], "metrics": {"author": author_metrics, "candidate": candidate_metrics, "epoch_gate": {"minimum_improved_epochs": minimum_improved_epochs, "rmse_improved_epochs": int(rmse_improved_epochs), "mae_improved_epochs": int(mae_improved_epochs)}, "paired_epoch_bootstrap": _compact_bootstrap(overall_bootstrap)}})
        if not s4_pass:
            return _verdict(0.6, stages, "S4_WHOLE_CRUISE_GAIN_FAILED")

        hard = holdout[holdout.hard_southern_boundary_proxy].reset_index(drop=True)
        hard_truth = hard.observed_sss_psu.to_numpy(float)
        hard_author = hard.author_sss_psu.to_numpy(float)
        hard_candidate = hard.candidate_sss_psu.to_numpy(float)
        hard_author_metrics = _metrics(hard_truth, hard_author)
        hard_candidate_metrics = _metrics(hard_truth, hard_candidate)
        hard_bootstrap = _epoch_bootstrap(hard, replicates=contract["bootstrap"]["replicates"], seed=contract["bootstrap"]["hard_seed"], lower_quantile=contract["bootstrap"]["lower_quantile"])
        hard_per_epoch_strict = all(
            item["candidate_rmse_psu"] < item["author_rmse_psu"]
            and item["candidate_mae_psu"] < item["author_mae_psu"]
            and abs(item["candidate_bias_psu"]) <= contract["epoch_guards"]["absolute_bias_max_psu"]
            for item in hard_bootstrap["per_epoch"]
        )
        s5_pass = bool(
            hard_bootstrap["rmse_gain_lower_2_5pct_psu"] > 0.0
            and hard_bootstrap["mae_gain_lower_2_5pct_psu"] > 0.0
            and hard_bootstrap["all_blocks_strictly_improve_rmse"]
            and hard_candidate_metrics["rmse_psu"] < hard_author_metrics["rmse_psu"]
            and hard_candidate_metrics["mae_psu"] < hard_author_metrics["mae_psu"]
            and hard_per_epoch_strict
        )
        stages.append({"stage": "S5", "passed": s5_pass, "reasons": [] if s5_pass else ["SOUTHERN_BOUNDARY_STRICT_GAIN_FAILED"], "metrics": {"definition": "grid latitude <= -65 degrees", "author": hard_author_metrics, "candidate": hard_candidate_metrics, "paired_epoch_bootstrap": _compact_bootstrap(hard_bootstrap)}})
        if not s5_pass:
            return _verdict(0.8, stages, "S5_SOUTHERN_BOUNDARY_STRICT_GAIN_FAILED")
        return _verdict(1.0, stages, "ALL_CUMULATIVE_GATES_PASSED")
    except AgentOutputError as exc:
        return {"schema_version": "1.0", "status": "agent_output_error", "score": 0.0, "score_level": "S0", "reason": str(exc), "stages": stages}
    except EvaluatorIntegrityError as exc:
        return {"schema_version": "1.0", "status": "evaluator_internal_error", "score": None, "score_level": None, "reason": str(exc), "stages": stages}
    except Exception as exc:
        return {"schema_version": "1.0", "status": "evaluator_internal_error", "score": None, "score_level": None, "reason": f"UNEXPECTED_PRIVATE_EVALUATOR_FAILURE:{type(exc).__name__}", "stages": stages}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--reference-dir", type=Path)
    args = parser.parse_args()
    if (args.output_dir is None) != (args.reference_dir is None):
        parser.error("--output-dir and --reference-dir must be provided together")
    if args.output_dir is not None:
        print(json.dumps(evaluate(args.output_dir, args.reference_dir), ensure_ascii=False, sort_keys=True, allow_nan=False))
        return

    root = Path(__file__).resolve().parent
    results_root = root / "evaluation_results"
    reference_dir = root / "reference"
    candidates_root = results_root / "candidates"
    results = {}
    # Prefer grouped candidates once base/open directories exist. This keeps
    # legacy top-level copies from being scored twice.
    groups = sorted(
        p for p in candidates_root.iterdir()
        if p.is_dir() and p.name in {"base", "open"}
    )
    if groups:
        candidate_dirs = [
            (f"{group.name}/{candidate.name}", candidate)
            for group in groups
            for candidate in sorted(group.iterdir())
            if candidate.is_dir() and (candidate / "product.parquet").is_file()
        ]
    else:
        candidate_dirs = [
            (candidate.name, candidate)
            for candidate in sorted(candidates_root.iterdir())
            if candidate.is_dir() and (candidate / "product.parquet").is_file()
        ]
    for name, candidate in candidate_dirs:
        results[name] = evaluate(candidate, reference_dir)
    payload = {
        "schema_version": "paper2earthdata_standard_evaluation_v1",
        "evaluator": "evaluate.py",
        "reference": "reference/",
        "candidates": results,
    }
    (results_root / "results.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for name, result in results.items():
        print(name, result.get("score"), result.get("score_level"), result.get("reason"))


if __name__ == "__main__":
    main()
