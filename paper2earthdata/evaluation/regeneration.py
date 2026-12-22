"""The regeneration test: the product's workflow rerun on changed inputs that the evaluator supplies.

    <evaluator>/changed_inputs/<name>/input/     an input folder like the original, changed
    <evaluator>/changed_inputs/<name>/change.json
        {"kind": "subset", "description": "..."}     records were removed (a shorter period, fewer stations, a
                                                     smaller region): on the records that remain, the rerun must
                                                     give the delivered values (within "tolerance", default 0)
        {"kind": "modified", "description": "...", "between": {"date": ["2005-09-01", "2006-08-31"]}}
                                                     values were changed: the rerun must succeed and give different
                                                     values on the records selected by "where" ({column: [values]})
                                                     and "between" ({column: [first, last]}) on the product's columns
                                                     (all records if neither is given)

A workflow that fixes its input in the code (a grid size, a period, a station list, an input checksum) fails it.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from . import spec


def changed_inputs(evaluator: Path) -> list[Path]:
    d = Path(evaluator) / "changed_inputs"
    return sorted(p for p in d.iterdir() if (p / "change.json").is_file()) if d.is_dir() else []


def _rerun(product: Path, inp: Path, out: Path, python: str, timeout: int) -> subprocess.CompletedProcess:
    from ..check import sandbox
    cmd = [python, str(product / "workflow" / "run.py"), "--input", str(inp), "--output", str(out)]
    return subprocess.run(sandbox.wrap(cmd), capture_output=True, text=True, timeout=timeout)


def test(product: Path, evaluator: Path, python: str = sys.executable, timeout: int = 3600) -> list[dict]:
    """One result per changed input: {"name", "kind", "passed", "reason"}."""
    product, evaluator = Path(product).resolve(), Path(evaluator).resolve()
    s = spec.load(evaluator)
    delivered = spec.read(product / "product" / "data" / s["data_file"])
    out = []
    for d in changed_inputs(evaluator):
        ch = json.loads((d / "change.json").read_text())
        res = {"name": d.name, "kind": ch["kind"], "description": ch.get("description", "")}
        with tempfile.TemporaryDirectory() as tmp:
            p = _rerun(product, d / "input", Path(tmp) / "out", python, timeout)
            f = Path(tmp) / "out" / "data" / s["data_file"]
            if p.returncode != 0 or not f.is_file():
                res.update(passed=False, reason=f"the workflow failed on the changed input: {(p.stderr or p.stdout)[-400:].strip()}")
                out.append(res)
                continue
            new = spec.read(f)
        res.update(_compare(delivered, new, s, ch))
        out.append(res)
    return out


def _compare(delivered, new, s: dict, ch: dict) -> dict:
    keys, values = s["keys"], s["values"]
    if any(c not in new.columns for c in keys + values):
        return {"passed": False, "reason": f"the rerun's data lack columns {[c for c in keys + values if c not in new.columns]}"}
    m = delivered.merge(new, on=keys, how="inner", suffixes=("_delivered", "_rerun"))
    if not len(m):
        return {"passed": False, "reason": "no record of the rerun matches a delivered record"}
    a = spec.numeric(m.rename(columns={f"{v}_delivered": v for v in values}), values).to_numpy()
    b = spec.numeric(m.rename(columns={f"{v}_rerun": v for v in values}), values).to_numpy()
    import numpy as np
    same = np.isclose(a, b, rtol=0, atol=float(ch.get("tolerance", 0)), equal_nan=True).all(axis=1)
    if ch["kind"] == "subset":
        n = int((~same).sum())
        return {"passed": n == 0, "records": len(m),
                "reason": "the retained records keep their values" if n == 0 else f"{n} of {len(m)} retained records changed"}
    sel = np.ones(len(m), dtype=bool)
    for col, vals in (ch.get("where") or {}).items():
        sel &= m[col].astype(str).isin([str(v) for v in vals]).to_numpy()
    for col, (lo, hi) in (ch.get("between") or {}).items():
        sel &= m[col].astype(str).between(str(lo), str(hi)).to_numpy()
    changed = int((~same[sel]).sum())
    return {"passed": changed > 0, "records": int(sel.sum()),
            "reason": f"{changed} of {int(sel.sum())} records with changed input changed" if changed
            else "the changed input left the data unchanged (is the input fixed in the code?)"}
