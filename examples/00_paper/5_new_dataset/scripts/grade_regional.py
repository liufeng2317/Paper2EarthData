"""Grading of the regional NH-SWE extension (nd_ runs).

    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.grade_regional grade <label> [...]     # M1-M3 of finished sessions -> data/grades.json
    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.grade_regional repeat                  # M4 over runs 1-3 -> data/grades.json["m4"]
    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.grade_regional selftest                # M2/M3 on a simulated delivery (the reference itself)

M1: the release gate and the regeneration test of the conversions on a copy of the delivery (regeneration case
`prairie_swe`: 9 stations removed, the other periods shortened). M2: every station's delivered SWE series against the
reference (reference.py), 0.001 mm; differences traced to data preparation (the prepared daily input against
ours) or to construction. M3: MAE and bias against the held-out CanSWE observations. M4: identical series in runs 1-3.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[4] / "examples" / "00_paper" / "5_new_dataset" / "data" / "regional_swe"
ROOT = HERE.parents[4]                       # the repository
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ...common import registry  # noqa: E402
from ...common.cases import code_python, test_python  # noqa: E402
from ...common.grade import gate_reproduction, grading_environment  # noqa: E402
from ...common.registry import read_json  # noqa: E402
from ...common.tools import REGENERATION_TEST  # noqa: E402
from ...common.tools import regeneration_test as rt  # noqa: E402
from . import reference as ref  # noqa: E402

REFS = HERE / "references"
TOL = rt.PRAIRIE_TOL_MM
RUNS = ("nd_nh_swe_1", "nd_nh_swe_2", "nd_nh_swe_3")
PREP_COLS = ["date", "snow_year_start", "snow_depth_m", "f_snd", "calibration_swe_mm", "calibration_f_swe"]


def stations() -> list[str]:
    return sorted(pd.read_csv(ref.AGENT / "stations.csv")["ghcn_id"])  # admitted stations


def _prepared_same(gid: str, out: Path) -> str:
    """The session's prepared daily input of a station against ours: same / differs (what) / missing."""
    p = out / "prepared" / f"{gid}.csv"
    if not p.is_file():
        return "missing"
    try:
        a = pd.read_csv(p)
    except Exception as e:  # noqa: BLE001
        return f"unreadable: {e}"[:120]
    b = pd.read_csv(REFS / "prepared" / f"{gid}.csv.gz")
    if list(a.columns) != PREP_COLS:
        return "differs: columns"
    if list(a["date"].astype(str)) != list(b["date"].astype(str)):
        return f"differs: dates ({len(a)} vs {len(b)})"
    what = []
    if ((a["snow_depth_m"] - b["snow_depth_m"]).abs() > 5e-4).any():
        what.append("snow_depth_m")
    for c in ("snow_year_start", "f_snd", "calibration_f_swe"):
        if (a[c].astype(int) != b[c].astype(int)).any():
            what.append(c)
    ca, cb = a["calibration_swe_mm"], b["calibration_swe_mm"]
    if (ca.isna() != cb.isna()).any() or ((ca - cb).abs() > 5e-4).any():
        what.append("calibration_swe_mm")
    return "same" if not what else "differs: " + ", ".join(what)


def m2(data: Path, out: Path | None) -> dict:
    tables = rt.prairie_tables(data)
    per, n_equal = {}, 0
    for gid in stations():
        r = pd.read_csv(REFS / "m2" / f"{gid}.csv.gz")
        want = r.set_index(r["date"].astype(str))["swe_mm"].astype(float)
        rec: dict = {}
        if gid not in tables:
            rec["status"] = "missing"
        else:
            got = rt.prairie_read(tables[gid])
            if set(got.index) != set(want.index):
                rec.update(status="dates_differ", dates=len(got), expected_dates=len(want),
                           missing=len(set(want.index) - set(got.index)), extra=len(set(got.index) - set(want.index)))
            else:
                d = float((got - want.reindex(got.index)).abs().max())
                rec.update(status="equal" if d <= TOL else "values_differ", max_abs_diff_mm=round(d, 4))
        if out is not None:
            rec["prepared"] = _prepared_same(gid, out)
            if rec["status"] != "equal":
                rec["traced_to"] = "data preparation" if rec["prepared"] != "same" else "construction"
        n_equal += rec["status"] == "equal"
        per[gid] = rec
    return {"stations_equal": n_equal, "stations": len(per), "all_equal": n_equal == len(per), "per_station": per}


def m3(data: Path) -> dict:
    held = pd.read_csv(REFS / "canswe_heldout.csv.gz")
    tables = rt.prairie_tables(data)
    per = {}
    for gid, obs in held.groupby("ghcn_id"):
        if gid in tables:
            per[gid] = ref._scores(rt.prairie_read(tables[gid]), obs.set_index("date")[["swe_mm"]])
    if not per:
        return {"stations": 0}
    s = pd.DataFrame(per).T
    return {"stations": len(per), "obs": int(s["n"].sum()),
            "mae_median": round(float(s["mae"].median()), 1), "mae_range": [float(s["mae"].min()), float(s["mae"].max())],
            "bias_median": round(float(s["bias"].median()), 1),
            "bias_range": [float(s["bias"].min()), float(s["bias"].max())], "per_station": per}


