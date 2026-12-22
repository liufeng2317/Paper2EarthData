"""The three graded parts of a product, as ``grade_product`` (examples/00_paper/common/grade.py) runs them, each callable
on its own:

- the release gate (``paper2earthdata.check.release``), with or without the fresh-environment check;
- the regeneration test on changed support (``examples/00_paper/common/tools/regeneration_test.py``), run offline and without
  capabilities like the gate's own reruns: the evaluation service has network, and the product's code must not;
- the case evaluator with the target-hash copy check (``evaluator_entry``), in a user namespace when the project is
  locked (``privileged``), so that only our own code reads the target.

``grade_delivery`` combines them; on an unlocked tree with ``fresh_env=True, regen=True`` it gives what
``grade_product`` gives.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from ...common.grade import gate_reproduction
from ...common.paths import ENVS

from paper2earthdata.check import sandbox
from ...common.tools import REGENERATION_TEST
from paper2earthdata.check.release import release_gate
from .config import ROOT, code_python, envs


@contextmanager
def case_env(case: str):
    """The settings ``grade_product`` (examples/00_paper/common/grade.py) runs under: product code offline, the case's code
    environment, cached environments."""
    keys = {"PAPER2EARTHDATA_OFFLINE": "1", "CODE_RUN_CONDA_ENV": envs(case)[0], "PAPER2EARTHDATA_ENV_CACHE": "1"}
    old = {k: os.environ.get(k) for k in keys}
    os.environ.update(keys)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def run_gate(case: str, deliverables: Path, input_dir: Path, *, fresh_env: bool, name: str) -> dict:
    with case_env(case):
        g = release_gate(deliverables, input_dir, code_python(case), name=name, independent=fresh_env)
    return {"level": g["level"], "blocking": g["blocking"],
            "checks": {k: {"ok": c["ok"], "level": c["level"], "reason": str(c["reason"])[:2000],
                           **({"infrastructure": True} if c.get("infrastructure") else {})}
                       for k, c in g["checks"].items()}}


def run_regeneration(case: str, workdir: Path, input_dir: Path, data: Path, *, mode: str = "--skip-reproduction",
                     python: str | None = None, out: Path | None = None) -> dict:
    """mode: --skip-reproduction (changed support only, as ``grade_product``) or --reproduction-only (portability
    rerun)."""
    out = out or workdir / "regeneration.json"
    if out.exists():
        out.unlink()
    cmd = [str(ENVS / envs(case)[1] / "bin" / "python"), str(REGENERATION_TEST), "--case", case,
           "--run-dir", str(workdir), "--input-dir", str(input_dir), "--delivered-dir", str(data),
           "--python", python or code_python(case), "--json", str(out), mode]
    with case_env(case):
        p = subprocess.run(sandbox.wrap(cmd), capture_output=True, text=True)
    if not out.is_file():
        return {"status": "harness_error", "stderr": p.stderr[-1500:]}
    return json.loads(out.read_text())


def run_evaluator(case: str, data: Path, *, privileged: bool, generated: dict | None = None) -> dict:
    """{"copy_check": {...}, "evaluator": {...}} from evaluator_entry; in a user namespace when privileged. With
    ``generated`` (an lg session's prepared "evaluator"), its generated evaluator in place of the hand-written one."""
    cmd = [sys.executable, "-m", "examples.00_paper.2_reproduction.scripts.evaluator_entry", "--case", case, "--data", str(data),
           "--also", str(data.parent / "quality" / "records")]
    if generated:
        cmd += ["--generated", generated["dir"], "--reference", generated["reference"]]
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run((["unshare", "-r"] if privileged else []) + cmd, capture_output=True, text=True, env=env)
    try:
        return json.loads(p.stdout[p.stdout.index("{"):])
    except ValueError:
        return {"copy_check": {"ok": None}, "evaluator": {"status": "evaluator_error", "score": None,
                                                         "stderr": p.stderr[-1500:]}}


def grade_delivery(case: str, deliverables: Path, input_dir: Path, workdir: Path, *, fresh_env: bool, regen: bool,
                   privileged: bool, name: str, generated: dict | None = None) -> dict:
    """Gate, regeneration test and evaluator on a copy already made by the caller (``deliverables`` is changed by the
    gate: manifest, reproduction record). Run one after another (a call's layers depend on each other)."""
    data = deliverables / "product" / "data"
    out = {"gate": run_gate(case, deliverables, input_dir, fresh_env=fresh_env, name=name)}
    ev = run_evaluator(case, data, privileged=privileged, generated=generated)
    out["copy_check_targets"], out["evaluator"] = ev.get("copy_check"), ev.get("evaluator")
    if regen:
        r = run_regeneration(case, workdir, input_dir, data)
        out["regeneration"] = r
    return out


def grade_summary(g: dict) -> dict:
    """The fields ``grade_product`` (examples/00_paper/common/grade.py) records, from a grade_delivery result (for comparison with the first-attempt grades)."""
    ev = g.get("evaluator") or {}
    r = g.get("regeneration") or {}
    return {"level": g["gate"]["level"], "blocking": g["gate"]["blocking"],
            "checks": {k: {"ok": c["ok"], "level": c["level"]} for k, c in g["gate"]["checks"].items()},
            "regeneration_test": {"reproduction": gate_reproduction(g["gate"]["checks"]),
                                  "changed_support": (r.get("changed_support") or {}).get("status"),
                                  "status": r.get("status")},
            "score": {"status": ev.get("status"), "score": ev.get("score")}}
