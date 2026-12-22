"""One evaluation call: snapshot → layer 1 rebuild (release gate without a fresh environment) →
copy check → layer 2 alignment and layer 3 scientific level (case evaluator) → layer 4 regeneration (once the level
reaches author level, and from call REGEN_FROM_CALL). A layer that fails stops the layers that depend on it.

The product's code runs only inside the gate and the regeneration test, offline and without capabilities; the
evaluator runs in a user namespace (``privileged``) because the target is locked during a session.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

from ...common.grade import input_root
from ...common.registry import read_json

from . import grading, report
from .config import AUTHOR_LEVEL, REGEN_FROM_CALL

REGEN_OK = ("ok_exact", "ok_within_tolerance")
SCORED = ("scored", "completed")


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def input_hashes(inp: Path) -> dict[str, str]:
    return {str(p.relative_to(inp)): _sha(p) for p in sorted(inp.rglob("*")) if p.is_file()}


def copy_check_inputs(run: Path, deliverables: Path, input_dir: Path) -> list[str]:
    """Problems: a declared input missing from the prepared input folder, or the input folder changed since it was
    prepared (the declared inputs then are not the raw data the session received)."""
    problems = []
    spec = read_json(deliverables / "workflow" / "io_spec.json", {}) or {}
    for i in spec.get("inputs", []):
        name = i.get("name")
        if name and not (input_dir / name).exists():
            problems.append(f"declared input '{name}' is not in the prepared input folder")
    prepared = (read_json(run / "prepared.json", {}) or {}).get("input_sha256") or {}
    now = input_hashes(run / "work" / "input")
    if prepared and now != prepared:
        changed = sorted(k for k in set(prepared) | set(now) if prepared.get(k) != now.get(k))
        problems.append(f"the input folder differs from the prepared one: {changed[:10]}")
    return problems


def regeneration_layer(case: str, workdir: Path, input_dir: Path, data: Path) -> dict:
    r = grading.run_regeneration(case, workdir, input_dir, data)
    cs = dict(r.get("changed_support") or {})
    for k in ("perturbed_dir",):
        cs.pop(k, None)
    status = cs.get("status") or r.get("status")
    from ...common.tools import regeneration_test as rt   # the expected result of the perturbation, stated
    chk = (rt.CASES.get(case) or {}).get("check_changed")
    expected = ((chk.__doc__ or "").strip().removeprefix("Expected = ").strip() if chk else "") or \
        "the delivered output restricted to what the perturbation keeps, every kept value unchanged"
    return {"run": True, "ok": status in REGEN_OK, "status": status, "expected": expected,
            "detail": json.dumps(cs, default=str)[:3000]}


def environment_layer(deliv: Path) -> dict:
    """Whether workflow/environment.yml can be solved on this platform (Python at major.minor), without building it:
    the fresh-environment build itself is left to the final check."""
    from paper2earthdata.check.validate import solve_environment
    ok, how = solve_environment(deliv / "workflow" / "environment.yml")
    return {"ok": ok, "detail": how}


def evaluate_call(run: Path, case: str, call: int, request: str, *, privileged: bool = True) -> dict:
    t0 = time.time()
    snap = run / "snapshots" / str(call)
    if snap.exists():
        subprocess.run(["chmod", "-R", "u+w", str(snap)], capture_output=True)
        shutil.rmtree(snap)
    snap.mkdir(parents=True)
    delivered = run / "work" / "output" / "deliverables"
    rec = {"call": call, "request": request, "case": case, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "snapshot": str(snap), "layers": {}, "author_level_reached": False}
    L = rec["layers"]
    if not (delivered / "workflow").is_dir():
        L["rebuild"] = {"ok": False, "error": "no product: output/deliverables/workflow does not exist"}
        return _finish(rec, t0, None)
    shutil.copytree(delivered, snap / "deliverables", symlinks=True)
    deliv = snap / "deliverables"
    input_dir = input_root(run, delivered)
    data = deliv / "product" / "data"

    gate = grading.run_gate(case, deliv, input_dir, fresh_env=False, name=f"{run.name}_call{call}")
    rec_ok = gate["level"] in ("L3", "L4") and (gate["checks"].get("full_reproduction") or {}).get("ok", False)
    L["rebuild"] = {"ok": bool(rec_ok), "level": gate["level"], "checks": gate["checks"]}
    L["environment"] = environment_layer(deliv)

    problems = copy_check_inputs(run, deliv, input_dir)
    L["copy"] = {"ok": not problems, "problems": problems}
    if not rec_ok or problems:
        return _finish(rec, t0, None)

    generated = (read_json(run / "prepared.json", {}) or {}).get("evaluator")    # an lg session's generated evaluator
    ev = grading.run_evaluator(case, data, privileged=privileged, generated=generated)
    cc = ev.get("copy_check") or {}
    if cc.get("ok") is not True:
        L["copy"] = {"ok": False, "problems": [f"data files identical to target files: {cc.get('identical_to_target')}"
                                               if cc.get("identical_to_target") else f"copy check: {cc.get('reason')}"]}
        return _finish(rec, t0, None)
    e = ev.get("evaluator") or {}
    full = report.whitelist(e.get("full") or {})
    # an evaluator that scored the product: status "scored", or "completed" (VISEA's evaluator)
    scored = e.get("status") in SCORED and e.get("score") is not None
    L["alignment"] = {"ok": scored and not e.get("missing_files"), "status": e.get("status"),
                      "missing_files": e.get("missing_files"), "stderr": e.get("stderr")}
    if not scored:
        return _finish(rec, t0, full)
    score = e.get("score")
    # evaluators name their level and reasons differently (score_level / achieved_level / highest_stage; reason /
    # reason_codes)
    lev = next((full.get(k) for k in ("score_level", "achieved_level", "highest_stage") if full.get(k)), None)
    why = full.get("reason_codes") or full.get("reason")
    L["science"] = {"score": score, "level": lev, "failing": report.failing(full),
                    "reasons": why if isinstance(why, list) else ([why] if why else [])}
    rec["author_level_reached"] = score is not None and score >= AUTHOR_LEVEL

    if rec["author_level_reached"] or call >= REGEN_FROM_CALL:
        L["regeneration"] = regeneration_layer(case, snap, input_dir, data)
    return _finish(rec, t0, full)


def _finish(rec: dict, t0: float, full: dict | None) -> dict:
    rec["seconds"] = round(time.time() - t0, 1)
    rec["evaluator_output"] = full
    rec["text"] = report.text(rec)
    return rec
