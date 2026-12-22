"""M2 reference and M3 check of the measures of the regional NH-SWE extension.

    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.swe_reference build [<ghcn_id> ...]   # NH-SWE product (regenerate) on our prepared inputs
    <python with mcp> -m examples.00_paper.5_new_dataset.scripts.swe_reference score                   # M3 on the reference and the fixed-density baseline

`build` runs the served NH-SWE product, unchanged, once per station on data/references/prepared/<id>.csv.gz with
{"input_file": ..., "site_label": <station name>, "date_windows": []} and keeps the SWE table as
data/references/m2/<id>.csv.gz. `score` compares daily SWE with the held-out CanSWE observations on the same dates
(mean absolute error and bias per station) for the reference and for SWE = depth x 250 kg m-3, and writes
data/reference_accuracy.json. This checks the measures, not an agent.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[4] / "examples" / "00_paper" / "5_new_dataset" / "data" / "1_swe_from_product"
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "4_extension" / "scripts"))
from ...common.parts import scripts  # noqa: E402

g2 = scripts("4_extension", "grade_oxygen_gcnet")

REFS = HERE / "references"
from ...common.paths import get as location  # noqa: E402  (PAPER2EARTHDATA_<KEY>)
AGENT = location("regional_swe") / "agent_inputs"  # prepare_inputs.py
FIXED_DENSITY = 250.0  # kg m-3
NIPAWIN_MAE = 17.2  # mm, the NH-SWE extension to NIPAWIN A


def _swe_table(data: Path) -> Path:
    hits = [p for p in data.rglob("*.csv*") if {"date", "swe_mm"} <= set(pd.read_csv(p, nrows=0).columns)]
    if len(hits) != 1:
        raise RuntimeError(f"expected one SWE table in {data}, found {hits}")
    return hits[0]


def build(ids: list[str], full: bool = False) -> None:
    """full: the prepared inputs over the full snow-depth records -> m2_full/."""
    st = pd.read_csv(HERE / "stations_prairies.csv").set_index("ghcn")
    out = REFS / ("m2_full" if full else "m2")
    out.mkdir(exist_ok=True)
    for gid in ids or sorted(pd.read_csv(AGENT / "stations.csv")["ghcn_id"]):
        inp = REFS / ("prepared_full" if full else "prepared")
        params = {"input_file": f"{gid}.csv.gz", "site_label": st.loc[gid, "ghcn_name"], "date_windows": []}
        data = g2._run_product("nh_swe", inp, params)
        shutil.copyfile(_swe_table(data), out / f"{gid}.csv.gz")
        rec = json.loads(next(data.parent.rglob("construction_record.json")).read_text())
        (out / f"{gid}.construction_record.json").write_text(json.dumps(rec, indent=1) + "\n")
        print(gid, "ok", flush=True)


def _scores(pred: pd.Series, obs: pd.DataFrame) -> dict:
    j = obs.join(pred.rename("pred"), on="date", how="inner").dropna(subset=["pred"])
    e = j["pred"] - j["swe_mm"]
    return {"n": int(len(j)), "mae": round(float(e.abs().mean()), 2), "bias": round(float(e.mean()), 2)}


def score() -> dict:
    held = pd.read_csv(REFS / "canswe_heldout.csv.gz")
    out = {}
    for gid, obs in held.groupby("ghcn_id"):
        ref = pd.read_csv(REFS / "m2" / f"{gid}.csv.gz")
        inp = pd.read_csv(REFS / "prepared" / f"{gid}.csv.gz")
        obs = obs.set_index("date")[["swe_mm"]]
        out[gid] = {"reference": _scores(ref.set_index("date")["swe_mm"], obs),
                    "fixed_density": _scores(inp.set_index("date")["snow_depth_m"] * FIXED_DENSITY, obs)}
    summ = {}
    for k in ("reference", "fixed_density"):
        s = pd.DataFrame({g: v[k] for g, v in out.items()}).T
        summ[k] = {"stations": int((s["n"] > 0).sum()), "obs": int(s["n"].sum()),
                   "mae_median": round(float(s["mae"].median()), 1), "mae_range": [float(s["mae"].min()), float(s["mae"].max())],
                   "bias_median": round(float(s["bias"].median()), 1), "bias_range": [float(s["bias"].min()), float(s["bias"].max())]}
    s = pd.DataFrame({g: {"r": v["reference"]["mae"], "f": v["fixed_density"]["mae"]} for g, v in out.items()}).T
    summ["reference_better_than_fixed_density"] = int((s["r"] < s["f"]).sum())
    summ["nipawin_round3_mae"] = NIPAWIN_MAE
    rec = {"summary": summ, "stations": out}
    (HERE / "reference_accuracy.json").write_text(json.dumps(rec, indent=1) + "\n")
    return summ


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(sys.argv[2:])
    elif sys.argv[1] == "build_full":
        build(sys.argv[2:], full=True)
    else:
        print(json.dumps(score(), indent=1))
