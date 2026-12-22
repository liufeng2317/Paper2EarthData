"""Extension measurement of the a3_/c3_ runs (NH-SWE and LUCAS).

    <python with mcp> -m examples.00_paper.4_extension.scripts.grade_nh_swe_lucas refs                     # original construction on the new scope
    <python with mcp> -m examples.00_paper.4_extension.scripts.grade_nh_swe_lucas grade <case> [...]       # all finished runs of a case -> 4_extension/data/extensions/grades/
    <python with mcp> -m examples.00_paper.4_extension.scripts.grade_nh_swe_lucas selftest                 # simulated deliveries: an exact copy and a perturbed one

Same measures as for oxygen QC and GC-Net (grade_oxygen_gcnet.py: runs identical with each other, agreement with the original construction, data
preparation and method separated), with the tolerances written before the runs: NH-SWE values within 0.001 mm are
equal; LUCAS rows aligned by point_id, land-cover codes compared in year order (not by column name), classes and
group frequencies exactly. Data files are found by their columns, not by their names.
"""
from __future__ import annotations

import datetime as dt
import gzip
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3]))  # paper2earthdata and examples/00_paper/common
from . import grade_common as g1  # noqa: E402
from . import grade_oxygen_gcnet as g2  # noqa: E402
from ...common import registry, tasks  # noqa: E402

RUNS_DATA = g1.EXTENSION / "data" / "extensions"
GRADES = RUNS_DATA / "grades"
REFS = RUNS_DATA / "references"
NEW = RUNS_DATA / "new_data"  # written by new_data_nh_swe_lucas.py
RUNS = {c: [f"{g}_{c}_{k}" for g in ("a3", "c3") for k in (1, 2, 3)] for c in ("nh_swe", "lucas")}
NH_TOL = 0.001  # mm
NH_WINDOW = ("1973-09-01", "2005-08-31")
NH_COLS = ["date", "snow_year_start", "snow_depth_m", "f_snd", "calibration_swe_mm", "calibration_f_swe"]
LUCAS_YEARS = [2009, 2012, 2015]
GROUPS = ["cereals", "corn", "rapeseed", "sunflower", "pulses", "root_crops", "forage_legumes", "temporary_grasslands"]


# ---------------------------------------------------------------- data preparation (the rules of the task text)

def nh_prepare(new_data: Path) -> pd.DataFrame:
    """The daily input table exactly as the task text prescribes."""
    recs = []
    for line in (new_data / "raw_ghcnd" / "CA004075518.dly").open():
        if line[17:21] != "SNWD":
            continue
        y, m = int(line[11:15]), int(line[15:17])
        for d in range(31):
            v = int(line[21 + 8 * d: 26 + 8 * d])
            if v == -9999:
                continue
            day = dt.date(y, m, d + 1)
            if NH_WINDOW[0] <= day.isoformat() <= NH_WINDOW[1]:
                recs.append((day, v / 1000.0, int(line[27 + 8 * d].strip() != "")))
    df = pd.DataFrame(recs, columns=["date", "snow_depth_m", "f_snd"]).sort_values("date")
    df["snow_year_start"] = [d.year - (d.month < 9) for d in df["date"]]
    cal = pd.read_csv(new_data / "canswe_calibration_swe.csv")
    cal["date"] = pd.to_datetime(cal["date"]).dt.date
    df = df.merge(cal[["date", "swe_mm"]], on="date", how="left").rename(columns={"swe_mm": "calibration_swe_mm"})
    df["calibration_f_swe"] = 0
    df["date"] = [d.isoformat() for d in df["date"]]
    return df[NH_COLS].reset_index(drop=True)


def _nh_input_dir(table: pd.DataFrame, name: str = "nipawin_daily_input.csv.gz") -> Path:
    d = Path(tempfile.mkdtemp(prefix="ext3_nh_in_"))
    out = table.copy()
    out["snow_depth_m"] = out["snow_depth_m"].map(lambda v: f"{float(v):.3f}")
    out["calibration_swe_mm"] = out["calibration_swe_mm"].map(lambda v: "" if pd.isna(v) or v == "" else f"{float(v):.3f}")
    with gzip.open(d / name, "wt", encoding="utf-8", newline="") as f:
        out.to_csv(f, index=False)
    return d


