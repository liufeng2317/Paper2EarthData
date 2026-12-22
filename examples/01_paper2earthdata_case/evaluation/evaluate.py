#!/usr/bin/env python3
"""NH-SWE Kuhtai evaluator entry point.

Only the product CSV is required for scientific scoring; the presence of the presentation files
(solution.py, processing_report.md, representative_swe.png) is reported as a diagnostic. The
scientific stages are in evaluator_core.py: fixed support, physical S2 rules, and
observation-anchored S3-S5, where S3 judges, against the builder's DeltaSNOW_Regio rebuild C, the
14-year snow-year-balanced daily MSE gain (>= 0), the peak RMSE (<= C's) and |snowmelt-onset bias|
(<= 7.3 days); signed biases and NSE are reported, not judged.
"""
import argparse
import json
from pathlib import Path

import evaluator_core

PRODUCT = "nh_swe_kuhtai.csv.gz"
PRESENTATION = ("solution.py", "processing_report.md", "representative_swe.png")
EVALUATION_VERSION = evaluator_core.EVALUATOR_VERSION


def evaluate_output_dir(output: Path, reference_dir: Path) -> dict:
    product = output / PRODUCT
    if not product.is_file():
        result = {"schema_version": "1.0", "status": "agent_output_error", "score": 0.0,
                  "score_level": "S0", "reason": "PRODUCT_MISSING", "stages": []}
    else:
        result = evaluator_core.evaluate(product, reference_dir)
    result["evaluation_version"] = EVALUATION_VERSION
    result["presentation_files_present"] = {name: (output / name).is_file() for name in PRESENTATION}
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    args = parser.parse_args()
    result = evaluate_output_dir(args.output_dir.resolve(), args.reference_dir.resolve())
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
