"""After a generation session: the delivery check and the post-hoc measurement, without the agent.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.release <label> ...   # -> <run>/measure.json, validation_tests/data/measurements.json
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.release --held-out <label> ...   # beyond the study: the held-out set as well

The delivered evaluator is the one measured (no choice among versions), and so is its reviewed version when the
review stage ran. The calibration gate (C1-C5 on the fixed calibration controls) runs once on each,
offline, without privileges and confined by Landlock to the session's read-only reference folder; its result goes to
the meta-evaluation only."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import calibrate
from .config import TESTS
from .session import check, linked_inputs, python_of, run_dir, split, stage_dir


def _calibration(case: str, d: Path, chk: dict, linked: list[str], set_name: str = "calibration") -> dict | None:
    if not chk.get("evaluate_py"):
        return None
    score = calibrate.generated_scorer(d / "work" / "output", d / "work" / "input" / "reference", python_of(case), linked)
    r = calibrate.run(case, score, set_name)
    return {"base": r["base"], "base_repeat": r["base_repeat"], "controls": r["controls"], "gates": r["gates"]}


def _gates(cal: dict | None) -> dict | None:
    return {g: v["passed"] for g, v in cal["gates"].items()} if cal else None


def measure(label: str) -> dict:
    case, _ = split(label)
    d, r = run_dir(label), stage_dir(label, "review")
    chk = check(label)
    res = {"label": label, "case": case, "check": chk, "calibration": _calibration(case, d, chk, linked_inputs(d))}
    if (r / "started").is_file():
        rchk = check(label, "review")
        res["review"] = {"check": rchk, "calibration": _calibration(case, r, rchk, linked_inputs(d))}
    (d / "measure.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    f = TESTS / "measurements.json"
    allm = json.loads(f.read_text()) if f.is_file() else {}
    allm[label] = {"case": case, "check": {k: v for k, v in chk.items() if k != "usage"},
                   "gates": _gates(res["calibration"])}
    if "review" in res:
        allm[label]["review"] = {"check": {k: v for k, v in res["review"]["check"].items() if k != "usage"},
                                 "gates": _gates(res["review"]["calibration"])}
    f.write_text(json.dumps(dict(sorted(allm.items())), indent=1) + "\n")
    return res


def held_out(label: str) -> dict:
    """Datasets beyond the study (no comparison with a hand-written evaluator): the gate on the held-out controls, for the delivered and the reviewed evaluator,
    after the release -> <run>/measure_held_out.json and ``held_out_gates`` in validation_tests/data/measurements.json."""
    case, _ = split(label)
    d, r = run_dir(label), stage_dir(label, "review")
    res = {"label": label, "held_out": _calibration(case, d, check(label), linked_inputs(d), "held_out")}
    if (r / "started").is_file():
        res["review"] = {"held_out": _calibration(case, r, check(label, "review"), linked_inputs(d), "held_out")}
    (d / "measure_held_out.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    f = TESTS / "measurements.json"
    allm = json.loads(f.read_text())
    allm[label]["held_out_gates"] = _gates(res["held_out"])
    if "review" in res:
        allm[label]["review"]["held_out_gates"] = _gates(res["review"]["held_out"])
    f.write_text(json.dumps(dict(sorted(allm.items())), indent=1) + "\n")
    return res


if __name__ == "__main__":
    if sys.argv[1] == "--held-out":
        for lb in sys.argv[2:]:
            r = held_out(lb)
            print(lb, _gates(r["held_out"]), "reviewed:", _gates((r.get("review") or {}).get("held_out")))
        sys.exit()
    for lb in sys.argv[1:]:
        r = measure(lb)
        print(lb, _gates(r["calibration"]), "reviewed:", _gates((r.get("review") or {}).get("calibration")))
