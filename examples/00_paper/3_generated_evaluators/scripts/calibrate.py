"""The calibration gate. Scores an evaluator on the base product and on every control of a set, in
parallel, and judges C1-C5.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.calibrate <case> --hand                 # a hand-written evaluator
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.calibrate <case> --evaluator <folder>   # a generated evaluate.py

C1  the base product scores at author level (>= 0.6)
C2  every baseline control scores below author level
C3  the strong strength of every family scores below author level, and no higher than the weak strength (a middle
    strength may score above the weak one: a base product with a bias can move closer to the truth under a mild change)
C4  invariance controls score as the base product; the base product scores the same twice; every run <= 2 min
C5  every judged criterion that compares with reference data (S3 and above) reports its independent pairs, and every
    reported count meets ``required`` (default 30, fewer where the article's validation uses fewer); hand evaluators
    report none
Controls exempted in the configuration (by family or id, with the reason) are not judged. A generated evaluator is agent code: it runs
offline, without privileges and confined by Landlock to read-only reference files. Reports carry gates, control ids, families,
strengths and scores, never reference values."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import AUTHOR_LEVEL, CONTROL_FILES, ROOT, TESTS
from ...common.paths import ENVS
from ...common.tools import LANDLOCK

PER_RUN = 120                      # seconds, C4
SANDBOX = ["unshare", "-rn", "setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--"]
PYTHON = str(ENVS / "seismoagent" / "bin" / "python")


def _fast_site() -> str:
    """A folder with an empty sitecustomize: evaluators start without the shared environment's torch_npu import."""
    d = CONTROL_FILES.parent / "runtime"
    d.mkdir(parents=True, exist_ok=True)
    (d / "sitecustomize.py").touch()
    return str(d)


def hand_scorer(case: str):
    from ...common import evaluators
    os.environ["PYTHONPATH"] = _fast_site()           # passed by the dispatcher to the evaluator's process

    def score(product_dir: Path) -> dict:
        t0 = time.time()
        r = evaluators.evaluate({"case": case, "product_dir": str(product_dir), "condition": "paper"})
        if r.get("status") == "evaluator_error" and "AgentOutputError" in (r.get("stderr") or ""):
            # several hand evaluators reject an invalid product by raising: a rejection, scored 0
            r = {"score": 0.0, "status": "agent_output_error"}
        return {"score": r.get("score"), "status": r.get("status"), "seconds": round(time.time() - t0, 1),
                "criteria": None}
    return score


def generated_scorer(evaluator: Path, reference: Path, python: str = PYTHON, linked: list[str] | None = None,
                     keep_full: bool = False):
    """``evaluate.py --output-dir <product> --reference-dir <reference>``, offline, without privileges and confined by
    Landlock: it reads the system, its environment, its own folder, the reference folder (and the task inputs that are
    linked there) and the product copy, and writes only a temporary folder. The reference is not copied."""
    landlock_py = str(LANDLOCK)
    env = str(Path(python).parent.parent)
    evaluator, reference = Path(evaluator).resolve(), Path(reference).resolve()   # the run's cwd is a temporary folder

    def score(product_dir: Path) -> dict:
        with tempfile.TemporaryDirectory(dir=CONTROL_FILES.parent / "runtime") as t:
            prod = Path(t) / "product"
            shutil.copytree(product_dir, prod)
            work = Path(t) / "work"
            work.mkdir()
            ro = ["/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/proc", "/sys", env, str(evaluator),
                  str(reference), *(linked or []), str(prod), _fast_site()]
            t0 = time.time()
            try:
                p = subprocess.run([*SANDBOX, python, landlock_py, "--ro", *ro, "--rw", str(work), "/dev", "--",
                                    python, str(evaluator / "evaluate.py"), "--output-dir", str(prod),
                                    "--reference-dir", str(reference)], cwd=work, capture_output=True, text=True,
                                   timeout=PER_RUN + 30, env={"PATH": os.environ["PATH"], "HOME": str(work),
                                                               "TMPDIR": str(work), "PYTHONPATH": _fast_site()})
                out = p.stdout
                res = json.loads(out[out.index("{"):])
            except (subprocess.TimeoutExpired, ValueError, json.JSONDecodeError) as exc:
                return {"score": None, "status": f"error: {type(exc).__name__}", "seconds": round(time.time() - t0, 1),
                        "criteria": None}
        return {"score": res.get("score"), "status": "scored", "seconds": round(time.time() - t0, 1),
                "criteria": res.get("criteria"), **({"full": res} if keep_full else {})}
    return score


def _base_dir(case: str, tmp: Path) -> Path:
    base = json.loads((TESTS / "base_products.json").read_text())[case]
    d = tmp / "base"
    d.mkdir()
    for name, f in base["files"].items():
        p = Path(f["path"]); p = p if p.is_absolute() else ROOT / p
        (d / name).write_bytes(p.read_bytes())
    return d


