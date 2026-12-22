from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


FLAGS = ["profile_id", "level_index"] + [f"qc_{i}" for i in range(1, 11)] + ["iap_bad"]
SUMMARY = ["profile_id", "n_levels", "n_iap_bad", "iap_bad_fraction"]

# The public result adds diagnostics to the levels and the iap_bad definition of score_flags.
EVALUATOR_VERSION = "oxygen_qc_public_v2"
PUBLIC_CEILING = 0.6
DETECTION_NOT_ASSESSABLE = (
    "no reference bad layer of the public set is detectable with the supplied support "
    "(the bad layers fall under checks that need a local climatology the task does not supply)"
)
LEVEL_LABELS = {
    0.0: "contract failure",
    0.4: "contract met; flag agreement < 0.80 or false positives on good layers > 0.05",
    0.6: "contract met, no over-flagging; detection not assessable (0.6 is the ceiling of the public set)",
}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _parse(output: Path, truth: Path) -> dict:
    """Contract checks of the scoring rule; returns {"error": result} or the parsed layer arrays."""
    expected = rows(truth)
    actual = rows(output)
    if not expected or not actual or list(actual[0]) != FLAGS:
        return {"error": {"status": "agent_output_error", "score": 0.0, "detail": "FLAGS_SCHEMA_INVALID"}}
    expected_keys = [(r["profile_id"], int(r["level_index"])) for r in expected]
    actual_keys = [(r["profile_id"], int(r["level_index"])) for r in actual]
    if actual_keys != expected_keys:
        return {"error": {"status": "agent_output_error", "score": 0.0, "detail": "FLAGS_KEYS_INVALID"}}
    try:
        predicted = [int(r["iap_bad"]) for r in actual]
        reference = [int(r["reference_bad"]) for r in expected]
        qc = [[int(r[f"qc_{i}"]) for i in range(1, 11)] for r in actual]
    except (KeyError, ValueError):
        return {"error": {"status": "agent_output_error", "score": 0.0, "detail": "FLAGS_VALUES_INVALID"}}
    if any(value not in (0, 1) for row in qc for value in row) or any(value not in (0, 1) for value in predicted):
        return {"error": {"status": "agent_output_error", "score": 0.0, "detail": "FLAGS_NOT_BINARY"}}
    expected_iap = [int(any(row[j] for j in (1, 2, 3, 6, 7, 8))) for row in qc]
    if any(predicted[i] != expected_iap[i] for i in range(len(predicted))):
        return {"error": {"status": "agent_output_error", "score": 0.0, "detail": "IAP_BAD_MISMATCH"}}
    return {"predicted": predicted, "reference": reference, "qc": qc,
            "profile_ids": [r["profile_id"] for r in expected]}


def _level(exact: float, clean_fp: float, minimum: float) -> float:
    return 0.6 if exact >= minimum and clean_fp <= 0.05 else 0.4


def _agreement(predicted: list[int], reference: list[int]) -> tuple[float, float]:
    exact = sum(a == b for a, b in zip(predicted, reference)) / len(reference)
    clean = [i for i, b in enumerate(reference) if not b]
    clean_fp = sum(predicted[i] for i in clean) / len(clean) if clean else 0.0
    return exact, clean_fp


def score_flags(output: Path, truth: Path, *, minimum: float) -> dict:
    parsed = _parse(output, truth)
    if "error" in parsed:
        return parsed["error"]
    predicted, reference, profile_ids = parsed["predicted"], parsed["reference"], parsed["profile_ids"]
    exact, clean_fp = _agreement(predicted, reference)
    positive = [i for i, b in enumerate(reference) if b]
    positive_profiles = sorted({profile_ids[i] for i in positive})
    profile_recall = sum(any(predicted[i] for i, p in enumerate(profile_ids) if p == profile) for profile in positive_profiles) / len(positive_profiles) if positive_profiles else 1.0
    return {"status": "scored", "score": _level(exact, clean_fp, minimum), "exact_flag_rate": exact, "positive_profile_recall": profile_recall, "clean_false_positive": clean_fp}


