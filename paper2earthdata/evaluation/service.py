"""The evaluation service: it runs outside the agent's reach, answers each ``./evaluate`` request from the working
folder and keeps the count, so that the agent sees the reports but never the evaluator or its reference data.

Each call (at most ``max_calls``):
  1. the product in output/deliverables is copied and checked as ``paper2earthdata check`` does (without a fresh
     environment); below L3 the report lists what failed and the call ends there;
  2. its data are scored by the evaluator; the report gives the score, whether it reaches author level, and each
     stage with its reasons and measured values;
  3. at author level, or at the last call, the workflow is rerun on the evaluator's changed inputs (regeneration test,
     when the evaluator has changed_inputs/). Release is advised when the product is at author level and regenerates.
After a report below author level, the next request is refused without counting until the agent has written a
diagnosis of it, ``output/diagnosis/<k>.md`` with the sections of DIAGNOSIS (and, from the second diagnosis on, PREVIOUS).
The calls and the copies of the product are kept in the state folder (default: <workspace>.evaluation/ beside it).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

from .score import score, settings, summary, text

DIAGNOSIS = ("Symptoms", "Changes", "Expected effect")
PREVIOUS = "Previous expectation"   # whether the expected effect of the previous diagnosis came about


def _calls(state: Path) -> list[dict]:
    f = state / "calls.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.is_file() else []


def _missing_sections(f: Path, k: int) -> list[str]:
    need = (*DIAGNOSIS, PREVIOUS) if k >= 2 else DIAGNOSIS
    found = set(re.findall(r"^#+\s*(.+?)\s*$", f.read_text(errors="replace"), re.M)) if f.is_file() else set()
    return [s for s in need if s not in found]


def instructions(author_level: float) -> str:
    """The paragraph added to AGENTS.md by ``paper2earthdata init --evaluate``."""
    return f"""## Evaluate the product

