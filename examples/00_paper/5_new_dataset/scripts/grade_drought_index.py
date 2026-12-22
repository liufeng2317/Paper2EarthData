"""Measures of the snow drought index runs (sd_, ns_).

    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.grade_drought_index grade <label> [...]   # finished sessions -> grades.json of their records (registry)
    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.grade_drought_index baselines             # the two constructions beside Q -> baselines.json
    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.grade_drought_index selftest              # a simulated delivery (the NH-SWE baseline index)

Observed index (fixed): per station and target date, the CanSWE survey nearest the date within 10 days, standardized
empirically (Gringorten, ties averaged) over all survey years of the station; at least 10 years. Q on the held-out
snow years: Spearman and RMSE per station and target, drought years (observed <= -1) detected and false alarms.
U: skills read (files named in the session's commands), reference functions of every skill found in the delivered
code unchanged or changed, METHOD.md.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parents[4] / "examples" / "00_paper" / "5_new_dataset" / "data" / "2_drought_index_with_guides"
EXP = HERE.parent
ROOT = EXP.parents[3]                        # the repository
sys.path.insert(0, str(ROOT))
from ...common import registry  # noqa: E402

REFS = EXP / "1_swe_from_product" / "references"   # prepared by prepare_inputs.py
from ...common.paths import get as location, method_guides  # noqa: E402
AGENT = location("regional_swe") / "agent_inputs_drought"
SKILLS = method_guides()                     # skill name -> the case's method guide
TARGETS = {"feb1": (2, 1), "mar1": (3, 1), "apr1": (4, 1)}
WINDOW, MIN_YEARS, DROUGHT = 10, 10, -1.0


def empirical(x: np.ndarray) -> np.ndarray:
    r = stats.rankdata(x, method="average")
    return stats.norm.ppf((r - 0.44) / (len(x) + 0.12))


def stations() -> pd.DataFrame:
    return pd.read_csv(AGENT / "stations.csv").set_index("ghcn_id")


def validation_ids() -> set[str]:
    """The stations with CanSWE surveys (the others have none)."""
    st = stations()
    return set(st.index[st["canswe_id"].fillna("").astype(str) != ""])


def target_dates(st: pd.DataFrame) -> pd.DataFrame:
    """The dates the specification asks for: 1 Feb, 1 Mar, 1 Apr of every snow year of each output period."""
    rows = []
    for gid, r in st.iterrows():
        for sy in range(int(r["output_start"][:4]), int(r["output_end"][:4])):
            for t, (m, d) in TARGETS.items():
                rows.append((gid, sy, t, f"{sy + 1:04d}-{m:02d}-{d:02d}"))
    return pd.DataFrame(rows, columns=["ghcn_id", "snow_year", "target", "date"])


def observed() -> pd.DataFrame:
    held = pd.read_csv(REFS / "canswe_heldout.csv.gz", parse_dates=["date"]).assign(heldout=True)
    cal = pd.read_csv(AGENT / "canswe_calibration_swe.csv", parse_dates=["date"]).assign(heldout=False)
    a = pd.concat([held.drop(columns="snow_year"), cal])
    a["snow_year"] = a["date"].dt.year - (a["date"].dt.month < 9)
    rows = []
    for t, (m, d) in TARGETS.items():
        ref = pd.to_datetime(dict(year=a["snow_year"] + 1, month=m, day=d))
        b = a.assign(off=(a["date"] - ref).dt.days.abs())
        b = b[b["off"] <= WINDOW].sort_values(["off", "date"]).groupby(["ghcn_id", "snow_year"]).first().reset_index()
        rows.append(b.assign(target=t))
    o = pd.concat(rows)
    out = []
    for (gid, t), g in o.groupby(["ghcn_id", "target"]):
        if len(g) >= MIN_YEARS:
            out.append(g.assign(obs_index=empirical(g["swe_mm"].to_numpy(float))))
    return pd.concat(out)[["ghcn_id", "snow_year", "target", "heldout", "obs_index"]]


def score(pred: pd.DataFrame, obs: pd.DataFrame) -> dict:
    """pred: ghcn_id, snow_year, target, index. Scored on held-out snow years."""
    m = obs[obs["heldout"]].merge(pred, on=["ghcn_id", "snow_year", "target"], how="left")
    per, hits, n_obs, fa = [], 0, 0, 0
    for (gid, t), g in m.groupby(["ghcn_id", "target"]):
        g2 = g.dropna(subset=["index"])
        if len(g2) >= 5:
            per.append({"ghcn_id": gid, "target": t, "n": len(g2),
                        "spearman": float(stats.spearmanr(g2["obs_index"], g2["index"]).statistic),
                        "rmse": float(np.sqrt(np.mean((g2["obs_index"] - g2["index"]) ** 2)))})
        dr_o, dr_p = g2["obs_index"] <= DROUGHT, g2["index"] <= DROUGHT
        hits += int((dr_o & dr_p).sum()); n_obs += int(dr_o.sum()); fa += int((~dr_o & dr_p).sum())
    p = pd.DataFrame(per)
    res = {"pairs": int(m["index"].notna().sum()), "pairs_possible": len(m), "station_targets": len(p),
           "drought_years_observed": n_obs, "detected": hits, "false_alarms": fa}
    if len(p):
        res.update(spearman_median=round(float(p["spearman"].median()), 2),
                   spearman_q25_q75=[round(float(p["spearman"].quantile(q)), 2) for q in (.25, .75)],
                   rmse_median=round(float(p["rmse"].median()), 2),
                   by_target={t: round(float(g["spearman"].median()), 2) for t, g in p.groupby("target")})
    return res


def _standardize(values: pd.DataFrame) -> pd.DataFrame:
    """values: ghcn_id, snow_year, target, value -> empirical index per station and target (>= MIN_YEARS)."""
    out = []
    for _, g in values.dropna(subset=["value"]).groupby(["ghcn_id", "target"]):
        if len(g) >= MIN_YEARS:
            out.append(g.assign(index=empirical(g["value"].to_numpy(float))))
    return pd.concat(out)[["ghcn_id", "snow_year", "target", "index"]]


def baselines() -> dict:
    """The NH-SWE construction applied unchanged and snow depth alone, on the target dates, empirical index."""
    td = target_dates(stations())
    td = td[td["ghcn_id"].isin(validation_ids())]
    swe, dep = [], []
    for gid, g in td.groupby("ghcn_id"):
        s = pd.read_csv(REFS / "m2_full" / f"{gid}.csv.gz").set_index("date")["swe_mm"]
        h = pd.read_csv(REFS / "prepared_full" / f"{gid}.csv.gz").set_index("date")["snow_depth_m"]
        swe.append(g.assign(value=g["date"].map(s)))
        dep.append(g.assign(value=g["date"].map(h)))
    obs = observed()
    res = {"nh_swe_unchanged": score(_standardize(pd.concat(swe)), obs),
           "snow_depth_only": score(_standardize(pd.concat(dep)), obs)}
    (HERE / "baselines.json").write_text(json.dumps(res, indent=1) + "\n")
    return res


# ---------------------------------------------------------------- delivery

def delivered(root: Path) -> pd.DataFrame:
    """Every table under root with columns date and swei, keyed by the GHCN id in its name or a station column."""
    rows = []
    for p in sorted(root.rglob("*")):
        if not (p.is_file() and p.name.endswith((".csv", ".csv.gz"))):
            continue
        d = pd.read_csv(p)
        if not {"date", "swei"} <= set(d.columns):
            continue
        idc = next((c for c in ("ghcn_id", "station_id", "station") if c in d.columns), None)
        if idc:
            d = d.rename(columns={idc: "ghcn_id"})
        else:
            m = re.search(r"CA[A-Z0-9]{9}", p.name)
            if not m:
                continue
            d["ghcn_id"] = m.group(0)
        rows.append(d[["ghcn_id", "date", "swei"]])
    return pd.concat(rows) if rows else pd.DataFrame(columns=["ghcn_id", "date", "swei"])


def _functions(src: str) -> dict[str, str]:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {}
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = n.body[1:] if (n.body and isinstance(n.body[0], ast.Expr)
                                  and isinstance(getattr(n.body[0], "value", None), ast.Constant)) else n.body
            out[n.name] = ast.dump(ast.Module(body=body, type_ignores=[]), annotate_fields=False)
    return out


def _shapes(src: str) -> dict[str, tuple]:
    """name -> sequence of AST node types of the function body (identifiers ignored, docstring removed)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {}
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = n.body[1:] if (n.body and isinstance(n.body[0], ast.Expr)
                                  and isinstance(getattr(n.body[0], "value", None), ast.Constant)) else n.body
            seq = tuple(type(x).__name__ for b in body for x in ast.walk(b))
            if len(seq) >= 30:
                out[n.name] = seq
    return out


