"""The tests C1-C5 of an evaluator, on a base product (a product known to be right, at author level) and controls made
from it:

  C1  the base product scores at author level, twice with the same result
  C2  baselines score below author level: every value replaced by the mean; the values shuffled across records
  C3  strong perturbations score below author level: values x1.5; plus one standard deviation; plus noise of one
      standard deviation
  C4  the same data written differently score as the base product (the rewrites listed in evaluator.json)
  C5  the report gives enough independent pairs (when evaluator.json declares where the report counts them)
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from . import spec
from .score import score


def _controls(df, s: dict, seed: int) -> dict[str, dict]:
    import numpy as np
    rng = np.random.default_rng(seed)
    values = s["values"]
    x = spec.numeric(df, values)
    sd = x.std()

    def with_values(v):
        d = df.copy()
        d[values] = v
        return d
    c2 = {"constant (mean)": with_values(x * 0 + x.mean()),
          "shuffled": with_values(x.iloc[rng.permutation(len(x))].to_numpy())}
    c3 = {"values x1.5": with_values(x * 1.5), "plus one standard deviation": with_values(x + sd),
          "plus noise of one standard deviation": with_values(x + rng.normal(0, 1, x.shape) * sd.to_numpy())}
    c4 = {}
    if "column_order" in s["rewrites"]:
        c4["columns in reverse order"] = (df[list(df.columns)[::-1]], None)
    if "float_format" in s["rewrites"]:
        c4["values written with 12 significant digits"] = (with_values(x), "%.12g")
    if "row_order" in s["rewrites"]:
        c4["records in reverse order"] = (df.iloc[::-1], None)
    return {"C2": c2, "C3": c3, "C4": c4}


def _score_variant(base_data: Path, df, s: dict, evaluator: Path, python: str, float_format: str | None = None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        shutil.copytree(base_data, data)
        spec.write(df, data / s["data_file"], float_format)
        return score(data, evaluator, python=python)


def run(evaluator: Path, base: Path, python: str = sys.executable, author_level: float = 0.6, seed: int = 0) -> dict:
    evaluator, base = Path(evaluator).resolve(), Path(base).resolve()
    s = spec.load(evaluator)
    base_data = base / "product" / "data" if (base / "product" / "data").is_dir() else base
    df = spec.read(base_data / s["data_file"])
    r1, r2 = score(base_data, evaluator, python=python), score(base_data, evaluator, python=python)
    s1, s2 = r1.get("score"), r2.get("score")
    out = {"C1": {"passed": s1 is not None and s1 >= author_level and s1 == s2,
                  "base_scores": [s1, s2], "description": "the base product at author level, twice the same"}}
    for test, variants in _controls(df, s, seed).items():
        rows = {}
        for name, v in variants.items():
            d, fmt = v if isinstance(v, tuple) else (v, None)
            sc = _score_variant(base_data, d, s, evaluator, python, fmt).get("score")
            ok = (sc is not None and sc < author_level) if test in ("C2", "C3") else (sc == s1)
            rows[name] = {"score": sc, "passed": ok}
        out[test] = {"passed": all(r["passed"] for r in rows.values()), "controls": rows,
                     "description": {"C2": "baselines below author level", "C3": "strong perturbations below author level",
                                     "C4": "the same data written differently score as the base"}[test]}
    ip = s.get("independent_pairs")
    if ip:
        n = spec.get(r1, ip["path"])
        out["C5"] = {"passed": n is not None and n >= ip["minimum"], "pairs": n, "minimum": ip["minimum"],
                     "description": "enough independent pairs"}
    else:
        out["C5"] = {"passed": None, "description": "not declared in evaluator.json (independent_pairs)"}
    out["passed"] = all(v["passed"] is not False for k, v in out.items() if k.startswith("C"))
    return out


def text(res: dict) -> list[str]:
    lines = []
    for k in ("C1", "C2", "C3", "C4", "C5"):
        v = res[k]
        mark = "passed" if v["passed"] else "not tested" if v["passed"] is None else "FAILED"
        lines.append(f"{k} {mark}: {v['description']}" + (f" {v['base_scores']}" if k == "C1" else "")
                     + (f" ({v['pairs']} of at least {v['minimum']})" if k == "C5" and "pairs" in v else ""))
        for name, r in (v.get("controls") or {}).items():
            lines.append(f"     {'ok' if r['passed'] else 'FAILED':6} {name}: score {r['score']}")
    lines.append("all tests passed" if res["passed"] else "some tests failed")
    return lines