Once the product reaches L3, run `./evaluate`. A service outside this folder checks the product and scores its data
against the published dataset with an evaluator you cannot see; the score runs from 0 to 1 in stages, and {author_level}
is the level of the published dataset (author level). The evaluations are limited; each report says how many are
left. After each report that does not
reach author level, write `output/diagnosis/<k>.md` (k: the number of the report) with the sections
{", ".join(f"`## {s}`" for s in DIAGNOSIS)} (from the second diagnosis on also `## {PREVIOUS}`: whether the expected
effect of the previous one came about), revise the construction according to the article and evaluate again. The
service also reruns the workflow on changed inputs; a workflow that fixes its input in the code fails there. Release the
product when the report says so, or when the evaluations are used up.
"""


def answer(workspace: Path, state: Path, evaluator: Path, reference: Path | None, python: str, max_calls: int,
           author_level: float) -> tuple[str, dict]:
    calls = [c for c in _calls(state) if c.get("counted")]
    k = len(calls) + 1
    if k > max_calls:
        return f"REFUSED: all {max_calls} evaluations are used. The product is final; release it.", {"counted": False}
    if k > 1 and not calls[-1].get("author_level"):
        missing = _missing_sections(workspace / "output" / "diagnosis" / f"{k - 1}.md", k - 1)
        if missing:
            return (f"REFUSED (not counted): write output/diagnosis/{k - 1}.md with the sections "
                    f"{', '.join('## ' + s for s in missing)} before the next evaluation."), {"counted": False}
    snap = state / "snapshots" / str(k)
    shutil.rmtree(snap, ignore_errors=True)
    shutil.copytree(workspace / "output" / "deliverables", snap, symlinks=True)
    from ..check.validate import validate_product
    check = validate_product(snap, workspace / "input", python, independent=False)
    head = f"EVALUATION {k} of {max_calls} ({max_calls - k} left)"
    lines = [head, "", f"1. Product check: {check['level']}"]
    rec = {"counted": True, "call": k, "level": check["level"]}
    failed = [f"   {name}: {c.get('reason')}" for name, c in check["checks"].items()
              if not c.get("ok") and c.get("level") in ("L0", "L1", "L2", "L3")]
    if check["level"] not in ("L3", "L4"):
        lines += failed + ["", "The product is below L3, so its data were not scored. Fix it until "
                                "`paper2earthdata check output/deliverables --input input` reports L3"
                                + (f", write output/diagnosis/{k}.md" if k < max_calls else "") + " and evaluate again."]
        return "\n".join(lines) + "\n", rec
    summ = summary(score(snap, evaluator, reference, python), author_level)
    rec.update(score=summ["score"], author_level=summ["author_level"], stages=summ["stages"])
    lines += ["", "2. " + text(summ, author_level)[0], *text(summ, author_level)[1:], ""]
    regen = None
    from .regeneration import changed_inputs
    if changed_inputs(evaluator) and (summ["author_level"] or k == max_calls):
        from .regeneration import test as regeneration_test
        regen = regeneration_test(snap, evaluator, python)
        rec["regeneration"] = regen
        lines += ["3. Regeneration on changed inputs: " + ("passed" if all(r["passed"] for r in regen) else "FAILED"),
                  *[f"   {r['name']} ({r['kind']}): {'passed' if r['passed'] else 'failed'}, {r['reason']}" for r in regen], ""]
    if summ["author_level"] and regen is not None and not all(r["passed"] for r in regen):
        msg = "The data reach author level, but the workflow does not regenerate on changed input."
        if k < max_calls:
            msg += f" Remove what fixes the input in the code, write output/diagnosis/{k}.md and evaluate again."
            rec["author_level"] = False         # the next request needs a diagnosis
        else:
            msg += " The evaluations are used up: release the product as it is."
        lines.append(msg)
    elif summ["author_level"]:
        lines.append("The product reaches author level: release it.")
    elif k < max_calls:
        lines.append(f"Write output/diagnosis/{k}.md ({', '.join(DIAGNOSIS)}"
                     + (f", {PREVIOUS}" if k >= 2 else "") + "), revise the construction and evaluate again.")
    else:
        lines.append("The evaluations are used up: release the product as it is.")
    return "\n".join(lines) + "\n", rec


def serve(workspace: Path, evaluator: Path, reference: Path | None = None, state: Path | None = None,
          python: str = sys.executable, max_calls: int | None = None, author_level: float | None = None,
          poll: float = 2.0) -> None:
    """Answer requests until <state>/stop exists (or the process is stopped)."""
    s = settings()
    max_calls = max_calls or s["max_calls"]
    author_level = author_level if author_level is not None else s["author_level"]
    workspace, evaluator = Path(workspace).resolve(), Path(evaluator).resolve()
    state = Path(state).resolve() if state else workspace.with_name(workspace.name + ".evaluation")
    req, resp = workspace / ".evaluate" / "requests", workspace / ".evaluate" / "responses"
    for d in (req, resp, state):
        d.mkdir(parents=True, exist_ok=True)
    print(f"evaluation service: {workspace} (state {state}, at most {max_calls} evaluations)", flush=True)
    while not (state / "stop").exists():
        for r in sorted(req.glob("*.json")):
            rid = r.stem
            if (resp / f"{rid}.txt").exists():
                continue
            t0 = time.time()
            try:
                txt, rec = answer(workspace, state, evaluator, reference, python, max_calls, author_level)
            except Exception:
                txt, rec = "EVALUATION FAILED (not counted): " + traceback.format_exc()[-1500:], {"counted": False}
            rec.update(id=rid, seconds=round(time.time() - t0, 1))
            with (state / "calls.jsonl").open("a") as fh:
                fh.write(json.dumps(rec, default=str) + "\n")
            (resp / f"{rid}.json").write_text(json.dumps(rec, indent=1, default=str) + "\n")
            (resp / f"{rid}.txt").write_text(txt)       # written last: the client waits for it
            print(f"  {rid}: {txt.splitlines()[0]}", flush=True)
        time.sleep(poll)