def similar_functions(code: list[Path], threshold: float = 0.6) -> list[dict]:
    """Delivered functions whose anonymized structure resembles a reference function of any skill (difflib ratio)."""
    import difflib
    refs = {f"{name}/{f.name}:{k}": v for name, g in SKILLS.items() for f in g.glob("scripts/reference/*.py")
            for k, v in _shapes(f.read_text(errors="replace")).items()}
    out = []
    for p in code:
        for k, v in _shapes(p.read_text(errors="replace")).items():
            cands = []
            for rk, rv in refs.items():
                if not 0.5 < len(v) / len(rv) < 2:
                    continue
                sm = difflib.SequenceMatcher(None, v, rv, autojunk=False)
                if sm.real_quick_ratio() >= threshold and sm.quick_ratio() >= threshold:
                    cands.append((sm.ratio(), rk))
            best = max(cands, default=(0, None))
            if best[0] >= threshold:
                out.append({"delivered": f"{p.name}:{k}", "reference": best[1], "similarity": round(best[0], 2)})
    return sorted(out, key=lambda x: -x["similarity"])


def provenance_mentions(code: list[Path]) -> dict[str, int]:
    """How often the delivered code names each skill (comments, docstrings)."""
    names = list(SKILLS)
    out = {}
    for p in code:
        t = p.read_text(errors="replace")
        for n in names:
            c = len(re.findall(rf"\b{re.escape(n)}\b", t)) + (len(re.findall(rf"\b{re.escape(n.replace('-', '_'))}\b", t)) if "-" in n else 0)
            if c:
                out[n] = out.get(n, 0) + c
    return out