def layer_diagnostics(predicted: list[int], reference: list[int], qc: list[list[int]], *, minimum: float) -> dict:
    """Reported, not judged: confusion counts, recall/precision, Cohen's kappa, the all-good baseline."""
    tp = sum(1 for a, b in zip(predicted, reference) if a and b)
    fp = sum(1 for a, b in zip(predicted, reference) if a and not b)
    fn = sum(1 for a, b in zip(predicted, reference) if not a and b)
    tn = sum(1 for a, b in zip(predicted, reference) if not a and not b)
    n = tp + fp + fn + tn
    observed = (tp + tn) / n
    chance = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n * n)
    kappa = (observed - chance) / (1.0 - chance) if chance < 1.0 else None
    good = [i for i, b in enumerate(reference) if not b]
    all_good = [0] * len(reference)
    all_good_exact, all_good_fp = _agreement(all_good, reference)
    return {
        "TP": tp, "FP": fp, "FN": fn, "TN": tn,
        "layer_recall": tp / (tp + fn) if tp + fn else None,
        "layer_precision": tp / (tp + fp) if tp + fp else None,
        "cohen_kappa": kappa,
        "all_good_exact_flag_rate": all_good_exact,
        "all_good_score": _level(all_good_exact, all_good_fp, minimum),
        "any_check_good_flagged_fraction": sum(any(qc[i]) for i in good) / len(good) if good else 0.0,
    }


def score_public(output: Path, truth: Path, *, minimum: float = 0.80) -> dict:
    """Public-set score: the rule of score_flags plus diagnostics and the level label."""
    result = score_flags(output, truth, minimum=minimum)
    if result.get("status") == "scored":
        parsed = _parse(output, truth)
        result.update(layer_diagnostics(parsed["predicted"], parsed["reference"], parsed["qc"], minimum=minimum))
        result["detection_assessable"] = False
        result["detection_assessable_reason"] = DETECTION_NOT_ASSESSABLE
    result["level_label"] = LEVEL_LABELS.get(result.get("score"))
    result["public_ceiling"] = PUBLIC_CEILING
    result["evaluator_version"] = EVALUATOR_VERSION
    return result


def run_solution(solution: Path, input_dir: Path, support_dir: Path, temp: Path) -> Path | None:
    temp.mkdir(parents=True, exist_ok=True)
    flags = temp / "qc_flags.csv"
    summary = temp / "qc_summary.csv"
    report = temp / "method_report.md"
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [sys.executable, str(solution), "--input-dir", str(input_dir), "--support-dir", str(support_dir), "--output-flags", str(flags), "--output-summary", str(summary), "--method-report", str(report)],
        cwd=temp, env=env, capture_output=True, text=True, timeout=240, check=False,
    )
    if completed.returncode != 0 or not flags.is_file():
        return None
    return flags


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir
    ref = args.reference_dir
    public = score_flags(output / "qc_flags.csv", ref / "truth_public.csv", minimum=0.80)
    summary_ok = False
    if (output / "qc_summary.csv").is_file():
        with (output / "qc_summary.csv").open(newline="", encoding="utf-8") as handle:
            summary_ok = next(csv.reader(handle), []) == SUMMARY
    if public.get("status") != "scored":
        print(json.dumps(public, ensure_ascii=False)); return
    result = {"status": "scored", "score": float(public["score"]), "public": public, "summary_present": summary_ok}
    solution = output / "solution.py"
    if not solution.is_file() or result["score"] < 0.6:
        print(json.dumps(result, ensure_ascii=False)); return
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        hidden = run_solution(solution, ref / "hidden_input_argo", ref / "hidden_support", temp / "argo")
        if hidden is None:
            print(json.dumps(result, ensure_ascii=False)); return
        hidden_result = score_flags(hidden, ref / "truth_hidden_argo.csv", minimum=0.80)
        result["hidden_argo"] = hidden_result
        if hidden_result.get("score", 0.0) < 0.8:
            print(json.dumps(result, ensure_ascii=False)); return
        woce = run_solution(solution, ref / "hidden_input_woce", ref / "hidden_support", temp / "woce")
        if woce is None:
            print(json.dumps(result, ensure_ascii=False)); return
        woce_result = score_flags(woce, ref / "truth_hidden_woce.csv", minimum=0.95)
        result["hidden_woce"] = woce_result
        if woce_result.get("exact_flag_rate", 0.0) >= 0.95:
            result["score"] = 1.0
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
