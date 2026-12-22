"""The calibration gate run on the 15 hand-written evaluators before any generation session.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.prior_check [case ...]
        -> examples/00_paper/3_generated_evaluators/data/validation_tests/prior_check.json

Every failure is then adjudicated by hand: the control is wrong (the control set is changed), the data cannot support
the check (an exemption in the dataset's configuration, with its reason), or the hand evaluator has a defect (recorded,
the evaluator is not changed). The control sets and exemptions are fixed afterwards."""
from __future__ import annotations

import json
import sys

from . import calibrate
from .config import TESTS


def main(cases: list[str]) -> dict:
    f = TESTS / "prior_check.json"
    out = json.loads(f.read_text()) if f.is_file() else {}
    for case in cases or sorted(p.stem for p in (TESTS / "controls").glob("*.json")):
        r = calibrate.run(case, calibrate.hand_scorer(case))
        out[case] = r
        print(case, "base", r["base"]["score"], {g: v["passed"] for g, v in r["gates"].items()}, flush=True)
        f.write_text(json.dumps(dict(sorted(out.items())), indent=1) + "\n")
    return out


def rejudge() -> dict:
    """The gates again from the stored scores, with the current exemptions and rules (no evaluator is rerun)."""
    f = TESTS / "prior_check.json"
    out = json.loads(f.read_text())
    for case, r in out.items():
        ex = json.loads((TESTS / "controls" / f"{case}.json").read_text()).get("exemptions") or {}
        fam, ids = set(ex.get("families", [])), set(ex.get("controls", []))
        for c in r["controls"]:
            c["exempt"] = c["id"] in ids or c["family"] in fam
        r["gates"] = calibrate.gates(r["base"], r["base_repeat"], r["controls"])
    f.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["--rejudge"]:
        for case, r in rejudge().items():
            print(case, {g: v["passed"] for g, v in r["gates"].items()})
    else:
        main(sys.argv[1:])
