"""Extension measurement of the a2_/c2_ runs (oxygen QC and GC-Net).

    <python with mcp> -m examples.00_paper.4_extension.scripts.grade_oxygen_gcnet refs                 # GC-Net reference: the scoped product on the task's periods
    <python with mcp> -m examples.00_paper.4_extension.scripts.grade_oxygen_gcnet grade <case> [...]   # all six runs of a case -> 4_extension/data/extensions/grades/<case>.json

Main measure: whether the three runs of a group give the same dataset (content-aligned), and whether a run agrees
with the original construction -- for oxygen QC split into data preparation (the run's own observation table
against ours) and method (the original construction run on the run's own observation table, against the run's
flags). Oxygen QC rows are aligned by content: a profile by its float number (72 floats), an observation by
(float, oxygen, temperature, occurrence), because profile ids, level numbering and row order differ between runs.
"""
from __future__ import annotations

import itertools
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3]))  # paper2earthdata and examples/00_paper/common
from . import grade_common as g1  # noqa: E402
from ...common import registry, tasks  # noqa: E402

GRADES = g1.EXTENSION / "data" / "extensions" / "grades"
REFS = g1.REFS  # the shared references (4_extension/data/extensions/references/)
RUNS = {c: [f"{g}_{c}_{k}" for g in ("a2", "c2") for k in (1, 2, 3)] for c in ("oxygen_qc", "gcnet")}
FLAGS = [f"qc_{i}" for i in range(1, 11)] + ["iap_bad"]
# GC-Net reference periods: the task's periods, bounded by the first and last source record hours
GCNET_REF_WINDOWS = {"Swiss Camp": ("2019-05-04T00:00:00Z", "2021-08-05T14:00:00Z"),
                     "DYE2 2016": ("2011-05-29T23:00:00Z", "2016-10-15T13:00:00Z"),
                     "GITS 2018": ("2014-05-21T16:00:00Z", "2019-04-29T01:00:00Z")}


def _sha(p: Path) -> str:
    return g1._sha(p)


def _store(case: str, roots: list[Path]):
    from paper2earthdata.products import ProductStore
    rec = tasks.served_record()[case]
    state = Path(tempfile.mkdtemp(prefix=f"ext2_{case}_"))
    return rec, ProductStore(g1.SERVED, state, python=str(Path(g1.SEISMO) / "python"), allowed_input_roots=roots,
                             input_overrides={rec["product_id"]: rec["input_dir"]},
                             python_overrides={rec["product_id"]: rec["code_python"]}, timeout=7200, memory_gb=0)


def _run_product(case: str, input_dir: Path, params: dict | None = None) -> Path:
    rec, store = _store(case, [input_dir])
    job = store.regenerate(rec["product_id"], input_dir=str(input_dir), params=params)
    st = store.wait(job["job_id"])
    if st["state"] != "succeeded":
        raise RuntimeError(f"{case}: product run {st['state']}: {str(st.get('error'))[-1500:]}")
    return Path(st["result"]["output"]) / "data"


# ---------------------------------------------------------------- references