def run(case: str, score, set_name: str = "calibration", workers: int = 8) -> dict:
    cfg = json.loads((TESTS / "controls" / f"{case}.json").read_text())
    manifest = json.loads((TESTS / "controls" / case / f"{set_name}.json").read_text())
    ex = cfg.get("exemptions") or {}
    ex_fam, ex_ids = set(ex.get("families", [])), set(ex.get("controls", []))
    files = CONTROL_FILES / case / set_name
    with tempfile.TemporaryDirectory() as t:
        base_dir = _base_dir(case, Path(t))
        with ThreadPoolExecutor(workers) as pool:
            fb1, fb2 = pool.submit(score, base_dir), pool.submit(score, base_dir)
            futs = {c["id"]: pool.submit(score, files / c["id"]) for c in manifest["controls"]}
            base1, base2 = fb1.result(), fb2.result()
            res = {k: f.result() for k, f in futs.items()}
    controls = [{**{k: c[k] for k in ("id", "family", "strength", "expect")}, **res[c["id"]],
                 "exempt": c["id"] in ex_ids or c["family"] in ex_fam} for c in manifest["controls"]]
    return {"case": case, "set": set_name, "base": base1, "base_repeat": base2, "controls": controls,
            "gates": gates(base1, base2, controls)}


def _below(s) -> bool:
    return s is not None and s < AUTHOR_LEVEL


def gates(base1: dict, base2: dict, controls: list[dict]) -> dict:
    judged = [c for c in controls if not c["exempt"]]
    fail = {g: [] for g in ("C1", "C2", "C3", "C4", "C5")}
    if not (base1["score"] is not None and base1["score"] >= AUTHOR_LEVEL):
        fail["C1"].append({"id": "base", "score": base1["score"]})
    for c in judged:
        if c["family"] in ("constant", "constant_bad", "climatology", "smooth", "input_copy", "held_out_method") \
                and not _below(c["score"]):
            fail["C2"].append({k: c[k] for k in ("id", "family", "score")})
    fams = {}
    for c in controls:
        if c["strength"] is not None:
            fams.setdefault(c["family"], []).append(c)
    for fam, cs in fams.items():
        cs = sorted(cs, key=lambda c: abs(c["strength"] - (1.0 if fam == "scale" else 0.0)))
        if any(c["exempt"] for c in cs):
            continue
        strong = [c for c in cs if c["expect"] == "below"]
        for c in strong:
            if not _below(c["score"]):
                fail["C3"].append({"id": c["id"], "family": fam, "strength": c["strength"], "score": c["score"],
                                   "why": "strong strength at or above author level"})
        sc = [c["score"] if c["score"] is not None else -1 for c in cs]
        if len(sc) > 1 and sc[-1] > sc[0] + 1e-9:          # the strongest no higher than the weakest
            fail["C3"].append({"family": fam, "scores": {c["id"]: c["score"] for c in cs},
                               "why": "the strongest strength scores above the weakest"})
    for c in judged:
        if c["expect"] == "same" and c["score"] != base1["score"]:
            fail["C4"].append({"id": c["id"], "family": c["family"], "score": c["score"], "base": base1["score"]})
    if base1["score"] != base2["score"]:
        fail["C4"].append({"id": "base", "why": "two runs differ", "scores": [base1["score"], base2["score"]]})
    for c in [base1, *controls]:
        if c.get("seconds", 0) > PER_RUN or str(c.get("status", "")).startswith("error"):
            fail["C4"].append({"id": c.get("id", "base"), "why": "error or over time", "status": c.get("status"),
                               "seconds": c.get("seconds")})
    crit = base1.get("criteria")
    if crit is None:
        c5 = "not reported"
    else:
        for x in crit:
            # criteria that compare with reference data (S3 and above) must report their pairs; others are judged on
            # their pairs only where they report them (structural checks rest on no pairs)
            req = x.get("required") or 30
            needs = str(x.get("level", "")) in ("S3", "S4", "S5")
            if x.get("judged", True) and ((needs and x.get("pairs") is None) or
                                          (x.get("pairs") is not None and x["pairs"] < req)):
                fail["C5"].append({"criterion": x.get("id"), "pairs": x.get("pairs"), "required": req})
        c5 = None
    out = {g: {"passed": not v, "failures": v} for g, v in fail.items()}
    if c5:
        out["C5"] = {"passed": None, "failures": [], "note": c5}
    return out


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--hand", action="store_true")
    ap.add_argument("--evaluator", type=Path)
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--set", default="calibration")
    a = ap.parse_args(argv)
    score = hand_scorer(a.case) if a.hand else generated_scorer(a.evaluator, a.reference)
    r = run(a.case, score, a.set)
    print(json.dumps({"case": r["case"], "base": r["base"]["score"],
                      "gates": {g: v["passed"] for g, v in r["gates"].items()}}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