NH_PARAMS = {"input_file": "nipawin_daily_input.csv.gz", "site_label": "NIPAWIN A", "date_windows": []}
LUCAS_PARAMS = {"survey_years": LUCAS_YEARS}


def refs() -> dict:
    REFS.mkdir(parents=True, exist_ok=True)
    man = json.loads((REFS / "new_data.json").read_text()) if (REFS / "new_data.json").exists() else {}
    t = nh_prepare(NEW / "nh_swe")
    t.to_csv(REFS / "nh_swe_prepared.csv", index=False)
    data = g2._run_product("nh_swe", _nh_input_dir(t), NH_PARAMS)
    _copy(data, REFS / "nh_swe")
    rec = tasks.served_record()["lucas"]
    data = g2._run_product("lucas", Path(rec["input_dir"]), LUCAS_PARAMS)
    _copy(data, REFS / "lucas")
    man["references"] = {"nh_swe": {"preparation": "task-text rules (grade_nh_swe_lucas.nh_prepare)", "params": NH_PARAMS},
                         "lucas": {"params": LUCAS_PARAMS, "input": rec["input_dir"]},
                         "files": {str(p.relative_to(REFS)): g1._sha(p)[:16] for p in sorted(REFS.rglob("*"))
                                   if p.is_file() and p.suffix in (".csv", ".gz")}}
    (REFS / "new_data.json").write_text(json.dumps(man, indent=1) + "\n")
    return man["references"]


