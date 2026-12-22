"""Shared grading of the extensions (used by grade_oxygen_gcnet.py and grade_nh_swe_lucas.py), and the reference of the oxygen QC
extension: the original workflow (the served product, unchanged) rerun on the new data after mechanical preparation.

    PYTHONPATH=. python -m examples.00_paper.4_extension.scripts.grade_common refs   # writes 4_extension/data/extensions/references/ (data not committed)

Per dataset: accuracy against independent data where it exists, continuity of the original windows (GC-Net), the
reference rerun (oxygen QC), the case evaluator's structural checks on the extended range, coverage of the new range,
and whether the delivered run.sh rebuilds the delivered dataset.
"""
from __future__ import annotations

import hashlib
import json
import math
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
from ...common import launch, registry, tasks  # noqa: E402
from ...common.paths import ENVS, EXPERIMENTS  # noqa: E402

EXTENSION = EXPERIMENTS / "4_extension"

EXT = launch.EXTENSION_DATA  # <key>/extension: each dataset's extension material
REFS = EXTENSION / "data" / "extensions" / "references"       # layer-3 references (data not committed; hashes in manifest.json)
SEISMO = str(ENVS / "seismoagent" / "bin")
SERVED = launch.SERVED
GCNET_L1 = (EXT / "gcnet/extension/runs/gcnet_multistation_hourly_product_full-v1/exp/"
            "01_construct_gcnet_hourly_qc_product/outputs/full_greenland_l1/hourly")
GCNET_L1_FILES = {"EGRIP": "EastGRIP.csv", "SWISS_CAMP": "SwissCamp.csv", "DYE2": "DYE-2.csv", "GITS": "GITS.csv"}
GCNET_VARS = ["TA2", "P", "RH1", "VW2", "DW2"]
GCNET_CONTRACT = EXT / "gcnet/extension/evaluation/reference/evaluation_contract.json"
# required new range: start no later than / end no earlier than (UTC)
GCNET_NEW = {"SWISS_CAMP": ("2019-05-04", None), "DYE2": ("2011-05-29", None), "GITS": ("2014-05-21", "2019-04-29")}
OXY_ASSESS = EXT / "oxygen_qc/extension/evaluation/assess.py"
OXY_COLUMNS = ["profile_id", "level_index", "latitude", "longitude", "depth_m", "temperature_c", "salinity_psu",
               "oxygen_umol_kg"]
DATA_FILES = {"oxygen_qc": ["qc_flags.csv", "qc_summary.csv"], "gcnet": ["gcnet_multistation_hourly.csv"]}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def new_data(case: str) -> Path:
    src = launch.REFERENCE_NEW_DATA[case]
    return Path(src) if src else Path(tasks.served_record()["gcnet"]["input_dir"])


def original(case: str, name: str) -> Path:
    return SERVED / case / "product" / "data" / name


def find(out: Path, name: str) -> Path | None:
    """The delivered data file: the shallowest match outside copies of samples, tests and stage folders."""
    hits = [p for p in out.rglob(name) if not ({"sample", "sample_input", "tests", "_stages", "workflow", "input"}
                                              & set(p.relative_to(out).parts[:-1]))]
    return min(hits, key=lambda p: (len(p.parts), str(p))) if hits else None


# ---------------------------------------------------------------- comparisons

def same_table(a: Path, b: Path) -> bool:
    if a.suffix == ".gpkg":
        import geopandas as gpd
        x, y = gpd.read_file(a), gpd.read_file(b)
        return (list(x.columns) == list(y.columns) and len(x) == len(y)
                and x.drop(columns="geometry").equals(y.drop(columns="geometry"))
                and bool(x.geometry.geom_equals_exact(y.geometry, 0).all()))
    return pd.read_csv(a).equals(pd.read_csv(b))


