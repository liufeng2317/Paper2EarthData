"""Run an evaluator on a product and summarise its report."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .. import config


def settings() -> dict:
    """The evaluation settings of config.yaml (``evaluation:``), with defaults."""
    s = config.load().get("evaluation") or {}
    return {"max_calls": int(s.get("max_calls", 5)), "author_level": float(s.get("author_level", 0.6))}


def score(product: Path, evaluator: Path, reference: Path | None = None, python: str = sys.executable,
          timeout: int = 3600) -> dict:
    """The evaluator's report on the product's data (product/data/); {"status": "evaluator_error", ...} if it fails."""
    product, evaluator = Path(product).resolve(), Path(evaluator).resolve()
    reference = Path(reference).resolve() if reference else evaluator / "reference"
    data = product / "product" / "data" if (product / "product" / "data").is_dir() else product
    p = subprocess.run([python, str(evaluator / "evaluate.py"), "--output-dir", str(data), "--reference-dir",
                        str(reference)], capture_output=True, text=True, timeout=timeout, cwd=evaluator)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"status": "evaluator_error", "score": None, "stages": [], "error": (p.stderr or p.stdout)[-2000:]}


def summary(report: dict, author_level: float) -> dict:
    """Score, level, whether author level is reached, and each stage with its reasons and metrics (no reference
    data: what the evaluator measured, not what it compared with)."""
    s = report.get("score")
    return {"score": s, "score_level": report.get("score_level"),
            "author_level": None if s is None else s >= author_level,
            "stages": [{k: st.get(k) for k in ("stage", "passed", "reasons", "metrics")} for st in report.get("stages", [])],
            **({"error": report["error"]} if report.get("error") else {})}


def text(summ: dict, author_level: float) -> list[str]:
    s = summ["score"]
    head = (f"score {s}" + (f" ({summ['score_level']})" if summ.get("score_level") else "") +
            (f", {'at or above' if summ['author_level'] else 'below'} author level ({author_level})" if s is not None
             else " (the evaluator failed)"))
    out = [head]
    for st in summ["stages"]:
        out.append(f"  {st['stage']}: {'passed' if st['passed'] else 'failed'}"
                   + (f"  {', '.join(st['reasons'])}" if st.get("reasons") else ""))
        if not st["passed"] and st.get("metrics"):
            out.append(f"      {json.dumps(st['metrics'], default=str)[:600]}")
    if summ.get("error"):
        out.append(summ["error"])
    return out