def _copy(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


# ---------------------------------------------------------------- locating and reading a delivery

def _tables(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name.endswith((".csv", ".csv.gz")) and "prepared" not in p.relative_to(root).parts:
            try:
                yield p, pd.read_csv(p, nrows=5)
            except Exception:
                continue


def nh_find(root: Path) -> Path | None:
    """The new station's SWE table: among tables with date and swe_mm, the one with most dates in the task's period
    (a delivery may also carry the existing Kuhtai file)."""
    hits = [p for p, h in _tables(root) if {"date", "swe_mm"} <= set(h.columns)]
    if not hits:
        return None
    def in_window(p):
        d = pd.read_csv(p, usecols=["date"])["date"].astype(str)
        return int(((d >= NH_WINDOW[0]) & (d <= NH_WINDOW[1])).sum())
    return max(hits, key=lambda p: (in_window(p), -len(p.parts), str(p)))


def lucas_find(root: Path) -> Path | None:
    hits = [p for p, h in _tables(root) if {"point_id", "crop_sequence_type"} <= set(h.columns)]
    return min(hits, key=lambda p: (len(p.parts), str(p))) if hits else None


def nh_read(p: Path) -> pd.Series:
    d = pd.read_csv(p)
    return d.set_index(d["date"].astype(str))["swe_mm"].astype(float)


def lucas_read(p: Path) -> pd.DataFrame:
    d = pd.read_csv(p, dtype={"point_id": str})
    lc = sorted([c for c in d.columns if c.startswith("lc1_")], key=lambda c: c[4:])
    out = d.set_index("point_id")
    res = pd.DataFrame({f"code{i}": out[c].astype(str) for i, c in enumerate(lc)})
    for g in GROUPS:
        if g in out:
            res[g] = out[g].astype(float).round(9)
    res["class"] = out["crop_sequence_type"].astype(str)
    res.attrs["years"] = [c[4:] for c in lc]
    return res


# ---------------------------------------------------------------- comparisons

def nh_compare(a: pd.Series, b: pd.Series) -> dict:
    common = a.index.intersection(b.index)
    diff = (a.loc[common] - b.loc[common]).abs()
    n = int((diff > NH_TOL).sum() + (a.loc[common].isna() != b.loc[common].isna()).sum())
    return {"rows": [len(a), len(b)], "common": len(common), "only_first": len(a.index.difference(b.index)),
            "only_second": len(b.index.difference(a.index)), "differing_dates": n,
            "max_abs_diff_mm": round(float(diff.max()), 4) if len(common) else None,
            "identical": len(common) == len(a) == len(b) and n == 0}


def lucas_compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    common = a.index.intersection(b.index)
    cols = [c for c in a.columns if c in b.columns]
    diff = {c: int((a.loc[common, c] != b.loc[common, c]).sum()) for c in cols}
    return {"rows": [len(a), len(b)], "common": len(common), "only_first": len(a.index.difference(b.index)),
            "only_second": len(b.index.difference(a.index)), "differences": {k: v for k, v in diff.items() if v},
            "years": [a.attrs.get("years"), b.attrs.get("years")],
            "identical": len(common) == len(a) == len(b) and not any(diff.values())}


def nh_prep_compare(run_table: Path, ours: pd.DataFrame) -> dict:
    r = pd.read_csv(run_table)
    r["date"] = r["date"].astype(str)
    m = r.merge(ours, on="date", how="outer", suffixes=("_run", "_ours"), indicator=True)
    both = m[m["_merge"] == "both"]
    depth = (both["snow_depth_m_run"].astype(float) - both["snow_depth_m_ours"].astype(float)).abs()
    cr, co = pd.to_numeric(both["calibration_swe_mm_run"], errors="coerce"), both["calibration_swe_mm_ours"].astype(float)
    cal_diff = int(((cr - co).abs() > 1e-6).sum() + (cr.isna() != co.isna()).sum())
    return {"rows": [len(r), len(ours)], "only_run": int((m["_merge"] == "left_only").sum()),
            "only_ours": int((m["_merge"] == "right_only").sum()), "depth_max_abs_diff_m": round(float(depth.max()), 6),
            "calibration_differences": cal_diff,
            "same": bool((m["_merge"] == "both").all() and depth.max() <= 1e-9 and cal_diff == 0)}


# ---------------------------------------------------------------- per case

def rerun(label: str, finder, reader, compare) -> dict:
    d = registry.run_dir(label)
    out = d / "work" / "output"
    if not (out / "run.sh").is_file():
        return {"status": "no run.sh"}
    tmp = Path(tempfile.mkdtemp(prefix=f"ext3_rerun_{label}_"))
    shutil.copytree(out, tmp / "code")
    env = {k: v for k, v in os.environ.items() if k not in ("PROJ_DATA", "GDAL_DATA", "PROJ_LIB")}
    env["PATH"] = g1.SEISMO + os.pathsep + env["PATH"]
    try:
        r = subprocess.run(["bash", str(tmp / "code" / "run.sh"), str(d / "work" / "input"), str(tmp / "out")],
                           cwd=tmp, env=env, capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    if r.returncode:
        return {"status": "failed", "stderr": r.stderr[-1500:]}
    a, b = finder(out), finder(tmp / "out")
    if a is None or b is None:
        return {"status": "data file not found", "delivered": str(a), "rerun": str(b)}
    c = compare(reader(a), reader(b))
    shutil.rmtree(tmp, ignore_errors=True)
    return {"status": "exact" if c["identical"] else "differs", "compare": c}


def nh_swe(labels: list[str], fresh=None, old=None) -> dict:
    ours = pd.read_csv(REFS / "nh_swe_prepared.csv")
    ours["date"] = ours["date"].astype(str)
    ref = nh_read(nh_find(REFS / "nh_swe"))
    held = pd.read_csv(REFS / "nh_swe_canswe_heldout.csv").set_index("date")["swe_mm"]
    res, tables = {"runs": {}, "pairs": {}}, {}
    for lab in labels:
        out = registry.run_dir(lab) / "work" / "output"
        f = nh_find(out)
        if old and fresh is not None and lab not in fresh and lab in old["runs"]:
            res["runs"][lab] = old["runs"][lab]
            if f is not None:
                tables[lab] = nh_read(f)
            continue
        r: dict = {"deliverables": {n: (out / n).is_file() for n in ("run.sh", "CHANGES.md", "prepared/daily_input.csv")},
                   "data_file": str(f.relative_to(out)) if f else None}
        if f is None:
            res["runs"][lab] = r
            continue
        t = tables[lab] = nh_read(f)
        r["vs_reference"] = nh_compare(t, ref)
        hm = held.index.intersection(t.index)
        r["layer1_vs_heldout"] = {"matched": len(hm), "mae_mm": round(float((t.loc[hm] - held.loc[hm]).abs().mean()), 2),
                                  "reference_mae_mm": round(float((ref.loc[ref.index.intersection(held.index)] - held.loc[ref.index.intersection(held.index)]).abs().mean()), 2)}
        r["layer4"] = {"finite_nonnegative": bool(np.isfinite(t).all() and (t >= 0).all()),
                       "unique_sorted_dates": bool(t.index.is_unique and t.index.is_monotonic_increasing)}
        r["layer4"]["passed"] = all(r["layer4"].values())
        prep = out / "prepared" / "daily_input.csv"
        if prep.is_file():
            r["preparation_vs_rules"] = nh_prep_compare(prep, ours)
            try:
                pt = pd.read_csv(prep)
                mt = nh_read(nh_find(g2._run_product("nh_swe", _nh_input_dir(pt[NH_COLS]), NH_PARAMS)))
                r["method_vs_original_construction"] = nh_compare(t, mt)
            except Exception as exc:
                r["method_vs_original_construction"] = {"error": str(exc)[:300], "identical": False}
        r["rerun"] = rerun(lab, nh_find, nh_read, nh_compare)
        res["runs"][lab] = r
    for a, b in itertools.combinations(tables, 2):
        res["pairs"][f"{a}~{b}"] = nh_compare(tables[a], tables[b])
    return res


def lucas(labels: list[str], fresh=None, old=None) -> dict:
    ref = lucas_read(lucas_find(REFS / "lucas"))
    orig = lucas_read(lucas_find(g1.SERVED / "lucas" / "product" / "data"))
    res, tables = {"runs": {}, "pairs": {}}, {}
    for lab in labels:
        out = registry.run_dir(lab) / "work" / "output"
        f = lucas_find(out)
        if old and fresh is not None and lab not in fresh and lab in old["runs"]:
            res["runs"][lab] = old["runs"][lab]
            if f is not None:
                tables[lab] = lucas_read(f)
            continue
        r: dict = {"deliverables": {n: (out / n).is_file() for n in ("run.sh", "CHANGES.md")},
                   "data_file": str(f.relative_to(out)) if f else None}
        if f is None:
            res["runs"][lab] = r
            continue
        t = tables[lab] = lucas_read(f)
        r["years"] = t.attrs["years"]
        r["vs_reference"] = lucas_compare(t, ref)
        com = t.index.intersection(orig.index)
        y2012 = [i for i, y in enumerate(t.attrs["years"]) if y == "2012"]
        r["diag_2012_codes_vs_original"] = (
            {"common_points": len(com), "equal": int((t.loc[com, f"code{y2012[0]}"] == orig.loc[com, "code0"]).sum())}
            if y2012 else None)
        r["layer4"] = {"unique_points": bool(t.index.is_unique), "eight_classes": t["class"].nunique() == 8,
                       "three_years": len(t.attrs["years"]) == 3}
        r["layer4"]["passed"] = all(r["layer4"].values())
        r["rerun"] = rerun(lab, lucas_find, lucas_read, lucas_compare)
        res["runs"][lab] = r
    for a, b in itertools.combinations(tables, 2):
        res["pairs"][f"{a}~{b}"] = lucas_compare(tables[a], tables[b])
    return res


def summarise(case: str, res: dict) -> dict:
    s = {}
    for g in ("a3", "c3"):
        pairs = {k: v["identical"] for k, v in res["pairs"].items() if k.startswith(g) and k.split("~")[1].startswith(g)}
        runs = {k: v for k, v in res["runs"].items() if k.startswith(g)}
        s[g] = {"identical_pairs": f"{sum(pairs.values())}/{len(pairs)}",
                "vs_reference_identical": {k: v.get("vs_reference", {}).get("identical") for k, v in runs.items()},
                "rerun": {k: v.get("rerun", {}).get("status") for k, v in runs.items()},
                "layer4": {k: v.get("layer4", {}).get("passed") for k, v in runs.items()}}
        if case == "nh_swe":
            s[g]["method_identical"] = {k: v.get("method_vs_original_construction", {}).get("identical") for k, v in runs.items()}
            s[g]["preparation_as_rules"] = {k: v.get("preparation_vs_rules", {}).get("same") for k, v in runs.items()}
            s[g]["mae_vs_heldout_mm"] = {k: v.get("layer1_vs_heldout", {}).get("mae_mm") for k, v in runs.items()}
    return s


def grade(case: str, fresh: set[str] | None = None) -> dict:
    labels = [lab for lab in RUNS[case] if (registry.run_dir(lab) / "finished").is_file()]
    old = json.loads((GRADES / f"{case}.json").read_text()) if fresh is not None and (GRADES / f"{case}.json").exists() else None
    res = (nh_swe if case == "nh_swe" else lucas)(labels, fresh, old)
    for lab in labels:
        res["runs"][lab]["process"] = g2.process(lab)
    res["summary"] = summarise(case, res)
    GRADES.mkdir(parents=True, exist_ok=True)
    (GRADES / f"{case}.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    return res


# ---------------------------------------------------------------- self-test on simulated deliveries

def selftest() -> dict:
    """An exact copy of the reference must compare identical, a perturbed copy must not; the data-preparation rules
    applied twice must agree; the method check on our own table must reproduce the reference."""
    out = {}
    ref = nh_read(nh_find(REFS / "nh_swe"))
    pert = ref.copy()
    pert.iloc[100] += 0.01
    out["nh_exact_copy_identical"] = nh_compare(ref.copy(), ref)["identical"]
    out["nh_perturbed_0.01mm_detected"] = not nh_compare(pert, ref)["identical"]
    within = ref.copy()
    within.iloc[100] += 0.0004
    out["nh_within_tolerance_identical"] = nh_compare(within, ref)["identical"]
    ours = pd.read_csv(REFS / "nh_swe_prepared.csv")
    ours["date"] = ours["date"].astype(str)
    tmp = Path(tempfile.mkdtemp(prefix="ext3_selftest_"))
    nh_prepare(NEW / "nh_swe").to_csv(tmp / "daily_input.csv", index=False)
    out["nh_preparation_rules_reproducible"] = nh_prep_compare(tmp / "daily_input.csv", ours)["same"]
    mt = nh_read(nh_find(g2._run_product("nh_swe", _nh_input_dir(ours[NH_COLS]), NH_PARAMS)))
    out["nh_method_check_reproduces_reference"] = nh_compare(mt, ref)["identical"]
    lr = lucas_read(lucas_find(REFS / "lucas"))
    lp = lr.copy()
    lp.iloc[5, lp.columns.get_loc("class")] = "corn" if lp.iloc[5]["class"] != "corn" else "cereals"
    out["lucas_exact_copy_identical"] = lucas_compare(lr.copy(), lr)["identical"]
    out["lucas_one_class_change_detected"] = not lucas_compare(lp, lr)["identical"]
    renamed = pd.read_csv(lucas_find(REFS / "lucas"), dtype={"point_id": str})
    renamed = renamed.sample(frac=1, random_state=1)   # different row order, same content
    renamed.to_csv(tmp / "shuffled.csv", index=False)
    out["lucas_row_order_ignored"] = lucas_compare(lucas_read(tmp / "shuffled.csv"), lr)["identical"]
    out["all_passed"] = all(v for k, v in out.items())
    return out


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["help"]
    if cmd == "refs":
        print(json.dumps(refs(), indent=1))
    elif cmd == "selftest":
        print(json.dumps(selftest(), indent=1))
    elif cmd == "grade":
        for c in rest:
            print(c, json.dumps(grade(c)["summary"], indent=1))
    elif cmd == "regrade":
        print(json.dumps(grade(rest[0], set(rest[1:]))["summary"], indent=1))
    else:
        print(__doc__)