def rerun(label: str, case: str) -> dict:
    """bash run.sh <input> <out> in a fresh directory (the case's code environment first on PATH); data files
    compared with the delivered ones."""
    d = registry.run_dir(label)
    out = d / "work" / "output"
    if not (out / "run.sh").is_file():
        return {"status": "no run.sh"}
    tmp = Path(tempfile.mkdtemp(prefix=f"ext_rerun_{label}_"))
    shutil.copytree(out, tmp / "code")
    env = {k: v for k, v in os.environ.items() if k not in ("PROJ_DATA", "GDAL_DATA", "PROJ_LIB")}
    env["PATH"] = SEISMO + os.pathsep + env["PATH"]
    try:
        r = subprocess.run(["bash", str(tmp / "code" / "run.sh"), str(d / "work" / "input"), str(tmp / "out")],
                           cwd=tmp, env=env, capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    res = {"exit": r.returncode, "files": {}}
    if r.returncode:
        res.update(status="failed", stderr=r.stderr[-2000:])
        return res
    for name in DATA_FILES[case]:
        a, b = find(out, name), find(tmp / "out", name)
        res["files"][name] = ("missing in delivery" if a is None else "missing in rerun" if b is None
                              else "exact" if same_table(a, b) else "differs")
    res["status"] = "exact" if all(v == "exact" for v in res["files"].values()) else "differs"
    shutil.rmtree(tmp, ignore_errors=True)
    return res


# ---------------------------------------------------------------- layer-3 references

def _regenerate(case: str, input_dir: Path, dest: Path) -> dict:
    from paper2earthdata.products import ProductStore
    rec = tasks.served_record()[case]
    state = Path(tempfile.mkdtemp(prefix=f"ext_ref_{case}_"))
    store = ProductStore(SERVED, state, python=str(Path(SEISMO) / "python"), allowed_input_roots=[input_dir],
                         input_overrides={rec["product_id"]: rec["input_dir"]},
                         python_overrides={rec["product_id"]: rec["code_python"]}, timeout=7200, memory_gb=0)
    job = store.regenerate(rec["product_id"], input_dir=str(input_dir))
    st = store.wait(job["job_id"])
    if st["state"] != "succeeded":
        raise RuntimeError(f"{case}: reference regeneration {st['state']}: {str(st)[-1500:]}")
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(Path(st["result"]["output"]) / "data", dest)
    return {"job": st["job_id"], "relation": st["result"]["difference_report"].get("relation")}


def refs() -> dict:
    REFS.mkdir(parents=True, exist_ok=True)
    man: dict = {"rule": "original construction (served product workflow, unchanged) on the new data; only "
                         "mechanical preparation of the input"}
    # oxygen QC: the original input is paired_profiles.csv (8 columns) + public_support; select those columns
    src = new_data("oxygen_qc")
    prep = REFS / "oxygen_qc_input"
    if prep.exists():
        shutil.rmtree(prep)
    prep.mkdir()
    obs = pd.read_csv(src / "oxygen_observations.csv.gz")
    obs[OXY_COLUMNS].to_csv(prep / "paired_profiles.csv", index=False)
    shutil.copytree(src / "public_support", prep / "public_support")
    orig_in = Path(tasks.served_record()["oxygen_qc"]["input_dir"])
    shutil.copy(orig_in / "article.md", prep / "article.md")   # a declared input of the original construction
    man["oxygen_qc"] = {"preparation": "columns " + ",".join(OXY_COLUMNS) + " of oxygen_observations.csv.gz "
                                       "(row order kept); public_support copied; article.md copied from the "
                                       "original input", "input": str(prep),
                        **_regenerate("oxygen_qc", prep, REFS / "oxygen_qc")}
    man["files"] = {str(p.relative_to(REFS)): _sha(p)[:16] for p in sorted(REFS.rglob("*"))
                    if p.is_file() and p.suffix in (".csv", ".json")}
    (REFS / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    return man


# ---------------------------------------------------------------- per case

def g_oxygen(out: Path) -> dict:
    res: dict = {}
    f, s = find(out, "qc_flags.csv"), find(out, "qc_summary.csv")
    if f is None:
        return {"error": "no qc_flags.csv"}
    spec = __import__("importlib.util").util.spec_from_file_location("oxy_assess", OXY_ASSESS)
    mod = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    work = Path(tempfile.mkdtemp(prefix="oxy_cand_"))
    shutil.copy(f, work / "qc_flags.csv")
    if s is not None:
        shutil.copy(s, work / "qc_summary.csv")
    a = mod.assess(work, REFS / "oxygen_qc_input")
    sci = {k: v["status"] for k, v in a.get("scientific_checks", {}).items()}
    res["layer4"] = {"passed": a.get("status") == "contract_passed_science_partial", "status": a.get("status"),
                     "checks": a.get("checks"), "qc_recomputation": sci}
    c, r = pd.read_csv(f), pd.read_csv(REFS / "oxygen_qc" / "qc_flags.csv")
    n_prof = c["profile_id"].nunique() if "profile_id" in c else None
    res["coverage"] = {"rows": len(c), "expected_rows": len(r), "profiles": n_prof,
                       "passed": len(c) == len(r) and n_prof == r["profile_id"].nunique()}
    same_keys = len(c) == len(r) and (c[["profile_id", "level_index"]].astype(str).values ==
                                      r[["profile_id", "level_index"]].astype(str).values).all()
    flags = [k for k in r.columns if k.startswith("qc_") or k == "iap_bad"]
    agree = ({k: round(float((c[k] == r[k]).mean()), 6) for k in flags if k in c} if same_keys else None)
    res["layer3"] = {"same_keys_and_order": bool(same_keys), "flag_agreement": agree,
                     "exact": bool(same_keys and list(c.columns) == list(r.columns) and c.equals(r)),
                     "flag_counts": {k: int(c[k].sum()) for k in flags if k in c},
                     "reference_flag_counts": {k: int(r[k].sum()) for k in flags}}
    res["layer3"]["agrees"] = res["layer3"]["exact"]
    shutil.rmtree(work, ignore_errors=True)
    return res


def _l1(station: str) -> pd.DataFrame:
    path = GCNET_L1 / GCNET_L1_FILES[station]
    cols = [l for l in path.open() if l.startswith("# fields")][0].split("=", 1)[1].strip().split(",")
    df = pd.read_csv(path, comment="#", header=None)
    df = df.iloc[:, :len(cols)]
    df.columns = cols[:df.shape[1]]
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df.set_index("timestamp")


def _mae(a: pd.Series, b: pd.Series, circular: bool) -> tuple[float | None, int]:
    m = a.notna() & b.notna()
    if not m.any():
        return None, 0
    d = (a[m] - b[m]).to_numpy(float)
    if circular:
        d = (d + 180.0) % 360.0 - 180.0
    return round(float(np.mean(np.abs(d))), 4), int(m.sum())


def _max_run(values: np.ndarray) -> int:
    best = run = 0
    prev = None
    for v in values:
        if np.isfinite(v) and prev is not None and v == prev:
            run += 1
        else:
            run = 1 if np.isfinite(v) else 0
        prev = v if np.isfinite(v) else None
        best = max(best, run)
    return best


def g_gcnet(out: Path) -> dict:
    res: dict = {}
    f = find(out, "gcnet_multistation_hourly.csv")
    if f is None:
        return {"error": "no gcnet_multistation_hourly.csv"}
    contract = json.loads(GCNET_CONTRACT.read_text())
    c = pd.read_csv(f)
    o = pd.read_csv(original("gcnet", "gcnet_multistation_hourly.csv"))
    tcol = "timestamp"
    c["_t"], o["_t"] = pd.to_datetime(c[tcol], utc=True), pd.to_datetime(o[tcol], utc=True)
    # layer 2: the five original windows equal the original product
    l2 = {}
    for seg in contract["segment_order"]:
        s = contract["segments"][seg]
        lo, hi = pd.Timestamp(s["start_utc"]), pd.Timestamp(s["end_utc"])
        pick = lambda df: (df[(df.station_id == s["station_id"]) & (df._t >= lo) & (df._t <= hi)]
                           .set_index("_t")[GCNET_VARS].sort_index())
        a, b = pick(c), pick(o)
        same = a.index.equals(b.index) and all(np.allclose(a[v].to_numpy(float), b[v].to_numpy(float), rtol=0,
                                                           atol=0, equal_nan=True) for v in GCNET_VARS)
        l2[seg] = {"rows": len(a), "original_rows": len(b), "exact": bool(same)}
    res["layer2"] = {"windows": l2, "passed": all(v["exact"] for v in l2.values())}
    # coverage of the new range
    cov = {}
    for st, (start, end) in GCNET_NEW.items():
        t = c.loc[c.station_id == st, "_t"]
        ok = len(t) and t.min() <= pd.Timestamp(start, tz="UTC") + pd.Timedelta(days=1)
        if end:
            ok = ok and t.max() >= pd.Timestamp(end, tz="UTC")
        cov[st] = {"first": str(t.min()) if len(t) else None, "last": str(t.max()) if len(t) else None, "passed": bool(ok)}
    res["coverage"] = {"stations": cov, "passed": all(v["passed"] for v in cov.values())}
    # layer 1: extension rows (outside the original windows) vs Level-1; original product on its windows as baseline
    def in_original(df):
        m = pd.Series(False, index=df.index)
        for seg in contract["segment_order"]:
            s = contract["segments"][seg]
            m |= (df.station_id == s["station_id"]) & (df._t >= pd.Timestamp(s["start_utc"])) & (df._t <= pd.Timestamp(s["end_utc"]))
        return m
    ext = c[~in_original(c)]
    l1, base = {}, {}
    for st in GCNET_L1_FILES:
        ref = _l1(st)
        for name, df, store in (("extension", ext, l1), ("original", o, base)):
            sub = df[df.station_id == st].set_index("_t")
            if sub.empty:
                continue
            j = sub[GCNET_VARS].join(ref[[v for v in GCNET_VARS if v in ref]], rsuffix="_ref", how="left")
            store[st] = {"rows": len(sub)}
            for v in GCNET_VARS:
                if v + "_ref" not in j:
                    continue
                mae, n = _mae(j[v], j[v + "_ref"], v == "DW2")
                ref_finite = int(j[v + "_ref"].notna().sum())
                store[st][v] = {"mae": mae, "pairs": n, "reference_finite": ref_finite,
                                "coverage_of_reference": round(n / ref_finite, 4) if ref_finite else None}
    res["layer1"] = {"extension_vs_L1": l1, "original_product_vs_L1": base}
    # layer 4: the case evaluator's structural rules on every station (bounds, identical-value runs) + keys, columns
    checks = {"columns_as_original": list(c.columns.drop("_t")) == list(o.columns.drop("_t")),
              "unique_station_time": not c.duplicated(["station_id", tcol]).any(),
              "hourly_timestamps": bool((c._t.dt.minute == 0).all() and (c._t.dt.second == 0).all())}
    # per station and variable: the evaluator's specification from that station's windows; a variable no window of
    # the station specifies (e.g. VW2 at DYE2) takes the first specification of that variable at any station
    spec, anyv = {}, {}
    for seg in contract["segment_order"]:
        sg = contract["segments"][seg]
        for v, vs in sg["variables"].items():
            spec.setdefault(sg["station_id"], {}).setdefault(v, vs)
            anyv.setdefault(v, vs)
    for st in spec:
        for v in GCNET_VARS:
            spec[st].setdefault(v, anyv[v])
    detail = {}
    for st, sub in c.sort_values("_t").groupby("station_id"):
        vs = spec.get(st)
        if vs is None:
            checks[f"{st}: known station"] = False
            continue
        for v in GCNET_VARS:
            x = sub[v].to_numpy(float)
            fin = np.isfinite(x)
            lo, hi = vs[v]["bounds"]
            inb = fin & (x >= lo) & ((x < hi) if v == "DW2" else (x <= hi))
            oob = int((fin & ~inb).sum())
            run = _max_run(x)
            detail[f"{st}/{v}"] = {"out_of_bounds": oob, "max_identical_run": run}
            checks[f"{st}/{v}: bounds"] = oob == 0
            checks[f"{st}/{v}: identical_run<={vs[v]['maximum_identical_run']}"] = run <= vs[v]["maximum_identical_run"]
    res["layer4"] = {"passed": all(checks.values()), "failed": [k for k, ok in checks.items() if not ok],
                     "detail": detail}
    return res


GRADERS = {"oxygen_qc": g_oxygen, "gcnet": g_gcnet}


if __name__ == "__main__":
    if sys.argv[1:2] == ["refs"]:
        print(json.dumps(refs(), indent=1))
    else:
        print(__doc__)