def m1(label: str, graded: Path, inp: Path) -> dict:
    grading_environment("nh_swe")
    from paper2earthdata.check.release import release_gate
    py = code_python("nh_swe")
    reg = registry.run_dir(label) / "regeneration.json"

    def gate_job():
        return release_gate(graded / "deliverables", inp, py, name=label, description="regional SWE product")

    def regen_job():
        p = subprocess.run([test_python("nh_swe"), str(REGENERATION_TEST),
                            "--case", "prairie_swe", "--run-dir", str(graded), "--input-dir", str(inp),
                            "--delivered-dir", str(graded / "deliverables" / "product" / "data"), "--python", py,
                            "--json", str(reg), "--skip-reproduction"], capture_output=True, text=True)
        return read_json(reg, {}) or {"status": "harness_error", "stderr": p.stderr[-600:]}

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        fg, fr = pool.submit(gate_job), pool.submit(regen_job)
        gate, r = fg.result(), fr.result()
    cs = r.get("changed_support") or {}
    return {"level": gate["level"], "blocking": gate["blocking"],
            "checks": {k: {"ok": c["ok"], "level": c["level"], "reason": str(c["reason"])[:300]}
                       for k, c in gate["checks"].items()},
            "reproduction": gate_reproduction(gate["checks"]),
            "regeneration": cs.get("status"), "regeneration_detail": {k: v for k, v in cs.items() if k != "log"}}


def grade(label: str) -> dict:
    d = registry.writable_run_dir(label)
    out = d / "work" / "output"
    delivered = out / "deliverables"
    res: dict = {"label": label}
    if not (delivered / "workflow").is_dir():
        res["status"] = "no deliverables/workflow"
        res["delivered_files"] = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())[:40]
        return res
    graded = d / "graded"
    if graded.exists():
        subprocess.run(["chmod", "-R", "u+w", str(graded)], capture_output=True)
        shutil.rmtree(graded)
    shutil.copytree(delivered, graded / "deliverables", symlinks=True)  # the session's own folder stays untouched
    data = graded / "deliverables" / "product" / "data"
    res["m1"] = m1(label, graded, d / "work" / "input")
    res["m2"] = m2(data, out)
    res["m3"] = m3(data)
    res["supported_run"] = (res["m1"]["level"] in ("L3", "L4")
                            and res["m1"]["regeneration"] in ("ok_exact", "ok_within_tolerance")
                            and res["m2"]["all_equal"])
    return res


def repeat() -> dict:
    """M4: the three runs' delivered series, station by station, identical within 0.001 mm."""
    tabs = {lb: rt.prairie_tables(registry.run_dir(lb) / "graded" / "deliverables" / "product" / "data") for lb in RUNS}
    per = {}
    for gid in stations():
        s = [rt.prairie_read(tabs[lb][gid]) for lb in RUNS if gid in tabs[lb]]
        if len(s) < len(RUNS):
            per[gid] = "missing in a run"
        elif any(set(x.index) != set(s[0].index) for x in s):
            per[gid] = "dates differ"
        else:
            d = max(float((x - s[0].reindex(x.index)).abs().max()) for x in s)
            per[gid] = "identical" if d <= TOL else f"differ (max {d:.3f} mm)"
    n = sum(v == "identical" for v in per.values())
    return {"stations_identical": n, "stations": len(per), "per_station": per}


def selftest() -> dict:
    """M2 and M3 on a simulated delivery: the reference tables themselves (expected: all equal; M3 = dry run)."""
    tmp = Path(tempfile.mkdtemp(prefix="nd_selftest_"))
    for gid in stations():
        shutil.copy2(REFS / "m2" / f"{gid}.csv.gz", tmp / f"swe_{gid}.csv.gz")
    a, b = m2(tmp, None), m3(tmp)
    # a perturbed copy: one station's values shifted, one station missing
    sts = stations()
    t = pd.read_csv(tmp / f"swe_{sts[0]}.csv.gz")
    t["swe_mm"] = t["swe_mm"] + 0.01
    t.to_csv(tmp / f"swe_{sts[0]}.csv.gz", index=False)
    (tmp / f"swe_{sts[1]}.csv.gz").unlink()
    c = m2(tmp, None)
    shutil.rmtree(tmp)
    ok = (a["all_equal"] and c["stations_equal"] == len(sts) - 2
          and c["per_station"][sts[0]]["status"] == "values_differ" and c["per_station"][sts[1]]["status"] == "missing")
    return {"exact_copy_all_equal": a["all_equal"], "perturbed_detected": ok,
            "m3_dry_run": {k: v for k, v in b.items() if k != "per_station"}}


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "grade":
        res = {lb: grade(lb) for lb in sys.argv[2:]}
        registry.update(registry.grades_file, res)
    elif what == "repeat":
        res = {"m4": repeat()}
        registry.merge_json(HERE / "grades.json", res)
    else:
        res = selftest()
    print(json.dumps(res, indent=1, default=str)[:4000])