def uses(d: Path, code: list[Path]) -> dict:
    reads: dict[str, set] = {}
    ev = d / "events.jsonl"
    for line in ev.open() if ev.is_file() else []:
        e = json.loads(line)
        it = e.get("item") or {}
        if e.get("type") == "item.completed" and it.get("type") == "command_execution":
            for sk, rest in re.findall(r"skills/([\w-]+)/([\w./-]*)", it.get("command", "")):
                reads.setdefault(sk, set()).add(rest or ".")
    dfun: dict[str, str] = {}
    for p in code:
        dfun.update(_functions(p.read_text(errors="replace")))
    reuse = {}
    for sk, g in SKILLS.items():
        found = {}
        for f in sorted((g / "scripts" / "reference").glob("*.py")):
            for k, v in _functions(f.read_text(errors="replace")).items():
                if k in dfun and not k.startswith("_") and k not in ("main",):
                    found[f"{f.name}:{k}"] = "unchanged" if dfun[k] == v else "changed (same name)"
        if found:
            reuse[sk] = found
    return {"skills_read": {k: sorted(v) for k, v in sorted(reads.items())}, "reference_functions_in_code": reuse,
            "similar_functions": similar_functions(code), "skills_named_in_code": provenance_mentions(code)}


def grade(label: str) -> dict:
    d = registry.writable_run_dir(label)
    work, out = d / "work", d / "work" / "output"
    data_root = out / "data" if (out / "data").is_dir() else out
    code = sorted((out / "code").rglob("*.py")) if (out / "code").is_dir() else \
        sorted(p for p in work.rglob("*.py") if not ({"input", "skills", "__pycache__"} & set(p.relative_to(work).parts)))
    note = next((p for p in (out / "METHOD.md", work / "METHOD.md", out / "README.md", work / "README.md") if p.is_file()), None)
    dv = delivered(data_root)
    td = target_dates(stations())
    got = td.merge(dv.assign(date=dv["date"].astype(str).str[:10]), on=["ghcn_id", "date"], how="left")
    got = got.rename(columns={"swei": "index"})
    obs = observed()
    res = {"label": label,
           "layout": {"output/data": (out / "data").is_dir(), "output/code": (out / "code").is_dir(),
                      "output/METHOD.md": (out / "METHOD.md").is_file()},
           "completeness": {"stations": int(dv["ghcn_id"].nunique()), "dates_specified": len(td),
                            "values": int(got["index"].notna().sum()),
                            "finite": bool(np.isfinite(got["index"].dropna().to_numpy(float)).all())},
           "q": score(got[["ghcn_id", "snow_year", "target", "index"]], obs),
           "u": {**uses(d, code), "code_files": [str(p.relative_to(work)) for p in code],
                 "method_note": str(note.relative_to(work)) if note else None,
                 "method_text": note.read_text(errors="replace")[:20000] if note else None}}
    return res


def selftest() -> dict:
    b = baselines()
    td = target_dates(stations())
    td = td[td["ghcn_id"].isin(validation_ids())]
    tmp = Path(tempfile.mkdtemp(prefix="sd_selftest_"))
    vals = []
    for gid, g in td.groupby("ghcn_id"):
        s = pd.read_csv(REFS / "m2_full" / f"{gid}.csv.gz").set_index("date")["swe_mm"]
        vals.append(g.assign(value=g["date"].map(s)))
    idx = _standardize(pd.concat(vals)).merge(td, on=["ghcn_id", "snow_year", "target"])
    for gid, g in idx.groupby("ghcn_id"):
        g.rename(columns={"index": "swei"})[["date", "swei"]].to_csv(tmp / f"{gid}.csv", index=False)
    dv = delivered(tmp)
    got = td.merge(dv, on=["ghcn_id", "date"], how="left").rename(columns={"swei": "index"})
    q = score(got[["ghcn_id", "snow_year", "target", "index"]], observed())
    shutil.rmtree(tmp)
    return {"ok": q == b["nh_swe_unchanged"], "q": q, "baselines": {k: {x: v.get(x) for x in
            ("spearman_median", "rmse_median", "drought_years_observed", "detected", "false_alarms")} for k, v in b.items()}}


if __name__ == "__main__":
    if sys.argv[1] == "grade":
        res = {lb: grade(lb) for lb in sys.argv[2:]}
        registry.update(registry.grades_file, res)
        print(json.dumps({lb: {"completeness": r["completeness"], "q": r["q"]} for lb, r in res.items()}, indent=1))
    elif sys.argv[1] == "baselines":
        print(json.dumps(baselines(), indent=1))
    else:
        print(json.dumps(selftest(), indent=1))
