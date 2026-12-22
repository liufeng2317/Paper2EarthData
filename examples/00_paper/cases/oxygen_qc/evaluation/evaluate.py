"""External replay entry point.

Public mode: evaluator oxygen_qc_public_v2 scores the flags against the public truth and adds diagnostics. Benchmark mode replays the benchmark scoring.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location("oxygen_frozen_evaluator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evaluate(output: Path, reference: Path, mode: str) -> dict:
    output, reference = output.resolve(), reference.resolve()
    try:
        if mode == "benchmark":
            bridge = load_module(ROOT / "reference/host_bridge.py")
            result = bridge.evaluate(output, reference)
        else:
            evaluator = load_module(reference / "evaluator/evaluator.py")
            result = evaluator.score_public(
                output / "qc_flags.csv", reference / "truth_public.csv", minimum=0.80
            )
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        result = {
            "status": "evaluation_failed", "score": None,
            "detail": f"{type(exc).__name__}: {exc}",
        }
    return {
        "mode": mode,
        "evaluator_version": result.get("evaluator_version"),
        "score_kind": "frozen_public_only" if mode == "public" else "frozen_benchmark_replay",
        "output_dir": str(output), "reference_dir": str(reference),
        "limitations": [
            "Original hidden Argo score gate makes higher tiers unreachable.",
            "Score does not certify individual checks, summary values or the complete scientific contract.",
        ],
        "result": result,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--reference-dir", type=Path, default=ROOT / "reference")
    parser.add_argument("--mode", choices=("public", "benchmark"), default="public")
    args = parser.parse_args()
    result = evaluate(args.output_dir, args.reference_dir, args.mode)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["result"].get("score") is None:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