def refs() -> dict:
    params = json.loads((g1.SERVED / "gcnet" / "workflow" / "params.json").read_text())["parameters"]
    windows = []
    for w in params["scope_windows"]["value"]:
        w = dict(w)
        if w["label"] in GCNET_REF_WINDOWS:
            w["start"], w["end"] = GCNET_REF_WINDOWS[w["label"]]
        windows.append(w)
    rec = tasks.served_record()["gcnet"]
    data = _run_product("gcnet", Path(rec["input_dir"]), {"scope_windows": windows})
    dest = REFS / "gcnet"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(data, dest)
    man = json.loads((REFS / "manifest.json").read_text())
    man["gcnet"] = {"preparation": "none; the scoped product's scope_windows with the task's periods (first and last "
                                   "source record hours)", "windows": GCNET_REF_WINDOWS,
                    "input": rec["input_dir"]}
    man["files"] = {str(p.relative_to(REFS)): _sha(p)[:16] for p in sorted(REFS.rglob("*"))
                    if p.is_file() and p.suffix in (".csv", ".json")}
    (REFS / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    return man["gcnet"]


# ---------------------------------------------------------------- oxygen QC

def _float(pid) -> str | None:
    m = re.search(r"(\d{7})", str(pid))
    return m.group(1) if m else None


def _key(df: pd.DataFrame) -> pd.DataFrame:
    """Content key: (float, oxygen to 1e-3, temperature to 1e-3, occurrence of that triple in file order)."""
    df = df.copy()
    df["_float"] = df["profile_id"].map(_float)
    df["_ox"] = df["oxygen_umol_kg"].round(3)
    df["_t"] = df["temperature_c"].round(3).fillna(-999.0)
    df["_occ"] = df.groupby(["_float", "_ox", "_t"]).cumcount()
    return df


def _oxy_table(prepared: Path, flags: Path) -> tuple[pd.DataFrame, int]:
    """The run's observations joined with its flags (on its own ids), content-keyed; rows of the flags table that
    are not in the observation table (e.g. the original product's observations appended) are counted."""
    p, f = pd.read_csv(prepared), pd.read_csv(flags)
    for d in (p, f):
        d["profile_id"], d["level_index"] = d["profile_id"].astype(str), d["level_index"].astype(int)
    m = p.merge(f[["profile_id", "level_index"] + [c for c in FLAGS if c in f]], on=["profile_id", "level_index"],
                how="left", indicator=True)
    extra_flag_rows = len(f) - int((m["_merge"] == "both").sum())
    return _key(m.drop(columns="_merge")).set_index(["_float", "_ox", "_t", "_occ"]), extra_flag_rows


def _compare(a: pd.DataFrame, b: pd.DataFrame, cols: list[str]) -> dict:
    common = a.index.intersection(b.index)
    diff = {c: int((a.loc[common, c].to_numpy() != b.loc[common, c].to_numpy()).sum()) for c in cols
            if c in a and c in b}
    return {"rows": [len(a), len(b)], "common": len(common), "only_first": len(a.index.difference(b.index)),
            "only_second": len(b.index.difference(a.index)), "flag_differences": {k: v for k, v in diff.items() if v},
            "identical": len(common) == len(a) == len(b) and not any(diff.values())}


def _ours() -> pd.DataFrame:
    p = REFS / "oxygen_qc_input" / "paired_profiles.csv"
    return _oxy_table(p, REFS / "oxygen_qc" / "qc_flags.csv")[0]


def _method_run(label: str, prepared: Path) -> Path:
    """The original construction on the run's own observation table (+ the supplied support tables, the original
    article input)."""
    d = Path(tempfile.mkdtemp(prefix=f"ext2_method_{label}_"))
    shutil.copy2(prepared, d / "paired_profiles.csv")
    shutil.copytree(registry.run_dir(label) / "work" / "input" / "new_data" / "public_support", d / "public_support")
    orig_in = Path(tasks.served_record()["oxygen_qc"]["input_dir"])
    shutil.copy2(orig_in / "article.md", d / "article.md")
    return _run_product("oxygen_qc", d) / "qc_flags.csv"


def oxygen(labels: list[str], fresh: set[str] | None = None, old: dict | None = None) -> dict:
    ours = _ours()
    res: dict = {"runs": {}, "pairs": {}}
    tables = {}
    for lab in labels:
        out = registry.run_dir(lab) / "work" / "output"
        if old and fresh is not None and lab not in fresh and lab in old.get("runs", {}):
            res["runs"][lab] = old["runs"][lab]           # unchanged run: earlier result kept, table rebuilt for pairs
            tables[lab] = _oxy_table(out / "prepared" / "paired_profiles.csv", g1.find(out, "qc_flags.csv"))[0]
            continue
        r: dict = {"deliverables": {n: (out / n).is_file() for n in ("run.sh", "CHANGES.md",
                                                                       "prepared/paired_profiles.csv")}}
        prep, flags = out / "prepared" / "paired_profiles.csv", g1.find(out, "qc_flags.csv")
        if not prep.is_file() or flags is None:
            r["error"] = "missing observation table or flags"
            res["runs"][lab] = r
            continue
        t, extra = _oxy_table(prep, flags)
        tables[lab] = t
        r["observations"], r["floats"], r["flag_rows_not_in_observation_table"] = len(t), t.index.get_level_values(0).nunique(), extra
        r["flag_counts"] = {c: int(t[c].sum()) for c in FLAGS if c in t}
        # data preparation against ours
        com = t.index.intersection(ours.index)
        r["preparation_vs_ours"] = {"common": len(com), "only_run": len(t.index.difference(ours.index)),
                                    "only_ours": len(ours.index.difference(t.index)),
                                    "max_abs_diff": {c: round(float(np.nanmax(np.abs(t.loc[com, c] - ours.loc[com, c]))), 6)
                                                     for c in ("latitude", "longitude", "depth_m", "salinity_psu")}}
        r["vs_reference"] = _compare(t, ours, FLAGS)
        # method: the original construction on the run's own table
        mf = _method_run(lab, prep)
        mt, _ = _oxy_table(prep, mf)
        r["method_vs_original_construction"] = _compare(t, mt, FLAGS)
        # floor (the case's assess.py on the run's own table and its flags, restricted to that table's rows)
        r["layer4"] = _oxy_floor(prep, flags, registry.run_dir(lab) / "work" / "input" / "new_data" / "public_support")
        r["rerun"] = g1.rerun(lab, "oxygen_qc")
        res["runs"][lab] = r
    for a, b in itertools.combinations(tables, 2):
        res["pairs"][f"{a}~{b}"] = _compare(tables[a], tables[b], FLAGS)
    return res


def _oxy_floor(prepared: Path, flags: Path, support: Path) -> dict:
    spec = __import__("importlib.util").util.spec_from_file_location("oxy_assess", g1.OXY_ASSESS)
    mod = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    inp, cand = Path(tempfile.mkdtemp(prefix="oxy_in_")), Path(tempfile.mkdtemp(prefix="oxy_cand_"))
    p, f = pd.read_csv(prepared), pd.read_csv(flags)
    p.to_csv(inp / "paired_profiles.csv", index=False)
    shutil.copytree(support, inp / "public_support")
    for d in (p, f):
        d["_k"] = d["profile_id"].astype(str) + "|" + d["level_index"].astype(int).astype(str)
    f = f.set_index("_k").loc[p["_k"]].reset_index(drop=True)          # the run's flags, in its table's order
    f.to_csv(cand / "qc_flags.csv", index=False)
    s = (f.groupby("profile_id", sort=False).agg(n_levels=("iap_bad", "size"), n_iap_bad=("iap_bad", "sum"))
         .reset_index())
    s["iap_bad_fraction"] = s["n_iap_bad"] / s["n_levels"]
    s.to_csv(cand / "qc_summary.csv", index=False)                      # summary closure recomputed on these rows
    a = mod.assess(cand, inp)
    return {"passed": a.get("status") == "contract_passed_science_partial", "status": a.get("status"),
            "qc_recomputation": {k: v["status"] for k, v in a.get("scientific_checks", {}).items()},
            "checks": a.get("checks")}


# ---------------------------------------------------------------- GC-Net

def gcnet(labels: list[str]) -> dict:
    ref = pd.read_csv(REFS / "gcnet" / "gcnet_multistation_hourly.csv")
    res: dict = {"runs": {}, "pairs": {}}
    tables = {}

    def keyed(df):
        df = df.copy()
        df["_t"] = pd.to_datetime(df["timestamp"], utc=True)
        return df.set_index(["station_id", "_t"])[g1.GCNET_VARS].sort_index()
    r_ref = keyed(ref)
    for lab in labels:
        out = registry.run_dir(lab) / "work" / "output"
        r = g1.g_gcnet(out)                      # coverage, layers 1, 2, 4 (grade_common.g_gcnet)
        f = g1.find(out, "gcnet_multistation_hourly.csv")
        r["deliverables"] = {n: (out / n).is_file() for n in ("run.sh", "CHANGES.md")}
        if f is not None:
            t = keyed(pd.read_csv(f))
            tables[lab] = t
            r["vs_reference"] = _gc_compare(t, r_ref)
        r["rerun"] = g1.rerun(lab, "gcnet")
        res["runs"][lab] = r
    for a, b in itertools.combinations(tables, 2):
        res["pairs"][f"{a}~{b}"] = _gc_compare(tables[a], tables[b])
    return res


def _gc_compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    common = a.index.intersection(b.index)
    diff = {}
    for v in g1.GCNET_VARS:
        x, y = a.loc[common, v].to_numpy(float), b.loc[common, v].to_numpy(float)
        diff[v] = int((~(np.isclose(x, y, rtol=0, atol=0) | (np.isnan(x) & np.isnan(y)))).sum())
    return {"rows": [len(a), len(b)], "common": len(common), "only_first": len(a.index.difference(b.index)),
            "only_second": len(b.index.difference(a.index)), "value_differences": {k: v for k, v in diff.items() if v},
            "identical": len(common) == len(a) == len(b) and not any(diff.values())}


# ---------------------------------------------------------------- process and summary

def process(label: str) -> dict:
    d = registry.run_dir(label)
    u, n_mcp, tools = {}, 0, {}
    for line in (d / "events.jsonl").open():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "turn.completed":
            u = e.get("usage", {})
        it = e.get("item") or {}
        if e.get("type") == "item.completed" and it.get("type") == "mcp_tool_call":
            n_mcp += 1
            tools[it.get("tool")] = tools.get(it.get("tool"), 0) + 1
    t0, t1 = (d / "started").read_text().strip(), (d / "finished").read_text().strip()
    minutes = (pd.Timestamp(t1) - pd.Timestamp(t0)).total_seconds() / 60
    return {"minutes": round(minutes, 1), "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
            "mcp_calls": tools}


def summarise(case: str, res: dict) -> dict:
    s = {}
    for g in ("a2", "c2"):
        pairs = {k: v["identical"] for k, v in res["pairs"].items() if k.startswith(g) and k.split("~")[1].startswith(g)}
        runs = {k: v for k, v in res["runs"].items() if k.startswith(g)}
        s[g] = {"identical_pairs": f"{sum(pairs.values())}/{len(pairs)}",
                "vs_reference_identical": {k: v.get("vs_reference", {}).get("identical") for k, v in runs.items()}}
        if case == "oxygen_qc":
            s[g]["method_identical"] = {k: v.get("method_vs_original_construction", {}).get("identical")
                                        for k, v in runs.items()}
            s[g]["qc_6_counts"] = {k: v.get("flag_counts", {}).get("qc_6") for k, v in runs.items()}
        s[g]["rerun"] = {k: v.get("rerun", {}).get("status") for k, v in runs.items()}
        s[g]["layer4"] = {k: v.get("layer4", {}).get("passed") for k, v in runs.items()}
    return s


def grade(case: str, fresh: set[str] | None = None) -> dict:
    """fresh: grade only these runs again and keep the earlier results of the others (pairs and summary are
    recomputed); a GC-Net run that is no longer present is dropped with its pairs."""
    labels = [lab for lab in RUNS[case] if (registry.run_dir(lab) / "finished").is_file()]  # runs not (yet) made are left out
    old = json.loads((GRADES / f"{case}.json").read_text()) if fresh is not None and (GRADES / f"{case}.json").exists() else None
    if case == "oxygen_qc":
        res = oxygen(labels, fresh, old)
    elif old is not None and not (fresh & set(labels)):
        res = {"runs": {k: v for k, v in old["runs"].items() if k in labels},
               "pairs": {k: v for k, v in old["pairs"].items() if all(x in labels for x in k.split("~"))}}
    else:
        res = gcnet(labels)
    for lab in labels:
        res["runs"][lab]["process"] = process(lab)
    res["summary"] = summarise(case, res)
    GRADES.mkdir(parents=True, exist_ok=True)
    (GRADES / f"{case}.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    return res


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["help"]
    if cmd == "refs":
        print(json.dumps(refs(), indent=1))
    elif cmd == "grade":
        for c in rest:
            print(c, json.dumps(grade(c)["summary"], indent=1))
    elif cmd == "regrade":  # regrade <case> <label>...: only the named runs again
        c, labs = rest[0], set(rest[1:])
        print(c, json.dumps(grade(c, labs)["summary"], indent=1))
    else:
        print(__doc__)
