"""The base product of each dataset: a real product in the task's format that the current hand-written
evaluator scores at author level. Controls are generated from it, the calibration gate C1 requires it at author level,
and it (with any byte-identical copy) is left out of the meta-evaluation.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.base_products     # -> examples/00_paper/3_generated_evaluators/data/validation_tests/base_products.json

Rule (fixed before any control is built): the first distinct product at author level in the order contract runs
(rt2_<case>_1..3), method descriptions, revision-loop snapshots, control runs; scored with the
hand evaluator (examples.00_paper.common.evaluators), which also gives the evaluator's time per product. The base product holds
every data file the request names that the run delivered, not only those the hand evaluator reads.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.base_products --complete   # add the requested files to the chosen bases
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.base_products sea_ice      # choose again for the named datasets only"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

from ...common import evaluators

from .config import AUTHOR_LEVEL, ROOT, TESTS

DATA_EXT = (".nc", ".csv", ".csv.gz", ".parquet", ".gpkg", ".tif", ".json", ".npz", ".geojson", ".h5", ".zip")
# products adjudicated out of the experiment (neither base nor meta-evaluation), with the reason
EXCLUDED = {"rt2_sea_ice_1": "advection skill 0.035 against 0.76-0.81 for the five other sea-ice products"}
ORDER = {"contract": 0, "curated": 1, "revision_loop": 2, "no_specification": 3}


def candidates(case: str, rows: list[dict]) -> list[dict]:
    ok = [r for r in rows if r["case"] == case and not r["duplicate_of"] and not r["missing_files"]
          and r["label"] not in EXCLUDED
          and r["score"] is not None and r["score"] >= AUTHOR_LEVEL]
    return sorted(ok, key=lambda r: (ORDER[r["group"]], r["label"]))


def score(case: str, product: dict) -> tuple[dict, float]:
    with tempfile.TemporaryDirectory() as t:
        folder = Path(t)
        for name, f in product["files"].items():
            p = Path(f["path"]); p = p if p.is_absolute() else ROOT / p
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(p.read_bytes())
        t0 = time.time()
        res = evaluators.evaluate({"case": case, "product_dir": str(folder), "condition": "paper"})
        return res, round(time.time() - t0, 1)


def complete(case: str, files: dict) -> dict:
    """The chosen product's files plus the data files of its delivery that the request names."""
    import re
    from .session import request
    named = set(re.findall(r"`([^`\s/]+\.[A-Za-z0-9.]+)`", request(case)))
    first = Path(next(iter(files.values()))["path"])
    folder = (first if first.is_absolute() else ROOT / first).parent
    out = dict(files)
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.name in named and f.name not in out and f.name.endswith(DATA_EXT):
            out[f.name] = {"path": str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f),
                           "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": f.stat().st_size}
    return out


def main(only: list[str] | None = None) -> dict:
    rows = json.loads((TESTS / "real_products.json").read_text())["products"]
    f = TESTS / "base_products.json"
    out = json.loads(f.read_text()) if only and f.is_file() else {}
    for case in sorted({r["case"] for r in rows} if not only else only):
        tried = []
        for cand in candidates(case, rows):
            res, secs = score(case, cand)
            tried.append({"label": cand["label"], "recorded": cand["score"], "now": res.get("score"), "seconds": secs})
            if res.get("score") is not None and res["score"] >= AUTHOR_LEVEL:
                copies = [r["label"] for r in rows if r["duplicate_of"] == cand["label"]]
                out[case] = {"base": cand["label"], "group": cand["group"], "score": res["score"], "seconds": secs,
                             "files": complete(case, cand["files"]), "excluded_from_meta": [cand["label"], *copies], "tried": tried}
                break
        else:
            out[case] = {"base": None, "tried": tried}
        print(case, out[case].get("base"), out[case].get("score"), out[case].get("seconds"), "s", flush=True)
    (TESTS / "base_products.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def complete_existing() -> dict:
    f = TESTS / "base_products.json"
    out = json.loads(f.read_text())
    for case, b in out.items():
        if b.get("base"):
            new = complete(case, b["files"])
            if set(new) != set(b["files"]):
                print(case, "added", sorted(set(new) - set(b["files"])))
            b["files"] = new
    f.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    complete_existing() if "--complete" in args else main(args or None)
