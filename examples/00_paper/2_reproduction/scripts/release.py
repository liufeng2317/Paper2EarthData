"""After a session, on the unlocked tree: pick the best evaluated snapshot, run the final check on it
and assemble the release.

    python -m examples.00_paper.2_reproduction.scripts.release <label> ...

Best snapshot (design section 7): among the calls whose rebuild and copy check passed, the highest level; at equal
level a regenerable one first, then the later call. Science first: the release is that snapshot even when the final
check fails, with the failed checks recorded. No snapshot rebuilt → nothing released.

Final check: what ``grade_product`` (examples/00_paper/common/grade.py) runs (full release gate with the fresh environment,
regeneration test, evaluator), and the rebuild of the recorded environment on the full input (``portable_full``,
strict: no relaxed pins).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ...common.grade import input_root
from ...common.registry import read_json

from . import grading
from .config import BEYOND_STUDY, DATA
from .service import calls_done
from .session import run_dir, split

GRADES = DATA / "grades.json"
RETRIES, RETRY_WAIT = 2, 120     # final-check retries after a failure of the machine
RUNNER_DEPS = {"*": ["numpy", "pandas"], ".nc": ["netcdf4"], ".parquet": ["pyarrow"]}   # as grade.RUNNER_DEPS


def best(calls: list[dict]) -> dict | None:
    ok = [c for c in calls if c.get("counted") and (c["layers"].get("rebuild") or {}).get("ok")
          and (c["layers"].get("copy") or {}).get("ok")]
    if not ok:
        return None

    def key(c):
        s = (c["layers"].get("science") or {}).get("score")
        regen = (c["layers"].get("regeneration") or {}).get("ok") is True
        return (s if s is not None else -1, regen, c["call"])
    return max(ok, key=key)


def portable_full(case: str, deliverables: Path, input_dir: Path, workdir: Path) -> dict:
    """grade.portable_full (examples/00_paper/common) on a delivery folder: a fresh environment from environment.yml alone
    (Python at major.minor, the contract runner's dependencies added) reruns the delivery on the full input."""
    import yaml
    from paper2earthdata.check.validate import fresh_environment
    env_file = deliverables / "workflow" / "environment.yml"
    if not env_file.is_file():
        return {"status": "no environment.yml"}
    env = yaml.safe_load(env_file.read_text()) or {}
    deps = [re.sub(r"^(python\s*=\s*\d+\.\d+)\.\d+$", r"\1", x) if isinstance(x, str) else x
            for x in env.get("dependencies") or []]
    have = {re.split(r"[=<> ]", x)[0].lower() for x in deps if isinstance(x, str)}
    for x in deps:
        if isinstance(x, dict):
            have |= {re.split(r"[=<> ]", q)[0].lower() for q in x.get("pip", [])}
    data = deliverables / "product" / "data"
    suffixes = {p.suffix.lower() for p in data.rglob("*") if p.is_file()}
    need = RUNNER_DEPS["*"] + [q for sfx, qs in RUNNER_DEPS.items() if sfx in suffixes for q in qs]
    added = [q for q in need if q not in have and not (q == "netcdf4" and "netcdf4" in have)]
    env["dependencies"] = deps + added
    spec = workdir / "environment_portability_check.yml"
    spec.write_text(yaml.safe_dump(env))
    with grading.case_env(case), fresh_environment(spec) as (python, how):
        res = {"added_by_checker": added, "built": python is not None, "how": how[:400]}
        if python:
            r = grading.run_regeneration(case, workdir, input_dir, data, mode="--reproduction-only", python=python,
                                         out=workdir / "portability_full_input.json")
            rr = r.get("reproduction") or {}
            res.update(status=rr.get("status"), cause=rr.get("cause"))
        else:
            res["status"] = "environment not built"
    return res


def release(label: str) -> dict:
    case, _ = split(label)
    d = run_dir(label)
    calls = [c for c in calls_done(d) if c.get("counted")]
    b = best(calls)
    out = {"label": label, "case": case, "calls": len(calls),
           "levels": [(c["layers"].get("science") or {}).get("score") for c in calls]}
    if b is None:
        out["released"] = None
        return out
    rel = d / "release"
    if rel.exists():
        subprocess.run(["chmod", "-R", "u+w", str(rel)], capture_output=True)
        shutil.rmtree(rel)
    rel.mkdir()
    shutil.copytree(Path(b["snapshot"]) / "deliverables", rel / "deliverables", symlinks=True)
    for f in ("manifest.json",):          # the in-session gate's manifest is rewritten by the final gate
        (rel / "deliverables" / f).unlink(missing_ok=True)
    diag = d / "work" / "output" / "diagnosis"
    if diag.is_dir():
        shutil.copytree(diag, rel / "diagnosis")
    check = rel / "final_check"
    check.mkdir()
    graded = check / "deliverables"
    shutil.copytree(rel / "deliverables", graded, symlinks=True)
    input_dir = input_root(d, d / "work" / "output" / "deliverables")
    t0 = time.time()
    generated = (read_json(d / "prepared.json", {}) or {}).get("evaluator")      # lg: the evaluator of the session
    g = grading.grade_delivery(case, graded, input_dir, check, fresh_env=True, regen=True, privileged=False,
                               name=f"{label}_final", generated=generated)
    for _ in range(RETRIES):   # a failure of the machine (download, network) is retried, never read as the product's
        if not (g["gate"]["checks"].get("independent_environment") or {}).get("infrastructure"):
            break
        time.sleep(RETRY_WAIT)
        g["gate"] = grading.run_gate(case, graded, input_dir, fresh_env=True, name=f"{label}_final")
    port = portable_full(case, rel / "deliverables", input_dir, check)
    for _ in range(RETRIES):
        if not str(port.get("how", "")).startswith("infrastructure"):
            break
        time.sleep(RETRY_WAIT)
        port = portable_full(case, rel / "deliverables", input_dir, check)
    infra = [k for k, bad in (("independent_environment", (g["gate"]["checks"].get("independent_environment") or {})
                               .get("infrastructure")), ("portable", str(port.get("how", "")).startswith("infrastructure")))
             if bad]
    if infra:
        out["not_checked_infrastructure"] = infra
    out.update(released=b["call"], seconds=round(time.time() - t0, 1), final=grading.grade_summary(g), portable=port)
    if generated and case not in BEYOND_STUDY:   # lg: graded by the hand-written evaluator as well (comparison; beyond the study has none)
        h = grading.run_evaluator(case, graded / "product" / "data", privileged=False).get("evaluator") or {}
        out["hand_evaluator"] = {"status": h.get("status"), "score": h.get("score")}
    (rel / "release.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    grades = json.loads(GRADES.read_text()) if GRADES.is_file() else {}
    grades[label] = out
    GRADES.write_text(json.dumps(grades, indent=1, default=str) + "\n")
    return out


if __name__ == "__main__":
    print(json.dumps({lb: release(lb) for lb in sys.argv[1:]}, indent=1, default=str))
