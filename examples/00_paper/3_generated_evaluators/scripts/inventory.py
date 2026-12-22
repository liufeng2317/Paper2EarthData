"""Every product with a hand-written score, with the files its evaluator reads and their hashes.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.inventory      # -> examples/00_paper/3_generated_evaluators/data/validation_tests/real_products.json

Groups, as the paper counts them: contract runs as first delivered (rt2_<case>_1..3), control runs
(rt1_<case>_1..3), method descriptions (2_reproduction/data/revision_loop/method_descriptions.json), and the
snapshots of every evaluation call of the revision-loop sessions (lp_, lc_). Recorded scores are those of the paper;
revision-loop snapshots carry the level the evaluation service recorded (None: not scored). Products whose evaluated
files are byte-identical count once (``duplicate_of``)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ...common import registry
from ...common.cases import CASES
from ...common.evaluators import CASES as EVAL_CASES

from .config import AUTHOR_LEVEL, ROOT, TESTS

REPRODUCTION = ROOT / "examples" / "00_paper" / "2_reproduction" / "data"
REVISION_LOOP = REPRODUCTION / "revision_loop"


def _json(p):
    return json.loads(p.read_text())


def _runs() -> dict:
    """The final records of every contract and control run."""
    return {**_json(REPRODUCTION / "contract" / "runs.json"), **_json(REPRODUCTION / "control" / "runs.json")}
PART3_GRADES = ROOT / "examples" / "00_paper" / "3_generated_evaluators" / "data" / "replacing_hand_written" / "grades.json"


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def evaluated_files(case: str, folders: list[Path]) -> tuple[dict, list]:
    """The files the case's evaluator reads (examples.00_paper.common.evaluators' list), found as the dispatcher finds them."""
    found, missing = {}, []
    for name in EVAL_CASES[case]["files"]:
        p = next((f / name for f in folders if (f / name).is_file()), None)
        if p is None:
            missing.append(name)
        else:
            found[name] = {"path": str(p.resolve().relative_to(ROOT) if p.resolve().is_relative_to(ROOT) else p.resolve()),
                           "sha256": _sha(p), "bytes": p.stat().st_size}
    return found, missing


def _contract_folders(d: Path) -> list[Path]:
    data = d / "deliverables" / "product" / "data"
    return [data, data.parent / "quality" / "records"]


def products() -> list[dict]:
    runs = _runs()
    rows = []
    for c in list(CASES):
        for k in (1, 2, 3):
            lb = f"rt2_{c}_{k}"
            rows.append({"label": lb, "case": c, "group": "contract", "score": runs[lb]["score"],
                         "folders": _contract_folders(registry.run_dir(lb) / "graded")})
            lb = f"rt1_{c}_{k}"
            rows.append({"label": lb, "case": c, "group": "no_specification", "score": runs[lb]["score"],
                         "folders": [registry.run_dir(lb) / "graded" / "products"]})
    for lb, r in _json(REVISION_LOOP / "method_descriptions.json").items():
        rows.append({"label": lb, "case": r["case"], "group": "curated", "score": r["score"],
                     "folders": _contract_folders(registry.run_dir(lb) / "graded")})
    grades = {**_json(REVISION_LOOP / "sessions.json"), **{k: v for k, v in _json(PART3_GRADES).items() if k.startswith("lp_")}}
    for lb, g in grades.items():
        for k, level in enumerate(g["levels"], 1):
            snap = REVISION_LOOP / "runs" / lb / "snapshots" / str(k)
            rows.append({"label": f"{lb}#call{k}", "case": g["case"], "group": "revision_loop", "score": level,
                         "folders": _contract_folders(snap)})
    return rows


def main() -> dict:
    out, first = [], {}
    for r in products():
        files, missing = evaluated_files(r["case"], r.pop("folders"))
        key = (r["case"], tuple(sorted((n, f["sha256"]) for n, f in files.items())))
        r.update(files=files, missing_files=missing,
                 duplicate_of=first[key]["label"] if files and key in first else None)
        if files and key in first and first[key]["score"] is None and r["score"] is not None:
            # keep the scored record (a snapshot whose rebuild failed was not scored; the same data was later)
            first[key].update(duplicate_of=r["label"]); r["duplicate_of"] = None; first[key] = r
        elif files and key not in first:
            first[key] = r
        out.append(r)
    distinct = [r for r in out if not r["duplicate_of"] and r["files"]]
    per_case = {}
    for c in list(CASES):
        rs = [r for r in distinct if r["case"] == c]
        per_case[c] = {"distinct": len(rs), "author_level": sum((r["score"] or 0) >= AUTHOR_LEVEL for r in rs if r["score"] is not None),
                       "below": sum(r["score"] < AUTHOR_LEVEL for r in rs if r["score"] is not None),
                       "not_scored": sum(r["score"] is None for r in rs)}
    groups = {g: {"products": sum(r["group"] == g for r in out),
                  "author_level": sum(r["group"] == g and r["score"] is not None and r["score"] >= AUTHOR_LEVEL for r in out),
                  "below": sum(r["group"] == g and r["score"] is not None and r["score"] < AUTHOR_LEVEL for r in out)}
              for g in ("contract", "no_specification", "curated", "revision_loop")}
    summary = {"products": len(out), "distinct": len(distinct),
               "without_files": [r["label"] for r in out if not r["files"]],
               "groups": groups, "per_case": per_case}
    TESTS.mkdir(parents=True, exist_ok=True)
    (TESTS / "real_products.json").write_text(json.dumps({"summary": summary, "products": out}, indent=1) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
