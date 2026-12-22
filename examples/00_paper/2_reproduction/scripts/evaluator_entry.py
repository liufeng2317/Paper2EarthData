"""The only step of an evaluation call that reads the target: the case evaluator and the target-hash part of the copy
check. Under the lock it is started in a user namespace (``unshare -r``), which keeps the capability to read the
locked files; it runs only our own code, never the product's (the product's construction runs elsewhere, without
capabilities and without network).

    python -m examples.00_paper.2_reproduction.scripts.evaluator_entry --case <case> --data <product/data> [--also <dir> ...]
    python -m examples.00_paper.2_reproduction.scripts.evaluator_entry --hash-targets <case> ...     # before any lock: target hash tables
    python -m examples.00_paper.2_reproduction.scripts.evaluator_entry --case <case> --data <product/data> --generated <evaluator folder>
        --reference <its reference folder>     # an lg session: a generated evaluator, confined as in its calibration
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ...common import evaluators, parts

from .config import TARGET_HASHES


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def reference_dir(case: str) -> Path:
    return evaluators.REPRO / evaluators.CASES[case]["dir"] / "evaluation" / "reference"


def hash_targets(case: str) -> dict:
    """Hashes of every file of the case's evaluation reference (links followed), for the copy check."""
    ref = reference_dir(case)
    # links followed: the reference folders of the datasets beyond the study are links into the EarthDataBench package
    files = sorted(Path(r) / f for r, _, fs in os.walk(ref, followlinks=True) for f in fs)
    out = {"case": case, "reference": str(ref), "files": {str(p.relative_to(ref)): _sha(p) for p in files}}
    TARGET_HASHES.mkdir(parents=True, exist_ok=True)
    (TARGET_HASHES / f"{case}.json").write_text(json.dumps(out, indent=1) + "\n")
    return {"case": case, "files": len(files)}


def copy_check_targets(case: str, data: Path) -> dict:
    """No file of the product's data is byte-identical to a file of the target."""
    table = TARGET_HASHES / f"{case}.json"
    if not table.is_file():
        return {"ok": False, "reason": "no target hash table for this case"}
    target = set(json.loads(table.read_text())["files"].values())
    same = sorted(str(p.relative_to(data)) for p in data.rglob("*") if p.is_file() and _sha(p) in target)
    return {"ok": not same, "identical_to_target": same}


def evaluate_full(case: str, data: Path, also: list[Path]) -> dict:
    """examples.00_paper.common.evaluators.evaluate, keeping the evaluator's whole JSON (same file mapping, preparation and call)."""
    c = evaluators.CASES[case]
    with tempfile.TemporaryDirectory() as tmp:
        cand, missing = Path(tmp), []
        for src, dst in c["files"].items():
            found = next((f / src for f in [data, *also] if (f / src).is_file()), None)
            if found:
                shutil.copy2(found.resolve(), cand / dst)   # ordinary copies: some evaluators reject links
            else:
                missing.append(src)
        case_dir = evaluators.REPRO / c["dir"]
        if c.get("prepare"):
            c["prepare"](data, cand, case_dir)
        argv = [a.replace("{cand}", str(cand)) for a in c.get("argv", evaluators.DEFAULT_ARGV)]
        argv += c.get("condition_argv", {}).get("paper", [])
        p = subprocess.run([evaluators.PY[c["py"]], "evaluation/evaluate.py", *argv], cwd=case_dir, capture_output=True,
                           text=True, timeout=3600, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        full = json.loads(p.stdout[p.stdout.index("{"):])
    except ValueError:
        return {"status": "evaluator_error", "score": None, "missing_files": missing, "stderr": p.stderr[-1500:]}
    head = full.get(c["unwrap"], {}) if c.get("unwrap") else full
    return {"status": head.get("status"), "score": head.get("score"), "missing_files": missing, "full": full}


def copy_check_reference(reference: Path, data: Path) -> dict:
    """No file of the product's data is byte-identical to a file of the generated evaluator's reference."""
    target = {_sha(p) for p in reference.rglob("*") if p.is_file()}
    same = sorted(str(p.relative_to(data)) for p in data.rglob("*") if p.is_file() and _sha(p) in target)
    return {"ok": not same, "identical_to_target": same}


def evaluate_generated(case: str, data: Path, also: list[Path], evaluator: Path, reference: Path) -> dict:
    """The generated evaluate.py on a copy of the product's data (with the files it names that sit beside it, in the
    quality records), offline, without privileges and confined by Landlock (evaluator_generation.calibrate.generated_scorer)."""
    calibrate = parts.scripts("3_generated_evaluators", "calibrate")
    python_of = parts.scripts("3_generated_evaluators", "session").python_of
    with tempfile.TemporaryDirectory() as tmp:
        prod = Path(tmp) / "product"
        shutil.copytree(data, prod, symlinks=False)
        for f in also:
            for p in (f.iterdir() if f.is_dir() else []):
                if p.is_file() and not (prod / p.name).exists():
                    shutil.copy2(p, prod / p.name)
        r = calibrate.generated_scorer(evaluator, reference, python_of(case), keep_full=True)(prod)
    full = r.get("full") or {}
    return {"status": "scored" if r.get("score") is not None else "evaluator_error", "score": r.get("score"),
            "missing_files": [], "full": full, "stderr": None if full else r.get("status")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--data", type=Path)
    ap.add_argument("--also", type=Path, action="append", default=[])
    ap.add_argument("--hash-targets", nargs="+")
    ap.add_argument("--generated", type=Path)
    ap.add_argument("--reference", type=Path)
    a = ap.parse_args()
    if a.hash_targets:
        print(json.dumps([hash_targets(c) for c in a.hash_targets]))
        return
    if a.generated:
        hand, ref = copy_check_targets(a.case, a.data), copy_check_reference(a.reference, a.data)
        res = {"copy_check": {"ok": hand["ok"] and ref["ok"],
                              "identical_to_target": hand.get("identical_to_target", []) + ref["identical_to_target"],
                              **({"reason": hand["reason"]} if "reason" in hand else {})}}
        if res["copy_check"]["ok"]:
            res["evaluator"] = evaluate_generated(a.case, a.data, a.also, a.generated, a.reference)
    else:
        res = {"copy_check": copy_check_targets(a.case, a.data)}
        if res["copy_check"]["ok"]:
            res["evaluator"] = evaluate_full(a.case, a.data, a.also)
    print(json.dumps(res, default=str))


if __name__ == "__main__":
    main()
