"""Host-side bridge for the private oxygen QC evaluator."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REQUIRED = {"solution.py", "qc_flags.csv", "qc_summary.csv", "method_report.md"}


def evaluate(output_dir: str | Path, reference_dir: str | Path | None = None) -> dict:
    if reference_dir is None:
        return {"status": "evaluator_internal_error", "score": None, "detail": "PRIVATE_EVALUATOR_MISSING"}
    output = Path(output_dir)
    reference = Path(reference_dir)
    if {p.name for p in output.iterdir() if p.is_file()} != REQUIRED:
        return {"status": "agent_output_error", "score": 0.0, "detail": "OUTPUT_FILES_INVALID"}
    evaluator = reference / "evaluator" / "evaluator.py"
    if not evaluator.is_file():
        return {"status": "evaluator_internal_error", "score": None, "detail": "PRIVATE_EVALUATOR_MISSING"}
    try:
        completed = subprocess.run(
            [sys.executable, str(evaluator), "--output-dir", str(output), "--reference-dir", str(reference)],
            capture_output=True, text=True, check=False, timeout=900,
        )
        if completed.returncode != 0:
            return {"status": "evaluator_internal_error", "score": None, "detail": "PRIVATE_EVALUATOR_FAILED"}
        raw = completed.stdout.strip()
        try:
            verdict = json.loads(raw)
        except json.JSONDecodeError:
            verdict = json.loads(raw.splitlines()[-1])
        return verdict if isinstance(verdict, dict) else {"status": "evaluator_internal_error", "score": None, "detail": "INVALID_RESULT"}
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, IndexError):
        return {"status": "evaluator_internal_error", "score": None, "detail": "PRIVATE_EVALUATOR_FAILED"}


if __name__ == "__main__":
    print(json.dumps(evaluate(sys.argv[1] if len(sys.argv) > 1 else "/tmp/nonexistent"), ensure_ascii=False))
